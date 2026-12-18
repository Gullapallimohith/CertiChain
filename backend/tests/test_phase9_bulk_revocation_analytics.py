from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
import hashlib
import io
import uuid
import zipfile
import pytest
from eth_account import Account
from eth_account.messages import encode_defunct
from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import select
from web3 import Web3

from app.core.config import settings
from app.database.session import get_db
from app.main import app
from app.models.audit_log import AuditLog
from app.models.batch import CertificateIssuanceBatch, CertificateIssuanceBatchItem
from app.models.blockchain import BlockchainReconciliationRecord, BlockchainTransaction
from app.models.certificate import Certificate
from app.models.enums import (
    BatchItemStatus,
    BatchProcessingStatus,
    BlockchainTransactionStatus,
    BlockchainTransactionType,
    CertificateStatus,
    CredentialOrigin,
    NotificationType,
    RevocationReasonCode,
    RevocationRequestStatus,
    VerificationRequestStatus,
)
from app.models.institution import Institution
from app.models.notification import Notification
from app.models.revocation import CertificateRevocation
from app.models.verification_request import CertificateVerificationRequest
from app.services.blockchain_client import get_contract, get_web3_client, load_deployment_config
from app.services.blockchain_tx_service import _handle_tx_failure_notifications
from app.services.bulk_issuance_service import process_pending_batches, process_single_batch, recover_interrupted_batches
from app.services.reconciliation_service import run_blockchain_reconciliation
from tests.conftest import TestingSessionLocal, auth_headers, login_and_get_token

Account.enable_unaudited_hdwallet_features()
DEV_MNEMONIC = "test test test test test test test test test test test junk"
DEV_ADMIN_ACCT = Account.from_mnemonic(DEV_MNEMONIC, account_path="m/44'/60'/0'/0/0")
DEV_INST1_ACCT = Account.from_mnemonic(DEV_MNEMONIC, account_path="m/44'/60'/0'/0/1")
DEV_INST2_ACCT = Account.from_mnemonic(DEV_MNEMONIC, account_path="m/44'/60'/0'/0/2")


@pytest.fixture(autouse=True)
def anvil_snapshot_isolation(monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_SIGNER_PRIVATE_KEY", DEV_ADMIN_ACCT.key.hex())
    w3 = get_web3_client()
    assert w3.is_connected(), "Local Anvil RPC must be reachable for Phase 9 tests"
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


def _setup_approved_inst_with_wallet(client: TestClient, admin_token: str, acct, code: str, email: str, reg_no: str, name: str):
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

    appv = client.post(
        f"/api/admin/institutions/{inst_id}/approve",
        json={"reason": "Verified Phase 9 institution"},
        headers=auth_headers(admin_token),
    )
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
        json={"reason": "Authorize Phase 9 wallet"},
        headers=auth_headers(admin_token),
    )
    assert auth_tx.status_code == 200, auth_tx.text
    assert auth_tx.json()["status"] == "CONFIRMED"
    return inst_id, inst_token


def _create_linked_student(client: TestClient, inst_token: str, *, reg_no: str, full_name: str, email: str, dept: str = "Computer Science", program: str = "B.Tech CS", grad_year: int = 2026) -> tuple[str, str]:
    cr = client.post(
        "/api/students",
        json={
            "registration_number": reg_no,
            "full_name": full_name,
            "email": email,
            "department": dept,
            "program": program,
            "admission_year": grad_year - 4,
            "graduation_year": grad_year,
            "academic_status": "GRADUATED",
        },
        headers=auth_headers(inst_token),
    )
    assert cr.status_code == 201, cr.text
    stu_id = cr.json()["id"]

    reg = client.post(
        "/api/auth/register",
        json={"email": email, "password": "Password123!", "full_name": full_name, "role": "STUDENT"},
    )
    assert reg.status_code == 201, reg.text
    stu_token = login_and_get_token(client, email, "Password123!")

    inv = client.post(f"/api/students/{stu_id}/send-link-invite", headers=auth_headers(inst_token))
    assert inv.status_code == 200, inv.text
    lnk = client.post(
        "/api/students/verify-link",
        json={"token": inv.json()["verification_token"], "registration_number": reg_no},
        headers=auth_headers(stu_token),
    )
    assert lnk.status_code == 200, lnk.text
    return stu_id, stu_token


def test_bulk_spreadsheet_templates_validation_formula_injection_and_zip(client: TestClient, db_session, super_admin_user, anvil_snapshot_isolation):
    admin_token = login_and_get_token(client, super_admin_user.email, "AdminPass123")
    inst1_id, inst1_token = _setup_approved_inst_with_wallet(
        client, admin_token, DEV_INST1_ACCT, "BULK1", "rep@bulk1.edu", "REG-B1", "Bulk Univ One"
    )
    _, inst2_token = _setup_approved_inst_with_wallet(
        client, admin_token, DEV_INST2_ACCT, "BULK2", "rep@bulk2.edu", "REG-B2", "Bulk Univ Two"
    )

    s1_id, _ = _create_linked_student(client, inst1_token, reg_no="B1-001", full_name="Ananya Rao", email="ananya@b1.edu")
    s2_id, _ = _create_linked_student(client, inst1_token, reg_no="B1-002", full_name="Karthik Nair", email="karthik@b1.edu")

    # 1. Templates download
    t_xlsx = client.get("/api/batches/template/xlsx", headers=auth_headers(inst1_token))
    t_csv = client.get("/api/batches/template/csv", headers=auth_headers(inst1_token))
    assert t_xlsx.status_code == 200 and t_xlsx.content.startswith(b"PK\x03\x04")
    assert t_csv.status_code == 200 and b"registration_number" in t_csv.content

    # 2. Reject invalid file extension & formula injection & duplicate inside spreadsheet
    bad_ext = client.post(
        "/api/batches/spreadsheet-preview",
        files={"file": ("bad.txt", io.BytesIO(b"hello"), "text/plain")},
        headers=auth_headers(inst1_token),
    )
    assert bad_ext.status_code == 400

    wb = Workbook()
    ws = wb.active
    ws.append(["registration_number", "full_name", "department", "program", "certificate_type", "graduation_year", "issue_date"])
    ws.append(["B1-001", "=CMD|' /C calc'!A0", "CSE", "B.Tech CS", "DEGREE", 2026, "2026-06-15"])
    ws.append(["B1-002", "Karthik Nair", "CSE", "B.Tech CS", "DEGREE", 2026, "2026-06-15"])
    ws.append(["B1-002", "Karthik Nair", "CSE", "B.Tech CS", "DEGREE", 2026, "2026-06-15"])
    buf = io.BytesIO()
    wb.save(buf)

    prev = client.post(
        "/api/batches/spreadsheet-preview",
        files={"file": ("bulk.xlsx", io.BytesIO(buf.getvalue()), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        headers=auth_headers(inst1_token),
    )
    assert prev.status_code == 200, prev.text
    p_json = prev.json()
    assert p_json["invalid_rows"] == 2  # formula injection row 1 + duplicate row 3
    assert p_json["duplicate_rows"] == 1
    assert p_json["valid_rows"] == 1

    # Confirming spreadsheet with formula injection is rejected (400)
    bad_confirm = client.post(
        "/api/batches/from-spreadsheet",
        json={
            "source_type": "EXCEL",
            "original_filename": "bulk.xlsx",
            "config": {"certificate_type": "DEGREE", "template_id": "classic_university", "issue_date": "2026-06-15"},
            "rows": [
                {
                    "row_index": 1,
                    "registration_number": "B1-001",
                    "student_full_name": "=SUM(1,2)",
                    "department": "CSE",
                    "degree_or_course": "B.Tech CS",
                    "certificate_type": "DEGREE",
                    "graduation_year": 2026,
                    "issue_date": "2026-06-15",
                }
            ],
        },
        headers=auth_headers(inst1_token),
    )
    assert bad_confirm.status_code == 400

    # 3. Create & process Directory Bulk Batch + Sample Preview + Secure ZIP + Cross-Institution Isolation
    sample_pdf = client.post(
        "/api/batches/sample-preview",
        json={
            "student_name": "Ananya Rao",
            "registration_number": "B1-001",
            "config": {"certificate_type": "DEGREE", "template_id": "modern_academic", "issue_date": "2026-06-15"},
        },
        headers=auth_headers(inst1_token),
    )
    assert sample_pdf.status_code == 200 and sample_pdf.content.startswith(b"%PDF-")

    b_res = client.post(
        "/api/batches/from-directory",
        json={
            "student_ids": [s1_id, s2_id],
            "config": {
                "certificate_type": "DEGREE",
                "template_id": "modern_academic",
                "certificate_title": "Bachelor of Technology",
                "issue_date": "2026-06-15",
            },
            "queue_immediately": True,
        },
        headers=auth_headers(inst1_token),
    )
    assert b_res.status_code == 201, b_res.text
    batch_id = b_res.json()["id"]

    proc = client.post(f"/api/batches/{batch_id}/process-now", headers=auth_headers(inst1_token))
    assert proc.status_code == 200, proc.text
    pj = proc.json()
    assert pj["status"] == "COMPLETED"
    assert pj["successful_records"] == 2
    assert len({it["certificate_id"] for it in pj["items"]}) == 2

    # Secure ZIP archive contains both PDFs + batch_manifest.csv
    z_res = client.get(f"/api/batches/{batch_id}/zip", headers=auth_headers(inst1_token))
    assert z_res.status_code == 200
    zf = zipfile.ZipFile(io.BytesIO(z_res.content))
    names = zf.namelist()
    assert "batch_manifest.csv" in names
    assert len([n for n in names if n.endswith(".pdf")]) == 2

    # Cross-institution isolation rejected
    assert client.get(f"/api/batches/{batch_id}", headers=auth_headers(inst2_token)).status_code == 403
    assert client.get(f"/api/batches/{batch_id}/zip", headers=auth_headers(inst2_token)).status_code == 403


def test_bulk_partial_failure_retry_cancel_restart_recovery_and_concurrency(client: TestClient, db_session, super_admin_user, anvil_snapshot_isolation):
    admin_token = login_and_get_token(client, super_admin_user.email, "AdminPass123")
    inst_id, inst_token = _setup_approved_inst_with_wallet(
        client, admin_token, DEV_INST1_ACCT, "PREC1", "rep@prec1.edu", "REG-PR-1", "Partial Recovery Univ"
    )
    _create_linked_student(client, inst_token, reg_no="PR-001", full_name="Student One", email="s1@pr.edu")

    # 1. Partial failure (row 1 valid PR-001, row 2 missing PR-002)
    b_res = client.post(
        "/api/batches/from-spreadsheet",
        json={
            "source_type": "CSV",
            "original_filename": "partial.csv",
            "config": {"certificate_type": "DEGREE", "template_id": "classic_university", "issue_date": "2026-06-15"},
            "rows": [
                {"row_index": 1, "registration_number": "PR-001", "student_full_name": "Student One", "department": "CS", "degree_or_course": "B.Tech", "certificate_type": "DEGREE", "graduation_year": 2026, "issue_date": "2026-06-15"},
                {"row_index": 2, "registration_number": "PR-002", "student_full_name": "Student Two", "department": "CS", "degree_or_course": "B.Tech", "certificate_type": "DEGREE", "graduation_year": 2026, "issue_date": "2026-06-15"},
            ],
            "queue_immediately": True,
        },
        headers=auth_headers(inst_token),
    )
    assert b_res.status_code == 201
    batch_id = b_res.json()["id"]

    proc = client.post(f"/api/batches/{batch_id}/process-now", headers=auth_headers(inst_token))
    assert proc.status_code == 200
    assert proc.json()["status"] == "PARTIALLY_COMPLETED"
    assert proc.json()["successful_records"] == 1
    assert proc.json()["failed_records"] == 1

    # Add PR-002, then retry failed item -> COMPLETED
    _create_linked_student(client, inst_token, reg_no="PR-002", full_name="Student Two", email="s2@pr.edu")
    retried = client.post(f"/api/batches/{batch_id}/retry-failed", headers=auth_headers(inst_token))
    assert retried.status_code == 200
    assert retried.json()["status"] == "COMPLETED"
    assert retried.json()["successful_records"] == 2

    # 2. Restart recovery & concurrent worker lock
    _create_linked_student(client, inst_token, reg_no="PR-003", full_name="Student Three", email="s3@pr.edu")
    b2 = client.post(
        "/api/batches/from-directory",
        json={"config": {"certificate_type": "INTERNSHIP", "template_id": "minimal_professional", "issue_date": "2026-06-15"}, "queue_immediately": False},
        headers=auth_headers(inst_token),
    )
    assert b2.status_code == 201
    b2_id = uuid.UUID(b2.json()["id"])

    # Simulate interrupted PROCESSING crash state
    row_b2 = db_session.get(CertificateIssuanceBatch, b2_id)
    row_b2.status = BatchProcessingStatus.PROCESSING
    first_item = db_session.scalar(select(CertificateIssuanceBatchItem).where(CertificateIssuanceBatchItem.batch_id == b2_id).limit(1))
    first_item.status = BatchItemStatus.GENERATING
    db_session.commit()

    recovered = recover_interrupted_batches(db_session)
    assert recovered == 1

    # Concurrent worker claim protection
    def _claim_batch(_idx):
        with TestingSessionLocal() as s:
            res = process_single_batch(s, b2_id)
            return res is not None

    with ThreadPoolExecutor(max_workers=2) as pool:
        claimed = list(pool.map(_claim_batch, [1, 2]))
    assert sorted(claimed) == [False, True]

    # 3. Cancel queued batch & mid-batch suspension halt check
    _create_linked_student(client, inst_token, reg_no="PR-004", full_name="Student Four", email="s4@pr.edu")
    b3 = client.post(
        "/api/batches/from-directory",
        json={"config": {"certificate_type": "DIPLOMA", "template_id": "classic_university", "issue_date": "2026-06-15"}, "queue_immediately": False},
        headers=auth_headers(inst_token),
    )
    b3_id = b3.json()["id"]
    can = client.post(f"/api/batches/{b3_id}/cancel", headers=auth_headers(inst_token))
    assert can.status_code == 200 and can.json()["status"] == "CANCELLED"

    # Queued batch + suspend institution mid-flight -> halts remaining items cleanly
    b4 = client.post(
        "/api/batches/from-directory",
        json={"config": {"certificate_type": "ACHIEVEMENT", "template_id": "classic_university", "issue_date": "2026-06-15"}, "queue_immediately": True},
        headers=auth_headers(inst_token),
    )
    b4_id = b4.json()["id"]
    assert client.post(f"/api/admin/institutions/{inst_id}/suspend", json={"reason": "Suspension during queue test"}, headers=auth_headers(admin_token)).status_code == 200
    assert process_pending_batches(db_session, limit=5) >= 1
    b4_detail = client.get(f"/api/batches/{b4_id}", headers=auth_headers(inst_token)).json()
    assert b4_detail["skipped_records"] == b4_detail["total_records"]
    assert b4_detail["status"] == "FAILED"

    # Direct batch creation while suspended is rejected (403)
    blocked = client.post(
        "/api/batches/from-directory",
        json={"config": {"certificate_type": "PARTICIPATION", "template_id": "classic_university", "issue_date": "2026-06-15"}},
        headers=auth_headers(inst_token),
    )
    assert blocked.status_code == 403


def test_bulk_blockchain_registration_partial_failure_and_duplicate_protection(client: TestClient, db_session, super_admin_user, anvil_snapshot_isolation):
    admin_token = login_and_get_token(client, super_admin_user.email, "AdminPass123")
    inst_id, inst_token = _setup_approved_inst_with_wallet(
        client, admin_token, DEV_INST1_ACCT, "BCHAIN", "rep@bchain.edu", "REG-BC-1", "Batch Chain Univ"
    )
    s1_id, _ = _create_linked_student(client, inst_token, reg_no="BC-001", full_name="Chain One", email="c1@bc.edu")
    s2_id, _ = _create_linked_student(client, inst_token, reg_no="BC-002", full_name="Chain Two", email="c2@bc.edu")

    b_res = client.post(
        "/api/batches/from-directory",
        json={"student_ids": [s1_id, s2_id], "config": {"certificate_type": "DEGREE", "template_id": "classic_university", "issue_date": "2026-06-15"}, "queue_immediately": True},
        headers=auth_headers(inst_token),
    )
    batch_id = b_res.json()["id"]
    client.post(f"/api/batches/{batch_id}/process-now", headers=auth_headers(inst_token))

    prep = client.post(f"/api/batches/{batch_id}/blockchain/prepare", headers=auth_headers(inst_token))
    assert prep.status_code == 200, prep.text
    p_data = prep.json()
    assert p_data["confirmations_required_count"] == 2
    c1, c2 = p_data["eligible_items"][0], p_data["eligible_items"][1]

    cfg = load_deployment_config()
    contract = get_contract(anvil_snapshot_isolation, cfg)

    tx1 = _send_contract_tx(
        anvil_snapshot_isolation,
        DEV_INST1_ACCT,
        contract.functions.registerCertificate(
            bytes.fromhex(c1["on_chain_certificate_id"][2:]),
            bytes.fromhex(c1["document_hash_bytes32"][2:]),
        ),
    )
    # Deliberately test duplicate hash / bogus txHash for c2 -> partial batch submission!
    sub = client.post(
        f"/api/batches/{batch_id}/blockchain/submit-txs",
        json={
            "transactions": [
                {"certificate_id": c1["certificate_id"], "tx_hash": tx1, "sender_wallet": DEV_INST1_ACCT.address},
                {"certificate_id": c2["certificate_id"], "tx_hash": "0x" + "ff" * 32, "sender_wallet": DEV_INST1_ACCT.address},
            ]
        },
        headers=auth_headers(inst_token),
    )
    assert sub.status_code == 200
    assert sub.json()["confirmed"] == 1
    assert sub.json()["failed"] == 1

    # Complete c2 via valid recovery tx, and verify c1 cannot be duplicated in prepare!
    tx2 = _send_contract_tx(
        anvil_snapshot_isolation,
        DEV_INST1_ACCT,
        contract.functions.registerCertificate(
            bytes.fromhex(c2["on_chain_certificate_id"][2:]),
            bytes.fromhex(c2["document_hash_bytes32"][2:]),
        ),
    )
    sub2 = client.post(
        f"/api/batches/{batch_id}/blockchain/submit-txs",
        json={"transactions": [{"certificate_id": c2["certificate_id"], "tx_hash": tx2, "sender_wallet": DEV_INST1_ACCT.address}]},
        headers=auth_headers(inst_token),
    )
    assert sub2.status_code == 200 and sub2.json()["confirmed"] == 1

    prep2 = client.post(f"/api/batches/{batch_id}/blockchain/prepare", headers=auth_headers(inst_token))
    assert prep2.status_code == 200
    assert len(prep2.json()["eligible_items"]) == 0 and len(prep2.json()["ineligible_items"]) == 2


def test_revocation_governance_issuer_suspended_admin_emergency_and_legacy(client: TestClient, db_session, super_admin_user, anvil_snapshot_isolation):
    admin_token = login_and_get_token(client, super_admin_user.email, "AdminPass123")
    inst1_id, inst1_token = _setup_approved_inst_with_wallet(
        client, admin_token, DEV_INST1_ACCT, "REVG1", "rep@revg1.edu", "REG-RG1", "Revoke Gov Univ"
    )
    _, inst2_token = _setup_approved_inst_with_wallet(
        client, admin_token, DEV_INST2_ACCT, "REVG2", "rep@revg2.edu", "REG-RG2", "Other Gov Univ"
    )
    s1_id, stu1_token = _create_linked_student(client, inst1_token, reg_no="RG-001", full_name="Meera Patel", email="meera@rg.edu")
    s2_id, _ = _create_linked_student(client, inst1_token, reg_no="RG-002", full_name="Rishi Sen", email="rishi@rg.edu")

    # Generate & register 2 native certificates + 1 legacy certificate
    cert_ids = []
    cert_codes = []
    cfg = load_deployment_config()
    contract = get_contract(anvil_snapshot_isolation, cfg)

    for sid, prog in ((s1_id, "B.Tech AI"), (s2_id, "B.Tech Robotics")):
        cr = client.post(
            "/api/certificates",
            json={
                "student_id": sid,
                "certificate_type": "DEGREE",
                "certificate_title": f"Degree Certificate — {prog}",
                "degree_or_course": prog,
                "department": "CSE",
                "graduation_year": 2026,
                "issue_date": "2026-06-15",
                "signatory_name": "Dr. Controller",
                "signatory_designation": "Registrar",
                "finalize_immediately": True,
            },
            headers=auth_headers(inst1_token),
        )
        assert cr.status_code == 201
        cid, ccode = cr.json()["id"], cr.json()["certificate_code"]
        prep = client.post(f"/api/blockchain/certificates/{cid}/prepare", headers=auth_headers(inst1_token)).json()
        txh = _send_contract_tx(
            anvil_snapshot_isolation,
            DEV_INST1_ACCT,
            contract.functions.registerCertificate(bytes.fromhex(prep["on_chain_certificate_id"][2:]), bytes.fromhex(prep["document_hash_bytes32"][2:])),
        )
        client.post(f"/api/blockchain/certificates/{cid}/submit-tx", json={"tx_hash": txh, "sender_wallet": DEV_INST1_ACCT.address}, headers=auth_headers(inst1_token))
        cert_ids.append(cid)
        cert_codes.append(ccode)

    # Also register 1 Legacy certificate on-chain
    leg = client.post(
        "/api/legacy/requests",
        data={
            "target_institution_id": inst1_id,
            "claimed_student_name": "Meera Patel",
            "claimed_registration_number": "RG-001",
            "claimed_institution_name": "Revoke Gov Univ",
            "certificate_type": "DIPLOMA",
            "claimed_degree_or_course": "Diploma Archive",
            "claimed_department": "CSE",
            "claimed_graduation_year": "2018",
            "original_certificate_number": "LEG-RG-18",
        },
        files={"certificate_pdf": ("leg.pdf", io.BytesIO(b"%PDF-1.4\n%%LegacyRevokeDoc\n%%EOF\n"), "application/pdf")},
        headers=auth_headers(stu1_token),
    )
    assert leg.status_code == 201
    leg_id = leg.json()["id"]
    leg_code = leg.json()["request_code"]
    assert client.post(f"/api/legacy/institution/requests/{leg_id}/approve", headers=auth_headers(inst1_token)).status_code == 200
    lprep = client.post(f"/api/legacy/institution/requests/{leg_id}/blockchain/prepare", headers=auth_headers(inst1_token)).json()
    ltx = _send_contract_tx(
        anvil_snapshot_isolation,
        DEV_INST1_ACCT,
        contract.functions.registerCertificate(bytes.fromhex(lprep["on_chain_certificate_id"][2:]), bytes.fromhex(lprep["document_hash_bytes32"][2:])),
    )
    assert client.post(f"/api/legacy/institution/requests/{leg_id}/blockchain/submit-tx", json={"tx_hash": ltx, "sender_wallet": DEV_INST1_ACCT.address}, headers=auth_headers(inst1_token)).status_code == 200

    # 1. Unauthorized & Cross-institution revocation rejected
    assert client.post("/api/revocations", json={"certificate_id": cert_ids[0], "reason_code": "DUPLICATE_ISSUANCE", "reason": "Student attempt"}, headers=auth_headers(stu1_token)).status_code == 403
    assert client.post("/api/revocations", json={"certificate_id": cert_ids[0], "reason_code": "DUPLICATE_ISSUANCE", "reason": "Other inst attempt"}, headers=auth_headers(inst2_token)).status_code == 403

    # 2. Approved Institution initiates & signs real on-chain revocation for cert 1
    rev1 = client.post(
        "/api/revocations",
        json={"certificate_id": cert_ids[0], "reason_code": "INCORRECT_INFORMATION", "reason": "Typo in degree specialization field (PRIVATE_DETAILS_NEVER_PUBLIC)."},
        headers=auth_headers(inst1_token),
    )
    assert rev1.status_code == 201
    rev1_id = rev1.json()["id"]

    # Duplicate active revocation request prevented (409)
    assert client.post("/api/revocations", json={"certificate_id": cert_ids[0], "reason_code": "DUPLICATE_ISSUANCE", "reason": "Duplicate attempt"}, headers=auth_headers(inst1_token)).status_code == 409

    rprep = client.post(f"/api/revocations/{rev1_id}/prepare-tx", headers=auth_headers(inst1_token)).json()
    rtx = _send_contract_tx(
        anvil_snapshot_isolation,
        DEV_INST1_ACCT,
        contract.functions.revokeCertificate(bytes.fromhex(rprep["on_chain_certificate_id"][2:]), rprep["reason_code_uint8"]),
    )
    rsub = client.post(
        f"/api/revocations/{rev1_id}/submit-tx",
        json={"tx_hash": rtx, "sender_wallet": DEV_INST1_ACCT.address},
        headers=auth_headers(inst1_token),
    )
    assert rsub.status_code == 200 and rsub.json()["status"] == "CONFIRMED"

    # Public verify confirms REVOKED without leaking private reason description!
    pub_rev = client.get(f"/api/verifications/public/{cert_codes[0]}").json()
    assert pub_rev["verification_status"] == "CERTIFICATE_REVOKED"
    assert pub_rev["revocation_reason_category"] == "Incorrect Certificate Information"
    assert pub_rev["revocation_tx_hash"] == rtx
    assert "PRIVATE_DETAILS_NEVER_PUBLIC" not in str(pub_rev)

    # Student received revocation notification
    stu_notifs = client.get("/api/notifications", headers=auth_headers(stu1_token)).json()
    notif_items = stu_notifs.get("items", stu_notifs) if isinstance(stu_notifs, dict) else stu_notifs
    assert any(n["notification_type"] == "REVOCATION_CONFIRMED" for n in notif_items)

    # 3. Suspended institution revocation workflow -> Super Admin emergency revocation on-chain!
    assert client.post(f"/api/admin/institutions/{inst1_id}/suspend", json={"reason": "Governance suspension check"}, headers=auth_headers(admin_token)).status_code == 200

    # Cert 2 stays valid until individually revoked
    assert client.get(f"/api/verifications/public/{cert_codes[1]}").json()["verification_status"] == "BLOCKCHAIN_REGISTRATION_CONFIRMED"

    # Suspended institution submits revocation request for Legacy credential -> blocked from direct prepare-tx (403)
    rev_leg = client.post(
        "/api/revocations",
        json={"certificate_id": client.get(f"/api/legacy/requests/{leg_id}", headers=auth_headers(stu1_token)).json()["resulting_certificate_id"], "reason_code": "UNAUTHORIZED_ISSUANCE", "reason": "Audit discovered forged legacy seal."},
        headers=auth_headers(inst1_token),
    )
    assert rev_leg.status_code == 201 and rev_leg.json()["request_status"] == "PENDING_ADMIN_APPROVAL"
    rev_leg_id = rev_leg.json()["id"]
    assert client.post(f"/api/revocations/{rev_leg_id}/prepare-tx", headers=auth_headers(inst1_token)).status_code == 403

    # Super Admin reviews & executes emergencyRevokeCertificate on Anvil
    assert client.post(f"/api/revocations/admin/{rev_leg_id}/under-review", json={"remarks": "Reviewing audit evidence"}, headers=auth_headers(admin_token)).status_code == 200
    adm_exec = client.post(
        f"/api/revocations/admin/{rev_leg_id}/approve-and-execute",
        json={"remarks": "Confirmed audit findings; executing emergency on-chain revocation."},
        headers=auth_headers(admin_token),
    )
    assert adm_exec.status_code == 200, adm_exec.text
    assert adm_exec.json()["request_status"] == "REVOKED"
    assert client.get(f"/api/legacy/requests/{leg_id}", headers=auth_headers(stu1_token)).json()["status"] == "REVOKED"
    assert client.get(f"/api/verifications/public/{leg_code}").json()["verification_status"] == "CERTIFICATE_REVOKED"

    # 4. Revocation transaction failure recovery test
    fake_rev = CertificateRevocation(
        request_code="REV-FAIL-TEST",
        certificate_id=uuid.UUID(cert_ids[1]),
        institution_id=uuid.UUID(inst1_id),
        requested_by_user_id=super_admin_user.id,
        institution_status_at_request="SUSPENDED",
        reason_code="ADMINISTRATIVE_CANCELLATION",
        reason_code_uint8=4,
        reason="Test tx failure recovery",
        request_status=RevocationRequestStatus.BLOCKCHAIN_PENDING,
    )
    db_session.add(fake_rev)
    db_session.flush()
    fake_rtx = BlockchainTransaction(
        tx_hash="0x" + "de" * 32,
        transaction_type=BlockchainTransactionType.REVOKE_CERTIFICATE,
        certificate_id=uuid.UUID(cert_ids[1]),
        institution_id=uuid.UUID(inst1_id),
        revocation_request_id=fake_rev.id,
        chain_id=31337,
        network_name="docker",
        contract_address=cfg.contract_address,
        sender_wallet=DEV_ADMIN_ACCT.address,
        status=BlockchainTransactionStatus.FAILED,
        failure_reason="Simulated revocation revert",
    )
    db_session.add(fake_rtx)
    db_session.commit()
    _handle_tx_failure_notifications(db_session, fake_rtx)
    db_session.commit()
    db_session.refresh(fake_rev)
    assert fake_rev.request_status == RevocationRequestStatus.FAILED
    assert db_session.get(Certificate, uuid.UUID(cert_ids[1])).status == CertificateStatus.BLOCKCHAIN_REGISTERED


def test_controlled_replacement_analytics_reports_and_reset_detection(client: TestClient, db_session, super_admin_user, anvil_snapshot_isolation):
    admin_token = login_and_get_token(client, super_admin_user.email, "AdminPass123")
    inst_id, inst_token = _setup_approved_inst_with_wallet(
        client, admin_token, DEV_INST1_ACCT, "ANLY1", "rep@anly1.edu", "REG-AN1", "Analytics & Replace Univ"
    )
    s1_id, stu_token = _create_linked_student(client, inst_token, reg_no="AN-001", full_name="Divya Nair", email="divya@an.edu")
    cfg = load_deployment_config()
    contract = get_contract(anvil_snapshot_isolation, cfg)

    # Create & register v1 certificate
    c1_res = client.post(
        "/api/certificates",
        json={
            "student_id": s1_id,
            "certificate_type": "DEGREE",
            "certificate_title": "Bachelor of Technology",
            "degree_or_course": "B.Tech CSE",
            "department": "CSE",
            "graduation_year": 2026,
            "issue_date": "2026-06-15",
            "signatory_name": "Dr. Controller",
            "signatory_designation": "Registrar",
            "finalize_immediately": True,
        },
        headers=auth_headers(inst_token),
    ).json()
    c1_id, c1_code, c1_hash = c1_res["id"], c1_res["certificate_code"], c1_res["document_hash_sha256"]
    prep1 = client.post(f"/api/blockchain/certificates/{c1_id}/prepare", headers=auth_headers(inst_token)).json()
    tx1 = _send_contract_tx(
        anvil_snapshot_isolation,
        DEV_INST1_ACCT,
        contract.functions.registerCertificate(bytes.fromhex(prep1["on_chain_certificate_id"][2:]), bytes.fromhex(prep1["document_hash_bytes32"][2:])),
    )
    client.post(f"/api/blockchain/certificates/{c1_id}/submit-tx", json={"tx_hash": tx1, "sender_wallet": DEV_INST1_ACCT.address}, headers=auth_headers(inst_token))

    v1_orig_bytes = client.get(f"/api/certificates/{c1_id}/download", headers=auth_headers(inst_token)).content
    assert hashlib.sha256(v1_orig_bytes).hexdigest() == c1_hash

    # Controlled replacement (v2)
    repl = client.post(
        f"/api/certificates/{c1_id}/replace",
        json={"degree_or_course": "B.Tech Computer Science (Honors)", "replacement_reason": "Add honors specialization"},
        headers=auth_headers(inst_token),
    )
    assert repl.status_code == 201
    c2_id, c2_code = repl.json()["id"], repl.json()["certificate_code"]
    assert repl.json()["version"] == 2 and repl.json()["replacement_status"] == "PENDING_ORIGINAL_REVOCATION"

    # Original v1 PDF untouched!
    assert client.get(f"/api/certificates/{c1_id}/download", headers=auth_headers(inst_token)).content == v1_orig_bytes

    # Revoke v1 & register v2 on Anvil -> completes replacement!
    r1 = client.post("/api/revocations", json={"certificate_id": c1_id, "reason_code": "ACADEMIC_CORRECTION", "reason": "Replaced by honors version"}, headers=auth_headers(inst_token)).json()
    rp = client.post(f"/api/revocations/{r1['id']}/prepare-tx", headers=auth_headers(inst_token)).json()
    rtx = _send_contract_tx(anvil_snapshot_isolation, DEV_INST1_ACCT, contract.functions.revokeCertificate(bytes.fromhex(rp["on_chain_certificate_id"][2:]), rp["reason_code_uint8"]))
    client.post(f"/api/revocations/{r1['id']}/submit-tx", json={"tx_hash": rtx, "sender_wallet": DEV_INST1_ACCT.address}, headers=auth_headers(inst_token))

    prep2 = client.post(f"/api/blockchain/certificates/{c2_id}/prepare", headers=auth_headers(inst_token)).json()
    tx2 = _send_contract_tx(anvil_snapshot_isolation, DEV_INST1_ACCT, contract.functions.registerCertificate(bytes.fromhex(prep2["on_chain_certificate_id"][2:]), bytes.fromhex(prep2["document_hash_bytes32"][2:])))
    client.post(f"/api/blockchain/certificates/{c2_id}/submit-tx", json={"tx_hash": tx2, "sender_wallet": DEV_INST1_ACCT.address}, headers=auth_headers(inst_token))

    versions = client.get(f"/api/certificates/{c2_id}/versions", headers=auth_headers(stu_token)).json()
    assert len(versions) == 2 and versions[1]["replacement_status"] == "COMPLETED"

    # Public check on v1 references superseded replacement v2
    pub_v1 = client.get(f"/api/verifications/public/{c1_code}").json()
    assert pub_v1["verification_status"] == "CERTIFICATE_REVOKED" and pub_v1["superseded_by_code"] == c2_code

    # Employer Verification Analytics isolation
    emp_email_1 = "emp1@corp.com"
    emp_email_2 = "emp2@corp.com"
    client.post("/api/auth/register", json={"email": emp_email_1, "password": "Password123!", "full_name": "Emp One", "role": "EMPLOYER"})
    client.post("/api/auth/register", json={"email": emp_email_2, "password": "Password123!", "full_name": "Emp Two", "role": "EMPLOYER"})
    e1_tok = login_and_get_token(client, emp_email_1, "Password123!")
    e2_tok = login_and_get_token(client, emp_email_2, "Password123!")

    client.get(f"/api/verifications/public/{c2_code}", headers=auth_headers(e1_tok))
    client.get(f"/api/verifications/public/{c1_code}", headers=auth_headers(e1_tok))
    e1_ana = client.get("/api/analytics/employer", headers=auth_headers(e1_tok)).json()
    e2_ana = client.get("/api/analytics/employer", headers=auth_headers(e2_tok)).json()
    assert e1_ana["kpis"]["total_verification_attempts"] == 2
    assert e1_ana["kpis"]["revoked_results"] == 1
    assert e2_ana["kpis"]["total_verification_attempts"] == 0

    # Institution & Super Admin Analytics + Report Exports (CSV, XLSX, PDF) + RBAC isolation
    ia = client.get("/api/analytics/institution", headers=auth_headers(inst_token)).json()
    aa = client.get("/api/analytics/admin", headers=auth_headers(admin_token)).json()
    assert ia["kpis"]["total_generated_certificates"] == 2
    assert ia["kpis"]["replacement_certificates"] == 1
    assert aa["kpis"]["total_revoked_certificates"] == 1

    assert client.get("/api/analytics/admin", headers=auth_headers(inst_token)).status_code == 403
    assert client.get("/api/analytics/reports/admin/institutions?fmt=csv", headers=auth_headers(inst_token)).status_code == 403

    r_csv = client.get("/api/analytics/reports/institution/certificates?fmt=csv", headers=auth_headers(inst_token))
    r_xlsx = client.get("/api/analytics/reports/institution/monthly_analytics?fmt=xlsx", headers=auth_headers(inst_token))
    r_pdf = client.get("/api/analytics/reports/admin/platform_certificates?fmt=pdf", headers=auth_headers(admin_token))
    assert r_csv.status_code == 200 and c2_code.encode() in r_csv.content
    assert r_xlsx.status_code == 200 and r_xlsx.content.startswith(b"PK\x03\x04")
    assert r_pdf.status_code == 200 and r_pdf.content.startswith(b"%PDF-")

    # Blockchain reset / reconciliation detection check
    rec_res = run_blockchain_reconciliation(db_session, actor_user=super_admin_user)
    assert isinstance(rec_res, dict)
