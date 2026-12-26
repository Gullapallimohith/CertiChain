"""Passwordless Email OTP request, keyed HMAC verification, anti-enumeration, MFA & onboarding service."""

from datetime import datetime, timedelta, timezone
import math
import re
import secrets

from fastapi import HTTPException, Request, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import (
    create_access_token,
    generate_numeric_otp,
    hash_email_otp,
    verify_email_otp_hash,
)
from app.i18n.languages import normalize_language_code
from app.i18n.themes import normalize_theme_mode
from app.i18n.translator import resolve_request_language, translate_key
from app.models.enums import UserRole
from app.models.user import EmailOtpChallenge, User
from app.schemas.auth import (
    EmailOtpReauthVerifyPayload,
    EmailOtpRequestPayload,
    EmailOtpRequestResponse,
    EmailOtpVerifyPayload,
    EmailOtpVerifyResponse,
    OAuthOnboardingProfile,
    TokenResponse,
)
from app.services.audit_service import record_audit_log
from app.services.auth_service import (
    _build_user_summary,
    _issue_refresh_token,
    _resolve_user_institution,
)
from app.services.email_service import queue_email
from app.services.mfa_service import verify_user_mfa_factor
from app.services.oauth_service import (
    VerifiedOidcIdentity,
    _create_pending_ticket,
    sanitize_redirect_path,
)

EMAIL_OTP_PROVIDER = "email_otp"


def _derive_default_name(email: str) -> str:
    local = email.split("@", 1)[0]
    cleaned = re.sub(r"[^A-Za-z0-9 ]+", " ", local).strip()
    return (cleaned.title()[:150]) or "CertiChain User"


def _deliver_otp_or_fail(
    db: Session,
    *,
    normalized_email: str,
    otp_code: str,
    lang: str,
    expires_minutes: int,
) -> str:
    subject = translate_key(lang, "emails.otp_subject")
    if subject == "emails.otp_subject":
        subject = "Your CertiChain Verification Code"

    greeting = translate_key(lang, "emails.greeting", name="")
    if greeting == "emails.greeting":
        greeting = "Hello,"

    intro = translate_key(lang, "emails.otp_intro")
    if intro == "emails.otp_intro":
        intro = "Use the single-use verification code below to sign in or register on CertiChain:"

    code_line = translate_key(lang, "emails.otp_code_line", code=otp_code)
    if code_line == "emails.otp_code_line":
        code_line = f"Verification Code: {otp_code}"

    expiry_line = translate_key(lang, "emails.otp_expiry", minutes=expires_minutes)
    if expiry_line == "emails.otp_expiry":
        expiry_line = f"This code expires in {expires_minutes} minutes and can only be used once."

    security_line = translate_key(lang, "emails.otp_security_note")
    if security_line == "emails.otp_security_note":
        security_line = "If you did not request this code, you can safely ignore this email. Never share it with anyone."

    delivery = queue_email(
        db,
        recipient_email=normalized_email,
        subject=subject,
        template_name="email_otp_verification",
        greeting=greeting,
        body_lines=[intro, code_line, expiry_line, security_line],
        related_entity_type="email_otp",
        dispatch_now=True,
        lang=lang,
        redact_strings=[otp_code],
    )

    app_env = settings.APP_ENV.lower()
    if app_env == "production" and (not settings.EMAIL_ENABLED or delivery.status != "SENT"):
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Email OTP delivery is temporarily unavailable. Please try again shortly.",
        )
    if app_env != "test" and settings.EMAIL_ENABLED and delivery.status == "FAILED":
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to send verification email. Verify SMTP / Mailpit delivery service.",
        )
    return delivery.status


def _issue_otp_challenge(
    db: Session,
    *,
    normalized_email: str,
    preferred_language: str | None,
    preferred_theme: str | None,
    request: Request | None = None,
) -> tuple[EmailOtpChallenge, int, int]:
    now = datetime.now(timezone.utc)
    cooldown_seconds = max(10, settings.EMAIL_OTP_RESEND_COOLDOWN_SECONDS)
    expire_seconds = max(60, settings.EMAIL_OTP_EXPIRE_SECONDS)
    max_attempts = max(1, settings.EMAIL_OTP_MAX_ATTEMPTS)

    # Enforce resend cooldown symmetrically across registered and unregistered emails (no enumeration).
    latest = db.scalar(
        select(EmailOtpChallenge)
        .where(EmailOtpChallenge.email == normalized_email)
        .order_by(EmailOtpChallenge.created_at.desc())
        .limit(1)
    )
    if latest is not None:
        resend_at = (
            latest.resend_available_at
            if latest.resend_available_at.tzinfo
            else latest.resend_available_at.replace(tzinfo=timezone.utc)
        )
        if resend_at > now:
            remaining = max(1, int(math.ceil((resend_at - now).total_seconds())))
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"OTP_COOLDOWN_ACTIVE: Please wait {remaining} seconds before requesting a new verification code.",
                headers={"Retry-After": str(remaining)},
            )

    # Invalidate prior unconsumed challenges for this email.
    db.execute(
        update(EmailOtpChallenge)
        .where(
            EmailOtpChallenge.email == normalized_email,
            EmailOtpChallenge.consumed_at.is_(None),
            EmailOtpChallenge.invalidated_at.is_(None),
        )
        .values(invalidated_at=now)
    )

    lang = normalize_language_code(preferred_language) if preferred_language else resolve_request_language(request)
    theme = normalize_theme_mode(preferred_theme)
    otp_code = generate_numeric_otp(6)
    salt = secrets.token_hex(16)
    otp_hash = hash_email_otp(normalized_email, otp_code, salt)

    challenge = EmailOtpChallenge(
        email=normalized_email,
        otp_hash=otp_hash,
        salt=salt,
        attempts=0,
        max_attempts=max_attempts,
        expires_at=now + timedelta(seconds=expire_seconds),
        resend_available_at=now + timedelta(seconds=cooldown_seconds),
        client_language=lang,
        client_theme=theme,
        requested_ip=request.client.host if request and request.client else None,
        user_agent=(request.headers.get("user-agent") or "")[:255] if request else None,
    )
    db.add(challenge)
    db.flush()

    delivery_status = _deliver_otp_or_fail(
        db,
        normalized_email=normalized_email,
        otp_code=otp_code,
        lang=lang,
        expires_minutes=max(1, expire_seconds // 60),
    )

    record_audit_log(
        db,
        action="EMAIL_OTP_REQUESTED",
        entity_type="email_otp",
        entity_id=challenge.id,
        metadata={"email": normalized_email, "delivery_status": delivery_status},
        request=request,
    )
    db.commit()
    return challenge, expire_seconds, cooldown_seconds


def request_email_otp(
    db: Session,
    *,
    payload: EmailOtpRequestPayload,
    request: Request | None = None,
) -> EmailOtpRequestResponse:
    normalized_email = payload.email.strip().lower()
    _, expire_seconds, cooldown_seconds = _issue_otp_challenge(
        db,
        normalized_email=normalized_email,
        preferred_language=payload.preferred_language,
        preferred_theme=payload.preferred_theme,
        request=request,
    )
    return EmailOtpRequestResponse(
        message="If this email address can receive mail, a 6-digit verification code has been sent.",
        expires_in_seconds=expire_seconds,
        cooldown_seconds=cooldown_seconds,
    )


def _consume_verified_otp_challenge(
    db: Session,
    *,
    normalized_email: str,
    otp_code: str,
    request: Request | None = None,
) -> EmailOtpChallenge:
    now = datetime.now(timezone.utc)
    challenge = db.scalar(
        select(EmailOtpChallenge)
        .where(
            EmailOtpChallenge.email == normalized_email,
            EmailOtpChallenge.consumed_at.is_(None),
            EmailOtpChallenge.invalidated_at.is_(None),
        )
        .order_by(EmailOtpChallenge.created_at.desc())
        .with_for_update()
    )
    if not challenge:
        record_audit_log(
            db,
            action="EMAIL_OTP_VERIFY_FAILED",
            entity_type="email_otp",
            metadata={"email": normalized_email, "reason": "missing_or_consumed"},
            request=request,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="OTP_INVALID_OR_EXPIRED: Invalid or expired verification code.",
        )

    expires_at = challenge.expires_at if challenge.expires_at.tzinfo else challenge.expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        challenge.invalidated_at = now
        record_audit_log(
            db,
            action="EMAIL_OTP_VERIFY_FAILED",
            entity_type="email_otp",
            entity_id=challenge.id,
            metadata={"email": normalized_email, "reason": "expired"},
            request=request,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="OTP_INVALID_OR_EXPIRED: Invalid or expired verification code.",
        )

    if challenge.attempts >= challenge.max_attempts:
        challenge.invalidated_at = now
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="OTP_MAX_ATTEMPTS: Maximum verification attempts exceeded. Please request a new code.",
        )

    if not verify_email_otp_hash(normalized_email, otp_code, challenge.salt, challenge.otp_hash):
        challenge.attempts += 1
        exhausted = challenge.attempts >= challenge.max_attempts
        if exhausted:
            challenge.invalidated_at = now
        record_audit_log(
            db,
            action="EMAIL_OTP_VERIFY_FAILED",
            entity_type="email_otp",
            entity_id=challenge.id,
            metadata={"email": normalized_email, "attempts": challenge.attempts, "exhausted": exhausted},
            request=request,
        )
        db.commit()
        if exhausted:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="OTP_MAX_ATTEMPTS: Maximum verification attempts exceeded. Please request a new code.",
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="OTP_INVALID_OR_EXPIRED: Invalid or expired verification code.",
        )

    challenge.consumed_at = now
    db.flush()
    return challenge


def _assert_existing_user_can_authenticate(db: Session, *, user: User, now: datetime) -> None:
    if user.locked_until:
        locked_until = user.locked_until if user.locked_until.tzinfo else user.locked_until.replace(tzinfo=timezone.utc)
        if locked_until > now:
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Account temporarily locked due to repeated failed sign-in attempts. Try again later.",
            )
    if not user.is_active:
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This user account is deactivated.",
        )
    if user.role == UserRole.INSTITUTION and _resolve_user_institution(db, user) is None:
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your institution representative access has been deactivated or suspended.",
        )


def verify_email_otp(
    db: Session,
    *,
    payload: EmailOtpVerifyPayload,
    request: Request | None = None,
) -> EmailOtpVerifyResponse:
    normalized_email = payload.email.strip().lower()
    challenge = _consume_verified_otp_challenge(
        db,
        normalized_email=normalized_email,
        otp_code=payload.otp_code,
        request=request,
    )
    now = datetime.now(timezone.utc)
    safe_redirect = sanitize_redirect_path(payload.redirect_path)
    user = db.scalar(select(User).where(User.email == normalized_email))

    if user is not None:
        _assert_existing_user_can_authenticate(db, user=user, now=now)
        if user.totp_enabled:
            mfa_ticket = _create_pending_ticket(
                db,
                ticket_type="mfa_submit",
                provider=EMAIL_OTP_PROVIDER,
                user_id=user.id,
                redirect_path=safe_redirect,
            )
            record_audit_log(
                db,
                action="EMAIL_OTP_MFA_CHALLENGE_ISSUED",
                entity_type="user",
                entity_id=user.id,
                actor_user_id=user.id,
                actor_role=user.role.value,
                request=request,
            )
            db.commit()
            return EmailOtpVerifyResponse(
                flow_type="mfa",
                provider=EMAIL_OTP_PROVIDER,
                mfa_ticket=mfa_ticket,
                message="MFA_REQUIRED: Two-factor authentication code required.",
                redirect_path=safe_redirect,
            )

        user.failed_login_attempts = 0
        user.locked_until = None
        user.last_login_at = now
        access_token, _, _ = create_access_token(
            subject=str(user.id),
            role=user.role.value,
            token_version=user.token_version,
            auth_method=EMAIL_OTP_PROVIDER,
            auth_time=int(now.timestamp()),
        )
        refresh_raw, _ = _issue_refresh_token(db, user=user, request=request)
        record_audit_log(
            db,
            action="EMAIL_OTP_LOGIN_SUCCESS",
            entity_type="user",
            entity_id=user.id,
            actor_user_id=user.id,
            actor_role=user.role.value,
            request=request,
        )
        db.commit()
        db.refresh(user)
        return EmailOtpVerifyResponse(
            flow_type="login",
            provider=EMAIL_OTP_PROVIDER,
            access_token=access_token,
            refresh_token=refresh_raw,
            expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
            user=_build_user_summary(db, user),
            redirect_path=safe_redirect,
        )

    # New user: issue one-time onboarding ticket without creating a User row yet.
    default_name = _derive_default_name(normalized_email)
    identity = VerifiedOidcIdentity(
        provider=EMAIL_OTP_PROVIDER,
        issuer="certichain:email_otp",
        subject=normalized_email,
        email=normalized_email,
        email_verified=True,
        full_name=default_name,
        profile_picture_url=None,
    )
    onboarding_ticket = _create_pending_ticket(
        db,
        ticket_type="onboarding_submit",
        provider=EMAIL_OTP_PROVIDER,
        identity=identity,
        redirect_path=safe_redirect,
        client_language=challenge.client_language,
        client_theme=challenge.client_theme,
    )
    record_audit_log(
        db,
        action="EMAIL_OTP_ONBOARDING_STARTED",
        entity_type="email_otp",
        entity_id=challenge.id,
        metadata={"email": normalized_email},
        request=request,
    )
    db.commit()
    return EmailOtpVerifyResponse(
        flow_type="onboarding",
        provider=EMAIL_OTP_PROVIDER,
        mfa_ticket=onboarding_ticket,
        onboarding_profile=OAuthOnboardingProfile(
            provider=EMAIL_OTP_PROVIDER,
            email=normalized_email,
            email_verified=True,
            full_name=default_name,
            profile_picture_url=None,
            allowed_roles=[UserRole.STUDENT, UserRole.EMPLOYER, UserRole.INSTITUTION],
        ),
        redirect_path=safe_redirect,
    )


def request_email_otp_reauth(
    db: Session,
    *,
    user: User,
    request: Request | None = None,
) -> EmailOtpRequestResponse:
    _, expire_seconds, cooldown_seconds = _issue_otp_challenge(
        db,
        normalized_email=user.email.strip().lower(),
        preferred_language=user.preferred_language,
        preferred_theme=user.preferred_theme,
        request=request,
    )
    return EmailOtpRequestResponse(
        message="A 6-digit verification code has been sent to your account email address.",
        expires_in_seconds=expire_seconds,
        cooldown_seconds=cooldown_seconds,
    )


def verify_email_otp_reauth(
    db: Session,
    *,
    user: User,
    payload: EmailOtpReauthVerifyPayload,
    request: Request | None = None,
) -> TokenResponse:
    now = datetime.now(timezone.utc)
    normalized_email = user.email.strip().lower()
    _consume_verified_otp_challenge(
        db,
        normalized_email=normalized_email,
        otp_code=payload.otp_code,
        request=request,
    )
    _assert_existing_user_can_authenticate(db, user=user, now=now)

    if user.totp_enabled:
        verify_user_mfa_factor(
            db,
            user=user,
            totp_code=payload.totp_code,
            recovery_code=payload.recovery_code,
        )

    access_token, _, _ = create_access_token(
        subject=str(user.id),
        role=user.role.value,
        token_version=user.token_version,
        auth_method=EMAIL_OTP_PROVIDER,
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
        metadata={"method": EMAIL_OTP_PROVIDER},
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
