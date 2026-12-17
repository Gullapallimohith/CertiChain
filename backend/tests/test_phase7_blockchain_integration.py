from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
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
from app.models.blockchain import (
    BlockchainDeployment,
    BlockchainReconciliationRecord,
    BlockchainTransaction,
    WalletOwnershipChallenge,
)
from app.models.certificate import Certificate
from app.models.enums import BlockchainTransactionStatus, BlockchainTransactionType, CertificateStatus
from app.services.blockchain_client import (
    get_contract,
    get_web3_client,
    load_deployment_config,
)
from app.services.blockchain_tx_service import monitor_pending_transactions
from tests.conftest import TestingSessionLocal, auth_headers, login_and_get_token

Account.enable_unaudited_hdwallet_features()
DEV_MNEMONIC = "test test test test test test test test test test test junk"
DEV_ADMIN_ACCT = Account.from_mnemonic(DEV_MNEMONIC, account_path="m/44'/60'/0'/0/0")
DEV_INST1_ACCT = Account.from_mnemonic(DEV_MNEMONIC, account_path="m/44'/60'/0'/0/1")
DEV_INST2_ACCT = Account.from_mnemonic(DEV_MNEMONIC, account_path="m/44'/60'/0'/0/2")
DEV_UNAUTH_ACCT = Account.from_mnemonic(DEV_MNEMONIC, account_path="m/44'/60'/0'/0/3")


@pytest.fixture(autouse=True)
def anvil_snapshot_isolation(monkeypatch):
    """
    Runs every Phase 7 test against the live Anvil node with automatic
    evm_snapshot / evm_revert isolation and explicit local-only dev signer config.
    """
    monkeypatch.setattr(settings, "ADMIN_SIGNER_PRIVATE_KEY", DEV_ADMIN_ACCT.key.hex())
    w3 = get_web3_client()
    assert w3.is_connected(), "Local Anvil RPC must be reachable for Phase 7 tests"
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


def _setup_approved_inst(client, admin_token: str, code: str, email: str, reg_no: str, name: str):
    r = client.post(
        "/api/auth/register-institution",
        json={
            "institution_name": name,
            "institution_code": code,
            "registration_number": reg_no,
            "institution_type": "University",
            "country": "India",
            "official_domain": f"{code.lower()}.edu",
            "rep_full_name": f"Rep {code}",
            "rep_designation": "Registrar",
            "rep_email": email,
            "rep_phone": "+91 9876500001",
            "password": "Password123",
            "accreditation_disclaimer_accepted": True,
        },
    )
    assert r.status_code == 201, r.text
    token = r.json()["access_token"]
    me = client.get("/api/institutions/me", headers=auth_headers(token))
    inst_id = me.json()["id"]
    assert client.post(
        f"/api/admin/institutions/{inst_id}/approve",
        headers=auth_headers(admin_token),
        json={"reason": "Verified Phase 7 fictional test institution."},
    ).status_code == 200
    return inst_id, token


def _verify_wallet_for_inst(client, token: str, acct) -> dict:
    ch = client.post(
        "/api/blockchain/wallet/challenge",
        headers=auth_headers(token),
        json={"wallet_address": acct.address},
    )
    assert ch.status_code == 200, ch.text
    sig = _sign_text(acct, ch.json()["challenge_message"])
    v = client.post(
        "/api/blockchain/wallet/verify",
        headers=auth_headers(token),
        json={"challenge_id": ch.json()["challenge_id"], "signature": sig},
    )
    assert v.status_code == 200, v.text
    return v.json()


def _create_finalized_cert(client, token: str, reg_no: str, full_name: str, stu_email: str, stu_token: str | None = None):
    s = client.post(
        "/api/students",
        headers=auth_headers(token),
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
    if stu_token:
        inv = client.post(f"/api/students/{stu_id}/send-link-invite", headers=auth_headers(token))
        client.post(
            "/api/students/verify-link",
            headers=auth_headers(stu_token),
            json={"token": inv.json()["verification_token"], "registration_number": reg_no},
        )
    c = client.post(
        "/api/certificates",
        headers=auth_headers(token),
        json={
            "student_id": stu_id,
            "certificate_type": "DEGREE",
            "certificate_title": "Bachelor of Technology",
            "degree_or_course": "B.Tech Computer Science and Engineering",
            "department": "Computer Science",
            "graduation_year": 2026,
            "issue_date": "2026-06-20",
            "signatory_name": "Prof. K. Iyer",
            "signatory_designation": "Registrar",
            "finalize_immediately": True,
        },
    )
    assert c.status_code == 201, c.text
    return c.json()


def test_blockchain_health_network_safety_and_checks(client, db_session, monkeypatch):
    """Covers tests 1-4 & 26: RPC connectivity, chainId mismatch, invalid address, missing bytecode, outage."""
    # 1. Live healthy check
    h1 = client.get("/api/blockchain/health")
    assert h1.status_code == 200
    assert h1.json()["rpc_connected"] is True
    assert h1.json()["chain_id_match"] is True
    assert h1.json()["bytecode_present"] is True
    assert h1.json()["deployment_identity_valid"] is True
    # Public health never leaks admin signer address
    assert h1.json()["admin_signer_address"] is None

    # 2. Incorrect chain ID rejection
    monkeypatch.setattr(settings, "CHAIN_ID", 999999)
    h2 = client.get("/api/blockchain/health")
    assert h2.json()["chain_id_match"] is False
    assert h2.json()["deployment_identity_valid"] is False
    monkeypatch.setattr(settings, "CHAIN_ID", 31337)

    # 3. Invalid contract address detection
    monkeypatch.setattr(settings, "CONTRACT_ADDRESS", "not-an-eth-address")
    h3 = client.get("/api/blockchain/health")
    assert h3.json()["status_label"] == "UNCONFIGURED"

    # 4. Missing contract bytecode detection (valid EOA has 0 bytecode)
    monkeypatch.setattr(settings, "CONTRACT_ADDRESS", DEV_INST1_ACCT.address)
    h4 = client.get("/api/blockchain/health")
    assert h4.json()["rpc_connected"] is True
    assert h4.json()["bytecode_present"] is False
    assert h4.json()["deployment_identity_valid"] is False
    monkeypatch.setattr(settings, "CONTRACT_ADDRESS", "")

    # 26. Blockchain outage handling
    monkeypatch.setattr(settings, "WEB3_PROVIDER_URI", "http://127.0.0.1:18545")
    h_down = client.get("/api/blockchain/health")
    assert h_down.status_code == 200
    assert h_down.json()["rpc_connected"] is False
    assert h_down.json()["status_label"] == "UNAVAILABLE"


def test_wallet_ownership_challenges_security_and_isolation(client, db_session, super_admin_user):
    """Covers tests 5-9 & 31: challenge, valid/invalid signature, expiry, replay, wallet isolation & direct PUT block."""
    admin_token = login_and_get_token(client, super_admin_user.email, "AdminPass123")
    inst1_id, inst1_tok = _setup_approved_inst(client, admin_token, "P7W1", "rep@p7w1.edu", "REG-P7W1", "Nova Test Univ 1")
    _, inst2_tok = _setup_approved_inst(client, admin_token, "P7W2", "rep@p7w2.edu", "REG-P7W2", "Nova Test Univ 2")

    # Direct wallet_address update via PUT /institutions/me rejected
    direct_put = client.put(
        "/api/institutions/me",
        headers=auth_headers(inst1_tok),
        json={"wallet_address": DEV_INST1_ACCT.address},
    )
    assert direct_put.status_code == 400

    # 5. Challenge generation
    ch = client.post(
        "/api/blockchain/wallet/challenge",
        headers=auth_headers(inst1_tok),
        json={"wallet_address": DEV_INST1_ACCT.address},
    )
    assert ch.status_code == 200
    ch_id = ch.json()["challenge_id"]
    msg = ch.json()["challenge_message"]

    # 7. Invalid signature (wrong signer) rejected
    bad_sig = _sign_text(DEV_UNAUTH_ACCT, msg)
    bad_v = client.post(
        "/api/blockchain/wallet/verify",
        headers=auth_headers(inst1_tok),
        json={"challenge_id": ch_id, "signature": bad_sig},
    )
    assert bad_v.status_code == 400

    # 6. Valid signature verified
    good_sig = _sign_text(DEV_INST1_ACCT, msg)
    good_v = client.post(
        "/api/blockchain/wallet/verify",
        headers=auth_headers(inst1_tok),
        json={"challenge_id": ch_id, "signature": good_sig},
    )
    assert good_v.status_code == 200
    assert good_v.json()["ownership_verified"] is True

    # 9. Replay prevention
    replay = client.post(
        "/api/blockchain/wallet/verify",
        headers=auth_headers(inst1_tok),
        json={"challenge_id": ch_id, "signature": good_sig},
    )
    assert replay.status_code == 409

    # 31. Duplicate wallet across second institution rejected
    dup_ch = client.post(
        "/api/blockchain/wallet/challenge",
        headers=auth_headers(inst2_tok),
        json={"wallet_address": DEV_INST1_ACCT.address},
    )
    assert dup_ch.status_code == 409

    # 8. Expired challenge rejection
    exp_ch = client.post(
        "/api/blockchain/wallet/challenge",
        headers=auth_headers(inst2_tok),
        json={"wallet_address": DEV_INST2_ACCT.address},
    )
    assert exp_ch.status_code == 200
    exp_id = exp_ch.json()["challenge_id"]
    exp_row = db_session.get(WalletOwnershipChallenge, uuid.UUID(exp_id))
    exp_row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.commit()

    exp_v = client.post(
        "/api/blockchain/wallet/verify",
        headers=auth_headers(inst2_tok),
        json={"challenge_id": exp_id, "signature": _sign_text(DEV_INST2_ACCT, exp_ch.json()["challenge_message"])},
    )
    assert exp_v.status_code == 400


def test_end_to_end_blockchain_registration_verification_revocation_and_suspension(
    anvil_snapshot_isolation, client, db_session, super_admin_user, monkeypatch
):
    """
    Covers tests 10-25, 32-34: auth on chain, unauth/suspended rejection, live registration,
    event & receipt validation, failed tx handling, duplicate & concurrent tx guard, restart monitor,
    PDF match/mismatch, QR resolution, unregistered, revocation, post-suspension verification, privacy, RBAC.
    """
    w3 = anvil_snapshot_isolation
    cfg = load_deployment_config()
    contract = get_contract(w3, cfg)
    admin_token = login_and_get_token(client, super_admin_user.email, "AdminPass123")

    inst_id, inst_tok = _setup_approved_inst(client, admin_token, "P7E2E", "rep@p7e2e.edu", "REG-P7E2E", "Meridian Fictional Institute")
    _, other_inst_tok = _setup_approved_inst(client, admin_token, "P7OTH", "rep@p7oth.edu", "REG-P7OTH", "Other Meridian Inst")

    # Student accounts
    client.post(
        "/api/auth/register",
        json={"full_name": "Rohan Fictional Nair", "email": "rohan.p7@example.edu", "password": "Password123", "role": "STUDENT"},
    )
    client.post(
        "/api/auth/register",
        json={"full_name": "Sneha Other", "email": "sneha.p7@example.edu", "password": "Password123", "role": "STUDENT"},
    )
    client.post(
        "/api/auth/register",
        json={"full_name": "Apex Employer", "email": "hr.p7@employer.com", "password": "Password123", "role": "EMPLOYER"},
    )
    stu_tok = login_and_get_token(client, "rohan.p7@example.edu", "Password123")
    other_stu_tok = login_and_get_token(client, "sneha.p7@example.edu", "Password123")
    emp_tok = login_and_get_token(client, "hr.p7@employer.com", "Password123")

    # Verify wallet ownership
    _verify_wallet_for_inst(client, inst_tok, DEV_INST1_ACCT)
    cert = _create_finalized_cert(client, inst_tok, "P7-2026-001", "Rohan Fictional Nair", "rohan.p7@example.edu", stu_tok)
    cert_id = cert["id"]
    cert_code = cert["certificate_code"]

    # 34. Non-admin cannot authorize institution on blockchain
    assert (
        client.post(
            f"/api/blockchain/admin/institutions/{inst_id}/authorize",
            headers=auth_headers(inst_tok),
            json={},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/blockchain/admin/institutions/{inst_id}/authorize",
            headers=auth_headers(stu_tok),
            json={},
        ).status_code
        == 403
    )

    # 11. Institution cannot prepare registration before Super Admin on-chain auth
    assert client.post(f"/api/blockchain/certificates/{cert_id}/prepare", headers=auth_headers(inst_tok)).status_code == 403

    # 10. Super Admin authorizes institution on CertificateRegistry
    auth_tx = client.post(
        f"/api/blockchain/admin/institutions/{inst_id}/authorize",
        headers=auth_headers(admin_token),
        json={"reason": "Confirmed institutional wallet for issuance."},
    )
    assert auth_tx.status_code == 200, auth_tx.text
    assert auth_tx.json()["status"] == "CONFIRMED"
    assert auth_tx.json()["raw_event_verified"] is True

    # 13-15. Prepare, sign on Anvil, submit-tx, verify receipt + CertificateRegistered event
    prep = client.post(f"/api/blockchain/certificates/{cert_id}/prepare", headers=auth_headers(inst_tok))
    assert prep.status_code == 200, prep.text
    p = prep.json()
    tx_hash = _send_contract_tx(
        w3,
        DEV_INST1_ACCT,
        contract.functions.registerCertificate(
            bytes.fromhex(p["on_chain_certificate_id"].removeprefix("0x")),
            bytes.fromhex(p["document_hash_bytes32"].removeprefix("0x")),
        ),
    )

    # 18. Concurrent submit-tx calls keep DB consistent & prevent duplicate tx rows
    prev_override = app.dependency_overrides.get(get_db)

    def _thread_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _thread_db
    try:
        def _submit():
            with TestClient(app) as tc:
                return tc.post(
                    f"/api/blockchain/certificates/{cert_id}/submit-tx",
                    headers=auth_headers(inst_tok),
                    json={"tx_hash": tx_hash, "sender_wallet": DEV_INST1_ACCT.address},
                )

        with ThreadPoolExecutor(max_workers=2) as pool:
            resps = list(pool.map(lambda _: _submit(), range(2)))
        assert all(r.status_code in (200, 409) for r in resps)
        assert any(r.status_code == 200 for r in resps)
    finally:
        if prev_override:
            app.dependency_overrides[get_db] = prev_override

    tx_rows = list(
        db_session.scalars(
            select(BlockchainTransaction).where(BlockchainTransaction.certificate_id == uuid.UUID(cert_id))
        )
    )
    assert len(tx_rows) == 1
    assert tx_rows[0].status == BlockchainTransactionStatus.CONFIRMED
    assert tx_rows[0].raw_event_verified is True

    # 17. Duplicate registration prepare rejected after BLOCKCHAIN_REGISTERED
    assert client.post(f"/api/blockchain/certificates/{cert_id}/prepare", headers=auth_headers(inst_tok)).status_code == 409

    # 32. Student certificate & tx isolation
    assert len(client.get("/api/blockchain/transactions", headers=auth_headers(stu_tok)).json()) == 1
    assert len(client.get("/api/blockchain/transactions", headers=auth_headers(other_stu_tok)).json()) == 0
    assert client.get(f"/api/blockchain/transactions/{tx_rows[0].id}", headers=auth_headers(other_stu_tok)).status_code == 403
    assert client.get(f"/api/blockchain/transactions/{tx_rows[0].id}", headers=auth_headers(other_inst_tok)).status_code == 403

    # 20, 21, 22, 23, 33. Download actual PDF -> verify ID, QR URL, matching PDF, modified PDF, unregistered, privacy
    pdf_dl = client.get(f"/api/certificates/{cert_id}/download", headers=auth_headers(stu_tok))
    assert pdf_dl.status_code == 200
    orig_pdf = pdf_dl.content

    v_id = client.get(f"/api/verifications/public/{cert_code}")
    assert v_id.status_code == 200
    assert v_id.json()["verification_status"] == "BLOCKCHAIN_REGISTRATION_CONFIRMED"
    assert v_id.json()["pdf_checked"] is False
    assert v_id.json()["tx_hash"] == tx_hash
    # Privacy check
    assert "Rohan" not in v_id.json()["masked_student_name"]
    assert "P7-2026-001" not in str(v_id.json())
    assert "rohan.p7@example.edu" not in str(v_id.json())

    v_qr = client.get(f"/api/verifications/public/{cert_code}?method=QR_URL", headers=auth_headers(emp_tok))
    assert v_qr.status_code == 200 and v_qr.json()["verification_method"] == "QR_URL"
    assert len(client.get("/api/verifications/employer/history", headers=auth_headers(emp_tok)).json()) >= 1

    v_pdf_ok = client.post(
        "/api/verifications/public/verify-pdf",
        files={"file": ("cert.pdf", io.BytesIO(orig_pdf), "application/pdf")},
    )
    assert v_pdf_ok.status_code == 200
    assert v_pdf_ok.json()["verification_status"] == "DOCUMENT_INTEGRITY_VERIFIED"
    assert v_pdf_ok.json()["pdf_checked"] is True

    tampered = bytearray(orig_pdf)
    tampered[-8] ^= 0xAA
    v_pdf_bad = client.post(
        "/api/verifications/public/verify-pdf",
        data={"certificate_code": cert_code},
        files={"file": ("tampered.pdf", io.BytesIO(bytes(tampered)), "application/pdf")},
    )
    assert v_pdf_bad.status_code == 200
    assert v_pdf_bad.json()["verification_status"] == "DOCUMENT_HASH_MISMATCH"

    v_missing = client.get("/api/verifications/public/CC-2026-NONE-0000")
    assert v_missing.status_code == 200 and v_missing.json()["verification_status"] == "CERTIFICATE_NOT_FOUND"

    # 16. Failed transaction handling (reverted on-chain tx receipt status=0)
    cert2 = _create_finalized_cert(client, inst_tok, "P7-2026-002", "Asha Fictional Dev", "asha.p7@example.edu")
    # Send an unauthorized call to contract with explicit gas so Anvil mines a reverted tx (status=0) from DEV_INST1_ACCT (already duplicated certId!)
    reverted_hash = _send_contract_tx(
        w3,
        DEV_INST1_ACCT,
        contract.functions.registerCertificate(
            bytes.fromhex(p["on_chain_certificate_id"].removeprefix("0x")),  # duplicate -> reverts!
            Web3.keccak(text="distinct-hash"),
        ),
        gas=250000,
    )
    fail_sub = client.post(
        f"/api/blockchain/certificates/{cert2['id']}/submit-tx",
        headers=auth_headers(inst_tok),
        json={"tx_hash": reverted_hash, "sender_wallet": DEV_INST1_ACCT.address},
    )
    assert fail_sub.status_code == 200
    assert fail_sub.json()["status"] == "FAILED"
    assert db_session.get(Certificate, uuid.UUID(cert2["id"])).status == CertificateStatus.PENDING_BLOCKCHAIN_REGISTRATION

    # 19. Background transaction monitoring after simulated backend restart
    tx_hash_2 = _send_contract_tx(
        w3,
        DEV_INST1_ACCT,
        contract.functions.registerCertificate(
            Web3.keccak(text=cert2["certificate_code"]),
            bytes.fromhex(cert2["document_hash_sha256"]),
        ),
    )
    # Insert pre-restart SUBMITTED row with raw receipt already mined
    db_session.add(
        BlockchainTransaction(
            transaction_type=BlockchainTransactionType.REGISTER_CERTIFICATE,
            tx_hash=tx_hash_2,
            certificate_id=uuid.UUID(cert2["id"]),
            institution_id=uuid.UUID(inst_id),
            chain_id=cfg.chain_id,
            network_name=cfg.network_name,
            contract_address=cfg.contract_address,
            sender_wallet=DEV_INST1_ACCT.address,
            on_chain_certificate_id="0x" + Web3.keccak(text=cert2["certificate_code"]).hex().removeprefix("0x"),
            document_hash_bytes32="0x" + cert2["document_hash_sha256"],
            status=BlockchainTransactionStatus.SUBMITTED,
            submitted_at=datetime.now(timezone.utc),
        )
    )
    db_session.commit()
    res_mon = monitor_pending_transactions(db_session)
    assert res_mon["confirmed"] == 1
    db_session.refresh(db_session.get(Certificate, uuid.UUID(cert2["id"])))
    assert db_session.get(Certificate, uuid.UUID(cert2["id"])).status == CertificateStatus.BLOCKCHAIN_REGISTERED

    # 12 & 25. Suspend institution in PostgreSQL + Blockchain -> blocks new registration while preserving existing cert!
    assert (
        client.post(
            f"/api/admin/institutions/{inst_id}/suspend",
            headers=auth_headers(admin_token),
            json={"reason": "Suspension test"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/blockchain/certificates/{cert2['id']}/prepare",
            headers=auth_headers(inst_tok),
        ).status_code
        == 403
    )
    v_after_susp = client.get(f"/api/verifications/public/{cert_code}")
    assert v_after_susp.json()["verification_status"] == "BLOCKCHAIN_REGISTRATION_CONFIRMED"
    assert v_after_susp.json()["institution_status"] == "SUSPENDED"

    # 24. On-chain emergency revocation -> live verification detects CERTIFICATE_REVOKED immediately
    _send_contract_tx(
        w3,
        DEV_ADMIN_ACCT,
        contract.functions.emergencyRevokeCertificate(Web3.keccak(text=cert_code), 5),
    )
    v_after_rev = client.get(f"/api/verifications/public/{cert_code}")
    assert v_after_rev.json()["verification_status"] == "CERTIFICATE_REVOKED"


def test_reconciliation_chain_reset_and_db_failure_recovery(anvil_snapshot_isolation, client, db_session, super_admin_user):
    """Covers tests 27, 28, 29, 30: chain reset detection, stale metadata, DB-behind-chain & post-tx recovery."""
    w3 = anvil_snapshot_isolation
    cfg = load_deployment_config()
    contract = get_contract(w3, cfg)
    admin_token = login_and_get_token(client, super_admin_user.email, "AdminPass123")

    inst_id, inst_tok = _setup_approved_inst(client, admin_token, "P7REC", "rep@p7rec.edu", "REG-P7REC", "Recon Univ")
    _verify_wallet_for_inst(client, inst_tok, DEV_INST2_ACCT)
    assert (
        client.post(
            f"/api/blockchain/admin/institutions/{inst_id}/authorize",
            headers=auth_headers(admin_token),
            json={},
        ).status_code
        == 200
    )

    cert = _create_finalized_cert(client, inst_tok, "REC-01", "Meera Fictional", "meera.rec@example.edu")

    # 30. Simulate tx succeeding on-chain (e.g. Phase 6 demo drift or DB crash after tx) while DB stays PENDING_BLOCKCHAIN_REGISTRATION
    _send_contract_tx(
        w3,
        DEV_INST2_ACCT,
        contract.functions.registerCertificate(
            Web3.keccak(text=cert["certificate_code"]),
            bytes.fromhex(cert["document_hash_sha256"]),
        ),
    )

    # Reconciliation scan detects PHASE6_OR_DB_BEHIND_CHAIN and blocks naive public verification
    rec_resp = client.post("/api/blockchain/admin/reconcile", headers=auth_headers(admin_token))
    assert rec_resp.status_code == 200 and rec_resp.json()["issues_detected"] >= 1
    assert client.get(f"/api/verifications/public/{cert['certificate_code']}").json()["verification_status"] == "VERIFICATION_REQUIRES_RECONCILIATION"

    recs = client.get("/api/blockchain/admin/reconciliations?status_filter=OPEN", headers=auth_headers(admin_token)).json()
    assert any(r["issue_type"] == "PHASE6_OR_DB_BEHIND_CHAIN" for r in recs)

    # 27 & 28. Stale deployment / chain reset detection when persisted deployment_block_hash differs
    dep = db_session.scalar(select(BlockchainDeployment).where(BlockchainDeployment.is_active.is_(True)))
    assert dep is not None
    dep.deployment_block_hash = "0x" + "1" * 64
    db_session.commit()

    health_reset = client.get("/api/blockchain/admin/health", headers=auth_headers(admin_token)).json()
    assert health_reset["chain_reset_detected"] is True
    assert health_reset["deployment_identity_valid"] is False
    assert health_reset["status_label"] == "RECONCILIATION_REQUIRED"

    open_dep_rec = db_session.scalar(
        select(BlockchainReconciliationRecord).where(
            BlockchainReconciliationRecord.issue_type == "CHAIN_RESET_OR_STALE_DEPLOYMENT",
            BlockchainReconciliationRecord.status == "OPEN",
        )
    )
    assert open_dep_rec is not None
