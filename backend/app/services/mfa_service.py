import base64
from datetime import datetime, timezone
import io
from fastapi import HTTPException, Request, status
import pyotp
import qrcode
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import (
    decrypt_secret,
    encrypt_secret,
    generate_recovery_codes,
    get_recent_auth_remaining_seconds,
    hash_recovery_code,
    verify_password,
)
from app.models.user import User, UserMfaRecoveryCode
from app.services.audit_service import record_audit_log


def _build_qr_data_url(otpauth_uri: str) -> str:
    img = qrcode.make(otpauth_uri)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def get_mfa_status(db: Session, user: User) -> dict:
    remaining_codes = (
        db.query(UserMfaRecoveryCode)
        .filter(
            UserMfaRecoveryCode.user_id == user.id,
            UserMfaRecoveryCode.used_at.is_(None),
        )
        .count()
    )
    return {
        "totp_enabled": bool(user.totp_enabled),
        "enrolled_at": user.totp_enrolled_at,
        "has_pending_enrollment": bool(user.totp_pending_secret_encrypted),
        "recovery_codes_remaining": remaining_codes if user.totp_enabled else 0,
        "recommended_for_role": user.role.value in ("SUPER_ADMIN", "INSTITUTION"),
    }


def start_mfa_enrollment(db: Session, user: User, request: Request | None = None) -> dict:
    secret = pyotp.random_base32()
    user.totp_pending_secret_encrypted = encrypt_secret(secret)

    totp = pyotp.TOTP(secret)
    uri = totp.provisioning_uri(name=user.email, issuer_name=settings.MFA_ISSUER_NAME)
    qr_data_url = _build_qr_data_url(uri)

    record_audit_log(
        db,
        action="MFA_ENROLLMENT_STARTED",
        entity_type="user",
        entity_id=user.id,
        actor_user_id=user.id,
        actor_role=user.role.value,
        request=request,
    )
    db.commit()
    return {
        "otpauth_uri": uri,
        "manual_entry_secret": secret,
        "qr_code_data_url": qr_data_url,
    }


def _verify_mfa_step_up(
    *,
    user: User,
    current_password: str | None,
    token_payload: dict | None,
) -> None:
    if user.password_hash:
        if not current_password or not verify_password(current_password, user.password_hash):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid current password.")
        return
    if not token_payload or get_recent_auth_remaining_seconds(token_payload, settings.RECENT_AUTH_WINDOW_SECONDS) <= 0:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="RECENT_AUTH_REQUIRED: Recent authentication is required before modifying MFA settings.",
        )


def verify_mfa_enrollment(
    db: Session,
    *,
    user: User,
    current_password: str | None,
    totp_code: str,
    token_payload: dict | None = None,
    request: Request | None = None,
) -> list[str]:
    _verify_mfa_step_up(user=user, current_password=current_password, token_payload=token_payload)
    if not user.totp_pending_secret_encrypted:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No pending MFA enrollment found.")

    secret = decrypt_secret(user.totp_pending_secret_encrypted)
    totp = pyotp.TOTP(secret)
    if not totp.verify(totp_code.strip(), valid_window=1):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid verification OTP code.")

    user.totp_secret_encrypted = user.totp_pending_secret_encrypted
    user.totp_pending_secret_encrypted = None
    user.totp_enabled = True
    user.totp_enrolled_at = datetime.now(timezone.utc)

    db.execute(delete(UserMfaRecoveryCode).where(UserMfaRecoveryCode.user_id == user.id))
    recovery_codes = generate_recovery_codes(8)
    for code in recovery_codes:
        db.add(UserMfaRecoveryCode(user_id=user.id, code_hash=hash_recovery_code(code)))

    record_audit_log(
        db,
        action="MFA_ENROLLED",
        entity_type="user",
        entity_id=user.id,
        actor_user_id=user.id,
        actor_role=user.role.value,
        request=request,
    )
    db.commit()
    return recovery_codes


def verify_user_mfa_factor(
    db: Session,
    *,
    user: User,
    totp_code: str | None = None,
    recovery_code: str | None = None,
) -> str:
    """Validate either a 6-digit TOTP or single-use recovery code; returns 'totp' or 'recovery_code'."""
    if totp_code and totp_code.strip():
        if not user.totp_secret_encrypted:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="MFA configuration missing.")
        secret = decrypt_secret(user.totp_secret_encrypted)
        if pyotp.TOTP(secret).verify(totp_code.strip(), valid_window=1):
            return "totp"
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid two-factor authentication code.")

    if recovery_code and recovery_code.strip():
        target_hash = hash_recovery_code(recovery_code)
        match = db.scalar(
            select(UserMfaRecoveryCode)
            .where(
                UserMfaRecoveryCode.user_id == user.id,
                UserMfaRecoveryCode.code_hash == target_hash,
                UserMfaRecoveryCode.used_at.is_(None),
            )
            .with_for_update()
        )
        if not match:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or already used recovery code.",
            )
        match.used_at = datetime.now(timezone.utc)
        return "recovery_code"

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="MFA_REQUIRED: Two-factor authentication code required.",
        headers={"X-MFA-Required": "true"},
    )


def regenerate_recovery_codes(
    db: Session,
    *,
    user: User,
    current_password: str | None,
    totp_code: str,
    token_payload: dict | None = None,
    request: Request | None = None,
) -> list[str]:
    if not user.totp_enabled:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="MFA is not enabled on this account.")
    _verify_mfa_step_up(user=user, current_password=current_password, token_payload=token_payload)
    verify_user_mfa_factor(db, user=user, totp_code=totp_code)

    db.execute(delete(UserMfaRecoveryCode).where(UserMfaRecoveryCode.user_id == user.id))
    recovery_codes = generate_recovery_codes(8)
    for code in recovery_codes:
        db.add(UserMfaRecoveryCode(user_id=user.id, code_hash=hash_recovery_code(code)))

    record_audit_log(
        db,
        action="MFA_RECOVERY_CODES_REGENERATED",
        entity_type="user",
        entity_id=user.id,
        actor_user_id=user.id,
        actor_role=user.role.value,
        request=request,
    )
    db.commit()
    return recovery_codes


def disable_mfa(
    db: Session,
    *,
    user: User,
    current_password: str | None,
    totp_code: str | None = None,
    recovery_code: str | None = None,
    token_payload: dict | None = None,
    request: Request | None = None,
) -> None:
    if not user.totp_enabled:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="MFA is not enabled on this account.")
    _verify_mfa_step_up(user=user, current_password=current_password, token_payload=token_payload)
    verify_user_mfa_factor(db, user=user, totp_code=totp_code, recovery_code=recovery_code)

    user.totp_enabled = False
    user.totp_secret_encrypted = None
    user.totp_pending_secret_encrypted = None
    user.totp_enrolled_at = None
    user.token_version += 1
    db.execute(delete(UserMfaRecoveryCode).where(UserMfaRecoveryCode.user_id == user.id))

    record_audit_log(
        db,
        action="MFA_DISABLED",
        entity_type="user",
        entity_id=user.id,
        actor_user_id=user.id,
        actor_role=user.role.value,
        request=request,
    )
    db.commit()
