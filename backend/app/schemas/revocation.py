from datetime import datetime
import uuid
from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import RevocationReasonCode, RevocationRequestStatus


class RevocationGovernanceCreate(BaseModel):
    certificate_id: uuid.UUID
    reason_code: RevocationReasonCode
    reason: str = Field(min_length=5, max_length=1500)
    evidence_notes: str | None = Field(default=None, max_length=1500)


class RevocationDecisionRequest(BaseModel):
    remarks: str = Field(min_length=5, max_length=1000)


class EmergencyRevokeRequest(BaseModel):
    reason_code: RevocationReasonCode
    reason: str = Field(min_length=10, max_length=1500)
    evidence_notes: str | None = Field(default=None, max_length=1500)


class RevocationPrepareResponse(BaseModel):
    revocation_id: uuid.UUID
    request_code: str
    certificate_id: uuid.UUID
    certificate_code: str
    on_chain_certificate_id: str
    reason_code: str
    reason_code_uint8: int
    contract_address: str
    chain_id: int
    network_name: str
    expected_sender_wallet: str
    function_name: str = "revokeCertificate"
    estimated_gas: int = 120000
    abi: list[dict]


class RevocationTxSubmitRequest(BaseModel):
    tx_hash: str = Field(min_length=66, max_length=66)
    sender_wallet: str = Field(min_length=42, max_length=42)


class RevocationHistoryItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    revocation_id: uuid.UUID
    actor_user_id: uuid.UUID | None = None
    actor_role: str
    action: str
    previous_status: str | None = None
    new_status: str
    remarks: str | None = None
    created_at: datetime


class RevocationDetailRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    request_code: str | None = None
    certificate_id: uuid.UUID
    certificate_code: str | None = None
    credential_origin: str | None = None
    student_name: str | None = None
    registration_number: str | None = None
    institution_id: uuid.UUID | None = None
    institution_name: str | None = None
    requested_by_user_id: uuid.UUID
    institution_status_at_request: str
    reason_code: str
    reason_code_uint8: int
    reason_category_label: str
    reason: str
    evidence_notes: str | None = None
    has_supporting_doc: bool = False
    supporting_doc_filename: str | None = None
    request_status: RevocationRequestStatus
    requires_admin_approval: bool
    is_emergency_admin_action: bool
    reviewed_by_user_id: uuid.UUID | None = None
    review_notes: str | None = None
    reviewed_at: datetime | None = None
    revoked_at: datetime | None = None
    completed_at: datetime | None = None
    blockchain_tx_hash: str | None = None
    blockchain_block_number: int | None = None
    chain_id: int | None = None
    network_name: str | None = None
    tx_status: str | None = None
    failure_reason: str | None = None
    history: list[RevocationHistoryItemRead] = []
    created_at: datetime
    updated_at: datetime
