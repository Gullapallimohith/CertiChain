from datetime import datetime, timedelta, timezone
import hashlib
import secrets
import uuid
from fastapi import HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from web3 import Web3
from web3.exceptions import TransactionNotFound
from web3.logs import DISCARD

from app.core.config import settings
from app.models.batch import CertificateIssuanceBatchItem
from app.models.blockchain import (
    BlockchainReconciliationRecord,
    BlockchainTransaction,
    InstitutionWallet,
    WalletOwnershipChallenge,
)
from app.models.certificate import Certificate
from app.models.enums import (
    BatchItemStatus,
    BlockchainTransactionStatus,
    BlockchainTransactionType,
    CertificateStatus,
    CredentialOrigin,
    InstitutionBlockchainAuthStatus,
    InstitutionStatus,
    NotificationType,
    RevocationRequestStatus,
    VerificationRequestStatus,
)
from app.models.institution import Institution, InstitutionRepresentative
from app.models.revocation import CertificateRevocation, RevocationReviewHistory
from app.models.student import Student
from app.models.user import User
from app.models.verification_request import (
    CertificateVerificationRequest,
    LegacyVerificationAuditLog,
)
from app.services.audit_service import record_audit_log
from app.services.blockchain_client import (
    _normalize_hex32,
    encode_certificate_id_hex,
    get_contract,
    get_web3_client,
    inspect_blockchain_health,
    load_deployment_config,
    read_on_chain_certificate,
    send_admin_contract_tx,
    sha256_hex_to_0x,
    sha256_hex_to_bytes32,
    validate_checksum_address,
    verify_eip191_signature,
)
from app.services.notification_service import create_notification

DEV_MNEMONIC_ADDRESSES = {
    "0xf39fd6e51aad88f6f4ce6ab8827279cfffb92266",
    "0x70997970c51812dc3a010c7d01b50e0d17dc79c8",
    "0x3c44cdddb6a900fa2b585dd299e03d12fa4293bc",
    "0x90f79bf6eb2c4f870365e785982e1f101e93b906",
    "0x15d34aaf54267db7d7c367839aaf71a00a2c6a65",
    "0x9965507d1a55bcc2695c58ba16fb37d819b0a4dc",
    "0x976ea74026e726554db657fa54763abd0c3a0aa9",
    "0x14dc79964da2c08b23698b3d3cc7ca32193d9955",
    "0x23618e81e3f5cdf7f54c3d65f7fb0abf5b21e8f4",
    "0xa0ee7a142d267c1f36714e4a8f75612f20a79720",
}


def create_wallet_challenge(
    db: Session,
    *,
    institution: Institution,
    actor_user: User,
    wallet_address: str,
    is_change_request: bool = False,
    change_reason: str | None = None,
    request: Request | None = None,
) -> WalletOwnershipChallenge:
    checksum_addr = validate_checksum_address(wallet_address)

    if institution.status == InstitutionStatus.SUSPENDED:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Suspended institutions cannot associate or rotate issuing wallets.",
        )

    existing_other = db.scalar(
        select(InstitutionWallet).where(
            InstitutionWallet.wallet_address == checksum_addr,
            InstitutionWallet.is_active.is_(True),
            InstitutionWallet.institution_id != institution.id,
        )
    )
    if existing_other:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This wallet address is already registered to another institution.",
        )

    if is_change_request and (not change_reason or len(change_reason.strip()) < 5):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A change reason (at least 5 characters) is required for wallet rotation.",
        )

    nonce = secrets.token_hex(24)
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=settings.WALLET_CHALLENGE_TTL_MINUTES)

    message = (
        f"CertiChain Wallet Ownership Verification\n"
        f"Institution: {institution.name} ({institution.institution_code})\n"
        f"Wallet: {checksum_addr}\n"
        f"Chain ID: {settings.CHAIN_ID}\n"
        f"Nonce: {nonce}\n"
        f"Action: {'WALLET_CHANGE' if is_change_request else 'WALLET_REGISTRATION'}\n"
        f"Expires At: {expires_at.isoformat()}"
    )

    challenge = WalletOwnershipChallenge(
        institution_id=institution.id,
        requested_by_user_id=actor_user.id,
        wallet_address=checksum_addr,
        nonce=nonce,
        challenge_message=message,
        chain_id=settings.CHAIN_ID,
        is_change_request=is_change_request,
        change_reason=change_reason.strip() if change_reason else None,
        expires_at=expires_at,
        consumed=False,
    )
    db.add(challenge)
    if is_change_request:
        record_audit_log(
            db,
            action="WALLET_CHANGE_CHALLENGE_REQUESTED",
            entity_type="institution",
            entity_id=institution.id,
            actor_user_id=actor_user.id,
            actor_role=actor_user.role.value,
            metadata={"wallet_address": checksum_addr},
            request=request,
        )
    db.commit()
    db.refresh(challenge)
    return challenge


def verify_wallet_challenge(
    db: Session,
    *,
    institution: Institution,
    actor_user: User,
    challenge_id: uuid.UUID,
    signature: str,
    request: Request | None = None,
) -> InstitutionWallet:
    challenge = db.scalar(
        select(WalletOwnershipChallenge)
        .where(
            WalletOwnershipChallenge.id == challenge_id,
            WalletOwnershipChallenge.institution_id == institution.id,
        )
        .with_for_update()
    )
    if not challenge:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Wallet ownership challenge not found.")

    if challenge.consumed:
        record_audit_log(
            db,
            action="WALLET_CHALLENGE_REPLAY_REJECTED",
            entity_type="institution",
            entity_id=institution.id,
            actor_user_id=actor_user.id,
            actor_role=actor_user.role.value,
            metadata={"challenge_id": str(challenge_id)},
            request=request,
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This wallet challenge has already been used.")

    now = datetime.now(timezone.utc)
    if challenge.expires_at < now:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Wallet challenge has expired. Request a new challenge.")

    # Verify cryptographic EIP-191 signature BEFORE marking consumed or updating institution wallet
    if not verify_eip191_signature(
        message=challenge.challenge_message,
        signature=signature,
        expected_address=challenge.wallet_address,
    ):
        record_audit_log(
            db,
            action="WALLET_OWNERSHIP_VERIFICATION_FAILED",
            entity_type="institution",
            entity_id=institution.id,
            actor_user_id=actor_user.id,
            actor_role=actor_user.role.value,
            metadata={"wallet_address": challenge.wallet_address, "reason": "invalid_signature"},
            request=request,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Signature verification failed. Ensure the selected wallet signed the exact challenge message.",
        )

    other_active = db.scalar(
        select(InstitutionWallet).where(
            InstitutionWallet.wallet_address == challenge.wallet_address,
            InstitutionWallet.is_active.is_(True),
            InstitutionWallet.institution_id != institution.id,
        )
    )
    if other_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Wallet address is already verified by another institution.",
        )

    # Consume challenge (single-use anti-replay)
    challenge.consumed = True
    challenge.used_at = now
    challenge.signature_hash = hashlib.sha256(signature.encode("utf-8")).hexdigest()

    # Deactivate any prior active wallets on this institution
    prior_wallets = list(
        db.scalars(
            select(InstitutionWallet).where(
                InstitutionWallet.institution_id == institution.id,
                InstitutionWallet.is_active.is_(True),
            )
        )
    )
    wallet_changed = False
    for pw in prior_wallets:
        if pw.wallet_address != challenge.wallet_address:
            wallet_changed = True
            pw.is_active = False
            pw.is_primary = False
            pw.revoked_at = now
        else:
            pw.ownership_verified = True
            pw.verified_at = now
            pw.verified_by_user_id = actor_user.id
            db.flush()
            active_wallet = pw
            break
    else:
        is_dev = challenge.wallet_address.lower() in DEV_MNEMONIC_ADDRESSES
        active_wallet = InstitutionWallet(
            institution_id=institution.id,
            wallet_address=challenge.wallet_address,
            is_primary=True,
            is_active=True,
            ownership_verified=True,
            verified_at=now,
            verified_by_user_id=actor_user.id,
            blockchain_auth_status=InstitutionBlockchainAuthStatus.NOT_AUTHORIZED,
            change_reason=challenge.change_reason,
            is_dev_wallet=is_dev,
        )
        db.add(active_wallet)

    institution.wallet_address = challenge.wallet_address
    institution.wallet_verified = True
    if wallet_changed:
        # New wallet must undergo fresh Super Admin on-chain authorization
        institution.blockchain_authorized = False
        institution.blockchain_suspended = False
        institution.blockchain_auth_tx_hash = None
        institution.blockchain_authorized_at = None

    create_notification(
        db,
        user_id=institution.owner_user_id,
        institution_id=institution.id,
        notification_type=NotificationType.WALLET_OWNERSHIP_VERIFIED,
        title="Institution Wallet Ownership Verified",
        message=(
            f"Cryptographic ownership verified for wallet {challenge.wallet_address}. "
            + (
                "Re-authorization on blockchain by Super Admin is required for the rotated wallet."
                if wallet_changed
                else "Ready for Super Admin blockchain authorization."
            )
        ),
    )

    record_audit_log(
        db,
        action="INSTITUTION_WALLET_CHANGED" if wallet_changed else "INSTITUTION_WALLET_VERIFIED",
        entity_type="institution",
        entity_id=institution.id,
        actor_user_id=actor_user.id,
        actor_role=actor_user.role.value,
        metadata={
            "wallet_address": challenge.wallet_address,
            "is_change_request": challenge.is_change_request,
        },
        request=request,
    )
    db.commit()
    db.refresh(active_wallet)
    return active_wallet


def get_institution_wallets(db: Session, institution_id: uuid.UUID) -> list[InstitutionWallet]:
    return list(
        db.scalars(
            select(InstitutionWallet)
            .where(InstitutionWallet.institution_id == institution_id)
            .order_by(InstitutionWallet.is_active.desc(), InstitutionWallet.created_at.desc())
        )
    )


def _require_healthy_chain(db: Session) -> tuple[Web3, object, dict]:
    health = inspect_blockchain_health(db, create_reset_record=True)
    if not health["rpc_connected"]:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Blockchain RPC node is temporarily unavailable.",
        )
    if not health["chain_id_match"] or not health["bytecode_present"] or not health["deployment_identity_valid"]:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=health["message"] or "Blockchain deployment identity validation failed.",
        )
    cfg = load_deployment_config()
    w3 = get_web3_client()
    contract = get_contract(w3, cfg)
    return w3, contract, cfg, health


def execute_admin_institution_blockchain_action(
    db: Session,
    *,
    institution: Institution,
    action: str,  # AUTHORIZE | SUSPEND | REACTIVATE
    actor_user: User,
    tx_hash: str | None = None,
    reason: str | None = None,
    request: Request | None = None,
) -> BlockchainTransaction:
    active_wallet = db.scalar(
        select(InstitutionWallet).where(
            InstitutionWallet.institution_id == institution.id,
            InstitutionWallet.is_active.is_(True),
            InstitutionWallet.ownership_verified.is_(True),
        )
    )
    if not active_wallet or not institution.wallet_address:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Institution has no cryptographically verified active wallet address.",
        )

    if action == "AUTHORIZE" and institution.status != InstitutionStatus.APPROVED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Institution must be APPROVED in PostgreSQL before blockchain authorization.",
        )
    if action == "REACTIVATE" and institution.status == InstitutionStatus.SUSPENDED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Reactivate the institution in PostgreSQL trust management before reactivating its wallet on-chain.",
        )

    w3, contract, cfg, _health = _require_healthy_chain(db)
    wallet_addr = validate_checksum_address(active_wallet.wallet_address)

    tx_type_map = {
        "AUTHORIZE": BlockchainTransactionType.AUTHORIZE_INSTITUTION,
        "SUSPEND": BlockchainTransactionType.SUSPEND_INSTITUTION,
        "REACTIVATE": BlockchainTransactionType.REACTIVATE_INSTITUTION,
    }
    fn_map = {
        "AUTHORIZE": contract.functions.authorizeInstitution(wallet_addr),
        "SUSPEND": contract.functions.suspendInstitution(wallet_addr),
        "REACTIVATE": contract.functions.reactivateInstitution(wallet_addr),
    }
    tx_type = tx_type_map[action]
    contract_fn = fn_map[action]

    if tx_hash:
        norm_tx = _normalize_hex32(tx_hash)
        try:
            tx_obj = w3.eth.get_transaction(norm_tx)
            sender_wallet = validate_checksum_address(tx_obj["from"])
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Submitted transaction hash not found on configured chain: {exc}",
            )
    else:
        sent = send_admin_contract_tx(w3=w3, cfg=cfg, contract_fn=contract_fn)
        norm_tx = sent["tx_hash"]
        sender_wallet = sent["sender_wallet"]

    tx_row = BlockchainTransaction(
        transaction_type=tx_type,
        tx_hash=norm_tx,
        institution_id=institution.id,
        initiated_by_user_id=actor_user.id,
        chain_id=cfg.chain_id,
        network_name=cfg.network_name,
        contract_address=cfg.contract_address,
        deployment_block_hash=cfg.deployment_block_hash,
        sender_wallet=sender_wallet,
        target_wallet=wallet_addr,
        required_confirmations=settings.REQUIRED_CONFIRMATIONS,
        status=BlockchainTransactionStatus.SUBMITTED,
        submitted_at=datetime.now(timezone.utc),
    )
    if action == "AUTHORIZE":
        active_wallet.blockchain_auth_status = InstitutionBlockchainAuthStatus.PENDING_AUTH
    elif action == "SUSPEND":
        active_wallet.blockchain_auth_status = InstitutionBlockchainAuthStatus.PENDING_SUSPENSION

    db.add(tx_row)
    db.flush()

    poll_and_confirm_transaction(db, tx_row, w3=w3, contract=contract, cfg=cfg)
    record_audit_log(
        db,
        action=f"INSTITUTION_BLOCKCHAIN_{action}",
        entity_type="institution",
        entity_id=institution.id,
        actor_user_id=actor_user.id,
        actor_role=actor_user.role.value,
        metadata={
            "tx_hash": tx_row.tx_hash,
            "wallet_address": wallet_addr,
            "tx_status": tx_row.status.value,
            "reason": reason,
        },
        request=request,
    )
    db.commit()
    db.refresh(tx_row)
    return tx_row


def prepare_certificate_registration(
    db: Session,
    *,
    cert: Certificate,
    institution: Institution,
    actor_user: User,
) -> dict:
    if institution.status != InstitutionStatus.APPROVED or not institution.can_issue_certificates:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only APPROVED institutions with active issuing privileges can register certificates on-chain.",
        )
    if institution.blockchain_suspended:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Institution blockchain authority is suspended.",
        )

    rep = db.scalar(
        select(InstitutionRepresentative).where(
            InstitutionRepresentative.institution_id == institution.id,
            InstitutionRepresentative.user_id == actor_user.id,
        )
    )
    if rep and not rep.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Inactive representatives cannot register certificates.")

    if not institution.wallet_verified or not institution.wallet_address:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Verify institution wallet ownership before blockchain registration.",
        )
    if not institution.blockchain_authorized:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Institution wallet is not yet authorized on the CertificateRegistry smart contract.",
        )
    if cert.status == CertificateStatus.DRAFT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Finalize certificate PDF before blockchain registration.",
        )
    if cert.status in (CertificateStatus.BLOCKCHAIN_REGISTERED, CertificateStatus.REVOKED):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Certificate in status {cert.status.value} cannot be registered again.",
        )
    if cert.reconciliation_required:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Certificate requires administrator reconciliation before blockchain registration.",
        )

    w3, contract, cfg, _health = _require_healthy_chain(db)
    issuer_wallet = validate_checksum_address(institution.wallet_address)
    if not contract.functions.isInstitutionAuthorized(issuer_wallet).call():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Institution wallet is not active on the smart contract. Run reconciliation or Super Admin authorization.",
        )

    on_chain_id = encode_certificate_id_hex(cert.certificate_code)
    doc_hash_0x = sha256_hex_to_0x(cert.document_hash_sha256)
    already_exists = contract.functions.certificateExists(Web3.keccak(text=cert.certificate_code.strip())).call()

    if already_exists:
        # Flag Phase 6 demo drift or prior orphan registration without blindly re-submitting!
        on_chain = read_on_chain_certificate(w3, contract, cert.certificate_code, cert.document_hash_sha256)
        existing_open = db.scalar(
            select(BlockchainReconciliationRecord).where(
                BlockchainReconciliationRecord.certificate_id == cert.id,
                BlockchainReconciliationRecord.status == "OPEN",
            )
        )
        if not existing_open:
            cert.reconciliation_required = True
            db.add(
                BlockchainReconciliationRecord(
                    entity_type="certificate",
                    certificate_id=cert.id,
                    institution_id=institution.id,
                    issue_type="ONCHAIN_RECORD_ALREADY_EXISTS",
                    severity="WARNING",
                    status="OPEN",
                    expected_state_json={"db_status": cert.status.value, "document_hash": cert.document_hash_sha256},
                    observed_state_json=on_chain,
                )
            )
            db.commit()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Certificate identifier already exists on-chain and has been flagged for reconciliation.",
        )

    gas_est = None
    try:
        gas_est = int(
            contract.functions.registerCertificate(
                Web3.keccak(text=cert.certificate_code.strip()),
                sha256_hex_to_bytes32(cert.document_hash_sha256),
            ).estimate_gas({"from": issuer_wallet})
        )
    except Exception:
        gas_est = None

    cert.on_chain_certificate_id = on_chain_id
    db.commit()

    return {
        "certificate_id": cert.id,
        "certificate_code": cert.certificate_code,
        "on_chain_certificate_id": on_chain_id,
        "document_hash_bytes32": doc_hash_0x,
        "contract_address": cfg.contract_address,
        "chain_id": cfg.chain_id,
        "network_name": cfg.network_name,
        "issuer_wallet": issuer_wallet,
        "already_registered_on_chain": False,
        "estimated_gas": gas_est,
        "abi": cfg.abi,
    }


def submit_certificate_tx(
    db: Session,
    *,
    cert: Certificate,
    institution: Institution,
    actor_user: User,
    tx_hash: str,
    sender_wallet: str,
    request: Request | None = None,
) -> BlockchainTransaction:
    if institution.status != InstitutionStatus.APPROVED or institution.blockchain_suspended:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Institution cannot submit blockchain registrations while unapproved or suspended.",
        )

    expected_wallet = validate_checksum_address(institution.wallet_address or "")
    submitted_sender = validate_checksum_address(sender_wallet)
    if submitted_sender != expected_wallet:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Sender wallet does not match the institution's verified issuing wallet.",
        )

    norm_tx = _normalize_hex32(tx_hash)
    w3, contract, cfg, _health = _require_healthy_chain(db)

    # Idempotency: if this exact tx_hash already exists for this cert, refresh/return it
    existing_same = db.scalar(
        select(BlockchainTransaction).where(
            BlockchainTransaction.chain_id == cfg.chain_id,
            BlockchainTransaction.contract_address == cfg.contract_address,
            BlockchainTransaction.tx_hash == norm_tx,
        )
    )
    if existing_same:
        poll_and_confirm_transaction(db, existing_same, w3=w3, contract=contract, cfg=cfg)
        db.commit()
        db.refresh(existing_same)
        return existing_same

    # Verify transaction metadata on-chain matches target contract & sender
    try:
        tx_obj = w3.eth.get_transaction(norm_tx)
    except TransactionNotFound:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transaction hash not found on blockchain node.")

    tx_from = validate_checksum_address(tx_obj["from"])
    tx_to = validate_checksum_address(tx_obj["to"]) if tx_obj.get("to") else None
    if tx_from != expected_wallet or tx_to != cfg.contract_address:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Transaction sender or destination contract address does not match CertiChain expectations.",
        )

    on_chain_id = encode_certificate_id_hex(cert.certificate_code)
    doc_hash_0x = sha256_hex_to_0x(cert.document_hash_sha256)

    tx_row = BlockchainTransaction(
        transaction_type=BlockchainTransactionType.REGISTER_CERTIFICATE,
        tx_hash=norm_tx,
        certificate_id=cert.id,
        institution_id=institution.id,
        initiated_by_user_id=actor_user.id,
        chain_id=cfg.chain_id,
        network_name=cfg.network_name,
        contract_address=cfg.contract_address,
        deployment_block_hash=cfg.deployment_block_hash,
        sender_wallet=expected_wallet,
        on_chain_certificate_id=on_chain_id,
        document_hash_bytes32=doc_hash_0x,
        nonce_used=int(tx_obj.get("nonce", 0)),
        required_confirmations=settings.REQUIRED_CONFIRMATIONS,
        status=BlockchainTransactionStatus.SUBMITTED,
        submitted_at=datetime.now(timezone.utc),
    )
    try:
        db.add(tx_row)
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A blockchain registration transaction is already active or confirmed for this certificate.",
        )

    if cert.credential_origin == CredentialOrigin.LEGACY_INSTITUTION_VERIFIED:
        legacy_req = db.scalar(
            select(CertificateVerificationRequest).where(
                CertificateVerificationRequest.resulting_certificate_id == cert.id
            )
        )
        if legacy_req and legacy_req.status == VerificationRequestStatus.INSTITUTION_VERIFIED:
            prev_status = legacy_req.status.value
            legacy_req.status = VerificationRequestStatus.BLOCKCHAIN_PENDING
            legacy_req.blockchain_tx_hash = norm_tx
            db.add(
                LegacyVerificationAuditLog(
                    verification_request_id=legacy_req.id,
                    actor_user_id=actor_user.id,
                    actor_role=actor_user.role.value,
                    action="LEGACY_BLOCKCHAIN_TX_SUBMITTED",
                    previous_status=prev_status,
                    new_status=VerificationRequestStatus.BLOCKCHAIN_PENDING.value,
                    remarks=f"Blockchain registration transaction submitted: {norm_tx}",
                )
            )

    create_notification(
        db,
        user_id=institution.owner_user_id,
        institution_id=institution.id,
        notification_type=NotificationType.BLOCKCHAIN_TX_SUBMITTED,
        title="Blockchain Transaction Submitted",
        message=f"Registration transaction submitted for {cert.certificate_code} (tx: {norm_tx[:18]}...).",
    )
    record_audit_log(
        db,
        action="CERTIFICATE_BLOCKCHAIN_TX_SUBMITTED",
        entity_type="certificate",
        entity_id=cert.id,
        actor_user_id=actor_user.id,
        actor_role=actor_user.role.value,
        metadata={"certificate_code": cert.certificate_code, "tx_hash": norm_tx},
        request=request,
    )

    # Poll receipt synchronously once (never sets BLOCKCHAIN_REGISTERED unless receipt+event+contract state pass)
    poll_and_confirm_transaction(db, tx_row, w3=w3, contract=contract, cfg=cfg)
    db.commit()
    db.refresh(tx_row)
    return tx_row


def poll_and_confirm_transaction(
    db: Session,
    tx_row: BlockchainTransaction,
    *,
    w3: Web3 | None = None,
    contract=None,
    cfg=None,
) -> BlockchainTransaction:
    if tx_row.status in (
        BlockchainTransactionStatus.CONFIRMED,
        BlockchainTransactionStatus.FAILED,
        BlockchainTransactionStatus.REPLACED,
    ):
        return tx_row

    if not tx_row.tx_hash:
        return tx_row

    if cfg is None:
        cfg = load_deployment_config()
    if w3 is None:
        w3 = get_web3_client()
    if contract is None:
        contract = get_contract(w3, cfg)

    try:
        receipt = w3.eth.get_transaction_receipt(tx_row.tx_hash)
    except TransactionNotFound:
        # Still in mempool (pending)
        if tx_row.submitted_at and (datetime.now(timezone.utc) - tx_row.submitted_at) > timedelta(minutes=15):
            tx_row.status = BlockchainTransactionStatus.RECONCILIATION_REQUIRED
            tx_row.failure_reason = "Transaction receipt missing after timeout window."
        return tx_row

    latest_block = int(w3.eth.block_number)
    blk_num = int(receipt["blockNumber"])
    confirmations = max(1, (latest_block - blk_num) + 1)

    tx_row.block_number = blk_num
    tx_row.block_hash = _normalize_hex32(receipt.get("blockHash"))
    tx_row.gas_used = int(receipt.get("gasUsed") or 0)
    tx_row.confirmation_count = confirmations

    if int(receipt.get("status", 0)) != 1:
        tx_row.status = BlockchainTransactionStatus.FAILED
        tx_row.failure_reason = "On-chain transaction reverted (receipt status = 0)."
        _handle_tx_failure_notifications(db, tx_row)
        return tx_row

    if confirmations < tx_row.required_confirmations:
        tx_row.status = BlockchainTransactionStatus.CONFIRMING
        return tx_row

    now = datetime.now(timezone.utc)

    if tx_row.transaction_type in (
        BlockchainTransactionType.AUTHORIZE_INSTITUTION,
        BlockchainTransactionType.SUSPEND_INSTITUTION,
        BlockchainTransactionType.REACTIVATE_INSTITUTION,
    ):
        inst = db.get(Institution, tx_row.institution_id) if tx_row.institution_id else None
        wallet = (
            db.scalar(
                select(InstitutionWallet).where(
                    InstitutionWallet.institution_id == tx_row.institution_id,
                    InstitutionWallet.wallet_address == tx_row.target_wallet,
                    InstitutionWallet.is_active.is_(True),
                )
            )
            if tx_row.institution_id
            else None
        )
        event_map = {
            BlockchainTransactionType.AUTHORIZE_INSTITUTION: ("InstitutionAuthorized", InstitutionBlockchainAuthStatus.AUTHORIZED, True, False),
            BlockchainTransactionType.SUSPEND_INSTITUTION: ("InstitutionSuspended", InstitutionBlockchainAuthStatus.SUSPENDED, False, True),
            BlockchainTransactionType.REACTIVATE_INSTITUTION: ("InstitutionReactivated", InstitutionBlockchainAuthStatus.AUTHORIZED, True, False),
        }
        ev_name, wallet_status, is_auth, is_susp = event_map[tx_row.transaction_type]
        events = getattr(contract.events, ev_name)().process_receipt(receipt, errors=DISCARD)
        if not events:
            tx_row.status = BlockchainTransactionStatus.RECONCILIATION_REQUIRED
            tx_row.failure_reason = f"Missing {ev_name} event in confirmed transaction receipt."
            return tx_row

        tx_row.raw_event_verified = True
        tx_row.status = BlockchainTransactionStatus.CONFIRMED
        tx_row.confirmed_at = now
        if inst:
            inst.blockchain_authorized = is_auth
            inst.blockchain_suspended = is_susp
            inst.blockchain_auth_tx_hash = tx_row.tx_hash
            if is_auth and not inst.blockchain_authorized_at:
                inst.blockchain_authorized_at = now
            if is_auth:
                create_notification(
                    db,
                    user_id=inst.owner_user_id,
                    institution_id=inst.id,
                    notification_type=NotificationType.INSTITUTION_BLOCKCHAIN_AUTHORIZED,
                    title="Blockchain Issuance Authorized",
                    message=f"Wallet {tx_row.target_wallet} confirmed on-chain (tx: {tx_row.tx_hash[:18]}...).",
                )
        if wallet:
            wallet.blockchain_auth_status = wallet_status
            wallet.auth_tx_hash = tx_row.tx_hash
            if is_auth:
                wallet.authorized_at = now
            elif is_susp:
                wallet.suspended_at = now
        return tx_row

    if tx_row.transaction_type == BlockchainTransactionType.REGISTER_CERTIFICATE:
        cert = db.get(Certificate, tx_row.certificate_id) if tx_row.certificate_id else None
        if not cert:
            tx_row.status = BlockchainTransactionStatus.RECONCILIATION_REQUIRED
            tx_row.failure_reason = "Associated certificate record missing in database."
            return tx_row

        events = contract.events.CertificateRegistered().process_receipt(receipt, errors=DISCARD)
        if not events:
            tx_row.status = BlockchainTransactionStatus.RECONCILIATION_REQUIRED
            tx_row.failure_reason = "CertificateRegistered event missing from receipt."
            cert.reconciliation_required = True
            return tx_row

        ev_args = events[0]["args"]
        ev_cert_id = _normalize_hex32(ev_args["certificateId"])
        ev_doc_hash = _normalize_hex32(ev_args["documentHash"])
        ev_issuer = validate_checksum_address(ev_args["issuer"])

        expected_cert_id = encode_certificate_id_hex(cert.certificate_code)
        expected_hash_0x = sha256_hex_to_0x(cert.document_hash_sha256)

        on_chain = read_on_chain_certificate(w3, contract, cert.certificate_code, cert.document_hash_sha256)

        if (
            ev_cert_id != expected_cert_id
            or ev_doc_hash != expected_hash_0x
            or ev_issuer != tx_row.sender_wallet
            or not on_chain["exists"]
            or not on_chain["hash_matches"]
            or on_chain["issuer"] != tx_row.sender_wallet
        ):
            tx_row.status = BlockchainTransactionStatus.RECONCILIATION_REQUIRED
            tx_row.failure_reason = "On-chain event or contract record disagrees with database certificate hash/issuer."
            cert.reconciliation_required = True
            db.add(
                BlockchainReconciliationRecord(
                    entity_type="certificate",
                    certificate_id=cert.id,
                    institution_id=cert.institution_id,
                    issue_type="REGISTRATION_DATA_MISMATCH",
                    severity="CRITICAL",
                    status="OPEN",
                    expected_state_json={
                        "certificate_id": expected_cert_id,
                        "document_hash": expected_hash_0x,
                        "sender_wallet": tx_row.sender_wallet,
                    },
                    observed_state_json=on_chain,
                )
            )
            return tx_row

        tx_row.raw_event_verified = True
        tx_row.status = BlockchainTransactionStatus.CONFIRMED
        tx_row.confirmed_at = now

        cert.status = CertificateStatus.BLOCKCHAIN_REGISTERED
        cert.on_chain_anchored = True
        cert.blockchain_tx_hash = tx_row.tx_hash
        cert.blockchain_block_number = blk_num
        cert.issuer_wallet_address = ev_issuer
        cert.on_chain_certificate_id = expected_cert_id
        cert.blockchain_registered_at = now
        cert.blockchain_network = cfg.network_name
        cert.blockchain_chain_id = cfg.chain_id
        cert.blockchain_contract_address = cfg.contract_address

        record_audit_log(
            db,
            action="CERTIFICATE_BLOCKCHAIN_CONFIRMED",
            entity_type="certificate",
            entity_id=cert.id,
            actor_user_id=tx_row.initiated_by_user_id,
            metadata={"certificate_code": cert.certificate_code, "tx_hash": tx_row.tx_hash, "block_number": blk_num},
        )
        if cert.credential_origin == CredentialOrigin.LEGACY_INSTITUTION_VERIFIED:
            legacy_req = db.scalar(
                select(CertificateVerificationRequest).where(
                    CertificateVerificationRequest.resulting_certificate_id == cert.id
                )
            )
            if legacy_req:
                prev_status = legacy_req.status.value
                legacy_req.status = VerificationRequestStatus.BLOCKCHAIN_REGISTERED
                legacy_req.blockchain_tx_hash = tx_row.tx_hash
                legacy_req.blockchain_block_number = blk_num
                legacy_req.blockchain_registered_at = now
                db.add(
                    LegacyVerificationAuditLog(
                        verification_request_id=legacy_req.id,
                        actor_user_id=tx_row.initiated_by_user_id,
                        actor_role="INSTITUTION",
                        action="LEGACY_BLOCKCHAIN_REGISTERED",
                        previous_status=prev_status,
                        new_status=VerificationRequestStatus.BLOCKCHAIN_REGISTERED.value,
                        remarks=f"Confirmed on-chain at block {blk_num} (tx: {tx_row.tx_hash}).",
                    )
                )
                from app.services.legacy_service import regenerate_legacy_verification_report

                regenerate_legacy_verification_report(db, req=legacy_req, cert=cert)
                create_notification(
                    db,
                    user_id=legacy_req.student_user_id,
                    institution_id=cert.institution_id,
                    notification_type=NotificationType.LEGACY_BLOCKCHAIN_REGISTERED,
                    title="Legacy Certificate Registered on Blockchain",
                    message=f"Legacy credential {legacy_req.request_code} is now permanently anchored on-chain.",
                )
        else:
            stu = db.get(Student, cert.student_id)
            if stu and stu.user_id:
                create_notification(
                    db,
                    user_id=stu.user_id,
                    institution_id=cert.institution_id,
                    notification_type=NotificationType.CERTIFICATE_BLOCKCHAIN_REGISTERED,
                    title="Certificate Registered on Blockchain",
                    message=f"Certificate {cert.certificate_code} is now permanently verifiable on-chain.",
                )

        if cert.batch_id:
            batch_item = db.scalar(
                select(CertificateIssuanceBatchItem).where(
                    CertificateIssuanceBatchItem.batch_id == cert.batch_id,
                    CertificateIssuanceBatchItem.certificate_id == cert.id,
                )
            )
            if batch_item:
                batch_item.status = BatchItemStatus.BLOCKCHAIN_CONFIRMED

        if cert.replaced_certificate_id:
            orig_cert = db.get(Certificate, cert.replaced_certificate_id)
            if orig_cert and (not orig_cert.on_chain_anchored or orig_cert.status == CertificateStatus.REVOKED):
                cert.replacement_status = "COMPLETED"
                if stu and stu.user_id:
                    create_notification(
                        db,
                        user_id=stu.user_id,
                        institution_id=cert.institution_id,
                        notification_type=NotificationType.REPLACEMENT_BLOCKCHAIN_CONFIRMED,
                        title="Replacement Certificate Registered On-Chain",
                        message=f"Replacement credential {cert.certificate_code} is now confirmed on-chain.",
                    )
            else:
                cert.replacement_status = "PENDING_ORIGINAL_REVOCATION"

    elif tx_row.transaction_type == BlockchainTransactionType.REVOKE_CERTIFICATE:
        cert = db.get(Certificate, tx_row.certificate_id) if tx_row.certificate_id else None
        rev = db.get(CertificateRevocation, tx_row.revocation_request_id) if tx_row.revocation_request_id else None
        if not cert:
            tx_row.status = BlockchainTransactionStatus.RECONCILIATION_REQUIRED
            tx_row.failure_reason = "Associated certificate missing for revocation transaction."
            return tx_row

        rev_events = contract.events.CertificateRevoked().process_receipt(receipt, errors=DISCARD)
        emerg_events = contract.events.EmergencyCertificateRevoked().process_receipt(receipt, errors=DISCARD)
        on_chain = read_on_chain_certificate(w3, contract, cert.certificate_code, cert.document_hash_sha256)
        if (not rev_events and not emerg_events) or not on_chain["exists"] or not on_chain["is_revoked"]:
            tx_row.status = BlockchainTransactionStatus.RECONCILIATION_REQUIRED
            tx_row.failure_reason = "Revocation event or on-chain isRevoked state could not be verified."
            cert.reconciliation_required = True
            if rev:
                rev.request_status = RevocationRequestStatus.RECONCILIATION_REQUIRED
                rev.tx_status = BlockchainTransactionStatus.RECONCILIATION_REQUIRED.value
                rev.failure_reason = tx_row.failure_reason
            db.add(
                BlockchainReconciliationRecord(
                    entity_type="certificate",
                    certificate_id=cert.id,
                    institution_id=cert.institution_id,
                    issue_type="REVOCATION_STATE_MISMATCH",
                    severity="CRITICAL",
                    status="OPEN",
                    expected_state_json={"tx_hash": tx_row.tx_hash, "expected_revoked": True},
                    observed_state_json=on_chain,
                )
            )
            return tx_row

        tx_row.raw_event_verified = True
        tx_row.status = BlockchainTransactionStatus.CONFIRMED
        tx_row.confirmed_at = now
        if rev:
            from app.services.revocation_service import _finalize_confirmed_revocation

            _finalize_confirmed_revocation(db, rev=rev, cert=cert, tx_row=tx_row, blk_num=blk_num, now=now)
        else:
            cert.status = CertificateStatus.REVOKED
            cert.revoked_at = now
            cert.revocation_tx_hash = tx_row.tx_hash

    return tx_row


def _handle_tx_failure_notifications(db: Session, tx_row: BlockchainTransaction) -> None:
    inst = db.get(Institution, tx_row.institution_id) if tx_row.institution_id else None
    if not inst:
        return
    if tx_row.transaction_type == BlockchainTransactionType.REGISTER_CERTIFICATE:
        if tx_row.certificate_id:
            b_item = db.scalar(
                select(CertificateIssuanceBatchItem).where(
                    CertificateIssuanceBatchItem.certificate_id == tx_row.certificate_id
                )
            )
            if b_item:
                b_item.status = BatchItemStatus.FAILED
                b_item.error_message = tx_row.failure_reason or "Blockchain registration transaction failed."
        if tx_row.certificate_id:
            legacy_req = db.scalar(
                select(CertificateVerificationRequest).where(
                    CertificateVerificationRequest.resulting_certificate_id == tx_row.certificate_id
                )
            )
            if legacy_req and legacy_req.status == VerificationRequestStatus.BLOCKCHAIN_PENDING:
                legacy_req.status = VerificationRequestStatus.INSTITUTION_VERIFIED
                db.add(
                    LegacyVerificationAuditLog(
                        verification_request_id=legacy_req.id,
                        actor_user_id=tx_row.initiated_by_user_id,
                        actor_role="SYSTEM",
                        action="LEGACY_BLOCKCHAIN_TX_FAILED",
                        previous_status=VerificationRequestStatus.BLOCKCHAIN_PENDING.value,
                        new_status=VerificationRequestStatus.INSTITUTION_VERIFIED.value,
                        remarks=f"Transaction {tx_row.tx_hash} failed; status restored for safe retry.",
                    )
                )
        create_notification(
            db,
            user_id=inst.owner_user_id,
            institution_id=inst.id,
            notification_type=NotificationType.CERTIFICATE_BLOCKCHAIN_FAILED,
            title="Certificate Blockchain Registration Failed",
            message=f"Transaction {tx_row.tx_hash} reverted on-chain.",
        )
        record_audit_log(
            db,
            action="CERTIFICATE_BLOCKCHAIN_TX_FAILED",
            entity_type="certificate",
            entity_id=tx_row.certificate_id,
            metadata={"tx_hash": tx_row.tx_hash, "reason": tx_row.failure_reason},
        )
    elif tx_row.transaction_type == BlockchainTransactionType.AUTHORIZE_INSTITUTION:
        wallet = db.scalar(
            select(InstitutionWallet).where(
                InstitutionWallet.institution_id == inst.id,
                InstitutionWallet.is_active.is_(True),
            )
        )
        if wallet:
            wallet.blockchain_auth_status = InstitutionBlockchainAuthStatus.NOT_AUTHORIZED
        create_notification(
            db,
            user_id=inst.owner_user_id,
            institution_id=inst.id,
            notification_type=NotificationType.INSTITUTION_BLOCKCHAIN_AUTH_FAILED,
            title="Blockchain Authorization Failed",
            message=f"Institution authorization transaction {tx_row.tx_hash} failed.",
        )
    elif tx_row.transaction_type == BlockchainTransactionType.REVOKE_CERTIFICATE:
        rev = db.get(CertificateRevocation, tx_row.revocation_request_id) if tx_row.revocation_request_id else None
        if rev:
            prev_st = rev.request_status.value
            rev.request_status = RevocationRequestStatus.FAILED
            rev.tx_status = BlockchainTransactionStatus.FAILED.value
            rev.failure_reason = tx_row.failure_reason or "On-chain revocation transaction failed."
            db.add(
                RevocationReviewHistory(
                    revocation_id=rev.id,
                    actor_user_id=tx_row.initiated_by_user_id,
                    actor_role="SYSTEM",
                    action="REVOCATION_TX_FAILED",
                    previous_status=prev_st,
                    new_status=RevocationRequestStatus.FAILED.value,
                    remarks=rev.failure_reason,
                )
            )
        create_notification(
            db,
            user_id=inst.owner_user_id,
            institution_id=inst.id,
            notification_type=NotificationType.CERTIFICATE_BLOCKCHAIN_FAILED,
            title="Revocation Transaction Failed",
            message=f"Revocation transaction {tx_row.tx_hash} failed on-chain and can be retried safely.",
        )


def monitor_pending_transactions(db: Session) -> dict:
    pending = list(
        db.scalars(
            select(BlockchainTransaction).where(
                BlockchainTransaction.status.in_(
                    [
                        BlockchainTransactionStatus.SUBMITTED,
                        BlockchainTransactionStatus.CONFIRMING,
                    ]
                )
            )
        )
    )
    if not pending:
        return {"checked": 0, "confirmed": 0, "failed": 0}

    health = inspect_blockchain_health(db, create_reset_record=True)
    if not health["rpc_connected"] or not health["deployment_identity_valid"]:
        return {"checked": 0, "confirmed": 0, "failed": 0, "degraded": True}

    cfg = load_deployment_config()
    w3 = get_web3_client()
    contract = get_contract(w3, cfg)

    confirmed = 0
    failed = 0
    for tx_row in pending:
        poll_and_confirm_transaction(db, tx_row, w3=w3, contract=contract, cfg=cfg)
        if tx_row.status == BlockchainTransactionStatus.CONFIRMED:
            confirmed += 1
        elif tx_row.status == BlockchainTransactionStatus.FAILED:
            failed += 1
    db.commit()
    return {"checked": len(pending), "confirmed": confirmed, "failed": failed}
