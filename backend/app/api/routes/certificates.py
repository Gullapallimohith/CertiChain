import uuid
from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse, Response
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import (
    get_current_institution,
    get_current_user,
    require_approved_institution,
    require_roles,
)
from app.database.session import get_db
from app.models.blockchain import BlockchainTransaction
from app.models.certificate import Certificate
from app.models.enums import (
    BlockchainTransactionStatus,
    CertificateStatus,
    CertificateType,
    InstitutionStatus,
    RevocationRequestStatus,
    UserRole,
)
from app.models.institution import Institution
from app.models.revocation import CertificateRevocation
from app.models.student import Student
from app.models.user import User
from app.schemas.certificate import (
    CertificateDetailRead,
    CertificateDraftCreate,
    CertificateDraftUpdate,
    CertificateIntegrityCheckResponse,
    CertificateListResponse,
    CertificateReplaceRequest,
    CertificateTemplateInfo,
)
from app.schemas.domain import RevocationRequestCreate, RevocationRequestRead
from app.services.audit_service import record_audit_log
from app.services.certificate_service import (
    create_certificate_record,
    generate_final_certificate,
    get_certificate_version_chain,
    render_draft_preview_pdf_bytes,
    replace_finalized_certificate,
    to_certificate_detail,
    update_certificate_draft,
)
from app.services.pdf_certificate_service import (
    CERTIFICATE_TEMPLATES,
    verify_pdf_bytes_integrity,
)
from app.services.storage_service import resolve_stored_document_path

router = APIRouter(prefix="/certificates", tags=["Certificates"])


def _authorize_certificate_read(
    db: Session,
    *,
    cert: Certificate,
    current_user: User,
    request: Request | None = None,
) -> tuple[Student | None, Institution | None]:
    student = db.get(Student, cert.student_id)
    institution = db.get(Institution, cert.institution_id)

    if current_user.role == UserRole.SUPER_ADMIN:
        return student, institution
    if current_user.role == UserRole.INSTITUTION:
        own_inst = get_current_institution(current_user=current_user, db=db)
        if cert.institution_id == own_inst.id:
            return student, institution
    elif current_user.role == UserRole.STUDENT:
        if student and student.user_id == current_user.id and cert.status != CertificateStatus.DRAFT:
            return student, institution

    record_audit_log(
        db,
        action="UNAUTHORIZED_CERTIFICATE_ACCESS_ATTEMPT",
        entity_type="certificate",
        entity_id=cert.id,
        actor_user_id=current_user.id,
        actor_role=current_user.role.value,
        metadata={"certificate_code": cert.certificate_code},
        request=request,
    )
    db.commit()
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Access denied: you are not authorized to access this certificate.",
    )


@router.get("/templates", response_model=list[CertificateTemplateInfo])
def list_certificate_templates() -> list[CertificateTemplateInfo]:
    return list(CERTIFICATE_TEMPLATES.values())


@router.get("/issuance-gate-check")
def check_issuance_permission(
    institution: Institution = Depends(require_approved_institution),
) -> dict:
    return {
        "institution_id": str(institution.id),
        "status": institution.status.value,
        "can_issue_certificates": True,
        "message": "Institution is approved for certificate draft creation and PDF generation.",
    }


@router.get("", response_model=list[CertificateDetailRead])
def list_certificates(
    current_user: User = Depends(require_roles(UserRole.INSTITUTION, UserRole.STUDENT)),
    db: Session = Depends(get_db),
) -> list[CertificateDetailRead]:
    if current_user.role == UserRole.INSTITUTION:
        institution = get_current_institution(current_user=current_user, db=db)
        rows = list(
            db.scalars(
                select(Certificate)
                .where(Certificate.institution_id == institution.id)
                .order_by(Certificate.created_at.desc())
            )
        )
        return [to_certificate_detail(c, db.get(Student, c.student_id), institution) for c in rows]

    rows = list(
        db.scalars(
            select(Certificate)
            .join(Student, Certificate.student_id == Student.id)
            .where(Student.user_id == current_user.id, Certificate.status != CertificateStatus.DRAFT)
            .order_by(Certificate.created_at.desc())
        )
    )
    return [
        to_certificate_detail(c, db.get(Student, c.student_id), db.get(Institution, c.institution_id))
        for c in rows
    ]


@router.get("/manage", response_model=CertificateListResponse)
def manage_institution_certificates(
    search: str | None = Query(default=None),
    status_filter: CertificateStatus | None = Query(default=None, alias="status"),
    certificate_type: CertificateType | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100),
    institution: Institution = Depends(get_current_institution),
    db: Session = Depends(get_db),
) -> CertificateListResponse:
    base_stmt = select(Certificate).where(Certificate.institution_id == institution.id)
    if status_filter:
        base_stmt = base_stmt.where(Certificate.status == status_filter)
    if certificate_type:
        base_stmt = base_stmt.where(Certificate.certificate_type == certificate_type)
    if search and search.strip():
        q = f"%{search.strip()}%"
        base_stmt = base_stmt.join(Student, Certificate.student_id == Student.id).where(
            or_(
                Certificate.certificate_code.ilike(q),
                Certificate.degree_or_course.ilike(q),
                Student.full_name.ilike(q),
                Student.registration_number.ilike(q),
            )
        )

    total = db.scalar(select(func.count()).select_from(base_stmt.subquery())) or 0
    rows = list(
        db.scalars(
            base_stmt.order_by(Certificate.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )

    def _count_status(st: CertificateStatus) -> int:
        return (
            db.scalar(
                select(func.count(Certificate.id)).where(
                    Certificate.institution_id == institution.id, Certificate.status == st
                )
            )
            or 0
        )

    pending_chain = _count_status(CertificateStatus.PENDING_BLOCKCHAIN_REGISTRATION)
    registered_chain = _count_status(CertificateStatus.BLOCKCHAIN_REGISTERED)
    recon_count = (
        db.scalar(
            select(func.count(Certificate.id)).where(
                Certificate.institution_id == institution.id,
                Certificate.reconciliation_required.is_(True),
            )
        )
        or 0
    )
    confirming_tx = (
        db.scalar(
            select(func.count(BlockchainTransaction.id)).where(
                BlockchainTransaction.institution_id == institution.id,
                BlockchainTransaction.status.in_(
                    [BlockchainTransactionStatus.SUBMITTED, BlockchainTransactionStatus.CONFIRMING]
                ),
            )
        )
        or 0
    )
    failed_tx = (
        db.scalar(
            select(func.count(BlockchainTransaction.id)).where(
                BlockchainTransaction.institution_id == institution.id,
                BlockchainTransaction.status == BlockchainTransactionStatus.FAILED,
            )
        )
        or 0
    )
    generated_total = (
        db.scalar(
            select(func.count(Certificate.id)).where(
                Certificate.institution_id == institution.id,
                Certificate.status != CertificateStatus.DRAFT,
            )
        )
        or 0
    )

    return CertificateListResponse(
        items=[to_certificate_detail(c, db.get(Student, c.student_id), institution) for c in rows],
        total=total,
        page=page,
        page_size=page_size,
        stats={
            "generated_certificates": generated_total,
            "draft_certificates": _count_status(CertificateStatus.DRAFT),
            "pending_blockchain_registration": pending_chain,
            "blockchain_registered": registered_chain,
            "confirming_transactions": confirming_tx,
            "failed_transactions": failed_tx,
            "reconciliation_required": recon_count,
        },
    )


@router.post("", response_model=CertificateDetailRead, status_code=status.HTTP_201_CREATED)
def create_certificate_draft_or_final(
    payload: CertificateDraftCreate,
    request: Request,
    institution: Institution = Depends(require_approved_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> CertificateDetailRead:
    cert = create_certificate_record(
        db,
        institution=institution,
        actor_user=current_user,
        payload=payload,
        request=request,
    )
    return to_certificate_detail(cert, db.get(Student, cert.student_id), institution)


@router.put("/{certificate_id}", response_model=CertificateDetailRead)
def edit_certificate_draft(
    certificate_id: uuid.UUID,
    payload: CertificateDraftUpdate,
    institution: Institution = Depends(require_approved_institution),
    db: Session = Depends(get_db),
) -> CertificateDetailRead:
    cert = db.get(Certificate, certificate_id)
    if not cert:
        raise HTTPException(status_code=404, detail="Certificate not found.")
    if cert.institution_id != institution.id:
        raise HTTPException(status_code=403, detail="Cross-institution certificate access is prohibited.")
    updated = update_certificate_draft(db, cert=cert, payload=payload)
    return to_certificate_detail(updated, db.get(Student, updated.student_id), institution)


@router.post("/{certificate_id}/generate", response_model=CertificateDetailRead)
def finalize_and_generate_certificate(
    certificate_id: uuid.UUID,
    request: Request,
    institution: Institution = Depends(require_approved_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> CertificateDetailRead:
    cert = db.get(Certificate, certificate_id)
    if not cert:
        raise HTTPException(status_code=404, detail="Certificate not found.")
    if cert.institution_id != institution.id:
        raise HTTPException(status_code=403, detail="Cross-institution certificate access is prohibited.")

    generated = generate_final_certificate(
        db,
        cert=cert,
        institution=institution,
        actor_user=current_user,
        request=request,
    )
    return to_certificate_detail(generated, db.get(Student, generated.student_id), institution)


@router.post("/{certificate_id}/replace", response_model=CertificateDetailRead, status_code=status.HTTP_201_CREATED)
def replace_certificate(
    certificate_id: uuid.UUID,
    payload: CertificateReplaceRequest,
    request: Request,
    institution: Institution = Depends(require_approved_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> CertificateDetailRead:
    prev_cert = db.get(Certificate, certificate_id)
    if not prev_cert:
        raise HTTPException(status_code=404, detail="Certificate not found.")
    if prev_cert.institution_id != institution.id:
        raise HTTPException(status_code=403, detail="Cross-institution certificate access is prohibited.")

    new_cert = replace_finalized_certificate(
        db,
        prev_cert=prev_cert,
        institution=institution,
        actor_user=current_user,
        payload=payload,
        request=request,
    )
    return to_certificate_detail(new_cert, db.get(Student, new_cert.student_id), institution)


@router.get("/{certificate_id}/versions", response_model=list[CertificateDetailRead])
def list_certificate_versions(
    certificate_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CertificateDetailRead]:
    cert = db.get(Certificate, certificate_id)
    if not cert:
        raise HTTPException(status_code=404, detail="Certificate not found.")
    _authorize_certificate_read(db, cert=cert, current_user=current_user, request=request)
    chain = get_certificate_version_chain(db, cert)
    return [
        to_certificate_detail(item, db.get(Student, item.student_id), db.get(Institution, item.institution_id))
        for item in chain
    ]


@router.get("/{certificate_id}", response_model=CertificateDetailRead)
def get_certificate_detail(
    certificate_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CertificateDetailRead:
    cert = db.get(Certificate, certificate_id)
    if not cert:
        raise HTTPException(status_code=404, detail="Certificate not found.")
    student, institution = _authorize_certificate_read(db, cert=cert, current_user=current_user, request=request)
    return to_certificate_detail(cert, student, institution)


@router.get("/{certificate_id}/preview")
def preview_certificate_pdf(
    certificate_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    cert = db.get(Certificate, certificate_id)
    if not cert:
        raise HTTPException(status_code=404, detail="Certificate not found.")
    student, institution = _authorize_certificate_read(db, cert=cert, current_user=current_user, request=request)
    if not student or not institution:
        raise HTTPException(status_code=404, detail="Associated metadata not found.")

    pdf_bytes = render_draft_preview_pdf_bytes(cert=cert, institution=institution, student=student)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{cert.certificate_code}.pdf"'},
    )


@router.get("/{certificate_id}/download")
def download_certificate_pdf(
    certificate_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    cert = db.get(Certificate, certificate_id)
    if not cert:
        raise HTTPException(status_code=404, detail="Certificate not found.")
    _authorize_certificate_read(db, cert=cert, current_user=current_user, request=request)

    if cert.status == CertificateStatus.DRAFT or not cert.pdf_storage_path:
        raise HTTPException(status_code=400, detail="Draft certificates must be finalized before downloading.")

    file_path = resolve_stored_document_path(cert.pdf_storage_path)
    cert.download_count += 1
    record_audit_log(
        db,
        action="CERTIFICATE_PDF_DOWNLOADED",
        entity_type="certificate",
        entity_id=cert.id,
        actor_user_id=current_user.id,
        actor_role=current_user.role.value,
        metadata={"certificate_code": cert.certificate_code},
        request=request,
    )
    db.commit()

    return FileResponse(
        path=file_path,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{cert.certificate_code}.pdf"'},
    )


@router.get("/{certificate_id}/qr")
def download_certificate_qr(
    certificate_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    cert = db.get(Certificate, certificate_id)
    if not cert:
        raise HTTPException(status_code=404, detail="Certificate not found.")
    _authorize_certificate_read(db, cert=cert, current_user=current_user, request=request)

    if cert.status == CertificateStatus.DRAFT or not cert.qr_storage_path:
        raise HTTPException(status_code=400, detail="QR code is generated when the certificate is finalized.")

    file_path = resolve_stored_document_path(cert.qr_storage_path)
    return FileResponse(
        path=file_path,
        media_type="image/png",
        headers={"Content-Disposition": f'inline; filename="{cert.certificate_code}_qr.png"'},
    )


@router.post("/{certificate_id}/verify-integrity", response_model=CertificateIntegrityCheckResponse)
async def check_certificate_pdf_integrity(
    certificate_id: uuid.UUID,
    request: Request,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CertificateIntegrityCheckResponse:
    cert = db.get(Certificate, certificate_id)
    if not cert:
        raise HTTPException(status_code=404, detail="Certificate not found.")
    _authorize_certificate_read(db, cert=cert, current_user=current_user, request=request)

    if cert.status == CertificateStatus.DRAFT:
        raise HTTPException(status_code=400, detail="Cannot check integrity of an unfinalized DRAFT certificate.")

    candidate_bytes = await file.read()
    res = verify_pdf_bytes_integrity(cert.document_hash_sha256, candidate_bytes)
    return CertificateIntegrityCheckResponse(
        certificate_code=cert.certificate_code,
        **res,
    )


@router.post(
    "/{certificate_id}/revocation-requests",
    response_model=RevocationRequestRead,
    status_code=status.HTTP_201_CREATED,
)
def submit_revocation_request(
    certificate_id: uuid.UUID,
    payload: RevocationRequestCreate,
    request: Request,
    institution: Institution = Depends(get_current_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> CertificateRevocation:
    if institution.status not in (InstitutionStatus.APPROVED, InstitutionStatus.SUSPENDED):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Institutions with status {institution.status.value} cannot submit revocation requests.",
        )

    certificate = db.get(Certificate, certificate_id)
    if not certificate:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Certificate not found.")
    if certificate.institution_id != institution.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-institution revocation requests are prohibited.",
        )

    rev_req = CertificateRevocation(
        certificate_id=certificate.id,
        institution_id=institution.id,
        requested_by_user_id=current_user.id,
        institution_status_at_request=institution.status.value,
        reason=payload.reason.strip(),
        request_status=RevocationRequestStatus.PENDING_ADMIN_APPROVAL,
        requires_admin_approval=True,
        is_emergency_admin_action=False,
    )
    db.add(rev_req)
    db.flush()

    record_audit_log(
        db,
        action="REVOCATION_REQUEST_SUBMITTED",
        entity_type="certificate_revocation",
        entity_id=rev_req.id,
        actor_user_id=current_user.id,
        actor_role=current_user.role.value,
        metadata={
            "certificate_id": str(certificate.id),
            "institution_status": institution.status.value,
        },
        request=request,
    )
    db.commit()
    db.refresh(rev_req)
    return rev_req
