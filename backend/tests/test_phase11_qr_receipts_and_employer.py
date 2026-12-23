import base64
import io
import re
import zlib
from pathlib import Path

import pytest
from eth_account import Account
from eth_account.messages import encode_defunct
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import select
from web3 import Web3

from app.core.config import settings
from app.models.blockchain import VerificationHistory, VerificationReceipt
from app.services.blockchain_client import get_contract, get_web3_client, load_deployment_config
from tests.conftest import auth_headers, login_and_get_token

Account.enable_unaudited_hdwallet_features()
DEV_MNEMONIC = "test test test test test test test test test test test junk"
DEV_ADMIN_ACCT = Account.from_mnemonic(DEV_MNEMONIC, account_path="m/44'/60'/0'/0/0")
DEV_INST_ACCT = Account.from_mnemonic(DEV_MNEMONIC, account_path="m/44'/60'/0'/0/4")

LEGACY_SAMPLE_PDF = (
    b"%PDF-1.4\n1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
    b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n"
    b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] >> endobj\n"
    b"%%Phase11LegacyOriginalPDF\n%%EOF\n"
)


@pytest.fixture(autouse=True)
def anvil_snapshot_isolation(monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_SIGNER_PRIVATE_KEY", DEV_ADMIN_ACCT.key.hex())
    w3 = get_web3_client()
    assert w3.is_connected(), "Local Anvil RPC must be reachable for Phase 11 tests"
    snap = w3.provider.make_request("evm_snapshot", [])
    snap_id = snap["result"]
    try:
        yield w3
    finally:
        w3.provider.make_request("evm_revert", [snap_id])


def _extract_pdf_text(pdf_bytes: bytes) -> str:
    chunks: list[str] = []
    for raw_stream in re.findall(rb"stream[\r\n]+(.*?)endstream", pdf_bytes, re.S):
        candidate = raw_stream.strip(b"\r\n")
        for transform in (
            lambda b: zlib.decompress(base64.a85decode(b, adobe=b.endswith(b"~>"))),
            lambda b: zlib.decompress(b),
            lambda b: b,
        ):
            try:
                chunks.append(transform(candidate).decode("latin-1", errors="ignore"))
                break
            except Exception:
                continue
    return "\n".join(chunks)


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


def _setup_authorized_inst(
    client: TestClient,
    admin_token: str,
    acct,
    code: str,
    email: str,
    reg_no: str,
    name: str,
) -> tuple[str, str]:
    reg = client.post(
        "/api/auth/register-institution",
        json={
            "institution_name": name,
            "institution_code": code,
            "registration_number": reg_no,
            "institution_type": "University",
            "country": "India",
            "official_domain": f"{code.lower()}.edu",
            "rep_full_name": f"Registrar {code}",
            "rep_designation": "Registrar",
            "rep_email": email,
            "rep_phone": "+91 9876500011",
            "password": "Password123!",
            "accreditation_disclaimer_accepted": True,
        },
    )
    assert reg.status_code == 201, reg.text
    inst_token = reg.json()["access_token"]
    inst_id = client.get("/api/institutions/me", headers=auth_headers(inst_token)).json()["id"]

    assert (
        client.post(
            f"/api/admin/institutions/{inst_id}/approve",
            headers=auth_headers(admin_token),
            json={"reason": "Approved for Phase 11 tests"},
        ).status_code
        == 200
    )

    ch = client.post(
        "/api/blockchain/wallet/challenge",
        headers=auth_headers(inst_token),
        json={"wallet_address": acct.address},
    )
    assert ch.status_code == 200, ch.text
    vr = client.post(
        "/api/blockchain/wallet/verify",
        headers=auth_headers(inst_token),
        json={
            "challenge_id": ch.json()["challenge_id"],
            "signature": _sign_text(acct, ch.json()["challenge_message"]),
        },
    )
    assert vr.status_code == 200, vr.text

    auth_tx = client.post(
        f"/api/blockchain/admin/institutions/{inst_id}/authorize",
        headers=auth_headers(admin_token),
        json={"reason": "On-chain issuer authorization"},
    )
    assert auth_tx.status_code == 200, auth_tx.text
    assert auth_tx.json()["status"] == "CONFIRMED"
    return inst_id, inst_token


def _create_and_register_native_cert(
    client: TestClient,
    w3: Web3,
    inst_token: str,
    acct,
    *,
    reg_no: str = "P11-2026-001",
    full_name: str = "Ananya Deshmukh",
    stu_email: str = "ananya.p11@example.edu",
) -> tuple[dict, bytes]:
    s = client.post(
        "/api/students",
        headers=auth_headers(inst_token),
        json={
            "registration_number": reg_no,
            "full_name": full_name,
            "email": stu_email,
            "department": "Computer Science",
            "program": "B.Tech CSE",
            "graduation_year": 2026,
        },
    )
    assert s.status_code == 201, s.text
    stu_id = s.json()["id"]

    c = client.post(
        "/api/certificates",
        headers=auth_headers(inst_token),
        json={
            "student_id": stu_id,
            "certificate_type": "DEGREE",
            "certificate_title": "Bachelor of Technology",
            "degree_or_course": "B.Tech Computer Science and Engineering",
            "department": "Computer Science",
            "graduation_year": 2026,
            "issue_date": "2026-06-25",
            "signatory_name": "Prof. K. Iyer",
            "signatory_designation": "Registrar",
            "finalize_immediately": True,
        },
    )
    assert c.status_code == 201, c.text
    cert = c.json()

    pdf_resp = client.get(f"/api/certificates/{cert['id']}/download", headers=auth_headers(inst_token))
    assert pdf_resp.status_code == 200

    prep = client.post(f"/api/blockchain/certificates/{cert['id']}/prepare", headers=auth_headers(inst_token))
    assert prep.status_code == 200, prep.text
    p = prep.json()
    cfg = load_deployment_config()
    contract = get_contract(w3, cfg)
    tx_hash = _send_contract_tx(
        w3,
        acct,
        contract.functions.registerCertificate(
            bytes.fromhex(p["on_chain_certificate_id"][2:]),
            bytes.fromhex(p["document_hash_bytes32"][2:]),
        ),
    )
    sub = client.post(
        f"/api/blockchain/certificates/{cert['id']}/submit-tx",
        headers=auth_headers(inst_token),
        json={"tx_hash": tx_hash, "sender_wallet": acct.address},
    )
    assert sub.status_code == 200, sub.text
    assert sub.json()["status"] == "CONFIRMED"
    return cert, pdf_resp.content


def _register_user(client: TestClient, email: str, full_name: str, role: str) -> str:
    reg = client.post(
        "/api/auth/register",
        json={"full_name": full_name, "email": email, "password": "Password123!", "role": role},
    )
    assert reg.status_code == 201, reg.text
    return login_and_get_token(client, email, "Password123!")


def test_qr_lookup_pdf_integrity_bad_input_and_blockchain_outage(
    anvil_snapshot_isolation, client: TestClient, super_admin_user, monkeypatch
):
    admin_token = login_and_get_token(client, super_admin_user.email, "AdminPass123")
    _, inst_token = _setup_authorized_inst(
        client,
        admin_token,
        DEV_INST_ACCT,
        "P11A",
        "rep@p11a.edu",
        "REG-P11A",
        "Aurora Horizon University",
    )
    cert, pdf_bytes = _create_and_register_native_cert(client, anvil_snapshot_isolation, inst_token, DEV_INST_ACCT)
    cert_code = cert["certificate_code"]

    # 1. QR scan lookup confirms blockchain registration but does NOT claim PDF integrity verified
    qr_res = client.get(f"/api/verifications/public/{cert_code}?method=QR_SCAN")
    assert qr_res.status_code == 200, qr_res.text
    qdata = qr_res.json()
    assert qdata["verification_status"] == "BLOCKCHAIN_REGISTRATION_CONFIRMED"
    assert qdata["pdf_checked"] is False
    assert qdata["document_integrity_status"] == "NOT_CHECKED"
    assert qdata["blockchain_registration_status"] == "CONFIRMED"
    assert qdata["institutional_verification_status"] == "APPROVED"
    assert qdata["registered_hash_sha256"] == cert["document_hash_sha256"]
    assert qdata["receipt_attestation_token"]
    assert "Ananya Deshmukh" not in (qdata["masked_student_name"] or "")
    assert [s["key"] for s in qdata["verification_steps"]] == [
        "record_lookup",
        "institution_validation",
        "blockchain_verification",
        "final_result",
    ]
    assert qdata["verification_steps"][2]["status"] == "COMPLETED"

    # 2. Exact PDF upload achieves full DOCUMENT_INTEGRITY_VERIFIED
    pdf_res = client.post(
        "/api/verifications/public/verify-pdf",
        files={"file": ("cert.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
        data={"certificate_code": cert_code},
    )
    assert pdf_res.status_code == 200, pdf_res.text
    pdata = pdf_res.json()
    assert pdata["verification_status"] == "DOCUMENT_INTEGRITY_VERIFIED"
    assert pdata["pdf_checked"] is True
    assert pdata["document_integrity_status"] == "VERIFIED"
    assert pdata["uploaded_pdf_sha256"] == cert["document_hash_sha256"]
    assert [s["key"] for s in pdata["verification_steps"]] == [
        "record_lookup",
        "institution_validation",
        "blockchain_verification",
        "document_integrity",
        "final_result",
    ]
    assert pdata["verification_steps"][3]["status"] == "COMPLETED"

    # 3. 1-byte modified PDF reports DOCUMENT_HASH_MISMATCH
    tampered = pdf_bytes[:-2] + b"X\n"
    tamp_res = client.post(
        "/api/verifications/public/verify-pdf",
        files={"file": ("tampered.pdf", io.BytesIO(tampered), "application/pdf")},
        data={"certificate_code": cert_code},
    )
    assert tamp_res.status_code == 200
    assert tamp_res.json()["verification_status"] == "DOCUMENT_HASH_MISMATCH"
    assert tamp_res.json()["document_integrity_status"] == "MISMATCH"

    # 4. Unsafe / XSS / unknown certificate code rejected cleanly or NOT_FOUND without reflection
    bad_lookup = client.get("/api/verifications/public/INVALID<SCRIPT>")
    assert bad_lookup.status_code in (200, 400)
    assert "<SCRIPT>" not in bad_lookup.text
    if bad_lookup.status_code == 200:
        assert bad_lookup.json()["verification_status"] == "CERTIFICATE_NOT_FOUND"

    # 5. Blockchain outage NEVER returns verified
    monkeypatch.setattr(settings, "WEB3_PROVIDER_URI", "http://127.0.0.1:19999")
    outage_res = client.get(f"/api/verifications/public/{cert_code}?method=QR_SCAN")
    assert outage_res.status_code == 200
    odata = outage_res.json()
    assert odata["verification_status"] == "BLOCKCHAIN_TEMPORARILY_UNAVAILABLE"
    assert odata["blockchain_registration_status"] in ("UNAVAILABLE", "UNKNOWN")
    assert odata["verification_steps"][2]["status"] == "FAILED"


def test_legacy_qr_verification_unmodified_pdf_and_malware_enforcement(
    anvil_snapshot_isolation, client: TestClient, super_admin_user, monkeypatch
):
    admin_token = login_and_get_token(client, super_admin_user.email, "AdminPass123")
    inst_id, inst_token = _setup_authorized_inst(
        client,
        admin_token,
        DEV_INST_ACCT,
        "P11L",
        "rep@p11leg.edu",
        "REG-P11L",
        "Heritage Legacy University",
    )
    stu_token = _register_user(client, "legacy.stu@p11.edu", "Siddharth Menon", "STUDENT")

    sub = client.post(
        "/api/legacy/requests",
        data={
            "target_institution_id": inst_id,
            "claimed_student_name": "Siddharth Menon",
            "claimed_registration_number": "2019CSE088",
            "claimed_institution_name": "Heritage Legacy University",
            "certificate_type": "DEGREE",
            "claimed_degree_or_course": "B.Tech Computer Science",
            "claimed_department": "Computer Science",
            "claimed_graduation_year": "2019",
            "original_certificate_number": "HLU-2019-088",
        },
        files=[("certificate_pdf", ("legacy.pdf", io.BytesIO(LEGACY_SAMPLE_PDF), "application/pdf"))],
        headers=auth_headers(stu_token),
    )
    assert sub.status_code == 201, sub.text
    req_id = sub.json()["id"]
    req_code = sub.json()["request_code"]

    # Unverified legacy request never appears as verified
    pend_lookup = client.get(f"/api/verifications/public/{req_code}?method=QR_IMAGE")
    assert pend_lookup.status_code == 200
    assert pend_lookup.json()["verification_status"] == "LEGACY_VERIFICATION_PENDING"
    assert pend_lookup.json()["credential_origin"] == "LEGACY_INSTITUTION_VERIFIED"
    assert pend_lookup.json()["origin_label"] == "Legacy Certificate"

    # Institution approves & registers original unmodified legacy PDF hash on Anvil
    assert client.post(f"/api/legacy/institution/requests/{req_id}/review", headers=auth_headers(inst_token)).status_code == 200
    assert (
        client.post(
            f"/api/legacy/institution/requests/{req_id}/approve",
            json={"remarks": "Matched alumni ledger."},
            headers=auth_headers(inst_token),
        ).status_code
        == 200
    )
    prep = client.post(f"/api/legacy/institution/requests/{req_id}/blockchain/prepare", headers=auth_headers(inst_token))
    assert prep.status_code == 200, prep.text
    p = prep.json()
    contract = get_contract(anvil_snapshot_isolation, load_deployment_config())
    tx_hash = _send_contract_tx(
        anvil_snapshot_isolation,
        DEV_INST_ACCT,
        contract.functions.registerCertificate(
            bytes.fromhex(p["on_chain_certificate_id"][2:]),
            bytes.fromhex(p["document_hash_bytes32"][2:]),
        ),
    )
    sub_tx = client.post(
        f"/api/legacy/institution/requests/{req_id}/blockchain/submit-tx",
        json={"tx_hash": tx_hash, "sender_wallet": DEV_INST_ACCT.address},
        headers=auth_headers(inst_token),
    )
    assert sub_tx.status_code == 200 and sub_tx.json()["status"] == "CONFIRMED"

    # QR scan confirms on-chain legacy registration with masked PII
    qr_leg = client.get(f"/api/verifications/public/{req_code}?method=QR_SCAN")
    assert qr_leg.status_code == 200
    assert qr_leg.json()["verification_status"] == "BLOCKCHAIN_REGISTRATION_CONFIRMED"
    assert qr_leg.json()["credential_origin"] == "LEGACY_INSTITUTION_VERIFIED"
    assert qr_leg.json()["institution_verified"] is True
    assert "Siddharth Menon" not in (qr_leg.json()["masked_student_name"] or "")

    # Unmodified legacy PDF passes exact integrity check
    leg_pdf = client.post(
        "/api/verifications/public/verify-pdf",
        files={"file": ("legacy.pdf", io.BytesIO(LEGACY_SAMPLE_PDF), "application/pdf")},
    )
    assert leg_pdf.status_code == 200
    assert leg_pdf.json()["verification_status"] == "DOCUMENT_INTEGRITY_VERIFIED"
    assert leg_pdf.json()["credential_origin"] == "LEGACY_INSTITUTION_VERIFIED"
    assert leg_pdf.json()["origin_label"] == "Legacy Certificate"

    # Infected PDF upload blocked cleanly when malware scanner detects threat
    def _fake_infected(*args, **kwargs):
        raise HTTPException(status_code=400, detail="File rejected by malware scanner.")

    monkeypatch.setattr("app.services.public_verify_service.scan_and_enforce_upload", _fake_infected)
    infected = client.post(
        "/api/verifications/public/verify-pdf",
        files={"file": ("evil.pdf", io.BytesIO(LEGACY_SAMPLE_PDF), "application/pdf")},
    )
    assert infected.status_code == 400


def test_receipt_generation_pdf_tamper_detection_and_revocation_preservation(
    anvil_snapshot_isolation, client: TestClient, db_session, super_admin_user
):
    admin_token = login_and_get_token(client, super_admin_user.email, "AdminPass123")
    _, inst_token = _setup_authorized_inst(
        client,
        admin_token,
        DEV_INST_ACCT,
        "P11R",
        "rep@p11r.edu",
        "REG-P11R",
        "Solstice Technical University",
    )
    cert, pdf_bytes = _create_and_register_native_cert(
        client,
        anvil_snapshot_isolation,
        inst_token,
        DEV_INST_ACCT,
        reg_no="P11-RCP-01",
        full_name="Kabir Venkatesh",
        stu_email="kabir.p11@example.edu",
    )
    cert_code = cert["certificate_code"]

    # Record file count in storage before public verification & receipt PDF generation (no public uploaded PDF should be persisted)
    storage_root = Path(settings.STORAGE_BASE_DIR)
    before_files = {str(p) for p in storage_root.rglob("*")} if storage_root.exists() else set()

    # 1. Verify PDF then issue receipt using signed attestation token AND verify direct /receipts/pdf
    pdf_check = client.post(
        "/api/verifications/public/verify-pdf",
        files={"file": ("kabir.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
        data={"certificate_code": cert_code},
    )
    assert pdf_check.status_code == 200
    att_token = pdf_check.json()["receipt_attestation_token"]

    rcp_resp = client.post(
        "/api/verifications/public/receipts",
        json={
            "certificate_code": cert_code,
            "verification_method": "PDF_UPLOAD",
            "attestation_token": att_token,
            # Attempted spoofed client payload fields must be ignored cleanly
            "verification_status": "CERTIFICATE_REVOKED",
            "masked_student_name": "Attacker Spoof",
        },
    )
    assert rcp_resp.status_code == 201, rcp_resp.text
    rcp = rcp_resp.json()
    assert rcp["receipt_code"].startswith("RCP-")
    assert rcp["verification_status"] == "DOCUMENT_INTEGRITY_VERIFIED"
    assert rcp["document_integrity_checked"] is True
    assert rcp["masked_student_name"] != "Attacker Spoof"
    assert "Kabir Venkatesh" not in (rcp["masked_student_name"] or "")
    assert rcp["tx_hash"] and rcp["block_number"] is not None

    direct_pdf_rcp = client.post(
        "/api/verifications/public/receipts/pdf",
        files={"file": ("kabir.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
        data={"certificate_code": cert_code},
    )
    assert direct_pdf_rcp.status_code == 201
    assert direct_pdf_rcp.json()["verification_status"] == "DOCUMENT_INTEGRITY_VERIFIED"

    after_files = {str(p) for p in storage_root.rglob("*")} if storage_root.exists() else set()
    assert after_files == before_files, "Public PDF checks and receipts must not write temporary PDFs into storage"

    # 2. Download Receipt PDF and verify actual ReportLab PDF text contents & download_count increment
    dl = client.get(f"/api/verifications/public/receipts/{rcp['receipt_code']}/pdf")
    assert dl.status_code == 200
    assert dl.content.startswith(b"%PDF-")
    assert f"CertiChain_Receipt_{rcp['receipt_code']}.pdf" in dl.headers.get("content-disposition", "")
    pdf_text = _extract_pdf_text(dl.content)
    assert "CertiChain Verification Receipt" in pdf_text
    assert rcp["receipt_code"] in pdf_text
    assert cert_code in pdf_text
    assert "Kabir Venkatesh" not in pdf_text
    assert "DEVELOPMENT NETWORK RECEIPT" in pdf_text
    assert "UTC" in pdf_text

    # 3. Validate authentic receipt
    val_ok = client.get(f"/api/verifications/public/receipts/{rcp['receipt_code']}")
    assert val_ok.status_code == 200
    vdata = val_ok.json()
    assert vdata["authenticity_valid"] is True
    assert vdata["integrity_status"] == "AUTHENTIC"
    assert vdata["download_count"] == 1
    assert vdata["status_changed_since_receipt"] is False

    # 4. Tamper directly with receipt DB record -> HMAC detects modification immediately
    row = db_session.scalar(select(VerificationReceipt).where(VerificationReceipt.receipt_code == rcp["receipt_code"]))
    assert row is not None
    orig_status = row.verification_status
    row.verification_status = "BLOCKCHAIN_REGISTRATION_PENDING"
    db_session.commit()

    val_tampered = client.get(f"/api/verifications/public/receipts/{rcp['receipt_code']}")
    assert val_tampered.status_code == 200
    tdata = val_tampered.json()
    assert tdata["authenticity_valid"] is False
    assert tdata["integrity_status"] == "MODIFIED_OR_INVALID"

    # Restore original snapshot & test post-revocation preservation vs live status comparison
    row.verification_status = orig_status
    db_session.commit()

    contract = get_contract(anvil_snapshot_isolation, load_deployment_config())
    _send_contract_tx(
        anvil_snapshot_isolation,
        DEV_ADMIN_ACCT,
        contract.functions.emergencyRevokeCertificate(Web3.keccak(text=cert_code), 5),
    )

    val_after_rev = client.get(f"/api/verifications/public/receipts/{rcp['receipt_code']}")
    assert val_after_rev.status_code == 200
    rdata = val_after_rev.json()
    assert rdata["authenticity_valid"] is True
    assert rdata["historical_status"] == "DOCUMENT_INTEGRITY_VERIFIED"
    assert rdata["current_certificate_status"] == "CERTIFICATE_REVOKED"
    assert rdata["status_changed_since_receipt"] is True

    # Unknown receipt code returns 404
    assert client.get("/api/verifications/public/receipts/RCP-9999-NOTFOUND").status_code == 404


def test_employer_isolation_search_filters_and_receipt_history(
    anvil_snapshot_isolation, client: TestClient, db_session, super_admin_user
):
    admin_token = login_and_get_token(client, super_admin_user.email, "AdminPass123")
    _, inst_token = _setup_authorized_inst(
        client,
        admin_token,
        DEV_INST_ACCT,
        "P11E",
        "rep@p11e.edu",
        "REG-P11E",
        "Vanguard Engineering Inst",
    )
    cert, _ = _create_and_register_native_cert(
        client,
        anvil_snapshot_isolation,
        inst_token,
        DEV_INST_ACCT,
        reg_no="P11-EMP-01",
        full_name="Meera Krishnan",
        stu_email="meera.p11@example.edu",
    )
    cert_code = cert["certificate_code"]

    emp_a_token = _register_user(client, "hr.a@company.com", "Employer Alpha", "EMPLOYER")
    emp_b_token = _register_user(client, "hr.b@company.com", "Employer Beta", "EMPLOYER")
    stu_token = _register_user(client, "stu.roletest@example.edu", "Role Test Student", "STUDENT")

    # Employer A performs QR_SCAN verification and generates a signed receipt
    qr_check = client.get(
        f"/api/verifications/public/{cert_code}?method=QR_SCAN",
        headers=auth_headers(emp_a_token),
    )
    assert qr_check.status_code == 200
    rcp_a = client.post(
        "/api/verifications/public/receipts",
        headers=auth_headers(emp_a_token),
        json={
            "certificate_code": cert_code,
            "verification_method": "QR_SCAN",
            "attestation_token": qr_check.json()["receipt_attestation_token"],
        },
    )
    assert rcp_a.status_code == 201
    receipt_code_a = rcp_a.json()["receipt_code"]

    # Employer A also checks an unknown certificate via ID_LOOKUP
    assert client.get("/api/verifications/public/CC-MISSING-999?method=ID_LOOKUP", headers=auth_headers(emp_a_token)).status_code == 200

    # Employer A filters work cleanly
    hist_all = client.get("/api/verifications/employer/history", headers=auth_headers(emp_a_token)).json()
    assert len(hist_all) == 2
    hist_qr = client.get("/api/verifications/employer/history?method=QR_SCAN", headers=auth_headers(emp_a_token)).json()
    assert len(hist_qr) == 1
    assert hist_qr[0]["receipt_code"] == receipt_code_a
    hist_q = client.get("/api/verifications/employer/history?q=Vanguard", headers=auth_headers(emp_a_token)).json()
    assert len(hist_q) == 1
    hist_missing = client.get(
        "/api/verifications/employer/history?status_filter=CERTIFICATE_NOT_FOUND",
        headers=auth_headers(emp_a_token),
    ).json()
    assert len(hist_missing) == 1

    # Employer A can list its receipts
    my_rcps = client.get(f"/api/verifications/receipts/my?q={receipt_code_a}", headers=auth_headers(emp_a_token)).json()
    assert len(my_rcps) == 1
    assert my_rcps[0]["receipt_code"] == receipt_code_a

    # Employer B cannot see Employer A's verification history or receipts
    assert client.get("/api/verifications/employer/history", headers=auth_headers(emp_b_token)).json() == []
    assert client.get("/api/verifications/receipts/my", headers=auth_headers(emp_b_token)).json() == []

    # Student role cannot access employer history
    assert client.get("/api/verifications/employer/history", headers=auth_headers(stu_token)).status_code == 403

    # History row has linked receipt code in DB
    hist_row = db_session.scalar(select(VerificationHistory).where(VerificationHistory.receipt_code == receipt_code_a))
    assert hist_row is not None
