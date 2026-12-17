from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
from typing import Any
from eth_account import Account
from eth_account.messages import encode_defunct
from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from web3 import Web3
from web3.exceptions import Web3Exception

from app.core.config import settings
from app.models.blockchain import (
    BlockchainDeployment,
    BlockchainReconciliationRecord,
    BlockchainTransaction,
)
from app.models.enums import BlockchainTransactionStatus


@dataclass
class DeploymentConfig:
    network_name: str
    chain_id: int
    contract_address: str
    deployment_tx_hash: str | None
    deployment_block_number: int | None
    deployment_block_hash: str | None
    deployed_at: str | None
    abi: list[dict[str, Any]]
    abi_sha256: str


def _normalize_hex32(val: str | bytes | None) -> str | None:
    if val is None:
        return None
    if isinstance(val, (bytes, bytearray)):
        return "0x" + bytes(val).hex().lower()
    s = str(val).strip().lower()
    if not s:
        return None
    return s if s.startswith("0x") else f"0x{s}"


def validate_checksum_address(address: str) -> str:
    cleaned = (address or "").strip()
    if not Web3.is_address(cleaned):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid Ethereum wallet address format.",
        )
    return Web3.to_checksum_address(cleaned)


def encode_certificate_id_hex(certificate_code: str) -> str:
    normalized = (certificate_code or "").strip()
    if not normalized:
        raise ValueError("certificate_code cannot be empty")
    return _normalize_hex32(Web3.keccak(text=normalized))


def sha256_hex_to_bytes32(sha256_hex: str) -> bytes:
    cleaned = (sha256_hex or "").strip().lower().removeprefix("0x")
    if len(cleaned) != 64:
        raise ValueError("SHA-256 hex digest must be 64 characters")
    return bytes.fromhex(cleaned)


def sha256_hex_to_0x(sha256_hex: str) -> str:
    cleaned = (sha256_hex or "").strip().lower().removeprefix("0x")
    if len(cleaned) != 64:
        raise ValueError("SHA-256 hex digest must be 64 characters")
    return f"0x{cleaned}"


def verify_eip191_signature(*, message: str, signature: str, expected_address: str) -> bool:
    try:
        checksum_expected = Web3.to_checksum_address(expected_address)
        encoded = encode_defunct(text=message)
        recovered = Account.recover_message(encoded, signature=signature)
        return Web3.to_checksum_address(recovered) == checksum_expected
    except Exception:
        return False


def get_web3_client(provider_uri: str | None = None, timeout: int = 5) -> Web3:
    uri = provider_uri or settings.WEB3_PROVIDER_URI
    return Web3(Web3.HTTPProvider(uri, request_kwargs={"timeout": timeout}))


def load_deployment_config() -> DeploymentConfig:
    meta_path = Path(settings.BLOCKCHAIN_DEPLOYMENT_FILE)
    abi_path = Path(settings.BLOCKCHAIN_ABI_FILE)

    meta: dict[str, Any] = {}
    if meta_path.is_file():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))

    if not abi_path.is_file():
        # Try relative to deployment directory if BLOCKCHAIN_ABI_FILE fallback fails
        candidate = meta_path.parent / "CertificateRegistry.abi.json"
        if candidate.is_file():
            abi_path = candidate

    if not abi_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Contract ABI metadata file is missing.",
        )

    abi_raw = abi_path.read_bytes()
    abi = json.loads(abi_raw.decode("utf-8"))
    abi_sha256 = hashlib.sha256(abi_raw).hexdigest()

    raw_address = (settings.CONTRACT_ADDRESS or "").strip() or (meta.get("contractAddress") or "").strip()
    if not raw_address or not Web3.is_address(raw_address):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Blockchain contract deployment address is not configured or invalid.",
        )

    return DeploymentConfig(
        network_name=str(meta.get("networkName") or "local"),
        chain_id=int(meta.get("chainId") or settings.CHAIN_ID),
        contract_address=Web3.to_checksum_address(raw_address),
        deployment_tx_hash=_normalize_hex32(meta.get("deploymentTxHash")),
        deployment_block_number=(
            int(meta["deploymentBlockNumber"]) if meta.get("deploymentBlockNumber") is not None else None
        ),
        deployment_block_hash=_normalize_hex32(meta.get("deploymentBlockHash")),
        deployed_at=meta.get("deployedAt"),
        abi=abi,
        abi_sha256=abi_sha256,
    )


def get_contract(w3: Web3, cfg: DeploymentConfig):
    return w3.eth.contract(address=cfg.contract_address, abi=cfg.abi)


def get_admin_signer_address() -> str | None:
    key = (settings.ADMIN_SIGNER_PRIVATE_KEY or "").strip()
    if not key:
        return None
    try:
        return Web3.to_checksum_address(Account.from_key(key).address)
    except Exception:
        return None


def inspect_blockchain_health(db: Session, *, create_reset_record: bool = False) -> dict[str, Any]:
    pending_cnt = db.scalar(
        select(func.count(BlockchainTransaction.id)).where(
            BlockchainTransaction.status == BlockchainTransactionStatus.SUBMITTED
        )
    ) or 0
    confirming_cnt = db.scalar(
        select(func.count(BlockchainTransaction.id)).where(
            BlockchainTransaction.status == BlockchainTransactionStatus.CONFIRMING
        )
    ) or 0
    confirmed_cnt = db.scalar(
        select(func.count(BlockchainTransaction.id)).where(
            BlockchainTransaction.status == BlockchainTransactionStatus.CONFIRMED
        )
    ) or 0
    failed_cnt = db.scalar(
        select(func.count(BlockchainTransaction.id)).where(
            BlockchainTransaction.status == BlockchainTransactionStatus.FAILED
        )
    ) or 0
    open_rec_cnt = db.scalar(
        select(func.count(BlockchainReconciliationRecord.id)).where(
            BlockchainReconciliationRecord.status == "OPEN"
        )
    ) or 0

    admin_addr = get_admin_signer_address()

    try:
        cfg = load_deployment_config()
    except HTTPException as exc:
        return {
            "rpc_connected": False,
            "expected_chain_id": settings.CHAIN_ID,
            "actual_chain_id": None,
            "chain_id_match": False,
            "network_name": "unconfigured",
            "contract_address": None,
            "deployment_block_number": None,
            "deployment_block_hash": None,
            "deployment_tx_hash": None,
            "bytecode_present": False,
            "deployment_identity_valid": False,
            "stale_metadata_detected": True,
            "chain_reset_detected": False,
            "latest_block_number": None,
            "admin_signer_configured": bool(admin_addr),
            "admin_signer_address": admin_addr,
            "monitor_running": True,
            "pending_transactions": pending_cnt,
            "confirming_transactions": confirming_cnt,
            "confirmed_transactions": confirmed_cnt,
            "failed_transactions": failed_cnt,
            "open_reconciliations": open_rec_cnt,
            "status_label": "UNCONFIGURED",
            "message": exc.detail,
            "block_explorer_base_url": settings.BLOCK_EXPLORER_BASE_URL or None,
        }

    w3 = get_web3_client()
    try:
        if not w3.is_connected():
            raise Web3Exception("RPC endpoint did not respond")
        actual_chain_id = int(w3.eth.chain_id)
        latest_block = int(w3.eth.block_number)
    except Exception as exc:
        return {
            "rpc_connected": False,
            "expected_chain_id": settings.CHAIN_ID,
            "actual_chain_id": None,
            "chain_id_match": False,
            "network_name": cfg.network_name,
            "contract_address": cfg.contract_address,
            "deployment_block_number": cfg.deployment_block_number,
            "deployment_block_hash": cfg.deployment_block_hash,
            "deployment_tx_hash": cfg.deployment_tx_hash,
            "bytecode_present": False,
            "deployment_identity_valid": False,
            "stale_metadata_detected": False,
            "chain_reset_detected": False,
            "latest_block_number": None,
            "admin_signer_configured": bool(admin_addr),
            "admin_signer_address": admin_addr,
            "monitor_running": True,
            "pending_transactions": pending_cnt,
            "confirming_transactions": confirming_cnt,
            "confirmed_transactions": confirmed_cnt,
            "failed_transactions": failed_cnt,
            "open_reconciliations": open_rec_cnt,
            "status_label": "UNAVAILABLE",
            "message": f"Blockchain RPC temporarily unavailable: {exc}",
            "block_explorer_base_url": settings.BLOCK_EXPLORER_BASE_URL or None,
        }

    chain_match = actual_chain_id == settings.CHAIN_ID and actual_chain_id == cfg.chain_id
    bytecode = w3.eth.get_code(cfg.contract_address)
    bytecode_present = len(bytecode) > 0

    stale_metadata = False
    chain_reset_detected = False
    deployment_valid = False
    msg_parts: list[str] = []

    if not chain_match:
        msg_parts.append(f"Chain ID mismatch (expected {settings.CHAIN_ID}, connected {actual_chain_id}).")

    if not bytecode_present:
        stale_metadata = True
        msg_parts.append(f"No contract bytecode found at {cfg.contract_address}.")

    # Verify deployment block hash and tx identity (never rely on chainId+address alone)
    if bytecode_present and cfg.deployment_block_number is not None and cfg.deployment_block_hash:
        try:
            blk = w3.eth.get_block(cfg.deployment_block_number)
            observed_blk_hash = _normalize_hex32(blk["hash"])
            if observed_blk_hash != cfg.deployment_block_hash:
                chain_reset_detected = True
                stale_metadata = True
                msg_parts.append("Deployment block hash mismatch detected (possible blockchain reset or different chain history).")
            elif cfg.deployment_tx_hash:
                receipt = w3.eth.get_transaction_receipt(cfg.deployment_tx_hash)
                rcpt_addr = Web3.to_checksum_address(receipt["contractAddress"]) if receipt.get("contractAddress") else None
                if receipt.get("status") != 1 or rcpt_addr != cfg.contract_address:
                    stale_metadata = True
                    msg_parts.append("Deployment transaction receipt does not match configured contract address.")
                else:
                    deployment_valid = chain_match
        except Exception:
            chain_reset_detected = True
            stale_metadata = True
            msg_parts.append("Configured deployment block or deployment transaction is missing on this node.")
    elif bytecode_present:
        # When explicit CONTRACT_ADDRESS override has no deployment block metadata, verify contract responds to view call
        try:
            contract = get_contract(w3, cfg)
            contract.functions.DEFAULT_ADMIN_ROLE().call()
            deployment_valid = chain_match
        except Exception:
            stale_metadata = True
            msg_parts.append("Contract interface validation failed at configured address.")

    # Cross-check against persisted active BlockchainDeployment record in PostgreSQL
    active_dep = db.scalar(
        select(BlockchainDeployment)
        .where(BlockchainDeployment.is_active.is_(True))
        .order_by(BlockchainDeployment.created_at.desc())
    )
    if active_dep and cfg.deployment_block_hash:
        if (
            active_dep.contract_address != cfg.contract_address
            or active_dep.deployment_block_hash != cfg.deployment_block_hash
            or active_dep.chain_id != cfg.chain_id
        ):
            chain_reset_detected = True
            msg_parts.append("Active deployment metadata differs from previously recorded PostgreSQL deployment identity.")
            deployment_valid = False
    elif deployment_valid and not active_dep and cfg.deployment_tx_hash and cfg.deployment_block_hash:
        # Register validated initial deployment identity in PostgreSQL
        existing_exact = db.scalar(
            select(BlockchainDeployment).where(
                BlockchainDeployment.chain_id == cfg.chain_id,
                BlockchainDeployment.contract_address == cfg.contract_address,
                BlockchainDeployment.deployment_block_hash == cfg.deployment_block_hash,
            )
        )
        if not existing_exact:
            db.add(
                BlockchainDeployment(
                    network_name=cfg.network_name,
                    chain_id=cfg.chain_id,
                    contract_address=cfg.contract_address,
                    deployment_tx_hash=cfg.deployment_tx_hash,
                    deployment_block_number=cfg.deployment_block_number or 0,
                    deployment_block_hash=cfg.deployment_block_hash,
                    deployed_at_iso=cfg.deployed_at,
                    abi_hash_sha256=cfg.abi_sha256,
                    is_active=True,
                    status="ACTIVE",
                )
            )
            db.commit()

    if create_reset_record and (chain_reset_detected or (not bytecode_present and active_dep)):
        existing_open = db.scalar(
            select(BlockchainReconciliationRecord).where(
                BlockchainReconciliationRecord.entity_type == "deployment",
                BlockchainReconciliationRecord.issue_type == "CHAIN_RESET_OR_STALE_DEPLOYMENT",
                BlockchainReconciliationRecord.status == "OPEN",
            )
        )
        if not existing_open:
            db.add(
                BlockchainReconciliationRecord(
                    entity_type="deployment",
                    issue_type="CHAIN_RESET_OR_STALE_DEPLOYMENT",
                    severity="CRITICAL",
                    status="OPEN",
                    expected_state_json={
                        "contract_address": active_dep.contract_address if active_dep else cfg.contract_address,
                        "deployment_block_hash": active_dep.deployment_block_hash if active_dep else cfg.deployment_block_hash,
                    },
                    observed_state_json={
                        "bytecode_present": bytecode_present,
                        "actual_chain_id": actual_chain_id,
                        "latest_block_number": latest_block,
                        "message": "; ".join(msg_parts),
                    },
                )
            )
            db.commit()
            open_rec_cnt += 1

    status_label = "HEALTHY" if deployment_valid else ("RECONCILIATION_REQUIRED" if chain_reset_detected else "DEGRADED")
    return {
        "rpc_connected": True,
        "expected_chain_id": settings.CHAIN_ID,
        "actual_chain_id": actual_chain_id,
        "chain_id_match": chain_match,
        "network_name": cfg.network_name,
        "contract_address": cfg.contract_address,
        "deployment_block_number": cfg.deployment_block_number,
        "deployment_block_hash": cfg.deployment_block_hash,
        "deployment_tx_hash": cfg.deployment_tx_hash,
        "bytecode_present": bytecode_present,
        "deployment_identity_valid": deployment_valid,
        "stale_metadata_detected": stale_metadata,
        "chain_reset_detected": chain_reset_detected,
        "latest_block_number": latest_block,
        "admin_signer_configured": bool(admin_addr),
        "admin_signer_address": admin_addr,
        "monitor_running": True,
        "pending_transactions": pending_cnt,
        "confirming_transactions": confirming_cnt,
        "confirmed_transactions": confirmed_cnt,
        "failed_transactions": failed_cnt,
        "open_reconciliations": open_rec_cnt,
        "status_label": status_label,
        "message": "Blockchain RPC, contract bytecode, and deployment identity verified."
        if deployment_valid
        else " ".join(msg_parts),
        "block_explorer_base_url": settings.BLOCK_EXPLORER_BASE_URL or None,
    }


def read_on_chain_certificate(
    w3: Web3,
    contract,
    certificate_code: str,
    candidate_sha256_hex: str | None = None,
) -> dict[str, Any]:
    cert_id_bytes32 = Web3.keccak(text=certificate_code.strip())
    hash_bytes = sha256_hex_to_bytes32(candidate_sha256_hex) if candidate_sha256_hex else b"\x00" * 32
    exists, hash_matches, is_revoked, status_str, issuer, issued_at, revoked_at, reason_code, issuer_auth = (
        contract.functions.verifyCertificate(cert_id_bytes32, hash_bytes).call()
    )
    record = contract.functions.getCertificate(cert_id_bytes32).call()
    return {
        "exists": bool(exists),
        "hash_matches": bool(hash_matches),
        "is_revoked": bool(is_revoked),
        "verification_status": str(status_str),
        "issuer": Web3.to_checksum_address(issuer) if int(issuer, 16) != 0 else None,
        "issued_at": int(issued_at),
        "revoked_at": int(revoked_at),
        "revocation_reason_code": int(reason_code),
        "issuer_currently_authorized": bool(issuer_auth),
        "on_chain_document_hash": _normalize_hex32(record[1]),
        "on_chain_certificate_id": _normalize_hex32(cert_id_bytes32),
    }


def send_admin_contract_tx(*, w3: Web3, cfg: DeploymentConfig, contract_fn) -> dict[str, Any]:
    key = (settings.ADMIN_SIGNER_PRIVATE_KEY or "").strip()
    if not key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Backend administrative signer is not configured. Submit transaction via MetaMask and supply tx_hash.",
        )

    account = Account.from_key(key)
    sender = Web3.to_checksum_address(account.address)
    nonce = w3.eth.get_transaction_count(sender, "pending")
    gas_estimate = contract_fn.estimate_gas({"from": sender})
    gas_price = w3.eth.gas_price

    tx_params = contract_fn.build_transaction(
        {
            "from": sender,
            "nonce": nonce,
            "chainId": cfg.chain_id,
            "gas": int(gas_estimate * 1.2),
            "gasPrice": gas_price,
        }
    )
    signed = account.sign_transaction(tx_params)
    raw_bytes = getattr(signed, "raw_transaction", None) or getattr(signed, "rawTransaction")
    tx_hash_bytes = w3.eth.send_raw_transaction(raw_bytes)
    tx_hash_hex = _normalize_hex32(tx_hash_bytes)

    return {
        "tx_hash": tx_hash_hex,
        "sender_wallet": sender,
        "nonce": nonce,
        "gas_estimate": int(gas_estimate),
    }
