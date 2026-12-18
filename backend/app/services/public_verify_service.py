from datetime import datetime, timezone
import hashlib
from fastapi import HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.blockchain import VerificationHistory
from app.models.certificate import Certificate
from app.models.enums import CertificateStatus, CredentialOrigin, VerificationRequestStatus
from app.models.institution import Institution
from app.models.student import Student
from app.models.user import User
from app.models.verification_request import CertificateVerificationRequest
from app.services.blockchain_client import (
    get_contract,
    get_web3_client,
    inspect_blockchain_health,
    load_deployment_config,
    read_on_chain_certificate,
    sha256_hex_to_0x,
    validate_checksum_address,
)
from app.utils.masking import mask_student_name

STATUS_LABELS = {
    "BLOCKCHAIN_REGISTRATION_CONFIRMED": "Blockchain Registration Confirmed",
    "DOCUMENT_INTEGRITY_VERIFIED": "Document Integrity Verified",
    "DOCUMENT_HASH_MISMATCH": "Document Hash Mismatch",
    "CERTIFICATE_REVOKED": "Certificate Revoked",
    "CERTIFICATE_SUPERSEDED": "Certificate Superseded",
    "BLOCKCHAIN_REGISTRATION_PENDING": "Blockchain Registration Pending",
    "INSTITUTION_VERIFIED_PENDING_BLOCKCHAIN": "Institution-Verified Legacy (Blockchain Pending)",
    "LEGACY_VERIFICATION_PENDING": "Legacy Certificate — Institutional Review Pending",
    "LEGACY_VERIFICATION_REJECTED": "Legacy Verification Rejected",
    "CERTIFICATE_NOT_FOUND": "Certificate Not Found",
    "BLOCKCHAIN_TEMPORARILY_UNAVAILABLE": "Blockchain Temporarily Unavailable",
    "VERIFICATION_REQUIRES_RECONCILIATION": "Verification Requires Reconciliation",
}


def _record_verifier_history(
    db: Session,
    *,
    verifier_user: User | None,
    certificate_code: str,
    cert: Certificate | None,
    method: str,
    result_status: str,
    masked_name: str | None = None,
    inst_name: str | None = None,
    pdf_sha256_checked: str | None = None,
) -> None:
    if not verifier_user:
        return
    db.add(
        VerificationHistory(
            verifier_user_id=verifier_user.id,
            certificate_code=certificate_code,
            certificate_id=cert.id if cert else None,
            verification_method=method,
            result_status=result_status,
            masked_student_name=masked_name,
            institution_name=inst_name,
            tx_hash=cert.blockchain_tx_hash if cert else None,
            chain_id=cert.blockchain_chain_id if cert else None,
            pdf_sha256_checked=pdf_sha256_checked,
        )
    )
    db.commit()


def verify_certificate_against_blockchain(
    db: Session,
    *,
    certificate_code: str | None = None,
    uploaded_pdf_sha256: str | None = None,
    method: str = "ID_LOOKUP",
    verifier_user: User | None = None,
) -> dict:
    now = datetime.now(timezone.utc)
    code = (certificate_code or "").strip()

    cert: Certificate | None = None
    if code:
        cert = db.scalar(select(Certificate).where(Certificate.certificate_code == code))
    elif uploaded_pdf_sha256:
        cert = db.scalar(select(Certificate).where(Certificate.document_hash_sha256 == uploaded_pdf_sha256))
        if cert:
            code = cert.certificate_code

    # Check pre-approval/rejected legacy request when no Certificate record exists yet
    if not cert or cert.status == CertificateStatus.DRAFT:
        legacy_req: CertificateVerificationRequest | None = None
        if code:
            legacy_req = db.scalar(
                select(CertificateVerificationRequest).where(CertificateVerificationRequest.request_code == code)
            )
        elif uploaded_pdf_sha256:
            legacy_req = db.scalar(
                select(CertificateVerificationRequest).where(
                    CertificateVerificationRequest.uploaded_pdf_hash_sha256 == uploaded_pdf_sha256
                )
            )

        if legacy_req:
            inst = db.get(Institution, legacy_req.target_institution_id)
            masked_name = mask_student_name(legacy_req.claimed_student_name)
            inst_name = inst.name if inst else legacy_req.claimed_institution_name
            inst_status = inst.status.value if inst else "UNKNOWN"
            if legacy_req.status == VerificationRequestStatus.REJECTED:
                res_code = "LEGACY_VERIFICATION_REJECTED"
                msg = (
                    "This legacy certificate verification request was rejected by the target institution. "
                    "It is neither institution-verified nor blockchain-registered."
                )
            else:
                res_code = "LEGACY_VERIFICATION_PENDING"
                msg = (
                    f"Legacy certificate request is currently {legacy_req.status.value.replace('_', ' ')} "
                    "and has not completed institutional verification or blockchain registration."
                )

            _record_verifier_history(
                db,
                verifier_user=verifier_user,
                certificate_code=legacy_req.request_code,
                cert=None,
                method=method,
                result_status=res_code,
                masked_name=masked_name,
                inst_name=inst_name,
                pdf_sha256_checked=uploaded_pdf_sha256,
            )
            return {
                "certificate_code": legacy_req.request_code,
                "verification_status": res_code,
                "verification_label": STATUS_LABELS[res_code],
                "message": msg,
                "verification_method": method,
                "pdf_checked": bool(uploaded_pdf_sha256),
                "uploaded_pdf_sha256": uploaded_pdf_sha256,
                "masked_student_name": masked_name,
                "degree_or_course": legacy_req.claimed_degree_or_course,
                "certificate_type": legacy_req.certificate_type.value,
                "institution_name": inst_name,
                "institution_status": inst_status,
                "issue_date": legacy_req.claimed_issue_date,
                "credential_origin": CredentialOrigin.LEGACY_INSTITUTION_VERIFIED.value,
                "origin_label": "Legacy Certificate",
                "legacy_status": legacy_req.status.value,
                "institution_verified": False,
                "original_certificate_number": legacy_req.original_certificate_number,
                "on_chain_anchored": False,
                "verified_at": now,
            }

        msg = (
            "No matching certificate record was found for the uploaded PDF SHA-256 fingerprint. "
            "If this PDF was modified, specify the Certificate ID to compare directly against its registered hash."
            if uploaded_pdf_sha256 and not code
            else "No matching certificate record exists on CertiChain. Unregistered certificates are not automatically treated as fraudulent."
        )
        res_code = "CERTIFICATE_NOT_FOUND"
        _record_verifier_history(
            db,
            verifier_user=verifier_user,
            certificate_code=code or "UNMATCHED_PDF",
            cert=None,
            method=method,
            result_status=res_code,
            pdf_sha256_checked=uploaded_pdf_sha256,
        )
        return {
            "certificate_code": code or None,
            "verification_status": res_code,
            "verification_label": STATUS_LABELS[res_code],
            "message": msg,
            "verification_method": method,
            "pdf_checked": bool(uploaded_pdf_sha256),
            "uploaded_pdf_sha256": uploaded_pdf_sha256,
            "verified_at": now,
        }

    student = db.get(Student, cert.student_id)
    institution = db.get(Institution, cert.institution_id)
    masked_name = mask_student_name(student.full_name) if student else "Masked"
    inst_name = institution.name if institution else "Unknown Institution"
    inst_status = institution.status.value if institution else "UNKNOWN"

    is_legacy = cert.credential_origin == CredentialOrigin.LEGACY_INSTITUTION_VERIFIED
    legacy_row = (
        db.scalar(
            select(CertificateVerificationRequest).where(
                CertificateVerificationRequest.resulting_certificate_id == cert.id
            )
        )
        if is_legacy
        else None
    )

    repl_cert = db.scalar(
        select(Certificate).where(
            Certificate.replaced_certificate_id == cert.id,
            Certificate.status == CertificateStatus.BLOCKCHAIN_REGISTERED,
        )
    )
    base_payload = {
        "certificate_code": cert.certificate_code,
        "verification_method": method,
        "pdf_checked": bool(uploaded_pdf_sha256),
        "uploaded_pdf_sha256": uploaded_pdf_sha256,
        "masked_student_name": masked_name,
        "degree_or_course": cert.degree_or_course,
        "certificate_title": cert.certificate_title,
        "certificate_type": cert.certificate_type.value,
        "institution_name": inst_name,
        "institution_status": inst_status,
        "issue_date": cert.issue_date,
        "credential_origin": cert.credential_origin.value,
        "origin_label": "Legacy Certificate" if is_legacy else "CertiChain Issued Certificate",
        "legacy_status": legacy_row.status.value if legacy_row else None,
        "institution_verified": bool(is_legacy and legacy_row is not None),
        "original_certificate_number": legacy_row.original_certificate_number if legacy_row else None,
        "on_chain_anchored": cert.on_chain_anchored,
        "blockchain_registered_at": cert.blockchain_registered_at,
        "tx_hash": cert.blockchain_tx_hash,
        "block_number": cert.blockchain_block_number,
        "network_name": cert.blockchain_network,
        "chain_id": cert.blockchain_chain_id,
        "contract_address": cert.blockchain_contract_address,
        "is_revoked": cert.status == CertificateStatus.REVOKED,
        "revoked_at": cert.revoked_at,
        "revocation_reason_category": None,
        "revocation_tx_hash": cert.revocation_tx_hash,
        "is_superseded": bool(cert.is_superseded),
        "superseded_by_code": repl_cert.certificate_code if repl_cert else None,
        "verified_at": now,
    }

    if cert.reconciliation_required:
        res_code = "VERIFICATION_REQUIRES_RECONCILIATION"
        _record_verifier_history(
            db,
            verifier_user=verifier_user,
            certificate_code=cert.certificate_code,
            cert=cert,
            method=method,
            result_status=res_code,
            masked_name=masked_name,
            inst_name=inst_name,
            pdf_sha256_checked=uploaded_pdf_sha256,
        )
        return {
            **base_payload,
            "verification_status": res_code,
            "verification_label": STATUS_LABELS[res_code],
            "message": "Database and blockchain state for this credential require administrator reconciliation.",
        }

    health = inspect_blockchain_health(db, create_reset_record=False)
    if not health["rpc_connected"]:
        res_code = "BLOCKCHAIN_TEMPORARILY_UNAVAILABLE"
        return {
            **base_payload,
            "verification_status": res_code,
            "verification_label": STATUS_LABELS[res_code],
            "message": "Live blockchain verification could not be completed because the Ethereum node is temporarily unavailable.",
        }

    if not health["deployment_identity_valid"]:
        res_code = "VERIFICATION_REQUIRES_RECONCILIATION"
        return {
            **base_payload,
            "verification_status": res_code,
            "verification_label": STATUS_LABELS[res_code],
            "message": health["message"] or "Blockchain deployment identity could not be verified.",
        }

    cfg = load_deployment_config()
    w3 = get_web3_client()
    contract = get_contract(w3, cfg)
    hash_to_check = uploaded_pdf_sha256 or cert.document_hash_sha256
    on_chain = read_on_chain_certificate(w3, contract, cert.certificate_code, hash_to_check)

    db_hash_0x = sha256_hex_to_0x(cert.document_hash_sha256)
    db_thinks_registered = cert.on_chain_anchored or cert.status in (
        CertificateStatus.BLOCKCHAIN_REGISTERED,
        CertificateStatus.ISSUED,
    )

    if cert.status == CertificateStatus.REVOKED or on_chain["is_revoked"]:
        res_code = "CERTIFICATE_REVOKED"
        base_payload["is_revoked"] = True
        from app.services.revocation_service import REASON_CODE_LABELS, UINT8_TO_REASON_LABEL

        if cert.revoked_at is None and on_chain.get("revoked_at"):
            base_payload["revoked_at"] = datetime.fromtimestamp(int(on_chain["revoked_at"]), tz=timezone.utc)
        if cert.revocation_reason_code:
            base_payload["revocation_reason_category"] = REASON_CODE_LABELS.get(
                cert.revocation_reason_code, cert.revocation_reason_code
            )
        elif on_chain.get("revocation_reason_code"):
            base_payload["revocation_reason_category"] = UINT8_TO_REASON_LABEL.get(
                int(on_chain["revocation_reason_code"]), "Authorized Governance Revocation"
            )
        msg = "This certificate has been officially revoked according to confirmed CertiChain records and is no longer valid."
    elif cert.is_superseded and repl_cert is not None:
        res_code = "CERTIFICATE_SUPERSEDED"
        msg = (
            f"This certificate version has been superseded by an updated verified credential ({repl_cert.certificate_code})."
        )
    elif not on_chain["exists"]:
        if db_thinks_registered:
            res_code = "VERIFICATION_REQUIRES_RECONCILIATION"
            msg = "Database indicates blockchain registration, but the active contract has no record for this certificate."
        elif is_legacy:
            res_code = "INSTITUTION_VERIFIED_PENDING_BLOCKCHAIN"
            if uploaded_pdf_sha256:
                matches_db_orig = uploaded_pdf_sha256 == cert.document_hash_sha256.lower()
                if not matches_db_orig:
                    res_code = "DOCUMENT_HASH_MISMATCH"
                    msg = "Uploaded PDF SHA-256 hash does not match the institution-verified original legacy certificate hash."
                else:
                    msg = (
                        "Institution verified this legacy certificate and its PDF SHA-256 hash matches the preserved original, "
                        "but blockchain registration is still pending."
                    )
            else:
                msg = "Institution verified this legacy credential; blockchain registration is still pending."
        else:
            res_code = "BLOCKCHAIN_REGISTRATION_PENDING"
            msg = "Certificate record found in PostgreSQL, but blockchain registration has not completed yet."
    else:
        if on_chain["on_chain_document_hash"] != db_hash_0x or (
            cert.issuer_wallet_address and on_chain["issuer"] != validate_checksum_address(cert.issuer_wallet_address)
        ) or (
            cert.status == CertificateStatus.PENDING_BLOCKCHAIN_REGISTRATION
        ):
            res_code = "VERIFICATION_REQUIRES_RECONCILIATION"
            msg = "Database and on-chain records disagree; administrator reconciliation is required."
        elif uploaded_pdf_sha256:
            if on_chain["hash_matches"]:
                res_code = "DOCUMENT_INTEGRITY_VERIFIED"
                msg = (
                    "Uploaded legacy PDF SHA-256 matches the immutable unmodified hash registered on CertificateRegistry."
                    if is_legacy
                    else "Uploaded PDF SHA-256 hash matches the immutable hash registered on the CertificateRegistry smart contract."
                )
            else:
                res_code = "DOCUMENT_HASH_MISMATCH"
                msg = "Uploaded PDF SHA-256 digest does not match the registered on-chain certificate hash."
        else:
            res_code = "BLOCKCHAIN_REGISTRATION_CONFIRMED"
            msg = (
                "Legacy credential verified by institution and confirmed on the blockchain. Upload the original PDF to verify exact byte integrity."
                if is_legacy
                else "Certificate identifier exists on the blockchain and the institutional SHA-256 hash commitment is confirmed. Upload the PDF file to verify exact byte-for-byte document integrity."
            )

    if not base_payload["network_name"]:
        base_payload["network_name"] = cfg.network_name
    if not base_payload["chain_id"]:
        base_payload["chain_id"] = cfg.chain_id
    if not base_payload["contract_address"]:
        base_payload["contract_address"] = cfg.contract_address

    _record_verifier_history(
        db,
        verifier_user=verifier_user,
        certificate_code=cert.certificate_code,
        cert=cert,
        method=method,
        result_status=res_code,
        masked_name=masked_name,
        inst_name=inst_name,
        pdf_sha256_checked=uploaded_pdf_sha256,
    )

    return {
        **base_payload,
        "verification_status": res_code,
        "verification_label": STATUS_LABELS[res_code],
        "message": msg,
    }


async def hash_uploaded_public_pdf(file: UploadFile) -> str:
    filename = (file.filename or "").lower()
    if not filename.endswith(".pdf"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only .pdf certificate files are accepted.")

    allowed_mimes = {"application/pdf", "application/x-pdf", "application/octet-stream"}
    if file.content_type and file.content_type.lower() not in allowed_mimes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid MIME type; expected application/pdf.")

    raw = await file.read()
    if not raw or len(raw) > settings.max_upload_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Uploaded PDF must be non-empty and under {settings.MAX_UPLOAD_SIZE_MB} MB.",
        )
    if not raw.startswith(b"%PDF-"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid PDF file signature.")

    return hashlib.sha256(raw).hexdigest().lower()
