import uuid
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_institution, get_current_user, require_roles
from app.core.config import settings
from app.database.session import get_db
from app.models.blockchain import BlockchainReconciliationRecord, BlockchainTransaction
from app.models.certificate import Certificate
from app.models.enums import UserRole
from app.models.institution import Institution
from app.models.student import Student
from app.models.user import User
from app.schemas.blockchain import (
    AdminBlockchainActionRequest,
    BlockchainHealthRead,
    BlockchainReconciliationRead,
    BlockchainTransactionRead,
    BlockchainTxSubmitRequest,
    CertificateBlockchainPrepareResponse,
    InstitutionWalletRead,
    ResolveReconciliationRequest,
    WalletChallengeCreate,
    WalletChallengeRead,
    WalletChallengeVerifyRequest,
)
from app.services.audit_service import record_audit_log
from app.services.blockchain_client import inspect_blockchain_health, load_deployment_config
from app.services.blockchain_tx_service import (
    create_wallet_challenge,
    execute_admin_institution_blockchain_action,
    get_institution_wallets,
    monitor_pending_transactions,
    poll_and_confirm_transaction,
    prepare_certificate_registration,
    submit_certificate_tx,
    verify_wallet_challenge,
)
from app.services.institution_service import get_institution_or_404
from app.services.reconciliation_service import resolve_reconciliation_record, run_blockchain_reconciliation

router = APIRouter(prefix="/blockchain", tags=["Blockchain"])


@router.get("/health", response_model=BlockchainHealthRead)
def get_public_blockchain_health(db: Session = Depends(get_db)) -> dict:
    """
    Public-safe blockchain connectivity & deployment verification check.
    Sanitizes internal admin signer details.
    """
    data = inspect_blockchain_health(db, create_reset_record=False)
    data["admin_signer_address"] = None
    return data


@router.get("/config")
def get_frontend_blockchain_config() -> dict:
    """
    Returns non-sensitive active deployment configuration (contract address, chain ID, ABI)
    loaded dynamically from deployment metadata. Never exposes private keys.
    """
    cfg = load_deployment_config()
    return {
        "network_name": cfg.network_name,
        "chain_id": cfg.chain_id,
        "contract_address": cfg.contract_address,
        "deployment_block_number": cfg.deployment_block_number,
        "deployment_block_hash": cfg.deployment_block_hash,
        "block_explorer_base_url": settings.BLOCK_EXPLORER_BASE_URL or None,
        "abi": cfg.abi,
    }


@router.post("/wallet/challenge", response_model=WalletChallengeRead)
def request_wallet_challenge(
    payload: WalletChallengeCreate,
    request: Request,
    institution: Institution = Depends(get_current_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
) -> WalletChallengeRead:
    ch = create_wallet_challenge(
        db,
        institution=institution,
        actor_user=current_user,
        wallet_address=payload.wallet_address,
        is_change_request=payload.is_change_request,
        change_reason=payload.change_reason,
        request=request,
    )
    return WalletChallengeRead(
        challenge_id=ch.id,
        wallet_address=ch.wallet_address,
        nonce=ch.nonce,
        challenge_message=ch.challenge_message,
        chain_id=ch.chain_id,
        expires_at=ch.expires_at,
        is_change_request=ch.is_change_request,
    )


@router.post("/wallet/verify", response_model=InstitutionWalletRead)
def submit_wallet_challenge_signature(
    payload: WalletChallengeVerifyRequest,
    request: Request,
    institution: Institution = Depends(get_current_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
):
    return verify_wallet_challenge(
        db,
        institution=institution,
        actor_user=current_user,
        challenge_id=payload.challenge_id,
        signature=payload.signature,
        request=request,
    )


@router.get("/wallet/history", response_model=list[InstitutionWalletRead])
def list_own_institution_wallets(
    institution: Institution = Depends(get_current_institution),
    db: Session = Depends(get_db),
):
    return get_institution_wallets(db, institution.id)


@router.post("/certificates/{certificate_id}/prepare", response_model=CertificateBlockchainPrepareResponse)
def prepare_cert_for_blockchain(
    certificate_id: uuid.UUID,
    institution: Institution = Depends(get_current_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
):
    cert = db.get(Certificate, certificate_id)
    if not cert or cert.institution_id != institution.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Certificate not found for this institution.")
    return prepare_certificate_registration(db, cert=cert, institution=institution, actor_user=current_user)


@router.post("/certificates/{certificate_id}/submit-tx", response_model=BlockchainTransactionRead)
def submit_cert_blockchain_tx(
    certificate_id: uuid.UUID,
    payload: BlockchainTxSubmitRequest,
    request: Request,
    institution: Institution = Depends(get_current_institution),
    current_user: User = Depends(require_roles(UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
):
    cert = db.get(Certificate, certificate_id)
    if not cert or cert.institution_id != institution.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Certificate not found for this institution.")
    return submit_certificate_tx(
        db,
        cert=cert,
        institution=institution,
        actor_user=current_user,
        tx_hash=payload.tx_hash,
        sender_wallet=payload.sender_wallet,
        request=request,
    )


@router.get("/transactions", response_model=list[BlockchainTransactionRead])
def list_blockchain_transactions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(BlockchainTransaction).order_by(BlockchainTransaction.created_at.desc())
    if current_user.role == UserRole.SUPER_ADMIN:
        return list(db.scalars(stmt.limit(100)))
    if current_user.role == UserRole.INSTITUTION:
        inst = get_current_institution(current_user=current_user, db=db)
        return list(db.scalars(stmt.where(BlockchainTransaction.institution_id == inst.id).limit(100)))
    if current_user.role == UserRole.STUDENT:
        stu_ids = list(db.scalars(select(Student.id).where(Student.user_id == current_user.id)))
        if not stu_ids:
            return []
        cert_ids = list(db.scalars(select(Certificate.id).where(Certificate.student_id.in_(stu_ids))))
        if not cert_ids:
            return []
        return list(db.scalars(stmt.where(BlockchainTransaction.certificate_id.in_(cert_ids)).limit(100)))
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to list blockchain transactions.")


@router.get("/transactions/{tx_id}", response_model=BlockchainTransactionRead)
def get_blockchain_transaction_detail(
    tx_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tx_row = db.get(BlockchainTransaction, tx_id)
    if not tx_row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transaction record not found.")

    if current_user.role == UserRole.SUPER_ADMIN:
        return tx_row
    if current_user.role == UserRole.INSTITUTION:
        inst = get_current_institution(current_user=current_user, db=db)
        if tx_row.institution_id == inst.id:
            return tx_row
    if current_user.role == UserRole.STUDENT and tx_row.certificate_id:
        cert = db.get(Certificate, tx_row.certificate_id)
        if cert:
            stu = db.get(Student, cert.student_id)
            if stu and stu.user_id == current_user.id:
                return tx_row
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied for this transaction.")


@router.post("/transactions/{tx_id}/refresh", response_model=BlockchainTransactionRead)
def refresh_transaction_confirmation(
    tx_id: uuid.UUID,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.INSTITUTION)),
    db: Session = Depends(get_db),
):
    tx_row = db.get(BlockchainTransaction, tx_id)
    if not tx_row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transaction record not found.")
    if current_user.role == UserRole.INSTITUTION:
        inst = get_current_institution(current_user=current_user, db=db)
        if tx_row.institution_id != inst.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-institution transaction access denied.")
    poll_and_confirm_transaction(db, tx_row)
    db.commit()
    db.refresh(tx_row)
    return tx_row


# -----------------------------------------------------------------------------
# Super Admin Blockchain Governance, Health & Reconciliation Endpoints
# -----------------------------------------------------------------------------


@router.get("/admin/health", response_model=BlockchainHealthRead)
def get_admin_blockchain_health(
    _: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> dict:
    return inspect_blockchain_health(db, create_reset_record=True)


@router.post("/admin/institutions/{institution_id}/{action}", response_model=BlockchainTransactionRead)
def admin_institution_blockchain_action(
    institution_id: uuid.UUID,
    action: str,
    payload: AdminBlockchainActionRequest,
    request: Request,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
):
    normalized = action.strip().upper()
    if normalized not in ("AUTHORIZE", "SUSPEND", "REACTIVATE"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported blockchain institution action.")
    institution = get_institution_or_404(db, institution_id)
    return execute_admin_institution_blockchain_action(
        db,
        institution=institution,
        action=normalized,
        actor_user=current_user,
        tx_hash=payload.tx_hash,
        reason=payload.reason,
        request=request,
    )


@router.post("/admin/reconcile")
def trigger_blockchain_reconciliation(
    request: Request,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> dict:
    return run_blockchain_reconciliation(db, actor_user=current_user, request=request)


@router.get("/admin/reconciliations", response_model=list[BlockchainReconciliationRead])
def list_reconciliation_records(
    status_filter: str | None = None,
    _: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
):
    stmt = select(BlockchainReconciliationRecord).order_by(BlockchainReconciliationRecord.created_at.desc())
    if status_filter:
        stmt = stmt.where(BlockchainReconciliationRecord.status == status_filter.strip().upper())
    return list(db.scalars(stmt.limit(100)))


@router.post("/admin/reconciliations/{record_id}/resolve", response_model=BlockchainReconciliationRead)
def resolve_reconciliation_issue(
    record_id: uuid.UUID,
    payload: ResolveReconciliationRequest,
    request: Request,
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
):
    return resolve_reconciliation_record(
        db,
        record_id=record_id,
        action=payload.action,
        resolution_notes=payload.resolution_notes,
        actor_user=current_user,
        request=request,
    )


@router.post("/admin/monitor-tick")
def trigger_pending_tx_monitor_tick(
    current_user: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> dict:
    record_audit_log(
        db,
        action="BLOCKCHAIN_MONITOR_MANUAL_TICK",
        entity_type="blockchain",
        actor_user_id=current_user.id,
        actor_role=current_user.role.value,
    )
    return monitor_pending_transactions(db)
