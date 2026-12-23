from datetime import datetime, timedelta, timezone
import hashlib
import re
import jwt
from fastapi import HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.blockchain import VerificationHistory
from app.models.certificate import Certificate
from app.models.enums import (
    CertificateStatus,
    CredentialOrigin,
    InstitutionStatus,
    VerificationRequestStatus,
)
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
from app.services.malware_service import scan_and_enforce_upload
from app.utils.masking import mask_student_name

ALLOWED_VERIFY_METHODS = {"ID_LOOKUP", "QR_SCAN", "QR_IMAGE", "QR_URL", "PDF_UPLOAD"}
_SAFE_CODE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._\-]{0,119}$")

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


def normalize_verification_method(method: str | None) -> str:
    m = (method or "ID_LOOKUP").strip().upper()
    return m if m in ALLOWED_VERIFY_METHODS else "ID_LOOKUP"


def sanitize_certificate_code_input(raw_code: str | None) -> str:
    cleaned = (raw_code or "").strip()
    if not cleaned:
        return ""
    if not _SAFE_CODE_RE.match(cleaned):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid certificate identifier format.",
        )
    return cleaned


def _is_dev_network(chain_id: int | None, network_name: str | None) -> bool:
    net = (network_name or "").strip().lower()
    return chain_id == 31337 or net in {"docker", "localhost", "anvil", "hardhat"}


def _issue_receipt_attestation_token(payload: dict) -> str:
    """
    Create a short-lived server-HMAC-signed attestation token summarizing a live
    verification result so receipt generation remains server-authoritative without
    requiring redundant storage of uploaded PDFs.
    """
    now = datetime.now(timezone.utc).replace(microsecond=0)
    claims = {
        "scope": "verification_receipt",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=30)).timestamp()),
        "payload": {
            "certificate_id": str(payload.get("_certificate_id")) if payload.get("_certificate_id") else None,
            "legacy_request_id": str(payload.get("_legacy_request_id")) if payload.get("_legacy_request_id") else None,
            "certificate_code": payload.get("certificate_code"),
            "verification_method": payload.get("verification_method"),
            "verification_status": payload.get("verification_status"),
            "verification_label": payload.get("verification_label"),
            "message": payload.get("message"),
            "pdf_checked": bool(payload.get("pdf_checked")),
            "uploaded_pdf_sha256": payload.get("uploaded_pdf_sha256"),
            "registered_hash_sha256": payload.get("registered_hash_sha256"),
            "masked_student_name": payload.get("masked_student_name"),
            "degree_or_course": payload.get("degree_or_course"),
            "certificate_title": payload.get("certificate_title"),
            "certificate_type": payload.get("certificate_type"),
            "institution_name": payload.get("institution_name"),
            "institution_status": payload.get("institution_status"),
            "issue_date": payload["issue_date"].isoformat() if payload.get("issue_date") else None,
            "credential_origin": payload.get("credential_origin"),
            "origin_label": payload.get("origin_label"),
            "legacy_status": payload.get("legacy_status"),
            "institution_verified": bool(payload.get("institution_verified")),
            "original_certificate_number": payload.get("original_certificate_number"),
            "institutional_verification_status": payload.get("institutional_verification_status"),
            "blockchain_registration_status": payload.get("blockchain_registration_status"),
            "document_integrity_status": payload.get("document_integrity_status"),
            "on_chain_anchored": bool(payload.get("on_chain_anchored")),
            "blockchain_registered_at": (
                payload["blockchain_registered_at"].astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                if payload.get("blockchain_registered_at")
                else None
            ),
            "tx_hash": payload.get("tx_hash"),
            "block_number": payload.get("block_number"),
            "network_name": payload.get("network_name"),
            "chain_id": payload.get("chain_id"),
            "contract_address": payload.get("contract_address"),
            "is_development_network": bool(payload.get("is_development_network")),
            "is_revoked": bool(payload.get("is_revoked")),
            "revoked_at": (
                payload["revoked_at"].astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                if payload.get("revoked_at")
                else None
            ),
            "revocation_reason_category": payload.get("revocation_reason_category"),
            "revocation_tx_hash": payload.get("revocation_tx_hash"),
            "is_superseded": bool(payload.get("is_superseded")),
            "superseded_by_code": payload.get("superseded_by_code"),
            "verified_at": payload["verified_at"].astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "verification_steps": payload.get("verification_steps", []),
        },
    }
    return jwt.encode(claims, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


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


def _attach_trace_and_token(payload: dict) -> dict:
    cert_id = payload.pop("_certificate_id", None)
    leg_id = payload.pop("_legacy_request_id", None)
    token_source = {**payload, "_certificate_id": cert_id, "_legacy_request_id": leg_id}
    payload["receipt_attestation_token"] = _issue_receipt_attestation_token(token_source)
    return payload


def verify_certificate_against_blockchain(
    db: Session,
    *,
    certificate_code: str | None = None,
    uploaded_pdf_sha256: str | None = None,
    method: str = "ID_LOOKUP",
    verifier_user: User | None = None,
    record_history: bool = True,
) -> dict:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    norm_method = normalize_verification_method(method)
    code = sanitize_certificate_code_input(certificate_code)

    cert: Certificate | None = None
    if code:
        cert = db.scalar(select(Certificate).where(Certificate.certificate_code == code))
    elif uploaded_pdf_sha256:
        cert = db.scalar(select(Certificate).where(Certificate.document_hash_sha256 == uploaded_pdf_sha256))
        if cert:
            code = cert.certificate_code

    # Step 1: Check pre-approval/rejected legacy request when no finalized Certificate record exists yet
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
                inst_ver_status = "REJECTED"
                msg = (
                    "This legacy certificate verification request was rejected by the target institution. "
                    "It is neither institution-verified nor blockchain-registered."
                )
                steps = [
                    {"key": "record_lookup", "label": "Certificate record lookup", "status": "COMPLETED", "detail": f"Located legacy request {legacy_req.request_code}."},
                    {"key": "institution_validation", "label": "Institution record validation", "status": "FAILED", "detail": f"Rejected by {inst_name}."},
                    {"key": "blockchain_verification", "label": "Blockchain record verification", "status": "SKIPPED", "detail": "Unverified requests are never anchored on-chain."},
                ]
            else:
                res_code = "LEGACY_VERIFICATION_PENDING"
                inst_ver_status = "PENDING_REVIEW"
                msg = (
                    f"Legacy certificate request is currently {legacy_req.status.value.replace('_', ' ')} "
                    "and has not completed institutional verification or blockchain registration."
                )
                steps = [
                    {"key": "record_lookup", "label": "Certificate record lookup", "status": "COMPLETED", "detail": f"Located legacy request {legacy_req.request_code}."},
                    {"key": "institution_validation", "label": "Institution record validation", "status": "PENDING", "detail": f"Request status: {legacy_req.status.value.replace('_', ' ')}."},
                    {"key": "blockchain_verification", "label": "Blockchain record verification", "status": "PENDING", "detail": "Awaiting institutional verification before blockchain registration."},
                ]

            if uploaded_pdf_sha256:
                doc_match = (
                    bool(legacy_req.uploaded_pdf_hash_sha256)
                    and uploaded_pdf_sha256.lower() == legacy_req.uploaded_pdf_hash_sha256.lower()
                )
                doc_int_status = "VERIFIED" if doc_match else "MISMATCH"
                steps.append(
                    {
                        "key": "document_integrity",
                        "label": "Document integrity verification",
                        "status": "COMPLETED" if doc_match else "FAILED",
                        "detail": (
                            "Uploaded PDF matches pending legacy submission hash."
                            if doc_match
                            else "Uploaded PDF hash differs from the legacy submission."
                        ),
                    }
                )
            else:
                doc_int_status = "NOT_CHECKED"

            steps.append(
                {
                    "key": "final_result",
                    "label": "Final verification result",
                    "status": "FAILED" if res_code == "LEGACY_VERIFICATION_REJECTED" else "PENDING",
                    "detail": STATUS_LABELS[res_code],
                }
            )

            if record_history:
                _record_verifier_history(
                    db,
                    verifier_user=verifier_user,
                    certificate_code=legacy_req.request_code,
                    cert=None,
                    method=norm_method,
                    result_status=res_code,
                    masked_name=masked_name,
                    inst_name=inst_name,
                    pdf_sha256_checked=uploaded_pdf_sha256,
                )
            return _attach_trace_and_token(
                {
                    "_legacy_request_id": legacy_req.id,
                    "certificate_code": legacy_req.request_code,
                    "verification_status": res_code,
                    "verification_label": STATUS_LABELS[res_code],
                    "message": msg,
                    "verification_method": norm_method,
                    "pdf_checked": bool(uploaded_pdf_sha256),
                    "uploaded_pdf_sha256": uploaded_pdf_sha256,
                    "registered_hash_sha256": legacy_req.uploaded_pdf_hash_sha256,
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
                    "institutional_verification_status": inst_ver_status,
                    "blockchain_registration_status": "UNREGISTERED",
                    "document_integrity_status": doc_int_status,
                    "on_chain_anchored": False,
                    "is_development_network": False,
                    "verified_at": now,
                    "verification_steps": steps,
                }
            )

        msg = (
            "No matching certificate record was found for the uploaded PDF SHA-256 fingerprint. "
            "If this PDF was modified, specify the Certificate ID to compare directly against its registered hash."
            if uploaded_pdf_sha256 and not code
            else "No matching certificate record was found in CertiChain. Unregistered certificates are not automatically treated as fraudulent."
        )
        res_code = "CERTIFICATE_NOT_FOUND"
        steps = [
            {
                "key": "record_lookup",
                "label": "Certificate record lookup",
                "status": "FAILED",
                "detail": f"No CertiChain record matched reference '{code or 'uploaded PDF'}'.",
            },
            {
                "key": "institution_validation",
                "label": "Institution record validation",
                "status": "SKIPPED",
                "detail": "Skipped because no certificate record was located.",
            },
            {
                "key": "blockchain_verification",
                "label": "Blockchain record verification",
                "status": "SKIPPED",
                "detail": "Skipped because no registered reference exists.",
            },
        ]
        if uploaded_pdf_sha256:
            steps.append(
                {
                    "key": "document_integrity",
                    "label": "Document integrity verification",
                    "status": "FAILED",
                    "detail": "Uploaded PDF SHA-256 did not match any registered certificate digest.",
                }
            )
        steps.append(
            {
                "key": "final_result",
                "label": "Final verification result",
                "status": "FAILED",
                "detail": "Certificate Not Found",
            }
        )

        if record_history:
            _record_verifier_history(
                db,
                verifier_user=verifier_user,
                certificate_code=code or "UNMATCHED_PDF",
                cert=None,
                method=norm_method,
                result_status=res_code,
                pdf_sha256_checked=uploaded_pdf_sha256,
            )
        return _attach_trace_and_token(
            {
                "certificate_code": code or None,
                "verification_status": res_code,
                "verification_label": STATUS_LABELS[res_code],
                "message": msg,
                "verification_method": norm_method,
                "pdf_checked": bool(uploaded_pdf_sha256),
                "uploaded_pdf_sha256": uploaded_pdf_sha256,
                "institutional_verification_status": "NOT_FOUND",
                "blockchain_registration_status": "UNREGISTERED",
                "document_integrity_status": "MISMATCH" if uploaded_pdf_sha256 else "NOT_CHECKED",
                "is_development_network": False,
                "verified_at": now,
                "verification_steps": steps,
            }
        )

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

    if is_legacy:
        inst_ver_status = "VERIFIED" if legacy_row else "VERIFIED"
    elif institution and institution.status == InstitutionStatus.SUSPENDED:
        inst_ver_status = "SUSPENDED_ISSUER"
    elif institution and institution.status == InstitutionStatus.APPROVED:
        inst_ver_status = "APPROVED"
    else:
        inst_ver_status = inst_status

    step_record = {
        "key": "record_lookup",
        "label": "Certificate record lookup",
        "status": "COMPLETED",
        "detail": f"Located {'legacy' if is_legacy else 'native'} certificate {cert.certificate_code}.",
    }
    step_inst = {
        "key": "institution_validation",
        "label": "Institution record validation",
        "status": "COMPLETED",
        "detail": (
            f"Issued by {inst_name} (status: SUSPENDED — previously issued credentials remain valid unless revoked)."
            if inst_status == InstitutionStatus.SUSPENDED.value
            else f"Validated against institution {inst_name} ({inst_status})."
        ),
    }

    base_payload = {
        "_certificate_id": cert.id,
        "_legacy_request_id": legacy_row.id if legacy_row else None,
        "certificate_code": cert.certificate_code,
        "verification_method": norm_method,
        "pdf_checked": bool(uploaded_pdf_sha256),
        "uploaded_pdf_sha256": uploaded_pdf_sha256,
        "registered_hash_sha256": cert.document_hash_sha256,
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
        "institutional_verification_status": inst_ver_status,
        "blockchain_registration_status": "PENDING",
        "document_integrity_status": "NOT_CHECKED",
        "on_chain_anchored": cert.on_chain_anchored,
        "blockchain_registered_at": cert.blockchain_registered_at,
        "tx_hash": cert.blockchain_tx_hash,
        "block_number": cert.blockchain_block_number,
        "network_name": cert.blockchain_network,
        "chain_id": cert.blockchain_chain_id,
        "contract_address": cert.blockchain_contract_address,
        "is_development_network": _is_dev_network(cert.blockchain_chain_id, cert.blockchain_network),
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
        base_payload["blockchain_registration_status"] = "RECONCILIATION_REQUIRED"
        steps = [
            step_record,
            step_inst,
            {
                "key": "blockchain_verification",
                "label": "Blockchain record verification",
                "status": "FAILED",
                "detail": "Database and smart contract records require reconciliation.",
            },
        ]
        if uploaded_pdf_sha256:
            steps.append(
                {
                    "key": "document_integrity",
                    "label": "Document integrity verification",
                    "status": "SKIPPED",
                    "detail": "Skipped until blockchain reconciliation is resolved.",
                }
            )
        steps.append({"key": "final_result", "label": "Final verification result", "status": "PENDING", "detail": STATUS_LABELS[res_code]})
        base_payload["verification_steps"] = steps
        if record_history:
            _record_verifier_history(
                db,
                verifier_user=verifier_user,
                certificate_code=cert.certificate_code,
                cert=cert,
                method=norm_method,
                result_status=res_code,
                masked_name=masked_name,
                inst_name=inst_name,
                pdf_sha256_checked=uploaded_pdf_sha256,
            )
        return _attach_trace_and_token(
            {
                **base_payload,
                "verification_status": res_code,
                "verification_label": STATUS_LABELS[res_code],
                "message": "Database and blockchain state for this credential require administrator reconciliation.",
            }
        )

    health = inspect_blockchain_health(db, create_reset_record=False)
    if not health["rpc_connected"]:
        res_code = "BLOCKCHAIN_TEMPORARILY_UNAVAILABLE"
        base_payload["blockchain_registration_status"] = "UNAVAILABLE"
        steps = [
            step_record,
            step_inst,
            {
                "key": "blockchain_verification",
                "label": "Blockchain record verification",
                "status": "FAILED",
                "detail": "Ethereum RPC node did not respond; live on-chain verification unavailable.",
            },
        ]
        if uploaded_pdf_sha256:
            steps.append(
                {
                    "key": "document_integrity",
                    "label": "Document integrity verification",
                    "status": "SKIPPED",
                    "detail": "Deferred until live smart contract verification succeeds.",
                }
            )
        steps.append({"key": "final_result", "label": "Final verification result", "status": "FAILED", "detail": STATUS_LABELS[res_code]})
        base_payload["verification_steps"] = steps
        return _attach_trace_and_token(
            {
                **base_payload,
                "verification_status": res_code,
                "verification_label": STATUS_LABELS[res_code],
                "message": "Verification could not be completed because the blockchain service is temporarily unavailable.",
            }
        )

    if not health["deployment_identity_valid"]:
        res_code = "VERIFICATION_REQUIRES_RECONCILIATION"
        base_payload["blockchain_registration_status"] = "RECONCILIATION_REQUIRED"
        steps = [
            step_record,
            step_inst,
            {
                "key": "blockchain_verification",
                "label": "Blockchain record verification",
                "status": "FAILED",
                "detail": health["message"] or "Deployment contract identity check failed.",
            },
        ]
        if uploaded_pdf_sha256:
            steps.append(
                {
                    "key": "document_integrity",
                    "label": "Document integrity verification",
                    "status": "SKIPPED",
                    "detail": "Skipped until deployment metadata matches active chain.",
                }
            )
        steps.append({"key": "final_result", "label": "Final verification result", "status": "FAILED", "detail": STATUS_LABELS[res_code]})
        base_payload["verification_steps"] = steps
        return _attach_trace_and_token(
            {
                **base_payload,
                "verification_status": res_code,
                "verification_label": STATUS_LABELS[res_code],
                "message": health["message"] or "Blockchain deployment identity could not be verified.",
            }
        )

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

    if not base_payload["network_name"]:
        base_payload["network_name"] = cfg.network_name
    if not base_payload["chain_id"]:
        base_payload["chain_id"] = cfg.chain_id
    if not base_payload["contract_address"]:
        base_payload["contract_address"] = cfg.contract_address
    base_payload["is_development_network"] = _is_dev_network(base_payload["chain_id"], base_payload["network_name"])

    step_chain: dict
    step_doc: dict | None = None

    if cert.status == CertificateStatus.REVOKED or on_chain["is_revoked"]:
        res_code = "CERTIFICATE_REVOKED"
        base_payload["is_revoked"] = True
        base_payload["blockchain_registration_status"] = "REVOKED" if on_chain["exists"] else "REVOKED_OFF_CHAIN"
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
        msg = "This certificate has been officially revoked and is no longer valid."
        step_chain = {
            "key": "blockchain_verification",
            "label": "Blockchain record verification",
            "status": "FAILED",
            "detail": "Smart contract confirms this certificate was officially revoked.",
        }
        if uploaded_pdf_sha256:
            hash_matches_reg = bool(on_chain["hash_matches"]) if on_chain["exists"] else (uploaded_pdf_sha256 == cert.document_hash_sha256.lower())
            base_payload["document_integrity_status"] = "VERIFIED" if hash_matches_reg else "MISMATCH"
            step_doc = {
                "key": "document_integrity",
                "label": "Document integrity verification",
                "status": "COMPLETED" if hash_matches_reg else "FAILED",
                "detail": "Uploaded PDF SHA-256 matches the revoked credential record." if hash_matches_reg else "Uploaded PDF SHA-256 differs from the revoked credential.",
            }
        final_step_status = "FAILED"
    elif cert.is_superseded and repl_cert is not None:
        res_code = "CERTIFICATE_SUPERSEDED"
        base_payload["blockchain_registration_status"] = "SUPERSEDED"
        msg = (
            f"This certificate version has been superseded by an updated verified credential ({repl_cert.certificate_code})."
        )
        step_chain = {
            "key": "blockchain_verification",
            "label": "Blockchain record verification",
            "status": "PENDING",
            "detail": f"Superseded by updated credential {repl_cert.certificate_code}.",
        }
        if uploaded_pdf_sha256:
            base_payload["document_integrity_status"] = "VERIFIED" if on_chain["hash_matches"] else "MISMATCH"
            step_doc = {
                "key": "document_integrity",
                "label": "Document integrity verification",
                "status": "COMPLETED" if on_chain["hash_matches"] else "FAILED",
                "detail": "SHA-256 checked against superseded record.",
            }
        final_step_status = "PENDING"
    elif not on_chain["exists"]:
        if db_thinks_registered:
            res_code = "VERIFICATION_REQUIRES_RECONCILIATION"
            base_payload["blockchain_registration_status"] = "RECONCILIATION_REQUIRED"
            msg = "Database indicates blockchain registration, but the active contract has no record for this certificate."
            step_chain = {
                "key": "blockchain_verification",
                "label": "Blockchain record verification",
                "status": "FAILED",
                "detail": "Record missing on connected blockchain node; reconciliation required.",
            }
            final_step_status = "FAILED"
        elif is_legacy:
            res_code = "INSTITUTION_VERIFIED_PENDING_BLOCKCHAIN"
            base_payload["blockchain_registration_status"] = "PENDING"
            step_chain = {
                "key": "blockchain_verification",
                "label": "Blockchain record verification",
                "status": "PENDING",
                "detail": "Institution verified; awaiting blockchain registration transaction.",
            }
            if uploaded_pdf_sha256:
                matches_db_orig = uploaded_pdf_sha256 == cert.document_hash_sha256.lower()
                if not matches_db_orig:
                    res_code = "DOCUMENT_HASH_MISMATCH"
                    base_payload["document_integrity_status"] = "MISMATCH"
                    msg = "Uploaded PDF SHA-256 hash does not match the institution-verified original legacy certificate hash."
                    step_doc = {
                        "key": "document_integrity",
                        "label": "Document integrity verification",
                        "status": "FAILED",
                        "detail": "Uploaded PDF SHA-256 does not match the institution-verified original PDF.",
                    }
                    final_step_status = "FAILED"
                else:
                    base_payload["document_integrity_status"] = "VERIFIED"
                    msg = (
                        "Institution verified this legacy certificate and its PDF SHA-256 hash matches the preserved original, "
                        "but blockchain registration is still pending."
                    )
                    step_doc = {
                        "key": "document_integrity",
                        "label": "Document integrity verification",
                        "status": "COMPLETED",
                        "detail": "Uploaded PDF matches institution-verified legacy digest; awaiting blockchain anchor.",
                    }
                    final_step_status = "PENDING"
            else:
                msg = "This certificate is awaiting institutional verification or blockchain confirmation. (Institution verified legacy credential; blockchain registration pending.)"
                final_step_status = "PENDING"
        else:
            res_code = "BLOCKCHAIN_REGISTRATION_PENDING"
            base_payload["blockchain_registration_status"] = "PENDING"
            msg = "This certificate is awaiting institutional verification or blockchain confirmation. (Record generated in PostgreSQL; blockchain registration pending.)"
            step_chain = {
                "key": "blockchain_verification",
                "label": "Blockchain record verification",
                "status": "PENDING",
                "detail": "Certificate generated off-chain; blockchain registration transaction pending.",
            }
            if uploaded_pdf_sha256:
                matches_db_orig = uploaded_pdf_sha256 == cert.document_hash_sha256.lower()
                base_payload["document_integrity_status"] = "VERIFIED" if matches_db_orig else "MISMATCH"
                if not matches_db_orig:
                    res_code = "DOCUMENT_HASH_MISMATCH"
                    msg = "The uploaded document does not match the original certificate registered in CertiChain."
                step_doc = {
                    "key": "document_integrity",
                    "label": "Document integrity verification",
                    "status": "COMPLETED" if matches_db_orig else "FAILED",
                    "detail": (
                        "Matches generated PDF digest in PostgreSQL (blockchain confirmation still pending)."
                        if matches_db_orig
                        else "Uploaded PDF digest differs from the generated PDF."
                    ),
                }
            final_step_status = "FAILED" if res_code == "DOCUMENT_HASH_MISMATCH" else "PENDING"
    else:
        if (
            on_chain["on_chain_document_hash"] != db_hash_0x
            or (
                cert.issuer_wallet_address
                and on_chain["issuer"] != validate_checksum_address(cert.issuer_wallet_address)
            )
            or (cert.status == CertificateStatus.PENDING_BLOCKCHAIN_REGISTRATION)
        ):
            res_code = "VERIFICATION_REQUIRES_RECONCILIATION"
            base_payload["blockchain_registration_status"] = "RECONCILIATION_REQUIRED"
            msg = "Database and on-chain records disagree; administrator reconciliation is required."
            step_chain = {
                "key": "blockchain_verification",
                "label": "Blockchain record verification",
                "status": "FAILED",
                "detail": "On-chain hash or issuer differs from PostgreSQL record.",
            }
            final_step_status = "FAILED"
        elif uploaded_pdf_sha256:
            base_payload["blockchain_registration_status"] = "CONFIRMED"
            step_chain = {
                "key": "blockchain_verification",
                "label": "Blockchain record verification",
                "status": "COMPLETED",
                "detail": f"Active commitment verified on {base_payload['network_name']} (Chain ID {base_payload['chain_id']}).",
            }
            if on_chain["hash_matches"]:
                res_code = "DOCUMENT_INTEGRITY_VERIFIED"
                base_payload["document_integrity_status"] = "VERIFIED"
                msg = (
                    "The certificate is registered on the blockchain and its uploaded document matches the registered hash. "
                    "(Legacy original PDF verified untouched on CertificateRegistry.)"
                    if is_legacy
                    else "The certificate is registered on the blockchain and its uploaded document matches the registered hash."
                )
                step_doc = {
                    "key": "document_integrity",
                    "label": "Document integrity verification",
                    "status": "COMPLETED",
                    "detail": "Uploaded PDF SHA-256 matches the immutable on-chain digest byte-for-byte.",
                }
                final_step_status = "COMPLETED"
            else:
                res_code = "DOCUMENT_HASH_MISMATCH"
                base_payload["document_integrity_status"] = "MISMATCH"
                msg = "The uploaded document does not match the original certificate registered on the blockchain."
                step_doc = {
                    "key": "document_integrity",
                    "label": "Document integrity verification",
                    "status": "FAILED",
                    "detail": "Uploaded PDF SHA-256 does not match the registered on-chain hash.",
                }
                final_step_status = "FAILED"
        else:
            res_code = "BLOCKCHAIN_REGISTRATION_CONFIRMED"
            base_payload["blockchain_registration_status"] = "CONFIRMED"
            base_payload["document_integrity_status"] = "NOT_CHECKED"
            msg = "Blockchain registration confirmed. Upload the original PDF to verify document integrity."
            step_chain = {
                "key": "blockchain_verification",
                "label": "Blockchain record verification",
                "status": "COMPLETED",
                "detail": f"On-chain commitment confirmed on {base_payload['network_name']} (Chain ID {base_payload['chain_id']}).",
            }
            final_step_status = "COMPLETED"

    steps = [step_record, step_inst, step_chain]
    if step_doc is not None:
        steps.append(step_doc)
    steps.append(
        {
            "key": "final_result",
            "label": "Final verification result",
            "status": final_step_status,
            "detail": STATUS_LABELS[res_code],
        }
    )
    base_payload["verification_steps"] = steps

    if record_history:
        _record_verifier_history(
            db,
            verifier_user=verifier_user,
            certificate_code=cert.certificate_code,
            cert=cert,
            method=norm_method,
            result_status=res_code,
            masked_name=masked_name,
            inst_name=inst_name,
            pdf_sha256_checked=uploaded_pdf_sha256,
        )

    return _attach_trace_and_token(
        {
            **base_payload,
            "verification_status": res_code,
            "verification_label": STATUS_LABELS[res_code],
            "message": msg,
        }
    )


async def hash_uploaded_public_pdf(file: UploadFile, *, db: Session | None = None) -> str:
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

    scan_and_enforce_upload(
        content=raw,
        original_filename=file.filename or "public_verification.pdf",
        mime_type=file.content_type or "application/pdf",
        entity_type="public_verification_pdf",
        db=db,
    )

    return hashlib.sha256(raw).hexdigest().lower()
