from datetime import datetime, timezone
from pathlib import Path
import secrets
import uuid
from fastapi import HTTPException, Request, UploadFile, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from web3 import Web3

from app.core.config import settings
from app.models.blockchain import BlockchainTransaction
from app.models.certificate import Certificate
from app.models.enums import (
    BlockchainTransactionStatus,
    BlockchainTransactionType,
    CertificateStatus,
    CredentialOrigin,
    InstitutionStatus,
    NotificationType,
    RevocationReasonCode,
    RevocationRequestStatus,
    UserRole,
    VerificationRequestStatus,
)
from app.models.institution import Institution, InstitutionRepresentative
from app.models.revocation import CertificateRevocation, RevocationReviewHistory
from app.models.student import Student
from app.models.user import User
from app.models.verification_request import CertificateVerificationRequest, LegacyVerificationAuditLog
from app.schemas.revocation import RevocationDetailRead, RevocationHistoryItemRead
from app.services.audit_service import record_audit_log
from app.services.malware_service import scan_and_enforce_upload
from app.services.blockchain_client import (
    _normalize_hex32,
    encode_certificate_id_hex,
    get_contract,
    get_web3_client,
    inspect_blockchain_health,
    load_deployment_config,
    read_on_chain_certificate,
    send_admin_contract_tx,
    validate_checksum_address,
)
from app.services.notification_service import create_notification
from app.services.storage_service import ALLOWED_DOCUMENT_SPECS, _read_and_validate_upload, write_private_bytes

REASON_CODE_TO_UINT8: dict[RevocationReasonCode, int] = {
    RevocationReasonCode.INCORRECT_INFORMATION: 1,
    RevocationReasonCode.DUPLICATE_ISSUANCE: 2,
    RevocationReasonCode.ACADEMIC_CORRECTION: 3,
    RevocationReasonCode.ADMINISTRATIVE_CANCELLATION: 4,
    RevocationReasonCode.UNAUTHORIZED_ISSUANCE: 5,
    RevocationReasonCode.OTHER_AUTHORIZED_REASON: 6,
}

UINT8_TO_REASON_LABEL: dict[int, str] = {
    1: "Incorrect Certificate Information",
    2: "Duplicate Issuance",
    3: "Academic Record Correction",
    4: "Administrative Cancellation",
    5: "Confirmed Unauthorized Issuance",
    6: "Other Authorized Reason",
}

REASON_CODE_LABELS: dict[str, str] = {
    "INCORRECT_INFORMATION": "Incorrect Certificate Information",
    "DUPLICATE_ISSUANCE": "Duplicate Issuance",
    "ACADEMIC_CORRECTION": "Academic Record Correction",
    "ADMINISTRATIVE_CANCELLATION": "Administrative Cancellation",
    "UNAUTHORIZED_ISSUANCE": "Confirmed Unauthorized Issuance",
    "OTHER_AUTHORIZED_REASON": "Other Authorized Reason",
}

ALLOWED_REVOCATION_TRANSITIONS: dict[RevocationRequestStatus, set[RevocationRequestStatus]] = {
    RevocationRequestStatus.REQUESTED: {
        RevocationRequestStatus.UNDER_REVIEW,
        RevocationRequestStatus.PENDING_ADMIN_APPROVAL,
        RevocationRequestStatus.APPROVED,
        RevocationRequestStatus.REJECTED,
    },
    RevocationRequestStatus.PENDING_ADMIN_APPROVAL: {
        RevocationRequestStatus.UNDER_REVIEW,
        RevocationRequestStatus.APPROVED,
        RevocationRequestStatus.REJECTED,
    },
    RevocationRequestStatus.UNDER_REVIEW: {
        RevocationRequestStatus.APPROVED,
        RevocationRequestStatus.REJECTED,
    },
    RevocationRequestStatus.APPROVED: {
        RevocationRequestStatus.AWAITING_SIGNATURE,
        RevocationRequestStatus.BLOCKCHAIN_PENDING,
        RevocationRequestStatus.REVOKED,
        RevocationRequestStatus.FAILED,
    },
    RevocationRequestStatus.AWAITING_SIGNATURE: {
        RevocationRequestStatus.BLOCKCHAIN_PENDING,
        RevocationRequestStatus.REVOKED,
        RevocationRequestStatus.FAILED,
    },
    RevocationRequestStatus.BLOCKCHAIN_PENDING: {
        RevocationRequestStatus.REVOKED,
        RevocationRequestStatus.FAILED,
        RevocationRequestStatus.RECONCILIATION_REQUIRED,
    },
    RevocationRequestStatus.FAILED: {
        RevocationRequestStatus.UNDER_REVIEW,
        RevocationRequestStatus.APPROVED,
        RevocationRequestStatus.AWAITING_SIGNATURE,
        RevocationRequestStatus.BLOCKCHAIN_PENDING,
    },
    RevocationRequestStatus.RECONCILIATION_REQUIRED: {
        RevocationRequestStatus.REVOKED,
        RevocationRequestStatus.FAILED,
    },
    RevocationRequestStatus.REVOKED: set(),
    RevocationRequestStatus.REJECTED: set(),
}


def _generate_revocation_code(db: Session, inst_code: str) -> str:
    clean = "".join(ch for ch in inst_code.upper() if ch.isalnum())[:8] or "INST"
    yr = datetime.now(timezone.utc).year
    for _ in range(10):
        cand = f"REV-{yr}-{clean}-{secrets.token_hex(3).upper()}"
        if not db.scalar(select(CertificateRevocation.id).where(CertificateRevocation.request_code == cand)):
            return cand
    raise HTTPException(status_code=500, detail="Could not generate unique revocation request code.")


def _record_rev_history(
    db: Session,
    *,
    rev: CertificateRevocation,
    actor_user: User | None,
    actor_role: str,
    action: str,
    previous_status: str | None,
    new_status: str,
    remarks: str | None = None,
) -> None:
    db.add(
        RevocationReviewHistory(
            revocation_id=rev.id,
            actor_user_id=actor_user.id if actor_user else None,
            actor_role=actor_role,
            action=action,
            previous_status=previous_status,
            new_status=new_status,
            remarks=remarks,
        )
    )


def _assert_rev_transition(current: RevocationRequestStatus, target: RevocationRequestStatus) -> None:
    if target not in ALLOWED_REVOCATION_TRANSITIONS.get(current, set()):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid revocation state transition from {current.value} to {target.value}.",
        )


def to_revocation_detail(db: Session, rev: CertificateRevocation, *, mask_student: bool = False) -> RevocationDetailRead:
    cert = db.get(Certificate, rev.certificate_id)
    stu = db.get(Student, cert.student_id) if cert else None
    inst = db.get(Institution, rev.institution_id or (cert.institution_id if cert else None))
    label = REASON_CODE_LABELS.get(rev.reason_code, UINT8_TO_REASON_LABEL.get(rev.reason_code_uint8, rev.reason_code))

    student_name = None
    reg_no = None
    if stu and not mask_student:
        student_name = stu.full_name
        reg_no = stu.registration_number

    return RevocationDetailRead(
        id=rev.id,
        request_code=rev.request_code,
        certificate_id=rev.certificate_id,
        certificate_code=cert.certificate_code if cert else None,
        credential_origin=rev.credential_origin or (cert.credential_origin.value if cert else None),
        student_name=student_name,
        registration_number=reg_no,
        institution_id=inst.id if inst else rev.institution_id,
        institution_name=inst.name if inst else None,
        requested_by_user_id=rev.requested_by_user_id,
        institution_status_at_request=rev.institution_status_at_request,
        reason_code=rev.reason_code,
        reason_code_uint8=rev.reason_code_uint8,
        reason_category_label=label,
        reason=rev.reason,
        evidence_notes=rev.evidence_notes,
        has_supporting_doc=bool(rev.supporting_doc_path),
        supporting_doc_filename=rev.supporting_doc_filename,
        request_status=rev.request_status,
        requires_admin_approval=rev.requires_admin_approval,
        is_emergency_admin_action=rev.is_emergency_admin_action,
        reviewed_by_user_id=rev.reviewed_by_user_id,
        review_notes=rev.review_notes,
        reviewed_at=rev.reviewed_at,
        revoked_at=rev.revoked_at,
        completed_at=rev.completed_at,
        blockchain_tx_hash=rev.blockchain_tx_hash,
        blockchain_block_number=rev.blockchain_block_number,
        chain_id=rev.chain_id,
        network_name=rev.network_name,
        tx_status=rev.tx_status,
        failure_reason=rev.failure_reason,
        history=[RevocationHistoryItemRead.model_validate(h) for h in rev.history],
        created_at=rev.created_at,
        updated_at=rev.updated_at,
    )


async def create_revocation_request(
    db: Session,
    *,
    certificate_id: uuid.UUID,
    institution: Institution,
    actor_user: User,
    reason_code: RevocationReasonCode,
    reason: str,
    evidence_notes: str | None = None,
    supporting_file: UploadFile | None = None,
    request: Request | None = None,
) -> CertificateRevocation:
    if institution.status not in (InstitutionStatus.APPROVED, InstitutionStatus.SUSPENDED):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Institutions with status {institution.status.value} cannot initiate revocation requests.",
        )

    rep = db.scalar(
        select(InstitutionRepresentative).where(
            InstitutionRepresentative.institution_id == institution.id,
            InstitutionRepresentative.user_id == actor_user.id,
        )
    )
    if rep and not rep.is_active:
        raise HTTPException(status_code=403, detail="Inactive representatives cannot initiate certificate revocations.")

    cert = db.scalar(select(Certificate).where(Certificate.id == certificate_id).with_for_update())
    if not cert:
        raise HTTPException(status_code=404, detail="Certificate not found.")
    if cert.institution_id != institution.id:
        record_audit_log(
            db,
            action="UNAUTHORIZED_CROSS_INSTITUTION_REVOCATION",
            entity_type="certificate",
            entity_id=cert.id,
            actor_user_id=actor_user.id,
            actor_role=actor_user.role.value,
            metadata={"caller_institution_id": str(institution.id)},
            request=request,
        )
        db.commit()
        raise HTTPException(status_code=403, detail="Cross-institution certificate revocation is prohibited.")

    if cert.status == CertificateStatus.REVOKED:
        raise HTTPException(status_code=409, detail="Certificate is already permanently REVOKED.")
    if cert.status == CertificateStatus.DRAFT:
        raise HTTPException(status_code=400, detail="Unfinalized DRAFT certificates cannot be revoked on-chain.")
    if not cert.on_chain_anchored:
        raise HTTPException(
            status_code=400,
            detail="Only blockchain-registered certificates can undergo on-chain revocation governance.",
        )

    existing_active = db.scalar(
        select(CertificateRevocation).where(
            CertificateRevocation.certificate_id == cert.id,
            CertificateRevocation.request_status.in_(
                [
                    RevocationRequestStatus.REQUESTED,
                    RevocationRequestStatus.UNDER_REVIEW,
                    RevocationRequestStatus.PENDING_ADMIN_APPROVAL,
                    RevocationRequestStatus.APPROVED,
                    RevocationRequestStatus.AWAITING_SIGNATURE,
                    RevocationRequestStatus.BLOCKCHAIN_PENDING,
                ]
            ),
        )
    )
    if existing_active:
        raise HTTPException(
            status_code=409,
            detail=f"An active revocation request ({existing_active.request_code or existing_active.id}) already exists for this certificate.",
        )

    doc_path_str: str | None = None
    doc_name_str: str | None = None
    if supporting_file and supporting_file.filename:
        s_name, s_ext, s_mime, s_bytes = await _read_and_validate_upload(supporting_file, ALLOWED_DOCUMENT_SPECS)
        scan_and_enforce_upload(
            content=s_bytes,
            original_filename=s_name,
            mime_type=s_mime,
            entity_type="revocation_evidence",
            db=db,
            institution_id=institution.id,
            uploaded_by_user_id=actor_user.id,
        )
        rel = Path("revocations") / str(institution.id) / f"rev_{secrets.token_hex(6)}{s_ext}"
        write_private_bytes(relative_path=rel, content=s_bytes, overwrite=False)
        doc_path_str = rel.as_posix()
        doc_name_str = s_name

    is_suspended = institution.status == InstitutionStatus.SUSPENDED
    initial_status = (
        RevocationRequestStatus.PENDING_ADMIN_APPROVAL
        if is_suspended
        else RevocationRequestStatus.AWAITING_SIGNATURE
    )
    req_code = _generate_revocation_code(db, institution.institution_code)

    rev = CertificateRevocation(
        request_code=req_code,
        certificate_id=cert.id,
        institution_id=institution.id,
        requested_by_user_id=actor_user.id,
        institution_status_at_request=institution.status.value,
        credential_origin=cert.credential_origin.value,
        reason_code=reason_code.value,
        reason_code_uint8=REASON_CODE_TO_UINT8[reason_code],
        reason=reason.strip(),
        evidence_notes=evidence_notes.strip() if evidence_notes else None,
        supporting_doc_path=doc_path_str,
        supporting_doc_filename=doc_name_str,
        request_status=initial_status,
        requires_admin_approval=is_suspended,
        is_emergency_admin_action=False,
    )
    db.add(rev)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Duplicate active revocation request prevented.") from exc

    _record_rev_history(
        db,
        rev=rev,
        actor_user=actor_user,
        actor_role=actor_user.role.value,
        action="REVOCATION_REQUESTED",
        previous_status=None,
        new_status=initial_status.value,
        remarks=(
            "Suspended institution submitted governance revocation request for Super Admin review."
            if is_suspended
            else "Approved active institution initiated direct revocation awaiting wallet signature."
        ),
    )

    # Notify Super Admin if suspended institution governance review is needed
    if is_suspended:
        admins = list(db.scalars(select(User).where(User.role == UserRole.SUPER_ADMIN, User.is_active.is_(True))))
        for adm in admins:
            create_notification(
                db,
                user_id=adm.id,
                institution_id=institution.id,
                notification_type=NotificationType.REVOCATION_REQUESTED,
                title="Suspended Institution Revocation Request",
                message=f"{institution.name} (Suspended) requested governance revocation for {cert.certificate_code} ({req_code}).",
            )

    record_audit_log(
        db,
        action="REVOCATION_REQUEST_CREATED",
        entity_type="certificate_revocation",
        entity_id=rev.id,
        actor_user_id=actor_user.id,
        actor_role=actor_user.role.value,
        metadata={
            "request_code": req_code,
            "certificate_code": cert.certificate_code,
            "reason_code": reason_code.value,
            "requires_admin_approval": is_suspended,
        },
        request=request,
    )
    db.commit()
    db.refresh(rev)
    return rev


def prepare_institution_revocation_tx(
    db: Session,
    *,
    rev: CertificateRevocation,
    institution: Institution,
    actor_user: User,
) -> dict:
    cert = db.get(Certificate, rev.certificate_id)
    if not cert or cert.institution_id != institution.id:
        raise HTTPException(status_code=404, detail="Revocation request not found for this institution.")

    if institution.status != InstitutionStatus.APPROVED or not institution.can_issue_certificates:
        raise HTTPException(
            status_code=403,
            detail="Suspended or unapproved institutions cannot execute direct on-chain revocations. Submit for Super Admin approval.",
        )

    if rev.requires_admin_approval:
        raise HTTPException(
            status_code=403,
            detail="This revocation requires Super Admin emergency revocation execution.",
        )
    if rev.request_status not in (
        RevocationRequestStatus.AWAITING_SIGNATURE,
        RevocationRequestStatus.APPROVED,
        RevocationRequestStatus.FAILED,
    ):
        raise HTTPException(
            status_code=409,
            detail=f"Revocation in status {rev.request_status.value} cannot be signed right now.",
        )

    if not institution.wallet_verified or not institution.wallet_address or not institution.blockchain_authorized:
        raise HTTPException(status_code=403, detail="Institution wallet must be verified and authorized on-chain.")

    health = inspect_blockchain_health(db, create_reset_record=False)
    if not health["rpc_connected"] or not health["deployment_identity_valid"]:
        raise HTTPException(status_code=503, detail=health["message"])

    cfg = load_deployment_config()
    w3 = get_web3_client()
    contract = get_contract(w3, cfg)

    expected_wallet = validate_checksum_address(institution.wallet_address)
    if cert.issuer_wallet_address and validate_checksum_address(cert.issuer_wallet_address) != expected_wallet:
        raise HTTPException(
            status_code=403,
            detail="Only the original issuing institution wallet may directly call revokeCertificate().",
        )

    on_chain = read_on_chain_certificate(w3, contract, cert.certificate_code, cert.document_hash_sha256)
    if not on_chain["exists"]:
        raise HTTPException(status_code=409, detail="Certificate does not exist on active CertificateRegistry contract.")
    if on_chain["is_revoked"]:
        raise HTTPException(status_code=409, detail="Certificate is already marked REVOKED on-chain.")

    return {
        "revocation_id": rev.id,
        "request_code": rev.request_code or str(rev.id),
        "certificate_id": cert.id,
        "certificate_code": cert.certificate_code,
        "on_chain_certificate_id": encode_certificate_id_hex(cert.certificate_code),
        "reason_code": rev.reason_code,
        "reason_code_uint8": rev.reason_code_uint8,
        "contract_address": cfg.contract_address,
        "chain_id": cfg.chain_id,
        "network_name": cfg.network_name,
        "expected_sender_wallet": expected_wallet,
        "function_name": "revokeCertificate",
        "estimated_gas": 120000,
        "abi": cfg.abi,
    }


def _finalize_confirmed_revocation(
    db: Session,
    *,
    rev: CertificateRevocation,
    cert: Certificate,
    tx_row: BlockchainTransaction,
    blk_num: int,
    now: datetime,
) -> None:
    prev_status = rev.request_status.value
    rev.request_status = RevocationRequestStatus.REVOKED
    rev.revoked_at = now
    rev.completed_at = now
    rev.blockchain_tx_hash = tx_row.tx_hash
    rev.blockchain_block_number = blk_num
    rev.chain_id = tx_row.chain_id
    rev.network_name = tx_row.network_name
    rev.contract_address = tx_row.contract_address
    rev.tx_status = BlockchainTransactionStatus.CONFIRMED.value
    rev.failure_reason = None

    cert.status = CertificateStatus.REVOKED
    cert.revoked_at = now
    cert.revocation_reason_code = rev.reason_code
    cert.revocation_tx_hash = tx_row.tx_hash

    if cert.credential_origin == CredentialOrigin.LEGACY_INSTITUTION_VERIFIED:
        legacy_req = db.scalar(
            select(CertificateVerificationRequest).where(
                CertificateVerificationRequest.resulting_certificate_id == cert.id
            )
        )
        if legacy_req and legacy_req.status != VerificationRequestStatus.REVOKED:
            prev_leg = legacy_req.status.value
            legacy_req.status = VerificationRequestStatus.REVOKED
            db.add(
                LegacyVerificationAuditLog(
                    verification_request_id=legacy_req.id,
                    actor_user_id=tx_row.initiated_by_user_id,
                    actor_role="GOVERNANCE",
                    action="LEGACY_REVOCATION_CONFIRMED",
                    previous_status=prev_leg,
                    new_status=VerificationRequestStatus.REVOKED.value,
                    remarks=f"Confirmed on-chain revocation tx {tx_row.tx_hash}.",
                )
            )

    # Check if a controlled replacement certificate was awaiting this revocation
    pending_repl = db.scalar(
        select(Certificate).where(
            Certificate.replaced_certificate_id == cert.id,
            Certificate.replacement_status == "PENDING_ORIGINAL_REVOCATION",
        )
    )
    if pending_repl:
        pending_repl.replacement_status = (
            "COMPLETED"
            if pending_repl.status == CertificateStatus.BLOCKCHAIN_REGISTERED
            else "PENDING_REPLACEMENT_REGISTRATION"
        )

    _record_rev_history(
        db,
        rev=rev,
        actor_user=db.get(User, tx_row.initiated_by_user_id) if tx_row.initiated_by_user_id else None,
        actor_role="SYSTEM",
        action="REVOCATION_BLOCKCHAIN_CONFIRMED",
        previous_status=prev_status,
        new_status=RevocationRequestStatus.REVOKED.value,
        remarks=f"Confirmed on-chain CertificateRevoked event at block #{blk_num} (tx: {tx_row.tx_hash}).",
    )

    inst = db.get(Institution, cert.institution_id)
    stu = db.get(Student, cert.student_id)
    if stu and stu.user_id:
        create_notification(
            db,
            user_id=stu.user_id,
            institution_id=cert.institution_id,
            notification_type=NotificationType.REVOCATION_CONFIRMED,
            title="Certificate Permanently Revoked",
            message=f"Your credential {cert.certificate_code} has been confirmed revoked on-chain ({REASON_CODE_LABELS.get(rev.reason_code, rev.reason_code)}).",
        )
    if inst:
        create_notification(
            db,
            user_id=inst.owner_user_id,
            institution_id=inst.id,
            notification_type=NotificationType.REVOCATION_CONFIRMED,
            title="Certificate Revocation Confirmed",
            message=f"Revocation of {cert.certificate_code} confirmed on-chain at block #{blk_num}.",
        )


def submit_institution_revocation_tx(
    db: Session,
    *,
    rev: CertificateRevocation,
    institution: Institution,
    actor_user: User,
    tx_hash: str,
    sender_wallet: str,
    request: Request | None = None,
) -> BlockchainTransaction:
    cert = db.get(Certificate, rev.certificate_id)
    if not cert or cert.institution_id != institution.id:
        raise HTTPException(status_code=404, detail="Revocation request not found for this institution.")

    if institution.status != InstitutionStatus.APPROVED or not institution.can_issue_certificates:
        raise HTTPException(status_code=403, detail="Suspended institutions cannot directly submit revocation transactions.")

    norm_tx = _normalize_hex32(tx_hash)
    expected_wallet = validate_checksum_address(institution.wallet_address or "")
    norm_sender = validate_checksum_address(sender_wallet)
    if norm_sender != expected_wallet:
        raise HTTPException(status_code=400, detail="Sender wallet does not match verified institution wallet.")

    health = inspect_blockchain_health(db, create_reset_record=False)
    if not health["rpc_connected"] or not health["deployment_identity_valid"]:
        raise HTTPException(status_code=503, detail=health["message"])

    cfg = load_deployment_config()
    w3 = get_web3_client()
    contract = get_contract(w3, cfg)

    try:
        tx_obj = w3.eth.get_transaction(norm_tx)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Transaction {norm_tx} not found on blockchain node.") from exc

    if validate_checksum_address(tx_obj["from"]) != expected_wallet:
        raise HTTPException(status_code=400, detail="Transaction sender does not match verified institution wallet.")
    if not tx_obj.get("to") or validate_checksum_address(tx_obj["to"]) != validate_checksum_address(cfg.contract_address):
        raise HTTPException(status_code=400, detail="Transaction destination is not active CertificateRegistry contract.")

    tx_row = BlockchainTransaction(
        transaction_type=BlockchainTransactionType.REVOKE_CERTIFICATE,
        tx_hash=norm_tx,
        certificate_id=cert.id,
        institution_id=institution.id,
        revocation_request_id=rev.id,
        initiated_by_user_id=actor_user.id,
        chain_id=cfg.chain_id,
        network_name=cfg.network_name,
        contract_address=cfg.contract_address,
        deployment_block_hash=cfg.deployment_block_hash,
        sender_wallet=expected_wallet,
        on_chain_certificate_id=encode_certificate_id_hex(cert.certificate_code),
        document_hash_bytes32=f"0x{cert.document_hash_sha256.removeprefix('0x')}",
        nonce_used=int(tx_obj.get("nonce", 0)),
        required_confirmations=settings.REQUIRED_CONFIRMATIONS,
        status=BlockchainTransactionStatus.SUBMITTED,
        submitted_at=datetime.now(timezone.utc),
    )
    try:
        db.add(tx_row)
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="An active revocation transaction already exists for this certificate.") from exc

    prev = rev.request_status.value
    rev.request_status = RevocationRequestStatus.BLOCKCHAIN_PENDING
    rev.blockchain_tx_hash = norm_tx
    rev.chain_id = cfg.chain_id
    rev.network_name = cfg.network_name
    rev.contract_address = cfg.contract_address
    rev.tx_status = BlockchainTransactionStatus.SUBMITTED.value
    _record_rev_history(
        db,
        rev=rev,
        actor_user=actor_user,
        actor_role=actor_user.role.value,
        action="REVOCATION_TX_SUBMITTED",
        previous_status=prev,
        new_status=RevocationRequestStatus.BLOCKCHAIN_PENDING.value,
        remarks=f"Submitted revokeCertificate transaction {norm_tx}.",
    )

    from app.services.blockchain_tx_service import poll_and_confirm_transaction

    poll_and_confirm_transaction(db, tx_row, w3=w3, contract=contract, cfg=cfg)
    record_audit_log(
        db,
        action="REVOCATION_TX_SUBMITTED",
        entity_type="certificate_revocation",
        entity_id=rev.id,
        actor_user_id=actor_user.id,
        actor_role=actor_user.role.value,
        metadata={"certificate_code": cert.certificate_code, "tx_hash": norm_tx, "tx_status": tx_row.status.value},
        request=request,
    )
    db.commit()
    db.refresh(tx_row)
    return tx_row


def admin_mark_revocation_under_review(
    db: Session,
    *,
    rev: CertificateRevocation,
    admin_user: User,
    remarks: str | None,
    request: Request | None = None,
) -> CertificateRevocation:
    _assert_rev_transition(rev.request_status, RevocationRequestStatus.UNDER_REVIEW)
    prev = rev.request_status.value
    rev.request_status = RevocationRequestStatus.UNDER_REVIEW
    rev.reviewed_by_user_id = admin_user.id
    rev.reviewed_at = datetime.now(timezone.utc)
    if remarks:
        rev.review_notes = remarks.strip()
    _record_rev_history(
        db,
        rev=rev,
        actor_user=admin_user,
        actor_role=admin_user.role.value,
        action="REVOCATION_UNDER_REVIEW",
        previous_status=prev,
        new_status=RevocationRequestStatus.UNDER_REVIEW.value,
        remarks=remarks or "Super Admin commenced governance review.",
    )
    db.commit()
    db.refresh(rev)
    return rev


def admin_reject_revocation_request(
    db: Session,
    *,
    rev: CertificateRevocation,
    admin_user: User,
    remarks: str,
    request: Request | None = None,
) -> CertificateRevocation:
    _assert_rev_transition(rev.request_status, RevocationRequestStatus.REJECTED)
    prev = rev.request_status.value
    now = datetime.now(timezone.utc)
    rev.request_status = RevocationRequestStatus.REJECTED
    rev.reviewed_by_user_id = admin_user.id
    rev.review_notes = remarks.strip()
    rev.reviewed_at = now
    rev.completed_at = now

    _record_rev_history(
        db,
        rev=rev,
        actor_user=admin_user,
        actor_role=admin_user.role.value,
        action="REVOCATION_REJECTED",
        previous_status=prev,
        new_status=RevocationRequestStatus.REJECTED.value,
        remarks=remarks.strip(),
    )
    inst = db.get(Institution, rev.institution_id) if rev.institution_id else None
    if inst:
        create_notification(
            db,
            user_id=inst.owner_user_id,
            institution_id=inst.id,
            notification_type=NotificationType.REVOCATION_REJECTED,
            title="Revocation Request Rejected",
            message=f"Super Admin rejected revocation request {rev.request_code or rev.id}: {remarks.strip()}",
        )
    record_audit_log(
        db,
        action="REVOCATION_REQUEST_REJECTED",
        entity_type="certificate_revocation",
        entity_id=rev.id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.value,
        metadata={"request_code": rev.request_code, "remarks": remarks.strip()},
        request=request,
    )
    db.commit()
    db.refresh(rev)
    return rev


def admin_execute_emergency_revocation(
    db: Session,
    *,
    certificate_id: uuid.UUID,
    admin_user: User,
    reason_code: RevocationReasonCode,
    reason: str,
    evidence_notes: str | None = None,
    revocation_id: uuid.UUID | None = None,
    request: Request | None = None,
) -> CertificateRevocation:
    """
    Executes Super Admin emergencyRevokeCertificate() on CertificateRegistry.sol for either an approved
    suspended-institution request OR a direct governance override. Never marks REVOKED prior to receipt & event!
    """
    cert = db.scalar(select(Certificate).where(Certificate.id == certificate_id).with_for_update())
    if not cert:
        raise HTTPException(status_code=404, detail="Certificate not found.")
    if cert.status == CertificateStatus.REVOKED:
        raise HTTPException(status_code=409, detail="Certificate is already permanently REVOKED.")
    if not cert.on_chain_anchored:
        raise HTTPException(status_code=400, detail="Certificate has not been anchored on-chain yet.")

    health = inspect_blockchain_health(db, create_reset_record=False)
    if not health["rpc_connected"] or not health["deployment_identity_valid"]:
        raise HTTPException(status_code=503, detail=health["message"])

    cfg = load_deployment_config()
    w3 = get_web3_client()
    contract = get_contract(w3, cfg)
    on_chain_id_bytes = Web3.keccak(text=cert.certificate_code.strip())
    code_uint8 = REASON_CODE_TO_UINT8[reason_code]

    rev: CertificateRevocation | None = None
    if revocation_id:
        rev = db.get(CertificateRevocation, revocation_id)
        if not rev or rev.certificate_id != cert.id:
            raise HTTPException(status_code=404, detail="Specified revocation request not found.")
        _assert_rev_transition(rev.request_status, RevocationRequestStatus.APPROVED)
    else:
        existing_active = db.scalar(
            select(CertificateRevocation).where(
                CertificateRevocation.certificate_id == cert.id,
                CertificateRevocation.request_status.in_(
                    [
                        RevocationRequestStatus.REQUESTED,
                        RevocationRequestStatus.UNDER_REVIEW,
                        RevocationRequestStatus.PENDING_ADMIN_APPROVAL,
                        RevocationRequestStatus.APPROVED,
                        RevocationRequestStatus.AWAITING_SIGNATURE,
                        RevocationRequestStatus.BLOCKCHAIN_PENDING,
                    ]
                ),
            )
        )
        if existing_active:
            rev = existing_active
        else:
            inst = db.get(Institution, cert.institution_id)
            rev = CertificateRevocation(
                request_code=_generate_revocation_code(db, inst.institution_code if inst else "ADMIN"),
                certificate_id=cert.id,
                institution_id=cert.institution_id,
                requested_by_user_id=admin_user.id,
                institution_status_at_request="EMERGENCY_ADMIN_OVERRIDE",
                credential_origin=cert.credential_origin.value,
                reason_code=reason_code.value,
                reason_code_uint8=code_uint8,
                reason=reason.strip(),
                evidence_notes=evidence_notes.strip() if evidence_notes else None,
                request_status=RevocationRequestStatus.APPROVED,
                requires_admin_approval=False,
                is_emergency_admin_action=True,
            )
            db.add(rev)
            db.flush()

    now = datetime.now(timezone.utc)
    prev_st = rev.request_status.value
    rev.request_status = RevocationRequestStatus.APPROVED
    rev.reviewed_by_user_id = admin_user.id
    rev.review_notes = reason.strip()
    rev.reviewed_at = now
    rev.reason_code = reason_code.value
    rev.reason_code_uint8 = code_uint8
    rev.is_emergency_admin_action = True

    inst_obj = db.get(Institution, cert.institution_id)
    if inst_obj and rev.requires_admin_approval:
        create_notification(
            db,
            user_id=inst_obj.owner_user_id,
            institution_id=inst_obj.id,
            notification_type=NotificationType.REVOCATION_APPROVED,
            title="Governance Revocation Request Approved",
            message=f"Super Admin approved revocation request {rev.request_code}; executing emergency on-chain transaction.",
        )

    tx_info = send_admin_contract_tx(
        w3=w3,
        cfg=cfg,
        contract_fn=contract.functions.emergencyRevokeCertificate(on_chain_id_bytes, code_uint8),
    )
    tx_hash_hex = tx_info["tx_hash"]
    signer_addr = tx_info["sender_wallet"]

    tx_row = BlockchainTransaction(
        transaction_type=BlockchainTransactionType.REVOKE_CERTIFICATE,
        tx_hash=tx_hash_hex,
        certificate_id=cert.id,
        institution_id=cert.institution_id,
        revocation_request_id=rev.id,
        initiated_by_user_id=admin_user.id,
        chain_id=cfg.chain_id,
        network_name=cfg.network_name,
        contract_address=cfg.contract_address,
        deployment_block_hash=cfg.deployment_block_hash,
        sender_wallet=signer_addr,
        nonce_used=tx_info["nonce"],
        on_chain_certificate_id=encode_certificate_id_hex(cert.certificate_code),
        document_hash_bytes32=f"0x{cert.document_hash_sha256.removeprefix('0x')}",
        required_confirmations=settings.REQUIRED_CONFIRMATIONS,
        status=BlockchainTransactionStatus.SUBMITTED,
        submitted_at=now,
    )
    db.add(tx_row)
    db.flush()

    rev.request_status = RevocationRequestStatus.BLOCKCHAIN_PENDING
    rev.blockchain_tx_hash = tx_hash_hex
    rev.tx_status = BlockchainTransactionStatus.SUBMITTED.value
    _record_rev_history(
        db,
        rev=rev,
        actor_user=admin_user,
        actor_role=admin_user.role.value,
        action="EMERGENCY_REVOCATION_SUBMITTED",
        previous_status=prev_st,
        new_status=RevocationRequestStatus.BLOCKCHAIN_PENDING.value,
        remarks=f"Admin emergency tx submitted: {tx_hash_hex}",
    )

    from app.services.blockchain_tx_service import poll_and_confirm_transaction

    poll_and_confirm_transaction(db, tx_row, w3=w3, contract=contract, cfg=cfg)
    record_audit_log(
        db,
        action="EMERGENCY_CERTIFICATE_REVOCATION",
        entity_type="certificate_revocation",
        entity_id=rev.id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.value,
        metadata={
            "request_code": rev.request_code,
            "certificate_code": cert.certificate_code,
            "reason_code": reason_code.value,
            "tx_hash": tx_hash_hex,
            "tx_status": tx_row.status.value,
        },
        request=request,
    )
    db.commit()
    db.refresh(rev)
    return rev
