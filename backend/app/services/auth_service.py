from datetime import datetime, timedelta, timezone
import hashlib
import secrets
import uuid
from fastapi import HTTPException, Request, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import (
    create_access_token,
    get_recent_auth_remaining_seconds,
    hash_opaque_token,
    hash_password,
    verify_password,
)
from app.i18n.languages import normalize_language_code
from app.i18n.themes import normalize_theme_mode
from app.i18n.translator import resolve_request_language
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
from app.models.user import PasswordResetToken, RefreshToken, RevokedToken, User, UserOAuthIdentity
from app.schemas.auth import (
    AcceptRepresentativeInviteRequest,
    ChangePasswordRequest,
    InstitutionRegisterRequest,
    InstitutionRegisterResponse,
    LoginRequest,
    ReauthenticateRequest,
    RegisterRequest,
    SetLocalPasswordRequest,
    TokenResponse,
    UserSummary,
)
from app.services.audit_service import record_audit_log
from app.services.email_service import queue_email
from app.services.mfa_service import verify_user_mfa_factor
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
    connected_providers = list(
        db.scalars(
            select(UserOAuthIdentity.provider)
            .where(UserOAuthIdentity.user_id == user.id)
            .order_by(UserOAuthIdentity.provider.asc())
        )
    )
    return UserSummary(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        is_active=user.is_active,
        preferred_language=user.preferred_language or "en",
        preferred_theme=normalize_theme_mode(getattr(user, "preferred_theme", None)),
        totp_enabled=bool(user.totp_enabled),
        has_password=bool(user.password_hash),
        connected_providers=connected_providers,
        last_login_at=user.last_login_at,
        institution_id=inst.id if inst else None,
        institution_status=inst.status if inst else None,
        can_issue_certificates=inst.can_issue_certificates if inst else None,
    )


def _issue_refresh_token(
    db: Session,
    *,
    user: User,
    family_id: uuid.UUID | None = None,
    request: Request | None = None,
) -> tuple[str, RefreshToken]:
    raw_token = secrets.token_urlsafe(48)
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(days=max(1, settings.REFRESH_TOKEN_EXPIRE_DAYS))
    row = RefreshToken(
        user_id=user.id,
        token_hash=hash_opaque_token(raw_token),
        family_id=family_id or uuid.uuid4(),
        expires_at=expires_at,
        ip_address=request.client.host if request and request.client else None,
        user_agent=(request.headers.get("user-agent") or "")[:255] if request else None,
    )
    db.add(row)
    db.flush()
    return raw_token, row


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

    preferred_lang = (
        normalize_language_code(payload.preferred_language)
        if payload.preferred_language
        else resolve_request_language(request)
    )
    preferred_theme = normalize_theme_mode(payload.preferred_theme)
    user = User(
        email=normalized_email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        role=payload.role,
        is_active=True,
        preferred_language=preferred_lang,
        preferred_theme=preferred_theme,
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
    preferred_lang = (
        normalize_language_code(payload.preferred_language)
        if payload.preferred_language
        else resolve_request_language(request)
    )
    preferred_theme = normalize_theme_mode(payload.preferred_theme)
    user = User(
        email=normalized_email,
        password_hash=hash_password(payload.password),
        full_name=payload.rep_full_name.strip(),
        role=UserRole.INSTITUTION,
        is_active=True,
        preferred_language=preferred_lang,
        preferred_theme=preferred_theme,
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

    token, _, _ = create_access_token(
        subject=str(user.id),
        role=user.role.value,
        token_version=user.token_version,
    )
    refresh_raw, _ = _issue_refresh_token(db, user=user, request=request)
    db.commit()
    db.refresh(user)

    summary = _build_user_summary(db, user)
    return InstitutionRegisterResponse(
        access_token=token,
        refresh_token=refresh_raw,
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
        preferred_language=resolve_request_language(request),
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
    token, _, _ = create_access_token(
        subject=str(user.id),
        role=user.role.value,
        token_version=user.token_version,
    )
    refresh_raw, _ = _issue_refresh_token(db, user=user, request=request)
    db.commit()
    db.refresh(user)

    return TokenResponse(
        access_token=token,
        refresh_token=refresh_raw,
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        user=_build_user_summary(db, user),
    )


def authenticate_user(
    db: Session,
    payload: LoginRequest,
    request: Request | None = None,
) -> TokenResponse:
    normalized_email = payload.email.strip().lower()
    now = datetime.now(timezone.utc)
    user = db.scalar(select(User).where(User.email == normalized_email))

    if user and user.locked_until:
        locked_until = user.locked_until if user.locked_until.tzinfo else user.locked_until.replace(tzinfo=timezone.utc)
        if locked_until > now:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Account temporarily locked due to repeated failed sign-in attempts. Try again later.",
            )

    if not user or not user.password_hash or not verify_password(payload.password, user.password_hash):
        if user:
            user.failed_login_attempts += 1
            if user.failed_login_attempts >= settings.MAX_FAILED_LOGIN_ATTEMPTS:
                user.locked_until = now + timedelta(minutes=settings.LOGIN_LOCKOUT_MINUTES)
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

    if user.role == UserRole.INSTITUTION and _resolve_user_institution(db, user) is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your institution representative access has been deactivated or suspended.",
        )

    if user.totp_enabled:
        factor_used = verify_user_mfa_factor(
            db,
            user=user,
            totp_code=payload.totp_code,
            recovery_code=payload.recovery_code,
        )
        record_audit_log(
            db,
            action="MFA_LOGIN_VERIFIED",
            entity_type="user",
            entity_id=user.id,
            actor_user_id=user.id,
            actor_role=user.role.value,
            metadata={"factor": factor_used},
            request=request,
        )

    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login_at = now
    token, _, _ = create_access_token(
        subject=str(user.id),
        role=user.role.value,
        token_version=user.token_version,
    )
    refresh_raw, _ = _issue_refresh_token(db, user=user, request=request)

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
        refresh_token=refresh_raw,
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        user=_build_user_summary(db, user),
    )


def refresh_session_token(
    db: Session,
    *,
    raw_refresh_token: str,
    request: Request | None = None,
) -> TokenResponse:
    now = datetime.now(timezone.utc)
    token_hash = hash_opaque_token(raw_refresh_token)
    stored = db.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash).with_for_update()
    )
    if not stored:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token.")

    if stored.revoked_at is not None:
        # Refresh token reuse detected — revoke entire session family
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == stored.family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token reuse detected. Session family revoked.",
        )

    expires_at = stored.expires_at if stored.expires_at.tzinfo else stored.expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        stored.revoked_at = now
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token has expired.")

    user = db.get(User, stored.user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account inactive.")

    if user.role == UserRole.INSTITUTION and _resolve_user_institution(db, user) is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Representative access deactivated.")

    new_refresh_raw, new_refresh_row = _issue_refresh_token(
        db,
        user=user,
        family_id=stored.family_id,
        request=request,
    )
    stored.revoked_at = now
    stored.replaced_by_id = new_refresh_row.id

    access_token, _, _ = create_access_token(
        subject=str(user.id),
        role=user.role.value,
        token_version=user.token_version,
    )
    db.commit()
    return TokenResponse(
        access_token=access_token,
        refresh_token=new_refresh_raw,
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        user=_build_user_summary(db, user),
    )


def revoke_token_jti(
    db: Session,
    *,
    jti: str,
    user: User,
    exp_timestamp: int,
    refresh_token: str | None = None,
    request: Request | None = None,
) -> None:
    if not db.scalar(select(RevokedToken).where(RevokedToken.jti == jti)):
        expires_at = datetime.fromtimestamp(exp_timestamp, tz=timezone.utc)
        db.add(RevokedToken(jti=jti, user_id=user.id, expires_at=expires_at))

    if refresh_token:
        rt_hash = hash_opaque_token(refresh_token)
        rt = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == rt_hash, RefreshToken.user_id == user.id))
        if rt and rt.revoked_at is None:
            rt.revoked_at = datetime.now(timezone.utc)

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


def revoke_all_user_sessions(db: Session, *, user: User, jti: str, exp_timestamp: int, request: Request | None = None) -> None:
    now = datetime.now(timezone.utc)
    user.token_version += 1
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    if not db.scalar(select(RevokedToken).where(RevokedToken.jti == jti)):
        db.add(RevokedToken(jti=jti, user_id=user.id, expires_at=datetime.fromtimestamp(exp_timestamp, tz=timezone.utc)))
    record_audit_log(
        db,
        action="USER_LOGOUT_ALL_SESSIONS",
        entity_type="user",
        entity_id=user.id,
        actor_user_id=user.id,
        actor_role=user.role.value,
        request=request,
    )
    db.commit()


def request_password_reset(db: Session, *, email: str, request: Request | None = None) -> None:
    normalized = email.strip().lower()
    user = db.scalar(select(User).where(User.email == normalized))
    if not user or not user.is_active:
        return

    raw_token = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    db.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=hash_opaque_token(raw_token),
            expires_at=now + timedelta(minutes=settings.PASSWORD_RESET_EXPIRE_MINUTES),
        )
    )
    reset_url = f"{settings.FRONTEND_BASE_URL.rstrip('/')}/reset-password?token={raw_token}"
    queue_email(
        db,
        recipient_email=user.email,
        subject="CertiChain Password Reset Request",
        template_name="password_reset",
        greeting=f"Hello {user.full_name},",
        body_lines=[
            "We received a request to reset your CertiChain account password.",
            f"This link expires in {settings.PASSWORD_RESET_EXPIRE_MINUTES} minutes and can only be used once.",
            "If you did not request this reset, you can safely ignore this message.",
        ],
        cta_label="Reset Password",
        cta_url=reset_url,
        related_entity_type="user",
        related_entity_id=user.id,
    )
    record_audit_log(
        db,
        action="PASSWORD_RESET_REQUESTED",
        entity_type="user",
        entity_id=user.id,
        actor_user_id=user.id,
        actor_role=user.role.value,
        request=request,
    )
    db.commit()


def confirm_password_reset(
    db: Session,
    *,
    raw_token: str,
    new_password: str,
    request: Request | None = None,
) -> None:
    now = datetime.now(timezone.utc)
    token_hash = hash_opaque_token(raw_token)
    entry = db.scalar(
        select(PasswordResetToken)
        .where(PasswordResetToken.token_hash == token_hash, PasswordResetToken.used_at.is_(None))
        .with_for_update()
    )
    if not entry:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or already used reset token.")
    expires_at = entry.expires_at if entry.expires_at.tzinfo else entry.expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Password reset token has expired.")

    user = db.get(User, entry.user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="User account unavailable.")

    entry.used_at = now
    user.password_hash = hash_password(new_password)
    user.failed_login_attempts = 0
    user.locked_until = None
    user.token_version += 1
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    record_audit_log(
        db,
        action="PASSWORD_RESET_COMPLETED",
        entity_type="user",
        entity_id=user.id,
        actor_user_id=user.id,
        actor_role=user.role.value,
        request=request,
    )
    db.commit()


def change_user_password(
    db: Session,
    *,
    user: User,
    payload: ChangePasswordRequest,
    request: Request | None = None,
) -> None:
    if not user.password_hash:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No local password is set on this account yet. Use Set Password instead.",
        )
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Current password is incorrect.")
    if user.totp_enabled:
        verify_user_mfa_factor(db, user=user, totp_code=payload.totp_code)

    now = datetime.now(timezone.utc)
    user.password_hash = hash_password(payload.new_password)
    user.token_version += 1
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    record_audit_log(
        db,
        action="USER_PASSWORD_CHANGED",
        entity_type="user",
        entity_id=user.id,
        actor_user_id=user.id,
        actor_role=user.role.value,
        request=request,
    )
    db.commit()


def set_local_password(
    db: Session,
    *,
    user: User,
    payload: SetLocalPasswordRequest,
    token_payload: dict,
    request: Request | None = None,
) -> TokenResponse:
    if user.password_hash:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A local password is already configured. Use Change Password instead.",
        )
    if get_recent_auth_remaining_seconds(token_payload, settings.RECENT_AUTH_WINDOW_SECONDS) <= 0:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="RECENT_AUTH_REQUIRED: Recent authentication is required before setting a local password.",
        )
    if user.totp_enabled:
        verify_user_mfa_factor(db, user=user, totp_code=payload.totp_code)

    now = datetime.now(timezone.utc)
    user.password_hash = hash_password(payload.new_password)
    user.token_version += 1
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    access_token, _, _ = create_access_token(
        subject=str(user.id),
        role=user.role.value,
        token_version=user.token_version,
        auth_method="password",
        auth_time=int(now.timestamp()),
    )
    refresh_raw, _ = _issue_refresh_token(db, user=user, request=request)
    record_audit_log(
        db,
        action="USER_LOCAL_PASSWORD_SET",
        entity_type="user",
        entity_id=user.id,
        actor_user_id=user.id,
        actor_role=user.role.value,
        request=request,
    )
    db.commit()
    db.refresh(user)
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_raw,
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        user=_build_user_summary(db, user),
    )


def reauthenticate_with_password(
    db: Session,
    *,
    user: User,
    payload: ReauthenticateRequest,
    request: Request | None = None,
) -> TokenResponse:
    now = datetime.now(timezone.utc)
    if not user.password_hash:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This account has no local password. Reauthenticate with a connected social provider.",
        )
    if user.locked_until:
        locked_until = user.locked_until if user.locked_until.tzinfo else user.locked_until.replace(tzinfo=timezone.utc)
        if locked_until > now:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Account temporarily locked due to repeated failed sign-in attempts. Try again later.",
            )
    if not verify_password(payload.password, user.password_hash):
        user.failed_login_attempts += 1
        if user.failed_login_attempts >= settings.MAX_FAILED_LOGIN_ATTEMPTS:
            user.locked_until = now + timedelta(minutes=settings.LOGIN_LOCKOUT_MINUTES)
        record_audit_log(
            db,
            action="USER_REAUTH_FAILED",
            entity_type="user",
            entity_id=user.id,
            actor_user_id=user.id,
            actor_role=user.role.value,
            request=request,
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid password.")

    if user.totp_enabled:
        verify_user_mfa_factor(
            db,
            user=user,
            totp_code=payload.totp_code,
            recovery_code=payload.recovery_code,
        )

    user.failed_login_attempts = 0
    user.locked_until = None
    access_token, _, _ = create_access_token(
        subject=str(user.id),
        role=user.role.value,
        token_version=user.token_version,
        auth_method="password",
        auth_time=int(now.timestamp()),
    )
    refresh_raw, _ = _issue_refresh_token(db, user=user, request=request)
    record_audit_log(
        db,
        action="USER_REAUTHENTICATED",
        entity_type="user",
        entity_id=user.id,
        actor_user_id=user.id,
        actor_role=user.role.value,
        metadata={"method": "password"},
        request=request,
    )
    db.commit()
    db.refresh(user)
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_raw,
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        user=_build_user_summary(db, user),
    )


def get_user_summary(db: Session, user: User) -> UserSummary:
    return _build_user_summary(db, user)
