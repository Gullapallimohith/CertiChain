"""Phase 4 institution trust management, documents, history, and notifications

Revision ID: 0002_phase4_trust_management
Revises: 0001_initial_schema
Create Date: 2026-12-17
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_phase4_trust_management"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Expand institutions
    op.add_column("institutions", sa.Column("affiliated_university", sa.String(length=255), nullable=True))
    op.add_column("institutions", sa.Column("year_of_establishment", sa.Integer(), nullable=True))
    op.add_column("institutions", sa.Column("official_email", sa.String(length=255), nullable=True))
    op.add_column("institutions", sa.Column("contact_number", sa.String(length=30), nullable=True))
    op.add_column("institutions", sa.Column("accreditation_details", sa.Text(), nullable=True))
    op.add_column("institutions", sa.Column("address_line", sa.String(length=255), nullable=True))
    op.add_column("institutions", sa.Column("postal_code", sa.String(length=32), nullable=True))
    op.add_column(
        "institutions",
        sa.Column("correction_requested", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )

    # Expand institution_representatives
    op.add_column(
        "institution_representatives",
        sa.Column("invitation_status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
    )
    op.add_column(
        "institution_representatives",
        sa.Column("invitation_token_hash", sa.String(length=128), nullable=True),
    )
    op.add_column("institution_representatives", sa.Column("invited_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("institution_representatives", sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index(
        "ix_institution_representatives_invitation_token_hash",
        "institution_representatives",
        ["invitation_token_hash"],
        unique=False,
    )
    op.create_index(
        "ix_institution_representatives_official_email",
        "institution_representatives",
        ["official_email"],
        unique=False,
    )
    op.create_index(
        "ix_institution_representatives_user_id",
        "institution_representatives",
        ["user_id"],
        unique=False,
    )

    # institution_documents
    op.create_table(
        "institution_documents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("institution_id", sa.Uuid(), nullable=False),
        sa.Column("uploaded_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("document_type", sa.String(length=48), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("stored_filename", sa.String(length=255), nullable=False),
        sa.Column("storage_relative_path", sa.String(length=512), nullable=False),
        sa.Column("mime_type", sa.String(length=100), nullable=False),
        sa.Column("file_size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("file_hash_sha256", sa.String(length=64), nullable=False),
        sa.Column("verification_status", sa.String(length=32), nullable=False, server_default="SUBMITTED"),
        sa.Column("reviewer_notes", sa.Text(), nullable=True),
        sa.Column("malware_scan_status", sa.String(length=32), nullable=False, server_default="NOT_CONFIGURED"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["institution_id"], ["institutions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["uploaded_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("stored_filename"),
    )
    op.create_index("ix_institution_documents_file_hash_sha256", "institution_documents", ["file_hash_sha256"], unique=False)
    op.create_index("ix_institution_documents_institution_id", "institution_documents", ["institution_id"], unique=False)

    # institution_verification_history
    op.create_table(
        "institution_verification_history",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("institution_id", sa.Uuid(), nullable=False),
        sa.Column("previous_status", sa.String(length=32), nullable=False),
        sa.Column("new_status", sa.String(length=32), nullable=False),
        sa.Column("action_type", sa.String(length=48), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("actor_name", sa.String(length=150), nullable=True),
        sa.Column("remarks", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["institution_id"], ["institutions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_institution_verification_history_institution_id",
        "institution_verification_history",
        ["institution_id"],
        unique=False,
    )

    # notifications
    op.create_table(
        "notifications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("institution_id", sa.Uuid(), nullable=True),
        sa.Column("notification_type", sa.String(length=48), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["institution_id"], ["institutions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_notifications_institution_id", "notifications", ["institution_id"], unique=False)
    op.create_index("ix_notifications_is_read", "notifications", ["is_read"], unique=False)
    op.create_index("ix_notifications_user_id", "notifications", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_table("notifications")
    op.drop_table("institution_verification_history")
    op.drop_table("institution_documents")

    op.drop_index("ix_institution_representatives_user_id", table_name="institution_representatives")
    op.drop_index("ix_institution_representatives_official_email", table_name="institution_representatives")
    op.drop_index("ix_institution_representatives_invitation_token_hash", table_name="institution_representatives")
    op.drop_column("institution_representatives", "activated_at")
    op.drop_column("institution_representatives", "invited_at")
    op.drop_column("institution_representatives", "invitation_token_hash")
    op.drop_column("institution_representatives", "invitation_status")

    op.drop_column("institutions", "correction_requested")
    op.drop_column("institutions", "postal_code")
    op.drop_column("institutions", "address_line")
    op.drop_column("institutions", "accreditation_details")
    op.drop_column("institutions", "contact_number")
    op.drop_column("institutions", "official_email")
    op.drop_column("institutions", "year_of_establishment")
    op.drop_column("institutions", "affiliated_university")
