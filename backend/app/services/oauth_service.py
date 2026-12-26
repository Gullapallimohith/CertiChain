"""Google and Microsoft OAuth 2.0 / OIDC Authorization Code + PKCE Authentication Service."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hmac
import re
import secrets
import time
from typing import Any
from urllib.parse import urlencode, urlparse
import uuid

from fastapi import HTTPException, Request, status
import httpx
import jwt
from jwt import InvalidTokenError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import (
    build_pkce_pair,
    create_access_token,
    decrypt_secret,
    encrypt_secret,
    get_recent_auth_remaining_seconds,
    hash_opaque_token,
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
from app.models.user import (
    OAuthAuthState,
    OAuthPendingTicket,
    User,
    UserOAuthIdentity,
)
from app.schemas.auth import (
    OAuthConnectionItem,
    OAuthConnectionsResponse,
    OAuthExchangeResponse,
    OAuthInstitutionOnboardingRequest,
    OAuthMfaVerifyRequest,
    OAuthOnboardingCompleteRequest,
    OAuthOnboardingProfile,
    OAuthProvidersStatusResponse,
    OAuthProviderStatusItem,
    OAuthUnlinkRequest,
    TokenResponse,
)
from app.services.audit_service import record_audit_log
from app.services.auth_service import (
    _build_user_summary,
    _issue_refresh_token,
    _resolve_user_institution,
)
from app.services.mfa_service import verify_user_mfa_factor
from app.services.notification_service import create_notification, notify_super_admins

SUPPORTED_OAUTH_PROVIDERS = ("google", "microsoft")
MICROSOFT_CONSUMERS_TENANT_ID = "9188040d-6c67-4c5b-b112-36a304b66dad"
GOOGLE_VALID_ISSUERS = frozenset({"https://accounts.google.com", "accounts.google.com"})
ALLOWED_ID_TOKEN_ALGS = ("RS256", "RS384", "RS512", "ES256")
_TENANT_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.-]{0,126}[A-Za-z0-9]$")

OAUTH_BROWSER_COOKIE_NAME = "cc_oauth_bind"
_JWKS_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_JWKS_CACHE_TTL_SECONDS = 300.0


@dataclass(frozen=True)
class VerifiedOidcIdentity:
    provider: str
    issuer: str
    subject: str
    email: str | None
    email_verified: bool
    full_name: str
    profile_picture_url: str | None
    tenant_id: str | None = None


class OAuthFlowError(Exception):
    def __init__(self, error_code: str, detail: str, *, audit_action: str | None = None):
        super().__init__(detail)
        self.error_code = error_code
        self.detail = detail
        self.audit_action = audit_action


def clear_jwks_cache() -> None:
    """Clear in-memory JWKS cache (primarily for deterministic automated testing)."""
    _JWKS_CACHE.clear()


def _normalize_provider(provider: str) -> str:
    norm = (provider or "").strip().lower()
    if norm not in SUPPORTED_OAUTH_PROVIDERS:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Unsupported OAuth identity provider.",
        )
    return norm


def _validate_microsoft_tenant(raw_tenant: str | None) -> str:
    tenant = (raw_tenant or "common").strip() or "common"
    lowered = tenant.lower()
    if lowered in {"common", "organizations", "consumers"}:
        return lowered
    try:
        return str(uuid.UUID(tenant))
    except ValueError:
        if not _TENANT_PATTERN.match(tenant) or ".." in tenant:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Invalid Microsoft tenant configuration.",
            )
        return tenant


def get_provider_runtime_config(provider: str) -> dict[str, Any]:
    norm = _normalize_provider(provider)
    if norm == "google":
        return {
            "provider": "google",
            "display_name": "Google",
            "enabled": settings.google_oauth_enabled,
            "client_id": settings.GOOGLE_CLIENT_ID.strip(),
            "client_secret": settings.GOOGLE_CLIENT_SECRET.strip(),
            "redirect_uri": settings.effective_google_redirect_uri,
            "authorize_url": "https://accounts.google.com/o/oauth2/v2/auth",
            "token_url": "https://oauth2.googleapis.com/token",
            "jwks_url": "https://www.googleapis.com/oauth2/v3/certs",
            "scopes": "openid email profile",
            "tenant": None,
        }

    tenant = _validate_microsoft_tenant(settings.MICROSOFT_TENANT)
    return {
        "provider": "microsoft",
        "display_name": "Microsoft",
        "enabled": settings.microsoft_oauth_enabled,
        "client_id": settings.MICROSOFT_CLIENT_ID.strip(),
        "client_secret": settings.MICROSOFT_CLIENT_SECRET.strip(),
        "redirect_uri": settings.effective_microsoft_redirect_uri,
        "authorize_url": f"https://login.microsoftonline.com/{tenant}/oauth2/v2.0/authorize",
        "token_url": f"https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token",
        "jwks_url": f"https://login.microsoftonline.com/{tenant}/discovery/v2.0/keys",
        "scopes": "openid profile email",
        "tenant": tenant,
    }


def get_oauth_providers_status() -> OAuthProvidersStatusResponse:
    g_cfg = get_provider_runtime_config("google")
    m_cfg = get_provider_runtime_config("microsoft")
    return OAuthProvidersStatusResponse(
        google=OAuthProviderStatusItem(
            provider="google",
            display_name="Google",
            enabled=g_cfg["enabled"],
        ),
        microsoft=OAuthProviderStatusItem(
            provider="microsoft",
            display_name="Microsoft",
            enabled=m_cfg["enabled"],
            tenant=m_cfg["tenant"],
        ),
    )


def sanitize_redirect_path(raw_path: str | None) -> str | None:
    if not raw_path:
        return None
    cleaned = raw_path.strip()
    if (
        not cleaned.startswith("/")
        or cleaned.startswith("//")
        or cleaned.startswith("/\\")
        or "://" in cleaned
        or any(ch in cleaned for ch in ("\r", "\n", "\x00"))
    ):
        return None
    return cleaned[:255]


def sanitize_profile_picture_url(raw_url: Any) -> str | None:
    if not isinstance(raw_url, str):
        return None
    cleaned = raw_url.strip()
    if not cleaned or len(cleaned) > 1024 or any(ch.isspace() for ch in cleaned):
        return None
    parsed = urlparse(cleaned)
    if parsed.scheme != "https" or not parsed.netloc:
        return None
    return cleaned


def _fetch_jwks(jwks_url: str, *, force_refresh: bool = False) -> dict[str, Any]:
    now_mono = time.monotonic()
    cached = _JWKS_CACHE.get(jwks_url)
    if cached and not force_refresh and (now_mono - cached[0]) < _JWKS_CACHE_TTL_SECONDS:
        return cached[1]

    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.get(jwks_url)
    except httpx.HTTPError as exc:
        raise OAuthFlowError(
            "oauth_provider_unreachable",
            f"Unable to reach identity provider JWKS endpoint: {exc}",
            audit_action="OAUTH_JWKS_FETCH_FAILED",
        ) from exc

    if resp.status_code != 200:
        raise OAuthFlowError(
            "oauth_provider_unreachable",
            f"Identity provider JWKS endpoint returned HTTP {resp.status_code}.",
            audit_action="OAUTH_JWKS_FETCH_FAILED",
        )
    data = resp.json()
    if not isinstance(data, dict) or not isinstance(data.get("keys"), list):
        raise OAuthFlowError(
            "oauth_invalid_token",
            "Malformed JWKS payload from identity provider.",
            audit_action="OAUTH_JWKS_MALFORMED",
        )
    _JWKS_CACHE[jwks_url] = (now_mono, data)
    return data


def exchange_authorization_code(
    provider_cfg: dict[str, Any],
    *,
    code: str,
    code_verifier: str,
) -> dict[str, Any]:
    form_data = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": provider_cfg["redirect_uri"],
        "client_id": provider_cfg["client_id"],
        "client_secret": provider_cfg["client_secret"],
        "code_verifier": code_verifier,
    }
    try:
        with httpx.Client(timeout=12.0) as client:
            resp = client.post(
                provider_cfg["token_url"],
                data=form_data,
                headers={"Accept": "application/json"},
            )
    except httpx.HTTPError as exc:
        raise OAuthFlowError(
            "oauth_token_exchange_failed",
            f"Failed contacting identity provider token endpoint: {exc}",
            audit_action="OAUTH_TOKEN_EXCHANGE_FAILED",
        ) from exc

    if resp.status_code != 200:
        raise OAuthFlowError(
            "oauth_token_exchange_failed",
            f"Identity provider token exchange failed with status {resp.status_code}.",
            audit_action="OAUTH_TOKEN_EXCHANGE_FAILED",
        )
    payload = resp.json()
    if not isinstance(payload, dict) or not payload.get("id_token"):
        raise OAuthFlowError(
            "oauth_invalid_token",
            "Identity provider token response did not include an OpenID Connect ID token.",
            audit_action="OAUTH_MISSING_ID_TOKEN",
        )
    # Return only what is needed for OIDC validation; never persist provider access/refresh tokens.
    return {"id_token": str(payload["id_token"])}


def _select_jwk_signing_key(jwks_url: str, *, kid: str, alg: str):
    jwks = _fetch_jwks(jwks_url, force_refresh=False)
    matching = next((k for k in jwks.get("keys", []) if isinstance(k, dict) and k.get("kid") == kid), None)
    if matching is None:
        jwks = _fetch_jwks(jwks_url, force_refresh=True)
        matching = next((k for k in jwks.get("keys", []) if isinstance(k, dict) and k.get("kid") == kid), None)
    if matching is None:
        raise OAuthFlowError(
            "oauth_invalid_token",
            "Signing key ID not found in provider JWKS.",
            audit_action="OAUTH_INVALID_ID_TOKEN_KID",
        )

    kty = str(matching.get("kty") or "").upper()
    try:
        if kty == "RSA" and alg.startswith("RS"):
            return jwt.algorithms.RSAAlgorithm.from_jwk(matching)
        if kty == "EC" and alg.startswith("ES"):
            return jwt.algorithms.ECAlgorithm.from_jwk(matching)
    except Exception as exc:
        raise OAuthFlowError(
            "oauth_invalid_token",
            "Unable to parse provider public signing key.",
            audit_action="OAUTH_INVALID_JWK",
        ) from exc

    raise OAuthFlowError(
        "oauth_invalid_token",
        "Unsupported signing key type or algorithm mismatch.",
        audit_action="OAUTH_INVALID_JWK_ALG",
    )


def _validate_provider_claims(
    provider_cfg: dict[str, Any],
    claims: dict[str, Any],
    *,
    expected_nonce_hash: str,
) -> VerifiedOidcIdentity:
    provider = provider_cfg["provider"]

    raw_nonce = claims.get("nonce")
    if not isinstance(raw_nonce, str) or not raw_nonce.strip():
        raise OAuthFlowError(
            "oauth_invalid_nonce",
            "Missing OpenID Connect nonce claim in ID token.",
            audit_action="OAUTH_INVALID_NONCE",
        )
    if not hmac.compare_digest(hash_opaque_token(raw_nonce), expected_nonce_hash):
        raise OAuthFlowError(
            "oauth_invalid_nonce",
            "OpenID Connect nonce mismatch detected.",
            audit_action="OAUTH_INVALID_NONCE",
        )

    raw_sub = claims.get("sub")
    if not isinstance(raw_sub, str) or not raw_sub.strip() or len(raw_sub.strip()) > 255:
        raise OAuthFlowError(
            "oauth_invalid_token",
            "Missing or invalid subject identifier in provider ID token.",
            audit_action="OAUTH_INVALID_SUBJECT",
        )
    subject = raw_sub.strip()

    issuer = str(claims.get("iss") or "").strip()
    tenant_id: str | None = None

    if provider == "google":
        if issuer not in GOOGLE_VALID_ISSUERS:
            raise OAuthFlowError(
                "oauth_invalid_issuer",
                "Invalid Google token issuer.",
                audit_action="OAUTH_INVALID_ISSUER",
            )
        canonical_issuer = "https://accounts.google.com"
        raw_email = claims.get("email")
        email = raw_email.strip().lower() if isinstance(raw_email, str) and "@" in raw_email else None
        email_verified = claims.get("email_verified") is True
        full_name = (
            str(claims.get("name") or "").strip()
            or (email.split("@")[0] if email else "Google User")
        )[:150]
        picture = sanitize_profile_picture_url(claims.get("picture"))
        return VerifiedOidcIdentity(
            provider="google",
            issuer=canonical_issuer,
            subject=subject,
            email=email,
            email_verified=email_verified,
            full_name=full_name,
            profile_picture_url=picture,
        )

    # Microsoft Identity Platform v2.0 tenant-aware issuer & tenant validation
    raw_tid = str(claims.get("tid") or "").strip()
    try:
        tid_uuid = str(uuid.UUID(raw_tid))
    except ValueError as exc:
        raise OAuthFlowError(
            "oauth_invalid_issuer",
            "Missing or malformed tenant claim (tid) in Microsoft ID token.",
            audit_action="OAUTH_INVALID_ISSUER",
        ) from exc

    expected_ms_issuer = f"https://login.microsoftonline.com/{tid_uuid}/v2.0"
    if issuer.lower() != expected_ms_issuer.lower():
        raise OAuthFlowError(
            "oauth_invalid_issuer",
            "Microsoft token issuer does not match token tenant.",
            audit_action="OAUTH_INVALID_ISSUER",
        )

    configured_tenant = str(provider_cfg.get("tenant") or "common").lower()
    if configured_tenant == "consumers" and tid_uuid != MICROSOFT_CONSUMERS_TENANT_ID:
        raise OAuthFlowError(
            "oauth_invalid_issuer",
            "Microsoft token tenant is restricted to personal consumer accounts.",
            audit_action="OAUTH_TENANT_MISMATCH",
        )
    if configured_tenant == "organizations" and tid_uuid == MICROSOFT_CONSUMERS_TENANT_ID:
        raise OAuthFlowError(
            "oauth_invalid_issuer",
            "Microsoft token tenant is restricted to work or school organizational accounts.",
            audit_action="OAUTH_TENANT_MISMATCH",
        )
    if configured_tenant not in {"common", "organizations", "consumers"}:
        # Specific configured tenant GUID or verified domain
        try:
            configured_uuid = str(uuid.UUID(configured_tenant))
            if tid_uuid != configured_uuid:
                raise OAuthFlowError(
                    "oauth_invalid_issuer",
                    "Microsoft token tenant does not match configured directory.",
                    audit_action="OAUTH_TENANT_MISMATCH",
                )
        except ValueError:
            pass

    raw_email = claims.get("email") or claims.get("preferred_username") or claims.get("upn")
    email = raw_email.strip().lower() if isinstance(raw_email, str) and "@" in raw_email else None
    if "email_verified" in claims:
        email_verified = claims.get("email_verified") is True
    elif "xms_edov" in claims:
        email_verified = claims.get("xms_edov") in (True, 1, "1", "true")
    else:
        email_verified = bool(email)

    full_name = (
        str(claims.get("name") or "").strip()
        or (email.split("@")[0] if email else "Microsoft User")
    )[:150]
    picture = sanitize_profile_picture_url(claims.get("picture"))
    tenant_id = tid_uuid

    return VerifiedOidcIdentity(
        provider="microsoft",
        issuer=expected_ms_issuer,
        subject=subject,
        email=email,
        email_verified=email_verified,
        full_name=full_name,
        profile_picture_url=picture,
        tenant_id=tenant_id,
    )


def verify_provider_id_token(
    provider_cfg: dict[str, Any],
    *,
    id_token: str,
    expected_nonce_hash: str,
) -> VerifiedOidcIdentity:
    try:
        header = jwt.get_unverified_header(id_token)
    except InvalidTokenError as exc:
        raise OAuthFlowError(
            "oauth_invalid_token",
            "Malformed OpenID Connect ID token header.",
            audit_action="OAUTH_INVALID_ID_TOKEN",
        ) from exc

    alg = str(header.get("alg") or "")
    kid = str(header.get("kid") or "")
    if alg not in ALLOWED_ID_TOKEN_ALGS or not kid:
        raise OAuthFlowError(
            "oauth_invalid_token",
            "Unsupported or unsigned ID token algorithm.",
            audit_action="OAUTH_UNSUPPORTED_ID_TOKEN_ALG",
        )

    signing_key = _select_jwk_signing_key(provider_cfg["jwks_url"], kid=kid, alg=alg)
    try:
        claims = jwt.decode(
            id_token,
            key=signing_key,
            algorithms=[alg],
            audience=provider_cfg["client_id"],
            leeway=30,
            options={
                "verify_signature": True,
                "verify_exp": True,
                "verify_nbf": True,
                "verify_iat": True,
                "verify_aud": True,
                "require": ["exp", "iat", "iss", "sub"],
            },
        )
    except jwt.ExpiredSignatureError as exc:
        raise OAuthFlowError(
            "oauth_token_expired",
            "Provider ID token has expired.",
            audit_action="OAUTH_EXPIRED_ID_TOKEN",
        ) from exc
    except InvalidTokenError as exc:
        raise OAuthFlowError(
            "oauth_invalid_token",
            f"Provider ID token validation failed: {exc}",
            audit_action="OAUTH_INVALID_ID_TOKEN",
        ) from exc

    return _validate_provider_claims(
        provider_cfg,
        claims,
        expected_nonce_hash=expected_nonce_hash,
    )


def initiate_oauth_flow(
    db: Session,
    *,
    provider: str,
    flow_type: str,
    user: User | None = None,
    token_payload: dict | None = None,
    redirect_path: str | None = None,
    preferred_language: str | None = None,
    preferred_theme: str | None = None,
    request: Request | None = None,
) -> tuple[str, str]:
    provider_cfg = get_provider_runtime_config(provider)
    if not provider_cfg["enabled"]:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"{provider_cfg['display_name']} authentication is not configured on this server.",
        )

    norm_provider = provider_cfg["provider"]
    if flow_type in ("link", "reauth"):
        if user is None or token_payload is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required to link or verify external providers.",
            )
        existing_link = db.scalar(
            select(UserOAuthIdentity).where(
                UserOAuthIdentity.user_id == user.id,
                UserOAuthIdentity.provider == norm_provider,
            )
        )
        if flow_type == "link":
            remaining = get_recent_auth_remaining_seconds(token_payload, settings.RECENT_AUTH_WINDOW_SECONDS)
            if remaining <= 0:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="RECENT_AUTH_REQUIRED: Please confirm your identity before connecting a social provider.",
                )
            if existing_link:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"A {provider_cfg['display_name']} account is already connected to your profile.",
                )
        elif flow_type == "reauth" and not existing_link:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"No {provider_cfg['display_name']} account is connected to reauthenticate with.",
            )

    raw_state = secrets.token_urlsafe(32)
    raw_nonce = secrets.token_urlsafe(32)
    raw_browser_token = secrets.token_urlsafe(32)
    code_verifier, code_challenge = build_pkce_pair()

    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(seconds=max(120, settings.OAUTH_STATE_TTL_SECONDS))
    safe_redirect = sanitize_redirect_path(redirect_path)
    lang = normalize_language_code(preferred_language) if preferred_language else resolve_request_language(request, user)
    theme = normalize_theme_mode(preferred_theme)

    state_row = OAuthAuthState(
        state_hash=hash_opaque_token(raw_state),
        provider=norm_provider,
        flow_type=flow_type,
        code_verifier_encrypted=encrypt_secret(code_verifier),
        nonce_hash=hash_opaque_token(raw_nonce),
        browser_token_hash=hash_opaque_token(raw_browser_token),
        user_id=user.id if user else None,
        redirect_path=safe_redirect,
        client_language=lang,
        client_theme=theme,
        expires_at=expires_at,
    )
    db.add(state_row)
    record_audit_log(
        db,
        action="OAUTH_AUTH_INITIATED",
        entity_type="oauth",
        actor_user_id=user.id if user else None,
        actor_role=user.role.value if user else None,
        metadata={"provider": norm_provider, "flow_type": flow_type},
        request=request,
    )
    db.commit()

    query_params: dict[str, str] = {
        "client_id": provider_cfg["client_id"],
        "response_type": "code",
        "redirect_uri": provider_cfg["redirect_uri"],
        "scope": provider_cfg["scopes"],
        "state": raw_state,
        "nonce": raw_nonce,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
        "response_mode": "query",
    }
    if norm_provider == "google":
        query_params["access_type"] = "online"
        query_params["prompt"] = "login" if flow_type == "reauth" else "select_account"
    else:
        query_params["prompt"] = "login" if flow_type == "reauth" else "select_account"

    auth_url = f"{provider_cfg['authorize_url']}?{urlencode(query_params)}"
    return auth_url, raw_browser_token


def _create_pending_ticket(
    db: Session,
    *,
    ticket_type: str,
    provider: str,
    user_id: uuid.UUID | None = None,
    identity: VerifiedOidcIdentity | None = None,
    redirect_path: str | None = None,
    client_language: str | None = None,
    client_theme: str | None = None,
) -> str:
    raw_ticket = secrets.token_urlsafe(36)
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(seconds=max(60, settings.OAUTH_TICKET_TTL_SECONDS))
    row = OAuthPendingTicket(
        ticket_hash=hash_opaque_token(raw_ticket),
        ticket_type=ticket_type,
        user_id=user_id,
        provider=provider,
        provider_issuer=identity.issuer if identity else None,
        provider_subject=identity.subject if identity else None,
        provider_email=identity.email if identity else None,
        email_verified=identity.email_verified if identity else False,
        full_name=identity.full_name if identity else None,
        profile_picture_url=identity.profile_picture_url if identity else None,
        redirect_path=redirect_path,
        client_language=client_language,
        client_theme=client_theme,
        expires_at=expires_at,
    )
    db.add(row)
    db.flush()
    return raw_ticket


def _build_frontend_callback_url(*, fragment_params: dict[str, str], route: str = "/oauth/callback") -> str:
    base = settings.effective_frontend_url
    return f"{base}{route}#{urlencode(fragment_params)}"


def handle_oauth_callback(
    db: Session,
    *,
    provider: str,
    code: str | None,
    state: str | None,
    error: str | None,
    error_description: str | None,
    browser_cookie: str | None,
    request: Request | None = None,
) -> tuple[str, str | None]:
    """Process OAuth callback and return (frontend_redirect_url, error_code_or_none)."""
    provider_cfg = get_provider_runtime_config(provider)
    norm_provider = provider_cfg["provider"]

    if error:
        err_lower = error.strip().lower()
        error_code = "oauth_cancelled" if err_lower in {"access_denied", "user_cancelled"} else "oauth_provider_error"
        record_audit_log(
            db,
            action="OAUTH_CALLBACK_CANCELLED" if error_code == "oauth_cancelled" else "OAUTH_CALLBACK_PROVIDER_ERROR",
            entity_type="oauth",
            metadata={"provider": norm_provider, "provider_error": err_lower[:64]},
            request=request,
        )
        db.commit()
        return (
            _build_frontend_callback_url(
                fragment_params={"error": error_code, "provider": norm_provider}
            ),
            error_code,
        )

    if not provider_cfg["enabled"]:
        return (
            _build_frontend_callback_url(
                fragment_params={"error": "oauth_provider_unavailable", "provider": norm_provider}
            ),
            "oauth_provider_unavailable",
        )

    if not code or not state:
        record_audit_log(
            db,
            action="OAUTH_CALLBACK_MISSING_PARAMS",
            entity_type="oauth",
            metadata={"provider": norm_provider},
            request=request,
        )
        db.commit()
        return (
            _build_frontend_callback_url(
                fragment_params={"error": "oauth_invalid_state", "provider": norm_provider}
            ),
            "oauth_invalid_state",
        )

    now = datetime.now(timezone.utc)
    state_hash = hash_opaque_token(state)
    state_row = db.scalar(
        select(OAuthAuthState)
        .where(OAuthAuthState.state_hash == state_hash)
        .with_for_update()
    )
    if not state_row or state_row.provider != norm_provider or state_row.consumed_at is not None:
        record_audit_log(
            db,
            action="OAUTH_INVALID_OR_REPLAYED_STATE",
            entity_type="oauth",
            metadata={"provider": norm_provider},
            request=request,
        )
        db.commit()
        return (
            _build_frontend_callback_url(
                fragment_params={"error": "oauth_invalid_state", "provider": norm_provider}
            ),
            "oauth_invalid_state",
        )

    expires_at = state_row.expires_at if state_row.expires_at.tzinfo else state_row.expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        state_row.consumed_at = now
        record_audit_log(
            db,
            action="OAUTH_EXPIRED_STATE",
            entity_type="oauth",
            actor_user_id=state_row.user_id,
            metadata={"provider": norm_provider},
            request=request,
        )
        db.commit()
        return (
            _build_frontend_callback_url(
                fragment_params={"error": "oauth_state_expired", "provider": norm_provider}
            ),
            "oauth_state_expired",
        )

    if state_row.browser_token_hash:
        if not browser_cookie or not hmac.compare_digest(hash_opaque_token(browser_cookie), state_row.browser_token_hash):
            state_row.consumed_at = now
            record_audit_log(
                db,
                action="OAUTH_CSRF_BINDING_MISMATCH",
                entity_type="oauth",
                actor_user_id=state_row.user_id,
                metadata={"provider": norm_provider},
                request=request,
            )
            db.commit()
            return (
                _build_frontend_callback_url(
                    fragment_params={"error": "oauth_csrf_mismatch", "provider": norm_provider}
                ),
                "oauth_csrf_mismatch",
            )

    # Mark state consumed before contacting external endpoints (strict single-use)
    state_row.consumed_at = now
    db.flush()

    try:
        code_verifier = decrypt_secret(state_row.code_verifier_encrypted)
        token_result = exchange_authorization_code(provider_cfg, code=code.strip(), code_verifier=code_verifier)
        verified_identity = verify_provider_id_token(
            provider_cfg,
            id_token=token_result["id_token"],
            expected_nonce_hash=state_row.nonce_hash,
        )
    except OAuthFlowError as exc:
        record_audit_log(
            db,
            action=exc.audit_action or "OAUTH_VERIFICATION_FAILED",
            entity_type="oauth",
            actor_user_id=state_row.user_id,
            metadata={"provider": norm_provider, "error_code": exc.error_code},
            request=request,
        )
        db.commit()
        return (
            _build_frontend_callback_url(
                fragment_params={"error": exc.error_code, "provider": norm_provider}
            ),
            exc.error_code,
        )

    if state_row.flow_type == "reauth":
        user = db.get(User, state_row.user_id) if state_row.user_id else None
        if not user or not user.is_active:
            db.commit()
            return (
                _build_frontend_callback_url(
                    fragment_params={"error": "oauth_account_unavailable", "provider": norm_provider}
                ),
                "oauth_account_unavailable",
            )
        linked = db.scalar(
            select(UserOAuthIdentity).where(
                UserOAuthIdentity.user_id == user.id,
                UserOAuthIdentity.provider == norm_provider,
                UserOAuthIdentity.provider_issuer == verified_identity.issuer,
                UserOAuthIdentity.provider_subject == verified_identity.subject,
            )
        )
        if not linked:
            record_audit_log(
                db,
                action="OAUTH_REAUTH_IDENTITY_MISMATCH",
                entity_type="user",
                entity_id=user.id,
                actor_user_id=user.id,
                actor_role=user.role.value,
                metadata={"provider": norm_provider},
                request=request,
            )
            db.commit()
            return (
                _build_frontend_callback_url(
                    fragment_params={"error": "oauth_reauth_mismatch", "provider": norm_provider}
                ),
                "oauth_reauth_mismatch",
            )
        linked.last_login_at = now
        if verified_identity.email:
            linked.provider_email = verified_identity.email
            linked.email_verified = verified_identity.email_verified
        raw_ticket = _create_pending_ticket(
            db,
            ticket_type="reauth_complete",
            provider=norm_provider,
            user_id=user.id,
            identity=verified_identity,
            redirect_path=state_row.redirect_path,
        )
        record_audit_log(
            db,
            action="USER_REAUTHENTICATED",
            entity_type="user",
            entity_id=user.id,
            actor_user_id=user.id,
            actor_role=user.role.value,
            metadata={"method": f"oauth:{norm_provider}"},
            request=request,
        )
        db.commit()
        return (
            _build_frontend_callback_url(
                fragment_params={"ticket": raw_ticket, "flow": "reauth", "provider": norm_provider}
            ),
            None,
        )

    if state_row.flow_type == "link":
        user = db.get(User, state_row.user_id) if state_row.user_id else None
        if not user or not user.is_active:
            db.commit()
            return (
                _build_frontend_callback_url(
                    fragment_params={"error": "oauth_account_unavailable", "provider": norm_provider}
                ),
                "oauth_account_unavailable",
            )
        conflict_identity = db.scalar(
            select(UserOAuthIdentity).where(
                UserOAuthIdentity.provider == norm_provider,
                UserOAuthIdentity.provider_issuer == verified_identity.issuer,
                UserOAuthIdentity.provider_subject == verified_identity.subject,
            )
        )
        if conflict_identity and conflict_identity.user_id != user.id:
            record_audit_log(
                db,
                action="OAUTH_LINK_CONFLICT_BLOCKED",
                entity_type="user",
                entity_id=user.id,
                actor_user_id=user.id,
                actor_role=user.role.value,
                metadata={"provider": norm_provider},
                request=request,
            )
            db.commit()
            return (
                _build_frontend_callback_url(
                    fragment_params={"error": "oauth_identity_already_linked", "provider": norm_provider}
                ),
                "oauth_identity_already_linked",
            )

        existing_user_provider = db.scalar(
            select(UserOAuthIdentity).where(
                UserOAuthIdentity.user_id == user.id,
                UserOAuthIdentity.provider == norm_provider,
            )
        )
        if existing_user_provider and (
            existing_user_provider.provider_issuer != verified_identity.issuer
            or existing_user_provider.provider_subject != verified_identity.subject
        ):
            record_audit_log(
                db,
                action="OAUTH_PROVIDER_ALREADY_CONNECTED",
                entity_type="user",
                entity_id=user.id,
                actor_user_id=user.id,
                actor_role=user.role.value,
                metadata={"provider": norm_provider},
                request=request,
            )
            db.commit()
            return (
                _build_frontend_callback_url(
                    fragment_params={"error": "oauth_provider_already_connected", "provider": norm_provider}
                ),
                "oauth_provider_already_connected",
            )

        if existing_user_provider:
            existing_user_provider.provider_email = verified_identity.email
            existing_user_provider.email_verified = verified_identity.email_verified
            existing_user_provider.profile_picture_url = verified_identity.profile_picture_url
        else:
            db.add(
                UserOAuthIdentity(
                    user_id=user.id,
                    provider=norm_provider,
                    provider_issuer=verified_identity.issuer,
                    provider_subject=verified_identity.subject,
                    provider_email=verified_identity.email,
                    email_verified=verified_identity.email_verified,
                    profile_picture_url=verified_identity.profile_picture_url,
                )
            )
        raw_ticket = _create_pending_ticket(
            db,
            ticket_type="link_complete",
            provider=norm_provider,
            user_id=user.id,
            identity=verified_identity,
            redirect_path=state_row.redirect_path,
        )
        record_audit_log(
            db,
            action="OAUTH_PROVIDER_LINKED",
            entity_type="user",
            entity_id=user.id,
            actor_user_id=user.id,
            actor_role=user.role.value,
            metadata={
                "provider": norm_provider,
                "email_verified": verified_identity.email_verified,
            },
            request=request,
        )
        db.commit()
        return (
            _build_frontend_callback_url(
                fragment_params={"ticket": raw_ticket, "flow": "link", "provider": norm_provider}
            ),
            None,
        )

    # Standard login / registration flow: identify returning user ONLY by stable (provider, issuer, subject).
    linked_identity = db.scalar(
        select(UserOAuthIdentity).where(
            UserOAuthIdentity.provider == norm_provider,
            UserOAuthIdentity.provider_issuer == verified_identity.issuer,
            UserOAuthIdentity.provider_subject == verified_identity.subject,
        )
    )
    if linked_identity:
        user = db.get(User, linked_identity.user_id)
        if not user or not user.is_active:
            record_audit_log(
                db,
                action="OAUTH_LOGIN_BLOCKED_INACTIVE",
                entity_type="user",
                entity_id=user.id if user else None,
                metadata={"provider": norm_provider},
                request=request,
            )
            db.commit()
            return (
                _build_frontend_callback_url(
                    fragment_params={"error": "oauth_account_disabled", "provider": norm_provider}
                ),
                "oauth_account_disabled",
            )
        if user.locked_until:
            locked_until = (
                user.locked_until if user.locked_until.tzinfo else user.locked_until.replace(tzinfo=timezone.utc)
            )
            if locked_until > now:
                db.commit()
                return (
                    _build_frontend_callback_url(
                        fragment_params={"error": "oauth_account_locked", "provider": norm_provider}
                    ),
                    "oauth_account_locked",
                )
        if user.role == UserRole.INSTITUTION and _resolve_user_institution(db, user) is None:
            db.commit()
            return (
                _build_frontend_callback_url(
                    fragment_params={"error": "oauth_institution_rep_inactive", "provider": norm_provider}
                ),
                "oauth_institution_rep_inactive",
            )

        # Safely update provider metadata even if email changed or is missing in this assertion.
        if verified_identity.email is not None:
            linked_identity.provider_email = verified_identity.email
            linked_identity.email_verified = verified_identity.email_verified
        if verified_identity.profile_picture_url is not None:
            linked_identity.profile_picture_url = verified_identity.profile_picture_url
        linked_identity.last_login_at = now

        if user.totp_enabled:
            raw_ticket = _create_pending_ticket(
                db,
                ticket_type="mfa_challenge",
                provider=norm_provider,
                user_id=user.id,
                identity=verified_identity,
                redirect_path=state_row.redirect_path,
            )
            record_audit_log(
                db,
                action="OAUTH_MFA_CHALLENGE_ISSUED",
                entity_type="user",
                entity_id=user.id,
                actor_user_id=user.id,
                actor_role=user.role.value,
                metadata={"provider": norm_provider},
                request=request,
            )
            db.commit()
            return (
                _build_frontend_callback_url(
                    fragment_params={"ticket": raw_ticket, "flow": "mfa", "provider": norm_provider}
                ),
                None,
            )

        raw_ticket = _create_pending_ticket(
            db,
            ticket_type="session_exchange",
            provider=norm_provider,
            user_id=user.id,
            identity=verified_identity,
            redirect_path=state_row.redirect_path,
        )
        db.commit()
        return (
            _build_frontend_callback_url(
                fragment_params={"ticket": raw_ticket, "flow": "login", "provider": norm_provider}
            ),
            None,
        )

    # New external identity: verify verified email exists & never auto-merge with an existing CertiChain account.
    if not verified_identity.email or not verified_identity.email_verified:
        record_audit_log(
            db,
            action="OAUTH_LOGIN_REJECTED_UNVERIFIED_EMAIL",
            entity_type="oauth",
            metadata={"provider": norm_provider, "has_email": bool(verified_identity.email)},
            request=request,
        )
        db.commit()
        return (
            _build_frontend_callback_url(
                fragment_params={"error": "oauth_email_unverified", "provider": norm_provider}
            ),
            "oauth_email_unverified",
        )

    existing_email_user = db.scalar(select(User).where(User.email == verified_identity.email))
    if existing_email_user:
        record_audit_log(
            db,
            action="OAUTH_EXISTING_ACCOUNT_LINK_REQUIRED",
            entity_type="user",
            entity_id=existing_email_user.id,
            metadata={"provider": norm_provider},
            request=request,
        )
        db.commit()
        return (
            _build_frontend_callback_url(
                fragment_params={"error": "oauth_existing_account_link_required", "provider": norm_provider}
            ),
            "oauth_existing_account_link_required",
        )

    raw_ticket = _create_pending_ticket(
        db,
        ticket_type="onboarding",
        provider=norm_provider,
        identity=verified_identity,
        redirect_path=state_row.redirect_path,
        client_language=state_row.client_language,
        client_theme=state_row.client_theme,
    )
    record_audit_log(
        db,
        action="OAUTH_ONBOARDING_STARTED",
        entity_type="oauth",
        metadata={"provider": norm_provider},
        request=request,
    )
    db.commit()
    return (
        _build_frontend_callback_url(
            fragment_params={"ticket": raw_ticket, "flow": "onboarding", "provider": norm_provider}
        ),
        None,
    )


def _load_pending_ticket(
    db: Session,
    *,
    raw_ticket: str,
    allowed_types: tuple[str, ...],
    mark_consumed: bool = True,
) -> OAuthPendingTicket:
    now = datetime.now(timezone.utc)
    ticket_hash = hash_opaque_token(raw_ticket)
    row = db.scalar(
        select(OAuthPendingTicket)
        .where(
            OAuthPendingTicket.ticket_hash == ticket_hash,
            OAuthPendingTicket.ticket_type.in_(allowed_types),
            OAuthPendingTicket.consumed_at.is_(None),
        )
        .with_for_update()
    )
    if not row:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or already used OAuth verification ticket.",
        )
    expires_at = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        row.consumed_at = now
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="OAuth verification ticket has expired. Please sign in again.",
        )
    if mark_consumed:
        row.consumed_at = now
    db.flush()
    return row


def _consume_ticket(
    db: Session,
    *,
    raw_ticket: str,
    allowed_types: tuple[str, ...],
) -> OAuthPendingTicket:
    return _load_pending_ticket(db, raw_ticket=raw_ticket, allowed_types=allowed_types, mark_consumed=True)


def _issue_oauth_session(
    db: Session,
    *,
    user: User,
    provider: str,
    request: Request | None = None,
) -> TokenResponse:
    now = datetime.now(timezone.utc)
    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login_at = now
    auth_method_val = "email_otp" if provider == "email_otp" else f"oauth:{provider}"
    access_token, _, _ = create_access_token(
        subject=str(user.id),
        role=user.role.value,
        token_version=user.token_version,
        auth_method=auth_method_val,
        auth_time=int(now.timestamp()),
    )
    refresh_raw, _ = _issue_refresh_token(db, user=user, request=request)
    record_audit_log(
        db,
        action="OAUTH_LOGIN_SUCCESS",
        entity_type="user",
        entity_id=user.id,
        actor_user_id=user.id,
        actor_role=user.role.value,
        metadata={"provider": provider},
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


def exchange_oauth_ticket(
    db: Session,
    *,
    raw_ticket: str,
    request: Request | None = None,
) -> OAuthExchangeResponse:
    ticket_row = _consume_ticket(
        db,
        raw_ticket=raw_ticket,
        allowed_types=("session_exchange", "onboarding", "mfa_challenge", "link_complete", "reauth_complete"),
    )

    if ticket_row.ticket_type in ("session_exchange", "reauth_complete"):
        user = db.get(User, ticket_row.user_id) if ticket_row.user_id else None
        if not user or not user.is_active:
            db.commit()
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This user account is deactivated.")
        if user.role == UserRole.INSTITUTION and _resolve_user_institution(db, user) is None:
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your institution representative access has been deactivated or suspended.",
            )
        token_res = _issue_oauth_session(db, user=user, provider=ticket_row.provider, request=request)
        return OAuthExchangeResponse(
            flow_type="reauth" if ticket_row.ticket_type == "reauth_complete" else "login",
            provider=ticket_row.provider,
            access_token=token_res.access_token,
            refresh_token=token_res.refresh_token,
            expires_in_minutes=token_res.expires_in_minutes,
            user=token_res.user,
            redirect_path=ticket_row.redirect_path,
        )

    if ticket_row.ticket_type == "link_complete":
        user = db.get(User, ticket_row.user_id) if ticket_row.user_id else None
        db.commit()
        return OAuthExchangeResponse(
            flow_type="link",
            provider=ticket_row.provider,
            message=f"{ticket_row.provider.title()} account connected successfully.",
            user=_build_user_summary(db, user) if user else None,
            redirect_path=ticket_row.redirect_path,
        )

    if ticket_row.ticket_type == "mfa_challenge":
        next_ticket = _create_pending_ticket(
            db,
            ticket_type="mfa_submit",
            provider=ticket_row.provider,
            user_id=ticket_row.user_id,
            redirect_path=ticket_row.redirect_path,
        )
        db.commit()
        return OAuthExchangeResponse(
            flow_type="mfa",
            provider=ticket_row.provider,
            mfa_ticket=next_ticket,
            message="MFA_REQUIRED: Two-factor authentication code required.",
            redirect_path=ticket_row.redirect_path,
        )

    # ticket_type == "onboarding" -> issue rotated single-use onboarding_submit ticket
    identity = VerifiedOidcIdentity(
        provider=ticket_row.provider,
        issuer=ticket_row.provider_issuer or "",
        subject=ticket_row.provider_subject or "",
        email=ticket_row.provider_email,
        email_verified=bool(ticket_row.email_verified),
        full_name=ticket_row.full_name or "CertiChain User",
        profile_picture_url=ticket_row.profile_picture_url,
    )
    next_ticket = _create_pending_ticket(
        db,
        ticket_type="onboarding_submit",
        provider=ticket_row.provider,
        identity=identity,
        redirect_path=ticket_row.redirect_path,
        client_language=ticket_row.client_language,
        client_theme=ticket_row.client_theme,
    )
    db.commit()
    return OAuthExchangeResponse(
        flow_type="onboarding",
        provider=ticket_row.provider,
        mfa_ticket=next_ticket,
        onboarding_profile=OAuthOnboardingProfile(
            provider=ticket_row.provider,
            email=ticket_row.provider_email or "",
            email_verified=bool(ticket_row.email_verified),
            full_name=ticket_row.full_name or "CertiChain User",
            profile_picture_url=ticket_row.profile_picture_url,
            allowed_roles=[UserRole.STUDENT, UserRole.EMPLOYER, UserRole.INSTITUTION],
        ),
        redirect_path=ticket_row.redirect_path,
    )


def verify_oauth_mfa(
    db: Session,
    *,
    payload: OAuthMfaVerifyRequest,
    request: Request | None = None,
) -> TokenResponse:
    now = datetime.now(timezone.utc)
    ticket_row = _load_pending_ticket(
        db,
        raw_ticket=payload.ticket,
        allowed_types=("mfa_challenge", "mfa_submit"),
        mark_consumed=False,
    )
    user = db.get(User, ticket_row.user_id) if ticket_row.user_id else None
    if not user or not user.is_active:
        ticket_row.consumed_at = now
        db.commit()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This user account is deactivated.")
    if user.locked_until:
        locked_until = user.locked_until if user.locked_until.tzinfo else user.locked_until.replace(tzinfo=timezone.utc)
        if locked_until > now:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Account temporarily locked due to repeated failed sign-in attempts. Try again later.",
            )
    if user.role == UserRole.INSTITUTION and _resolve_user_institution(db, user) is None:
        ticket_row.consumed_at = now
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your institution representative access has been deactivated or suspended.",
        )
    if user.totp_enabled:
        try:
            factor_used = verify_user_mfa_factor(
                db,
                user=user,
                totp_code=payload.totp_code,
                recovery_code=payload.recovery_code,
            )
        except HTTPException:
            user.failed_login_attempts += 1
            if user.failed_login_attempts >= settings.MAX_FAILED_LOGIN_ATTEMPTS:
                user.locked_until = now + timedelta(minutes=settings.LOGIN_LOCKOUT_MINUTES)
                ticket_row.consumed_at = now
            record_audit_log(
                db,
                action="OAUTH_MFA_LOGIN_FAILED",
                entity_type="user",
                entity_id=user.id,
                actor_user_id=user.id,
                actor_role=user.role.value,
                metadata={"provider": ticket_row.provider},
                request=request,
            )
            db.commit()
            raise
        record_audit_log(
            db,
            action="OAUTH_MFA_LOGIN_VERIFIED",
            entity_type="user",
            entity_id=user.id,
            actor_user_id=user.id,
            actor_role=user.role.value,
            metadata={"provider": ticket_row.provider, "factor": factor_used},
            request=request,
        )

    ticket_row.consumed_at = now
    return _issue_oauth_session(db, user=user, provider=ticket_row.provider, request=request)


def _assert_onboarding_identity_available(db: Session, ticket_row: OAuthPendingTicket) -> str:
    if not ticket_row.provider_email or not ticket_row.email_verified:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A verified email address is required for registration.",
        )
    if ticket_row.provider != "email_otp":
        if not ticket_row.provider_issuer or not ticket_row.provider_subject:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Incomplete provider identity.")

        existing_link = db.scalar(
            select(UserOAuthIdentity).where(
                UserOAuthIdentity.provider == ticket_row.provider,
                UserOAuthIdentity.provider_issuer == ticket_row.provider_issuer,
                UserOAuthIdentity.provider_subject == ticket_row.provider_subject,
            )
        )
        if existing_link:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This external account is already linked to a CertiChain user.",
            )

    normalized_email = ticket_row.provider_email.strip().lower()
    if db.scalar(select(User).where(User.email == normalized_email)):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists. Sign in to connect your social provider.",
        )
    return normalized_email


def complete_oauth_onboarding(
    db: Session,
    *,
    payload: OAuthOnboardingCompleteRequest,
    request: Request | None = None,
) -> TokenResponse:
    if payload.role not in (UserRole.STUDENT, UserRole.EMPLOYER):
        record_audit_log(
            db,
            action="OAUTH_PRIVILEGE_ESCALATION_BLOCKED",
            entity_type="oauth",
            metadata={"attempted_role": str(payload.role)},
            request=request,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Public OAuth onboarding is restricted to Student and Employer roles.",
        )

    ticket_row = _load_pending_ticket(
        db,
        raw_ticket=payload.ticket,
        allowed_types=("onboarding", "onboarding_submit"),
        mark_consumed=False,
    )
    normalized_email = _assert_onboarding_identity_available(db, ticket_row)
    now = datetime.now(timezone.utc)
    ticket_row.consumed_at = now

    preferred_lang = normalize_language_code(
        payload.preferred_language or ticket_row.client_language or resolve_request_language(request)
    )
    preferred_theme = normalize_theme_mode(payload.preferred_theme or ticket_row.client_theme)

    user = User(
        email=normalized_email,
        password_hash=None,
        full_name=payload.full_name.strip(),
        role=payload.role,
        is_active=True,
        preferred_language=preferred_lang,
        preferred_theme=preferred_theme,
        last_login_at=now,
    )
    db.add(user)
    db.flush()

    if ticket_row.provider != "email_otp":
        db.add(
            UserOAuthIdentity(
                user_id=user.id,
                provider=ticket_row.provider,
                provider_issuer=ticket_row.provider_issuer or "",
                provider_subject=ticket_row.provider_subject or "",
                provider_email=normalized_email,
                email_verified=bool(ticket_row.email_verified),
                profile_picture_url=ticket_row.profile_picture_url,
                last_login_at=now,
            )
        )
    record_audit_log(
        db,
        action="EMAIL_OTP_USER_REGISTERED" if ticket_row.provider == "email_otp" else "OAUTH_USER_REGISTERED",
        entity_type="user",
        entity_id=user.id,
        actor_user_id=user.id,
        actor_role=user.role.value,
        metadata={
            "provider": ticket_row.provider,
            "role": user.role.value,
            "terms_accepted": True,
            "privacy_accepted": True,
        },
        request=request,
    )
    return _issue_oauth_session(db, user=user, provider=ticket_row.provider, request=request)


def complete_oauth_institution_onboarding(
    db: Session,
    *,
    payload: OAuthInstitutionOnboardingRequest,
    request: Request | None = None,
):
    from app.schemas.auth import InstitutionRegisterResponse

    ticket_row = _load_pending_ticket(
        db,
        raw_ticket=payload.ticket,
        allowed_types=("onboarding", "onboarding_submit"),
        mark_consumed=False,
    )
    normalized_email = _assert_onboarding_identity_available(db, ticket_row)

    normalized_code = payload.institution_code.strip().upper()
    normalized_reg = payload.registration_number.strip()
    if db.scalar(select(Institution).where(Institution.institution_code == normalized_code)):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Institution code is already in use.")
    if db.scalar(select(Institution).where(Institution.registration_number == normalized_reg)):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Institution registration number is already registered.",
        )

    now = datetime.now(timezone.utc)
    ticket_row.consumed_at = now
    preferred_lang = normalize_language_code(
        payload.preferred_language or ticket_row.client_language or resolve_request_language(request)
    )
    preferred_theme = normalize_theme_mode(payload.preferred_theme or ticket_row.client_theme)

    user = User(
        email=normalized_email,
        password_hash=None,
        full_name=payload.rep_full_name.strip(),
        role=UserRole.INSTITUTION,
        is_active=True,
        preferred_language=preferred_lang,
        preferred_theme=preferred_theme,
        last_login_at=now,
    )
    db.add(user)
    db.flush()

    if ticket_row.provider != "email_otp":
        db.add(
            UserOAuthIdentity(
                user_id=user.id,
                provider=ticket_row.provider,
                provider_issuer=ticket_row.provider_issuer or "",
                provider_subject=ticket_row.provider_subject or "",
                provider_email=normalized_email,
                email_verified=bool(ticket_row.email_verified),
                profile_picture_url=ticket_row.profile_picture_url,
                last_login_at=now,
            )
        )

    institution = Institution(
        owner_user_id=user.id,
        name=payload.institution_name.strip(),
        institution_code=normalized_code,
        registration_number=normalized_reg,
        institution_type=payload.institution_type.strip(),
        affiliated_university=payload.affiliated_university.strip() if payload.affiliated_university else None,
        year_of_establishment=payload.year_of_establishment,
        official_email=(payload.official_email or normalized_email).strip().lower(),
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

    db.add(
        InstitutionRepresentative(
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
    )
    db.add(
        InstitutionVerificationHistory(
            institution_id=institution.id,
            previous_status="NEW",
            new_status=InstitutionStatus.PENDING.value,
            action_type="SUBMITTED",
            actor_user_id=user.id,
            actor_name=user.full_name,
            remarks=(
                "Initial institutional registration submitted via Email OTP onboarding."
                if ticket_row.provider == "email_otp"
                else f"Initial institutional registration submitted via {ticket_row.provider.title()} OAuth onboarding."
            ),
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
        action="EMAIL_OTP_INSTITUTION_REGISTERED" if ticket_row.provider == "email_otp" else "OAUTH_INSTITUTION_REGISTERED",
        entity_type="institution",
        entity_id=institution.id,
        actor_user_id=user.id,
        actor_role=user.role.value,
        metadata={
            "provider": ticket_row.provider,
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
        auth_method="email_otp" if ticket_row.provider == "email_otp" else f"oauth:{ticket_row.provider}",
        auth_time=int(now.timestamp()),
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


def list_oauth_connections(
    db: Session,
    *,
    user: User,
    token_payload: dict,
) -> OAuthConnectionsResponse:
    rows = {
        row.provider: row
        for row in db.scalars(select(UserOAuthIdentity).where(UserOAuthIdentity.user_id == user.id))
    }
    remaining = get_recent_auth_remaining_seconds(token_payload, settings.RECENT_AUTH_WINDOW_SECONDS)
    has_password = bool(user.password_hash)
    auth_methods_count = (1 if has_password else 0) + len(rows)

    connections: list[OAuthConnectionItem] = []
    for provider_name in SUPPORTED_OAUTH_PROVIDERS:
        cfg = get_provider_runtime_config(provider_name)
        row = rows.get(provider_name)
        connections.append(
            OAuthConnectionItem(
                provider=provider_name,
                display_name=cfg["display_name"],
                enabled=cfg["enabled"],
                connected=row is not None,
                provider_email=row.provider_email if row else None,
                email_verified=bool(row.email_verified) if row else False,
                profile_picture_url=row.profile_picture_url if row else None,
                connected_at=row.created_at if row else None,
                last_login_at=row.last_login_at if row else None,
            )
        )

    return OAuthConnectionsResponse(
        has_password=has_password,
        auth_methods_count=auth_methods_count,
        recent_auth_valid=remaining > 0,
        recent_auth_expires_in_seconds=remaining,
        connections=connections,
    )


def unlink_oauth_provider(
    db: Session,
    *,
    user: User,
    provider: str,
    token_payload: dict,
    payload: OAuthUnlinkRequest | None = None,
    request: Request | None = None,
) -> OAuthConnectionsResponse:
    norm_provider = _normalize_provider(provider)
    identity = db.scalar(
        select(UserOAuthIdentity)
        .where(UserOAuthIdentity.user_id == user.id, UserOAuthIdentity.provider == norm_provider)
        .with_for_update()
    )
    if not identity:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No connected {norm_provider.title()} account found.",
        )

    # Require recent authentication OR explicit inline password (+ MFA) confirmation.
    recent_remaining = get_recent_auth_remaining_seconds(token_payload, settings.RECENT_AUTH_WINDOW_SECONDS)
    inline_pw = payload.current_password if payload else None
    if inline_pw and user.password_hash:
        if not verify_password(inline_pw, user.password_hash):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Current password is incorrect.")
        if user.totp_enabled:
            verify_user_mfa_factor(
                db,
                user=user,
                totp_code=payload.totp_code if payload else None,
                recovery_code=payload.recovery_code if payload else None,
            )
    elif recent_remaining <= 0:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="RECENT_AUTH_REQUIRED: Please reauthenticate before disconnecting a sign-in provider.",
        )

    total_oauth_count = db.scalar(
        select(func.count(UserOAuthIdentity.id)).where(UserOAuthIdentity.user_id == user.id)
    ) or 0
    total_methods = (1 if user.password_hash else 0) + int(total_oauth_count)
    if total_methods <= 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="CANNOT_REMOVE_LAST_AUTH_METHOD: Set a local password or connect another provider before disconnecting your only sign-in method.",
        )

    db.delete(identity)
    record_audit_log(
        db,
        action="OAUTH_PROVIDER_UNLINKED",
        entity_type="user",
        entity_id=user.id,
        actor_user_id=user.id,
        actor_role=user.role.value,
        metadata={"provider": norm_provider},
        request=request,
    )
    db.commit()
    return list_oauth_connections(db, user=user, token_payload=token_payload)
