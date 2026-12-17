from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import uuid
from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import select

from app.database.session import get_db
from app.main import app
from app.models.audit_log import AuditLog
from app.models.certificate import Certificate
from tests.conftest import TestingSessionLocal, auth_headers, login_and_get_token


def _register_and_approve_inst(client, admin_token: str, code: str, email: str, reg_no: str, name: str):
    reg = client.post(
        "/api/auth/register-institution",
        json={
            "institution_name": name,
            "institution_code": code,
            "registration_number": reg_no,
            "institution_type": "University",
            "country": "India",
            "city": "Bengaluru",
            "state": "Karnataka",
            "official_domain": f"{code.lower()}.edu",
            "rep_full_name": f"Registrar {code}",
            "rep_designation": "Registrar",
            "rep_email": email,
            "rep_phone": "+91 9876543210",
            "password": "Password123",
            "accreditation_disclaimer_accepted": True,
        },
    )
    assert reg.status_code == 201, reg.text
    inst_id = reg.json()["institution_id"]
    token = reg.json()["access_token"]
    app_resp = client.post(
        f"/api/admin/institutions/{inst_id}/approve",
        headers=auth_headers(admin_token),
        json={"reason": "Verified Phase 5 test institution."},
    )
    assert app_resp.status_code == 200, app_resp.text
    return inst_id, token


def test_student_crud_isolation_and_secure_account_linking(client, super_admin_user):
    admin_token = login_and_get_token(client, super_admin_user.email, "AdminPass123")
    _, token_a = _register_and_approve_inst(client, admin_token, "P5A", "rep@p5a.edu", "REG-P5A", "Alpha Fictional Tech")
    _, token_b = _register_and_approve_inst(client, admin_token, "P5B", "rep@p5b.edu", "REG-P5B", "Beta Fictional Tech")

    # Register a student user BEFORE creating student record to verify NO auto-linking by email alone
    stu_reg = client.post(
        "/api/auth/register",
        json={
            "full_name": "Aarav Kulkarni",
            "email": "aarav.kulkarni@example.edu",
            "password": "Password123",
            "role": "STUDENT",
        },
    )
    assert stu_reg.status_code == 201
    stu_token = login_and_get_token(client, "aarav.kulkarni@example.edu", "Password123")

    # 1. Create student
    c_resp = client.post(
        "/api/students",
        headers=auth_headers(token_a),
        json={
            "registration_number": "P5A-2026-001",
            "roll_number": "CS26001",
            "full_name": "Aarav Kulkarni",
            "email": "aarav.kulkarni@example.edu",
            "department": "Computer Science",
            "program": "B.Tech Computer Science",
            "enrollment_year": 2022,
            "graduation_year": 2026,
            "academic_status": "ACTIVE",
        },
    )
    assert c_resp.status_code == 201, c_resp.text
    stu_id = c_resp.json()["id"]
    assert c_resp.json()["link_status"] == "UNLINKED"
    assert c_resp.json()["user_id"] is None  # Must NOT auto-link on email alone

    # Student cannot see unlinked record yet
    assert client.get("/api/students/me/profile", headers=auth_headers(stu_token)).json() == []

    # 2. Duplicate registration number rejected
    dup = client.post(
        "/api/students",
        headers=auth_headers(token_a),
        json={
            "registration_number": "P5A-2026-001",
            "full_name": "Another Name",
            "email": "other@example.edu",
            "department": "CSE",
            "program": "B.Tech",
        },
    )
    assert dup.status_code == 409

    # 3. Student profile update
    upd = client.put(
        f"/api/students/{stu_id}",
        headers=auth_headers(token_a),
        json={"cgpa_or_percentage": "9.10 CGPA", "academic_status": "GRADUATED"},
    )
    assert upd.status_code == 200
    assert upd.json()["cgpa_or_percentage"] == "9.10 CGPA"

    # 4. Cross-institution access rejected
    assert client.get(f"/api/students/{stu_id}", headers=auth_headers(token_b)).status_code == 403
    assert (
        client.put(f"/api/students/{stu_id}", headers=auth_headers(token_b), json={"full_name": "Tamper"}).status_code
        == 403
    )

    # 5. Secure invitation + ownership verification
    inv = client.post(f"/api/students/{stu_id}/send-link-invite", headers=auth_headers(token_a))
    assert inv.status_code == 200
    ver_token = inv.json()["verification_token"]

    # Wrong registration number fails
    bad_link = client.post(
        "/api/students/verify-link",
        headers=auth_headers(stu_token),
        json={"token": ver_token, "registration_number": "WRONG-REG"},
    )
    assert bad_link.status_code == 400

    # Valid token + registration number links account
    ok_link = client.post(
        "/api/students/verify-link",
        headers=auth_headers(stu_token),
        json={"token": ver_token, "registration_number": "P5A-2026-001"},
    )
    assert ok_link.status_code == 200
    assert ok_link.json()["link_status"] == "VERIFIED"
    assert len(client.get("/api/students/me/profile", headers=auth_headers(stu_token)).json()) == 1


def test_excel_and_csv_student_import_validation_and_duplicates(client, super_admin_user):
    admin_token = login_and_get_token(client, super_admin_user.email, "AdminPass123")
    _, inst_token = _register_and_approve_inst(client, admin_token, "IMP1", "rep@imp1.edu", "REG-IMP1", "Import Fictional Univ")

    # Template download
    tpl = client.get("/api/students/import/template", headers=auth_headers(inst_token))
    assert tpl.status_code == 200
    assert tpl.content.startswith(b"PK\x03\x04")

    # 1. Valid Excel import
    wb = Workbook()
    ws = wb.active
    ws.append(["full_name", "registration_number", "email", "department", "program", "graduation_year"])
    ws.append(["Diya Nair", "IMP1-001", "diya@example.edu", "ECE", "B.Tech ECE", 2026])
    ws.append(["Rohan Sen", "IMP1-002", "rohan@example.edu", "CSE", "B.Tech CSE", 2026])
    wb_buf = io.BytesIO()
    wb.save(wb_buf)

    prev_xlsx = client.post(
        "/api/students/import/preview",
        headers=auth_headers(inst_token),
        files={"file": ("students.xlsx", io.BytesIO(wb_buf.getvalue()), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert prev_xlsx.status_code == 200, prev_xlsx.text
    assert prev_xlsx.json()["valid_count"] == 2

    conf_xlsx = client.post(
        "/api/students/import/confirm",
        headers=auth_headers(inst_token),
        json={
            "filename": "students.xlsx",
            "file_format": "xlsx",
            "rows": [{"row_number": r["row_number"], **r["data"]} for r in prev_xlsx.json()["rows"]],
        },
    )
    assert conf_xlsx.status_code == 200
    assert conf_xlsx.json()["imported_rows"] == 2

    # 2. CSV with 1 valid, 1 duplicate (IMP1-001), and 1 formula injection
    csv_body = (
        "full_name,registration_number,email,department,program,graduation_year\n"
        "Meera Iyer,IMP1-003,meera@example.edu,IT,B.Tech IT,2027\n"
        "Dup User,IMP1-001,dup@example.edu,ECE,B.Tech ECE,2026\n"
        "=CMD(),IMP1-004,bad-email,CSE,B.Tech CSE,2026\n"
    ).encode("utf-8")
    prev_csv = client.post(
        "/api/students/import/preview",
        headers=auth_headers(inst_token),
        files={"file": ("roster.csv", io.BytesIO(csv_body), "text/csv")},
    )
    assert prev_csv.status_code == 200
    assert prev_csv.json()["valid_count"] == 1
    assert prev_csv.json()["duplicate_count"] == 1
    assert prev_csv.json()["invalid_count"] == 2

    conf_csv = client.post(
        "/api/students/import/confirm",
        headers=auth_headers(inst_token),
        json={
            "filename": "roster.csv",
            "file_format": "csv",
            "rows": [{"row_number": r["row_number"], **r["data"]} for r in prev_csv.json()["rows"]],
        },
    )
    assert conf_csv.status_code == 200
    assert conf_csv.json()["imported_rows"] == 1
    assert conf_csv.json()["skipped_rows"] == 2

    # 3. Invalid spreadsheet extension rejected
    bad_file = client.post(
        "/api/students/import/preview",
        headers=auth_headers(inst_token),
        files={"file": ("malware.txt", io.BytesIO(b"hello"), "text/plain")},
    )
    assert bad_file.status_code == 400


def test_certificate_generation_templates_sha256_qr_and_isolation(client, db_session, super_admin_user):
    admin_token = login_and_get_token(client, super_admin_user.email, "AdminPass123")
    inst_id, inst_token = _register_and_approve_inst(
        client, admin_token, "CERT1", "rep@cert1.edu", "REG-CERT1", "Fictional Horizon University"
    )
    _, other_inst_token = _register_and_approve_inst(
        client, admin_token, "CERT2", "rep@cert2.edu", "REG-CERT2", "Other Fictional College"
    )

    # Pending institution rejected from certificate generation
    pend_reg = client.post(
        "/api/auth/register-institution",
        json={
            "institution_name": "Pending Fictional Inst",
            "institution_code": "PND1",
            "registration_number": "REG-PND1",
            "institution_type": "College",
            "country": "India",
            "official_domain": "pnd1.edu",
            "rep_full_name": "Rep Pending",
            "rep_designation": "Dean",
            "rep_email": "rep@pnd1.edu",
            "rep_phone": "+91 9000000001",
            "password": "Password123",
            "accreditation_disclaimer_accepted": True,
        },
    )
    pend_token = pend_reg.json()["access_token"]

    # Create student + linked student account + second unlinked student
    client.post(
        "/api/auth/register",
        json={"full_name": "Diya Fictional", "email": "diya.cert@example.edu", "password": "Password123", "role": "STUDENT"},
    )
    client.post(
        "/api/auth/register",
        json={"full_name": "Other Student", "email": "other.stu@example.edu", "password": "Password123", "role": "STUDENT"},
    )
    stu_token = login_and_get_token(client, "diya.cert@example.edu", "Password123")
    other_stu_token = login_and_get_token(client, "other.stu@example.edu", "Password123")

    s_resp = client.post(
        "/api/students",
        headers=auth_headers(inst_token),
        json={
            "registration_number": "CERT1-2026-01",
            "full_name": "Diya Fictional With A Very Long Academic Name",
            "email": "diya.cert@example.edu",
            "department": "Computer Science and Engineering",
            "program": "B.Tech Computer Science and Engineering",
            "graduation_year": 2026,
        },
    )
    stu_id = s_resp.json()["id"]
    inv = client.post(f"/api/students/{stu_id}/send-link-invite", headers=auth_headers(inst_token))
    client.post(
        "/api/students/verify-link",
        headers=auth_headers(stu_token),
        json={"token": inv.json()["verification_token"], "registration_number": "CERT1-2026-01"},
    )

    # Templates endpoint returns 5 templates
    tpls = client.get("/api/certificates/templates")
    assert tpls.status_code == 200
    assert len(tpls.json()) >= 5

    # Pending institution cannot create certificate
    assert (
        client.post(
            "/api/certificates",
            headers=auth_headers(pend_token),
            json={
                "student_id": stu_id,
                "certificate_type": "DEGREE",
                "certificate_title": "Bachelor of Technology",
                "degree_or_course": "B.Tech CSE",
                "department": "CSE",
                "graduation_year": 2026,
                "issue_date": "2026-06-15",
                "signatory_name": "Registrar",
                "signatory_designation": "Registrar",
            },
        ).status_code
        == 403
    )

    # Create DRAFT certificate -> edit -> finalize PDF
    draft = client.post(
        "/api/certificates",
        headers=auth_headers(inst_token),
        json={
            "student_id": stu_id,
            "certificate_type": "DEGREE",
            "certificate_title": "Bachelor of Technology",
            "degree_or_course": "B.Tech Computer Science and Engineering",
            "department": "Computer Science and Engineering",
            "graduation_year": 2026,
            "issue_date": "2026-06-15",
            "signatory_name": "Prof. K. Rao",
            "signatory_designation": "Registrar",
            "template_id": "premium_gold_border",
            "orientation": "landscape",
            "accent_color": "#B45309",
            "finalize_immediately": False,
        },
    )
    assert draft.status_code == 201, draft.text
    cert_id = draft.json()["id"]
    cert_code = draft.json()["certificate_code"]
    assert draft.json()["status"] == "DRAFT"

    # Duplicate certificate rejected
    dup_cert = client.post(
        "/api/certificates",
        headers=auth_headers(inst_token),
        json={
            "student_id": stu_id,
            "certificate_type": "DEGREE",
            "certificate_title": "Bachelor of Technology",
            "degree_or_course": "B.Tech Computer Science and Engineering",
            "department": "Computer Science and Engineering",
            "graduation_year": 2026,
            "issue_date": "2026-06-15",
            "signatory_name": "Prof. K. Rao",
            "signatory_designation": "Registrar",
        },
    )
    assert dup_cert.status_code == 409

    # Finalize PDF + QR + SHA-256
    gen = client.post(f"/api/certificates/{cert_id}/generate", headers=auth_headers(inst_token))
    assert gen.status_code == 200, gen.text
    assert gen.json()["status"] == "PENDING_BLOCKCHAIN_REGISTRATION"
    expected_sha = gen.json()["document_hash_sha256"]
    assert len(expected_sha) == 64

    # Download PDF and confirm exact SHA-256 matches final PDF bytes
    dl = client.get(f"/api/certificates/{cert_id}/download", headers=auth_headers(stu_token))
    assert dl.status_code == 200
    assert dl.content.startswith(b"%PDF-")
    assert hashlib.sha256(dl.content).hexdigest() == expected_sha

    # Integrity check: exact bytes pass, 1-byte tampered fails
    ok_int = client.post(
        f"/api/certificates/{cert_id}/verify-integrity",
        headers=auth_headers(inst_token),
        files={"file": ("cert.pdf", io.BytesIO(dl.content), "application/pdf")},
    )
    assert ok_int.status_code == 200 and ok_int.json()["integrity_valid"] is True

    tampered_bytes = bytearray(dl.content)
    tampered_bytes[-10] ^= 0xFF
    bad_int = client.post(
        f"/api/certificates/{cert_id}/verify-integrity",
        headers=auth_headers(inst_token),
        files={"file": ("tampered.pdf", io.BytesIO(bytes(tampered_bytes)), "application/pdf")},
    )
    assert bad_int.status_code == 200 and bad_int.json()["integrity_valid"] is False

    # QR code PNG returned
    qr = client.get(f"/api/certificates/{cert_id}/qr", headers=auth_headers(stu_token))
    assert qr.status_code == 200
    assert qr.content.startswith(b"\x89PNG\r\n\x1a\n")

    # Public verification shows pending blockchain message & masked name (never blockchain verified)
    pub = client.get(f"/api/verifications/public/{cert_code}")
    assert pub.status_code == 200
    assert pub.json()["verification_status"] == "BLOCKCHAIN_REGISTRATION_PENDING"
    assert pub.json()["verification_label"] == "Blockchain Registration Pending"
    assert pub.json()["on_chain_anchored"] is False
    assert "Diya" not in pub.json()["masked_student_name"]

    # Unauthorized downloads rejected (anonymous, other institution, other student)
    assert client.get(f"/api/certificates/{cert_id}/download").status_code == 401
    assert client.get(f"/api/certificates/{cert_id}/download", headers=auth_headers(other_inst_token)).status_code == 403
    assert client.get(f"/api/certificates/{cert_id}/download", headers=auth_headers(other_stu_token)).status_code == 403

    # Controlled replacement creates v2 without overwriting v1
    rep_cert = client.post(
        f"/api/certificates/{cert_id}/replace",
        headers=auth_headers(inst_token),
        json={"replacement_reason": "Corrected honors annotation."},
    )
    assert rep_cert.status_code == 201
    assert rep_cert.json()["version"] == 2
    assert rep_cert.json()["replaced_certificate_id"] == cert_id

    # Suspended institution cannot generate new certificates
    client.post(
        f"/api/admin/institutions/{inst_id}/suspend",
        headers=auth_headers(admin_token),
        json={"reason": "Compliance review."},
    )
    assert (
        client.post(
            "/api/certificates",
            headers=auth_headers(inst_token),
            json={
                "student_id": stu_id,
                "certificate_type": "INTERNSHIP",
                "certificate_title": "Internship Certificate",
                "degree_or_course": "Summer Internship",
                "department": "CSE",
                "graduation_year": 2026,
                "issue_date": "2026-07-01",
                "signatory_name": "Prof. K. Rao",
                "signatory_designation": "Registrar",
            },
        ).status_code
        == 403
    )

    # Notifications & Audit logs created
    stu_notifs = client.get("/api/notifications", headers=auth_headers(stu_token)).json()
    notif_types = {n["notification_type"] for n in stu_notifs["items"]}
    assert "STUDENT_ACCOUNT_LINKED" in notif_types
    assert "CERTIFICATE_GENERATED" in notif_types
    assert "CERTIFICATE_REPLACED" in notif_types

    actions = {a.action for a in db_session.scalars(select(AuditLog))}
    assert "CERTIFICATE_GENERATED" in actions
    assert "CERTIFICATE_HASH_GENERATED" in actions
    assert "CERTIFICATE_PDF_DOWNLOADED" in actions
    assert "UNAUTHORIZED_CERTIFICATE_ACCESS_ATTEMPT" in actions


def test_concurrent_certificate_generation_duplicate_protection(client, super_admin_user):
    admin_token = login_and_get_token(client, super_admin_user.email, "AdminPass123")
    _, inst_token = _register_and_approve_inst(
        client, admin_token, "CONC1", "rep@conc1.edu", "REG-CONC1", "Concurrent Fictional Univ"
    )
    s_resp = client.post(
        "/api/students",
        headers=auth_headers(inst_token),
        json={
            "registration_number": "CONC-001",
            "full_name": "Concurrent Student",
            "email": "conc@example.edu",
            "department": "CSE",
            "program": "B.Tech CSE",
            "graduation_year": 2026,
        },
    )
    stu_id = s_resp.json()["id"]

    # Temporarily restore default get_db backed by isolated sessions per concurrent request
    prev_override = app.dependency_overrides.get(get_db)

    def thread_safe_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = thread_safe_get_db
    try:
        payload = {
            "student_id": stu_id,
            "certificate_type": "DEGREE",
            "certificate_title": "Bachelor of Technology",
            "degree_or_course": "B.Tech CSE",
            "department": "CSE",
            "graduation_year": 2026,
            "issue_date": "2026-06-15",
            "signatory_name": "Registrar",
            "signatory_designation": "Registrar",
            "finalize_immediately": True,
        }

        def send_req():
            with TestClient(app) as tc:
                return tc.post("/api/certificates", headers=auth_headers(inst_token), json=payload).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses = list(pool.map(lambda _: send_req(), range(2)))

        assert sorted(statuses) == [201, 409]
    finally:
        if prev_override:
            app.dependency_overrides[get_db] = prev_override
