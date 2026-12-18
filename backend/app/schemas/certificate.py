from datetime import date, datetime
import uuid
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import CertificateStatus, CertificateType, CredentialOrigin


class CertificateTemplateInfo(BaseModel):
    id: str
    name: str
    version: str
    description: str
    default_accent_color: str
    recommended_orientation: str


class CertificateDraftCreate(BaseModel):
    student_id: uuid.UUID
    certificate_type: CertificateType
    certificate_title: str = Field(min_length=3, max_length=200)
    degree_or_course: str = Field(min_length=2, max_length=200)
    department: str = Field(min_length=2, max_length=150)
    graduation_year: int = Field(ge=1950, le=2100)
    issue_date: date
    signatory_name: str = Field(min_length=2, max_length=150)
    signatory_designation: str = Field(min_length=2, max_length=150)
    achievement_details: str | None = Field(default=None, max_length=1000)
    template_id: str = Field(default="classic_university", max_length=64)
    orientation: str = Field(default="landscape", pattern=r"^(landscape|portrait)$")
    accent_color: str = Field(default="#312E81", pattern=r"^#[0-9A-Fa-f]{6}$")
    finalize_immediately: bool = False


class CertificateDraftUpdate(BaseModel):
    certificate_type: CertificateType | None = None
    certificate_title: str | None = Field(default=None, min_length=3, max_length=200)
    degree_or_course: str | None = Field(default=None, min_length=2, max_length=200)
    department: str | None = Field(default=None, min_length=2, max_length=150)
    graduation_year: int | None = Field(default=None, ge=1950, le=2100)
    issue_date: date | None = None
    signatory_name: str | None = Field(default=None, min_length=2, max_length=150)
    signatory_designation: str | None = Field(default=None, min_length=2, max_length=150)
    achievement_details: str | None = Field(default=None, max_length=1000)
    template_id: str | None = Field(default=None, max_length=64)
    orientation: str | None = Field(default=None, pattern=r"^(landscape|portrait)$")
    accent_color: str | None = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")


class CertificateReplaceRequest(BaseModel):
    certificate_title: str | None = Field(default=None, min_length=3, max_length=200)
    degree_or_course: str | None = Field(default=None, min_length=2, max_length=200)
    department: str | None = Field(default=None, min_length=2, max_length=150)
    graduation_year: int | None = Field(default=None, ge=1950, le=2100)
    issue_date: date | None = None
    signatory_name: str | None = Field(default=None, min_length=2, max_length=150)
    signatory_designation: str | None = Field(default=None, min_length=2, max_length=150)
    achievement_details: str | None = Field(default=None, max_length=1000)
    template_id: str | None = Field(default=None, max_length=64)
    orientation: str | None = Field(default=None, pattern=r"^(landscape|portrait)$")
    accent_color: str | None = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")
    replacement_reason: str = Field(min_length=5, max_length=500)


class CertificateDetailRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    certificate_code: str
    institution_id: uuid.UUID
    student_id: uuid.UUID
    student_name: str | None = None
    student_registration_number: str | None = None
    institution_name: str | None = None
    certificate_type: CertificateType
    credential_origin: CredentialOrigin
    certificate_title: str | None = None
    degree_or_course: str
    department: str
    graduation_year: int
    issue_date: date
    signatory_name: str | None = None
    signatory_designation: str | None = None
    achievement_details: str | None = None
    template_id: str
    template_version: str
    orientation: str
    accent_color: str
    document_hash_sha256: str
    file_size_bytes: int | None = None
    verification_url: str
    generated_at: datetime | None = None
    version: int
    is_superseded: bool
    replaced_certificate_id: uuid.UUID | None = None
    replacement_status: str | None = None
    batch_id: uuid.UUID | None = None
    status: CertificateStatus
    on_chain_anchored: bool
    on_chain_certificate_id: str | None = None
    blockchain_tx_hash: str | None = None
    blockchain_block_number: int | None = None
    issuer_wallet_address: str | None = None
    blockchain_registered_at: datetime | None = None
    blockchain_network: str | None = None
    blockchain_chain_id: int | None = None
    blockchain_contract_address: str | None = None
    revoked_at: datetime | None = None
    revocation_reason_code: str | None = None
    revocation_tx_hash: str | None = None
    reconciliation_required: bool = False
    download_count: int
    created_at: datetime
    updated_at: datetime


class CertificateListResponse(BaseModel):
    items: list[CertificateDetailRead]
    total: int
    page: int
    page_size: int
    stats: dict[str, int]


class CertificateIntegrityCheckResponse(BaseModel):
    certificate_code: str
    expected_hash_sha256: str
    computed_hash_sha256: str
    integrity_valid: bool
    message: str
