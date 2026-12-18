from datetime import datetime
import uuid
from sqlalchemy import BigInteger, Boolean, DateTime, Enum, ForeignKey, Index, Integer, String, Text, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import RevocationRequestStatus


class CertificateRevocation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "certificate_revocations"
    __table_args__ = (
        Index(
            "uq_active_revocation_per_certificate",
            "certificate_id",
            unique=True,
            postgresql_where=text(
                "request_status IN ("
                "'REQUESTED', 'UNDER_REVIEW', 'PENDING_ADMIN_APPROVAL', "
                "'APPROVED', 'AWAITING_SIGNATURE', 'BLOCKCHAIN_PENDING'"
                ")"
            ),
        ),
    )

    request_code: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True, index=True)
    certificate_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("certificates.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    institution_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("institutions.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    requested_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    institution_status_at_request: Mapped[str] = mapped_column(String(32), nullable=False)
    credential_origin: Mapped[str | None] = mapped_column(String(40), nullable=True)

    reason_code: Mapped[str] = mapped_column(String(48), default="OTHER_AUTHORIZED_REASON", nullable=False)
    reason_code_uint8: Mapped[int] = mapped_column(Integer, default=6, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    supporting_doc_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    supporting_doc_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)

    request_status: Mapped[RevocationRequestStatus] = mapped_column(
        Enum(RevocationRequestStatus, native_enum=False, length=32),
        default=RevocationRequestStatus.PENDING_ADMIN_APPROVAL,
        nullable=False,
        index=True,
    )
    requires_admin_approval: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_emergency_admin_action: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    blockchain_tx_hash: Mapped[str | None] = mapped_column(String(66), unique=True, nullable=True)
    blockchain_block_number: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    chain_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    network_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    contract_address: Mapped[str | None] = mapped_column(String(42), nullable=True)
    tx_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    certificate: Mapped["Certificate"] = relationship("Certificate", back_populates="revocations")
    history: Mapped[list["RevocationReviewHistory"]] = relationship(
        "RevocationReviewHistory",
        back_populates="revocation",
        cascade="all, delete-orphan",
        order_by="RevocationReviewHistory.created_at.asc()",
    )


class RevocationReviewHistory(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "revocation_review_history"

    revocation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("certificate_revocations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    actor_role: Mapped[str] = mapped_column(String(32), nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    previous_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    new_status: Mapped[str] = mapped_column(String(32), nullable=False)
    remarks: Mapped[str | None] = mapped_column(Text, nullable=True)

    revocation: Mapped["CertificateRevocation"] = relationship("CertificateRevocation", back_populates="history")
