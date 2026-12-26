"""OAuth 2.0 / OpenID Connect routes for Google & Microsoft authentication and account linking."""

from fastapi import APIRouter, Body, Depends, Query, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_token_payload
from app.core.config import settings
from app.core.rate_limit import limiter
from app.database.session import get_db
from app.models.user import User
from app.schemas.auth import (
    InstitutionRegisterResponse,
    OAuthConnectionsResponse,
    OAuthExchangeRequest,
    OAuthExchangeResponse,
    OAuthInstitutionOnboardingRequest,
    OAuthMfaVerifyRequest,
    OAuthOnboardingCompleteRequest,
    OAuthProvidersStatusResponse,
    OAuthStartRequest,
    OAuthStartResponse,
    OAuthUnlinkRequest,
    TokenResponse,
)
from app.services.oauth_service import (
    OAUTH_BROWSER_COOKIE_NAME,
    complete_oauth_institution_onboarding,
    complete_oauth_onboarding,
    exchange_oauth_ticket,
    get_oauth_providers_status,
    handle_oauth_callback,
    initiate_oauth_flow,
    list_oauth_connections,
    unlink_oauth_provider,
    verify_oauth_mfa,
)

router = APIRouter(prefix="/auth/oauth", tags=["Social OAuth & OIDC"])


def _set_oauth_binding_cookie(response: Response, raw_browser_token: str) -> None:
    response.set_cookie(
        key=OAUTH_BROWSER_COOKIE_NAME,
        value=raw_browser_token,
        max_age=max(120, settings.OAUTH_STATE_TTL_SECONDS),
        httponly=True,
        samesite="lax",
        secure=settings.APP_ENV.lower() == "production" or settings.effective_backend_url.startswith("https://"),
        path="/api/auth/oauth",
    )


@router.get("/providers", response_model=OAuthProvidersStatusResponse)
def list_providers_status() -> OAuthProvidersStatusResponse:
    return get_oauth_providers_status()


@router.post("/{provider}/start", response_model=OAuthStartResponse)
@limiter.limit("30/minute")
def start_oauth_post(
    provider: str,
    request: Request,
    response: Response,
    payload: OAuthStartRequest | None = Body(default=None),
    db: Session = Depends(get_db),
) -> OAuthStartResponse:
    auth_url, raw_browser_token = initiate_oauth_flow(
        db,
        provider=provider,
        flow_type="login",
        redirect_path=payload.redirect_path if payload else None,
        preferred_language=payload.preferred_language if payload else None,
        preferred_theme=payload.preferred_theme if payload else None,
        request=request,
    )
    _set_oauth_binding_cookie(response, raw_browser_token)
    return OAuthStartResponse(provider=provider.strip().lower(), authorization_url=auth_url)


@router.get("/{provider}/start")
@limiter.limit("30/minute")
def start_oauth_redirect(
    provider: str,
    request: Request,
    redirect_path: str | None = Query(default=None),
    preferred_language: str | None = Query(default=None),
    preferred_theme: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    auth_url, raw_browser_token = initiate_oauth_flow(
        db,
        provider=provider,
        flow_type="login",
        redirect_path=redirect_path,
        preferred_language=preferred_language,
        preferred_theme=preferred_theme,
        request=request,
    )
    resp = RedirectResponse(url=auth_url, status_code=302)
    _set_oauth_binding_cookie(resp, raw_browser_token)
    return resp


@router.get("/{provider}/callback")
@limiter.limit("45/minute")
def oauth_callback(
    provider: str,
    request: Request,
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    error_description: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    browser_cookie = request.cookies.get(OAUTH_BROWSER_COOKIE_NAME)
    redirect_url, error_code = handle_oauth_callback(
        db,
        provider=provider,
        code=code,
        state=state,
        error=error,
        error_description=error_description,
        browser_cookie=browser_cookie,
        request=request,
    )
    resp = RedirectResponse(url=redirect_url, status_code=302)
    resp.delete_cookie(key=OAUTH_BROWSER_COOKIE_NAME, path="/api/auth/oauth")
    if error_code:
        resp.headers["X-CertiChain-OAuth-Error"] = error_code
    return resp


@router.post("/exchange", response_model=OAuthExchangeResponse)
@limiter.limit("30/minute")
def exchange_ticket(
    payload: OAuthExchangeRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> OAuthExchangeResponse:
    return exchange_oauth_ticket(db, raw_ticket=payload.ticket, request=request)


@router.post("/mfa-verify", response_model=TokenResponse)
@limiter.limit("20/minute")
def complete_oauth_mfa(
    payload: OAuthMfaVerifyRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    return verify_oauth_mfa(db, payload=payload, request=request)


@router.post("/onboarding/complete", response_model=TokenResponse)
@limiter.limit("20/minute")
def complete_onboarding(
    payload: OAuthOnboardingCompleteRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    return complete_oauth_onboarding(db, payload=payload, request=request)


@router.post("/onboarding/institution", response_model=InstitutionRegisterResponse)
@limiter.limit("15/minute")
def complete_institution_onboarding(
    payload: OAuthInstitutionOnboardingRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> InstitutionRegisterResponse:
    return complete_oauth_institution_onboarding(db, payload=payload, request=request)


@router.get("/connections", response_model=OAuthConnectionsResponse)
def get_connected_accounts(
    token_payload: dict = Depends(get_token_payload),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OAuthConnectionsResponse:
    return list_oauth_connections(db, user=current_user, token_payload=token_payload)


@router.post("/{provider}/link/start", response_model=OAuthStartResponse)
@limiter.limit("20/minute")
def start_provider_link(
    provider: str,
    request: Request,
    response: Response,
    payload: OAuthStartRequest | None = Body(default=None),
    token_payload: dict = Depends(get_token_payload),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OAuthStartResponse:
    auth_url, raw_browser_token = initiate_oauth_flow(
        db,
        provider=provider,
        flow_type="link",
        user=current_user,
        token_payload=token_payload,
        redirect_path=payload.redirect_path if payload else None,
        request=request,
    )
    _set_oauth_binding_cookie(response, raw_browser_token)
    return OAuthStartResponse(provider=provider.strip().lower(), authorization_url=auth_url)


@router.post("/{provider}/reauth/start", response_model=OAuthStartResponse)
@limiter.limit("20/minute")
def start_provider_reauth(
    provider: str,
    request: Request,
    response: Response,
    payload: OAuthStartRequest | None = Body(default=None),
    token_payload: dict = Depends(get_token_payload),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OAuthStartResponse:
    auth_url, raw_browser_token = initiate_oauth_flow(
        db,
        provider=provider,
        flow_type="reauth",
        user=current_user,
        token_payload=token_payload,
        redirect_path=payload.redirect_path if payload else None,
        request=request,
    )
    _set_oauth_binding_cookie(response, raw_browser_token)
    return OAuthStartResponse(provider=provider.strip().lower(), authorization_url=auth_url)


@router.delete("/{provider}", response_model=OAuthConnectionsResponse)
@limiter.limit("15/minute")
def unlink_provider_delete(
    provider: str,
    request: Request,
    token_payload: dict = Depends(get_token_payload),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OAuthConnectionsResponse:
    return unlink_oauth_provider(
        db,
        user=current_user,
        provider=provider,
        token_payload=token_payload,
        request=request,
    )


@router.post("/{provider}/unlink", response_model=OAuthConnectionsResponse)
@limiter.limit("15/minute")
def unlink_provider_post(
    provider: str,
    request: Request,
    payload: OAuthUnlinkRequest | None = Body(default=None),
    token_payload: dict = Depends(get_token_payload),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OAuthConnectionsResponse:
    return unlink_oauth_provider(
        db,
        user=current_user,
        provider=provider,
        token_payload=token_payload,
        payload=payload,
        request=request,
    )
