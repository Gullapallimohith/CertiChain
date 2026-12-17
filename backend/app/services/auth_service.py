from datetime import datetime, timezone
import hashlib
from fastapi import HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import create_access_token, hash_password, verify_password
from app.models.enums import (
    InstitutionStatus,
    NotificationType,
    RepresentativeInvitationStatus,
    UserRole,
)
from app.models.institution import (
    Institution,
    InstitutionRepresentative,
    InstitutionVerificationHistory,
)
from app.models.user import RevokedToken, User
from app.schemas.auth import (
    AcceptRepresentativeInviteRequest,
    InstitutionRegisterRequest,
    InstitutionRegisterResponse,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserSummary,
)
from app.services.audit_service import record_audit_log
from app.services.notification_service import create_notification, notify_super_admins


def _resolve_user_institution(db: Session, user: User) -> Institution | None:
    if user.role != UserRole.INSTITUTION:
        return None
    inst = db.scalar(select(Institution).where(Institution.owner_user_id == user.id))
    if inst:
        return inst
    rep = db.scalar(
        select(InstitutionRepresentative).where(
            InstitutionRepresentative.user_id == user.id,
            InstitutionRepresentative.is_active.is_(True),
            InstitutionRepresentative.invitation_status == RepresentativeInvitationStatus.ACTIVE,
        )
    )
    return db.get(Institution, rep.institution_id) if rep else None


def _build_user_summary(db: Session, user: User) -> UserSummary:
    inst = _resolve_user_institution(db, user)
    return UserSummary(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        is_active=user.is_active,
        last_login_at=user.last_login_at,
        institution_id=inst.id if inst else None,
        institution_status=inst.status if inst else None,
        can_issue_certificates=inst.can_issue_certificates if inst else None,
    )


def register_public_user(
    db: Session,
    payload: RegisterRequest,
    request: Request | None = None,
) -> UserSummary:
    normalized_email = payload.email.strip().lower()
    existing = db.scalar(select(User).where(User.email == normalized_email))
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = User(
        email=normalized_email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        role=payload.role,
        is_active=True,
    )
    db.add(user)
    db.flush()

    record_audit_log(
        db,
        action="USER_REGISTERED",
        entity_type="user",
        entity_id=user.id,
        actor_user_id=user.id,
        actor_role=user.role.value,
        metadata={"email": user.email, "role": user.role.value},
        request=request,
    )
    db.commit()
    db.refresh(user)
    return _build_user_summary(db, user)


def register_institution_account(
    db: Session,
    payload: InstitutionRegisterRequest,
    request: Request | None = None,
) -> InstitutionRegisterResponse:
    normalized_email = payload.rep_email.strip().lower()
    normalized_code = payload.institution_code.strip().upper()
    normalized_reg = payload.registration_number.strip()

    if db.scalar(select(User).where(User.email == normalized_email)):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered.")
    if db.scalar(select(Institution).where(Institution.institution_code == normalized_code)):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Institution code is already in use.")
    if db.scalar(select(Institution).where(Institution.registration_number == normalized_reg)):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Institution registration number is already registered.",
        )

    now = datetime.now(timezone.utc)
    user = User(
        email=normalized_email,
        password_hash=hash_password(payload.password),
        full_name=payload.rep_full_name.strip(),
        role=UserRole.INSTITUTION,
        is_active=True,
        last_login_at=now,
    )
    db.add(user)
    db.flush()

    institution = Institution(
        owner_user_id=user.id,
        name=payload.institution_name.strip(),
        institution_code=normalized_code,
        registration_number=normalized_reg,
        institution_type=payload.institution_type.strip(),
        affiliated_university=payload.affiliated_university.strip() if payload.affiliated_university else None,
        year_of_establishment=payload.year_of_establishment,
        official_email=(payload.official_email or payload.rep_email).strip().lower(),
        contact_number=(payload.contact_number or payload.rep_phone).strip(),
        accreditation_details=payload.accreditation_details.strip() if payload.accreditation_details else None,
        address_line=payload.address_line.strip() if payload.address_line else None,
        country=payload.country.strip(),
        state=payload.state.strip() if payload.state else None,
        city=payload.city.strip() if payload.city else None,
        postal_code=payload.postal_code.strip() if payload.postal_code else None,
        official_domain=payload.official_domain.strip().lower(),
        website_url=payload.website_url.strip() if payload.website_url else None,
        status=InstitutionStatus.PENDING,
        can_issue_certificates=False,
        correction_requested=False,
        accreditation_disclaimer_accepted=payload.accreditation_disclaimer_accepted,
    )
    db.add(institution)
    db.flush()

    representative = InstitutionRepresentative(
        institution_id=institution.id,
        user_id=user.id,
        full_name=payload.rep_full_name.strip(),
        designation=payload.rep_designation.strip(),
        official_email=normalized_email,
        phone=payload.rep_phone.strip(),
        is_primary=True,
        is_active=True,
        invitation_status=RepresentativeInvitationStatus.ACTIVE,
        activated_at=now,
    )
    db.add(representative)

    db.add(
        InstitutionVerificationHistory(
            institution_id=institution.id,
            previous_status="NEW",
            new_status=InstitutionStatus.PENDING.value,
            action_type="SUBMITTED",
            actor_user_id=user.id,
            actor_name=user.full_name,
            remarks="Initial institutional registration submitted.",
        )
    )

    create_notification(
        db,
        user_id=user.id,
        institution_id=institution.id,
        notification_type=NotificationType.REGISTRATION_SUBMITTED,
        title="Institution Application Submitted",
        message=f"Application for {institution.name} is PENDING Super Admin review.",
    )
    notify_super_admins(
        db,
        notification_type=NotificationType.REGISTRATION_SUBMITTED,
        title="New Institution Registration",
        message=f"{institution.name} ({institution.institution_code}) submitted a registration for review.",
        institution_id=institution.id,
    )

    record_audit_log(
        db,
        action="INSTITUTION_REGISTERED",
        entity_type="institution",
        entity_id=institution.id,
        actor_user_id=user.id,
        actor_role=user.role.value,
        metadata={
            "institution_id": str(institution.id),
            "institution_code": institution.institution_code,
            "status": institution.status.value,
        },
        request=request,
    )
    db.commit()
    db.refresh(user)

    token, _, _ = create_access_token(subject=str(user.id), role=user.role.value)
    summary = _build_user_summary(db, user)
    return InstitutionRegisterResponse(
        access_token=token,
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        user=summary,
        id=user.id,
        institution_id=institution.id,
        institution_status=institution.status,
    )


def accept_representative_invite(
    db: Session,
    payload: AcceptRepresentativeInviteRequest,
    request: Request | None = None,
) -> TokenResponse:
    token_hash = hashlib.sha256(payload.token.strip().encode("utf-8")).hexdigest()
    rep = db.scalar(
        select(InstitutionRepresentative).where(
            InstitutionRepresentative.invitation_token_hash == token_hash,
            InstitutionRepresentative.invitation_status == RepresentativeInvitationStatus.INVITED,
            InstitutionRepresentative.is_active.is_(True),
        )
    )
    if not rep:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or already used representative invitation token.",
        )

    existing_user = db.scalar(select(User).where(User.email == rep.official_email.lower()))
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account already exists for this representative email.",
        )

    now = datetime.now(timezone.utc)
    user = User(
        email=rep.official_email.lower(),
        password_hash=hash_password(payload.password),
        full_name=rep.full_name,
        role=UserRole.INSTITUTION,
        is_active=True,
        last_login_at=now,
    )
    db.add(user)
    db.flush()

    rep.user_id = user.id
    rep.invitation_status = RepresentativeInvitationStatus.ACTIVE
    rep.invitation_token_hash = None
    rep.activated_at = now

    record_audit_log(
        db,
        action="REPRESENTATIVE_ACCOUNT_ACTIVATED",
        entity_type="institution_representative",
        entity_id=rep.id,
        actor_user_id=user.id,
        actor_role=user.role.value,
        metadata={"institution_id": str(rep.institution_id), "official_email": rep.official_email},
        request=request,
    )
    db.commit()
    db.refresh(user)

    token, _, _ = create_access_token(subject=str(user.id), role=user.role.value)
    return TokenResponse(
        access_token=token,
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        user=_build_user_summary(db, user),
    )


def authenticate_user(
    db: Session,
    payload: LoginRequest,
    request: Request | None = None,
) -> TokenResponse:
    normalized_email = payload.email.strip().lower()
    user = db.scalar(select(User).where(User.email == normalized_email))
    if not user or not verify_password(payload.password, user.password_hash):
        record_audit_log(
            db,
            action="USER_LOGIN_FAILED",
            entity_type="user",
            entity_id=user.id if user else None,
            actor_user_id=user.id if user else None,
            actor_role=user.role.value if user else None,
            metadata={"email": normalized_email},
            request=request,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This user account is deactivated.",
        )

    user.last_login_at = datetime.now(timezone.utc)
    token, _, _ = create_access_token(subject=str(user.id), role=user.role.value)

    record_audit_log(
        db,
        action="USER_LOGIN_SUCCESS",
        entity_type="user",
        entity_id=user.id,
        actor_user_id=user.id,
        actor_role=user.role.value,
        request=request,
    )
    db.commit()
    db.refresh(user)

    return TokenResponse(
        access_token=token,
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        user=_build_user_summary(db, user),
    )


def revoke_token_jti(
    db: Session,
    *,
    jti: str,
    user: User,
    exp_timestamp: int,
    request: Request | None = None,
) -> None:
    if not db.scalar(select(RevokedToken).where(RevokedToken.jti == jti)):
        expires_at = datetime.fromtimestamp(exp_timestamp, tz=timezone.utc)
        db.add(RevokedToken(jti=jti, user_id=user.id, expires_at=expires_at))

    record_audit_log(
        db,
        action="USER_LOGOUT",
        entity_type="user",
        entity_id=user.id,
        actor_user_id=user.id,
        actor_role=user.role.value,
        request=request,
    )
    db.commit()


def get_user_summary(db: Session, user: User) -> UserSummary:
    return _build_user_summary(db, user)
