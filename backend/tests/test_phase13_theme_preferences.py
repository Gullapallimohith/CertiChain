import json
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import inspect, select

from app.i18n.languages import SUPPORTED_LANGUAGE_CODES
from app.i18n.themes import DEFAULT_THEME, SUPPORTED_THEME_CODES, is_supported_theme, normalize_theme_mode
from app.models.audit_log import AuditLog
from app.models.user import User
from tests.conftest import TEST_ENGINE, auth_headers, login_and_get_token


def test_theme_helpers_and_user_column_exist():
    assert DEFAULT_THEME == "system"
    assert SUPPORTED_THEME_CODES == ("light", "dark", "system")
    assert is_supported_theme("LIGHT") is True
    assert is_supported_theme("Dark") is True
    assert is_supported_theme("system") is True
    assert is_supported_theme("neon") is False
    assert normalize_theme_mode("  DARK ") == "dark"
    assert normalize_theme_mode("invalid", fallback="light") == "light"

    inspector = inspect(TEST_ENGINE)
    user_cols = {c["name"] for c in inspector.get_columns("users")}
    assert "preferred_theme" in user_cols


def test_user_theme_preference_persistence_and_independence_from_language(
    client: TestClient, db_session
):
    # Register user with explicit preferred_theme='dark' and preferred_language='te'
    reg = client.post(
        "/api/auth/register",
        json={
            "full_name": "Srinivas Rao",
            "email": "srinivas.theme@example.edu",
            "password": "Password123!",
            "role": "STUDENT",
            "preferred_language": "te",
            "preferred_theme": "dark",
        },
    )
    assert reg.status_code == 201, reg.text
    assert reg.json()["preferred_theme"] == "dark"
    assert reg.json()["preferred_language"] == "te"

    # Default registration should fall back to 'system'
    reg_default = client.post(
        "/api/auth/register",
        json={
            "full_name": "Ananya Verma",
            "email": "ananya.theme@example.edu",
            "password": "Password123!",
            "role": "EMPLOYER",
        },
    )
    assert reg_default.status_code == 201, reg_default.text
    assert reg_default.json()["preferred_theme"] == "system"
    assert reg_default.json()["preferred_language"] == "en"

    login_res = client.post(
        "/api/auth/login",
        json={"email": "srinivas.theme@example.edu", "password": "Password123!"},
    )
    assert login_res.status_code == 200, login_res.text
    login_data = login_res.json()
    assert login_data["user"]["preferred_theme"] == "dark"
    assert login_data["user"]["preferred_language"] == "te"
    token = login_data["access_token"]

    me_res = client.get("/api/auth/me", headers=auth_headers(token))
    assert me_res.status_code == 200
    assert me_res.json()["preferred_theme"] == "dark"

    pref_get = client.get("/api/users/me/preferences", headers=auth_headers(token))
    assert pref_get.status_code == 200
    assert pref_get.json()["preferred_theme"] == "dark"
    assert pref_get.json()["preferred_language"] == "te"

    # Updating theme to light must not overwrite preferred_language
    patch_light = client.patch(
        "/api/users/me/preferences",
        headers=auth_headers(token),
        json={"preferred_theme": "light"},
    )
    assert patch_light.status_code == 200, patch_light.text
    assert patch_light.json()["preferred_theme"] == "light"
    assert patch_light.json()["preferred_language"] == "te"

    # Updating language to ur must not overwrite preferred_theme
    patch_lang = client.patch(
        "/api/users/me/preferences",
        headers=auth_headers(token),
        json={"preferred_language": "ur"},
    )
    assert patch_lang.status_code == 200, patch_lang.text
    assert patch_lang.json()["preferred_theme"] == "light"
    assert patch_lang.json()["preferred_language"] == "ur"

    # Switch back to system
    patch_sys = client.patch(
        "/api/users/me/preferences",
        headers=auth_headers(token),
        json={"preferred_theme": "system"},
    )
    assert patch_sys.status_code == 200, patch_sys.text
    assert patch_sys.json()["preferred_theme"] == "system"

    # Fresh login still restores both persisted preferences
    token2 = login_and_get_token(client, "srinivas.theme@example.edu", "Password123!")
    me2 = client.get("/api/auth/me", headers=auth_headers(token2))
    assert me2.status_code == 200
    assert me2.json()["preferred_theme"] == "system"
    assert me2.json()["preferred_language"] == "ur"

    theme_audit = db_session.scalar(
        select(AuditLog).where(AuditLog.action == "USER_THEME_UPDATED")
    )
    assert theme_audit is not None
    stored_user = db_session.scalar(select(User).where(User.email == "srinivas.theme@example.edu"))
    assert stored_user is not None
    assert stored_user.preferred_theme == "system"


def test_invalid_theme_rejection_and_localized_error_catalog(client: TestClient):
    from app.i18n.translator import localize_api_error_detail, translate_key

    reg = client.post(
        "/api/auth/register",
        json={
            "full_name": "Theme Validator",
            "email": "theme.invalid@example.edu",
            "password": "Password123!",
            "role": "STUDENT",
        },
    )
    assert reg.status_code == 201
    token = login_and_get_token(client, "theme.invalid@example.edu", "Password123!")

    bad_theme = client.patch(
        "/api/users/me/preferences",
        headers={**auth_headers(token), "X-CertiChain-Lang": "en"},
        json={"preferred_theme": "midnight-neon"},
    )
    assert bad_theme.status_code in (400, 422), bad_theme.text

    en_code, en_detail = localize_api_error_detail("Unsupported theme preference selected", lang="en")
    en_msg = translate_key("en", "errors.PREFERENCE_UNSUPPORTED_THEME")
    assert en_code == "PREFERENCE_UNSUPPORTED_THEME"
    assert en_detail and en_msg
    for lang in ("hi", "te", "ur"):
        loc_code, loc_detail = localize_api_error_detail("Unsupported theme preference selected", lang=lang)
        loc_msg = translate_key(lang, "errors.PREFERENCE_UNSUPPORTED_THEME")
        assert loc_code == "PREFERENCE_UNSUPPORTED_THEME"
        assert loc_detail and loc_msg
        assert loc_msg != en_msg

    catalog_dir = Path(__file__).resolve().parents[1] / "app" / "i18n" / "catalog"
    for code in SUPPORTED_LANGUAGE_CODES:
        data = json.loads((catalog_dir / f"{code}.json").read_text(encoding="utf-8"))
        assert "PREFERENCE_UNSUPPORTED_THEME" in data.get("errors", {})
