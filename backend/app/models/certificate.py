from datetime import date, datetime
import uuid
from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import CertificateStatus, CertificateType, CredentialOrigin


class Certificate(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "certificates"
    __table_args__ = (
        Index(
            "uq_certificate_active_no_duplicate",
            "institution_id",
            "student_id",
            "certificate_type",
            "degree_or_course",
            "graduation_year",
            unique=True,
            postgresql_where=text("is_superseded = false"),
        ),
    )

    certificate_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    institution_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("institutions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("students.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    issued_by_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    certificate_type: Mapped[CertificateType] = mapped_column(
        Enum(CertificateType, native_enum=False, length=32),
        nullable=False,
    )
    credential_origin: Mapped[CredentialOrigin] = mapped_column(
        Enum(CredentialOrigin, native_enum=False, length=40),
        default=CredentialOrigin.BLOCKCHAIN_ISSUED,
        nullable=False,
    )
    certificate_title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    degree_or_course: Mapped[str] = mapped_column(String(200), nullable=False)
    department: Mapped[str] = mapped_column(String(150), nullable=False)
    graduation_year: Mapped[int] = mapped_column(Integer, nullable=False)
    issue_date: Mapped[date] = mapped_column(Date, nullable=False)

    signatory_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    signatory_designation: Mapped[str | None] = mapped_column(String(150), nullable=True)
    achievement_details: Mapped[str | None] = mapped_column(Text, nullable=True)

    template_id: Mapped[str] = mapped_column(String(64), default="classic_university", nullable=False)
    template_version: Mapped[str] = mapped_column(String(32), default="v1.0", nullable=False)
    orientation: Mapped[str] = mapped_column(String(16), default="landscape", nullable=False)
    accent_color: Mapped[str] = mapped_column(String(16), default="#312E81", nullable=False)

    document_hash_sha256: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    file_size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    pdf_storage_path: Mapped[str] = mapped_column(String(512), nullable=False)
    qr_storage_path: Mapped[str] = mapped_column(String(512), nullable=False)
    verification_url: Mapped[str] = mapped_column(String(512), nullable=False)
    generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    is_superseded: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    replaced_certificate_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("certificates.id", ondelete="SET NULL"),
        nullable=True,
    )
    replacement_status: Mapped[str | None] = mapped_column(String(48), nullable=True)
    batch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("certificate_issuance_batches.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    status: Mapped[CertificateStatus] = mapped_column(
        Enum(CertificateStatus, native_enum=False, length=40),
        default=CertificateStatus.DRAFT,
        nullable=False,
        index=True,
    )
    blockchain_tx_hash: Mapped[str | None] = mapped_column(String(66), unique=True, nullable=True)
    blockchain_block_number: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    issuer_wallet_address: Mapped[str | None] = mapped_column(String(42), nullable=True)
    on_chain_certificate_id: Mapped[str | None] = mapped_column(String(66), nullable=True, index=True)
    blockchain_registered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    blockchain_network: Mapped[str | None] = mapped_column(String(64), nullable=True)
    blockchain_chain_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    blockchain_contract_address: Mapped[str | None] = mapped_column(String(42), nullable=True)
    reconciliation_required: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    on_chain_anchored: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revocation_reason_code: Mapped[str | None] = mapped_column(String(48), nullable=True)
    revocation_tx_hash: Mapped[str | None] = mapped_column(String(66), nullable=True)
    download_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    institution: Mapped["Institution"] = relationship("Institution", back_populates="certificates")
    student: Mapped["Student"] = relationship("Student", back_populates="certificates")
    revocations: Mapped[list["CertificateRevocation"]] = relationship(
        "CertificateRevocation",
        back_populates="certificate",
    )
