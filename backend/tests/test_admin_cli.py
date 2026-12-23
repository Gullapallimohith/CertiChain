from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.cli import configure_super_admin
from app.core.security import hash_opaque_token, verify_password
from app.models.audit_log import AuditLog
from app.models.enums import InstitutionStatus, UserRole
from app.models.institution import Institution
from app.models.user import RefreshToken
from tests.conftest import auth_headers, login_and_get_token


def test_admin_cli_create_reset_reactivate_and_approve_pending_institution(
    client: TestClient,
    db_session,
):
    # 1. Register a real PENDING institution to ensure it remains unchanged & can be approved later
    reg = client.post(
        "/api/auth/register-institution",
        json={
            "institution_name": "CLI Test Pending Institute",
            "institution_code": "CLITEST1",
            "registration_number": "REG-CLITEST-01",
            "institution_type": "University",
            "country": "India",
            "official_domain": "clitest1.edu",
            "rep_full_name": "Prof. CLI Tester",
            "rep_designation": "Registrar",
            "rep_email": "rep@clitest1.edu",
            "rep_phone": "+91 9876543210",
            "password": "InstPass123!",
            "accreditation_disclaimer_accepted": True,
        },
    )
    assert reg.status_code == 201, reg.text
    inst = db_session.scalar(select(Institution).where(Institution.institution_code == "CLITEST1"))
    assert inst is not None and inst.status == InstitutionStatus.PENDING

    # 2. Weak passwords rejected by CLI validation
    with pytest.raises(ValueError, match="uppercase and lowercase"):
        configure_super_admin("admin@certichain.org", "Platform Super Admin", "weakpass1", db=db_session)

    # 3. Initial creation of admin@certichain.org via CLI logic
    created, mode = configure_super_admin(
        "admin@certichain.org",
        "Platform Super Admin",
        "InitialAdm1nPass",
        reset_if_exists=True,
        db=db_session,
    )
    assert mode == "created"
    assert created.email == "admin@certichain.org"
    assert created.role == UserRole.SUPER_ADMIN
    assert created.is_active is True
    assert created.password_hash.startswith("$2b$")
    assert verify_password("InitialAdm1nPass", created.password_hash)

    # Confirm pending institution remained unchanged after CLI provisioning
    db_session.refresh(inst)
    assert inst.status == InstitutionStatus.PENDING

    # 4. Simulate inactive/locked account + active refresh token, then securely reset password via CLI
    created.is_active = False
    created.failed_login_attempts = 5
    created.locked_until = datetime.now(timezone.utc) + timedelta(minutes=15)
    old_rt = RefreshToken(
        user_id=created.id,
        token_hash=hash_opaque_token("old-token-value"),
        family_id=created.id,
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
    )
    db_session.add(old_rt)
    db_session.commit()

    reset_user, reset_mode = configure_super_admin(
        "admin@certichain.org",
        "Platform Super Admin",
        "RotatedAdm2nPass",
        reset_if_exists=True,
        db=db_session,
    )
    assert reset_mode == "reset"
    assert reset_user.id == created.id
    assert reset_user.is_active is True
    assert reset_user.failed_login_attempts == 0
    assert reset_user.locked_until is None
    assert reset_user.token_version == 2
    assert verify_password("RotatedAdm2nPass", reset_user.password_hash)
    assert not verify_password("InitialAdm1nPass", reset_user.password_hash)
    db_session.refresh(old_rt)
    assert old_rt.revoked_at is not None

    # Confirm audit log records contain zero passwords
    logs = list(
        db_session.scalars(
            select(AuditLog).where(AuditLog.entity_id == created.id).order_by(AuditLog.created_at.asc())
        )
    )
    assert any(log.action == "SUPER_ADMIN_PROVISIONED_CLI" for log in logs)
    assert any(log.action == "SUPER_ADMIN_PASSWORD_RESET_CLI" for log in logs)
    for log in logs:
        raw_meta = str(log.metadata_json or "")
        assert "RotatedAdm2nPass" not in raw_meta
        assert "InitialAdm1nPass" not in raw_meta

    # 5. Confirm reset admin@certichain.org logs in via real API and approves pending institution
    assert (
        client.post(
            "/api/auth/login",
            json={"email": "admin@certichain.org", "password": "InitialAdm1nPass"},
        ).status_code
        == 401
    )
    token = login_and_get_token(client, "admin@certichain.org", "RotatedAdm2nPass")
    approve_resp = client.post(
        f"/api/admin/institutions/{inst.id}/approve",
        json={"reason": "Approved by CLI-provisioned Super Admin."},
        headers=auth_headers(token),
    )
    assert approve_resp.status_code == 200, approve_resp.text
    assert approve_resp.json()["status"] == "APPROVED"

    # 6. Non-Super-Admin accounts cannot be silently escalated via CLI
    with pytest.raises(ValueError, match="refusing to escalate"):
        configure_super_admin(
            "rep@clitest1.edu",
            "Hijack Attempt",
            "StrongPass123",
            reset_if_exists=True,
            db=db_session,
        )
