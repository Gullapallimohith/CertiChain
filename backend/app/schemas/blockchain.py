from datetime import date, datetime
import uuid
from pydantic import BaseModel, ConfigDict, Field


class BlockchainHealthRead(BaseModel):
    rpc_connected: bool
    expected_chain_id: int
    actual_chain_id: int | None = None
    chain_id_match: bool = False
    network_name: str = "unknown"
    contract_address: str | None = None
    deployment_block_number: int | None = None
    deployment_block_hash: str | None = None
    deployment_tx_hash: str | None = None
    bytecode_present: bool = False
    deployment_identity_valid: bool = False
    stale_metadata_detected: bool = False
    chain_reset_detected: bool = False
    latest_block_number: int | None = None
    admin_signer_configured: bool = False
    admin_signer_address: str | None = None
    monitor_running: bool = False
    pending_transactions: int = 0
    confirming_transactions: int = 0
    confirmed_transactions: int = 0
    failed_transactions: int = 0
    open_reconciliations: int = 0
    status_label: str = "DEGRADED"
    message: str = ""
    block_explorer_base_url: str | None = None


class WalletChallengeCreate(BaseModel):
    wallet_address: str = Field(min_length=42, max_length=42)
    is_change_request: bool = False
    change_reason: str | None = Field(default=None, max_length=500)


class WalletChallengeRead(BaseModel):
    challenge_id: uuid.UUID
    wallet_address: str
    nonce: str
    challenge_message: str
    chain_id: int
    expires_at: datetime
    is_change_request: bool


class WalletChallengeVerifyRequest(BaseModel):
    challenge_id: uuid.UUID
    signature: str = Field(min_length=130, max_length=200)


class InstitutionWalletRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    institution_id: uuid.UUID
    wallet_address: str
    is_primary: bool
    is_active: bool
    ownership_verified: bool
    verified_at: datetime | None = None
    blockchain_auth_status: str
    auth_tx_hash: str | None = None
    authorized_at: datetime | None = None
    suspended_at: datetime | None = None
    change_reason: str | None = None
    is_dev_wallet: bool = False
    created_at: datetime


class AdminBlockchainActionRequest(BaseModel):
    tx_hash: str | None = Field(default=None, min_length=66, max_length=66)
    reason: str | None = Field(default=None, max_length=500)


class CertificateBlockchainPrepareResponse(BaseModel):
    certificate_id: uuid.UUID
    certificate_code: str
    on_chain_certificate_id: str
    document_hash_bytes32: str
    contract_address: str
    chain_id: int
    network_name: str
    issuer_wallet: str
    already_registered_on_chain: bool
    estimated_gas: int | None = None
    abi: list[dict]


class BlockchainTxSubmitRequest(BaseModel):
    tx_hash: str = Field(min_length=66, max_length=66)
    sender_wallet: str = Field(min_length=42, max_length=42)


class BlockchainTransactionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    transaction_type: str
    tx_hash: str | None = None
    certificate_id: uuid.UUID | None = None
    institution_id: uuid.UUID | None = None
    chain_id: int
    network_name: str
    contract_address: str
    sender_wallet: str
    target_wallet: str | None = None
    on_chain_certificate_id: str | None = None
    document_hash_bytes32: str | None = None
    block_number: int | None = None
    block_hash: str | None = None
    gas_used: int | None = None
    confirmation_count: int
    required_confirmations: int
    status: str
    submitted_at: datetime | None = None
    confirmed_at: datetime | None = None
    failure_reason: str | None = None
    raw_event_verified: bool = False
    created_at: datetime


class BlockchainReconciliationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    entity_type: str
    certificate_id: uuid.UUID | None = None
    institution_id: uuid.UUID | None = None
    issue_type: str
    severity: str
    status: str
    expected_state_json: dict | None = None
    observed_state_json: dict | None = None
    resolution_notes: str | None = None
    resolved_at: datetime | None = None
    created_at: datetime


class ResolveReconciliationRequest(BaseModel):
    action: str = Field(pattern="^(MARK_RESOLVED|SYNC_REVOCATION_FROM_CHAIN|REQUEUE_FOR_REGISTRATION)$")
    resolution_notes: str = Field(min_length=5, max_length=1000)


class VerificationStepItem(BaseModel):
    key: str
    label: str
    status: str  # COMPLETED | FAILED | PENDING | SKIPPED | NOT_CHECKED
    detail: str


class PublicBlockchainVerificationResponse(BaseModel):
    certificate_code: str | None = None
    verification_status: str
    verification_label: str
    message: str
    verification_method: str = "ID_LOOKUP"
    pdf_checked: bool = False
    uploaded_pdf_sha256: str | None = None
    registered_hash_sha256: str | None = None
    masked_student_name: str | None = None
    degree_or_course: str | None = None
    certificate_title: str | None = None
    certificate_type: str | None = None
    institution_name: str | None = None
    institution_status: str | None = None
    issue_date: date | None = None
    credential_origin: str | None = None
    origin_label: str | None = None
    legacy_status: str | None = None
    institution_verified: bool = False
    original_certificate_number: str | None = None
    institutional_verification_status: str = "UNKNOWN"
    blockchain_registration_status: str = "UNREGISTERED"
    document_integrity_status: str = "NOT_CHECKED"
    on_chain_anchored: bool = False
    blockchain_registered_at: datetime | None = None
    tx_hash: str | None = None
    block_number: int | None = None
    network_name: str | None = None
    chain_id: int | None = None
    contract_address: str | None = None
    is_development_network: bool = False
    is_revoked: bool = False
    revoked_at: datetime | None = None
    revocation_reason_category: str | None = None
    revocation_tx_hash: str | None = None
    is_superseded: bool = False
    superseded_by_code: str | None = None
    verified_at: datetime
    verification_steps: list[VerificationStepItem] = Field(default_factory=list)
    receipt_attestation_token: str | None = None
    language: str = "en"
    privacy_notice: str = (
        "Student PII is masked by default. Public lookups do not expose full student names, registration numbers, or private PDFs."
    )


class VerificationHistoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    certificate_code: str
    verification_method: str
    result_status: str
    masked_student_name: str | None = None
    institution_name: str | None = None
    tx_hash: str | None = None
    chain_id: int | None = None
    receipt_code: str | None = None
    created_at: datetime


class VerificationReceiptCreateRequest(BaseModel):
    certificate_code: str | None = Field(default=None, max_length=120)
    verification_method: str = Field(default="ID_LOOKUP", max_length=32)
    attestation_token: str | None = Field(default=None, max_length=8192)


class VerificationReceiptRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    receipt_code: str
    certificate_code: str | None = None
    verification_method: str
    verification_status: str
    verification_label: str
    masked_student_name: str | None = None
    institution_name: str | None = None
    network_name: str | None = None
    chain_id: int | None = None
    contract_address: str | None = None
    tx_hash: str | None = None
    block_number: int | None = None
    is_development_network: bool
    document_integrity_checked: bool
    document_integrity_status: str
    registered_hash_sha256: str | None = None
    uploaded_pdf_sha256: str | None = None
    receipt_validation_url: str
    verified_at: datetime
    snapshot_payload: dict
    snapshot_hash_sha256: str
    signature_hmac: str
    download_count: int = 0
    created_at: datetime


class VerificationReceiptValidationResponse(BaseModel):
    receipt_code: str
    authenticity_valid: bool
    integrity_status: str  # AUTHENTIC | MODIFIED_OR_INVALID
    authenticity_message: str
    historical_status: str
    historical_label: str
    verified_at: datetime
    verification_method: str
    document_integrity_checked: bool
    document_integrity_status: str
    is_development_network: bool
    receipt_validation_url: str
    snapshot_hash_sha256: str
    signature_hmac: str
    download_count: int
    certificate_code: str | None = None
    masked_student_name: str | None = None
    institution_name: str | None = None
    network_name: str | None = None
    chain_id: int | None = None
    contract_address: str | None = None
    tx_hash: str | None = None
    block_number: int | None = None
    registered_hash_sha256: str | None = None
    uploaded_pdf_sha256: str | None = None
    snapshot_payload: dict
    current_certificate_status: str | None = None
    current_certificate_label: str | None = None
    current_certificate_message: str | None = None
    status_changed_since_receipt: bool = False
    live_checked_at: datetime
    language: str = "en"
