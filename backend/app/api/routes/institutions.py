from datetime import datetime, timezone
import hashlib
from pathlib import Path
import secrets
import uuid
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_institution, get_current_user, require_roles
from app.database.session import get_db
from app.models.enums import (
    DocumentVerificationStatus,
    InstitutionDocumentType,
    InstitutionStatus,
    NotificationType,
    RepresentativeInvitationStatus,
    UserRole,
)
from app.models.institution import (
    Institution,
    InstitutionDocument,
    InstitutionRepresentative,
    InstitutionVerificationHistory,
)
from app.models.user import User
from app.schemas.institution import (
    InstitutionDocumentRead,
    InstitutionIssuanceCapabilityRead,
    InstitutionProfileUpdate,
    InstitutionRead,
    InstitutionResubmitRequest,
    RepresentativeCreate,
    RepresentativeInviteResponse,
    RepresentativeRead,
    RepresentativeUpdate,
    VerificationHistoryRead,
)
from app.core.config import settings
from app.services.audit_service import record_audit_log
from app.services.email_service import queue_email
from app.services.institution_service import resubmit_institution_application
from app.services.notification_service import create_notification
from app.services.storage_service import resolve_stored_document_path, save_image_asset, save_institution_document

router = APIRouter(prefix="/institutions", tags=["Institutions"])


@router.get("/approved/public", response_model=list[InstitutionRead])
def list_approved_institutions(db: Session = Depends(get_db)) -> list[Institution]:
    stmt = (
        select(Institution)
        .where(Institution.status == InstitutionStatus.APPROVED)
        .order_by(Institution.name.asc())
    )
    return list(db.scalars(stmt))


@router.get("/me", response_model=InstitutionRead)
def get_own_institution(
    institution: Institution = Depends(get_current_institution),
) -> Institution:
    return institution


@router.post("/me/branding/{asset_type}")
async def upload_institution_branding(
    asset_type: str,
    file: UploadFile = File(...),
    institution: Institution = Depends(get_current_institution),
    db: Session = Depends(get_db),
) -> dict:
    if asset_type not in ("logo", "seal", "signature"):
        raise HTTPException(status_code=400, detail="asset_type must be logo, seal, or signature.")
    rel_path = await save_image_asset(
        sub_folder=Path("branding") / str(institution.id),
        upload=file,
        db=db,
        entity_type=f"institution_{asset_type}",
        institution_id=institution.id,
        uploaded_by_user_id=institution.owner_user_id,
    )
    setattr(institution, f"{asset_type}_storage_path", rel_path)
    db.commit()
    return {"asset_type": asset_type, "uploaded": True}


@router.get("/me/branding/{asset_type}")
def get_institution_branding(
    asset_type: str,
    institution: Institution = Depends(get_current_institution),
) -> FileResponse:
    if asset_type not in ("logo", "seal", "signature"):
        raise HTTPException(status_code=400, detail="asset_type must be logo, seal, or signature.")
    rel_path = getattr(institution, f"{asset_type}_storage_path")
    if not rel_path:
        raise HTTPException(status_code=404, detail=f"No {asset_type} uploaded.")
    return FileResponse(path=resolve_stored_document_path(rel_path))


@router.put("/me", response_model=InstitutionRead)
def update_own_institution(
    payload: InstitutionProfileUpdate,
    request: Request,
    institution: Institution = Depends(get_current_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> Institution:
    if payload.wallet_address:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Direct wallet updates are disabled. Use the signed wallet ownership challenge workflow (/api/blockchain/wallet/challenge).",
        )

    for field in (
        "website_url",
        "affiliated_university",
        "year_of_establishment",
        "official_email",
        "contact_number",
        "accreditation_details",
        "address_line",
        "state",
        "city",
        "postal_code",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(institution, field, val)

    record_audit_log(
        db,
        action="INSTITUTION_PROFILE_UPDATED",
        entity_type="institution",
        entity_id=institution.id,
        actor_user_id=current_user.id,
        actor_role=current_user.role.value,
        metadata={"institution_id": str(institution.id)},
        request=request,
    )
    db.commit()
    db.refresh(institution)
    return institution


@router.put("/me/resubmit", response_model=InstitutionRead)
def resubmit_own_institution(
    payload: InstitutionResubmitRequest,
    request: Request,
    institution: Institution = Depends(get_current_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> Institution:
    return resubmit_institution_application(
        db,
        institution=institution,
        actor_user=current_user,
        payload=payload,
        request=request,
    )


@router.get("/me/verification-history", response_model=list[VerificationHistoryRead])
def get_own_verification_history(
    institution: Institution = Depends(get_current_institution),
    db: Session = Depends(get_db),
) -> list[InstitutionVerificationHistory]:
    stmt = (
        select(InstitutionVerificationHistory)
        .where(InstitutionVerificationHistory.institution_id == institution.id)
        .order_by(InstitutionVerificationHistory.created_at.desc())
    )
    return list(db.scalars(stmt))


@router.get("/me/issuance-capability", response_model=InstitutionIssuanceCapabilityRead)
def get_issuance_capability(
    institution: Institution = Depends(get_current_institution),
) -> InstitutionIssuanceCapabilityRead:
    can_issue = institution.status == InstitutionStatus.APPROVED and institution.can_issue_certificates
    can_req_revocation = institution.status in (InstitutionStatus.APPROVED, InstitutionStatus.SUSPENDED)
    if institution.status == InstitutionStatus.APPROVED:
        msg = "Institution is APPROVED and authorized to issue certificates on CertiChain."
    elif institution.status == InstitutionStatus.SUSPENDED:
        msg = (
            "Institution is SUSPENDED: new certificate issuance is blocked, previously issued certificates remain "
            "valid unless revoked, and revocation requests for existing certificates are permitted."
        )
    else:
        msg = f"Institution status is {institution.status.value}: certificate issuance is disabled."

    return InstitutionIssuanceCapabilityRead(
        institution_id=institution.id,
        status=institution.status,
        can_issue_new_certificates=can_issue,
        can_request_revocation_of_existing=can_req_revocation,
        message=msg,
    )


@router.post("/me/documents", response_model=InstitutionDocumentRead, status_code=status.HTTP_201_CREATED)
async def upload_institution_document(
    request: Request,
    document_type: InstitutionDocumentType = Form(...),
    file: UploadFile = File(...),
    institution: Institution = Depends(get_current_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> InstitutionDocument:
    saved = await save_institution_document(
        institution_id=institution.id,
        upload=file,
        db=db,
        uploaded_by_user_id=current_user.id,
    )
    doc = InstitutionDocument(
        institution_id=institution.id,
        uploaded_by_user_id=current_user.id,
        document_type=document_type,
        original_filename=saved["original_filename"],
        stored_filename=saved["stored_filename"],
        storage_relative_path=saved["storage_relative_path"],
        mime_type=saved["mime_type"],
        file_size_bytes=saved["file_size_bytes"],
        file_hash_sha256=saved["file_hash_sha256"],
        verification_status=DocumentVerificationStatus.SUBMITTED,
        malware_scan_status=saved["malware_scan_status"],
    )
    db.add(doc)
    db.flush()

    record_audit_log(
        db,
        action="INSTITUTION_DOCUMENT_UPLOADED",
        entity_type="institution_document",
        entity_id=doc.id,
        actor_user_id=current_user.id,
        actor_role=current_user.role.value,
        metadata={
            "institution_id": str(institution.id),
            "document_type": document_type.value,
            "file_hash_sha256": doc.file_hash_sha256,
            "file_size_bytes": doc.file_size_bytes,
        },
        request=request,
    )
    db.commit()
    db.refresh(doc)
    return doc


@router.get("/me/documents", response_model=list[InstitutionDocumentRead])
def list_own_documents(
    institution: Institution = Depends(get_current_institution),
    db: Session = Depends(get_db),
) -> list[InstitutionDocument]:
    stmt = (
        select(InstitutionDocument)
        .where(InstitutionDocument.institution_id == institution.id)
        .order_by(InstitutionDocument.created_at.desc())
    )
    return list(db.scalars(stmt))


@router.get("/me/documents/{doc_id}")
def access_own_document(
    doc_id: uuid.UUID,
    request: Request,
    download: bool = Query(default=False),
    institution: Institution = Depends(get_current_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
):
    doc = db.get(InstitutionDocument, doc_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    if doc.institution_id != institution.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: document belongs to another institution.",
        )

    file_path = resolve_stored_document_path(doc.storage_relative_path)
    record_audit_log(
        db,
        action="INSTITUTION_DOCUMENT_ACCESSED",
        entity_type="institution_document",
        entity_id=doc.id,
        actor_user_id=current_user.id,
        actor_role=current_user.role.value,
        metadata={"institution_id": str(institution.id), "download": download},
        request=request,
    )
    db.commit()

    disposition = "attachment" if download else "inline"
    return FileResponse(
        path=file_path,
        media_type=doc.mime_type,
        headers={"Content-Disposition": f'{disposition}; filename="{doc.original_filename}"'},
    )


@router.get("/{institution_id}/documents/{doc_id}")
def access_institution_document_authorized(
    institution_id: uuid.UUID,
    doc_id: uuid.UUID,
    request: Request,
    download: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.get(InstitutionDocument, doc_id)
    if not doc or doc.institution_id != institution_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    if current_user.role == UserRole.SUPER_ADMIN:
        pass
    elif current_user.role == UserRole.INSTITUTION:
        inst = db.scalar(select(Institution).where(Institution.owner_user_id == current_user.id))
        rep = db.scalar(
            select(InstitutionRepresentative).where(
                InstitutionRepresentative.user_id == current_user.id,
                InstitutionRepresentative.institution_id == institution_id,
                InstitutionRepresentative.is_active.is_(True),
                InstitutionRepresentative.invitation_status == RepresentativeInvitationStatus.ACTIVE,
            )
        )
        if not ((inst and inst.id == institution_id) or rep):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: unauthorized document access attempt.",
            )
    else:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: insufficient role to access institutional documents.",
        )

    file_path = resolve_stored_document_path(doc.storage_relative_path)
    record_audit_log(
        db,
        action="INSTITUTION_DOCUMENT_ACCESSED",
        entity_type="institution_document",
        entity_id=doc.id,
        actor_user_id=current_user.id,
        actor_role=current_user.role.value,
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


@router.get("/me/representatives", response_model=list[RepresentativeRead])
def list_own_representatives(
    institution: Institution = Depends(get_current_institution),
    db: Session = Depends(get_db),
) -> list[InstitutionRepresentative]:
    stmt = (
        select(InstitutionRepresentative)
        .where(InstitutionRepresentative.institution_id == institution.id)
        .order_by(InstitutionRepresentative.is_primary.desc(), InstitutionRepresentative.created_at.asc())
    )
    return list(db.scalars(stmt))


@router.post("/me/representatives", response_model=RepresentativeInviteResponse, status_code=status.HTTP_201_CREATED)
def invite_or_add_representative(
    payload: RepresentativeCreate,
    request: Request,
    institution: Institution = Depends(get_current_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> RepresentativeInviteResponse:
    rep_email = payload.official_email.strip().lower()
    existing_rep = db.scalar(
        select(InstitutionRepresentative).where(
            InstitutionRepresentative.institution_id == institution.id,
            InstitutionRepresentative.official_email == rep_email,
            InstitutionRepresentative.is_active.is_(True),
        )
    )
    if existing_rep:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An active representative with this email already exists for your institution.",
        )

    existing_user = db.scalar(select(User).where(User.email == rep_email))
    if existing_user and existing_user.role != UserRole.INSTITUTION:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email belongs to a non-institution account.",
        )

    now = datetime.now(timezone.utc)
    raw_token = None
    token_hash = None
    inv_status = RepresentativeInvitationStatus.ACTIVE if existing_user else RepresentativeInvitationStatus.INVITED
    if not existing_user:
        raw_token = secrets.token_urlsafe(24)
        token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

    rep = InstitutionRepresentative(
        institution_id=institution.id,
        user_id=existing_user.id if existing_user else None,
        full_name=payload.full_name.strip(),
        designation=payload.designation.strip(),
        official_email=rep_email,
        phone=payload.phone.strip(),
        wallet_address=payload.wallet_address,
        is_primary=False,
        is_active=True,
        invitation_status=inv_status,
        invitation_token_hash=token_hash,
        invited_at=now,
        activated_at=now if existing_user else None,
    )
    db.add(rep)
    db.flush()

    if existing_user:
        create_notification(
            db,
            user_id=existing_user.id,
            institution_id=institution.id,
            notification_type=NotificationType.REPRESENTATIVE_INVITATION,
            title="Added as Authorized Representative",
            message=f"You have been linked as an authorized representative for {institution.name}.",
        )

    record_audit_log(
        db,
        action="INSTITUTION_REPRESENTATIVE_INVITED",
        entity_type="institution_representative",
        entity_id=rep.id,
        actor_user_id=current_user.id,
        actor_role=current_user.role.value,
        metadata={
            "institution_id": str(institution.id),
            "official_email": rep.official_email,
            "invitation_status": inv_status.value,
        },
        request=request,
    )
    email_delivery_status = "LINKED_TO_EXISTING_INSTITUTION_ACCOUNT"
    if raw_token:
        invite_url = f"{settings.FRONTEND_BASE_URL.rstrip('/')}/accept-invite?token={raw_token}"
        email_entry = queue_email(
            db,
            recipient_email=rep.official_email,
            subject=f"CertiChain Representative Invitation — {institution.name}",
            template_name="representative_invitation",
            greeting=f"Hello {rep.full_name},",
            body_lines=[
                f"{institution.name} has invited you as an authorized representative ({rep.designation}).",
                "Use the link below to activate your account and set your password.",
            ],
            cta_label="Activate Representative Account",
            cta_url=invite_url,
            related_entity_type="institution_representative",
            related_entity_id=rep.id,
        )
        email_delivery_status = email_entry.status

    db.commit()
    db.refresh(rep)

    return RepresentativeInviteResponse(
        representative=RepresentativeRead.model_validate(rep),
        activation_token=raw_token,
        email_delivery_status=email_delivery_status,
    )


@router.patch("/me/representatives/{rep_id}", response_model=RepresentativeRead)
def update_representative(
    rep_id: uuid.UUID,
    payload: RepresentativeUpdate,
    request: Request,
    institution: Institution = Depends(get_current_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> InstitutionRepresentative:
    rep = db.get(InstitutionRepresentative, rep_id)
    if not rep or rep.institution_id != institution.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Representative not found for your institution.",
        )

    if payload.is_active is False and rep.is_primary:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot deactivate the primary institution representative.",
        )

    if payload.designation is not None:
        rep.designation = payload.designation.strip()
    if payload.phone is not None:
        rep.phone = payload.phone.strip()
    if payload.is_active is not None:
        rep.is_active = payload.is_active
        if not payload.is_active:
            rep.invitation_status = RepresentativeInvitationStatus.DEACTIVATED
            rep.invitation_token_hash = None
        elif rep.user_id:
            rep.invitation_status = RepresentativeInvitationStatus.ACTIVE

    record_audit_log(
        db,
        action="INSTITUTION_REPRESENTATIVE_UPDATED",
        entity_type="institution_representative",
        entity_id=rep.id,
        actor_user_id=current_user.id,
        actor_role=current_user.role.value,
        metadata={
            "institution_id": str(institution.id),
            "is_active": rep.is_active,
            "invitation_status": rep.invitation_status.value,
        },
        request=request,
    )
    db.commit()
    db.refresh(rep)
    return rep


@router.delete("/me/representatives/{rep_id}")
def remove_representative(
    rep_id: uuid.UUID,
    request: Request,
    institution: Institution = Depends(get_current_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> dict:
    rep = db.get(InstitutionRepresentative, rep_id)
    if not rep or rep.institution_id != institution.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Representative not found for your institution.",
        )
    if rep.is_primary:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot remove the primary institution representative.",
        )

    rep_email = rep.official_email
    db.delete(rep)
    record_audit_log(
        db,
        action="INSTITUTION_REPRESENTATIVE_REMOVED",
        entity_type="institution_representative",
        entity_id=rep_id,
        actor_user_id=current_user.id,
        actor_role=current_user.role.value,
        metadata={"institution_id": str(institution.id), "official_email": rep_email},
        request=request,
    )
    db.commit()
    return {"message": "Representative removed."}


@router.get("/{institution_id}", response_model=InstitutionRead)
def get_institution_by_id(
    institution_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Institution:
    institution = db.get(Institution, institution_id)
    if not institution:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Institution not found.")

    if current_user.role == UserRole.SUPER_ADMIN:
        return institution
    if current_user.role == UserRole.INSTITUTION:
        if institution.owner_user_id == current_user.id:
            return institution
        rep = db.scalar(
            select(InstitutionRepresentative).where(
                InstitutionRepresentative.user_id == current_user.id,
                InstitutionRepresentative.institution_id == institution_id,
                InstitutionRepresentative.is_active.is_(True),
                InstitutionRepresentative.invitation_status == RepresentativeInvitationStatus.ACTIVE,
            )
        )
        if rep:
            return institution

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Access denied: you cannot view another institution's private profile.",
    )
