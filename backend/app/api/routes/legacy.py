from datetime import date
import hashlib
import uuid
from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_institution, get_current_user, require_roles
from app.core.rate_limit import limiter
from app.database.session import get_db
from app.models.blockchain import BlockchainTransaction
from app.models.certificate import Certificate
from app.models.enums import (
    BlockchainTransactionStatus,
    CertificateType,
    CredentialOrigin,
    UserRole,
    VerificationRequestStatus,
)
from app.models.institution import Institution
from app.models.user import User
from app.models.verification_request import (
    CertificateVerificationRequest,
    LegacyVerificationAuditLog,
    LegacyVerificationDocument,
    LegacyVerificationReportVersion,
)
from app.schemas.blockchain import BlockchainTransactionRead, BlockchainTxSubmitRequest, CertificateBlockchainPrepareResponse
from app.schemas.legacy import (
    LegacyAdminMonitorResponse,
    LegacyAuditLogRead,
    LegacyReasonRequiredRequest,
    LegacyReportVersionRead,
    LegacyRequestDetailRead,
    LegacyRequestListResponse,
    LegacyReviewDecisionRequest,
)
from app.services.audit_service import record_audit_log
from app.services.blockchain_tx_service import prepare_certificate_registration, submit_certificate_tx
from app.services.legacy_service import (
    submit_additional_legacy_info,
    submit_legacy_verification_request,
    to_legacy_detail,
    transition_legacy_review,
)
from app.services.storage_service import resolve_stored_document_path

router = APIRouter(prefix="/legacy", tags=["Legacy Verification"])


def _authorize_legacy_access(
    db: Session,
    *,
    req: CertificateVerificationRequest,
    current_user: User,
    request: Request | None = None,
) -> bool:
    if current_user.role == UserRole.SUPER_ADMIN:
        return True
    if current_user.role == UserRole.STUDENT:
        if req.student_user_id != current_user.id:
            record_audit_log(
                db,
                action="UNAUTHORIZED_LEGACY_ACCESS_ATTEMPT",
                entity_type="legacy_verification_request",
                entity_id=req.id,
                actor_user_id=current_user.id,
                actor_role=current_user.role.value,
                metadata={"request_code": req.request_code},
                request=request,
            )
            db.commit()
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied for this legacy request.")
        return False
    if current_user.role == UserRole.INSTITUTION:
        inst = get_current_institution(current_user=current_user, db=db)
        if req.target_institution_id != inst.id:
            record_audit_log(
                db,
                action="UNAUTHORIZED_CROSS_INSTITUTION_LEGACY_ACCESS",
                entity_type="legacy_verification_request",
                entity_id=req.id,
                actor_user_id=current_user.id,
                actor_role=current_user.role.value,
                metadata={"request_code": req.request_code, "caller_inst_id": str(inst.id)},
                request=request,
            )
            db.commit()
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-institution legacy access is prohibited.")
        return True

    record_audit_log(
        db,
        action="UNAUTHORIZED_LEGACY_ACCESS_ATTEMPT",
        entity_type="legacy_verification_request",
        entity_id=req.id,
        actor_user_id=current_user.id,
        actor_role=current_user.role.value,
        metadata={"request_code": req.request_code},
        request=request,
    )
    db.commit()
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient role permissions.")


@router.post("/requests", response_model=LegacyRequestDetailRead, status_code=status.HTTP_201_CREATED)
@limiter.limit("20/minute")
async def create_legacy_request(
    request: Request,
    target_institution_id: uuid.UUID = Form(...),
    claimed_student_name: str = Form(..., min_length=2, max_length=255),
    claimed_registration_number: str = Form(..., min_length=2, max_length=120),
    claimed_institution_name: str = Form(..., min_length=2, max_length=255),
    certificate_type: CertificateType = Form(...),
    claimed_degree_or_course: str = Form(..., min_length=2, max_length=255),
    claimed_department: str = Form(..., min_length=2, max_length=255),
    claimed_graduation_year: int = Form(..., ge=1950, le=2100),
    original_certificate_number: str = Form(..., min_length=2, max_length=120),
    claimed_issue_date: str | None = Form(default=None),
    certificate_pdf: UploadFile = File(...),
    supporting_files: list[UploadFile] | None = File(default=None),
    current_user: User = Depends(require_roles(UserRole.STUDENT)),
    db: Session = Depends(get_db),
) -> LegacyRequestDetailRead:
    parsed_issue_date: date | None = None
    if claimed_issue_date and claimed_issue_date.strip():
        try:
            parsed_issue_date = date.fromisoformat(claimed_issue_date.strip())
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="claimed_issue_date must be a valid YYYY-MM-DD date.",
            ) from exc

    req = await submit_legacy_verification_request(
        db,
        student_user=current_user,
        target_institution_id=target_institution_id,
        claimed_student_name=claimed_student_name,
        claimed_registration_number=claimed_registration_number,
        claimed_institution_name=claimed_institution_name,
        certificate_type=certificate_type,
        claimed_degree_or_course=claimed_degree_or_course,
        claimed_department=claimed_department,
        claimed_graduation_year=claimed_graduation_year,
        original_certificate_number=original_certificate_number,
        claimed_issue_date=parsed_issue_date,
        certificate_pdf=certificate_pdf,
        supporting_files=supporting_files,
        request=request,
    )
    return to_legacy_detail(db, req, include_comparison=False)


@router.get("/requests/my", response_model=list[LegacyRequestDetailRead])
def list_student_legacy_requests(
    current_user: User = Depends(require_roles(UserRole.STUDENT)),
    db: Session = Depends(get_db),
) -> list[LegacyRequestDetailRead]:
    rows = list(
        db.scalars(
            select(CertificateVerificationRequest)
            .where(CertificateVerificationRequest.student_user_id == current_user.id)
            .order_by(CertificateVerificationRequest.created_at.desc())
        )
    )
    return [to_legacy_detail(db, row, include_comparison=False) for row in rows]


@router.post("/requests/{request_id}/additional-info", response_model=LegacyRequestDetailRead)
@limiter.limit("20/minute")
async def upload_student_additional_info(
    request_id: uuid.UUID,
    request: Request,
    note: str | None = Form(default=None),
    supporting_files: list[UploadFile] | None = File(default=None),
    current_user: User = Depends(require_roles(UserRole.STUDENT)),
    db: Session = Depends(get_db),
) -> LegacyRequestDetailRead:
    req = db.get(CertificateVerificationRequest, request_id)
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Legacy verification request not found.")
    updated = await submit_additional_legacy_info(
        db,
        req=req,
        student_user=current_user,
        note=note,
        supporting_files=supporting_files,
        request=request,
    )
    return to_legacy_detail(db, updated, include_comparison=False)


@router.get("/requests/{request_id}", response_model=LegacyRequestDetailRead)
def get_legacy_request_detail(
    request_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LegacyRequestDetailRead:
    req = db.get(CertificateVerificationRequest, request_id)
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Legacy verification request not found.")
    include_comp = _authorize_legacy_access(db, req=req, current_user=current_user, request=request)
    return to_legacy_detail(db, req, include_comparison=include_comp)


@router.get("/requests/{request_id}/documents/{doc_id}")
def get_legacy_supporting_document(
    request_id: uuid.UUID,
    doc_id: uuid.UUID,
    request: Request,
    download: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    req = db.get(CertificateVerificationRequest, request_id)
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Legacy verification request not found.")
    _authorize_legacy_access(db, req=req, current_user=current_user, request=request)

    doc = db.get(LegacyVerificationDocument, doc_id)
    if not doc or doc.verification_request_id != req.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found for this request.")

    file_path = resolve_stored_document_path(doc.storage_path)
    record_audit_log(
        db,
        action="LEGACY_DOCUMENT_ACCESSED",
        entity_type="legacy_verification_document",
        entity_id=doc.id,
        actor_user_id=current_user.id,
        actor_role=current_user.role.value,
        metadata={"request_code": req.request_code, "category": doc.document_category, "download": download},
        request=request,
    )
    db.commit()

    disposition = "attachment" if download else "inline"
    return FileResponse(
        path=file_path,
        media_type=doc.mime_type,
        headers={"Content-Disposition": f'{disposition}; filename="{doc.original_filename}"'},
    )


@router.get("/requests/{request_id}/original-pdf")
def download_legacy_original_pdf(
    request_id: uuid.UUID,
    request: Request,
    download: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    req = db.get(CertificateVerificationRequest, request_id)
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Legacy verification request not found.")
    _authorize_legacy_access(db, req=req, current_user=current_user, request=request)
    if not req.uploaded_pdf_path:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Original PDF file missing.")

    file_path = resolve_stored_document_path(req.uploaded_pdf_path)
    actual_sha = hashlib.sha256(file_path.read_bytes()).hexdigest().lower()
    if actual_sha != req.uploaded_pdf_hash_sha256.lower():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Stored original PDF integrity mismatch detected.",
        )

    record_audit_log(
        db,
        action="LEGACY_ORIGINAL_PDF_ACCESSED",
        entity_type="legacy_verification_request",
        entity_id=req.id,
        actor_user_id=current_user.id,
        actor_role=current_user.role.value,
        metadata={"request_code": req.request_code, "download": download},
        request=request,
    )
    db.commit()

    disposition = "attachment" if download else "inline"
    filename = req.uploaded_pdf_filename or f"{req.request_code}_original.pdf"
    return FileResponse(
        path=file_path,
        media_type="application/pdf",
        headers={"Content-Disposition": f'{disposition}; filename="{filename}"'},
    )


@router.get("/requests/{request_id}/report-pdf")
def download_legacy_verification_report(
    request_id: uuid.UUID,
    request: Request,
    download: bool = Query(default=True),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    req = db.get(CertificateVerificationRequest, request_id)
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Legacy verification request not found.")
    _authorize_legacy_access(db, req=req, current_user=current_user, request=request)

    if not req.verification_report_path:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Digital verification report is generated after institutional verification approval.",
        )

    file_path = resolve_stored_document_path(req.verification_report_path)
    record_audit_log(
        db,
        action="LEGACY_REPORT_PDF_DOWNLOADED",
        entity_type="legacy_verification_request",
        entity_id=req.id,
        actor_user_id=current_user.id,
        actor_role=current_user.role.value,
        metadata={"request_code": req.request_code},
        request=request,
    )
    db.commit()

    disposition = "attachment" if download else "inline"
    return FileResponse(
        path=file_path,
        media_type="application/pdf",
        headers={"Content-Disposition": f'{disposition}; filename="{req.request_code}_verification_report.pdf"'},
    )


@router.get("/requests/{request_id}/report-versions", response_model=list[LegacyReportVersionRead])
def list_legacy_report_versions(
    request_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[LegacyVerificationReportVersion]:
    req = db.get(CertificateVerificationRequest, request_id)
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Legacy verification request not found.")
    _authorize_legacy_access(db, req=req, current_user=current_user, request=request)
    return list(req.report_versions)


@router.get("/requests/{request_id}/report-versions/{version_id}/download")
def download_legacy_report_version(
    request_id: uuid.UUID,
    version_id: uuid.UUID,
    request: Request,
    download: bool = Query(default=True),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    req = db.get(CertificateVerificationRequest, request_id)
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Legacy verification request not found.")
    _authorize_legacy_access(db, req=req, current_user=current_user, request=request)

    ver = db.get(LegacyVerificationReportVersion, version_id)
    if not ver or ver.verification_request_id != req.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Legacy report version not found.")

    file_path = resolve_stored_document_path(ver.storage_path)
    disposition = "attachment" if download else "inline"
    return FileResponse(
        path=file_path,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'{disposition}; filename="{req.request_code}_verification_report_v{ver.version_number}.pdf"'
        },
    )


@router.get("/requests/{request_id}/qr")
def download_legacy_qr_code(
    request_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    req = db.get(CertificateVerificationRequest, request_id)
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Legacy verification request not found.")
    _authorize_legacy_access(db, req=req, current_user=current_user, request=request)

    if not req.qr_storage_path:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="QR verification code becomes available once the institution verifies the legacy credential.",
        )

    file_path = resolve_stored_document_path(req.qr_storage_path)
    return FileResponse(
        path=file_path,
        media_type="image/png",
        headers={"Content-Disposition": f'inline; filename="{req.request_code}_qr.png"'},
    )


@router.get("/institution/requests", response_model=LegacyRequestListResponse)
def list_institution_legacy_requests(
    search: str | None = Query(default=None, max_length=120),
    status_filter: VerificationRequestStatus | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    institution: Institution = Depends(get_current_institution),
    _: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> LegacyRequestListResponse:
    base_stmt = select(CertificateVerificationRequest).where(
        CertificateVerificationRequest.target_institution_id == institution.id
    )
    if status_filter:
        base_stmt = base_stmt.where(CertificateVerificationRequest.status == status_filter)
    if search and search.strip():
        q = f"%{search.strip()}%"
        base_stmt = base_stmt.where(
            or_(
                CertificateVerificationRequest.request_code.ilike(q),
                CertificateVerificationRequest.claimed_student_name.ilike(q),
                CertificateVerificationRequest.claimed_registration_number.ilike(q),
                CertificateVerificationRequest.original_certificate_number.ilike(q),
                CertificateVerificationRequest.claimed_degree_or_course.ilike(q),
            )
        )

    total = db.scalar(select(func.count()).select_from(base_stmt.subquery())) or 0
    rows = list(
        db.scalars(
            base_stmt.order_by(CertificateVerificationRequest.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )

    counts: dict[str, int] = {}
    for st in VerificationRequestStatus:
        counts[st.value] = (
            db.scalar(
                select(func.count(CertificateVerificationRequest.id)).where(
                    CertificateVerificationRequest.target_institution_id == institution.id,
                    CertificateVerificationRequest.status == st,
                )
            )
            or 0
        )

    return LegacyRequestListResponse(
        items=[to_legacy_detail(db, r, include_comparison=True) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        counts=counts,
    )


@router.post("/institution/requests/{request_id}/review", response_model=LegacyRequestDetailRead)
def mark_legacy_request_under_review(
    request_id: uuid.UUID,
    request: Request,
    payload: LegacyReviewDecisionRequest | None = Body(default=None),
    institution: Institution = Depends(get_current_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> LegacyRequestDetailRead:
    req = transition_legacy_review(
        db,
        request_id=request_id,
        institution=institution,
        actor_user=current_user,
        target_status=VerificationRequestStatus.UNDER_REVIEW,
        remarks=payload.remarks if payload else None,
        request=request,
    )
    return to_legacy_detail(db, req, include_comparison=True)


@router.post("/institution/requests/{request_id}/request-info", response_model=LegacyRequestDetailRead)
def request_additional_info_on_legacy(
    request_id: uuid.UUID,
    payload: LegacyReasonRequiredRequest,
    request: Request,
    institution: Institution = Depends(get_current_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> LegacyRequestDetailRead:
    req = transition_legacy_review(
        db,
        request_id=request_id,
        institution=institution,
        actor_user=current_user,
        target_status=VerificationRequestStatus.ADDITIONAL_INFORMATION_REQUIRED,
        remarks=payload.reason,
        request=request,
    )
    return to_legacy_detail(db, req, include_comparison=True)


@router.post("/institution/requests/{request_id}/approve", response_model=LegacyRequestDetailRead)
def approve_legacy_verification_request(
    request_id: uuid.UUID,
    request: Request,
    payload: LegacyReviewDecisionRequest | None = Body(default=None),
    institution: Institution = Depends(get_current_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> LegacyRequestDetailRead:
    req = transition_legacy_review(
        db,
        request_id=request_id,
        institution=institution,
        actor_user=current_user,
        target_status=VerificationRequestStatus.INSTITUTION_VERIFIED,
        remarks=payload.remarks if payload else None,
        request=request,
    )
    return to_legacy_detail(db, req, include_comparison=True)


@router.post("/institution/requests/{request_id}/reject", response_model=LegacyRequestDetailRead)
def reject_legacy_verification_request(
    request_id: uuid.UUID,
    payload: LegacyReasonRequiredRequest,
    request: Request,
    institution: Institution = Depends(get_current_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> LegacyRequestDetailRead:
    req = transition_legacy_review(
        db,
        request_id=request_id,
        institution=institution,
        actor_user=current_user,
        target_status=VerificationRequestStatus.REJECTED,
        remarks=payload.reason,
        request=request,
    )
    return to_legacy_detail(db, req, include_comparison=True)


@router.post("/institution/requests/{request_id}/blockchain/prepare", response_model=CertificateBlockchainPrepareResponse)
def prepare_legacy_blockchain_registration(
    request_id: uuid.UUID,
    institution: Institution = Depends(get_current_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> dict:
    req = db.get(CertificateVerificationRequest, request_id)
    if not req or req.target_institution_id != institution.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Legacy verification request not found for this institution.")
    if req.status not in (
        VerificationRequestStatus.INSTITUTION_VERIFIED,
        VerificationRequestStatus.BLOCKCHAIN_PENDING,
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Legacy request in status {req.status.value} cannot be prepared for blockchain registration.",
        )
    if not req.resulting_certificate_id:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Verified legacy certificate record missing.")
    cert = db.get(Certificate, req.resulting_certificate_id)
    if not cert or cert.institution_id != institution.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Verified legacy certificate record not found.")

    return prepare_certificate_registration(db, cert=cert, institution=institution, actor_user=current_user)


@router.post("/institution/requests/{request_id}/blockchain/submit-tx", response_model=BlockchainTransactionRead)
def submit_legacy_blockchain_tx(
    request_id: uuid.UUID,
    payload: BlockchainTxSubmitRequest,
    request: Request,
    institution: Institution = Depends(get_current_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> BlockchainTransaction:
    req = db.get(CertificateVerificationRequest, request_id)
    if not req or req.target_institution_id != institution.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Legacy verification request not found for this institution.")
    if req.status not in (
        VerificationRequestStatus.INSTITUTION_VERIFIED,
        VerificationRequestStatus.BLOCKCHAIN_PENDING,
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Legacy request in status {req.status.value} cannot submit a blockchain registration transaction.",
        )
    if not req.resulting_certificate_id:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Verified legacy certificate record missing.")
    cert = db.get(Certificate, req.resulting_certificate_id)
    if not cert or cert.institution_id != institution.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Verified legacy certificate record not found.")

    return submit_certificate_tx(
        db,
        cert=cert,
        institution=institution,
        actor_user=current_user,
        tx_hash=payload.tx_hash,
        sender_wallet=payload.sender_wallet,
        request=request,
    )


@router.get("/admin/monitor", response_model=LegacyAdminMonitorResponse)
def admin_legacy_monitoring_overview(
    _: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> LegacyAdminMonitorResponse:
    def _cnt(st: VerificationRequestStatus) -> int:
        return (
            db.scalar(
                select(func.count(CertificateVerificationRequest.id)).where(
                    CertificateVerificationRequest.status == st
                )
            )
            or 0
        )

    total = db.scalar(select(func.count(CertificateVerificationRequest.id))) or 0
    submitted_cnt = _cnt(VerificationRequestStatus.SUBMITTED)
    under_review_cnt = _cnt(VerificationRequestStatus.UNDER_REVIEW)
    add_info_cnt = _cnt(VerificationRequestStatus.ADDITIONAL_INFORMATION_REQUIRED)
    inst_verified_cnt = _cnt(VerificationRequestStatus.INSTITUTION_VERIFIED)
    rejected_cnt = _cnt(VerificationRequestStatus.REJECTED)
    bc_pending_cnt = _cnt(VerificationRequestStatus.BLOCKCHAIN_PENDING)
    bc_reg_cnt = _cnt(VerificationRequestStatus.BLOCKCHAIN_REGISTERED)
    revoked_cnt = _cnt(VerificationRequestStatus.REVOKED)

    legacy_cert_ids_stmt = select(Certificate.id).where(
        Certificate.credential_origin == CredentialOrigin.LEGACY_INSTITUTION_VERIFIED
    )
    failed_txs = (
        db.scalar(
            select(func.count(BlockchainTransaction.id)).where(
                BlockchainTransaction.certificate_id.in_(legacy_cert_ids_stmt),
                BlockchainTransaction.status == BlockchainTransactionStatus.FAILED,
            )
        )
        or 0
    )

    suspicious_rows = list(
        db.scalars(
            select(CertificateVerificationRequest)
            .where(CertificateVerificationRequest.suspicious_flag.is_(True))
            .order_by(CertificateVerificationRequest.created_at.desc())
            .limit(30)
        )
    )
    suspicious_count = (
        db.scalar(
            select(func.count(CertificateVerificationRequest.id)).where(
                CertificateVerificationRequest.suspicious_flag.is_(True)
            )
        )
        or 0
    )

    inst_rows = list(db.scalars(select(Institution).order_by(Institution.name.asc())))
    breakdown: list[dict] = []
    for inst in inst_rows:
        inst_total = (
            db.scalar(
                select(func.count(CertificateVerificationRequest.id)).where(
                    CertificateVerificationRequest.target_institution_id == inst.id
                )
            )
            or 0
        )
        if inst_total == 0:
            continue
        inst_pending = (
            db.scalar(
                select(func.count(CertificateVerificationRequest.id)).where(
                    CertificateVerificationRequest.target_institution_id == inst.id,
                    CertificateVerificationRequest.status.in_(
                        [
                            VerificationRequestStatus.SUBMITTED,
                            VerificationRequestStatus.UNDER_REVIEW,
                            VerificationRequestStatus.ADDITIONAL_INFORMATION_REQUIRED,
                        ]
                    ),
                )
            )
            or 0
        )
        inst_verified = (
            db.scalar(
                select(func.count(CertificateVerificationRequest.id)).where(
                    CertificateVerificationRequest.target_institution_id == inst.id,
                    CertificateVerificationRequest.status.in_(
                        [
                            VerificationRequestStatus.INSTITUTION_VERIFIED,
                            VerificationRequestStatus.BLOCKCHAIN_PENDING,
                            VerificationRequestStatus.BLOCKCHAIN_REGISTERED,
                        ]
                    ),
                )
            )
            or 0
        )
        inst_chain = (
            db.scalar(
                select(func.count(CertificateVerificationRequest.id)).where(
                    CertificateVerificationRequest.target_institution_id == inst.id,
                    CertificateVerificationRequest.status == VerificationRequestStatus.BLOCKCHAIN_REGISTERED,
                )
            )
            or 0
        )
        inst_rejected = (
            db.scalar(
                select(func.count(CertificateVerificationRequest.id)).where(
                    CertificateVerificationRequest.target_institution_id == inst.id,
                    CertificateVerificationRequest.status == VerificationRequestStatus.REJECTED,
                )
            )
            or 0
        )
        breakdown.append(
            {
                "institution_id": str(inst.id),
                "institution_name": inst.name,
                "institution_status": inst.status.value,
                "total_submissions": inst_total,
                "pending_reviews": inst_pending,
                "approved_total": inst_verified,
                "blockchain_registered": inst_chain,
                "rejected": inst_rejected,
            }
        )

    audit_rows = list(
        db.scalars(
            select(LegacyVerificationAuditLog)
            .order_by(LegacyVerificationAuditLog.created_at.desc())
            .limit(50)
        )
    )

    return LegacyAdminMonitorResponse(
        total_submissions=total,
        pending_reviews=submitted_cnt + under_review_cnt + add_info_cnt,
        under_review=under_review_cnt,
        additional_info_required=add_info_cnt,
        institution_verified=inst_verified_cnt + bc_pending_cnt + bc_reg_cnt,
        rejected=rejected_cnt,
        blockchain_pending=bc_pending_cnt,
        blockchain_registered=bc_reg_cnt,
        revoked=revoked_cnt,
        failed_transactions=failed_txs,
        suspicious_count=suspicious_count,
        institution_breakdown=breakdown,
        suspicious_requests=[to_legacy_detail(db, r, include_comparison=False) for r in suspicious_rows],
        recent_audit_logs=[LegacyAuditLogRead.model_validate(a) for a in audit_rows],
    )
