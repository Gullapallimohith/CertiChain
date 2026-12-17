from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import uuid
import pytest
from eth_account import Account
from eth_account.messages import encode_defunct
from fastapi.testclient import TestClient
from sqlalchemy import select
from web3 import Web3

from app.core.config import settings
from app.database.session import get_db
from app.main import app
from app.models.audit_log import AuditLog
from app.models.blockchain import BlockchainTransaction
from app.models.certificate import Certificate
from app.models.enums import (
    BlockchainTransactionStatus,
    BlockchainTransactionType,
    CertificateStatus,
    CredentialOrigin,
    InstitutionStatus,
    VerificationRequestStatus,
)
from app.models.institution import Institution
from app.models.verification_request import CertificateVerificationRequest, LegacyVerificationAuditLog
from app.services.blockchain_client import get_contract, get_web3_client, load_deployment_config
from app.services.blockchain_tx_service import _handle_tx_failure_notifications
from tests.conftest import TestingSessionLocal, auth_headers, login_and_get_token

Account.enable_unaudited_hdwallet_features()
DEV_MNEMONIC = "test test test test test test test test test test test junk"
DEV_ADMIN_ACCT = Account.from_mnemonic(DEV_MNEMONIC, account_path="m/44'/60'/0'/0/0")
DEV_INST1_ACCT = Account.from_mnemonic(DEV_MNEMONIC, account_path="m/44'/60'/0'/0/1")
DEV_INST2_ACCT = Account.from_mnemonic(DEV_MNEMONIC, account_path="m/44'/60'/0'/0/2")

SAMPLE_PDF_BYTES = (
    b"%PDF-1.4\n1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
    b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n"
    b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] >> endobj\n"
    b"%%LegacyOriginalAcademicCredential\n%%EOF\n"
)


@pytest.fixture(autouse=True)
def anvil_snapshot_isolation(monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_SIGNER_PRIVATE_KEY", DEV_ADMIN_ACCT.key.hex())
    w3 = get_web3_client()
    assert w3.is_connected(), "Local Anvil node must be reachable for Phase 8 tests"
    snap = w3.provider.make_request("evm_snapshot", [])
    snap_id = snap["result"]
    try:
        yield w3
    finally:
        w3.provider.make_request("evm_revert", [snap_id])


def _sign_text(acct, message: str) -> str:
    signed = Account.sign_message(encode_defunct(text=message), private_key=acct.key)
    hx = signed.signature.hex()
    return hx if hx.startswith("0x") else f"0x{hx}"


def _send_contract_tx(w3: Web3, acct, fn, gas: int = 350000) -> str:
    sender = Web3.to_checksum_address(acct.address)
    tx = fn.build_transaction(
        {
            "from": sender,
            "nonce": w3.eth.get_transaction_count(sender, "pending"),
            "chainId": settings.CHAIN_ID,
            "gas": gas,
            "gasPrice": w3.eth.gas_price,
        }
    )
    signed = acct.sign_transaction(tx)
    raw = getattr(signed, "raw_transaction", None) or getattr(signed, "rawTransaction")
    h = w3.eth.send_raw_transaction(raw).hex()
    return h if h.startswith("0x") else f"0x{h}"


def _setup_approved_inst_with_wallet(client: TestClient, w3: Web3, admin_token: str, acct, code: str, email: str, reg_no: str, name: str):
    r = client.post(
        "/api/auth/register-institution",
        json={
            "institution_name": name,
            "institution_code": code,
            "registration_number": reg_no,
            "institution_type": "University",
            "country": "India",
            "official_domain": f"{code.lower()}.edu",
            "rep_full_name": f"Registrar {code}",
            "rep_designation": "Controller of Examinations",
            "rep_email": email,
            "rep_phone": "+91 9876500001",
            "password": "Password123!",
            "accreditation_disclaimer_accepted": True,
        },
    )
    assert r.status_code == 201, r.text
    inst_token = r.json()["access_token"]
    inst_id = client.get("/api/institutions/me", headers=auth_headers(inst_token)).json()["id"]

    appv = client.post(f"/api/admin/institutions/{inst_id}/approve", json={"reason": "Verified documentation"}, headers=auth_headers(admin_token))
    assert appv.status_code == 200, appv.text

    ch = client.post("/api/blockchain/wallet/challenge", json={"wallet_address": acct.address}, headers=auth_headers(inst_token))
    assert ch.status_code == 200, ch.text
    sig = _sign_text(acct, ch.json()["challenge_message"])
    vr = client.post(
        "/api/blockchain/wallet/verify",
        json={"challenge_id": ch.json()["challenge_id"], "signature": sig},
        headers=auth_headers(inst_token),
    )
    assert vr.status_code == 200, vr.text

    auth_tx = client.post(
        f"/api/blockchain/admin/institutions/{inst_id}/AUTHORIZE",
        json={"reason": "Approve on-chain issuer wallet"},
        headers=auth_headers(admin_token),
    )
    assert auth_tx.status_code == 200, auth_tx.text
    assert auth_tx.json()["status"] == "CONFIRMED"
    return inst_id, inst_token


def _register_student(client: TestClient, email: str, full_name: str) -> tuple[str, str]:
    r = client.post(
        "/api/auth/register",
        json={
            "email": email,
            "password": "Password123!",
            "full_name": full_name,
            "role": "STUDENT",
        },
    )
    assert r.status_code == 201, r.text
    token = login_and_get_token(client, email, "Password123!")
    me = client.get("/api/auth/me", headers=auth_headers(token))
    return me.json()["id"], token


def _submit_legacy(
    client: TestClient,
    token: str,
    inst_id: str,
    *,
    inst_name: str = "Legacy Engineering University",
    student_name: str = "Aarav Sharma",
    reg_no: str = "2018CSE042",
    orig_cert_no: str = "OLD-DEG-2018-042",
    pdf_bytes: bytes = SAMPLE_PDF_BYTES,
    filename: str = "original_degree_2018.pdf",
    with_supporting: bool = True,
):
    files = [("certificate_pdf", (filename, io.BytesIO(pdf_bytes), "application/pdf"))]
    if with_supporting:
        files.append(("supporting_files", ("transcript_copy.pdf", io.BytesIO(b"%PDF-1.4\nsupporting-transcript\n%%EOF\n"), "application/pdf")))
    return client.post(
        "/api/legacy/requests",
        data={
            "target_institution_id": inst_id,
            "claimed_student_name": student_name,
            "claimed_registration_number": reg_no,
            "claimed_institution_name": inst_name,
            "certificate_type": "DEGREE",
            "claimed_degree_or_course": "B.Tech Computer Science and Engineering",
            "claimed_department": "Computer Science",
            "claimed_graduation_year": "2018",
            "original_certificate_number": orig_cert_no,
            "claimed_issue_date": "2018-06-20",
        },
        files=files,
        headers=auth_headers(token),
    )


def test_legacy_submission_validation_duplicates_and_hash_preservation(client: TestClient, db_session, super_admin_user, anvil_snapshot_isolation):
    admin_token = login_and_get_token(client, super_admin_user.email, "AdminPass123")
    inst_id, inst_token = _setup_approved_inst_with_wallet(
        client, anvil_snapshot_isolation, admin_token, DEV_INST1_ACCT, "LEU1", "rep1@leu.edu", "REG-LEU-1", "Legacy Engineering University"
    )
    _, stu1_token = _register_student(client, "aarav.2018@example.com", "Aarav Sharma")
    _, stu2_token = _register_student(client, "priya.2018@example.com", "Priya Verma")

    # 1. Invalid PDF rejection (non-PDF magic bytes disguised with .pdf extension)
    bad = client.post(
        "/api/legacy/requests",
        data={
            "target_institution_id": inst_id,
            "claimed_student_name": "Aarav Sharma",
            "claimed_registration_number": "2018CSE042",
            "claimed_institution_name": "Legacy Engineering University",
            "certificate_type": "DEGREE",
            "claimed_degree_or_course": "B.Tech CSE",
            "claimed_department": "CSE",
            "claimed_graduation_year": "2018",
            "original_certificate_number": "OLD-BAD-1",
        },
        files={"certificate_pdf": ("fake.pdf", io.BytesIO(b"MZ_THIS_IS_NOT_A_PDF_FILE"), "application/pdf")},
        headers=auth_headers(stu1_token),
    )
    assert bad.status_code == 400

    # 2. Successful submission + exact SHA-256 preservation
    expected_sha = hashlib.sha256(SAMPLE_PDF_BYTES).hexdigest().lower()
    ok = _submit_legacy(client, stu1_token, inst_id)
    assert ok.status_code == 201, ok.text
    data = ok.json()
    req_id = data["id"]
    assert data["request_code"].startswith("LEG-2018-")
    assert data["status"] == "SUBMITTED"
    assert data["uploaded_pdf_hash_sha256"] == expected_sha
    assert len(data["documents"]) == 2
    assert len(data["audit_logs"]) == 1

    # Verify downloaded original PDF bytes are byte-for-byte identical
    dl = client.get(f"/api/legacy/requests/{req_id}/original-pdf?download=true", headers=auth_headers(stu1_token))
    assert dl.status_code == 200
    assert dl.content == SAMPLE_PDF_BYTES
    assert hashlib.sha256(dl.content).hexdigest().lower() == expected_sha

    # 3. Duplicate submission rejection (same PDF hash or original cert no at same institution)
    dup_num = _submit_legacy(
        client,
        stu1_token,
        inst_id,
        pdf_bytes=b"%PDF-1.4\ndifferent-scan-bytes\n%%EOF\n",
        orig_cert_no="OLD-DEG-2018-042",
    )
    assert dup_num.status_code == 409

    dup_hash = _submit_legacy(
        client,
        stu2_token,
        inst_id,
        pdf_bytes=SAMPLE_PDF_BYTES,
        orig_cert_no="OLD-DEG-2018-999",
    )
    assert dup_hash.status_code == 409


def test_legacy_cross_student_cross_institution_and_doc_isolation(client: TestClient, db_session, super_admin_user, anvil_snapshot_isolation):
    admin_token = login_and_get_token(client, super_admin_user.email, "AdminPass123")
    inst1_id, inst1_token = _setup_approved_inst_with_wallet(
        client, anvil_snapshot_isolation, admin_token, DEV_INST1_ACCT, "ISO1", "rep@iso1.edu", "REG-ISO-1", "Isolation Univ One"
    )
    inst2_id, inst2_token = _setup_approved_inst_with_wallet(
        client, anvil_snapshot_isolation, admin_token, DEV_INST2_ACCT, "ISO2", "rep@iso2.edu", "REG-ISO-2", "Isolation Univ Two"
    )
    _, stu1_token = _register_student(client, "stu1.iso@example.com", "Student One")
    _, stu2_token = _register_student(client, "stu2.iso@example.com", "Student Two")

    ok = _submit_legacy(client, stu1_token, inst1_id, orig_cert_no="ISO-OLD-100")
    assert ok.status_code == 201
    req_id = ok.json()["id"]
    doc_id = ok.json()["documents"][0]["id"]

    # Unauthenticated access rejected
    assert client.get(f"/api/legacy/requests/{req_id}").status_code == 401
    assert client.get(f"/api/legacy/requests/{req_id}/original-pdf").status_code == 401
    assert client.get(f"/api/legacy/requests/{req_id}/documents/{doc_id}").status_code == 401

    # Cross-student isolation
    assert client.get(f"/api/legacy/requests/{req_id}", headers=auth_headers(stu2_token)).status_code == 403
    assert client.get(f"/api/legacy/requests/{req_id}/original-pdf", headers=auth_headers(stu2_token)).status_code == 403
    assert client.get(f"/api/legacy/requests/{req_id}/documents/{doc_id}", headers=auth_headers(stu2_token)).status_code == 403
    assert (
        client.post(
            f"/api/legacy/requests/{req_id}/additional-info",
            data={"note": "Trying to hijack request"},
            headers=auth_headers(stu2_token),
        ).status_code
        == 403
    )

    # Cross-institution isolation
    assert client.get(f"/api/legacy/requests/{req_id}", headers=auth_headers(inst2_token)).status_code == 403
    assert client.get(f"/api/legacy/requests/{req_id}/original-pdf", headers=auth_headers(inst2_token)).status_code == 403
    assert client.get("/api/legacy/institution/requests", headers=auth_headers(inst2_token)).json()["total"] == 0
    assert client.post(f"/api/legacy/institution/requests/{req_id}/approve", headers=auth_headers(inst2_token)).status_code == 404

    # Super Admin CANNOT approve or reject directly (must use INSTITUTION role -> 403)
    assert client.post(f"/api/legacy/institution/requests/{req_id}/approve", headers=auth_headers(admin_token)).status_code == 403

    # Verify unauthorized attempts recorded in global audit log
    unauth_logs = list(
        db_session.scalars(
            select(AuditLog).where(
                AuditLog.action.in_(["UNAUTHORIZED_LEGACY_ACCESS_ATTEMPT", "UNAUTHORIZED_CROSS_INSTITUTION_LEGACY_ACCESS"])
            )
        )
    )
    assert len(unauth_logs) >= 4


def test_legacy_additional_info_rejection_and_invalid_transitions(client: TestClient, super_admin_user, anvil_snapshot_isolation):
    admin_token = login_and_get_token(client, super_admin_user.email, "AdminPass123")
    inst_id, inst_token = _setup_approved_inst_with_wallet(
        client, anvil_snapshot_isolation, admin_token, DEV_INST1_ACCT, "TRN1", "rep@trn1.edu", "REG-TRN-1", "Transition Univ"
    )
    _, stu_token = _register_student(client, "stu.trn@example.com", "Student Trn")

    sub = _submit_legacy(client, stu_token, inst_id, orig_cert_no="TRN-CERT-1")
    req_id = sub.json()["id"]

    # Request additional info (blank reason blocked)
    assert (
        client.post(
            f"/api/legacy/institution/requests/{req_id}/request-info",
            json={"reason": "no"},
            headers=auth_headers(inst_token),
        ).status_code
        == 422
    )

    ri = client.post(
        f"/api/legacy/institution/requests/{req_id}/request-info",
        json={"reason": "Please attach the back side seal scan of your consolidated marksheet."},
        headers=auth_headers(inst_token),
    )
    assert ri.status_code == 200
    assert ri.json()["status"] == "ADDITIONAL_INFORMATION_REQUIRED"

    # Student uploads additional document + note -> transitions back to UNDER_REVIEW
    add_res = client.post(
        f"/api/legacy/requests/{req_id}/additional-info",
        data={"note": "Attached consolidated marksheet back seal scan as requested."},
        files={"supporting_files": ("seal_scan.png", io.BytesIO(b"\x89PNG\r\n\x1a\nFakePngPayload"), "image/png")},
        headers=auth_headers(stu_token),
    )
    assert add_res.status_code == 200, add_res.text
    assert add_res.json()["status"] == "UNDER_REVIEW"
    assert len(add_res.json()["documents"]) == 3

    # Cannot prepare blockchain while still UNDER_REVIEW
    prep_early = client.post(f"/api/legacy/institution/requests/{req_id}/blockchain/prepare", headers=auth_headers(inst_token))
    assert prep_early.status_code == 409

    # Reject with mandatory reason -> then approve transition must fail (409)
    rej = client.post(
        f"/api/legacy/institution/requests/{req_id}/reject",
        json={"reason": "Registry serial number does not exist in 2018 convocation records."},
        headers=auth_headers(inst_token),
    )
    assert rej.status_code == 200
    assert rej.json()["status"] == "REJECTED"

    approve_after_rej = client.post(f"/api/legacy/institution/requests/{req_id}/approve", headers=auth_headers(inst_token))
    assert approve_after_rej.status_code == 400


def test_suspended_institution_restriction_and_concurrent_approval_protection(client: TestClient, db_session, super_admin_user, anvil_snapshot_isolation):
    admin_token = login_and_get_token(client, super_admin_user.email, "AdminPass123")
    inst_id, inst_token = _setup_approved_inst_with_wallet(
        client, anvil_snapshot_isolation, admin_token, DEV_INST1_ACCT, "CONC", "rep@conc.edu", "REG-CONC-1", "Concurrency Univ"
    )
    # Create matching student record for institutional comparison preview
    cr_stu = client.post(
        "/api/students",
        json={
            "registration_number": "2019ECE007",
            "full_name": "Neha Kulkarni",
            "email": "neha.2019@example.com",
            "department": "Electronics",
            "program": "B.Tech Electronics",
            "admission_year": 2015,
            "graduation_year": 2019,
            "academic_status": "GRADUATED",
        },
        headers=auth_headers(inst_token),
    )
    assert cr_stu.status_code == 201, cr_stu.text

    _, stu_token = _register_student(client, "neha.2019@example.com", "Neha Kulkarni")
    s1 = _submit_legacy(
        client,
        stu_token,
        inst_id,
        student_name="Neha Kulkarni",
        reg_no="2019ECE007",
        orig_cert_no="CONC-OLD-1",
        pdf_bytes=SAMPLE_PDF_BYTES,
    )
    assert s1.status_code == 201
    req1_id = s1.json()["id"]

    # Check institutional comparison preview on Institution view
    q_res = client.get("/api/legacy/institution/requests", headers=auth_headers(inst_token))
    assert q_res.status_code == 200
    comp = q_res.json()["items"][0]["institutional_comparison"]
    assert comp["student_record_found"] is True
    assert comp["name_matches"] is True

    # Concurrent approval test (only 1 succeeds with 200, second fails with 409)
    def _approve_once(_idx: int):
        def _ov_db():
            s = TestingSessionLocal()
            try:
                yield s
            finally:
                s.close()

        app.dependency_overrides[get_db] = _ov_db
        with TestClient(app) as tc:
            return tc.post(
                f"/api/legacy/institution/requests/{req1_id}/approve",
                json={"remarks": "Matched registrar ledger."},
                headers=auth_headers(inst_token),
            ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        codes = list(pool.map(_approve_once, [1, 2]))

    # Restore default override from client fixture cleanly
    def _restore_db():
        yield db_session

    app.dependency_overrides[get_db] = _restore_db
    assert sorted(codes) == [200, 400]

    # Submit second request, then suspend institution -> suspended institution CANNOT approve or register blockchain
    s2 = _submit_legacy(
        client,
        stu_token,
        inst_id,
        student_name="Neha Kulkarni",
        reg_no="2019ECE007",
        orig_cert_no="CONC-OLD-2",
        pdf_bytes=b"%PDF-1.4\nsecond-legacy-doc\n%%EOF\n",
    )
    assert s2.status_code == 201
    req2_id = s2.json()["id"]

    susp = client.post(
        f"/api/admin/institutions/{inst_id}/suspend",
        json={"reason": "Temporary governance audit"},
        headers=auth_headers(admin_token),
    )
    assert susp.status_code == 200

    # Suspended institution cannot approve req2 OR prepare blockchain for previously verified req1
    assert client.post(f"/api/legacy/institution/requests/{req2_id}/approve", headers=auth_headers(inst_token)).status_code == 403
    assert client.post(f"/api/legacy/institution/requests/{req1_id}/blockchain/prepare", headers=auth_headers(inst_token)).status_code == 403

    # Verify req1's previously verified status remains accessible for public verification despite suspension
    req1_code = s1.json()["request_code"]
    pub = client.get(f"/api/verifications/public/{req1_code}")
    assert pub.status_code == 200
    assert pub.json()["verification_status"] == "INSTITUTION_VERIFIED_PENDING_BLOCKCHAIN"
    assert pub.json()["origin_label"] == "Legacy Certificate"


def test_full_legacy_end_to_end_blockchain_public_verify_failure_recovery_and_admin_monitor(
    client: TestClient, db_session, super_admin_user, anvil_snapshot_isolation
):
    admin_token = login_and_get_token(client, super_admin_user.email, "AdminPass123")
    inst1_id, inst1_token = _setup_approved_inst_with_wallet(
        client, anvil_snapshot_isolation, admin_token, DEV_INST1_ACCT, "E2E1", "rep@e2e1.edu", "REG-E2E-1", "Heritage Tech University"
    )
    inst2_id, _ = _setup_approved_inst_with_wallet(
        client, anvil_snapshot_isolation, admin_token, DEV_INST2_ACCT, "E2E2", "rep@e2e2.edu", "REG-E2E-2", "Parallel College"
    )
    _, stu_token = _register_student(client, "vikram.2017@example.com", "Vikramaditya Rao")

    # Submit legacy PDF
    sub = _submit_legacy(
        client,
        stu_token,
        inst1_id,
        inst_name="Heritage Tech University",
        student_name="Vikramaditya Rao",
        reg_no="2017MECH101",
        orig_cert_no="HTU-2017-MECH-101",
        pdf_bytes=SAMPLE_PDF_BYTES,
    )
    assert sub.status_code == 201
    req_id = sub.json()["id"]
    req_code = sub.json()["request_code"]

    # Step A: Pending public verification check (never falsely verified!)
    pub_pending = client.get(f"/api/verifications/public/{req_code}?method=QR_URL")
    assert pub_pending.status_code == 200
    p_data = pub_pending.json()
    assert p_data["verification_status"] == "LEGACY_VERIFICATION_PENDING"
    assert p_data["origin_label"] == "Legacy Certificate"
    assert p_data["institution_verified"] is False
    assert p_data["on_chain_anchored"] is False
    assert "Vikramaditya Rao" not in (p_data["masked_student_name"] or "")
    assert "V***" in (p_data["masked_student_name"] or "")

    # Step B: Institution marks under review -> approves
    assert client.post(f"/api/legacy/institution/requests/{req_id}/review", headers=auth_headers(inst1_token)).status_code == 200
    appv = client.post(
        f"/api/legacy/institution/requests/{req_id}/approve",
        json={"remarks": "Verified against 2017 registrar ledger book #44."},
        headers=auth_headers(inst1_token),
    )
    assert appv.status_code == 200, appv.text
    appv_json = appv.json()
    assert appv_json["status"] == "INSTITUTION_VERIFIED"
    assert appv_json["has_verification_report"] is True
    assert appv_json["qr_available"] is True

    # Student can download BOTH the unmodified original PDF AND the separate verification report PDF + QR
    orig_dl = client.get(f"/api/legacy/requests/{req_id}/original-pdf?download=true", headers=auth_headers(stu_token))
    report_dl = client.get(f"/api/legacy/requests/{req_id}/report-pdf", headers=auth_headers(stu_token))
    qr_dl = client.get(f"/api/legacy/requests/{req_id}/qr", headers=auth_headers(stu_token))
    assert orig_dl.status_code == 200 and orig_dl.content == SAMPLE_PDF_BYTES
    assert report_dl.status_code == 200 and report_dl.content.startswith(b"%PDF-") and report_dl.content != SAMPLE_PDF_BYTES
    assert qr_dl.status_code == 200 and qr_dl.content.startswith(b"\x89PNG")

    # Public verification now shows INSTITUTION_VERIFIED_PENDING_BLOCKCHAIN
    pub_inst_only = client.get(f"/api/verifications/public/{req_code}")
    assert pub_inst_only.status_code == 200
    assert pub_inst_only.json()["verification_status"] == "INSTITUTION_VERIFIED_PENDING_BLOCKCHAIN"
    assert pub_inst_only.json()["institution_verified"] is True
    assert pub_inst_only.json()["on_chain_anchored"] is False

    # Step C: Simulate failed transaction recovery (BLOCKCHAIN_PENDING -> tx fail -> reverts to INSTITUTION_VERIFIED)
    req_row = db_session.get(CertificateVerificationRequest, uuid.UUID(req_id))
    req_row.status = VerificationRequestStatus.BLOCKCHAIN_PENDING
    fake_tx = BlockchainTransaction(
        tx_hash="0x" + "aa" * 32,
        transaction_type=BlockchainTransactionType.REGISTER_CERTIFICATE,
        certificate_id=req_row.resulting_certificate_id,
        institution_id=uuid.UUID(inst1_id),
        initiated_by_user_id=None,
        network_name="anvil",
        chain_id=31337,
        contract_address=load_deployment_config().contract_address,
        sender_wallet=DEV_INST1_ACCT.address,
        status=BlockchainTransactionStatus.FAILED,
        failure_reason="Simulated revert for recovery test",
    )
    db_session.add(fake_tx)
    db_session.commit()
    _handle_tx_failure_notifications(db_session, fake_tx)
    db_session.commit()
    db_session.refresh(req_row)
    assert req_row.status == VerificationRequestStatus.INSTITUTION_VERIFIED

    # Step D: Live Anvil blockchain registration of legacy credential using original PDF SHA-256
    prep = client.post(f"/api/legacy/institution/requests/{req_id}/blockchain/prepare", headers=auth_headers(inst1_token))
    assert prep.status_code == 200, prep.text
    prep_data = prep.json()

    cfg = load_deployment_config()
    contract = get_contract(anvil_snapshot_isolation, cfg)
    tx_hash = _send_contract_tx(
        anvil_snapshot_isolation,
        DEV_INST1_ACCT,
        contract.functions.registerCertificate(
            bytes.fromhex(prep_data["on_chain_certificate_id"][2:]),
            bytes.fromhex(prep_data["document_hash_bytes32"][2:]),
        ),
    )

    sub_tx = client.post(
        f"/api/legacy/institution/requests/{req_id}/blockchain/submit-tx",
        json={"tx_hash": tx_hash, "sender_wallet": DEV_INST1_ACCT.address},
        headers=auth_headers(inst1_token),
    )
    assert sub_tx.status_code == 200, sub_tx.text
    assert sub_tx.json()["status"] == "CONFIRMED"

    # Duplicate blockchain registration prevented!
    dup_prep = client.post(f"/api/legacy/institution/requests/{req_id}/blockchain/prepare", headers=auth_headers(inst1_token))
    assert dup_prep.status_code == 409

    # Updated legacy detail & refreshed report reflect BLOCKCHAIN_REGISTERED
    detail = client.get(f"/api/legacy/requests/{req_id}", headers=auth_headers(stu_token)).json()
    assert detail["status"] == "BLOCKCHAIN_REGISTERED"
    assert detail["blockchain_tx_hash"] == tx_hash
    assert len(detail["audit_logs"]) >= 4

    # Step E: Public QR lookup + Original PDF upload integrity + Tampered PDF detection
    pub_chain = client.get(f"/api/verifications/public/{req_code}?method=QR_URL")
    assert pub_chain.status_code == 200
    c_data = pub_chain.json()
    assert c_data["verification_status"] == "BLOCKCHAIN_REGISTRATION_CONFIRMED"
    assert c_data["origin_label"] == "Legacy Certificate"
    assert c_data["institution_verified"] is True
    assert c_data["on_chain_anchored"] is True
    assert c_data["tx_hash"] == tx_hash

    verify_orig = client.post(
        "/api/verifications/public/verify-pdf",
        data={"certificate_code": req_code},
        files={"file": ("original.pdf", io.BytesIO(SAMPLE_PDF_BYTES), "application/pdf")},
    )
    assert verify_orig.status_code == 200
    assert verify_orig.json()["verification_status"] == "DOCUMENT_INTEGRITY_VERIFIED"
    assert verify_orig.json()["pdf_checked"] is True

    tampered_bytes = SAMPLE_PDF_BYTES.replace(b"AcademicCredential", b"AcademicManipulatd")
    verify_tamp = client.post(
        "/api/verifications/public/verify-pdf",
        data={"certificate_code": req_code},
        files={"file": ("tampered.pdf", io.BytesIO(tampered_bytes), "application/pdf")},
    )
    assert verify_tamp.status_code == 200
    assert verify_tamp.json()["verification_status"] == "DOCUMENT_HASH_MISMATCH"
    assert verify_tamp.json()["pdf_checked"] is True

    # Step F: Cross-institution suspicious submission (same PDF hash at inst2 -> flagged suspicious_flag=True) + Super Admin monitor
    susp_sub = _submit_legacy(
        client,
        stu_token,
        inst2_id,
        inst_name="Parallel College",
        student_name="Vikramaditya Rao",
        reg_no="PAR-17-99",
        orig_cert_no="PAR-2017-99",
        pdf_bytes=SAMPLE_PDF_BYTES,
    )
    assert susp_sub.status_code == 201
    assert susp_sub.json()["suspicious_flag"] is True

    mon = client.get("/api/legacy/admin/monitor", headers=auth_headers(admin_token))
    assert mon.status_code == 200
    m = mon.json()
    assert m["total_submissions"] == 2
    assert m["blockchain_registered"] == 1
    assert m["failed_transactions"] == 1
    assert m["suspicious_count"] == 1
    assert len(m["institution_breakdown"]) == 2
    assert len(m["recent_audit_logs"]) >= 5
