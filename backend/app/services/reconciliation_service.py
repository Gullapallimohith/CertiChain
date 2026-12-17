from datetime import datetime, timezone
import uuid
from fastapi import HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.blockchain import BlockchainReconciliationRecord
from app.models.certificate import Certificate
from app.models.enums import CertificateStatus, NotificationType
from app.models.institution import Institution
from app.models.user import User
from app.services.audit_service import record_audit_log
from app.services.blockchain_client import (
    get_contract,
    get_web3_client,
    inspect_blockchain_health,
    load_deployment_config,
    read_on_chain_certificate,
    sha256_hex_to_0x,
    validate_checksum_address,
)
from app.services.notification_service import create_notification


def _upsert_reconciliation_issue(
    db: Session,
    *,
    entity_type: str,
    certificate_id: uuid.UUID | None,
    institution_id: uuid.UUID | None,
    issue_type: str,
    severity: str,
    expected_state: dict,
    observed_state: dict,
) -> BlockchainReconciliationRecord:
    existing = db.scalar(
        select(BlockchainReconciliationRecord).where(
            BlockchainReconciliationRecord.entity_type == entity_type,
            BlockchainReconciliationRecord.certificate_id == certificate_id,
            BlockchainReconciliationRecord.institution_id == institution_id,
            BlockchainReconciliationRecord.issue_type == issue_type,
            BlockchainReconciliationRecord.status == "OPEN",
        )
    )
    if existing:
        existing.expected_state_json = expected_state
        existing.observed_state_json = observed_state
        return existing

    rec = BlockchainReconciliationRecord(
        entity_type=entity_type,
        certificate_id=certificate_id,
        institution_id=institution_id,
        issue_type=issue_type,
        severity=severity,
        status="OPEN",
        expected_state_json=expected_state,
        observed_state_json=observed_state,
    )
    db.add(rec)
    return rec


def run_blockchain_reconciliation(
    db: Session,
    *,
    actor_user: User | None = None,
    request: Request | None = None,
) -> dict:
    health = inspect_blockchain_health(db, create_reset_record=True)
    if not health["rpc_connected"]:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Cannot run full blockchain reconciliation while RPC node is offline.",
        )

    cfg = load_deployment_config()
    w3 = get_web3_client()
    if not health["bytecode_present"]:
        return {
            "health_status": health["status_label"],
            "issues_detected": 1,
            "message": "Contract bytecode missing at configured address; deployment reconciliation opened.",
        }

    contract = get_contract(w3, cfg)
    issues_detected = 0

    certs = list(
        db.scalars(
            select(Certificate).where(
                Certificate.status.in_(
                    [
                        CertificateStatus.GENERATED,
                        CertificateStatus.PENDING_BLOCKCHAIN_REGISTRATION,
                        CertificateStatus.BLOCKCHAIN_REGISTERED,
                        CertificateStatus.ISSUED,
                        CertificateStatus.REVOKED,
                    ]
                )
            )
        )
    )

    for cert in certs:
        on_chain = read_on_chain_certificate(w3, contract, cert.certificate_code, cert.document_hash_sha256)
        db_hash_0x = sha256_hex_to_0x(cert.document_hash_sha256)

        if cert.status in (CertificateStatus.GENERATED, CertificateStatus.PENDING_BLOCKCHAIN_REGISTRATION):
            if on_chain["exists"]:
                issue_type = (
                    "REVOKED_ONCHAIN_DRIFT"
                    if on_chain["is_revoked"]
                    else ("PHASE6_OR_DB_BEHIND_CHAIN" if on_chain["hash_matches"] else "ONCHAIN_HASH_MISMATCH")
                )
                severity = "CRITICAL" if not on_chain["hash_matches"] else "WARNING"
                cert.reconciliation_required = True
                _upsert_reconciliation_issue(
                    db,
                    entity_type="certificate",
                    certificate_id=cert.id,
                    institution_id=cert.institution_id,
                    issue_type=issue_type,
                    severity=severity,
                    expected_state={"db_status": cert.status.value, "document_hash": db_hash_0x},
                    observed_state=on_chain,
                )
                issues_detected += 1

        elif cert.status in (CertificateStatus.BLOCKCHAIN_REGISTERED, CertificateStatus.ISSUED):
            if not on_chain["exists"]:
                cert.reconciliation_required = True
                _upsert_reconciliation_issue(
                    db,
                    entity_type="certificate",
                    certificate_id=cert.id,
                    institution_id=cert.institution_id,
                    issue_type="MISSING_ONCHAIN_RECORD",
                    severity="CRITICAL",
                    expected_state={"db_status": cert.status.value, "document_hash": db_hash_0x},
                    observed_state=on_chain,
                )
                issues_detected += 1
            elif on_chain["is_revoked"]:
                cert.reconciliation_required = True
                _upsert_reconciliation_issue(
                    db,
                    entity_type="certificate",
                    certificate_id=cert.id,
                    institution_id=cert.institution_id,
                    issue_type="REVOKED_ONCHAIN_DRIFT",
                    severity="CRITICAL",
                    expected_state={"db_status": cert.status.value},
                    observed_state=on_chain,
                )
                inst = db.get(Institution, cert.institution_id)
                if inst:
                    create_notification(
                        db,
                        user_id=inst.owner_user_id,
                        institution_id=inst.id,
                        notification_type=NotificationType.CERTIFICATE_REVOCATION_DETECTED,
                        title="On-Chain Certificate Revocation Detected",
                        message=f"Certificate {cert.certificate_code} is REVOKED on-chain; reconciliation required.",
                    )
                issues_detected += 1
            elif not on_chain["hash_matches"]:
                cert.reconciliation_required = True
                _upsert_reconciliation_issue(
                    db,
                    entity_type="certificate",
                    certificate_id=cert.id,
                    institution_id=cert.institution_id,
                    issue_type="ONCHAIN_HASH_MISMATCH",
                    severity="CRITICAL",
                    expected_state={"document_hash": db_hash_0x},
                    observed_state=on_chain,
                )
                issues_detected += 1
            elif cert.issuer_wallet_address and on_chain["issuer"] != validate_checksum_address(cert.issuer_wallet_address):
                cert.reconciliation_required = True
                _upsert_reconciliation_issue(
                    db,
                    entity_type="certificate",
                    certificate_id=cert.id,
                    institution_id=cert.institution_id,
                    issue_type="ISSUER_WALLET_MISMATCH",
                    severity="CRITICAL",
                    expected_state={"issuer_wallet_address": cert.issuer_wallet_address},
                    observed_state=on_chain,
                )
                issues_detected += 1

    # Check institution wallet on-chain auth drift
    insts = list(db.scalars(select(Institution).where(Institution.wallet_address.is_not(None))))
    for inst in insts:
        if not inst.wallet_address:
            continue
        wallet_chk = validate_checksum_address(inst.wallet_address)
        on_chain_auth = bool(contract.functions.isInstitutionAuthorized(wallet_chk).call())
        if inst.blockchain_authorized != on_chain_auth:
            _upsert_reconciliation_issue(
                db,
                entity_type="institution",
                certificate_id=None,
                institution_id=inst.id,
                issue_type="INSTITUTION_AUTH_DRIFT",
                severity="WARNING",
                expected_state={"blockchain_authorized": inst.blockchain_authorized, "wallet": wallet_chk},
                observed_state={"on_chain_authorized": on_chain_auth},
            )
            issues_detected += 1

    if actor_user:
        record_audit_log(
            db,
            action="BLOCKCHAIN_RECONCILIATION_RUN",
            entity_type="blockchain",
            entity_id=None,
            actor_user_id=actor_user.id,
            actor_role=actor_user.role.value,
            metadata={"issues_detected": issues_detected},
            request=request,
        )
    db.commit()
    return {
        "health_status": health["status_label"],
        "issues_detected": issues_detected,
        "message": f"Reconciliation completed with {issues_detected} detected discrepancy(ies).",
    }


def resolve_reconciliation_record(
    db: Session,
    *,
    record_id: uuid.UUID,
    action: str,
    resolution_notes: str,
    actor_user: User,
    request: Request | None = None,
) -> BlockchainReconciliationRecord:
    rec = db.get(BlockchainReconciliationRecord, record_id)
    if not rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reconciliation record not found.")

    cert = db.get(Certificate, rec.certificate_id) if rec.certificate_id else None
    if cert:
        if action == "SYNC_REVOCATION_FROM_CHAIN":
            # Only syncs revocation state from confirmed on-chain revocation; never alters hash
            cert.status = CertificateStatus.REVOKED
            cert.reconciliation_required = False
        elif action == "REQUEUE_FOR_REGISTRATION":
            if rec.issue_type not in ("MISSING_ONCHAIN_RECORD", "CHAIN_RESET_OR_STALE_DEPLOYMENT"):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Re-queueing is permitted only when the certificate is absent on the active chain.",
                )
            cert.status = CertificateStatus.PENDING_BLOCKCHAIN_REGISTRATION
            cert.on_chain_anchored = False
            cert.reconciliation_required = False
        elif action == "MARK_RESOLVED":
            cert.reconciliation_required = False

    rec.status = "RESOLVED"
    rec.resolution_notes = resolution_notes
    rec.resolved_by_user_id = actor_user.id
    rec.resolved_at = datetime.now(timezone.utc)

    record_audit_log(
        db,
        action="BLOCKCHAIN_RECONCILIATION_RESOLVED",
        entity_type=rec.entity_type,
        entity_id=rec.certificate_id or rec.institution_id,
        actor_user_id=actor_user.id,
        actor_role=actor_user.role.value,
        metadata={"reconciliation_id": str(rec.id), "action": action},
        request=request,
    )
    db.commit()
    db.refresh(rec)
    return rec
