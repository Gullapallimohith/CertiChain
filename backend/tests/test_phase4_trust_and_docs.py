import io
import uuid
from sqlalchemy import select
from app.core.config import settings
from app.models.audit_log import AuditLog
from app.models.institution import Institution, InstitutionVerificationHistory
from tests.conftest import auth_headers, login_and_get_token


def _inst_payload(code: str, email: str, reg_no: str, name: str) -> dict:
    return {
        "institution_name": name,
        "institution_code": code,
        "registration_number": reg_no,
        "institution_type": "University",
        "affiliated_university": "National Technical Board",
        "year_of_establishment": 2005,
        "official_email": f"office@{code.lower()}.edu",
        "contact_number": "+91 80 1234 5678",
        "accreditation_details": "NAAC Grade A",
        "address_line": "42 Academic Avenue",
        "city": "Bengaluru",
        "state": "Karnataka",
        "country": "India",
        "postal_code": "560001",
        "official_domain": f"{code.lower()}.edu",
        "website_url": f"https://{code.lower()}.edu",
        "rep_full_name": f"Registrar {code}",
        "rep_designation": "Registrar",
        "rep_email": email,
        "rep_phone": "+91 9876543210",
        "password": "Password123",
        "accreditation_disclaimer_accepted": True,
    }


def test_institution_registration_and_duplicate_rejection(client, super_admin_user):
    payload = _inst_payload("UNI1", "rep@uni1.edu", "REG-UNI1-01", "University One")
    resp = client.post("/api/auth/register-institution", json=payload)
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["institution_status"] == "PENDING"
    assert data["access_token"]
    assert data["user"]["institution_id"] == data["institution_id"]

    # Duplicate email / code / registration_number rejected
    dup = client.post("/api/auth/register-institution", json=payload)
    assert dup.status_code == 409

    dup_code = _inst_payload("UNI1", "other@uni1.edu", "REG-OTHER", "Other Uni")
    assert client.post("/api/auth/register-institution", json=dup_code).status_code == 409


def test_document_upload_validation_and_access_control(client, super_admin_user, monkeypatch):
    monkeypatch.setattr(settings, "MAX_UPLOAD_SIZE_MB", 1)
    r1 = client.post(
        "/api/auth/register-institution",
        json=_inst_payload("DOC1", "rep@doc1.edu", "REG-DOC1", "Doc University One"),
    )
    r2 = client.post(
        "/api/auth/register-institution",
        json=_inst_payload("DOC2", "rep@doc2.edu", "REG-DOC2", "Doc University Two"),
    )
    assert r1.status_code == 201 and r2.status_code == 201
    token1 = r1.json()["access_token"]
    token2 = r2.json()["access_token"]
    inst1_id = r1.json()["institution_id"]

    # 1. Valid PDF upload
    valid_pdf = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF"
    up_ok = client.post(
        "/api/institutions/me/documents",
        headers=auth_headers(token1),
        data={"document_type": "REGISTRATION_CERTIFICATE"},
        files={"file": ("charter.pdf", io.BytesIO(valid_pdf), "application/pdf")},
    )
    assert up_ok.status_code == 201, up_ok.text
    doc_id = up_ok.json()["id"]
    assert len(up_ok.json()["file_hash_sha256"]) == 64
    assert up_ok.json()["malware_scan_status"] in {"CLEAN", "NOT_CONFIGURED", "DISABLED"}

    # 2. Invalid file extension rejected
    bad_ext = client.post(
        "/api/institutions/me/documents",
        headers=auth_headers(token1),
        data={"document_type": "AUTHORIZATION_LETTER"},
        files={"file": ("script.exe", io.BytesIO(b"MZ123"), "application/octet-stream")},
    )
    assert bad_ext.status_code == 400

    # 3. Spoofed magic bytes inside .pdf rejected
    spoof_pdf = client.post(
        "/api/institutions/me/documents",
        headers=auth_headers(token1),
        data={"document_type": "AUTHORIZATION_LETTER"},
        files={"file": ("fake.pdf", io.BytesIO(b"MZ\x90\x00not-a-pdf"), "application/pdf")},
    )
    assert spoof_pdf.status_code == 400

    # 4. Oversized file (> 1 MB configured in test conftest) rejected
    big_pdf = b"%PDF-1.4\n" + (b"A" * (1024 * 1024 + 1024))
    oversized = client.post(
        "/api/institutions/me/documents",
        headers=auth_headers(token1),
        data={"document_type": "ADDITIONAL_SUPPORTING"},
        files={"file": ("huge.pdf", io.BytesIO(big_pdf), "application/pdf")},
    )
    assert oversized.status_code == 413

    # 5. Unauthorized document access rejected (anonymous & cross-institution)
    assert client.get(f"/api/institutions/{inst1_id}/documents/{doc_id}").status_code == 401
    assert (
        client.get(f"/api/institutions/{inst1_id}/documents/{doc_id}", headers=auth_headers(token2)).status_code
        == 403
    )

    # 6. Owning institution & Super Admin can preview/download
    own_dl = client.get(f"/api/institutions/me/documents/{doc_id}?download=true", headers=auth_headers(token1))
    assert own_dl.status_code == 200
    assert own_dl.content == valid_pdf

    admin_token = login_and_get_token(client, super_admin_user.email, "AdminPass123")
    admin_dl = client.get(
        f"/api/admin/institutions/{inst1_id}/documents/{doc_id}",
        headers=auth_headers(admin_token),
    )
    assert admin_dl.status_code == 200
    assert admin_dl.content == valid_pdf


def test_trust_workflow_rejection_resubmission_reactivation_and_invalid_transitions(
    client, db_session, super_admin_user
):
    reg = client.post(
        "/api/auth/register-institution",
        json=_inst_payload("WORK1", "rep@work1.edu", "REG-WORK1", "Workflow Institute"),
    )
    assert reg.status_code == 201
    inst_id = reg.json()["institution_id"]
    inst_token = reg.json()["access_token"]
    admin_token = login_and_get_token(client, super_admin_user.email, "AdminPass123")

    # Institution cannot approve itself -> 403 + logged as unauthorized attempt
    self_approve = client.post(
        f"/api/admin/institutions/{inst_id}/approve",
        headers=auth_headers(inst_token),
        json={"reason": "Self approval attempt"},
    )
    assert self_approve.status_code == 403

    # Invalid transition: PENDING -> SUSPENDED rejected
    bad_suspend = client.post(
        f"/api/admin/institutions/{inst_id}/suspend",
        headers=auth_headers(admin_token),
        json={"reason": "Cannot suspend pending institution"},
    )
    assert bad_suspend.status_code == 400

    # Mark UNDER_REVIEW -> Request corrections -> Resubmit -> Reject -> Resubmit -> Approve -> Suspend -> Reactivate
    assert (
        client.patch(f"/api/admin/institutions/{inst_id}/review", headers=auth_headers(admin_token)).status_code == 200
    )

    corr = client.post(
        f"/api/admin/institutions/{inst_id}/request-corrections",
        headers=auth_headers(admin_token),
        json={"reason": "Please clarify affiliation details."},
    )
    assert corr.status_code == 200
    assert corr.json()["correction_requested"] is True

    rej = client.post(
        f"/api/admin/institutions/{inst_id}/reject",
        headers=auth_headers(admin_token),
        json={"reason": "Missing signed authorization letter."},
    )
    assert rej.status_code == 200
    assert rej.json()["status"] == "REJECTED"

    # Invalid transition: REJECTED -> APPROVED directly rejected
    assert (
        client.post(
            f"/api/admin/institutions/{inst_id}/approve",
            headers=auth_headers(admin_token),
            json={"reason": "Skipping resubmission"},
        ).status_code
        == 400
    )

    # Institution corrects and resubmits -> PENDING
    resub = client.put(
        "/api/institutions/me/resubmit",
        headers=auth_headers(inst_token),
        json={
            "website_url": "https://verified.work1.edu",
            "resubmission_notes": "Uploaded corrected authorization letter and updated website.",
        },
    )
    assert resub.status_code == 200
    assert resub.json()["status"] == "PENDING"

    # Approve -> Suspend -> Reactivate
    assert (
        client.post(
            f"/api/admin/institutions/{inst_id}/approve",
            headers=auth_headers(admin_token),
            json={"reason": "All checks passed."},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/admin/institutions/{inst_id}/suspend",
            headers=auth_headers(admin_token),
            json={"reason": "Temporary audit."},
        ).status_code
        == 200
    )
    assert client.get("/api/certificates/issuance-gate-check", headers=auth_headers(inst_token)).status_code == 403

    react = client.post(
        f"/api/admin/institutions/{inst_id}/reactivate",
        headers=auth_headers(admin_token),
        json={"reason": "Audit resolved."},
    )
    assert react.status_code == 200
    assert react.json()["status"] == "APPROVED"
    assert react.json()["can_issue_certificates"] is True

    # Verify history & notifications & audit logs persisted
    hist_resp = client.get("/api/institutions/me/verification-history", headers=auth_headers(inst_token))
    assert hist_resp.status_code == 200
    assert len(hist_resp.json()) >= 7

    notif_resp = client.get("/api/notifications", headers=auth_headers(inst_token))
    assert notif_resp.status_code == 200
    assert notif_resp.json()["unread_count"] >= 5
    first_notif_id = notif_resp.json()["items"][0]["id"]
    assert client.patch(f"/api/notifications/{first_notif_id}/read", headers=auth_headers(inst_token)).status_code == 200

    # Verify unauthorized attempt audit log & DB persistence
    unauth_logs = list(
        db_session.scalars(select(AuditLog).where(AuditLog.action == "UNAUTHORIZED_ROLE_ACCESS_ATTEMPT"))
    )
    assert len(unauth_logs) >= 1
    db_inst = db_session.get(Institution, uuid.UUID(inst_id))
    assert db_inst is not None and db_inst.status.value == "APPROVED"
    hist_rows = list(db_session.scalars(select(InstitutionVerificationHistory)))
    assert len(hist_rows) >= 7


def test_representative_invitation_activation_and_deactivation(client, super_admin_user):
    reg = client.post(
        "/api/auth/register-institution",
        json=_inst_payload("REPS1", "owner@reps1.edu", "REG-REPS1", "Representative Test Uni"),
    )
    assert reg.status_code == 201
    owner_token = reg.json()["access_token"]

    # Invite additional representative
    inv = client.post(
        "/api/institutions/me/representatives",
        headers=auth_headers(owner_token),
        json={
            "full_name": "Dean Controller",
            "designation": "Controller of Examinations",
            "official_email": "dean@reps1.edu",
            "phone": "+91 9811122233",
        },
    )
    assert inv.status_code == 201, inv.text
    rep_id = inv.json()["representative"]["id"]
    activation_token = inv.json()["activation_token"]
    assert activation_token

    # Activate invited representative account
    act = client.post(
        "/api/auth/accept-representative-invite",
        json={"token": activation_token, "password": "RepPassword123"},
    )
    assert act.status_code == 200, act.text
    rep_token = act.json()["access_token"]

    # Representative can access their institution profile
    me_inst = client.get("/api/institutions/me", headers=auth_headers(rep_token))
    assert me_inst.status_code == 200
    assert me_inst.json()["institution_code"] == "REPS1"

    # Owner deactivates representative -> rep access immediately blocked (403)
    deact = client.patch(
        f"/api/institutions/me/representatives/{rep_id}",
        headers=auth_headers(owner_token),
        json={"is_active": False},
    )
    assert deact.status_code == 200
    assert client.get("/api/institutions/me", headers=auth_headers(rep_token)).status_code == 403
