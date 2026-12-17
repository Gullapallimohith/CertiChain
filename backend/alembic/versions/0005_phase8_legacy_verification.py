"""Phase 8 legacy certificate verification & institutional validation

Revision ID: 0005_phase8_legacy_verification
Revises: 0004_phase7_blockchain
Create Date: 2026-12-17
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0005_phase8_legacy_verification"
down_revision: Union[str, None] = "0004_phase7_blockchain"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Expand status column length if needed and add Phase 8 columns to certificate_verification_requests
    op.alter_column(
        "certificate_verification_requests",
        "status",
        existing_type=sa.String(length=32),
        type_=sa.String(length=40),
        existing_nullable=False,
    )
    op.add_column("certificate_verification_requests", sa.Column("claimed_institution_name", sa.String(length=255), server_default="", nullable=False))
    op.add_column("certificate_verification_requests", sa.Column("original_certificate_number", sa.String(length=120), nullable=True))
    op.add_column("certificate_verification_requests", sa.Column("uploaded_pdf_filename", sa.String(length=255), nullable=True))
    op.add_column("certificate_verification_requests", sa.Column("uploaded_pdf_size_bytes", sa.BigInteger(), nullable=True))
    op.add_column("certificate_verification_requests", sa.Column("rejection_reason", sa.Text(), nullable=True))
    op.add_column("certificate_verification_requests", sa.Column("additional_info_request_note", sa.Text(), nullable=True))
    op.add_column("certificate_verification_requests", sa.Column("verification_report_path", sa.String(length=512), nullable=True))
    op.add_column("certificate_verification_requests", sa.Column("qr_storage_path", sa.String(length=512), nullable=True))
    op.add_column("certificate_verification_requests", sa.Column("verification_url", sa.String(length=512), nullable=True))
    op.add_column("certificate_verification_requests", sa.Column("blockchain_tx_hash", sa.String(length=66), nullable=True))
    op.add_column("certificate_verification_requests", sa.Column("blockchain_block_number", sa.BigInteger(), nullable=True))
    op.add_column("certificate_verification_requests", sa.Column("blockchain_registered_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("certificate_verification_requests", sa.Column("suspicious_flag", sa.Boolean(), server_default=sa.text("false"), nullable=False))
    op.add_column("certificate_verification_requests", sa.Column("suspicious_reason", sa.String(length=255), nullable=True))

    op.create_index("ix_certificate_verification_requests_orig_num", "certificate_verification_requests", ["original_certificate_number"])
    op.create_index("ix_certificate_verification_requests_resulting_cert", "certificate_verification_requests", ["resulting_certificate_id"])
    op.create_index("ix_certificate_verification_requests_tx_hash", "certificate_verification_requests", ["blockchain_tx_hash"])
    op.create_index("ix_certificate_verification_requests_suspicious", "certificate_verification_requests", ["suspicious_flag"])

    op.create_index(
        "uq_legacy_active_hash_per_inst",
        "certificate_verification_requests",
        ["target_institution_id", "uploaded_pdf_hash_sha256"],
        unique=True,
        postgresql_where=sa.text("status NOT IN ('REJECTED', 'REVOKED')"),
    )
    op.create_index(
        "uq_legacy_active_orig_num_per_inst",
        "certificate_verification_requests",
        ["target_institution_id", "original_certificate_number"],
        unique=True,
        postgresql_where=sa.text("original_certificate_number IS NOT NULL AND status NOT IN ('REJECTED', 'REVOKED')"),
    )

    op.create_table(
        "legacy_verification_documents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("verification_request_id", sa.Uuid(), nullable=False),
        sa.Column("uploaded_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("document_category", sa.String(length=48), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("storage_path", sa.String(length=512), nullable=False),
        sa.Column("mime_type", sa.String(length=100), nullable=False),
        sa.Column("file_size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("file_hash_sha256", sa.String(length=64), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["verification_request_id"], ["certificate_verification_requests.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["uploaded_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_legacy_verif_docs_req_id", "legacy_verification_documents", ["verification_request_id"])
    op.create_index("ix_legacy_verif_docs_sha", "legacy_verification_documents", ["file_hash_sha256"])

    op.create_table(
        "legacy_verification_audit_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("verification_request_id", sa.Uuid(), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("actor_name", sa.String(length=150), nullable=True),
        sa.Column("actor_role", sa.String(length=32), nullable=True),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("previous_status", sa.String(length=40), nullable=True),
        sa.Column("new_status", sa.String(length=40), nullable=False),
        sa.Column("remarks", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["verification_request_id"], ["certificate_verification_requests.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_legacy_verif_audit_req_id", "legacy_verification_audit_logs", ["verification_request_id"])


def downgrade() -> None:
    op.drop_table("legacy_verification_audit_logs")
    op.drop_table("legacy_verification_documents")
    op.drop_index("uq_legacy_active_orig_num_per_inst", table_name="certificate_verification_requests")
    op.drop_index("uq_legacy_active_hash_per_inst", table_name="certificate_verification_requests")
    op.drop_index("ix_certificate_verification_requests_suspicious", table_name="certificate_verification_requests")
    op.drop_index("ix_certificate_verification_requests_tx_hash", table_name="certificate_verification_requests")
    op.drop_index("ix_certificate_verification_requests_resulting_cert", table_name="certificate_verification_requests")
    op.drop_index("ix_certificate_verification_requests_orig_num", table_name="certificate_verification_requests")
    for col in (
        "suspicious_reason",
        "suspicious_flag",
        "blockchain_registered_at",
        "blockchain_block_number",
        "blockchain_tx_hash",
        "verification_url",
        "qr_storage_path",
        "verification_report_path",
        "additional_info_request_note",
        "rejection_reason",
        "uploaded_pdf_size_bytes",
        "uploaded_pdf_filename",
        "original_certificate_number",
        "claimed_institution_name",
    ):
        op.drop_column("certificate_verification_requests", col)
