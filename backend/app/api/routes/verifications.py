from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_institution, require_roles
from app.core.rate_limit import limiter
from app.core.security import decode_access_token
from app.database.session import get_db
from app.models.blockchain import VerificationHistory
from app.models.enums import UserRole
from app.models.institution import Institution
from app.models.user import RevokedToken, User
from app.models.verification_request import CertificateVerificationRequest
from app.schemas.blockchain import PublicBlockchainVerificationResponse, VerificationHistoryRead
from app.schemas.domain import VerificationRequestRead
from app.services.public_verify_service import hash_uploaded_public_pdf, verify_certificate_against_blockchain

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
        return user if (user and user.is_active) else None
    except Exception:
        return None


@router.get("/public/{certificate_code}", response_model=PublicBlockchainVerificationResponse)
@limiter.limit("60/minute")
def public_verify_certificate(
    request: Request,
    certificate_code: str,
    method: str = "ID_LOOKUP",
    optional_user: User | None = Depends(_resolve_optional_user),
    db: Session = Depends(get_db),
):
    """
    Live public blockchain verification by Certificate ID or QR URL payload.
    Enforces masked student name privacy and zero gas cost.
    """
    norm_method = "QR_URL" if method.upper() == "QR_URL" else "ID_LOOKUP"
    return verify_certificate_against_blockchain(
        db,
        certificate_code=certificate_code,
        method=norm_method,
        verifier_user=optional_user,
    )


@router.post("/public/verify-pdf", response_model=PublicBlockchainVerificationResponse)
@limiter.limit("30/minute")
async def public_verify_certificate_pdf(
    request: Request,
    file: UploadFile = File(...),
    certificate_code: str | None = Form(default=None),
    optional_user: User | None = Depends(_resolve_optional_user),
    db: Session = Depends(get_db),
):
    """
    Validates uploaded PDF in memory (extension, MIME, %PDF- magic bytes, max size),
    computes exact SHA-256 without storing the file, and verifies against on-chain CertificateRegistry.
    """
    sha256_hex = await hash_uploaded_public_pdf(file)
    return verify_certificate_against_blockchain(
        db,
        certificate_code=certificate_code,
        uploaded_pdf_sha256=sha256_hex,
        method="PDF_UPLOAD",
        verifier_user=optional_user,
    )


@router.get("/employer/history", response_model=list[VerificationHistoryRead])
def list_employer_verification_history(
    current_user: User = Depends(require_roles(UserRole.EMPLOYER, UserRole.SUPER_ADMIN)),
    db: Session = Depends(get_db),
):
    stmt = select(VerificationHistory).order_by(VerificationHistory.created_at.desc())
    if current_user.role != UserRole.SUPER_ADMIN:
        stmt = stmt.where(VerificationHistory.verifier_user_id == current_user.id)
    return list(db.scalars(stmt.limit(50)))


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
