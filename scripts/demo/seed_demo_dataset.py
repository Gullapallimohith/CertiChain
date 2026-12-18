#!/usr/bin/env python3
"""
Reproducible Fictional Demonstration Dataset Seeder for CertiChain (Phase 10).
Executes real FastAPI API calls, real ReportLab PDF generation, real PostgreSQL
persistence, and real Ethereum (Anvil) smart contract transactions.
Zero fake transaction hashes; ephemeral session passwords are generated at runtime.
"""

from datetime import date
import io
import json
import os
import secrets
import sys
import urllib.error
import urllib.request

from eth_account import Account
from eth_account.messages import encode_defunct
from web3 import Web3

ROOT_API = os.environ.get("DEMO_API_URL", "http://127.0.0.1:8000")
WEB3_URI = os.environ.get("DEMO_WEB3_URI", "http://blockchain:8545")
DEPLOY_FILE = os.environ.get("DEMO_DEPLOY_FILE", "/app/blockchain-meta/latest.json")
ABI_FILE = os.environ.get("DEMO_ABI_FILE", "/app/blockchain-meta/CertificateRegistry.abi.json")

Account.enable_unaudited_hdwallet_features()
MNEMONIC = "test test test test test test test test test test test junk"
FUNDER_ACCT = Account.from_mnemonic(MNEMONIC, account_path="m/44'/60'/0'/0/0")


def _api(method: str, path: str, token: str | None = None, payload: dict | None = None) -> dict:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(f"{ROOT_API}{path}", data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _multipart(path: str, token: str, fields: dict[str, str], file_field: str, filename: str, content: bytes, mime: str) -> dict:
    boundary = f"----CertiChainDemo{secrets.token_hex(8)}"
    body = bytearray()
    for k, v in fields.items():
        body.extend(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode("utf-8"))
    body.extend(
        (
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"{file_field}\"; filename=\"{filename}\"\r\n"
            f"Content-Type: {mime}\r\n\r\n"
        ).encode("utf-8")
    )
    body.extend(content)
    body.extend(f"\r\n--{boundary}--\r\n".encode("utf-8"))
    req = urllib.request.Request(
        f"{ROOT_API}{path}",
        data=bytes(body),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _send_contract_tx(w3: Web3, acct, fn_call) -> str:
    tx = fn_call.build_transaction(
        {
            "from": acct.address,
            "nonce": w3.eth.get_transaction_count(acct.address, "pending"),
            "chainId": w3.eth.chain_id,
            "gas": 400000,
            "gasPrice": w3.eth.gas_price,
        }
    )
    signed = acct.sign_transaction(tx)
    raw_hash = w3.eth.send_raw_transaction(signed.raw_transaction).hex()
    tx_hash = raw_hash if raw_hash.startswith("0x") else f"0x{raw_hash}"
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash)
    assert receipt["status"] == 1
    return tx_hash


def main() -> None:
    tag = secrets.token_hex(2).upper()
    admin_email = f"demo.admin.{tag.lower()}@certichain.org"
    admin_pass = f"DemoAdm!{secrets.token_hex(4)}"
    inst_pass = f"DemoInst!{secrets.token_hex(4)}"
    stu_pass = f"DemoStu!{secrets.token_hex(4)}"
    emp_pass = f"DemoEmp!{secrets.token_hex(4)}"

    # Create ephemeral Demo Super Admin via CLI helper cleanly
    sys.path.insert(0, "/app")
    from app.core.cli import create_super_admin

    create_super_admin(admin_email, f"Demo Super Admin {tag}", admin_pass)
    admin_tok = _api("POST", "/api/auth/login", payload={"email": admin_email, "password": admin_pass})["access_token"]

    # 1. Approved institution + wallet + on-chain authorization
    approved_email = f"registrar.approved.{tag.lower()}@horizon-demo.edu"
    app_reg = _api(
        "POST",
        "/api/auth/register-institution",
        payload={
            "institution_name": f"Horizon Demo Institute of Technology {tag}",
            "institution_code": f"HDT{tag}",
            "registration_number": f"DEMO-REG-A-{tag}",
            "institution_type": "University",
            "country": "India",
            "official_domain": "horizon-demo.edu",
            "rep_full_name": "Dr. Arvind Kulkarni",
            "rep_designation": "Chief Registrar",
            "rep_email": approved_email,
            "rep_phone": "+919870001001",
            "password": inst_pass,
            "accreditation_disclaimer_accepted": True,
        },
    )
    app_id = app_reg["institution_id"]
    app_tok = app_reg["access_token"]
    _api("POST", f"/api/admin/institutions/{app_id}/approve", token=admin_tok, payload={"reason": "Demo approved onboarding"})

    # 2. Pending institution
    pend_email = f"registrar.pending.{tag.lower()}@summit-demo.edu"
    pend_reg = _api(
        "POST",
        "/api/auth/register-institution",
        payload={
            "institution_name": f"Summit Demo College {tag}",
            "institution_code": f"SDC{tag}",
            "registration_number": f"DEMO-REG-P-{tag}",
            "institution_type": "College",
            "country": "India",
            "official_domain": "summit-demo.edu",
            "rep_full_name": "Prof. Sneha Nair",
            "rep_designation": "Registrar",
            "rep_email": pend_email,
            "rep_phone": "+919870001002",
            "password": inst_pass,
            "accreditation_disclaimer_accepted": True,
        },
    )

    # 3. Suspended institution
    susp_email = f"registrar.suspended.{tag.lower()}@beacon-demo.edu"
    susp_reg = _api(
        "POST",
        "/api/auth/register-institution",
        payload={
            "institution_name": f"Beacon Demo Academy {tag}",
            "institution_code": f"BDA{tag}",
            "registration_number": f"DEMO-REG-S-{tag}",
            "institution_type": "Academy",
            "country": "India",
            "official_domain": "beacon-demo.edu",
            "rep_full_name": "Mr. Vikram Joshi",
            "rep_designation": "Director",
            "rep_email": susp_email,
            "rep_phone": "+919870001003",
            "password": inst_pass,
            "accreditation_disclaimer_accepted": True,
        },
    )
    susp_id = susp_reg["institution_id"]
    _api("POST", f"/api/admin/institutions/{susp_id}/approve", token=admin_tok, payload={"reason": "Initial approval"})
    _api("POST", f"/api/admin/institutions/{susp_id}/suspend", token=admin_tok, payload={"reason": "Demo suspension showcase"})

    # Fund & bind fresh Anvil wallet for approved institution
    w3 = Web3(Web3.HTTPProvider(WEB3_URI))
    inst_wallet = Account.create()
    fund_tx = {
        "from": FUNDER_ACCT.address,
        "to": inst_wallet.address,
        "value": w3.to_wei(1.0, "ether"),
        "nonce": w3.eth.get_transaction_count(FUNDER_ACCT.address, "pending"),
        "chainId": w3.eth.chain_id,
        "gas": 21000,
        "gasPrice": w3.eth.gas_price,
    }
    raw_fund = FUNDER_ACCT.sign_transaction(fund_tx)
    f_hash = w3.eth.send_raw_transaction(raw_fund.raw_transaction).hex()
    w3.eth.wait_for_transaction_receipt(f_hash if f_hash.startswith("0x") else f"0x{f_hash}")

    chal = _api("POST", "/api/blockchain/wallet/challenge", token=app_tok, payload={"wallet_address": inst_wallet.address})
    sig = inst_wallet.sign_message(encode_defunct(text=chal["challenge_message"])).signature.hex()
    _api("POST", "/api/blockchain/wallet/verify", token=app_tok, payload={"challenge_id": chal["challenge_id"], "signature": sig})
    _api("POST", f"/api/blockchain/admin/institutions/{app_id}/authorize", token=admin_tok, payload={"reason": "Demo wallet auth"})

    # Register student & employer accounts
    stu_email = f"ananya.demo.{tag.lower()}@example.edu"
    _api(
        "POST",
        "/api/auth/register",
        payload={"full_name": "Ananya Demo Verma", "email": stu_email, "password": stu_pass, "role": "STUDENT"},
    )
    stu_tok = _api("POST", "/api/auth/login", payload={"email": stu_email, "password": stu_pass})["access_token"]

    emp_email = f"hr.demo.{tag.lower()}@employer-demo.com"
    _api(
        "POST",
        "/api/auth/register",
        payload={"full_name": "Rohan Demo HR", "email": emp_email, "password": emp_pass, "role": "EMPLOYER"},
    )

    # Create 3 fictional students + link Ananya
    stu1 = _api(
        "POST",
        "/api/students",
        token=app_tok,
        payload={
            "full_name": "Ananya Demo Verma",
            "registration_number": f"HDT-{tag}-01",
            "email": stu_email,
            "department": "Computer Science",
            "program": "B.Tech CSE",
            "graduation_year": 2026,
        },
    )
    inv = _api("POST", f"/api/students/{stu1['id']}/send-link-invite", token=app_tok)
    _api(
        "POST",
        "/api/students/verify-link",
        token=stu_tok,
        payload={"token": inv["verification_token"], "registration_number": stu1["registration_number"]},
    )

    stu2 = _api(
        "POST",
        "/api/students",
        token=app_tok,
        payload={
            "full_name": "Karthik Demo Menon",
            "registration_number": f"HDT-{tag}-02",
            "email": f"karthik.{tag.lower()}@example.edu",
            "department": "Cybersecurity",
            "program": "M.Tech Information Security",
            "graduation_year": 2026,
        },
    )

    # Load contract helper for real txs
    dep = json.loads(open(DEPLOY_FILE, encoding="utf-8").read())
    abi = json.loads(open(ABI_FILE, encoding="utf-8").read())
    contract = w3.eth.contract(address=Web3.to_checksum_address(dep["contractAddress"]), abi=abi)

    # Completed Bulk Batch (2 certificates) + anchor both on-chain + revoke 2nd
    batch = _api(
        "POST",
        "/api/batches/from-directory",
        token=app_tok,
        payload={
            "student_ids": [stu1["id"], stu2["id"]],
            "config": {
                "certificate_type": "DEGREE",
                "template_id": "classic_university",
                "certificate_title": "Bachelor / Master Honours Degree",
                "degree_or_course_override": "Computer Science & Security",
                "issue_date": str(date.today()),
                "signatory_name": "Dr. Arvind Kulkarni",
                "signatory_designation": "Chief Registrar",
            },
            "queue_immediately": True,
        },
    )
    _api("POST", f"/api/batches/{batch['id']}/process-now", token=app_tok)
    prep_b = _api("POST", f"/api/batches/{batch['id']}/blockchain/prepare", token=app_tok)
    subs = []
    for item in prep_b["eligible_items"]:
        txh = _send_contract_tx(
            w3,
            inst_wallet,
            contract.functions.registerCertificate(
                Web3.to_bytes(hexstr=item["on_chain_certificate_id"]),
                Web3.to_bytes(hexstr=item["document_hash_bytes32"]),
            ),
        )
        subs.append(
            {
                "certificate_id": item["certificate_id"],
                "tx_hash": txh,
                "sender_wallet": inst_wallet.address,
            }
        )
    _api("POST", f"/api/batches/{batch['id']}/blockchain/submit-txs", token=app_tok, payload={"transactions": subs})

    verified_cert_code = prep_b["eligible_items"][0]["certificate_code"]
    revoked_cert_code = prep_b["eligible_items"][1]["certificate_code"]
    revoked_cert_id = prep_b["eligible_items"][1]["certificate_id"]

    # Revoke certificate 2 on-chain
    rev = _api(
        "POST",
        "/api/revocations",
        token=app_tok,
        payload={
            "certificate_id": revoked_cert_id,
            "reason_code": "ACADEMIC_CORRECTION",
            "reason": "Demo revocation showcase for public & student transparency.",
        },
    )
    rev_prep = _api("POST", f"/api/revocations/{rev['id']}/prepare-tx", token=app_tok)
    rev_txh = _send_contract_tx(
        w3,
        inst_wallet,
        contract.functions.revokeCertificate(
            Web3.to_bytes(hexstr=rev_prep["on_chain_certificate_id"]),
            int(rev_prep["reason_code_uint8"]),
        ),
    )
    _api("POST", f"/api/revocations/{rev['id']}/submit-tx", token=app_tok, payload={"tx_hash": rev_txh, "sender_wallet": inst_wallet.address})

    # Legacy 1: Pending review
    leg_pend = _multipart(
        "/api/legacy/requests",
        stu_tok,
        {
            "target_institution_id": app_id,
            "claimed_student_name": "Ananya Demo Verma",
            "claimed_registration_number": f"OLD-{tag}-101",
            "claimed_institution_name": f"Horizon Demo Institute of Technology {tag}",
            "certificate_type": "DIPLOMA",
            "claimed_degree_or_course": "Diploma in Embedded Systems",
            "claimed_department": "Electronics",
            "claimed_graduation_year": "2018",
            "original_certificate_number": f"OLD-DIP-{tag}-1",
        },
        "certificate_pdf",
        "legacy_pending.pdf",
        f"%PDF-1.4\n1 0 obj <<>> endobj\n%%DemoLegacyPending-{tag}\n%%EOF\n".encode("utf-8"),
        "application/pdf",
    )

    # Legacy 2: Approved & Anchored On-Chain
    leg_chain = _multipart(
        "/api/legacy/requests",
        stu_tok,
        {
            "target_institution_id": app_id,
            "claimed_student_name": "Ananya Demo Verma",
            "claimed_registration_number": f"OLD-{tag}-102",
            "claimed_institution_name": f"Horizon Demo Institute of Technology {tag}",
            "certificate_type": "DEGREE",
            "claimed_degree_or_course": "B.Sc Computer Applications",
            "claimed_department": "Computer Science",
            "claimed_graduation_year": "2017",
            "original_certificate_number": f"OLD-BSC-{tag}-2",
        },
        "certificate_pdf",
        "legacy_anchored.pdf",
        f"%PDF-1.4\n1 0 obj <<>> endobj\n%%DemoLegacyAnchored-{tag}\n%%EOF\n".encode("utf-8"),
        "application/pdf",
    )
    _api("POST", f"/api/legacy/institution/requests/{leg_chain['id']}/approve", token=app_tok, payload={"remarks": "Matched historical ledger"})
    lp = _api("POST", f"/api/legacy/institution/requests/{leg_chain['id']}/blockchain/prepare", token=app_tok)
    l_txh = _send_contract_tx(
        w3,
        inst_wallet,
        contract.functions.registerCertificate(
            Web3.to_bytes(hexstr=lp["on_chain_certificate_id"]),
            Web3.to_bytes(hexstr=lp["document_hash_bytes32"]),
        ),
    )
    _api("POST", f"/api/legacy/institution/requests/{leg_chain['id']}/blockchain/submit-tx", token=app_tok, payload={"tx_hash": l_txh, "sender_wallet": inst_wallet.address})

    # Trigger one public lookup so verification analytics reflect activity
    _api("GET", f"/api/verifications/public/{verified_cert_code}")

    print(
        json.dumps(
            {
                "demo_tag": tag,
                "accounts": {
                    "super_admin": {"email": admin_email, "password": admin_pass},
                    "approved_institution": {"email": approved_email, "password": inst_pass, "institution_id": app_id},
                    "pending_institution": {"email": pend_email, "password": inst_pass, "institution_id": pend_reg["institution_id"]},
                    "suspended_institution": {"email": susp_email, "password": inst_pass, "institution_id": susp_id},
                    "student": {"email": stu_email, "password": stu_pass},
                    "employer": {"email": emp_email, "password": emp_pass},
                },
                "records": {
                    "verified_certificate_code": verified_cert_code,
                    "revoked_certificate_code": revoked_cert_code,
                    "revocation_tx_hash": rev_txh,
                    "legacy_pending_code": leg_pend["request_code"],
                    "legacy_anchored_code": leg_chain["request_code"],
                    "legacy_tx_hash": l_txh,
                    "bulk_batch_code": batch["batch_code"],
                },
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
