from datetime import datetime
import uuid
from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import (
    BlockchainTransactionStatus,
    BlockchainTransactionType,
    InstitutionBlockchainAuthStatus,
)


class BlockchainDeployment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "blockchain_deployments"
    __table_args__ = (
        UniqueConstraint(
            "chain_id",
            "contract_address",
            "deployment_block_hash",
            name="uq_deployment_identity",
        ),
    )

    network_name: Mapped[str] = mapped_column(String(64), nullable=False)
    chain_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    contract_address: Mapped[str] = mapped_column(String(42), nullable=False, index=True)
    deployment_tx_hash: Mapped[str] = mapped_column(String(66), nullable=False)
    deployment_block_number: Mapped[int] = mapped_column(BigInteger, nullable=False)
    deployment_block_hash: Mapped[str] = mapped_column(String(66), nullable=False, index=True)
    deployed_at_iso: Mapped[str | None] = mapped_column(String(64), nullable=True)
    abi_hash_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class InstitutionWallet(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "institution_wallets"
    __table_args__ = (
        Index(
            "uq_active_institution_wallet_address",
            "wallet_address",
            unique=True,
            postgresql_where=text("is_active = true"),
        ),
        Index(
            "uq_one_active_primary_wallet_per_inst",
            "institution_id",
            unique=True,
            postgresql_where=text("is_active = true AND is_primary = true"),
        ),
    )

    institution_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("institutions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    wallet_address: Mapped[str] = mapped_column(String(42), nullable=False, index=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    ownership_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verified_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    blockchain_auth_status: Mapped[InstitutionBlockchainAuthStatus] = mapped_column(
        Enum(InstitutionBlockchainAuthStatus, native_enum=False, length=32),
        default=InstitutionBlockchainAuthStatus.NOT_AUTHORIZED,
        nullable=False,
        index=True,
    )
    auth_tx_hash: Mapped[str | None] = mapped_column(String(66), nullable=True)
    authorized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    suspended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    change_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_dev_wallet: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class WalletOwnershipChallenge(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "wallet_ownership_challenges"

    institution_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("institutions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    requested_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    wallet_address: Mapped[str] = mapped_column(String(42), nullable=False, index=True)
    nonce: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    challenge_message: Mapped[str] = mapped_column(Text, nullable=False)
    chain_id: Mapped[int] = mapped_column(Integer, nullable=False)
    is_change_request: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    change_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    consumed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    signature_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)


class BlockchainTransaction(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "blockchain_transactions"
    __table_args__ = (
        Index(
            "uq_chain_contract_tx_hash",
            "chain_id",
            "contract_address",
            "tx_hash",
            unique=True,
            postgresql_where=text("tx_hash IS NOT NULL"),
        ),
        Index(
            "uq_active_cert_registration_tx",
            "certificate_id",
            unique=True,
            postgresql_where=text(
                "certificate_id IS NOT NULL "
                "AND transaction_type = 'REGISTER_CERTIFICATE' "
                "AND status IN ('AWAITING_SIGNATURE', 'SUBMITTED', 'CONFIRMING', 'CONFIRMED')"
            ),
        ),
        Index(
            "uq_active_cert_revocation_tx",
            "certificate_id",
            unique=True,
            postgresql_where=text(
                "certificate_id IS NOT NULL "
                "AND transaction_type = 'REVOKE_CERTIFICATE' "
                "AND status IN ('AWAITING_SIGNATURE', 'SUBMITTED', 'CONFIRMING', 'CONFIRMED')"
            ),
        ),
    )

    transaction_type: Mapped[BlockchainTransactionType] = mapped_column(
        Enum(BlockchainTransactionType, native_enum=False, length=40),
        nullable=False,
        index=True,
    )
    tx_hash: Mapped[str | None] = mapped_column(String(66), nullable=True, index=True)
    certificate_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("certificates.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    institution_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("institutions.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    initiated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    batch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("certificate_issuance_batches.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    revocation_request_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("certificate_revocations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    chain_id: Mapped[int] = mapped_column(Integer, nullable=False)
    network_name: Mapped[str] = mapped_column(String(64), default="docker", nullable=False)
    contract_address: Mapped[str] = mapped_column(String(42), nullable=False)
    deployment_block_hash: Mapped[str | None] = mapped_column(String(66), nullable=True)

    sender_wallet: Mapped[str] = mapped_column(String(42), nullable=False)
    target_wallet: Mapped[str | None] = mapped_column(String(42), nullable=True)
    on_chain_certificate_id: Mapped[str | None] = mapped_column(String(66), nullable=True, index=True)
    document_hash_bytes32: Mapped[str | None] = mapped_column(String(66), nullable=True)

    block_number: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    block_hash: Mapped[str | None] = mapped_column(String(66), nullable=True)
    gas_used: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    confirmation_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    required_confirmations: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    status: Mapped[BlockchainTransactionStatus] = mapped_column(
        Enum(BlockchainTransactionStatus, native_enum=False, length=32),
        default=BlockchainTransactionStatus.NOT_SUBMITTED,
        nullable=False,
        index=True,
    )
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_event_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    nonce_used: Mapped[int | None] = mapped_column(Integer, nullable=True)


class BlockchainReconciliationRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "blockchain_reconciliation_records"

    entity_type: Mapped[str] = mapped_column(String(32), nullable=False)
    certificate_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("certificates.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    institution_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("institutions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    issue_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(16), default="WARNING", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="OPEN", nullable=False, index=True)
    expected_state_json: Mapped[dict | None] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"),
        nullable=True,
    )
    observed_state_json: Mapped[dict | None] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"),
        nullable=True,
    )
    resolution_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class VerificationHistory(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "verification_history"

    verifier_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    certificate_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    certificate_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("certificates.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    verification_method: Mapped[str] = mapped_column(String(32), nullable=False)
    result_status: Mapped[str] = mapped_column(String(48), nullable=False)
    masked_student_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    institution_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    tx_hash: Mapped[str | None] = mapped_column(String(66), nullable=True)
    chain_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pdf_sha256_checked: Mapped[str | None] = mapped_column(String(64), nullable=True)
    receipt_code: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)


class VerificationReceipt(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "verification_receipts"
    __table_args__ = (
        Index("ix_verification_receipts_verifier_created", "verifier_user_id", "created_at"),
    )

    receipt_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    verifier_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    certificate_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("certificates.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    legacy_request_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("certificate_verification_requests.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    certificate_code: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    verification_method: Mapped[str] = mapped_column(String(32), nullable=False)
    verification_status: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    verification_label: Mapped[str] = mapped_column(String(160), nullable=False)
    masked_student_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    institution_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    network_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    chain_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    contract_address: Mapped[str | None] = mapped_column(String(42), nullable=True)
    tx_hash: Mapped[str | None] = mapped_column(String(66), nullable=True)
    block_number: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    is_development_network: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    document_integrity_checked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    document_integrity_status: Mapped[str] = mapped_column(String(32), default="NOT_CHECKED", nullable=False)
    registered_hash_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    uploaded_pdf_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    receipt_validation_url: Mapped[str] = mapped_column(String(512), nullable=False)
    verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    snapshot_payload: Mapped[dict] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"),
        nullable=False,
    )
    snapshot_hash_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    signature_hmac: Mapped[str] = mapped_column(String(64), nullable=False)
    download_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
