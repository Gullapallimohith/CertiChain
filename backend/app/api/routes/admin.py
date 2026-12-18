from datetime import datetime, timezone
from pathlib import Path
import shutil
import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.config import settings
from app.database.session import engine, get_db
from app.models.batch import CertificateIssuanceBatch
from app.models.certificate import Certificate
from app.models.enums import (
    BatchProcessingStatus,
    CertificateStatus,
    CredentialOrigin,
    InstitutionStatus,
    RevocationRequestStatus,
    UserRole,
    VerificationRequestStatus,
)
from app.models.security_ops import EmailDeliveryLog, FileScanRecord
from app.services.blockchain_client import inspect_blockchain_health
from app.services.email_service import check_smtp_connectivity, process_email_queue
from app.services.malware_service import ping_clamav
from app.models.institution import (
    Institution,
    InstitutionDocument,
    InstitutionRepresentative,
    InstitutionVerificationHistory,
)
from app.models.revocation import CertificateRevocation
from app.models.student import Student
from app.models.user import User
from app.models.verification_request import CertificateVerificationRequest, LegacyVerificationAuditLog
from app.schemas.domain import PlatformAnalyticsRead, RevocationRequestRead
from app.schemas.institution import (
    AdminInstitutionDossierRead,
    AdminInstitutionListItem,
    AdminInstitutionListResponse,
    InstitutionDocumentRead,
    InstitutionRead,
    InstitutionTrustDecision,
    RepresentativeRead,
    VerificationHistoryRead,
)
from app.services.audit_service import record_audit_log
from app.services.institution_service import (
    get_institution_or_404,
    request_institution_corrections,
    transition_institution_status,
)
from app.services.storage_service import resolve_stored_document_path
from app.utils.masking import mask_student_name

router = APIRouter(prefix="/admin", tags=["Super Admin"])


@router.get("/analytics", response_model=PlatformAnalyticsRead)
def get_platform_analytics(
    _: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> PlatformAnalyticsRead:
    def count_inst(inst_status: InstitutionStatus) -> int:
        return db.scalar(select(func.count(Institution.id)).where(Institution.status == inst_status)) or 0

    pending_chain = (
        db.scalar(
            select(func.count(Certificate.id)).where(
                Certificate.status == CertificateStatus.PENDING_BLOCKCHAIN_REGISTRATION
            )
        )
        or 0
    )

    by_inst_rows = db.execute(
        select(Institution.name, Institution.institution_code, func.count(Certificate.id))
        .join(Certificate, Certificate.institution_id == Institution.id)
        .group_by(Institution.id, Institution.name, Institution.institution_code)
        .order_by(func.count(Certificate.id).desc())
        .limit(10)
    ).all()

    by_type_rows = db.execute(
        select(Certificate.certificate_type, func.count(Certificate.id))
        .group_by(Certificate.certificate_type)
        .order_by(func.count(Certificate.id).desc())
    ).all()

    recent_certs = list(
        db.scalars(
            select(Certificate)
            .where(Certificate.status != CertificateStatus.DRAFT)
            .order_by(Certificate.created_at.desc())
            .limit(10)
        )
    )
    recent_list = []
    for cert in recent_certs:
        stu = db.get(Student, cert.student_id)
        inst = db.get(Institution, cert.institution_id)
        recent_list.append(
            {
                "id": str(cert.id),
                "certificate_code": cert.certificate_code,
                "certificate_type": cert.certificate_type.value,
                "degree_or_course": cert.degree_or_course,
                "institution_name": inst.name if inst else "Unknown",
                "masked_student_name": mask_student_name(stu.full_name) if stu else "Not Disclosed",
                "status": cert.status.value,
                "created_at": cert.created_at.isoformat(),
            }
        )

    return PlatformAnalyticsRead(
        total_users=db.scalar(select(func.count(User.id))) or 0,
        total_institutions=db.scalar(select(func.count(Institution.id))) or 0,
        pending_institutions=count_inst(InstitutionStatus.PENDING),
        under_review_institutions=count_inst(InstitutionStatus.UNDER_REVIEW),
        approved_institutions=count_inst(InstitutionStatus.APPROVED),
        rejected_institutions=count_inst(InstitutionStatus.REJECTED),
        suspended_institutions=count_inst(InstitutionStatus.SUSPENDED),
        total_students=db.scalar(select(func.count(Student.id)).where(Student.is_archived.is_(False))) or 0,
        total_certificates=db.scalar(
            select(func.count(Certificate.id)).where(Certificate.status != CertificateStatus.DRAFT)
        )
        or 0,
        pending_blockchain_certificates=pending_chain,
        total_verification_requests=db.scalar(select(func.count(CertificateVerificationRequest.id))) or 0,
        pending_revocation_requests=(
            db.scalar(
                select(func.count(CertificateRevocation.id)).where(
                    CertificateRevocation.request_status == RevocationRequestStatus.PENDING_ADMIN_APPROVAL
                )
            )
            or 0
        ),
        certificates_by_institution=[
            {"institution_name": r[0], "institution_code": r[1], "count": r[2]} for r in by_inst_rows
        ],
        certificates_by_type=[{"certificate_type": r[0].value, "count": r[1]} for r in by_type_rows],
        recent_certificates=recent_list,
    )


@router.get("/institutions", response_model=AdminInstitutionListResponse)
def list_all_institutions(
    status_filter: InstitutionStatus | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100),
    _: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> AdminInstitutionListResponse:
    base_stmt = select(Institution)
    if status_filter:
        base_stmt = base_stmt.where(Institution.status == status_filter)
    if search and search.strip():
        q = f"%{search.strip()}%"
        base_stmt = base_stmt.where(
            or_(
                Institution.name.ilike(q),
                Institution.institution_code.ilike(q),
                Institution.registration_number.ilike(q),
                Institution.city.ilike(q),
            )
        )

    total = db.scalar(select(func.count()).select_from(base_stmt.subquery())) or 0
    rows = list(
        db.scalars(
            base_stmt.order_by(Institution.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )

    items: list[AdminInstitutionListItem] = []
    for inst in rows:
        primary_rep = db.scalar(
            select(InstitutionRepresentative)
            .where(InstitutionRepresentative.institution_id == inst.id)
            .order_by(InstitutionRepresentative.is_primary.desc(), InstitutionRepresentative.created_at.asc())
        )
        docs_count = (
            db.scalar(
                select(func.count(InstitutionDocument.id)).where(InstitutionDocument.institution_id == inst.id)
            )
            or 0
        )
        reps_count = (
            db.scalar(
                select(func.count(InstitutionRepresentative.id)).where(
                    InstitutionRepresentative.institution_id == inst.id
                )
            )
            or 0
        )
        items.append(
            AdminInstitutionListItem(
                institution=InstitutionRead.model_validate(inst),
                primary_representative=RepresentativeRead.model_validate(primary_rep) if primary_rep else None,
                documents_count=docs_count,
                representatives_count=reps_count,
            )
        )

    counts = {
        "total": db.scalar(select(func.count(Institution.id))) or 0,
        "PENDING": db.scalar(select(func.count(Institution.id)).where(Institution.status == InstitutionStatus.PENDING))
        or 0,
        "UNDER_REVIEW": db.scalar(
            select(func.count(Institution.id)).where(Institution.status == InstitutionStatus.UNDER_REVIEW)
        )
        or 0,
        "APPROVED": db.scalar(select(func.count(Institution.id)).where(Institution.status == InstitutionStatus.APPROVED))
        or 0,
        "REJECTED": db.scalar(select(func.count(Institution.id)).where(Institution.status == InstitutionStatus.REJECTED))
        or 0,
        "SUSPENDED": db.scalar(
            select(func.count(Institution.id)).where(Institution.status == InstitutionStatus.SUSPENDED)
        )
        or 0,
    }

    return AdminInstitutionListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        counts=counts,
    )


@router.get("/institutions/{institution_id}", response_model=AdminInstitutionDossierRead)
def get_institution_dossier(
    institution_id: uuid.UUID,
    _: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> AdminInstitutionDossierRead:
    inst = get_institution_or_404(db, institution_id)
    reps = list(
        db.scalars(
            select(InstitutionRepresentative)
            .where(InstitutionRepresentative.institution_id == inst.id)
            .order_by(InstitutionRepresentative.is_primary.desc(), InstitutionRepresentative.created_at.asc())
        )
    )
    docs = list(
        db.scalars(
            select(InstitutionDocument)
            .where(InstitutionDocument.institution_id == inst.id)
            .order_by(InstitutionDocument.created_at.desc())
        )
    )
    history = list(
        db.scalars(
            select(InstitutionVerificationHistory)
            .where(InstitutionVerificationHistory.institution_id == inst.id)
            .order_by(InstitutionVerificationHistory.created_at.desc())
        )
    )
    return AdminInstitutionDossierRead(
        institution=InstitutionRead.model_validate(inst),
        representatives=[RepresentativeRead.model_validate(r) for r in reps],
        documents=[InstitutionDocumentRead.model_validate(d) for d in docs],
        verification_history=[VerificationHistoryRead.model_validate(h) for h in history],
    )


@router.get("/institutions/{institution_id}/documents/{doc_id}")
def admin_access_institution_document(
    institution_id: uuid.UUID,
    doc_id: uuid.UUID,
    request: Request,
    download: bool = Query(default=False),
    admin_user: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
):
    doc = db.get(InstitutionDocument, doc_id)
    if not doc or doc.institution_id != institution_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    file_path = resolve_stored_document_path(doc.storage_relative_path)
    record_audit_log(
        db,
        action="ADMIN_DOCUMENT_ACCESSED",
        entity_type="institution_document",
        entity_id=doc.id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.value,
        metadata={"institution_id": str(institution_id), "download": download},
        request=request,
    )
    db.commit()

    disposition = "attachment" if download else "inline"
    return FileResponse(
        path=file_path,
        media_type=doc.mime_type,
        headers={"Content-Disposition": f'{disposition}; filename="{doc.original_filename}"'},
    )


@router.patch("/institutions/{institution_id}/review", response_model=InstitutionRead)
def mark_institution_under_review(
    institution_id: uuid.UUID,
    request: Request,
    admin_user: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> Institution:
    inst = get_institution_or_404(db, institution_id)
    return transition_institution_status(
        db,
        institution=inst,
        target_status=InstitutionStatus.UNDER_REVIEW,
        admin_user=admin_user,
        reason="Application opened for administrative review.",
        request=request,
    )


@router.post("/institutions/{institution_id}/request-corrections", response_model=InstitutionRead)
def request_corrections(
    institution_id: uuid.UUID,
    payload: InstitutionTrustDecision,
    request: Request,
    admin_user: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> Institution:
    inst = get_institution_or_404(db, institution_id)
    return request_institution_corrections(
        db,
        institution=inst,
        admin_user=admin_user,
        remarks=payload.reason,
        request=request,
    )


@router.post("/institutions/{institution_id}/approve", response_model=InstitutionRead)
def approve_institution(
    institution_id: uuid.UUID,
    request: Request,
    payload: InstitutionTrustDecision | None = None,
    admin_user: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> Institution:
    inst = get_institution_or_404(db, institution_id)
    return transition_institution_status(
        db,
        institution=inst,
        target_status=InstitutionStatus.APPROVED,
        admin_user=admin_user,
        reason=payload.reason if payload else "Approved for CertiChain credential issuance.",
        request=request,
    )


@router.post("/institutions/{institution_id}/reject", response_model=InstitutionRead)
def reject_institution(
    institution_id: uuid.UUID,
    payload: InstitutionTrustDecision,
    request: Request,
    admin_user: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> Institution:
    inst = get_institution_or_404(db, institution_id)
    return transition_institution_status(
        db,
        institution=inst,
        target_status=InstitutionStatus.REJECTED,
        admin_user=admin_user,
        reason=payload.reason,
        request=request,
    )


@router.post("/institutions/{institution_id}/suspend", response_model=InstitutionRead)
def suspend_institution(
    institution_id: uuid.UUID,
    payload: InstitutionTrustDecision,
    request: Request,
    admin_user: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> Institution:
    inst = get_institution_or_404(db, institution_id)
    return transition_institution_status(
        db,
        institution=inst,
        target_status=InstitutionStatus.SUSPENDED,
        admin_user=admin_user,
        reason=payload.reason,
        request=request,
    )


@router.post("/institutions/{institution_id}/reactivate", response_model=InstitutionRead)
def reactivate_institution(
    institution_id: uuid.UUID,
    payload: InstitutionTrustDecision,
    request: Request,
    admin_user: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> Institution:
    inst = get_institution_or_404(db, institution_id)
    return transition_institution_status(
        db,
        institution=inst,
        target_status=InstitutionStatus.APPROVED,
        admin_user=admin_user,
        reason=payload.reason,
        request=request,
    )


@router.get("/revocation-requests", response_model=list[RevocationRequestRead])
def list_revocation_requests(
    _: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> list[CertificateRevocation]:
    stmt = select(CertificateRevocation).order_by(CertificateRevocation.created_at.desc())
    return list(db.scalars(stmt))


@router.post("/revocation-requests/{revocation_id}/approve", response_model=RevocationRequestRead)
def approve_revocation_request(
    revocation_id: uuid.UUID,
    payload: InstitutionTrustDecision,
    request: Request,
    admin_user: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> CertificateRevocation:
    rev = db.get(CertificateRevocation, revocation_id)
    if not rev:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Revocation request not found.")
    if rev.request_status != RevocationRequestStatus.PENDING_ADMIN_APPROVAL:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Revocation request already finalized.")

    cert = db.get(Certificate, rev.certificate_id)
    if cert:
        cert.status = CertificateStatus.REVOKED
        if cert.credential_origin == CredentialOrigin.LEGACY_INSTITUTION_VERIFIED:
            legacy_req = db.scalar(
                select(CertificateVerificationRequest).where(
                    CertificateVerificationRequest.resulting_certificate_id == cert.id
                )
            )
            if legacy_req and legacy_req.status != VerificationRequestStatus.REVOKED:
                prev_st = legacy_req.status.value
                legacy_req.status = VerificationRequestStatus.REVOKED
                db.add(
                    LegacyVerificationAuditLog(
                        verification_request_id=legacy_req.id,
                        actor_user_id=admin_user.id,
                        actor_role=admin_user.role.value,
                        action="LEGACY_CERTIFICATE_REVOKED",
                        previous_status=prev_st,
                        new_status=VerificationRequestStatus.REVOKED.value,
                        remarks=payload.reason,
                    )
                )

    now = datetime.now(timezone.utc)
    rev.request_status = RevocationRequestStatus.APPROVED
    rev.reviewed_by_user_id = admin_user.id
    rev.review_notes = payload.reason
    rev.reviewed_at = now
    rev.revoked_at = now

    record_audit_log(
        db,
        action="REVOCATION_REQUEST_APPROVED",
        entity_type="certificate_revocation",
        entity_id=rev.id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.value,
        metadata={"certificate_id": str(rev.certificate_id), "notes": payload.reason},
        request=request,
    )
    db.commit()
    db.refresh(rev)
    return rev


@router.post("/revocation-requests/{revocation_id}/reject", response_model=RevocationRequestRead)
def reject_revocation_request(
    revocation_id: uuid.UUID,
    payload: InstitutionTrustDecision,
    request: Request,
    admin_user: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> CertificateRevocation:
    rev = db.get(CertificateRevocation, revocation_id)
    if not rev:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Revocation request not found.")
    if rev.request_status != RevocationRequestStatus.PENDING_ADMIN_APPROVAL:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Revocation request already finalized.")

    rev.request_status = RevocationRequestStatus.REJECTED
    rev.reviewed_by_user_id = admin_user.id
    rev.review_notes = payload.reason
    rev.reviewed_at = datetime.now(timezone.utc)

    record_audit_log(
        db,
        action="REVOCATION_REQUEST_REJECTED",
        entity_type="certificate_revocation",
        entity_id=rev.id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.value,
        metadata={"certificate_id": str(rev.certificate_id), "notes": payload.reason},
        request=request,
    )
    db.commit()
    db.refresh(rev)
    return rev


@router.post(
    "/certificates/{certificate_id}/emergency-revoke",
    response_model=RevocationRequestRead,
    status_code=status.HTTP_201_CREATED,
)
def emergency_revoke_certificate(
    certificate_id: uuid.UUID,
    payload: InstitutionTrustDecision,
    request: Request,
    admin_user: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> CertificateRevocation:
    cert = db.get(Certificate, certificate_id)
    if not cert:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Certificate not found.")

    now = datetime.now(timezone.utc)
    cert.status = CertificateStatus.REVOKED
    if cert.credential_origin == CredentialOrigin.LEGACY_INSTITUTION_VERIFIED:
        legacy_req = db.scalar(
            select(CertificateVerificationRequest).where(
                CertificateVerificationRequest.resulting_certificate_id == cert.id
            )
        )
        if legacy_req and legacy_req.status != VerificationRequestStatus.REVOKED:
            prev_st = legacy_req.status.value
            legacy_req.status = VerificationRequestStatus.REVOKED
            db.add(
                LegacyVerificationAuditLog(
                    verification_request_id=legacy_req.id,
                    actor_user_id=admin_user.id,
                    actor_role=admin_user.role.value,
                    action="LEGACY_CERTIFICATE_EMERGENCY_REVOKED",
                    previous_status=prev_st,
                    new_status=VerificationRequestStatus.REVOKED.value,
                    remarks=payload.reason,
                )
            )
    rev = CertificateRevocation(
        certificate_id=cert.id,
        requested_by_user_id=admin_user.id,
        institution_status_at_request="EMERGENCY_ADMIN_OVERRIDE",
        reason=payload.reason,
        request_status=RevocationRequestStatus.APPROVED,
        requires_admin_approval=False,
        is_emergency_admin_action=True,
        reviewed_by_user_id=admin_user.id,
        review_notes=payload.reason,
        reviewed_at=now,
        revoked_at=now,
    )
    db.add(rev)
    db.flush()

    record_audit_log(
        db,
        action="EMERGENCY_CERTIFICATE_REVOKED",
        entity_type="certificate",
        entity_id=cert.id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.value,
        metadata={"reason": payload.reason},
        request=request,
    )
    db.commit()
    db.refresh(rev)
    return rev


@router.get("/system-health")
def get_admin_system_health(
    _: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> dict:
    db_connected = False
    try:
        db.execute(text("SELECT 1"))
        db_connected = True
    except Exception:
        db_connected = False

    storage_dir = Path(settings.STORAGE_BASE_DIR).resolve()
    storage_dir.mkdir(parents=True, exist_ok=True)
    disk = shutil.disk_usage(storage_dir)

    clamav = ping_clamav()
    smtp = check_smtp_connectivity()
    blockchain = inspect_blockchain_health(db, create_reset_record=False)

    scan_counts = {
        "clean": db.scalar(select(func.count(FileScanRecord.id)).where(FileScanRecord.scan_status == "CLEAN")) or 0,
        "quarantined": db.scalar(select(func.count(FileScanRecord.id)).where(FileScanRecord.scan_status == "QUARANTINED")) or 0,
        "unavailable": db.scalar(
            select(func.count(FileScanRecord.id)).where(
                FileScanRecord.scan_status.in_(["SCANNER_UNAVAILABLE", "SCAN_TIMEOUT"])
            )
        )
        or 0,
    }
    email_counts = {
        "sent": db.scalar(select(func.count(EmailDeliveryLog.id)).where(EmailDeliveryLog.status == "SENT")) or 0,
        "queued": db.scalar(select(func.count(EmailDeliveryLog.id)).where(EmailDeliveryLog.status == "QUEUED")) or 0,
        "failed": db.scalar(select(func.count(EmailDeliveryLog.id)).where(EmailDeliveryLog.status == "FAILED")) or 0,
    }
    recent_emails = [
        {
            "id": str(e.id),
            "recipient_email": e.recipient_email,
            "subject": e.subject,
            "template_name": e.template_name,
            "status": e.status,
            "attempts": e.attempts,
            "last_error": e.last_error,
            "sent_at": e.sent_at.isoformat() if e.sent_at else None,
            "created_at": e.created_at.isoformat() if e.created_at else None,
        }
        for e in db.scalars(select(EmailDeliveryLog).order_by(EmailDeliveryLog.created_at.desc()).limit(10))
    ]
    batch_counts = {
        "queued": db.scalar(
            select(func.count(CertificateIssuanceBatch.id)).where(
                CertificateIssuanceBatch.status == BatchProcessingStatus.QUEUED
            )
        )
        or 0,
        "processing": db.scalar(
            select(func.count(CertificateIssuanceBatch.id)).where(
                CertificateIssuanceBatch.status == BatchProcessingStatus.PROCESSING
            )
        )
        or 0,
        "failed": db.scalar(
            select(func.count(CertificateIssuanceBatch.id)).where(
                CertificateIssuanceBatch.status == BatchProcessingStatus.FAILED
            )
        )
        or 0,
    }

    pool = engine.pool
    return {
        "environment": settings.APP_ENV,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "database": {
            "connected": db_connected,
            "pool_size": getattr(pool, "size", lambda: None)(),
            "checked_out": getattr(pool, "checkedout", lambda: None)(),
        },
        "storage": {
            "writable": storage_dir.is_dir(),
            "free_gb": round(disk.free / (1024**3), 2),
            "used_pct": round((disk.used / disk.total) * 100, 1) if disk.total else 0,
        },
        "blockchain": blockchain,
        "malware_scanner": clamav,
        "scan_counts": scan_counts,
        "email_service": smtp,
        "email_counts": email_counts,
        "recent_emails": recent_emails,
        "batch_worker": batch_counts,
    }


@router.post("/system-health/process-email-queue")
def admin_flush_email_queue(
    _: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> dict:
    processed = process_email_queue(db, limit=25)
    return {"processed": processed}
