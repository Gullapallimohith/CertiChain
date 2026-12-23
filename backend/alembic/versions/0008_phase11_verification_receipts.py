"""Phase 11 smart QR verification receipts and verification history linking

Revision ID: 0008_phase11_receipts
Revises: 0007_phase10_hardening
Create Date: 2026-12-23
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0008_phase11_receipts"
down_revision: Union[str, None] = "0007_phase10_hardening"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("verification_history", sa.Column("receipt_code", sa.String(length=64), nullable=True))
    op.create_index("ix_verification_history_receipt_code", "verification_history", ["receipt_code"])

    op.create_table(
        "verification_receipts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("receipt_code", sa.String(length=64), nullable=False),
        sa.Column("verifier_user_id", sa.Uuid(), nullable=True),
        sa.Column("certificate_id", sa.Uuid(), nullable=True),
        sa.Column("legacy_request_id", sa.Uuid(), nullable=True),
        sa.Column("certificate_code", sa.String(length=64), nullable=True),
        sa.Column("verification_method", sa.String(length=32), nullable=False),
        sa.Column("verification_status", sa.String(length=48), nullable=False),
        sa.Column("verification_label", sa.String(length=160), nullable=False),
        sa.Column("masked_student_name", sa.String(length=160), nullable=True),
        sa.Column("institution_name", sa.String(length=255), nullable=True),
        sa.Column("network_name", sa.String(length=64), nullable=True),
        sa.Column("chain_id", sa.Integer(), nullable=True),
        sa.Column("contract_address", sa.String(length=42), nullable=True),
        sa.Column("tx_hash", sa.String(length=66), nullable=True),
        sa.Column("block_number", sa.BigInteger(), nullable=True),
        sa.Column("is_development_network", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("document_integrity_checked", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("document_integrity_status", sa.String(length=32), server_default="NOT_CHECKED", nullable=False),
        sa.Column("registered_hash_sha256", sa.String(length=64), nullable=True),
        sa.Column("uploaded_pdf_sha256", sa.String(length=64), nullable=True),
        sa.Column("receipt_validation_url", sa.String(length=512), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "snapshot_payload",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("snapshot_hash_sha256", sa.String(length=64), nullable=False),
        sa.Column("signature_hmac", sa.String(length=64), nullable=False),
        sa.Column("download_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["verifier_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["certificate_id"], ["certificates.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["legacy_request_id"], ["certificate_verification_requests.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("receipt_code"),
    )
    op.create_index("ix_verification_receipts_receipt_code", "verification_receipts", ["receipt_code"], unique=True)
    op.create_index("ix_verification_receipts_verifier_user_id", "verification_receipts", ["verifier_user_id"])
    op.create_index("ix_verification_receipts_certificate_id", "verification_receipts", ["certificate_id"])
    op.create_index("ix_verification_receipts_legacy_request_id", "verification_receipts", ["legacy_request_id"])
    op.create_index("ix_verification_receipts_certificate_code", "verification_receipts", ["certificate_code"])
    op.create_index("ix_verification_receipts_verification_status", "verification_receipts", ["verification_status"])
    op.create_index(
        "ix_verification_receipts_verifier_created",
        "verification_receipts",
        ["verifier_user_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_verification_receipts_verifier_created", table_name="verification_receipts")
    op.drop_index("ix_verification_receipts_verification_status", table_name="verification_receipts")
    op.drop_index("ix_verification_receipts_certificate_code", table_name="verification_receipts")
    op.drop_index("ix_verification_receipts_legacy_request_id", table_name="verification_receipts")
    op.drop_index("ix_verification_receipts_certificate_id", table_name="verification_receipts")
    op.drop_index("ix_verification_receipts_verifier_user_id", table_name="verification_receipts")
    op.drop_index("ix_verification_receipts_receipt_code", table_name="verification_receipts")
    op.drop_table("verification_receipts")
    op.drop_index("ix_verification_history_receipt_code", table_name="verification_history")
    op.drop_column("verification_history", "receipt_code")
