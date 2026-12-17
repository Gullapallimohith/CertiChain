from datetime import date
import uuid
from app.models.certificate import Certificate
from app.models.enums import CertificateStatus, CertificateType, CredentialOrigin
from app.models.student import Student
from tests.conftest import auth_headers, login_and_get_token


def test_institution_approval_and_suspension_permissions(client, db_session, super_admin_user):
    reg_resp = client.post(
        "/api/auth/register-institution",
        json={
            "institution_name": "Metropolitan Institute of Technology",
            "institution_code": "MIT",
            "registration_number": "EDU-2026-MIT",
            "institution_type": "University",
            "country": "India",
            "official_domain": "mit.edu",
            "rep_full_name": "Prof. Menon",
            "rep_designation": "Registrar",
            "rep_email": "registrar@mit.edu",
            "rep_phone": "+91 9000011111",
            "password": "Password123",
            "accreditation_disclaimer_accepted": True,
        },
    )
    assert reg_resp.status_code == 201
    inst_id = reg_resp.json()["institution_id"]

    inst_token = login_and_get_token(client, "registrar@mit.edu", "Password123")
    admin_token = login_and_get_token(client, super_admin_user.email, "AdminPass123")

    # 1. PENDING institution cannot pass issuance gate
    gate_pending = client.get("/api/certificates/issuance-gate-check", headers=auth_headers(inst_token))
    assert gate_pending.status_code == 403

    # 2. Super Admin opens review and approves institution
    review_resp = client.patch(f"/api/admin/institutions/{inst_id}/review", headers=auth_headers(admin_token))
    assert review_resp.status_code == 200
    assert review_resp.json()["status"] == "UNDER_REVIEW"

    approve_resp = client.post(
        f"/api/admin/institutions/{inst_id}/approve",
        headers=auth_headers(admin_token),
        json={"reason": "Verified registration documents."},
    )
    assert approve_resp.status_code == 200
    assert approve_resp.json()["status"] == "APPROVED"
    assert approve_resp.json()["can_issue_certificates"] is True

    gate_approved = client.get("/api/certificates/issuance-gate-check", headers=auth_headers(inst_token))
    assert gate_approved.status_code == 200

    # Insert an issued certificate for testing post-suspension validity & revocation request
    stu = Student(
        institution_id=uuid.UUID(inst_id),
        registration_number="MIT-2026-01",
        full_name="Ananya Sharma",
        email="ananya@mit.edu",
        department="CSE",
        program="B.Tech",
        graduation_year=2026,
    )
    db_session.add(stu)
    db_session.flush()

    cert = Certificate(
        certificate_code="CC-2026-MIT-0001",
        institution_id=uuid.UUID(inst_id),
        student_id=stu.id,
        issued_by_user_id=uuid.UUID(reg_resp.json()["id"]),
        certificate_type=CertificateType.DEGREE,
        credential_origin=CredentialOrigin.BLOCKCHAIN_ISSUED,
        degree_or_course="B.Tech CSE",
        department="CSE",
        graduation_year=2026,
        issue_date=date(2026, 6, 15),
        document_hash_sha256="a" * 64,
        pdf_storage_path="storage/certificates/CC-2026-MIT-0001.pdf",
        qr_storage_path="storage/certificates/CC-2026-MIT-0001.png",
        verification_url="http://localhost:5173/verify/CC-2026-MIT-0001",
        status=CertificateStatus.ISSUED,
        on_chain_anchored=True,
    )
    db_session.add(cert)
    db_session.commit()

    # 3. Super Admin suspends institution
    suspend_resp = client.post(
        f"/api/admin/institutions/{inst_id}/suspend",
        headers=auth_headers(admin_token),
        json={"reason": "Annual compliance audit pending."},
    )
    assert suspend_resp.status_code == 200
    assert suspend_resp.json()["status"] == "SUSPENDED"
    assert suspend_resp.json()["can_issue_certificates"] is False

    # Suspended institution cannot issue new certificates
    gate_suspended = client.get("/api/certificates/issuance-gate-check", headers=auth_headers(inst_token))
    assert gate_suspended.status_code == 403

    # In Phase 7+, synthetic DB-anchored rows absent from the active blockchain trigger reconciliation rather than fake verification
    pub_verify = client.get("/api/verifications/public/CC-2026-MIT-0001")
    assert pub_verify.status_code == 200
    pub_data = pub_verify.json()
    assert pub_data["verification_status"] in (
        "VERIFICATION_REQUIRES_RECONCILIATION",
        "BLOCKCHAIN_TEMPORARILY_UNAVAILABLE",
    )
    assert pub_data["institution_status"] == "SUSPENDED"
    assert pub_data["masked_student_name"] == "A***** S*****"

    # Suspended institution retains permission to submit revocation request for existing certificate
    rev_req = client.post(
        f"/api/certificates/{cert.id}/revocation-requests",
        headers=auth_headers(inst_token),
        json={"reason": "Clerical duplicate discovered during registrar audit."},
    )
    assert rev_req.status_code == 201
    rev_id = rev_req.json()["id"]
    assert rev_req.json()["request_status"] == "PENDING_ADMIN_APPROVAL"

    # Super Admin approves revocation request -> certificate becomes CERTIFICATE_REVOKED
    approve_rev = client.post(
        f"/api/admin/revocation-requests/{rev_id}/approve",
        headers=auth_headers(admin_token),
        json={"reason": "Verified clerical duplicate request."},
    )
    assert approve_rev.status_code == 200
    assert approve_rev.json()["request_status"] == "APPROVED"

    pub_after_revoke = client.get("/api/verifications/public/CC-2026-MIT-0001")
    assert pub_after_revoke.status_code == 200
    assert pub_after_revoke.json()["verification_status"] in ("CERTIFICATE_REVOKED", "VERIFICATION_REQUIRES_RECONCILIATION")

    # Audit logs recorded the governance lifecycle
    audit_resp = client.get("/api/audit-logs", headers=auth_headers(admin_token))
    assert audit_resp.status_code == 200
    actions = {entry["action"] for entry in audit_resp.json()}
    assert "INSTITUTION_APPROVED" in actions
    assert "INSTITUTION_SUSPENDED" in actions
    assert "REVOCATION_REQUEST_APPROVED" in actions
