"""Phase 15 automated tests for passwordless Email OTP login, registration, and security controls."""

from datetime import datetime, timedelta, timezone
import hashlib
import re

from fastapi.testclient import TestClient
import pyotp
import pytest
from sqlalchemy import inspect, select

from app.core.config import settings
from app.core.security import hash_password
from app.models.audit_log import AuditLog
from app.models.enums import InstitutionStatus, StudentLinkStatus, UserRole
from app.models.institution import Institution
from app.models.security_ops import EmailDeliveryLog
from app.models.student import Student
from app.models.user import EmailOtpChallenge, User
from app.services import email_service
from tests.conftest import TEST_ENGINE, auth_headers


@pytest.fixture()
def capture_sent_otps(monkeypatch):
    sent: list[dict] = []

    def fake_send_via_smtp(entry: EmailDeliveryLog) -> str:
        match = re.search(r"\b(\d{6})\b", entry.text_body or "")
        sent.append(
            {
                "to": entry.recipient_email,
                "subject": entry.subject,
                "otp": match.group(1) if match else None,
                "text_body": entry.text_body,
            }
        )
        return "<phase15-test-msg@certichain.local>"

    monkeypatch.setattr(settings, "EMAIL_ENABLED", True)
    monkeypatch.setattr(email_service, "_send_via_smtp", fake_send_via_smtp)
    return sent


def test_email_otp_schema_present():
    inspector = inspect(TEST_ENGINE)
    tables = set(inspector.get_table_names())
    assert "email_otp_challenges" in tables


@pytest.mark.parametrize(
    "provider_email",
    [
        "alice.dev@gmail.com",
        "bob.career@outlook.com",
        "carol.alum@hotmail.com",
        "dan.hr@yahoo.com",
        "dean.academics@horizon.edu",
    ],
)
def test_email_otp_supports_major_providers_and_hides_plaintext_otp(
    client: TestClient,
    db_session,
    capture_sent_otps,
    provider_email: str,
):
    resp = client.post(
        "/api/auth/email-otp/request",
        json={"email": provider_email, "preferred_language": "en", "preferred_theme": "dark"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["expires_in_seconds"] == 300
    assert body["cooldown_seconds"] == 60
    assert len(capture_sent_otps) == 1
    otp = capture_sent_otps[0]["otp"]
    assert otp is not None and re.fullmatch(r"\d{6}", otp)
    # Never leak OTP in API response
    assert otp not in str(body)

    # DB stores only keyed HMAC hash + redacted EmailDeliveryLog preview
    challenge = db_session.scalar(select(EmailOtpChallenge).where(EmailOtpChallenge.email == provider_email))
    assert challenge is not None
    assert challenge.otp_hash != otp
    assert otp not in challenge.otp_hash
    delivery = db_session.scalar(select(EmailDeliveryLog).where(EmailDeliveryLog.recipient_email == provider_email))
    assert delivery is not None
    assert delivery.status == "SENT"
    assert otp not in delivery.text_body
    assert "[REDACTED]" in delivery.text_body


def test_email_otp_security_cooldown_attempts_expiry_replay_and_enumeration(
    client: TestClient,
    db_session,
    capture_sent_otps,
):
    existing_email = "existing.student@gmail.com"
    nonexistent_email = "nonexistent.student@outlook.com"

    db_session.add(
        User(
            email=existing_email,
            password_hash=hash_password("StrongPass123"),
            full_name="Existing Student",
            role=UserRole.STUDENT,
            is_active=True,
        )
    )
    db_session.commit()

    # Anti-enumeration: identical request response for existing and unregistered emails
    r1 = client.post("/api/auth/email-otp/request", json={"email": existing_email})
    r2 = client.post("/api/auth/email-otp/request", json={"email": nonexistent_email})
    assert r1.status_code == 200 and r2.status_code == 200
    assert r1.json() == r2.json()

    # Resend cooldown (60s) enforced symmetrically for both
    c1 = client.post("/api/auth/email-otp/request", json={"email": existing_email})
    c2 = client.post("/api/auth/email-otp/request", json={"email": nonexistent_email})
    assert c1.status_code == 429 and c2.status_code == 429

    # Max 5 failed verification attempts invalidate the challenge
    valid_otp = capture_sent_otps[1]["otp"]
    wrong_otp = "000000" if valid_otp != "000000" else "999999"
    for attempt in range(4):
        fail_res = client.post(
            "/api/auth/email-otp/verify",
            json={"email": nonexistent_email, "otp_code": wrong_otp},
        )
        assert fail_res.status_code == 401, f"attempt {attempt + 1}: {fail_res.text}"

    exhausted_res = client.post(
        "/api/auth/email-otp/verify",
        json={"email": nonexistent_email, "otp_code": wrong_otp},
    )
    assert exhausted_res.status_code == 429

    # Even the previously valid OTP is now permanently invalidated
    blocked_res = client.post(
        "/api/auth/email-otp/verify",
        json={"email": nonexistent_email, "otp_code": valid_otp},
    )
    assert blocked_res.status_code == 401

    # Single-use replay protection on existing user OTP
    existing_otp = capture_sent_otps[0]["otp"]
    ok_res = client.post(
        "/api/auth/email-otp/verify",
        json={"email": existing_email, "otp_code": existing_otp},
    )
    assert ok_res.status_code == 200
    assert ok_res.json()["flow_type"] == "login"
    assert ok_res.json()["access_token"]

    replay_res = client.post(
        "/api/auth/email-otp/verify",
        json={"email": existing_email, "otp_code": existing_otp},
    )
    assert replay_res.status_code == 401

    # 5-minute expiry enforcement
    expired_email = "expired.check@yahoo.com"
    r_exp = client.post("/api/auth/email-otp/request", json={"email": expired_email})
    assert r_exp.status_code == 200
    exp_otp = capture_sent_otps[-1]["otp"]
    ch = db_session.scalar(select(EmailOtpChallenge).where(EmailOtpChallenge.email == expired_email))
    ch.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db_session.commit()

    exp_verify = client.post(
        "/api/auth/email-otp/verify",
        json={"email": expired_email, "otp_code": exp_otp},
    )
    assert exp_verify.status_code == 401


def test_email_otp_production_never_simulates_delivery_when_smtp_disabled_or_failing(
    client: TestClient,
    db_session,
    monkeypatch,
):
    monkeypatch.setattr(settings, "APP_ENV", "production")
    monkeypatch.setattr(settings, "EMAIL_ENABLED", False)

    res = client.post("/api/auth/email-otp/request", json={"email": "prod.user@gmail.com"})
    assert res.status_code == 503
    assert db_session.scalar(select(EmailOtpChallenge).where(EmailOtpChallenge.email == "prod.user@gmail.com")) is None


def test_email_otp_new_student_onboarding_academic_linking_and_privilege_guards(
    client: TestClient,
    db_session,
    capture_sent_otps,
):
    # Seed approved institution and invited student record
    inst_owner = User(
        email="registrar@northstar-otp.edu",
        password_hash=hash_password("InstPass123"),
        full_name="Northstar Registrar",
        role=UserRole.INSTITUTION,
        is_active=True,
    )
    db_session.add(inst_owner)
    db_session.flush()
    inst = Institution(
        owner_user_id=inst_owner.id,
        name="Northstar University",
        institution_code="NORTHOTP",
        registration_number="REG-NORTH-OTP",
        institution_type="University",
        official_domain="northstar-otp.edu",
        country="India",
        status=InstitutionStatus.APPROVED,
        can_issue_certificates=True,
        accreditation_disclaimer_accepted=True,
    )
    db_session.add(inst)
    db_session.flush()

    link_token = "otp-student-link-token-123"
    student = Student(
        institution_id=inst.id,
        registration_number="NOTP2026001",
        full_name="Riya Verma",
        email="riya.verma@gmail.com",
        department="Computer Science",
        program="B.Tech CS",
        link_status=StudentLinkStatus.INVITED,
        link_token_hash=hashlib.sha256(link_token.encode("utf-8")).hexdigest(),
        link_invited_at=datetime.now(timezone.utc),
    )
    db_session.add(student)
    db_session.commit()

    # Step 1 & 2: New user verifies Email OTP -> goes to onboarding, NO User created yet!
    req_res = client.post(
        "/api/auth/email-otp/request",
        json={"email": "riya.verma@gmail.com", "preferred_language": "ur", "preferred_theme": "dark"},
    )
    assert req_res.status_code == 200
    assert db_session.scalar(select(User).where(User.email == "riya.verma@gmail.com")) is None

    otp = capture_sent_otps[0]["otp"]
    ver_res = client.post(
        "/api/auth/email-otp/verify",
        json={"email": "riya.verma@gmail.com", "otp_code": otp},
    )
    assert ver_res.status_code == 200
    vbody = ver_res.json()
    assert vbody["flow_type"] == "onboarding"
    assert vbody["onboarding_profile"]["allowed_roles"] == ["STUDENT", "EMPLOYER", "INSTITUTION"]
    ticket = vbody["mfa_ticket"]

    # Super Admin escalation strictly blocked!
    esc_res = client.post(
        "/api/auth/email-otp/onboarding/complete",
        json={
            "ticket": ticket,
            "full_name": "Riya Verma",
            "role": "SUPER_ADMIN",
            "terms_accepted": True,
            "privacy_accepted": True,
        },
    )
    assert esc_res.status_code in (403, 422)

    # Student completes onboarding without creating a password
    comp_res = client.post(
        "/api/auth/email-otp/onboarding/complete",
        json={
            "ticket": ticket,
            "full_name": "Riya Verma",
            "role": "STUDENT",
            "terms_accepted": True,
            "privacy_accepted": True,
        },
    )
    assert comp_res.status_code == 200, comp_res.text
    cbody = comp_res.json()
    assert cbody["user"]["role"] == "STUDENT"
    assert cbody["user"]["has_password"] is False
    assert cbody["user"]["preferred_language"] == "ur"
    assert cbody["user"]["preferred_theme"] == "dark"

    # Student academic record must NOT have auto-linked based on email alone
    db_session.refresh(student)
    assert student.user_id is None
    assert student.link_status == StudentLinkStatus.INVITED

    # Explicit student academic record linking succeeds with token + reg no
    link_res = client.post(
        "/api/students/verify-link",
        json={"registration_number": "NOTP2026001", "token": link_token},
        headers=auth_headers(cbody["access_token"]),
    )
    assert link_res.status_code == 200, link_res.text
    assert link_res.json()["link_status"] == "VERIFIED"


def test_email_otp_institution_pending_approval_mfa_and_reauth(
    client: TestClient,
    db_session,
    capture_sent_otps,
):
    # Institution onboarding via Email OTP creates PENDING institution without privileges
    inst_email = "founder@acmeacademy.edu"
    client.post("/api/auth/email-otp/request", json={"email": inst_email})
    ver = client.post(
        "/api/auth/email-otp/verify",
        json={"email": inst_email, "otp_code": capture_sent_otps[-1]["otp"]},
    ).json()
    assert ver["flow_type"] == "onboarding"

    inst_res = client.post(
        "/api/auth/email-otp/onboarding/institution",
        json={
            "ticket": ver["mfa_ticket"],
            "institution_name": "Acme Academy",
            "institution_code": "ACMEOTP1",
            "registration_number": "REG-ACME-OTP1",
            "institution_type": "University",
            "official_domain": "acmeacademy.edu",
            "address_line": "10 Campus Drive",
            "city": "Pune",
            "state": "Maharashtra",
            "country": "India",
            "rep_full_name": "Dr. Anita Rao",
            "rep_designation": "Registrar",
            "rep_phone": "+919800011223",
            "accreditation_disclaimer_accepted": True,
            "terms_accepted": True,
            "privacy_accepted": True,
        },
    )
    assert inst_res.status_code == 200, inst_res.text
    ibody = inst_res.json()
    assert ibody["institution_status"] == "PENDING"
    assert ibody["user"]["can_issue_certificates"] is False
    assert ibody["user"]["has_password"] is False

    # Step-up reauthentication via Email OTP works for passwordless user (after advancing resend window)
    ch = db_session.scalar(select(EmailOtpChallenge).where(EmailOtpChallenge.email == inst_email))
    ch.resend_available_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db_session.commit()

    reauth_req = client.post(
        "/api/auth/email-otp/reauth/request",
        headers=auth_headers(ibody["access_token"]),
    )
    assert reauth_req.status_code == 200
    reauth_ver = client.post(
        "/api/auth/email-otp/reauth/verify",
        json={"otp_code": capture_sent_otps[-1]["otp"]},
        headers=auth_headers(ibody["access_token"]),
    )
    assert reauth_ver.status_code == 200
    assert reauth_ver.json()["access_token"]

    # Super Admin with TOTP MFA enabled CANNOT bypass MFA using Email OTP alone
    secret = pyotp.random_base32()
    admin_email = "mfa.admin@certichain.org"
    from app.core.security import encrypt_secret

    db_session.add(
        User(
            email=admin_email,
            password_hash=hash_password("SuperPass123"),
            full_name="MFA Super Admin",
            role=UserRole.SUPER_ADMIN,
            is_active=True,
            totp_enabled=True,
            totp_secret_encrypted=encrypt_secret(secret),
        )
    )
    db_session.commit()

    client.post("/api/auth/email-otp/request", json={"email": admin_email})
    admin_ver = client.post(
        "/api/auth/email-otp/verify",
        json={"email": admin_email, "otp_code": capture_sent_otps[-1]["otp"]},
    )
    assert admin_ver.status_code == 200
    mfa_payload = admin_ver.json()
    assert mfa_payload["flow_type"] == "mfa"
    assert mfa_payload.get("access_token") is None

    bad_mfa = client.post(
        "/api/auth/email-otp/mfa-verify",
        json={"ticket": mfa_payload["mfa_ticket"], "totp_code": "000000"},
    )
    assert bad_mfa.status_code == 401

    good_mfa = client.post(
        "/api/auth/email-otp/mfa-verify",
        json={"ticket": mfa_payload["mfa_ticket"], "totp_code": pyotp.TOTP(secret).now()},
    )
    assert good_mfa.status_code == 200
    assert good_mfa.json()["user"]["role"] == "SUPER_ADMIN"
    assert good_mfa.json()["access_token"]

    # Audit log never records plaintext OTPs
    audit_entries = list(db_session.scalars(select(AuditLog)))
    for entry in audit_entries:
        meta_text = str(entry.metadata_json or "")
        for item in capture_sent_otps:
            if item["otp"]:
                assert item["otp"] not in meta_text
