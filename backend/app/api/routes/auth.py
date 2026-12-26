from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_token_payload
from app.core.rate_limit import limiter
from app.core.security import create_access_token
from app.database.session import get_db
from app.models.user import User
from app.schemas.auth import (
    AcceptRepresentativeInviteRequest,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    InstitutionRegisterRequest,
    InstitutionRegisterResponse,
    LoginRequest,
    LogoutRequest,
    LogoutResponse,
    MfaDisableRequest,
    MfaEnrollResponse,
    MfaRecoveryCodesResponse,
    MfaStatusResponse,
    MfaVerifyEnrollmentRequest,
    ReauthenticateRequest,
    RefreshTokenRequest,
    RegisterRequest,
    ResetPasswordRequest,
    SetLocalPasswordRequest,
    TokenResponse,
    UserSummary,
)
from app.services.auth_service import (
    accept_representative_invite,
    authenticate_user,
    change_user_password,
    confirm_password_reset,
    get_user_summary,
    reauthenticate_with_password,
    refresh_session_token,
    register_institution_account,
    register_public_user,
    request_password_reset,
    revoke_all_user_sessions,
    revoke_token_jti,
    set_local_password,
)
from app.services.mfa_service import (
    disable_mfa,
    get_mfa_status,
    regenerate_recovery_codes,
    start_mfa_enrollment,
    verify_mfa_enrollment,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=UserSummary, status_code=status.HTTP_201_CREATED)
@limiter.limit("30/minute")
def register(
    payload: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> UserSummary:
    return register_public_user(db, payload, request=request)


@router.post("/register-institution", response_model=InstitutionRegisterResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("20/minute")
def register_institution(
    payload: InstitutionRegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> InstitutionRegisterResponse:
    return register_institution_account(db, payload, request=request)


@router.post("/accept-representative-invite", response_model=TokenResponse)
@limiter.limit("20/minute")
def accept_rep_invite(
    payload: AcceptRepresentativeInviteRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    return accept_representative_invite(db, payload, request=request)


@router.post("/login", response_model=TokenResponse)
@limiter.limit("30/minute")
def login(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    return authenticate_user(db, payload, request=request)


@router.post("/refresh", response_model=TokenResponse)
@limiter.limit("60/minute")
def refresh_access_token(
    payload: RefreshTokenRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    return refresh_session_token(db, raw_refresh_token=payload.refresh_token, request=request)


@router.get("/me", response_model=UserSummary)
def get_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserSummary:
    return get_user_summary(db, current_user)


@router.post("/logout", response_model=LogoutResponse)
def logout(
    request: Request,
    refresh_payload: LogoutRequest | None = None,
    payload: dict = Depends(get_token_payload),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LogoutResponse:
    revoke_token_jti(
        db,
        jti=payload["jti"],
        user=current_user,
        exp_timestamp=int(payload["exp"]),
        refresh_token=refresh_payload.refresh_token if refresh_payload else None,
        request=request,
    )
    return LogoutResponse(message="Logged out successfully. Access token revoked.")


@router.post("/logout-all", response_model=LogoutResponse)
def logout_all_sessions(
    request: Request,
    payload: dict = Depends(get_token_payload),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LogoutResponse:
    revoke_all_user_sessions(
        db,
        user=current_user,
        jti=payload["jti"],
        exp_timestamp=int(payload["exp"]),
        request=request,
    )
    return LogoutResponse(message="All active sessions invalidated.")


@router.post("/forgot-password", response_model=LogoutResponse)
@limiter.limit("10/minute")
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> LogoutResponse:
    request_password_reset(db, email=payload.email, request=request)
    return LogoutResponse(
        message="If an active account matches that email, password reset instructions have been queued."
    )


@router.post("/reset-password", response_model=LogoutResponse)
@limiter.limit("10/minute")
def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> LogoutResponse:
    confirm_password_reset(
        db,
        raw_token=payload.token,
        new_password=payload.new_password,
        request=request,
    )
    return LogoutResponse(message="Password reset successfully. Existing sessions have been signed out.")


@router.post("/change-password", response_model=LogoutResponse)
@limiter.limit("10/minute")
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LogoutResponse:
    change_user_password(db, user=current_user, payload=payload, request=request)
    new_token, _, _ = create_access_token(
        subject=str(current_user.id),
        role=current_user.role.value,
        token_version=current_user.token_version,
    )
    return LogoutResponse(message="Password updated cleanly. Other sessions signed out.", access_token=new_token)


@router.post("/set-password", response_model=TokenResponse)
@limiter.limit("10/minute")
def set_password_for_oauth_account(
    payload: SetLocalPasswordRequest,
    request: Request,
    token_payload: dict = Depends(get_token_payload),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TokenResponse:
    return set_local_password(
        db,
        user=current_user,
        payload=payload,
        token_payload=token_payload,
        request=request,
    )


@router.post("/reauthenticate", response_model=TokenResponse)
@limiter.limit("15/minute")
def reauthenticate_account(
    payload: ReauthenticateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TokenResponse:
    return reauthenticate_with_password(db, user=current_user, payload=payload, request=request)


@router.get("/mfa/status", response_model=MfaStatusResponse)
def mfa_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MfaStatusResponse:
    return MfaStatusResponse(**get_mfa_status(db, current_user))


@router.post("/mfa/enroll", response_model=MfaEnrollResponse)
@limiter.limit("10/minute")
def mfa_enroll(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MfaEnrollResponse:
    return MfaEnrollResponse(**start_mfa_enrollment(db, current_user, request=request))


@router.post("/mfa/verify-enrollment", response_model=MfaRecoveryCodesResponse)
@limiter.limit("10/minute")
def mfa_verify_enrollment(
    payload: MfaVerifyEnrollmentRequest,
    request: Request,
    token_payload: dict = Depends(get_token_payload),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MfaRecoveryCodesResponse:
    codes = verify_mfa_enrollment(
        db,
        user=current_user,
        current_password=payload.current_password,
        totp_code=payload.totp_code,
        token_payload=token_payload,
        request=request,
    )
    return MfaRecoveryCodesResponse(
        recovery_codes=codes,
        message="Two-factor authentication enabled. Store these single-use recovery codes securely; they will not be shown again.",
    )


@router.post("/mfa/recovery-codes/regenerate", response_model=MfaRecoveryCodesResponse)
@limiter.limit("5/minute")
def mfa_regenerate_recovery(
    payload: MfaVerifyEnrollmentRequest,
    request: Request,
    token_payload: dict = Depends(get_token_payload),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MfaRecoveryCodesResponse:
    codes = regenerate_recovery_codes(
        db,
        user=current_user,
        current_password=payload.current_password,
        totp_code=payload.totp_code,
        token_payload=token_payload,
        request=request,
    )
    return MfaRecoveryCodesResponse(
        recovery_codes=codes,
        message="New single-use recovery codes generated. Previous unused codes are now invalid.",
    )


@router.post("/mfa/disable", response_model=LogoutResponse)
@limiter.limit("5/minute")
def mfa_disable(
    payload: MfaDisableRequest,
    request: Request,
    token_payload: dict = Depends(get_token_payload),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LogoutResponse:
    disable_mfa(
        db,
        user=current_user,
        current_password=payload.current_password,
        totp_code=payload.totp_code,
        recovery_code=payload.recovery_code,
        token_payload=token_payload,
        request=request,
    )
    new_token, _, _ = create_access_token(
        subject=str(current_user.id),
        role=current_user.role.value,
        token_version=current_user.token_version,
    )
    return LogoutResponse(message="Two-factor authentication disabled.", access_token=new_token)
