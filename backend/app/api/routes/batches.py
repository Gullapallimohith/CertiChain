import uuid
from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_institution, get_current_user, require_roles
from app.core.rate_limit import limiter
from app.database.session import get_db
from app.models.batch import CertificateIssuanceBatch
from app.models.enums import BatchProcessingStatus, UserRole
from app.models.institution import Institution
from app.models.user import User
from app.schemas.batch import (
    BatchDetailRead,
    BatchListResponse,
    BulkBatchConfirmSpreadsheetRequest,
    BulkBatchCreateFromDirectoryRequest,
    BulkBlockchainPrepareResponse,
    BulkBlockchainSubmitRequest,
    BulkSamplePreviewRequest,
    BulkSpreadsheetPreviewResponse,
)
from app.services.bulk_issuance_service import (
    build_bulk_issuance_template_csv,
    build_bulk_issuance_template_xlsx,
    cancel_batch,
    create_batch_from_directory,
    create_batch_from_spreadsheet,
    export_batch_csv_report,
    generate_or_get_batch_zip,
    prepare_batch_blockchain_registration,
    preview_bulk_issuance_spreadsheet,
    process_single_batch,
    render_bulk_sample_preview_pdf,
    retry_failed_batch_items,
    submit_batch_blockchain_transactions,
    to_batch_detail,
    to_batch_summary,
)

router = APIRouter(prefix="/batches", tags=["Bulk Issuance & Batches"])


def _get_authorized_batch(
    db: Session,
    *,
    batch_id: uuid.UUID,
    current_user: User,
) -> tuple[CertificateIssuanceBatch, Institution | None]:
    batch = db.get(CertificateIssuanceBatch, batch_id)
    if not batch:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Issuance batch not found.")
    if current_user.role == UserRole.SUPER_ADMIN:
        return batch, db.get(Institution, batch.institution_id)
    inst = get_current_institution(current_user=current_user, db=db)
    if batch.institution_id != inst.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-institution batch access is prohibited.")
    return batch, inst


@router.get("/template/{fmt}")
def download_bulk_issuance_template(
    fmt: str,
    _: Institution = Depends(get_current_institution),
) -> Response:
    norm = fmt.strip().lower()
    if norm == "xlsx":
        content = build_bulk_issuance_template_xlsx()
        return Response(
            content=content,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": 'attachment; filename="certichain_bulk_issuance_template.xlsx"'},
        )
    if norm == "csv":
        content = build_bulk_issuance_template_csv()
        return Response(
            content=content,
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="certichain_bulk_issuance_template.csv"'},
        )
    raise HTTPException(status_code=400, detail="Template format must be xlsx or csv.")


@router.post("/spreadsheet-preview", response_model=BulkSpreadsheetPreviewResponse)
@limiter.limit("30/minute")
async def preview_bulk_spreadsheet(
    request: Request,
    file: UploadFile = File(...),
    column_mapping: str | None = Form(default=None),
    institution: Institution = Depends(get_current_institution),
    _: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> BulkSpreadsheetPreviewResponse:
    return await preview_bulk_issuance_spreadsheet(
        db,
        institution=institution,
        file=file,
        column_mapping_json=column_mapping,
    )


@router.post("/sample-preview")
def preview_bulk_sample_certificate(
    payload: BulkSamplePreviewRequest,
    institution: Institution = Depends(get_current_institution),
    _: User = Depends(require_roles(UserRole.INSTITUTION)),
) -> Response:
    pdf_bytes = render_bulk_sample_preview_pdf(institution=institution, payload=payload)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'inline; filename="bulk_sample_preview.pdf"'},
    )


@router.post("/from-directory", response_model=BatchDetailRead, status_code=status.HTTP_201_CREATED)
def create_directory_bulk_batch(
    payload: BulkBatchCreateFromDirectoryRequest,
    request: Request,
    institution: Institution = Depends(get_current_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> BatchDetailRead:
    batch = create_batch_from_directory(
        db,
        institution=institution,
        actor_user=current_user,
        payload=payload,
        request=request,
    )
    return to_batch_detail(db, batch)


@router.post("/from-spreadsheet", response_model=BatchDetailRead, status_code=status.HTTP_201_CREATED)
def create_spreadsheet_bulk_batch(
    payload: BulkBatchConfirmSpreadsheetRequest,
    request: Request,
    institution: Institution = Depends(get_current_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> BatchDetailRead:
    batch = create_batch_from_spreadsheet(
        db,
        institution=institution,
        actor_user=current_user,
        payload=payload,
        request=request,
    )
    return to_batch_detail(db, batch)


@router.get("", response_model=BatchListResponse)
def list_batches(
    status_filter: BatchProcessingStatus | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=100),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION, UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> BatchListResponse:
    stmt = select(CertificateIssuanceBatch)
    if current_user.role == UserRole.INSTITUTION:
        inst = get_current_institution(current_user=current_user, db=db)
        stmt = stmt.where(CertificateIssuanceBatch.institution_id == inst.id)
    if status_filter:
        stmt = stmt.where(CertificateIssuanceBatch.status == status_filter)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = list(
        db.scalars(
            stmt.order_by(CertificateIssuanceBatch.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return BatchListResponse(
        items=[to_batch_summary(db, b) for b in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{batch_id}", response_model=BatchDetailRead)
def get_batch_detail(
    batch_id: uuid.UUID,
    current_user: User = Depends(require_roles(UserRole.INSTITUTION, UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> BatchDetailRead:
    batch, _ = _get_authorized_batch(db, batch_id=batch_id, current_user=current_user)
    return to_batch_detail(db, batch)


@router.post("/{batch_id}/process-now", response_model=BatchDetailRead)
def process_batch_synchronously(
    batch_id: uuid.UUID,
    institution: Institution = Depends(get_current_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> BatchDetailRead:
    batch = db.get(CertificateIssuanceBatch, batch_id)
    if not batch or batch.institution_id != institution.id:
        raise HTTPException(status_code=404, detail="Batch not found for this institution.")
    if batch.status == BatchProcessingStatus.READY:
        batch.status = BatchProcessingStatus.QUEUED
        db.commit()
    processed = process_single_batch(db, batch.id)
    return to_batch_detail(db, processed or db.get(CertificateIssuanceBatch, batch.id))


@router.post("/{batch_id}/retry-failed", response_model=BatchDetailRead)
def retry_batch_failed_items(
    batch_id: uuid.UUID,
    request: Request,
    item_ids: list[uuid.UUID] | None = Body(default=None),
    institution: Institution = Depends(get_current_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> BatchDetailRead:
    batch = db.get(CertificateIssuanceBatch, batch_id)
    if not batch or batch.institution_id != institution.id:
        raise HTTPException(status_code=404, detail="Batch not found for this institution.")
    updated = retry_failed_batch_items(
        db,
        batch=batch,
        institution=institution,
        actor_user=current_user,
        item_ids=item_ids,
        request=request,
    )
    return to_batch_detail(db, updated)


@router.post("/{batch_id}/cancel", response_model=BatchDetailRead)
def cancel_bulk_batch(
    batch_id: uuid.UUID,
    request: Request,
    institution: Institution = Depends(get_current_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> BatchDetailRead:
    batch = db.get(CertificateIssuanceBatch, batch_id)
    if not batch or batch.institution_id != institution.id:
        raise HTTPException(status_code=404, detail="Batch not found for this institution.")
    updated = cancel_batch(db, batch=batch, institution=institution, actor_user=current_user, request=request)
    return to_batch_detail(db, updated)


@router.get("/{batch_id}/zip")
def download_batch_zip_archive(
    batch_id: uuid.UUID,
    request: Request,
    institution: Institution = Depends(get_current_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> FileResponse:
    batch = db.get(CertificateIssuanceBatch, batch_id)
    if not batch or batch.institution_id != institution.id:
        raise HTTPException(status_code=403, detail="Unauthorized cross-institution ZIP access prohibited.")
    zip_path = generate_or_get_batch_zip(
        db,
        batch=batch,
        institution=institution,
        actor_user=current_user,
        request=request,
    )
    return FileResponse(
        path=zip_path,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{batch.batch_code}.zip"'},
    )


@router.get("/{batch_id}/reports/{kind}")
def download_batch_csv_report(
    batch_id: uuid.UUID,
    kind: str,
    institution: Institution = Depends(get_current_institution),
    _: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> Response:
    if kind not in ("summary", "failed", "blockchain"):
        raise HTTPException(status_code=400, detail="Report kind must be summary, failed, or blockchain.")
    batch = db.get(CertificateIssuanceBatch, batch_id)
    if not batch or batch.institution_id != institution.id:
        raise HTTPException(status_code=404, detail="Batch not found for this institution.")
    csv_bytes = export_batch_csv_report(db, batch=batch, kind=kind)
    return Response(
        content=csv_bytes,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{batch.batch_code}_{kind}_report.csv"'},
    )


@router.post("/{batch_id}/blockchain/prepare", response_model=BulkBlockchainPrepareResponse)
def prepare_batch_on_chain(
    batch_id: uuid.UUID,
    certificate_ids: list[uuid.UUID] | None = Body(default=None),
    institution: Institution = Depends(get_current_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> BulkBlockchainPrepareResponse:
    batch = db.get(CertificateIssuanceBatch, batch_id)
    if not batch or batch.institution_id != institution.id:
        raise HTTPException(status_code=404, detail="Batch not found for this institution.")
    return prepare_batch_blockchain_registration(
        db,
        batch=batch,
        institution=institution,
        actor_user=current_user,
        certificate_ids=certificate_ids,
    )


@router.post("/{batch_id}/blockchain/submit-txs")
def submit_batch_on_chain_txs(
    batch_id: uuid.UUID,
    payload: BulkBlockchainSubmitRequest,
    request: Request,
    institution: Institution = Depends(get_current_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> dict:
    batch = db.get(CertificateIssuanceBatch, batch_id)
    if not batch or batch.institution_id != institution.id:
        raise HTTPException(status_code=404, detail="Batch not found for this institution.")
    return submit_batch_blockchain_transactions(
        db,
        batch=batch,
        institution=institution,
        actor_user=current_user,
        tx_inputs=payload.transactions,
        request=request,
    )
