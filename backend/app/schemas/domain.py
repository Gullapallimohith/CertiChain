from datetime import date, datetime
import uuid
from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.enums import (
    CertificateStatus,
    CertificateType,
    CredentialOrigin,
    RevocationRequestStatus,
    VerificationRequestStatus,
)


class StudentCreate(BaseModel):
    registration_number: str = Field(min_length=2, max_length=100)
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    department: str = Field(min_length=2, max_length=150)
    program: str = Field(min_length=2, max_length=150)
    enrollment_year: int | None = Field(default=None, ge=1950, le=2100)
    graduation_year: int | None = Field(default=None, ge=1950, le=2100)


class StudentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    institution_id: uuid.UUID
    user_id: uuid.UUID | None = None
    registration_number: str
    full_name: str
    email: EmailStr
    department: str
    program: str
    enrollment_year: int | None = None
    graduation_year: int | None = None
    created_at: datetime


class CertificateRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    certificate_code: str
    institution_id: uuid.UUID
    student_id: uuid.UUID
    certificate_type: CertificateType
    credential_origin: CredentialOrigin
    degree_or_course: str
    department: str
    graduation_year: int
    issue_date: date
    document_hash_sha256: str
    status: CertificateStatus
    on_chain_anchored: bool
    created_at: datetime


class PublicCertificateVerificationRead(BaseModel):
    certificate_code: str
    masked_student_name: str
    degree_or_course: str
    institution_name: str
    institution_status: str
    issue_date: date
    verification_status: str
    credential_origin: CredentialOrigin
    privacy_notice: str = (
        "Student PII is masked by default. Full identity access requires an authorized consent workflow."
    )


class VerificationRequestRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    request_code: str
    student_user_id: uuid.UUID
    target_institution_id: uuid.UUID
    claimed_registration_number: str
    claimed_student_name: str
    claimed_degree_or_course: str
    claimed_department: str
    claimed_graduation_year: int
    certificate_type: CertificateType
    status: VerificationRequestStatus
    created_at: datetime


class RevocationRequestCreate(BaseModel):
    reason: str = Field(min_length=5, max_length=1000)


class RevocationRequestRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    certificate_id: uuid.UUID
    requested_by_user_id: uuid.UUID
    institution_status_at_request: str
    reason: str
    request_status: RevocationRequestStatus
    requires_admin_approval: bool
    is_emergency_admin_action: bool
    review_notes: str | None = None
    created_at: datetime


class AuditLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_user_id: uuid.UUID | None = None
    actor_role: str | None = None
    action: str
    entity_type: str
    entity_id: uuid.UUID | None = None
    ip_address: str | None = None
    metadata_json: dict | None = None
    created_at: datetime


class PlatformAnalyticsRead(BaseModel):
    total_users: int
    total_institutions: int
    pending_institutions: int
    under_review_institutions: int
    approved_institutions: int
    rejected_institutions: int
    suspended_institutions: int
    total_students: int
    total_certificates: int
    pending_blockchain_certificates: int = 0
    total_verification_requests: int
    pending_revocation_requests: int
    certificates_by_institution: list[dict] = []
    certificates_by_type: list[dict] = []
    recent_certificates: list[dict] = []
