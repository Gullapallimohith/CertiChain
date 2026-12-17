from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_token_payload
from app.core.rate_limit import limiter
from app.database.session import get_db
from app.models.user import User
from app.schemas.auth import (
    AcceptRepresentativeInviteRequest,
    InstitutionRegisterRequest,
    InstitutionRegisterResponse,
    LoginRequest,
    LogoutResponse,
    RegisterRequest,
    TokenResponse,
    UserSummary,
)
from app.services.auth_service import (
    accept_representative_invite,
    authenticate_user,
    get_user_summary,
    register_institution_account,
    register_public_user,
    revoke_token_jti,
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


@router.get("/me", response_model=UserSummary)
def get_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserSummary:
    return get_user_summary(db, current_user)


@router.post("/logout", response_model=LogoutResponse)
def logout(
    request: Request,
    payload: dict = Depends(get_token_payload),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LogoutResponse:
    revoke_token_jti(
        db,
        jti=payload["jti"],
        user=current_user,
        exp_timestamp=int(payload["exp"]),
        request=request,
    )
    return LogoutResponse(message="Logged out successfully. Access token revoked.")
