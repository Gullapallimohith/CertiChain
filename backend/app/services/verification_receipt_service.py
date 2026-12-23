from datetime import datetime, timezone
import hashlib
import hmac
import io
import json
import secrets
import uuid
import jwt
from jwt import InvalidTokenError
from fastapi import HTTPException, Request, status
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.blockchain import VerificationHistory, VerificationReceipt
from app.models.user import User
from app.services.audit_service import record_audit_log
from app.services.public_verify_service import (
    STATUS_LABELS,
    normalize_verification_method,
    verify_certificate_against_blockchain,
)
from app.services.qr_service import generate_qr_png_bytes

RECEIPT_DISCLAIMER = (
    "This receipt records the verification outcome at the stated date and time. "
    "Certificate status may change due to subsequent revocation or administrative action. "
    "CertiChain platform authorization does not replace statutory accreditation."
)


def _format_utc_iso(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")


def _build_canonical_bytes(
    *,
    receipt_code: str,
    certificate_code: str | None,
    verification_method: str,
    verification_status: str,
    verification_label: str,
    verified_at: datetime,
    document_integrity_checked: bool,
    document_integrity_status: str,
    registered_hash_sha256: str | None,
    uploaded_pdf_sha256: str | None,
    network_name: str | None,
    chain_id: int | None,
    contract_address: str | None,
    tx_hash: str | None,
    block_number: int | None,
    is_development_network: bool,
    snapshot_payload: dict,
) -> tuple[bytes, bytes]:
    snapshot_bytes = json.dumps(snapshot_payload or {}, sort_keys=True, separators=(",", ":")).encode("utf-8")
    snapshot_hash = hashlib.sha256(snapshot_bytes).hexdigest()
    envelope = {
        "receipt_code": receipt_code,
        "certificate_code": certificate_code,
        "verification_method": verification_method,
        "verification_status": verification_status,
        "verification_label": verification_label,
        "verified_at": _format_utc_iso(verified_at),
        "document_integrity_checked": bool(document_integrity_checked),
        "document_integrity_status": document_integrity_status,
        "registered_hash_sha256": registered_hash_sha256,
        "uploaded_pdf_sha256": uploaded_pdf_sha256,
        "network_name": network_name,
        "chain_id": chain_id,
        "contract_address": contract_address,
        "tx_hash": tx_hash,
        "block_number": block_number,
        "is_development_network": bool(is_development_network),
        "snapshot_hash_sha256": snapshot_hash,
    }
    envelope_bytes = json.dumps(envelope, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return snapshot_bytes, envelope_bytes


def compute_receipt_hashes(**kwargs) -> tuple[str, str]:
    snapshot_bytes, envelope_bytes = _build_canonical_bytes(**kwargs)
    snapshot_hash = hashlib.sha256(snapshot_bytes).hexdigest()
    signature_hmac = hmac.new(
        settings.SECRET_KEY.encode("utf-8"),
        envelope_bytes,
        hashlib.sha256,
    ).hexdigest()
    return snapshot_hash, signature_hmac


def _parse_iso_datetime(value: str | datetime | None, fallback: datetime) -> datetime:
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).replace(microsecond=0) if value.tzinfo else value.replace(tzinfo=timezone.utc, microsecond=0)
    if isinstance(value, str) and value.strip():
        try:
            parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
            return parsed.astimezone(timezone.utc).replace(microsecond=0)
        except ValueError:
            pass
    return fallback.astimezone(timezone.utc).replace(microsecond=0)


def _extract_server_verified_data(
    db: Session,
    *,
    certificate_code: str | None = None,
    verification_method: str = "ID_LOOKUP",
    attestation_token: str | None = None,
    verifier_user: User | None = None,
) -> dict:
    if attestation_token:
        try:
            decoded = jwt.decode(
                attestation_token.strip(),
                settings.SECRET_KEY,
                algorithms=[settings.JWT_ALGORITHM],
            )
        except InvalidTokenError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or expired verification attestation token. Please re-run verification.",
            ) from exc
        if decoded.get("scope") != "verification_receipt" or not isinstance(decoded.get("payload"), dict):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid verification attestation scope.",
            )
        return decoded["payload"]

    if not (certificate_code or "").strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide certificate_code or a valid verification attestation token.",
        )
    res = verify_certificate_against_blockchain(
        db,
        certificate_code=certificate_code,
        method=verification_method,
        verifier_user=verifier_user,
        record_history=True,
    )
    # Decode our freshly minted token so snapshot format matches 100% uniformly
    token = res.get("receipt_attestation_token")
    if token:
        decoded = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
        return decoded["payload"]
    return res


def create_verification_receipt(
    db: Session,
    *,
    certificate_code: str | None = None,
    verification_method: str = "ID_LOOKUP",
    attestation_token: str | None = None,
    direct_verified_result: dict | None = None,
    verifier_user: User | None = None,
    request: Request | None = None,
) -> VerificationReceipt:
    if direct_verified_result is not None and direct_verified_result.get("receipt_attestation_token"):
        decoded = jwt.decode(
            direct_verified_result["receipt_attestation_token"],
            settings.SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
        verified_data = decoded["payload"]
    else:
        verified_data = _extract_server_verified_data(
            db,
            certificate_code=certificate_code,
            verification_method=verification_method,
            attestation_token=attestation_token,
            verifier_user=verifier_user,
        )

    now = datetime.now(timezone.utc).replace(microsecond=0)
    verified_at = _parse_iso_datetime(verified_data.get("verified_at"), now)
    receipt_code = f"RCP-{verified_at.year}-{secrets.token_hex(4).upper()}-{secrets.token_hex(2).upper()}"
    base_url = settings.FRONTEND_BASE_URL.rstrip("/")
    validation_url = f"{base_url}/receipts/{receipt_code}"

    cert_uuid = uuid.UUID(verified_data["certificate_id"]) if verified_data.get("certificate_id") else None
    leg_uuid = uuid.UUID(verified_data["legacy_request_id"]) if verified_data.get("legacy_request_id") else None
    cert_code_val = verified_data.get("certificate_code")
    norm_method = normalize_verification_method(verified_data.get("verification_method") or verification_method)
    doc_checked = bool(verified_data.get("pdf_checked"))
    doc_int_status = verified_data.get("document_integrity_status") or ("NOT_CHECKED" if not doc_checked else "VERIFIED")
    is_dev_net = bool(verified_data.get("is_development_network"))

    snapshot_payload = {
        "certificate_code": cert_code_val,
        "masked_student_name": verified_data.get("masked_student_name"),
        "institution_name": verified_data.get("institution_name"),
        "institution_status": verified_data.get("institution_status"),
        "certificate_type": verified_data.get("certificate_type"),
        "certificate_title": verified_data.get("certificate_title"),
        "degree_or_course": verified_data.get("degree_or_course"),
        "issue_date": verified_data.get("issue_date"),
        "credential_origin": verified_data.get("credential_origin"),
        "origin_label": verified_data.get("origin_label"),
        "legacy_status": verified_data.get("legacy_status"),
        "institution_verified": bool(verified_data.get("institution_verified")),
        "original_certificate_number": verified_data.get("original_certificate_number"),
        "institutional_verification_status": verified_data.get("institutional_verification_status") or "UNKNOWN",
        "blockchain_registration_status": verified_data.get("blockchain_registration_status") or "UNREGISTERED",
        "document_integrity_status": doc_int_status,
        "on_chain_anchored": bool(verified_data.get("on_chain_anchored")),
        "blockchain_registered_at": verified_data.get("blockchain_registered_at"),
        "is_revoked": bool(verified_data.get("is_revoked")),
        "revoked_at": verified_data.get("revoked_at"),
        "revocation_reason_category": verified_data.get("revocation_reason_category"),
        "revocation_tx_hash": verified_data.get("revocation_tx_hash"),
        "is_superseded": bool(verified_data.get("is_superseded")),
        "superseded_by_code": verified_data.get("superseded_by_code"),
        "message": verified_data.get("message") or "",
        "verification_steps": verified_data.get("verification_steps") or [],
        "disclaimer": RECEIPT_DISCLAIMER,
    }

    snapshot_hash, signature_hmac = compute_receipt_hashes(
        receipt_code=receipt_code,
        certificate_code=cert_code_val,
        verification_method=norm_method,
        verification_status=verified_data["verification_status"],
        verification_label=verified_data["verification_label"],
        verified_at=verified_at,
        document_integrity_checked=doc_checked,
        document_integrity_status=doc_int_status,
        registered_hash_sha256=verified_data.get("registered_hash_sha256"),
        uploaded_pdf_sha256=verified_data.get("uploaded_pdf_sha256"),
        network_name=verified_data.get("network_name"),
        chain_id=verified_data.get("chain_id"),
        contract_address=verified_data.get("contract_address"),
        tx_hash=verified_data.get("tx_hash"),
        block_number=verified_data.get("block_number"),
        is_development_network=is_dev_net,
        snapshot_payload=snapshot_payload,
    )

    receipt = VerificationReceipt(
        receipt_code=receipt_code,
        verifier_user_id=verifier_user.id if verifier_user else None,
        certificate_id=cert_uuid,
        legacy_request_id=leg_uuid,
        certificate_code=cert_code_val,
        verification_method=norm_method,
        verification_status=verified_data["verification_status"],
        verification_label=verified_data["verification_label"],
        masked_student_name=verified_data.get("masked_student_name"),
        institution_name=verified_data.get("institution_name"),
        network_name=verified_data.get("network_name"),
        chain_id=verified_data.get("chain_id"),
        contract_address=verified_data.get("contract_address"),
        tx_hash=verified_data.get("tx_hash"),
        block_number=verified_data.get("block_number"),
        is_development_network=is_dev_net,
        document_integrity_checked=doc_checked,
        document_integrity_status=doc_int_status,
        registered_hash_sha256=verified_data.get("registered_hash_sha256"),
        uploaded_pdf_sha256=verified_data.get("uploaded_pdf_sha256"),
        receipt_validation_url=validation_url,
        verified_at=verified_at,
        snapshot_payload=snapshot_payload,
        snapshot_hash_sha256=snapshot_hash,
        signature_hmac=signature_hmac,
        download_count=0,
    )
    db.add(receipt)
    db.flush()

    if verifier_user:
        lookup_code = cert_code_val or "UNMATCHED_PDF"
        recent_history = db.scalar(
            select(VerificationHistory)
            .where(
                VerificationHistory.verifier_user_id == verifier_user.id,
                VerificationHistory.certificate_code == lookup_code,
                VerificationHistory.result_status == verified_data["verification_status"],
                VerificationHistory.receipt_code.is_(None),
            )
            .order_by(VerificationHistory.created_at.desc())
        )
        if recent_history:
            recent_history.receipt_code = receipt_code
        else:
            db.add(
                VerificationHistory(
                    verifier_user_id=verifier_user.id,
                    certificate_code=lookup_code,
                    certificate_id=cert_uuid,
                    verification_method=norm_method,
                    result_status=verified_data["verification_status"],
                    masked_student_name=verified_data.get("masked_student_name"),
                    institution_name=verified_data.get("institution_name"),
                    tx_hash=verified_data.get("tx_hash"),
                    chain_id=verified_data.get("chain_id"),
                    pdf_sha256_checked=verified_data.get("uploaded_pdf_sha256"),
                    receipt_code=receipt_code,
                )
            )

    record_audit_log(
        db,
        action="VERIFICATION_RECEIPT_GENERATED",
        entity_type="verification_receipt",
        entity_id=receipt.id,
        actor_user_id=verifier_user.id if verifier_user else None,
        actor_role=verifier_user.role.value if verifier_user else "PUBLIC_VERIFIER",
        metadata={
            "receipt_code": receipt_code,
            "certificate_code": cert_code_val,
            "verification_method": norm_method,
            "verification_status": receipt.verification_status,
            "document_integrity_checked": doc_checked,
        },
        request=request,
    )
    db.commit()
    db.refresh(receipt)
    return receipt


def verify_receipt_integrity(receipt: VerificationReceipt) -> tuple[bool, str, str]:
    expected_snapshot_hash, expected_hmac = compute_receipt_hashes(
        receipt_code=receipt.receipt_code,
        certificate_code=receipt.certificate_code,
        verification_method=receipt.verification_method,
        verification_status=receipt.verification_status,
        verification_label=receipt.verification_label,
        verified_at=receipt.verified_at,
        document_integrity_checked=receipt.document_integrity_checked,
        document_integrity_status=receipt.document_integrity_status,
        registered_hash_sha256=receipt.registered_hash_sha256,
        uploaded_pdf_sha256=receipt.uploaded_pdf_sha256,
        network_name=receipt.network_name,
        chain_id=receipt.chain_id,
        contract_address=receipt.contract_address,
        tx_hash=receipt.tx_hash,
        block_number=receipt.block_number,
        is_development_network=receipt.is_development_network,
        snapshot_payload=receipt.snapshot_payload or {},
    )
    snapshot_ok = hmac.compare_digest(expected_snapshot_hash, receipt.snapshot_hash_sha256 or "")
    sig_ok = hmac.compare_digest(expected_hmac, receipt.signature_hmac or "")
    valid = snapshot_ok and sig_ok
    if valid:
        return (
            True,
            "AUTHENTIC",
            "Server HMAC-SHA256 signature and canonical snapshot digest verified. Receipt contents have not been modified.",
        )
    return (
        False,
        "MODIFIED_OR_INVALID",
        "Receipt authenticity check FAILED: stored receipt fields or snapshot do not match the server integrity signature.",
    )


def validate_verification_receipt(db: Session, *, receipt_code: str) -> dict:
    cleaned_code = (receipt_code or "").strip().upper()
    receipt = db.scalar(select(VerificationReceipt).where(VerificationReceipt.receipt_code == cleaned_code))
    if not receipt:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Verification receipt not found.")

    authenticity_valid, integrity_status, authenticity_msg = verify_receipt_integrity(receipt)
    live_now = datetime.now(timezone.utc).replace(microsecond=0)

    current_status: str | None = None
    current_label: str | None = None
    current_msg: str | None = None
    status_changed = False

    if receipt.certificate_code:
        try:
            live = verify_certificate_against_blockchain(
                db,
                certificate_code=receipt.certificate_code,
                method="ID_LOOKUP",
                verifier_user=None,
                record_history=False,
            )
            current_status = live.get("verification_status")
            current_label = live.get("verification_label")
            current_msg = live.get("message")
            # Ignore expected difference when receipt had DOCUMENT_INTEGRITY_VERIFIED and live check is ID-only
            if current_status:
                if (
                    receipt.verification_status == "DOCUMENT_INTEGRITY_VERIFIED"
                    and current_status == "BLOCKCHAIN_REGISTRATION_CONFIRMED"
                ):
                    status_changed = False
                elif (
                    receipt.verification_status == "DOCUMENT_HASH_MISMATCH"
                    and current_status in ("BLOCKCHAIN_REGISTRATION_CONFIRMED", "BLOCKCHAIN_REGISTRATION_PENDING")
                ):
                    status_changed = False
                else:
                    status_changed = current_status != receipt.verification_status
        except Exception:
            current_status = "BLOCKCHAIN_TEMPORARILY_UNAVAILABLE"
            current_label = STATUS_LABELS["BLOCKCHAIN_TEMPORARILY_UNAVAILABLE"]
            current_msg = "Live status comparison could not be completed because the blockchain node is unavailable."

    return {
        "receipt_code": receipt.receipt_code,
        "authenticity_valid": authenticity_valid,
        "integrity_status": integrity_status,
        "authenticity_message": authenticity_msg,
        "historical_status": receipt.verification_status,
        "historical_label": receipt.verification_label,
        "verified_at": receipt.verified_at,
        "verification_method": receipt.verification_method,
        "document_integrity_checked": receipt.document_integrity_checked,
        "document_integrity_status": receipt.document_integrity_status,
        "is_development_network": receipt.is_development_network,
        "receipt_validation_url": receipt.receipt_validation_url,
        "snapshot_hash_sha256": receipt.snapshot_hash_sha256,
        "signature_hmac": receipt.signature_hmac,
        "download_count": receipt.download_count,
        "certificate_code": receipt.certificate_code,
        "masked_student_name": receipt.masked_student_name,
        "institution_name": receipt.institution_name,
        "network_name": receipt.network_name,
        "chain_id": receipt.chain_id,
        "contract_address": receipt.contract_address,
        "tx_hash": receipt.tx_hash,
        "block_number": receipt.block_number,
        "registered_hash_sha256": receipt.registered_hash_sha256,
        "uploaded_pdf_sha256": receipt.uploaded_pdf_sha256,
        "snapshot_payload": receipt.snapshot_payload or {},
        "current_certificate_status": current_status,
        "current_certificate_label": current_label,
        "current_certificate_message": current_msg,
        "status_changed_since_receipt": status_changed,
        "live_checked_at": live_now,
    }


def _status_theme(status_key: str) -> tuple[colors.Color, colors.Color, str]:
    s = (status_key or "").upper()
    if s in {"DOCUMENT_INTEGRITY_VERIFIED", "BLOCKCHAIN_REGISTRATION_CONFIRMED", "VERIFIED"}:
        return colors.HexColor("#065F46"), colors.HexColor("#D1FAE5"), "VERIFIED" if s == "DOCUMENT_INTEGRITY_VERIFIED" else "CONFIRMED"
    if s in {"CERTIFICATE_REVOKED", "REVOKED", "DOCUMENT_HASH_MISMATCH", "TAMPERED", "LEGACY_VERIFICATION_REJECTED"}:
        return colors.HexColor("#991B1B"), colors.HexColor("#FEE2E2"), "REVOKED" if "REVOKED" in s else "INVALID / TAMPERED"
    if s in {"CERTIFICATE_NOT_FOUND", "UNREGISTERED"}:
        return colors.HexColor("#334155"), colors.HexColor("#F1F5F9"), "NOT FOUND"
    return colors.HexColor("#92400E"), colors.HexColor("#FEF3C7"), "PENDING / ATTN"


def render_verification_receipt_pdf(receipt: VerificationReceipt, *, integrity_valid: bool = True) -> bytes:
    """
    Generate an immutable historical Verification Receipt PDF using ReportLab from
    the frozen database snapshot without altering historical claims.
    """
    buf = io.BytesIO()
    width, height = A4
    c = canvas.Canvas(buf, pagesize=A4)
    c.setTitle(f"CertiChain Verification Receipt - {receipt.receipt_code}")
    c.setAuthor("CertiChain Trust Platform")

    snap = receipt.snapshot_payload or {}
    qr_png = generate_qr_png_bytes(receipt.receipt_validation_url)
    fg_color, bg_color, pill_tag = _status_theme(receipt.verification_status)

    # Top brand header
    c.setFillColor(colors.HexColor("#1E1B4B"))
    c.rect(0, height - 34 * mm, width, 34 * mm, fill=1, stroke=0)

    # Geometric CertiChain shield emblem logo
    c.setFillColor(colors.HexColor("#4F46E5"))
    c.roundRect(16 * mm, height - 25 * mm, 14 * mm, 14 * mm, 3, fill=1, stroke=0)
    c.setStrokeColor(colors.white)
    c.setLineWidth(1.8)
    c.line(19.5 * mm, height - 18.5 * mm, 22 * mm, height - 21 * mm)
    c.line(22 * mm, height - 21 * mm, 26.8 * mm, height - 14.5 * mm)

    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 15.5)
    c.drawString(34 * mm, height - 15 * mm, "CertiChain Verification Receipt")
    c.setFont("Helvetica", 8.8)
    c.setFillColor(colors.HexColor("#C7D2FE"))
    c.drawString(34 * mm, height - 21 * mm, "Universal Blockchain-Based Certificate Verification Platform • Historical Snapshot Receipt")

    c.setFont("Courier-Bold", 8.5)
    c.setFillColor(colors.white)
    c.drawRightString(width - 16 * mm, height - 14.5 * mm, f"Receipt: {receipt.receipt_code}")
    c.setFont("Helvetica", 8)
    c.setFillColor(colors.HexColor("#E0E7FF"))
    c.drawRightString(
        width - 16 * mm,
        height - 20.5 * mm,
        f"Verified: {_format_utc_iso(receipt.verified_at).replace('T', ' ')}",
    )

    # Status summary card + QR on right
    y = height - 42 * mm
    c.setFillColor(bg_color)
    c.setStrokeColor(fg_color)
    c.setLineWidth(1)
    c.roundRect(16 * mm, y - 22 * mm, width - 32 * mm, 25 * mm, 4, fill=1, stroke=1)

    c.setFillColor(fg_color)
    c.setFont("Helvetica-Bold", 11.5)
    c.drawString(21 * mm, y - 4 * mm, f"{receipt.verification_label} [{pill_tag}]")
    c.setFont("Helvetica", 8.4)
    msg_text = str(snap.get("message") or "")
    c.drawString(21 * mm, y - 10.5 * mm, msg_text[:95])
    if len(msg_text) > 95:
        c.drawString(21 * mm, y - 15 * mm, msg_text[95:190])
    c.setFont("Courier-Bold", 7.8)
    c.drawString(
        21 * mm,
        y - 19.8 * mm,
        f"Authenticity: {'AUTHENTIC (HMAC Verified)' if integrity_valid else 'TAMPER ALERT (Signature Mismatch)'}",
    )

    # Warnings for QR-only / Dev network
    y -= 28 * mm
    if not receipt.document_integrity_checked:
        c.setFillColor(colors.HexColor("#FFFBEB"))
        c.setStrokeColor(colors.HexColor("#D97706"))
        c.roundRect(16 * mm, y - 7 * mm, width - 32 * mm, 9 * mm, 3, fill=1, stroke=1)
        c.setFillColor(colors.HexColor("#92400E"))
        c.setFont("Helvetica-Bold", 8)
        c.drawString(
            20 * mm,
            y - 3.8 * mm,
            "DOCUMENT INTEGRITY NOT CHECKED: Receipt reflects ID / QR lookup only without PDF upload.",
        )
        y -= 11 * mm

    if receipt.is_development_network:
        c.setFillColor(colors.HexColor("#F8FAFC"))
        c.setStrokeColor(colors.HexColor("#64748B"))
        c.roundRect(16 * mm, y - 7 * mm, width - 32 * mm, 9 * mm, 3, fill=1, stroke=1)
        c.setFillColor(colors.HexColor("#334155"))
        c.setFont("Helvetica-Bold", 8)
        c.drawString(
            20 * mm,
            y - 3.8 * mm,
            f"DEVELOPMENT NETWORK RECEIPT: Verified on local Anvil / test network (Chain ID {receipt.chain_id}), not Ethereum Mainnet.",
        )
        y -= 11 * mm

    # Section 1: Certificate Information
    c.setFillColor(colors.HexColor("#312E81"))
    c.setFont("Helvetica-Bold", 10.5)
    c.drawString(16 * mm, y - 2 * mm, "1. Certificate Information (Masked Privacy Policy)")
    c.setStrokeColor(colors.HexColor("#CBD5E1"))
    c.setLineWidth(0.6)
    c.line(16 * mm, y - 4.2 * mm, width - 16 * mm, y - 4.2 * mm)

    y -= 10 * mm
    origin_txt = "Legacy (Pre-CertiChain Credential)" if snap.get("credential_origin") == "LEGACY_INSTITUTION_VERIFIED" else "Native CertiChain Credential"
    cert_rows = [
        ("Certificate ID", receipt.certificate_code or "Unmatched Uploaded File"),
        ("Masked Student Name", receipt.masked_student_name or "Not Available (Masked by Default)"),
        ("Issuing Institution", receipt.institution_name or "Not Applicable"),
        ("Certificate Type", str(snap.get("certificate_type") or "Not Applicable")),
        ("Degree / Program", str(snap.get("degree_or_course") or "Not Applicable")),
        ("Issue Date", str(snap.get("issue_date") or "Not Specified")),
        ("Certificate Origin", origin_txt if receipt.certificate_code else "Unknown"),
    ]
    for label, val in cert_rows:
        c.setFont("Helvetica-Bold", 8.5)
        c.setFillColor(colors.HexColor("#475569"))
        c.drawString(16 * mm, y, f"{label}:")
        c.setFont("Helvetica", 8.8)
        c.setFillColor(colors.HexColor("#0F172A"))
        c.drawString(62 * mm, y, str(val)[:85])
        y -= 5.6 * mm

    # Section 2: Verification Results & Blockchain Commitment
    y -= 4 * mm
    c.setFillColor(colors.HexColor("#312E81"))
    c.setFont("Helvetica-Bold", 10.5)
    c.drawString(16 * mm, y, "2. Verification Details & Blockchain Evidence")
    c.line(16 * mm, y - 2.2 * mm, width - 16 * mm, y - 2.2 * mm)

    y -= 8 * mm
    rev_txt = (
        f"REVOKED ({snap.get('revocation_reason_category') or 'Governance Revocation'})"
        if snap.get("is_revoked")
        else "NOT REVOKED"
    )
    ver_rows = [
        ("Verification Method", receipt.verification_method.replace("_", " ")),
        ("Institutional Status", str(snap.get("institutional_verification_status") or "UNKNOWN")),
        ("Blockchain Status", str(snap.get("blockchain_registration_status") or "UNREGISTERED")),
        ("Document Integrity", str(receipt.document_integrity_status)),
        ("Revocation Status", rev_txt),
        ("Blockchain Network", f"{receipt.network_name or 'N/A'} (Chain ID: {receipt.chain_id if receipt.chain_id is not None else 'N/A'})"),
        ("Smart Contract", receipt.contract_address or "Not Deployed / N/A"),
        ("Transaction Hash", receipt.tx_hash or "Pending / Not Anchored"),
        ("Block Number", f"#{receipt.block_number}" if receipt.block_number is not None else "Pending / N/A"),
        ("Registered SHA-256", receipt.registered_hash_sha256 or "N/A"),
        ("Uploaded PDF SHA-256", receipt.uploaded_pdf_sha256 or "Not Uploaded (ID / QR Lookup)"),
    ]
    for label, val in ver_rows:
        c.setFont("Helvetica-Bold", 8.5)
        c.setFillColor(colors.HexColor("#475569"))
        c.drawString(16 * mm, y, f"{label}:")
        is_mono = any(k in label for k in ("Contract", "Transaction", "SHA-256"))
        c.setFont("Courier" if is_mono else "Helvetica", 7.8 if is_mono else 8.8)
        c.setFillColor(colors.HexColor("#0F172A"))
        c.drawString(62 * mm, y, str(val)[:80])
        y -= 5.6 * mm

    # Section 3: Receipt Authentication Box with Embedded QR
    auth_y = max(y - 6 * mm, 42 * mm)
    c.setFillColor(colors.HexColor("#F8FAFC"))
    c.setStrokeColor(colors.HexColor("#CBD5E1"))
    c.roundRect(16 * mm, auth_y - 29 * mm, width - 32 * mm, 33 * mm, 4, fill=1, stroke=1)

    qr_reader = ImageReader(io.BytesIO(qr_png))
    c.drawImage(qr_reader, width - 47 * mm, auth_y - 26.5 * mm, width=27 * mm, height=27 * mm, mask="auto")

    c.setFillColor(colors.HexColor("#312E81"))
    c.setFont("Helvetica-Bold", 9.5)
    c.drawString(20 * mm, auth_y - 2 * mm, "3. Server Receipt Authenticity Proof")
    c.setFont("Helvetica", 7.8)
    c.setFillColor(colors.HexColor("#334155"))
    c.drawString(20 * mm, auth_y - 7.5 * mm, f"Validation URL: {receipt.receipt_validation_url[:72]}")
    c.setFont("Courier", 7.2)
    c.drawString(20 * mm, auth_y - 12.5 * mm, f"Snapshot SHA-256: {receipt.snapshot_hash_sha256}")
    c.drawString(20 * mm, auth_y - 17.5 * mm, f"HMAC-SHA256 Sig:  {receipt.signature_hmac}")
    c.setFont("Helvetica", 7.5)
    c.drawString(20 * mm, auth_y - 23 * mm, f"UTC Timestamp:    {_format_utc_iso(receipt.verified_at)}")
    c.drawString(20 * mm, auth_y - 27 * mm, "Scan the QR code to compare this snapshot against current live status.")

    # Footer disclaimer
    c.setFont("Helvetica", 7.3)
    c.setFillColor(colors.HexColor("#64748B"))
    c.drawString(16 * mm, 16 * mm, RECEIPT_DISCLAIMER[:115])
    if len(RECEIPT_DISCLAIMER) > 115:
        c.drawString(16 * mm, 11.5 * mm, RECEIPT_DISCLAIMER[115:])

    c.showPage()
    c.save()
    return buf.getvalue()


def list_user_receipts(
    db: Session,
    *,
    current_user: User,
    q: str | None = None,
    status_filter: str | None = None,
    method_filter: str | None = None,
    limit: int = 50,
) -> list[VerificationReceipt]:
    from app.models.enums import UserRole

    stmt = select(VerificationReceipt).order_by(VerificationReceipt.created_at.desc())
    if current_user.role != UserRole.SUPER_ADMIN:
        stmt = stmt.where(VerificationReceipt.verifier_user_id == current_user.id)
    if status_filter:
        stmt = stmt.where(VerificationReceipt.verification_status == status_filter.strip().upper())
    if method_filter:
        stmt = stmt.where(VerificationReceipt.verification_method == method_filter.strip().upper())
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                VerificationReceipt.receipt_code.ilike(like),
                VerificationReceipt.certificate_code.ilike(like),
                VerificationReceipt.institution_name.ilike(like),
                VerificationReceipt.masked_student_name.ilike(like),
            )
        )
    return list(db.scalars(stmt.limit(min(max(limit, 1), 200))))
