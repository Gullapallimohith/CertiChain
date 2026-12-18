from pathlib import Path
import secrets
import uuid
from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_institution, require_roles
from app.database.session import get_db
from app.models.certificate import Certificate
from app.models.enums import UserRole
from app.models.institution import Institution
from app.models.revocation import CertificateRevocation
from app.models.student import Student
from app.models.user import User
from app.schemas.blockchain import BlockchainTransactionRead
from app.schemas.revocation import (
    EmergencyRevokeRequest,
    RevocationDecisionRequest,
    RevocationDetailRead,
    RevocationGovernanceCreate,
    RevocationPrepareResponse,
    RevocationTxSubmitRequest,
)
from app.services.malware_service import scan_and_enforce_upload
from app.services.revocation_service import (
    admin_execute_emergency_revocation,
    admin_mark_revocation_under_review,
    admin_reject_revocation_request,
    create_revocation_request,
    prepare_institution_revocation_tx,
    submit_institution_revocation_tx,
    to_revocation_detail,
)
from app.services.storage_service import (
    ALLOWED_DOCUMENT_SPECS,
    _read_and_validate_upload,
    resolve_stored_document_path,
    write_private_bytes,
)

router = APIRouter(prefix="/revocations", tags=["Revocation Governance"])


@router.post("", response_model=RevocationDetailRead, status_code=status.HTTP_201_CREATED)
async def initiate_revocation_request(
    payload: RevocationGovernanceCreate,
    request: Request,
    institution: Institution = Depends(get_current_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> RevocationDetailRead:
    rev = await create_revocation_request(
        db,
        certificate_id=payload.certificate_id,
        institution=institution,
        actor_user=current_user,
        reason_code=payload.reason_code,
        reason=payload.reason,
        evidence_notes=payload.evidence_notes,
        request=request,
    )
    return to_revocation_detail(db, rev, mask_student=False)


@router.post("/{revocation_id}/evidence", response_model=RevocationDetailRead)
async def upload_revocation_evidence(
    revocation_id: uuid.UUID,
    file: UploadFile = File(...),
    institution: Institution = Depends(get_current_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> RevocationDetailRead:
    rev = db.get(CertificateRevocation, revocation_id)
    if not rev or rev.institution_id != institution.id:
        raise HTTPException(status_code=404, detail="Revocation request not found for this institution.")
    s_name, s_ext, s_mime, s_bytes = await _read_and_validate_upload(file, ALLOWED_DOCUMENT_SPECS)
    scan_and_enforce_upload(
        content=s_bytes,
        original_filename=s_name,
        mime_type=s_mime,
        entity_type="revocation_evidence",
        db=db,
        entity_id=rev.id,
        institution_id=institution.id,
        uploaded_by_user_id=current_user.id,
    )
    rel = Path("revocations") / str(institution.id) / f"ev_{secrets.token_hex(6)}{s_ext}"
    write_private_bytes(relative_path=rel, content=s_bytes, overwrite=False)
    rev.supporting_doc_path = rel.as_posix()
    rev.supporting_doc_filename = s_name
    db.commit()
    db.refresh(rev)
    return to_revocation_detail(db, rev, mask_student=False)


@router.get("", response_model=list[RevocationDetailRead])
def list_revocation_requests(
    status_filter: str | None = Query(default=None),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION, UserRole.SUPER_ADMIN, UserRole.STUDENT)),
    db: Session = Depends(get_db),
) -> list[RevocationDetailRead]:
    stmt = select(CertificateRevocation).order_by(CertificateRevocation.created_at.desc())
    if current_user.role == UserRole.INSTITUTION:
        inst = get_current_institution(current_user=current_user, db=db)
        stmt = stmt.where(CertificateRevocation.institution_id == inst.id)
    elif current_user.role == UserRole.STUDENT:
        stu_ids = list(db.scalars(select(Student.id).where(Student.user_id == current_user.id)))
        if not stu_ids:
            return []
        cert_ids = list(db.scalars(select(Certificate.id).where(Certificate.student_id.in_(stu_ids))))
        if not cert_ids:
            return []
        stmt = stmt.where(CertificateRevocation.certificate_id.in_(cert_ids))

    if status_filter and status_filter.strip():
        stmt = stmt.where(CertificateRevocation.request_status == status_filter.strip().upper())

    rows = list(db.scalars(stmt.limit(200)))
    mask_pii = current_user.role == UserRole.SUPER_ADMIN
    return [to_revocation_detail(db, r, mask_student=mask_pii) for r in rows]


@router.get("/{revocation_id}/evidence")
def download_revocation_evidence(
    revocation_id: uuid.UUID,
    current_user: User = Depends(require_roles(UserRole.INSTITUTION, UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> FileResponse:
    rev = db.get(CertificateRevocation, revocation_id)
    if not rev:
        raise HTTPException(status_code=404, detail="Revocation request not found.")
    if current_user.role == UserRole.INSTITUTION:
        inst = get_current_institution(current_user=current_user, db=db)
        if rev.institution_id != inst.id:
            raise HTTPException(status_code=403, detail="Cross-institution evidence access prohibited.")
    if not rev.supporting_doc_path:
        raise HTTPException(status_code=404, detail="No supporting evidence uploaded.")
    path = resolve_stored_document_path(rev.supporting_doc_path)
    return FileResponse(
        path=path,
        headers={"Content-Disposition": f'attachment; filename="{rev.supporting_doc_filename or "evidence.pdf"}"'},
    )


@router.post("/{revocation_id}/prepare-tx", response_model=RevocationPrepareResponse)
def prepare_revocation_blockchain_tx(
    revocation_id: uuid.UUID,
    institution: Institution = Depends(get_current_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> dict:
    rev = db.get(CertificateRevocation, revocation_id)
    if not rev or rev.institution_id != institution.id:
        raise HTTPException(status_code=404, detail="Revocation request not found for this institution.")
    return prepare_institution_revocation_tx(db, rev=rev, institution=institution, actor_user=current_user)


@router.post("/{revocation_id}/submit-tx", response_model=BlockchainTransactionRead)
def submit_revocation_blockchain_tx(
    revocation_id: uuid.UUID,
    payload: RevocationTxSubmitRequest,
    request: Request,
    institution: Institution = Depends(get_current_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> object:
    rev = db.get(CertificateRevocation, revocation_id)
    if not rev or rev.institution_id != institution.id:
        raise HTTPException(status_code=404, detail="Revocation request not found for this institution.")
    return submit_institution_revocation_tx(
        db,
        rev=rev,
        institution=institution,
        actor_user=current_user,
        tx_hash=payload.tx_hash,
        sender_wallet=payload.sender_wallet,
        request=request,
    )


@router.post("/admin/{revocation_id}/under-review", response_model=RevocationDetailRead)
def admin_review_revocation(
    revocation_id: uuid.UUID,
    request: Request,
    payload: RevocationDecisionRequest | None = None,
    admin_user: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> RevocationDetailRead:
    rev = db.get(CertificateRevocation, revocation_id)
    if not rev:
        raise HTTPException(status_code=404, detail="Revocation request not found.")
    updated = admin_mark_revocation_under_review(
        db,
        rev=rev,
        admin_user=admin_user,
        remarks=payload.remarks if payload else None,
        request=request,
    )
    return to_revocation_detail(db, updated, mask_student=True)


@router.post("/admin/{revocation_id}/reject", response_model=RevocationDetailRead)
def admin_reject_revocation(
    revocation_id: uuid.UUID,
    payload: RevocationDecisionRequest,
    request: Request,
    admin_user: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> RevocationDetailRead:
    rev = db.get(CertificateRevocation, revocation_id)
    if not rev:
        raise HTTPException(status_code=404, detail="Revocation request not found.")
    updated = admin_reject_revocation_request(
        db,
        rev=rev,
        admin_user=admin_user,
        remarks=payload.remarks,
        request=request,
    )
    return to_revocation_detail(db, updated, mask_student=True)


@router.post("/admin/{revocation_id}/approve-and-execute", response_model=RevocationDetailRead)
def admin_approve_and_execute_revocation(
    revocation_id: uuid.UUID,
    payload: RevocationDecisionRequest,
    request: Request,
    admin_user: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> RevocationDetailRead:
    rev = db.get(CertificateRevocation, revocation_id)
    if not rev:
        raise HTTPException(status_code=404, detail="Revocation request not found.")
    from app.models.enums import RevocationReasonCode

    try:
        rc = RevocationReasonCode(rev.reason_code)
    except ValueError:
        rc = RevocationReasonCode.OTHER_AUTHORIZED_REASON

    updated = admin_execute_emergency_revocation(
        db,
        certificate_id=rev.certificate_id,
        admin_user=admin_user,
        reason_code=rc,
        reason=payload.remarks,
        evidence_notes=rev.evidence_notes,
        revocation_id=rev.id,
        request=request,
    )
    return to_revocation_detail(db, updated, mask_student=True)


@router.post("/admin/certificates/{certificate_id}/emergency", response_model=RevocationDetailRead)
def admin_direct_emergency_revoke(
    certificate_id: uuid.UUID,
    payload: EmergencyRevokeRequest,
    request: Request,
    admin_user: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> RevocationDetailRead:
    updated = admin_execute_emergency_revocation(
        db,
        certificate_id=certificate_id,
        admin_user=admin_user,
        reason_code=payload.reason_code,
        reason=payload.reason,
        evidence_notes=payload.evidence_notes,
        request=request,
    )
    return to_revocation_detail(db, updated, mask_student=True)
