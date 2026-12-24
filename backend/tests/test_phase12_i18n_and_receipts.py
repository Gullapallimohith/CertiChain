import hashlib
import io
import json
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import settings
from app.i18n.languages import SUPPORTED_LANGUAGE_CODES
from app.models.audit_log import AuditLog
from app.models.enums import NotificationType
from app.models.user import User
from app.services.blockchain_client import get_web3_client
from app.services.email_service import _render_html_email, queue_email
from app.services.notification_service import create_notification
from tests.conftest import auth_headers, login_and_get_token
from tests.test_phase11_qr_receipts_and_employer import (
    DEV_INST_ACCT,
    _create_and_register_native_cert,
    _register_user,
    _setup_authorized_inst,
    anvil_snapshot_isolation,  # noqa: F401
)


def _flatten_keys(obj: object, prefix: str = "") -> set[str]:
    keys: set[str] = set()
    if isinstance(obj, dict):
        for k, v in obj.items():
            full = f"{prefix}.{k}" if prefix else str(k)
            keys |= _flatten_keys(v, full)
    elif isinstance(obj, list):
        keys.add(f"{prefix}[{len(obj)}]")
    else:
        keys.add(prefix)
    return keys


def test_i18n_languages_endpoint_and_backend_catalog_parity(client: TestClient):
    resp = client.get("/api/i18n/languages")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["default_language"] == "en"
    langs = {item["code"]: item for item in data["supported_languages"]}
    expected_codes = {"en", "hi", "te", "ta", "kn", "ml", "mr", "bn", "gu", "ur"}
    assert set(langs.keys()) == expected_codes
    assert langs["ur"]["dir"] == "rtl"
    for code in expected_codes - {"ur"}:
        assert langs[code]["dir"] == "ltr"
    assert langs["te"]["native_name"] == "తెలుగు"
    assert langs["hi"]["native_name"] == "हिन्दी"
    assert langs["ur"]["native_name"] == "اردو"

    catalog_dir = Path(__file__).resolve().parents[1] / "app" / "i18n" / "catalog"
    en_data = json.loads((catalog_dir / "en.json").read_text(encoding="utf-8"))
    en_keys = _flatten_keys(en_data)
    assert len(en_keys) > 40

    for code in SUPPORTED_LANGUAGE_CODES:
        cat_path = catalog_dir / f"{code}.json"
        assert cat_path.exists(), f"Missing catalog {cat_path}"
        cat_data = json.loads(cat_path.read_text(encoding="utf-8"))
        assert _flatten_keys(cat_data) == en_keys, f"Key mismatch in backend catalog {code}.json"


def test_user_language_preference_persistence_audit_and_localized_errors(
    client: TestClient, db_session
):
    # Register user with explicit preferred_language='te'
    reg = client.post(
        "/api/auth/register",
        json={
            "full_name": "Kavya Reddy",
            "email": "kavya.i18n@example.edu",
            "password": "Password123!",
            "role": "STUDENT",
            "preferred_language": "te",
        },
    )
    assert reg.status_code == 201, reg.text
    assert reg.json()["preferred_language"] == "te"

    login_res = client.post(
        "/api/auth/login",
        json={"email": "kavya.i18n@example.edu", "password": "Password123!"},
    )
    assert login_res.status_code == 200, login_res.text
    login_data = login_res.json()
    assert login_data["user"]["preferred_language"] == "te"
    token = login_data["access_token"]

    me_res = client.get("/api/auth/me", headers=auth_headers(token))
    assert me_res.status_code == 200
    assert me_res.json()["preferred_language"] == "te"

    pref_get = client.get("/api/users/me/preferences", headers=auth_headers(token))
    assert pref_get.status_code == 200
    assert pref_get.json()["preferred_language"] == "te"

    # Switch language to Urdu (RTL) without logging out
    pref_patch = client.patch(
        "/api/users/me/preferences",
        headers=auth_headers(token),
        json={"preferred_language": "ur"},
    )
    assert pref_patch.status_code == 200, pref_patch.text
    assert pref_patch.json()["preferred_language"] == "ur"
    assert pref_patch.json()["language_meta"]["dir"] == "rtl"

    # Confirm persisted across fresh login & recorded in audit log
    token2 = login_and_get_token(client, "kavya.i18n@example.edu", "Password123!")
    assert client.get("/api/auth/me", headers=auth_headers(token2)).json()["preferred_language"] == "ur"
    lang_audit = db_session.scalar(
        select(AuditLog).where(AuditLog.action.contains("LANGUAGE"))
    )
    assert lang_audit is not None

    # Unsupported language code rejected
    bad_pref = client.patch(
        "/api/users/me/preferences",
        headers=auth_headers(token2),
        json={"preferred_language": "xx-invalid"},
    )
    assert bad_pref.status_code in (400, 422)

    # Localized HTTP errors via X-CertiChain-Lang header (hi, te, ur)
    bad_en = client.post(
        "/api/auth/login",
        headers={"X-CertiChain-Lang": "en"},
        json={"email": "kavya.i18n@example.edu", "password": "WrongPassword99"},
    )
    assert bad_en.status_code == 401
    en_detail = bad_en.json()["detail"]

    for lang in ("hi", "te", "ur"):
        bad_loc = client.post(
            "/api/auth/login",
            headers={"X-CertiChain-Lang": lang},
            json={"email": "kavya.i18n@example.edu", "password": "WrongPassword99"},
        )
        assert bad_loc.status_code == 401
        assert bad_loc.headers.get("x-certichain-error-code")
        assert bad_loc.json()["detail"]
        assert bad_loc.json()["detail"] != en_detail


def test_multilingual_verification_preserves_original_data_and_receipt_pdfs(
    client: TestClient, super_admin_user: User
):
    w3 = get_web3_client()
    admin_token = login_and_get_token(client, super_admin_user.email, "AdminPass123")
    _, inst_token = _setup_authorized_inst(
        client,
        admin_token,
        DEV_INST_ACCT,
        "P12U",
        "rep@p12u.edu",
        "REG-P12U",
        "Deccan Institute of Technology",
    )
    cert, pdf_bytes = _create_and_register_native_cert(
        client,
        w3,
        inst_token,
        DEV_INST_ACCT,
        reg_no="P12-2026-101",
        full_name="Arjun Chakravarthy",
        stu_email="arjun.p12@example.edu",
    )
    cert_code = cert["certificate_code"]
    orig_pdf_sha = hashlib.sha256(pdf_bytes).hexdigest()
    assert orig_pdf_sha == cert["document_hash_sha256"]

    # Verify same certificate PDF across English, Hindi, Telugu, and Urdu
    en_ver = client.post(
        "/api/verifications/public/verify-pdf?lang=en",
        files={"file": ("arjun.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
        data={"certificate_code": cert_code},
    )
    assert en_ver.status_code == 200, en_ver.text
    en_json = en_ver.json()
    assert en_json["verification_status"] == "DOCUMENT_INTEGRITY_VERIFIED"
    att_token = en_json["receipt_attestation_token"]

    expected_labels = {
        "te": "ధృవీకరించబడింది",
        "hi": "सत्यापित",
        "ur": "تصدیق شدہ",
    }
    for lang, exp_label in expected_labels.items():
        res = client.post(
            f"/api/verifications/public/verify-pdf?lang={lang}",
            files={"file": ("arjun.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
            data={"certificate_code": cert_code},
        )
        assert res.status_code == 200, res.text
        data = res.json()
        # Localized presentation fields change accurately
        assert data["verification_label"] == exp_label
        assert data["verification_steps"][0]["label"] != en_json["verification_steps"][0]["label"]
        assert "Arjun Chakravarthy" not in (data["masked_student_name"] or "")
        # Cryptographic & academic source values remain strictly untouched
        assert data["certificate_code"] == en_json["certificate_code"]
        assert data["masked_student_name"] == en_json["masked_student_name"]
        assert data["institution_name"] == "Deccan Institute of Technology"
        assert data["registered_hash_sha256"] == orig_pdf_sha
        assert data["uploaded_pdf_sha256"] == orig_pdf_sha

    # Ensure original certificate download PDF bytes are completely unaffected after language queries
    dl_orig = client.get(f"/api/certificates/{cert['id']}/download", headers=auth_headers(inst_token))
    assert dl_orig.status_code == 200
    assert hashlib.sha256(dl_orig.content).hexdigest() == orig_pdf_sha

    # Create verification receipt & download across modes/languages
    rcp_res = client.post(
        "/api/verifications/public/receipts",
        json={
            "certificate_code": cert_code,
            "verification_method": "PDF_UPLOAD",
            "attestation_token": att_token,
        },
    )
    assert rcp_res.status_code == 201, rcp_res.text
    receipt_code = rcp_res.json()["receipt_code"]

    cases = [
        ("en", "selected", "en", f'CertiChain_Receipt_{receipt_code}.pdf'),
        ("te", "selected", "te", f'CertiChain_Receipt_{receipt_code}_te.pdf'),
        ("te", "bilingual", "te", f'CertiChain_Receipt_{receipt_code}_te.pdf'),
        ("hi", "bilingual", "hi", f'CertiChain_Receipt_{receipt_code}_hi.pdf'),
        ("ur", "bilingual", "ur", f'CertiChain_Receipt_{receipt_code}_ur.pdf'),
        ("te", "english", "en", f'CertiChain_Receipt_{receipt_code}.pdf'),
    ]
    for req_lang, req_mode, exp_hdr_lang, exp_fname in cases:
        pdf_dl = client.get(
            f"/api/verifications/public/receipts/{receipt_code}/pdf?lang={req_lang}&mode={req_mode}"
        )
        assert pdf_dl.status_code == 200, f"Failed for {req_lang}/{req_mode}: {pdf_dl.text}"
        assert pdf_dl.content.startswith(b"%PDF-")
        assert len(pdf_dl.content) > 4000
        assert pdf_dl.headers.get("x-certichain-lang") == exp_hdr_lang
        assert exp_fname in pdf_dl.headers.get("content-disposition", "")

    # Receipt HMAC-SHA256 integrity remains valid regardless of localized query language
    for check_lang in ("en", "te", "ur"):
        val = client.get(f"/api/verifications/public/receipts/{receipt_code}?lang={check_lang}")
        assert val.status_code == 200, val.text
        vjson = val.json()
        assert vjson["authenticity_valid"] is True
        assert vjson["integrity_status"] == "AUTHENTIC"
        assert vjson["download_count"] == len(cases)


def test_localized_notifications_and_rtl_email_rendering(
    client: TestClient, db_session, monkeypatch
):
    te_token = _register_user(client, "stu.te@example.edu", "Srinivas Rao", "STUDENT")
    ur_token = _register_user(client, "stu.ur@example.edu", "Zoya Khan", "STUDENT")

    assert (
        client.patch(
            "/api/users/me/preferences",
            headers=auth_headers(te_token),
            json={"preferred_language": "te"},
        ).status_code
        == 200
    )
    assert (
        client.patch(
            "/api/users/me/preferences",
            headers=auth_headers(ur_token),
            json={"preferred_language": "ur"},
        ).status_code
        == 200
    )

    te_user = db_session.scalar(select(User).where(User.email == "stu.te@example.edu"))
    ur_user = db_session.scalar(select(User).where(User.email == "stu.ur@example.edu"))
    assert te_user is not None and ur_user is not None

    create_notification(
        db_session,
        user_id=te_user.id,
        notification_type=NotificationType.CERTIFICATE_AVAILABLE,
        title="Certificate Ready",
        message="Your degree certificate is ready.",
    )
    create_notification(
        db_session,
        user_id=ur_user.id,
        notification_type=NotificationType.CERTIFICATE_AVAILABLE,
        title="Certificate Ready",
        message="Your degree certificate is ready.",
    )
    db_session.commit()

    te_notifs = client.get("/api/notifications", headers=auth_headers(te_token))
    assert te_notifs.status_code == 200, te_notifs.text
    te_items = te_notifs.json()["items"]
    assert len(te_items) >= 1

    ur_notifs = client.get("/api/notifications", headers=auth_headers(ur_token))
    assert ur_notifs.status_code == 200, ur_notifs.text
    ur_items = ur_notifs.json()["items"]
    assert len(ur_items) >= 1
    assert te_items[0]["title"] != ur_items[0]["title"]

    # Verify RTL HTML email template rendering and offline queue creation
    html_ur = _render_html_email(
        title="سرٹیفکیٹ دستیاب ہے",
        greeting="محترم صارف،",
        body_lines=["آپ کا سرٹیفکیٹ ڈاؤن لوڈ کے لیے تیار ہے۔"],
        lang="ur",
        direction="rtl",
    )
    assert "lang='ur'" in html_ur or 'lang="ur"' in html_ur
    assert "dir='rtl'" in html_ur or 'dir="rtl"' in html_ur

    monkeypatch.setattr(settings, "EMAIL_ENABLED", False)
    entry = queue_email(
        db_session,
        recipient_email="stu.te@example.edu",
        subject="CertiChain Telugu Test",
        template_name="test_i18n",
        greeting="నమస్కారం,",
        body_lines=["మీ సర్టిఫికేట్ సిద్ధంగా ఉంది."],
        lang="te",
    )
    db_session.commit()
    assert entry.id is not None
