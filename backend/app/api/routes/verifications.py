import io
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_institution, require_roles
from app.core.rate_limit import limiter
from app.core.security import decode_access_token
from app.database.session import get_db
from app.i18n.translator import (
    localize_receipt_validation_payload,
    localize_verification_payload,
    resolve_request_language,
)
from app.models.blockchain import VerificationHistory, VerificationReceipt
from app.models.enums import UserRole
from app.models.institution import Institution
from app.models.user import RevokedToken, User
from app.models.verification_request import CertificateVerificationRequest
from app.schemas.blockchain import (
    PublicBlockchainVerificationResponse,
    VerificationHistoryRead,
    VerificationReceiptCreateRequest,
    VerificationReceiptRead,
    VerificationReceiptValidationResponse,
)
from app.schemas.domain import VerificationRequestRead
from app.services.audit_service import record_audit_log
from app.services.public_verify_service import (
    hash_uploaded_public_pdf,
    normalize_verification_method,
    verify_certificate_against_blockchain,
)
from app.services.verification_receipt_service import (
    create_verification_receipt,
    list_user_receipts,
    render_verification_receipt_pdf,
    validate_verification_receipt,
    verify_receipt_integrity,
)

router = APIRouter(prefix="/verifications", tags=["Verifications"])
optional_bearer = HTTPBearer(auto_error=False)


def _resolve_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(optional_bearer),
    db: Session = Depends(get_db),
) -> User | None:
    if not credentials:
        return None
    try:
        payload = decode_access_token(credentials.credentials)
        jti = payload.get("jti")
        sub = payload.get("sub")
        if not sub:
            return None
        if jti and db.scalar(select(RevokedToken).where(RevokedToken.jti == jti)):
            return None
        user = db.get(User, sub)
        if not user or not user.is_active:
            return None
        if int(payload.get("tv") or 1) != int(user.token_version):
            return None
        return user
    except Exception:
        return None


@router.get("/public/{certificate_code}", response_model=PublicBlockchainVerificationResponse)
@limiter.limit("60/minute")
def public_verify_certificate(
    request: Request,
    certificate_code: str,
    method: str = "ID_LOOKUP",
    lang: str | None = None,
    optional_user: User | None = Depends(_resolve_optional_user),
    db: Session = Depends(get_db),
):
    """
    Live public blockchain verification by Certificate ID or QR payload.
    Enforces masked student name privacy and zero gas cost.
    """
    norm_method = normalize_verification_method(method)
    resolved_lang = resolve_request_language(request, current_user=optional_user, explicit_lang=lang)
    result = verify_certificate_against_blockchain(
        db,
        certificate_code=certificate_code,
        method=norm_method,
        verifier_user=optional_user,
    )
    return localize_verification_payload(result, resolved_lang)


@router.post("/public/verify-pdf", response_model=PublicBlockchainVerificationResponse)
@limiter.limit("30/minute")
async def public_verify_certificate_pdf(
    request: Request,
    file: UploadFile = File(...),
    certificate_code: str | None = Form(default=None),
    lang: str | None = Form(default=None),
    optional_user: User | None = Depends(_resolve_optional_user),
    db: Session = Depends(get_db),
):
    """
    Validates uploaded PDF in memory (extension, MIME, %PDF- magic bytes, ClamAV scan, max size),
    computes exact SHA-256 without persisting the file, and verifies against on-chain CertificateRegistry.
    """
    resolved_lang = resolve_request_language(request, current_user=optional_user, explicit_lang=lang)
    sha256_hex = await hash_uploaded_public_pdf(file, db=db)
    result = verify_certificate_against_blockchain(
        db,
        certificate_code=certificate_code,
        uploaded_pdf_sha256=sha256_hex,
        method="PDF_UPLOAD",
        verifier_user=optional_user,
    )
    return localize_verification_payload(result, resolved_lang)


@router.post("/public/receipts", response_model=VerificationReceiptRead, status_code=status.HTTP_201_CREATED)
@limiter.limit("30/minute")
def generate_public_verification_receipt(
    request: Request,
    body: VerificationReceiptCreateRequest,
    optional_user: User | None = Depends(_resolve_optional_user),
    db: Session = Depends(get_db),
):
    """
    Create an immutable, HMAC-signed Verification Receipt strictly from server-validated
    verification checks (or a signed server attestation token from a recent PDF check).
    """
    return create_verification_receipt(
        db,
        certificate_code=body.certificate_code,
        verification_method=body.verification_method,
        attestation_token=body.attestation_token,
        verifier_user=optional_user,
        request=request,
    )


@router.post("/public/receipts/pdf", response_model=VerificationReceiptRead, status_code=status.HTTP_201_CREATED)
@limiter.limit("20/minute")
async def generate_receipt_from_pdf_upload(
    request: Request,
    file: UploadFile = File(...),
    certificate_code: str | None = Form(default=None),
    optional_user: User | None = Depends(_resolve_optional_user),
    db: Session = Depends(get_db),
):
    """
    Hash uploaded PDF in memory (never saved to disk), verify on-chain, and issue
    a historical Verification Receipt.
    """
    sha256_hex = await hash_uploaded_public_pdf(file, db=db)
    result = verify_certificate_against_blockchain(
        db,
        certificate_code=certificate_code,
        uploaded_pdf_sha256=sha256_hex,
        method="PDF_UPLOAD",
        verifier_user=optional_user,
        record_history=True,
    )
    return create_verification_receipt(
        db,
        direct_verified_result=result,
        verifier_user=optional_user,
        request=request,
    )


@router.get("/public/receipts/{receipt_code}", response_model=VerificationReceiptValidationResponse)
@limiter.limit("60/minute")
def validate_public_verification_receipt(
    request: Request,
    receipt_code: str,
    lang: str | None = None,
    optional_user: User | None = Depends(_resolve_optional_user),
    db: Session = Depends(get_db),
):
    """
    Validate receipt HMAC-SHA256 authenticity and compare the frozen historical
    snapshot against current live certificate status.
    """
    resolved_lang = resolve_request_language(request, current_user=optional_user, explicit_lang=lang)
    result = validate_verification_receipt(db, receipt_code=receipt_code)
    localized = localize_receipt_validation_payload(result, resolved_lang)
    localized["language"] = resolved_lang
    return localized


@router.get("/public/receipts/{receipt_code}/pdf")
@limiter.limit("30/minute")
def download_public_verification_receipt_pdf(
    request: Request,
    receipt_code: str,
    lang: str | None = None,
    mode: str = "selected",
    optional_user: User | None = Depends(_resolve_optional_user),
    db: Session = Depends(get_db),
):
    cleaned = (receipt_code or "").strip().upper()
    receipt = db.scalar(select(VerificationReceipt).where(VerificationReceipt.receipt_code == cleaned))
    if not receipt:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Verification receipt not found.")

    norm_mode = (mode or "selected").strip().lower()
    if norm_mode not in {"english", "selected", "bilingual"}:
        norm_mode = "selected"
    resolved_lang = (
        "en"
        if norm_mode == "english"
        else resolve_request_language(
            request,
            current_user=optional_user,
            explicit_lang=None if (lang or "").strip().lower() == "auto" else lang,
        )
    )

    integrity_valid, _, _ = verify_receipt_integrity(receipt)
    pdf_bytes = render_verification_receipt_pdf(
        receipt,
        integrity_valid=integrity_valid,
        lang=resolved_lang,
        mode=norm_mode,
    )
    receipt.download_count += 1
    record_audit_log(
        db,
        action="VERIFICATION_RECEIPT_DOWNLOADED",
        entity_type="verification_receipt",
        entity_id=receipt.id,
        actor_user_id=optional_user.id if optional_user else None,
        actor_role=optional_user.role.value if optional_user else "PUBLIC_VERIFIER",
        metadata={
            "receipt_code": receipt.receipt_code,
            "integrity_valid": integrity_valid,
            "language": resolved_lang,
            "mode": norm_mode,
        },
        request=request,
    )
    db.commit()

    filename = (
        f"CertiChain_Receipt_{receipt.receipt_code}.pdf"
        if resolved_lang == "en" and norm_mode != "bilingual"
        else f"CertiChain_Receipt_{receipt.receipt_code}_{resolved_lang}.pdf"
    )
    return StreamingResponse(
        io.BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
            "X-CertiChain-Lang": resolved_lang,
            "X-CertiChain-Receipt-Mode": norm_mode,
        },
    )


@router.get("/receipts/my", response_model=list[VerificationReceiptRead])
def list_my_verification_receipts(
    q: str | None = None,
    status_filter: str | None = None,
    method: str | None = None,
    current_user: User = Depends(require_roles(UserRole.EMPLOYER, UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
):
    return list_user_receipts(
        db,
        current_user=current_user,
        q=q,
        status_filter=status_filter,
        method_filter=method,
    )


@router.get("/employer/history", response_model=list[VerificationHistoryRead])
def list_employer_verification_history(
    q: str | None = None,
    status_filter: str | None = None,
    method: str | None = None,
    current_user: User = Depends(require_roles(UserRole.EMPLOYER, UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
):
    stmt = select(VerificationHistory).order_by(VerificationHistory.created_at.desc())
    if current_user.role != UserRole.SUPER_ADMIN:
        stmt = stmt.where(VerificationHistory.verifier_user_id == current_user.id)
    if status_filter:
        stmt = stmt.where(VerificationHistory.result_status == status_filter.strip().upper())
    if method:
        stmt = stmt.where(VerificationHistory.verification_method == method.strip().upper())
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                VerificationHistory.certificate_code.ilike(like),
                VerificationHistory.institution_name.ilike(like),
                VerificationHistory.masked_student_name.ilike(like),
                VerificationHistory.receipt_code.ilike(like),
            )
        )
    return list(db.scalars(stmt.limit(100)))


@router.get("/requests/my", response_model=list[VerificationRequestRead])
def list_my_verification_requests(
    current_user: User = Depends(require_roles(UserRole.STUDENT)),
    db: Session = Depends(get_db),
) -> list[CertificateVerificationRequest]:
    stmt = (
        select(CertificateVerificationRequest)
        .where(CertificateVerificationRequest.student_user_id == current_user.id)
        .order_by(CertificateVerificationRequest.created_at.desc())
    )
    return list(db.scalars(stmt))


@router.get("/requests/institution", response_model=list[VerificationRequestRead])
def list_institution_verification_requests(
    institution: Institution = Depends(get_current_institution),
    db: Session = Depends(get_db),
) -> list[CertificateVerificationRequest]:
    stmt = (
        select(CertificateVerificationRequest)
        .where(CertificateVerificationRequest.target_institution_id == institution.id)
        .order_by(CertificateVerificationRequest.created_at.desc())
    )
    return list(db.scalars(stmt))
