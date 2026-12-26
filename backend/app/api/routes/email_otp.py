"""Passwordless Email OTP authentication routes."""

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.rate_limit import limiter
from app.database.session import get_db
from app.models.user import User
from app.schemas.auth import (
    EmailOtpReauthVerifyPayload,
    EmailOtpRequestPayload,
    EmailOtpRequestResponse,
    EmailOtpVerifyPayload,
    EmailOtpVerifyResponse,
    InstitutionRegisterResponse,
    OAuthInstitutionOnboardingRequest,
    OAuthMfaVerifyRequest,
    OAuthOnboardingCompleteRequest,
    TokenResponse,
)
from app.services.email_otp_service import (
    request_email_otp,
    request_email_otp_reauth,
    verify_email_otp,
    verify_email_otp_reauth,
)
from app.services.oauth_service import (
    complete_oauth_institution_onboarding,
    complete_oauth_onboarding,
    verify_oauth_mfa,
)

router = APIRouter(prefix="/auth/email-otp", tags=["Passwordless Email OTP"])


@router.post("/request", response_model=EmailOtpRequestResponse)
@limiter.limit("12/minute")
def send_login_or_register_otp(
    payload: EmailOtpRequestPayload,
    request: Request,
    db: Session = Depends(get_db),
) -> EmailOtpRequestResponse:
    return request_email_otp(db, payload=payload, request=request)


@router.post("/verify", response_model=EmailOtpVerifyResponse)
@limiter.limit("20/minute")
def verify_otp_code(
    payload: EmailOtpVerifyPayload,
    request: Request,
    db: Session = Depends(get_db),
) -> EmailOtpVerifyResponse:
    return verify_email_otp(db, payload=payload, request=request)


@router.post("/mfa-verify", response_model=TokenResponse)
@limiter.limit("20/minute")
def verify_email_otp_mfa_step(
    payload: OAuthMfaVerifyRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    return verify_oauth_mfa(db, payload=payload, request=request)


@router.post("/onboarding/complete", response_model=TokenResponse)
@limiter.limit("20/minute")
def complete_email_otp_onboarding(
    payload: OAuthOnboardingCompleteRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    return complete_oauth_onboarding(db, payload=payload, request=request)


@router.post("/onboarding/institution", response_model=InstitutionRegisterResponse)
@limiter.limit("15/minute")
def complete_email_otp_institution_onboarding(
    payload: OAuthInstitutionOnboardingRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> InstitutionRegisterResponse:
    return complete_oauth_institution_onboarding(db, payload=payload, request=request)


@router.post("/reauth/request", response_model=EmailOtpRequestResponse)
@limiter.limit("6/minute")
def send_stepup_reauth_otp(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EmailOtpRequestResponse:
    return request_email_otp_reauth(db, user=current_user, request=request)


@router.post("/reauth/verify", response_model=TokenResponse)
@limiter.limit("12/minute")
def verify_stepup_reauth_otp(
    payload: EmailOtpReauthVerifyPayload,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TokenResponse:
    return verify_email_otp_reauth(db, user=current_user, payload=payload, request=request)
