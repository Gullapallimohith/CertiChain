from datetime import datetime
import uuid
from sqlalchemy import BigInteger, Boolean, DateTime, Enum, ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import RevocationRequestStatus


class CertificateRevocation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "certificate_revocations"

    certificate_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("certificates.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    requested_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    institution_status_at_request: Mapped[str] = mapped_column(String(32), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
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
    blockchain_tx_hash: Mapped[str | None] = mapped_column(String(66), unique=True, nullable=True)
    blockchain_block_number: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    certificate: Mapped["Certificate"] = relationship("Certificate", back_populates="revocations")
