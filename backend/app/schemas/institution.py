from datetime import datetime
import uuid
from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.enums import (
    DocumentVerificationStatus,
    InstitutionDocumentType,
    InstitutionStatus,
    RepresentativeInvitationStatus,
)


class RepresentativeCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    designation: str = Field(min_length=2, max_length=120)
    official_email: EmailStr
    phone: str = Field(min_length=6, max_length=30)
    wallet_address: str | None = Field(default=None, pattern=r"^0x[a-fA-F0-9]{40}$")
    is_primary: bool = False


class RepresentativeUpdate(BaseModel):
    designation: str | None = Field(default=None, min_length=2, max_length=120)
    phone: str | None = Field(default=None, min_length=6, max_length=30)
    is_active: bool | None = None


class RepresentativeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    institution_id: uuid.UUID
    user_id: uuid.UUID | None = None
    full_name: str
    designation: str
    official_email: EmailStr
    phone: str
    wallet_address: str | None = None
    is_primary: bool
    is_active: bool
    invitation_status: RepresentativeInvitationStatus
    invited_at: datetime | None = None
    activated_at: datetime | None = None
    created_at: datetime


class RepresentativeInviteResponse(BaseModel):
    representative: RepresentativeRead
    activation_token: str | None = None
    email_delivery_status: str


class InstitutionDocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    institution_id: uuid.UUID
    document_type: InstitutionDocumentType
    original_filename: str
    mime_type: str
    file_size_bytes: int
    file_hash_sha256: str
    verification_status: DocumentVerificationStatus
    reviewer_notes: str | None = None
    malware_scan_status: str
    created_at: datetime


class VerificationHistoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    institution_id: uuid.UUID
    previous_status: str
    new_status: str
    action_type: str
    actor_user_id: uuid.UUID | None = None
    actor_name: str | None = None
    remarks: str | None = None
    created_at: datetime


class InstitutionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner_user_id: uuid.UUID
    name: str
    institution_code: str
    registration_number: str
    institution_type: str
    affiliated_university: str | None = None
    year_of_establishment: int | None = None
    official_email: str | None = None
    contact_number: str | None = None
    accreditation_details: str | None = None
    address_line: str | None = None
    country: str
    state: str | None = None
    city: str | None = None
    postal_code: str | None = None
    official_domain: str
    website_url: str | None = None
    wallet_address: str | None = None
    wallet_verified: bool = False
    blockchain_authorized: bool = False
    blockchain_suspended: bool = False
    blockchain_auth_tx_hash: str | None = None
    blockchain_authorized_at: datetime | None = None
    status: InstitutionStatus
    can_issue_certificates: bool
    correction_requested: bool
    status_reason: str | None = None
    reviewed_by: uuid.UUID | None = None
    reviewed_at: datetime | None = None
    accreditation_disclaimer_accepted: bool
    created_at: datetime
    updated_at: datetime
    authorization_note: str = (
        "CertiChain approval grants platform certificate-issuance permission only; "
        "it does not independently prove government or statutory accreditation."
    )


class InstitutionProfileUpdate(BaseModel):
    website_url: str | None = Field(default=None, max_length=255)
    affiliated_university: str | None = Field(default=None, max_length=255)
    year_of_establishment: int | None = Field(default=None, ge=1600, le=2100)
    official_email: EmailStr | None = None
    contact_number: str | None = Field(default=None, max_length=30)
    accreditation_details: str | None = Field(default=None, max_length=2000)
    address_line: str | None = Field(default=None, max_length=255)
    state: str | None = Field(default=None, max_length=100)
    city: str | None = Field(default=None, max_length=100)
    postal_code: str | None = Field(default=None, max_length=32)
    wallet_address: str | None = Field(default=None, pattern=r"^0x[a-fA-F0-9]{40}$")


class InstitutionResubmitRequest(BaseModel):
    institution_name: str | None = Field(default=None, min_length=3, max_length=255)
    affiliated_university: str | None = Field(default=None, max_length=255)
    year_of_establishment: int | None = Field(default=None, ge=1600, le=2100)
    official_email: EmailStr | None = None
    contact_number: str | None = Field(default=None, max_length=30)
    accreditation_details: str | None = Field(default=None, max_length=2000)
    address_line: str | None = Field(default=None, max_length=255)
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    country: str | None = Field(default=None, min_length=2, max_length=100)
    postal_code: str | None = Field(default=None, max_length=32)
    website_url: str | None = Field(default=None, max_length=255)
    resubmission_notes: str = Field(min_length=5, max_length=1000)


class InstitutionTrustDecision(BaseModel):
    reason: str = Field(min_length=5, max_length=1000)


class InstitutionIssuanceCapabilityRead(BaseModel):
    institution_id: uuid.UUID
    status: InstitutionStatus
    can_issue_new_certificates: bool
    can_request_revocation_of_existing: bool
    message: str


class AdminInstitutionListItem(BaseModel):
    institution: InstitutionRead
    primary_representative: RepresentativeRead | None = None
    documents_count: int
    representatives_count: int


class AdminInstitutionListResponse(BaseModel):
    items: list[AdminInstitutionListItem]
    total: int
    page: int
    page_size: int
    counts: dict[str, int]


class AdminInstitutionDossierRead(BaseModel):
    institution: InstitutionRead
    representatives: list[RepresentativeRead]
    documents: list[InstitutionDocumentRead]
    verification_history: list[VerificationHistoryRead]
