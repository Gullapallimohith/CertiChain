"""Offline multilingual translator, verification payload localizer, and API error localizer."""

from functools import lru_cache
import json
from pathlib import Path
from typing import Any
from fastapi import Request

from app.i18n.languages import DEFAULT_LANGUAGE, get_language_meta, is_supported_language, normalize_language_code
from app.models.enums import NotificationType
from app.models.user import User

CATALOG_DIR = Path(__file__).resolve().parent / "catalog"


class _SafeFormatDict(dict):
    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


@lru_cache(maxsize=16)
def load_catalog(lang: str) -> dict[str, Any]:
    norm = normalize_language_code(lang, DEFAULT_LANGUAGE)
    path = CATALOG_DIR / f"{norm}.json"
    if not path.exists():
        path = CATALOG_DIR / f"{DEFAULT_LANGUAGE}.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _deep_get(data: dict[str, Any], key: str) -> Any:
    cur: Any = data
    for part in key.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def translate_key(lang: str | None, key: str, **params: Any) -> str:
    norm = normalize_language_code(lang, DEFAULT_LANGUAGE)
    val = _deep_get(load_catalog(norm), key)
    if val is None and norm != DEFAULT_LANGUAGE:
        val = _deep_get(load_catalog(DEFAULT_LANGUAGE), key)
    if val is None:
        return key
    text = str(val)
    if params:
        try:
            return text.format_map(_SafeFormatDict(params))
        except Exception:
            return text
    return text


def _parse_accept_language(header_val: str | None) -> str | None:
    if not header_val:
        return None
    candidates: list[tuple[float, str]] = []
    for chunk in header_val.split(","):
        part = chunk.strip()
        if not part:
            continue
        pieces = [p.strip() for p in part.split(";")]
        tag = pieces[0]
        q = 1.0
        for p in pieces[1:]:
            if p.startswith("q="):
                try:
                    q = float(p[2:])
                except ValueError:
                    q = 0.0
        if is_supported_language(tag):
            candidates.append((q, normalize_language_code(tag)))
    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0], reverse=True)
    return candidates[0][1]


def resolve_request_language(
    request: Request | None = None,
    current_user: User | None = None,
    explicit_lang: str | None = None,
) -> str:
    if explicit_lang and is_supported_language(explicit_lang):
        return normalize_language_code(explicit_lang)
    if request is not None:
        query_lang = request.query_params.get("lang")
        if query_lang and is_supported_language(query_lang):
            return normalize_language_code(query_lang)
        header_custom = request.headers.get("X-CertiChain-Lang")
        if header_custom and is_supported_language(header_custom):
            return normalize_language_code(header_custom)
        if current_user is not None and is_supported_language(getattr(current_user, "preferred_language", None)):
            return normalize_language_code(current_user.preferred_language)
        accept_lang = _parse_accept_language(request.headers.get("Accept-Language"))
        if accept_lang:
            return accept_lang
    if current_user is not None and is_supported_language(getattr(current_user, "preferred_language", None)):
        return normalize_language_code(current_user.preferred_language)
    return DEFAULT_LANGUAGE


def localize_verification_payload(payload: dict[str, Any], lang: str | None) -> dict[str, Any]:
    """Localize verification headings, messages, origin label, and step descriptions without mutating state codes."""
    norm = normalize_language_code(lang, DEFAULT_LANGUAGE)
    out = dict(payload)
    out["language"] = norm
    if norm == DEFAULT_LANGUAGE:
        return out

    status_code = str(out.get("verification_status") or "")
    label_val = _deep_get(load_catalog(norm), f"verification.labels.{status_code}")
    if label_val:
        out["verification_label"] = str(label_val)

    msg_val = _deep_get(load_catalog(norm), f"verification.messages.{status_code}")
    if msg_val:
        out["message"] = str(msg_val).format_map(
            _SafeFormatDict(
                certificate_code=out.get("certificate_code") or "",
                institution_name=out.get("institution_name") or "",
                network_name=out.get("network_name") or "blockchain",
            )
        )

    origin = str(out.get("credential_origin") or "")
    if origin == "LEGACY_INSTITUTION_VERIFIED":
        out["origin_label"] = translate_key(norm, "verification.origin.LEGACY")
    elif origin == "BLOCKCHAIN_ISSUED":
        out["origin_label"] = translate_key(norm, "verification.origin.NATIVE")

    localized_steps = []
    for step in out.get("verification_steps") or []:
        s_copy = dict(step)
        key = str(s_copy.get("key") or "")
        st = str(s_copy.get("status") or "")
        lbl = _deep_get(load_catalog(norm), f"steps.labels.{key}")
        if lbl:
            s_copy["label"] = str(lbl)
        det = _deep_get(load_catalog(norm), f"steps.details.{key}.{st}")
        if det:
            s_copy["detail"] = str(det).format_map(
                _SafeFormatDict(
                    certificate_code=out.get("certificate_code") or "",
                    institution_name=out.get("institution_name") or "",
                    network_name=out.get("network_name") or "blockchain",
                    verification_label=out.get("verification_label") or "",
                )
            )
        localized_steps.append(s_copy)
    out["verification_steps"] = localized_steps
    return out


def localize_receipt_validation_payload(payload: dict[str, Any], lang: str | None) -> dict[str, Any]:
    norm = normalize_language_code(lang, DEFAULT_LANGUAGE)
    out = dict(payload)
    if norm == DEFAULT_LANGUAGE:
        return out

    if out.get("authenticity_valid"):
        out["authenticity_message"] = translate_key(norm, "receipt_validation.authentic_message")
    else:
        out["authenticity_message"] = translate_key(norm, "receipt_validation.tampered_message")

    hist_status = str(out.get("historical_status") or "")
    hist_lbl = _deep_get(load_catalog(norm), f"verification.labels.{hist_status}")
    if hist_lbl:
        out["historical_label"] = str(hist_lbl)

    curr_status = str(out.get("current_certificate_status") or "")
    if curr_status:
        curr_lbl = _deep_get(load_catalog(norm), f"verification.labels.{curr_status}")
        if curr_lbl:
            out["current_certificate_label"] = str(curr_lbl)
        curr_msg = _deep_get(load_catalog(norm), f"verification.messages.{curr_status}")
        if curr_msg:
            out["current_certificate_message"] = str(curr_msg).format_map(
                _SafeFormatDict(
                    certificate_code=out.get("certificate_code") or "",
                    institution_name=out.get("institution_name") or "",
                    network_name=out.get("network_name") or "blockchain",
                )
            )
    return out


def localize_notification_for_type(
    notification_type: NotificationType,
    *,
    lang: str | None,
    fallback_title: str,
    fallback_message: str,
) -> tuple[str, str]:
    norm = normalize_language_code(lang, DEFAULT_LANGUAGE)
    if norm == DEFAULT_LANGUAGE:
        return fallback_title, fallback_message
    key = notification_type.value
    title = _deep_get(load_catalog(norm), f"notifications.{key}.title")
    msg = _deep_get(load_catalog(norm), f"notifications.{key}.message")
    return (
        str(title) if title else fallback_title,
        f"{msg} ({fallback_message})" if msg and fallback_message else (str(msg) if msg else fallback_message),
    )


def get_email_localized_chrome(lang: str | None, *, recipient_name: str, action_title: str) -> dict[str, str]:
    norm = normalize_language_code(lang, DEFAULT_LANGUAGE)
    meta = get_language_meta(norm)
    return {
        "lang": norm,
        "dir": meta["dir"],
        "brand": translate_key(norm, "emails.brand"),
        "greeting": translate_key(norm, "emails.greeting", name=recipient_name),
        "cta_label": translate_key(norm, "emails.cta_label"),
        "footer": translate_key(norm, "emails.footer"),
        "subject": f"{translate_key(norm, 'emails.subject_prefix')}: {action_title[:160]}",
    }


_ERROR_RULES: list[tuple[str, str]] = [
    ("invalid email or password", "AUTH_INVALID_CREDENTIALS"),
    ("account is deactivated", "AUTH_ACCOUNT_DISABLED"),
    ("too many failed login attempts", "AUTH_ACCOUNT_LOCKED"),
    ("mfa_required", "AUTH_MFA_REQUIRED"),
    ("invalid authenticator otp", "AUTH_INVALID_MFA"),
    ("an account with this email already exists", "AUTH_DUPLICATE_EMAIL"),
    ("invalid or expired refresh token", "AUTH_INVALID_REFRESH"),
    ("connected wallet", "WALLET_ADDRESS_MISMATCH"),
    ("wallet challenge expired", "WALLET_CHALLENGE_EXPIRED"),
    ("does not match your institution", "WALLET_INSTITUTION_MISMATCH"),
    ("certificate not found", "CERT_NOT_FOUND"),
    ("only approved institutions", "INSTITUTION_NOT_APPROVED"),
    ("suspended institutions cannot issue", "INSTITUTION_SUSPENDED"),
    ("blockchain rpc", "BLOCKCHAIN_RPC_UNAVAILABLE"),
    ("file rejected by malware scanner", "UPLOAD_MALWARE_DETECTED"),
    ("only pdf", "UPLOAD_INVALID_PDF"),
    ("unsupported language", "PREFERENCE_UNSUPPORTED_LANGUAGE"),
    ("unsupported theme", "PREFERENCE_UNSUPPORTED_THEME"),
    ("recent_auth_required", "AUTH_RECENT_AUTH_REQUIRED"),
    ("cannot_remove_last_auth_method", "OAUTH_LAST_AUTH_METHOD"),
    ("authentication is not configured", "OAUTH_PROVIDER_UNAVAILABLE"),
    ("invalid or already used oauth verification ticket", "OAUTH_TICKET_INVALID"),
    ("oauth verification ticket has expired", "OAUTH_TICKET_EXPIRED"),
    ("already connected to your profile", "OAUTH_PROVIDER_ALREADY_LINKED"),
    ("already linked to a certichain user", "OAUTH_IDENTITY_IN_USE"),
    ("student verification token has expired", "STUDENT_LINK_TOKEN_EXPIRED"),
    ("no local password is set", "AUTH_NO_LOCAL_PASSWORD"),
    ("otp_cooldown_active", "EMAIL_OTP_COOLDOWN"),
    ("otp_invalid_or_expired", "EMAIL_OTP_INVALID_OR_EXPIRED"),
    ("otp_max_attempts", "EMAIL_OTP_MAX_ATTEMPTS"),
    ("email otp delivery is temporarily unavailable", "EMAIL_OTP_DELIVERY_UNAVAILABLE"),
    ("unable to send verification email", "EMAIL_OTP_DELIVERY_UNAVAILABLE"),
]


def localize_api_error_detail(detail: Any, lang: str | None) -> tuple[str | None, Any]:
    if not isinstance(detail, str):
        return None, detail
    lower = detail.lower()
    matched_code = None
    for substr, err_code in _ERROR_RULES:
        if substr in lower:
            matched_code = err_code
            break
    if not matched_code:
        return None, detail
    norm = normalize_language_code(lang, DEFAULT_LANGUAGE)
    if norm == DEFAULT_LANGUAGE:
        return matched_code, detail
    translated = _deep_get(load_catalog(norm), f"errors.{matched_code}")
    return matched_code, (str(translated) if translated else detail)
