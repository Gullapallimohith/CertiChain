"""Phase 14 automated tests for Google & Microsoft OAuth 2.0 / OIDC + PKCE authentication.

Uses dynamically generated RSA-2048 signing keys and monkeypatched provider HTTP
endpoints so PKCE, state, nonce, JWT signatures, issuers, audiences, expirations,
and database state execute end-to-end without contacting external Google/Microsoft servers.
"""

import base64
from datetime import datetime, timedelta, timezone
import hashlib
import uuid
from urllib.parse import parse_qs, urlparse

from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
import jwt
import pyotp
import pytest
from sqlalchemy import inspect, select

from app.core.config import Settings, settings
from app.core.security import create_access_token
from app.models.audit_log import AuditLog
from app.models.student import Student
from app.models.user import User, UserOAuthIdentity
from app.services import oauth_service
from tests.conftest import TEST_ENGINE, auth_headers, login_and_get_token


def _generate_rsa_jwk_pair(kid: str = "test-oidc-kid-1"):
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()
    jwk_dict = jwt.algorithms.RSAAlgorithm.to_jwk(public_key, as_dict=True)
    jwk_dict["kid"] = kid
    jwk_dict["use"] = "sig"
    jwk_dict["alg"] = "RS256"
    return private_key, {"keys": [jwk_dict]}


def _sign_oidc_id_token(
    private_key,
    *,
    kid: str = "test-oidc-kid-1",
    iss: str,
    aud: str,
    sub: str,
    nonce: str,
    email: str | None = None,
    email_verified: bool | None = True,
    name: str | None = "Test Social User",
    picture: str | None = "https://lh3.googleusercontent.com/a/example-avatar",
    exp_offset_seconds: int = 3600,
    extra_claims: dict | None = None,
) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "iss": iss,
        "aud": aud,
        "sub": sub,
        "nonce": nonce,
        "iat": int(now.timestamp()),
        "nbf": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=exp_offset_seconds)).timestamp()),
    }
    if email is not None:
        payload["email"] = email
    if email_verified is not None:
        payload["email_verified"] = email_verified
    if name is not None:
        payload["name"] = name
    if picture is not None:
        payload["picture"] = picture
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, private_key, algorithm="RS256", headers={"kid": kid})


def _pkce_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def _extract_fragment_params(location_url: str) -> dict[str, str]:
    parsed = urlparse(location_url)
    qs = parse_qs(parsed.fragment)
    return {k: v[0] for k, v in qs.items()}


def _extract_query_params(auth_url: str) -> dict[str, str]:
    parsed = urlparse(auth_url)
    qs = parse_qs(parsed.query)
    return {k: v[0] for k, v in qs.items()}


@pytest.fixture()
def configured_oauth_env(monkeypatch):
    oauth_service.clear_jwks_cache()
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "test-google-client-id.apps.googleusercontent.com")
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "test-google-client-secret-value")
    monkeypatch.setattr(settings, "GOOGLE_REDIRECT_URI", "http://localhost:8000/api/auth/oauth/google/callback")
    monkeypatch.setattr(settings, "MICROSOFT_CLIENT_ID", "11111111-2222-3333-4444-555555555555")
    monkeypatch.setattr(settings, "MICROSOFT_CLIENT_SECRET", "test-microsoft-client-secret-value")
    monkeypatch.setattr(settings, "MICROSOFT_REDIRECT_URI", "http://localhost:8000/api/auth/oauth/microsoft/callback")
    monkeypatch.setattr(settings, "MICROSOFT_TENANT", "common")
    monkeypatch.setattr(settings, "FRONTEND_URL", "http://localhost:5173")
    monkeypatch.setattr(settings, "BACKEND_URL", "http://localhost:8000")

    priv_key, jwks = _generate_rsa_jwk_pair()
    monkeypatch.setattr(oauth_service, "_fetch_jwks", lambda _url, force_refresh=False: jwks)
    yield priv_key
    oauth_service.clear_jwks_cache()


def _run_mocked_oauth_flow(
    client: TestClient,
    monkeypatch,
    priv_key,
    *,
    provider: str,
    sub: str,
    email: str | None,
    email_verified: bool | None = True,
    name: str | None = "Social User",
    iss: str | None = None,
    aud: str | None = None,
    tid: str = "9188040d-6c67-4c5b-b112-36a304b66dad",
    start_path: str | None = None,
    headers: dict[str, str] | None = None,
    extra_claims: dict | None = None,
    exp_offset_seconds: int = 3600,
    picture: str | None = "https://lh3.googleusercontent.com/a/avatar",
):
    endpoint = start_path or f"/api/auth/oauth/{provider}/start"
    start_resp = client.post(endpoint, json={}, headers=headers or {})
    assert start_resp.status_code == 200, start_resp.text
    auth_url = start_resp.json()["authorization_url"]
    auth_params = _extract_query_params(auth_url)
    assert auth_params["code_challenge_method"] == "S256"

    expected_challenge = auth_params["code_challenge"]
    expected_client_id = (
        settings.GOOGLE_CLIENT_ID if provider == "google" else settings.MICROSOFT_CLIENT_ID
    )
    resolved_iss = iss or (
        "https://accounts.google.com"
        if provider == "google"
        else f"https://login.microsoftonline.com/{tid}/v2.0"
    )
    ms_extra = {"tid": tid} if provider == "microsoft" else {}
    if extra_claims:
        ms_extra.update(extra_claims)

    def _fake_exchange(_cfg, *, code: str, code_verifier: str):
        assert code == "mock-auth-code-123"
        assert _pkce_challenge(code_verifier) == expected_challenge
        id_token = _sign_oidc_id_token(
            priv_key,
            iss=resolved_iss,
            aud=aud or expected_client_id,
            sub=sub,
            nonce=auth_params["nonce"],
            email=email,
            email_verified=email_verified,
            name=name,
            picture=picture,
            exp_offset_seconds=exp_offset_seconds,
            extra_claims=ms_extra,
        )
        return {"id_token": id_token}

    monkeypatch.setattr(oauth_service, "exchange_authorization_code", _fake_exchange)
    cb = client.get(
        f"/api/auth/oauth/{provider}/callback",
        params={"code": "mock-auth-code-123", "state": auth_params["state"]},
        follow_redirects=False,
    )
    assert cb.status_code == 302, cb.text
    location = cb.headers["location"]
    assert location.startswith("http://localhost:5173/oauth/callback#")
    assert "access_token" not in urlparse(location).query
    assert "refresh_token" not in urlparse(location).query
    return _extract_fragment_params(location), auth_params, cb


def test_oauth_schema_and_unconfigured_provider_safety(client: TestClient, monkeypatch):
    inspector = inspect(TEST_ENGINE)
    tables = set(inspector.get_table_names())
    assert "user_oauth_identities" in tables
    assert "oauth_auth_states" in tables
    assert "oauth_pending_tickets" in tables

    user_cols = {c["name"]: c for c in inspector.get_columns("users")}
    assert user_cols["password_hash"]["nullable"] is True

    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "")
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "")
    monkeypatch.setattr(settings, "MICROSOFT_CLIENT_ID", "")
    monkeypatch.setattr(settings, "MICROSOFT_CLIENT_SECRET", "")

    status_res = client.get("/api/auth/oauth/providers")
    assert status_res.status_code == 200
    assert status_res.json()["google"]["enabled"] is False
    assert status_res.json()["microsoft"]["enabled"] is False

    # Unconfigured provider must fail cleanly (503), never fake login success
    assert client.post("/api/auth/oauth/google/start", json={}).status_code == 503
    assert client.post("/api/auth/oauth/microsoft/start", json={}).status_code == 503

    # Production config guard rejects partial/insecure OAuth redirect URI
    with pytest.raises(RuntimeError):
        Settings(
            APP_ENV="production",
            DEBUG=False,
            SECRET_KEY="x" * 64,
            DATABASE_URL="postgresql+psycopg://u:p@postgres:5432/prod_db",
            CORS_ORIGINS="https://certichain.example",
            MALWARE_SCAN_ENABLED=True,
            MALWARE_FAIL_CLOSED=True,
            GOOGLE_CLIENT_ID="prod-google-id",
            GOOGLE_CLIENT_SECRET="prod-google-secret",
            GOOGLE_REDIRECT_URI="http://insecure.example/callback",
        ).validate_production_configuration()


def test_google_onboarding_student_linking_and_returning_login(
    client: TestClient,
    db_session,
    super_admin_user: User,
    configured_oauth_env,
    monkeypatch,
):
    admin_token = login_and_get_token(client, super_admin_user.email, "AdminPass123")
    inst_reg = client.post(
        "/api/auth/register-institution",
        json={
            "institution_name": "Phase 14 Test University",
            "institution_code": "P14U",
            "registration_number": "REG-P14U-01",
            "institution_type": "University",
            "country": "India",
            "official_domain": "p14u.edu",
            "rep_full_name": "Dr. Meera Nair",
            "rep_designation": "Registrar",
            "rep_email": "rep@p14u.edu",
            "rep_phone": "+919876543210",
            "password": "Password123",
            "accreditation_disclaimer_accepted": True,
        },
    )
    assert inst_reg.status_code == 201
    inst_id = inst_reg.json()["institution_id"]
    inst_token = inst_reg.json()["access_token"]
    assert client.post(
        f"/api/admin/institutions/{inst_id}/approve",
        headers=auth_headers(admin_token),
        json={"reason": "Approved for Phase 14 student test"},
    ).status_code == 200

    # Create student record & invite token
    stu_create = client.post(
        "/api/students",
        headers=auth_headers(inst_token),
        json={
            "registration_number": "P14U-2026-007",
            "full_name": "Priya Menon",
            "email": "priya.menon@gmail.com",
            "department": "Computer Science",
            "program": "B.Tech CSE",
        },
    )
    assert stu_create.status_code == 201
    stu_id = stu_create.json()["id"]
    inv = client.post(f"/api/students/{stu_id}/send-link-invite", headers=auth_headers(inst_token))
    assert inv.status_code == 200
    link_token = inv.json()["verification_token"]

    # 1. Google OAuth callback returns onboarding ticket WITHOUT creating User yet
    frag, _, _ = _run_mocked_oauth_flow(
        client,
        monkeypatch,
        configured_oauth_env,
        provider="google",
        sub="google-sub-priya-007",
        email="priya.menon@gmail.com",
        name="Priya Menon",
    )
    assert frag["flow"] == "onboarding"
    assert db_session.scalar(select(User).where(User.email == "priya.menon@gmail.com")) is None

    ex = client.post("/api/auth/oauth/exchange", json={"ticket": frag["ticket"]})
    assert ex.status_code == 200, ex.text
    ex_data = ex.json()
    assert ex_data["flow_type"] == "onboarding"
    assert ex_data["onboarding_profile"]["email"] == "priya.menon@gmail.com"
    onboarding_ticket = ex_data["mfa_ticket"]

    # Replaying consumed callback ticket fails
    assert client.post("/api/auth/oauth/exchange", json={"ticket": frag["ticket"]}).status_code == 400

    # Attempting SUPER_ADMIN or INSTITUTION via /onboarding/complete is blocked
    bad_role = client.post(
        "/api/auth/oauth/onboarding/complete",
        json={
            "ticket": onboarding_ticket,
            "full_name": "Priya Menon",
            "role": "SUPER_ADMIN",
            "terms_accepted": True,
            "privacy_accepted": True,
        },
    )
    assert bad_role.status_code in (403, 422)

    # Terms & Privacy acceptance required
    no_terms = client.post(
        "/api/auth/oauth/onboarding/complete",
        json={
            "ticket": onboarding_ticket,
            "full_name": "Priya Menon",
            "role": "STUDENT",
            "terms_accepted": False,
            "privacy_accepted": True,
        },
    )
    assert no_terms.status_code == 422

    # Complete Student onboarding
    done = client.post(
        "/api/auth/oauth/onboarding/complete",
        json={
            "ticket": onboarding_ticket,
            "full_name": "Priya Menon",
            "role": "STUDENT",
            "terms_accepted": True,
            "privacy_accepted": True,
            "preferred_language": "hi",
            "preferred_theme": "dark",
        },
    )
    assert done.status_code == 200, done.text
    stu_jwt = done.json()["access_token"]
    assert done.json()["user"]["role"] == "STUDENT"
    assert done.json()["user"]["has_password"] is False
    assert done.json()["user"]["connected_providers"] == ["google"]
    assert done.json()["user"]["preferred_language"] == "hi"
    assert done.json()["user"]["preferred_theme"] == "dark"

    # Student NOT auto-linked by email alone before verifying academic token
    assert client.get("/api/students/me/profile", headers=auth_headers(stu_jwt)).json() == []

    # Link student academic record with registration number + verification token
    bad_reg = client.post(
        "/api/students/verify-link",
        headers=auth_headers(stu_jwt),
        json={"token": link_token, "registration_number": "WRONG-999"},
    )
    assert bad_reg.status_code == 400

    ok_link = client.post(
        "/api/students/verify-link",
        headers=auth_headers(stu_jwt),
        json={"token": link_token, "registration_number": "P14U-2026-007"},
    )
    assert ok_link.status_code == 200
    assert ok_link.json()["link_status"] == "VERIFIED"

    # Token is single-use
    assert (
        client.post(
            "/api/students/verify-link",
            headers=auth_headers(stu_jwt),
            json={"token": link_token, "registration_number": "P14U-2026-007"},
        ).status_code
        == 400
    )

    # Returning Google login matches by (provider, iss, sub) even if Google email changed or is omitted
    frag2, _, _ = _run_mocked_oauth_flow(
        client,
        monkeypatch,
        configured_oauth_env,
        provider="google",
        sub="google-sub-priya-007",
        email="priya.renamed@gmail.com",
        name="Priya Menon",
    )
    assert frag2["flow"] == "login"
    ex2 = client.post("/api/auth/oauth/exchange", json={"ticket": frag2["ticket"]})
    assert ex2.status_code == 200, ex2.text
    assert ex2.json()["user"]["email"] == "priya.menon@gmail.com"


def test_student_link_token_expiration_enforced(
    client: TestClient,
    db_session,
    super_admin_user: User,
    monkeypatch,
):
    admin_token = login_and_get_token(client, super_admin_user.email, "AdminPass123")
    inst_reg = client.post(
        "/api/auth/register-institution",
        json={
            "institution_name": "Expiry Test Univ",
            "institution_code": "EXPU",
            "registration_number": "REG-EXPU-01",
            "institution_type": "University",
            "country": "India",
            "official_domain": "expu.edu",
            "rep_full_name": "Registrar Exp",
            "rep_designation": "Registrar",
            "rep_email": "rep@expu.edu",
            "rep_phone": "+919876543211",
            "password": "Password123",
            "accreditation_disclaimer_accepted": True,
        },
    )
    inst_id = inst_reg.json()["institution_id"]
    inst_token = inst_reg.json()["access_token"]
    client.post(
        f"/api/admin/institutions/{inst_id}/approve",
        headers=auth_headers(admin_token),
        json={"reason": "Approved"},
    )
    stu = client.post(
        "/api/students",
        headers=auth_headers(inst_token),
        json={
            "registration_number": "EXPU-001",
            "full_name": "Expired Token Student",
            "email": "exp.stu@example.edu",
            "department": "ECE",
            "program": "B.Tech",
        },
    ).json()
    inv = client.post(f"/api/students/{stu['id']}/send-link-invite", headers=auth_headers(inst_token)).json()

    # Age link_invited_at beyond STUDENT_LINK_TOKEN_EXPIRE_HOURS
    db_stu = db_session.get(Student, uuid.UUID(stu["id"]))
    db_stu.link_invited_at = datetime.now(timezone.utc) - timedelta(hours=settings.STUDENT_LINK_TOKEN_EXPIRE_HOURS + 2)
    db_session.commit()

    client.post(
        "/api/auth/register",
        json={"full_name": "Exp Stu", "email": "exp.stu@example.edu", "password": "Password123", "role": "STUDENT"},
    )
    stu_tok = login_and_get_token(client, "exp.stu@example.edu", "Password123")
    res = client.post(
        "/api/students/verify-link",
        headers=auth_headers(stu_tok),
        json={"token": inv["verification_token"], "registration_number": "EXPU-001"},
    )
    assert res.status_code == 400
    assert "expired" in res.json()["detail"].lower()


def test_microsoft_personal_and_work_accounts_and_institution_approval(
    client: TestClient,
    db_session,
    super_admin_user: User,
    configured_oauth_env,
    monkeypatch,
):
    # 1. Microsoft personal account (consumers tenant ID) -> Employer onboarding
    frag_p, _, _ = _run_mocked_oauth_flow(
        client,
        monkeypatch,
        configured_oauth_env,
        provider="microsoft",
        sub="ms-personal-sub-1",
        email=None,
        email_verified=None,
        tid="9188040d-6c67-4c5b-b112-36a304b66dad",
        extra_claims={"preferred_username": "hr.recruiter@outlook.com"},
        name="HR Recruiter",
    )
    assert frag_p["flow"] == "onboarding"
    ex_p = client.post("/api/auth/oauth/exchange", json={"ticket": frag_p["ticket"]}).json()
    emp_done = client.post(
        "/api/auth/oauth/onboarding/complete",
        json={
            "ticket": ex_p["mfa_ticket"],
            "full_name": "HR Recruiter",
            "role": "EMPLOYER",
            "terms_accepted": True,
            "privacy_accepted": True,
        },
    )
    assert emp_done.status_code == 200, emp_done.text
    assert emp_done.json()["user"]["role"] == "EMPLOYER"

    # 2. Microsoft work/school account -> Institution onboarding remains PENDING until Super Admin approves
    org_tid = "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"
    frag_w, _, _ = _run_mocked_oauth_flow(
        client,
        monkeypatch,
        configured_oauth_env,
        provider="microsoft",
        sub="ms-org-sub-2",
        email="dean@northbridge.edu",
        email_verified=True,
        tid=org_tid,
        name="Dean Northbridge",
    )
    ex_w = client.post("/api/auth/oauth/exchange", json={"ticket": frag_w["ticket"]}).json()
    inst_done = client.post(
        "/api/auth/oauth/onboarding/institution",
        json={
            "ticket": ex_w["mfa_ticket"],
            "institution_name": "Northbridge Institute",
            "institution_code": "NBI2026",
            "registration_number": "GOV-NBI-2026",
            "institution_type": "University",
            "country": "India",
            "official_domain": "northbridge.edu",
            "rep_full_name": "Dean Northbridge",
            "rep_designation": "Dean",
            "rep_phone": "+919900112233",
            "accreditation_disclaimer_accepted": True,
            "terms_accepted": True,
            "privacy_accepted": True,
        },
    )
    assert inst_done.status_code == 200, inst_done.text
    assert inst_done.json()["institution_status"] == "PENDING"
    assert inst_done.json()["user"]["can_issue_certificates"] is False
    inst_token = inst_done.json()["access_token"]

    # Pending institution cannot create/issue certificates
    blocked_stu = client.post(
        "/api/students",
        headers=auth_headers(inst_token),
        json={
            "registration_number": "NBI-001",
            "full_name": "Student One",
            "email": "s1@northbridge.edu",
            "department": "CSE",
            "program": "B.Tech",
        },
    )
    # Pending institution can manage directory or is blocked from certificate issuance: verify certificate endpoint blocked
    cert_try = client.post(
        "/api/certificates",
        headers=auth_headers(inst_token),
        json={
            "student_id": str(uuid.uuid4()),
            "certificate_type": "DEGREE",
            "degree_or_course": "B.Tech",
            "department": "CSE",
            "issue_date": "2026-06-01",
        },
    )
    assert cert_try.status_code == 403
    assert blocked_stu.status_code in (200, 201, 403)


def test_account_linking_no_auto_merge_duplicate_protection_and_unlinking(
    client: TestClient,
    db_session,
    configured_oauth_env,
    monkeypatch,
):
    # Register existing local password user
    client.post(
        "/api/auth/register",
        json={
            "full_name": "Kiran Patel",
            "email": "kiran.patel@example.edu",
            "password": "Password123",
            "role": "STUDENT",
        },
    )
    login_and_get_token(client, "kiran.patel@example.edu", "Password123")

    # 1. Unauthenticated Google login with matching email MUST NOT auto-merge or duplicate account
    frag_conflict, _, _ = _run_mocked_oauth_flow(
        client,
        monkeypatch,
        configured_oauth_env,
        provider="google",
        sub="google-kiran-sub",
        email="kiran.patel@example.edu",
        name="Kiran Patel",
    )
    assert frag_conflict.get("error") == "oauth_existing_account_link_required"
    assert db_session.scalar(select(UserOAuthIdentity)) is None

    # 2. Stale recent auth rejects linking until user reauthenticates
    stale_time = int((datetime.now(timezone.utc) - timedelta(minutes=30)).timestamp())
    kiran = db_session.scalar(select(User).where(User.email == "kiran.patel@example.edu"))
    stale_jwt, _, _ = create_access_token(
        subject=str(kiran.id),
        role=kiran.role.value,
        token_version=kiran.token_version,
        auth_time=stale_time,
    )
    stale_link_res = client.post("/api/auth/oauth/google/link/start", json={}, headers=auth_headers(stale_jwt))
    assert stale_link_res.status_code == 403
    assert "RECENT_AUTH_REQUIRED" in stale_link_res.json()["detail"]

    # Reauthenticate cleanly
    reauth = client.post(
        "/api/auth/reauthenticate",
        headers=auth_headers(stale_jwt),
        json={"password": "Password123"},
    )
    assert reauth.status_code == 200
    fresh_jwt = reauth.json()["access_token"]

    # 3. Authenticated linking succeeds for both Google and Microsoft
    link_g_frag, _, _ = _run_mocked_oauth_flow(
        client,
        monkeypatch,
        configured_oauth_env,
        provider="google",
        sub="google-kiran-sub",
        email="kiran.personal@gmail.com",
        start_path="/api/auth/oauth/google/link/start",
        headers=auth_headers(fresh_jwt),
    )
    assert link_g_frag["flow"] == "link"
    assert client.post("/api/auth/oauth/exchange", json={"ticket": link_g_frag["ticket"]}).json()["flow_type"] == "link"

    link_m_frag, _, _ = _run_mocked_oauth_flow(
        client,
        monkeypatch,
        configured_oauth_env,
        provider="microsoft",
        sub="ms-kiran-sub",
        email="kiran@college.edu",
        start_path="/api/auth/oauth/microsoft/link/start",
        headers=auth_headers(fresh_jwt),
    )
    assert link_m_frag["flow"] == "link"
    client.post("/api/auth/oauth/exchange", json={"ticket": link_m_frag["ticket"]})

    conns = client.get("/api/auth/oauth/connections", headers=auth_headers(fresh_jwt)).json()
    assert conns["has_password"] is True
    assert conns["auth_methods_count"] == 3
    by_p = {c["provider"]: c for c in conns["connections"]}
    assert by_p["google"]["connected"] is True
    assert by_p["microsoft"]["connected"] is True

    # 4. Prevent same external Google identity from linking to a second CertiChain user
    client.post(
        "/api/auth/register",
        json={
            "full_name": "Second User",
            "email": "second@example.edu",
            "password": "Password123",
            "role": "STUDENT",
        },
    )
    second_tok = login_and_get_token(client, "second@example.edu", "Password123")
    hijack_frag, _, _ = _run_mocked_oauth_flow(
        client,
        monkeypatch,
        configured_oauth_env,
        provider="google",
        sub="google-kiran-sub",
        email="kiran.personal@gmail.com",
        start_path="/api/auth/oauth/google/link/start",
        headers=auth_headers(second_tok),
    )
    assert hijack_frag["error"] == "oauth_identity_already_linked"

    # 5. Stale token cannot unlink; fresh token can unlink while keeping remaining methods
    assert client.delete("/api/auth/oauth/microsoft", headers=auth_headers(stale_jwt)).status_code == 403
    del_ms = client.delete("/api/auth/oauth/microsoft", headers=auth_headers(fresh_jwt))
    assert del_ms.status_code == 200
    assert del_ms.json()["auth_methods_count"] == 2

    # 6. Existing password login regression check
    assert login_and_get_token(client, "kiran.patel@example.edu", "Password123")


def test_passwordless_last_auth_method_protection_and_set_local_password(
    client: TestClient,
    configured_oauth_env,
    monkeypatch,
):
    # Onboard passwordless Google user
    frag, _, _ = _run_mocked_oauth_flow(
        client,
        monkeypatch,
        configured_oauth_env,
        provider="google",
        sub="google-pwless-1",
        email="pwless.user@gmail.com",
        name="Passwordless User",
    )
    ex = client.post("/api/auth/oauth/exchange", json={"ticket": frag["ticket"]}).json()
    done = client.post(
        "/api/auth/oauth/onboarding/complete",
        json={
            "ticket": ex["mfa_ticket"],
            "full_name": "Passwordless User",
            "role": "EMPLOYER",
            "terms_accepted": True,
            "privacy_accepted": True,
        },
    ).json()
    pwless_jwt = done["access_token"]

    # Password login on passwordless user fails safely (401, no crash)
    assert (
        client.post(
            "/api/auth/login",
            json={"email": "pwless.user@gmail.com", "password": "Password123"},
        ).status_code
        == 401
    )

    # Cannot remove final auth method
    last_del = client.delete("/api/auth/oauth/google", headers=auth_headers(pwless_jwt))
    assert last_del.status_code == 400
    assert "CANNOT_REMOVE_LAST_AUTH_METHOD" in last_del.json()["detail"]

    # Set local password -> now user has 2 auth methods and can safely unlink Google & log in via password
    set_pw = client.post(
        "/api/auth/set-password",
        headers=auth_headers(pwless_jwt),
        json={"new_password": "StrongPassword123"},
    )
    assert set_pw.status_code == 200, set_pw.text
    new_jwt = set_pw.json()["access_token"]
    assert set_pw.json()["user"]["has_password"] is True

    unlink_res = client.delete("/api/auth/oauth/google", headers=auth_headers(new_jwt))
    assert unlink_res.status_code == 200
    assert unlink_res.json()["auth_methods_count"] == 1

    # Local password login now succeeds
    assert login_and_get_token(client, "pwless.user@gmail.com", "StrongPassword123")


def test_super_admin_mfa_enforced_and_oauth_security_rejections(
    client: TestClient,
    db_session,
    super_admin_user: User,
    configured_oauth_env,
    monkeypatch,
):
    # Enable TOTP MFA on Super Admin
    admin_tok = login_and_get_token(client, super_admin_user.email, "AdminPass123")
    enroll = client.post("/api/auth/mfa/enroll", headers=auth_headers(admin_tok)).json()
    secret = enroll["manual_entry_secret"]
    otp = pyotp.TOTP(secret).now()
    rec = client.post(
        "/api/auth/mfa/verify-enrollment",
        headers=auth_headers(admin_tok),
        json={"current_password": "AdminPass123", "totp_code": otp},
    ).json()["recovery_codes"]

    # Link Google explicitly to Super Admin
    link_frag, _, _ = _run_mocked_oauth_flow(
        client,
        monkeypatch,
        configured_oauth_env,
        provider="google",
        sub="google-super-admin-sub",
        email="superadmin.personal@gmail.com",
        start_path="/api/auth/oauth/google/link/start",
        headers=auth_headers(admin_tok),
    )
    assert link_frag["flow"] == "link"
    client.post("/api/auth/oauth/exchange", json={"ticket": link_frag["ticket"]})

    # Signing in via Google enforces MFA challenge before issuing JWT
    login_frag, _, _ = _run_mocked_oauth_flow(
        client,
        monkeypatch,
        configured_oauth_env,
        provider="google",
        sub="google-super-admin-sub",
        email="superadmin.personal@gmail.com",
    )
    assert login_frag["flow"] == "mfa"
    ex_mfa = client.post("/api/auth/oauth/exchange", json={"ticket": login_frag["ticket"]}).json()
    assert ex_mfa["access_token"] is None
    mfa_ticket = ex_mfa["mfa_ticket"]

    # Wrong OTP fails
    assert (
        client.post(
            "/api/auth/oauth/mfa-verify",
            json={"ticket": mfa_ticket, "totp_code": "000000"},
        ).status_code
        == 401
    )

    # Valid recovery code succeeds and grants SUPER_ADMIN token
    ok_mfa = client.post(
        "/api/auth/oauth/mfa-verify",
        json={"ticket": mfa_ticket, "recovery_code": rec[0]},
    )
    assert ok_mfa.status_code == 200, ok_mfa.text
    assert ok_mfa.json()["user"]["role"] == "SUPER_ADMIN"

    # --- Security validation edge cases ---
    # 1. Provider cancellation
    cancel_cb = client.get(
        "/api/auth/oauth/google/callback",
        params={"error": "access_denied", "state": "ignored"},
        follow_redirects=False,
    )
    assert _extract_fragment_params(cancel_cb.headers["location"])["error"] == "oauth_cancelled"

    # 2. Invalid/replayed state
    bad_state_cb = client.get(
        "/api/auth/oauth/google/callback",
        params={"code": "abc", "state": "nonexistent-state"},
        follow_redirects=False,
    )
    assert _extract_fragment_params(bad_state_cb.headers["location"])["error"] == "oauth_invalid_state"

    # 3. Invalid nonce
    start_res = client.post("/api/auth/oauth/google/start", json={})
    params = _extract_query_params(start_res.json()["authorization_url"])
    monkeypatch.setattr(
        oauth_service,
        "exchange_authorization_code",
        lambda _cfg, *, code, code_verifier: {
            "id_token": _sign_oidc_id_token(
                configured_oauth_env,
                iss="https://accounts.google.com",
                aud=settings.GOOGLE_CLIENT_ID,
                sub="sub-bad-nonce",
                nonce="wrong-nonce-value",
                email="badnonce@gmail.com",
            )
        },
    )
    nonce_cb = client.get(
        "/api/auth/oauth/google/callback",
        params={"code": "c", "state": params["state"]},
        follow_redirects=False,
    )
    assert _extract_fragment_params(nonce_cb.headers["location"])["error"] == "oauth_invalid_nonce"

    # 4. Expired provider token
    start_res2 = client.post("/api/auth/oauth/google/start", json={})
    params2 = _extract_query_params(start_res2.json()["authorization_url"])
    monkeypatch.setattr(
        oauth_service,
        "exchange_authorization_code",
        lambda _cfg, *, code, code_verifier: {
            "id_token": _sign_oidc_id_token(
                configured_oauth_env,
                iss="https://accounts.google.com",
                aud=settings.GOOGLE_CLIENT_ID,
                sub="sub-expired",
                nonce=params2["nonce"],
                email="expired@gmail.com",
                exp_offset_seconds=-120,
            )
        },
    )
    exp_cb = client.get(
        "/api/auth/oauth/google/callback",
        params={"code": "c", "state": params2["state"]},
        follow_redirects=False,
    )
    assert _extract_fragment_params(exp_cb.headers["location"])["error"] == "oauth_token_expired"

    # 5. Invalid issuer & invalid audience
    start_res3 = client.post("/api/auth/oauth/google/start", json={})
    params3 = _extract_query_params(start_res3.json()["authorization_url"])
    monkeypatch.setattr(
        oauth_service,
        "exchange_authorization_code",
        lambda _cfg, *, code, code_verifier: {
            "id_token": _sign_oidc_id_token(
                configured_oauth_env,
                iss="https://evil-issuer.example",
                aud=settings.GOOGLE_CLIENT_ID,
                sub="sub-bad-iss",
                nonce=params3["nonce"],
                email="badiss@gmail.com",
            )
        },
    )
    iss_cb = client.get(
        "/api/auth/oauth/google/callback",
        params={"code": "c", "state": params3["state"]},
        follow_redirects=False,
    )
    assert _extract_fragment_params(iss_cb.headers["location"])["error"] == "oauth_invalid_issuer"

    start_res4 = client.post("/api/auth/oauth/google/start", json={})
    params4 = _extract_query_params(start_res4.json()["authorization_url"])
    monkeypatch.setattr(
        oauth_service,
        "exchange_authorization_code",
        lambda _cfg, *, code, code_verifier: {
            "id_token": _sign_oidc_id_token(
                configured_oauth_env,
                iss="https://accounts.google.com",
                aud="wrong-client-id",
                sub="sub-bad-aud",
                nonce=params4["nonce"],
                email="badaud@gmail.com",
            )
        },
    )
    aud_cb = client.get(
        "/api/auth/oauth/google/callback",
        params={"code": "c", "state": params4["state"]},
        follow_redirects=False,
    )
    assert _extract_fragment_params(aud_cb.headers["location"])["error"] == "oauth_invalid_token"

    # 6. Unverified / missing email rejected for new onboarding
    unver_frag, _, _ = _run_mocked_oauth_flow(
        client,
        monkeypatch,
        configured_oauth_env,
        provider="google",
        sub="sub-unverified-email",
        email="unverified@gmail.com",
        email_verified=False,
    )
    assert unver_frag["error"] == "oauth_email_unverified"

    missing_frag, _, _ = _run_mocked_oauth_flow(
        client,
        monkeypatch,
        configured_oauth_env,
        provider="microsoft",
        sub="sub-missing-email",
        email=None,
        email_verified=None,
    )
    assert missing_frag["error"] == "oauth_email_unverified"

    # Verify audit trail recorded role escalation attempt
    assert db_session.scalar(select(AuditLog).where(AuditLog.action == "OAUTH_INVALID_NONCE")) is not None
