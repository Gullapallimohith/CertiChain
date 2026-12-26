"""Phase 14 Google & Microsoft OAuth external identities, state/PKCE, and passwordless account support

Revision ID: 0011_phase14_oauth_identities
Revises: 0010_phase13_user_theme
Create Date: 2026-12-26
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0011_phase14_oauth_identities"
down_revision: Union[str, None] = "0010_phase13_user_theme"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Support accounts created via OAuth without a local password without weakening existing accounts.
    op.alter_column(
        "users",
        "password_hash",
        existing_type=sa.String(length=255),
        nullable=True,
    )

    op.create_table(
        "user_oauth_identities",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("provider_issuer", sa.String(length=255), nullable=False),
        sa.Column("provider_subject", sa.String(length=255), nullable=False),
        sa.Column("provider_email", sa.String(length=255), nullable=True),
        sa.Column("email_verified", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("profile_picture_url", sa.String(length=1024), nullable=True),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider", "provider_issuer", "provider_subject", name="uq_oauth_provider_issuer_subject"),
        sa.UniqueConstraint("user_id", "provider", name="uq_oauth_user_provider"),
    )
    op.create_index("ix_user_oauth_identities_user_id", "user_oauth_identities", ["user_id"])
    op.create_index("ix_user_oauth_identities_provider", "user_oauth_identities", ["provider"])
    op.create_index("ix_user_oauth_identities_provider_email", "user_oauth_identities", ["provider_email"])
    op.create_index(
        "ix_user_oauth_identities_provider_subject",
        "user_oauth_identities",
        ["provider", "provider_subject"],
    )
    op.create_index(
        "ix_user_oauth_identities_user_provider",
        "user_oauth_identities",
        ["user_id", "provider"],
    )

    op.create_table(
        "oauth_auth_states",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("state_hash", sa.String(length=64), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("flow_type", sa.String(length=24), nullable=False),
        sa.Column("code_verifier_encrypted", sa.Text(), nullable=False),
        sa.Column("nonce_hash", sa.String(length=64), nullable=False),
        sa.Column("browser_token_hash", sa.String(length=64), nullable=True),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("redirect_path", sa.String(length=255), nullable=True),
        sa.Column("client_language", sa.String(length=16), nullable=True),
        sa.Column("client_theme", sa.String(length=16), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("state_hash"),
    )
    op.create_index("ix_oauth_auth_states_state_hash", "oauth_auth_states", ["state_hash"], unique=True)
    op.create_index("ix_oauth_auth_states_provider", "oauth_auth_states", ["provider"])
    op.create_index("ix_oauth_auth_states_user_id", "oauth_auth_states", ["user_id"])
    op.create_index("ix_oauth_auth_states_expires_at", "oauth_auth_states", ["expires_at"])

    op.create_table(
        "oauth_pending_tickets",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("ticket_hash", sa.String(length=64), nullable=False),
        sa.Column("ticket_type", sa.String(length=32), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("provider_issuer", sa.String(length=255), nullable=True),
        sa.Column("provider_subject", sa.String(length=255), nullable=True),
        sa.Column("provider_email", sa.String(length=255), nullable=True),
        sa.Column("email_verified", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("full_name", sa.String(length=150), nullable=True),
        sa.Column("profile_picture_url", sa.String(length=1024), nullable=True),
        sa.Column("redirect_path", sa.String(length=255), nullable=True),
        sa.Column("client_language", sa.String(length=16), nullable=True),
        sa.Column("client_theme", sa.String(length=16), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ticket_hash"),
    )
    op.create_index("ix_oauth_pending_tickets_ticket_hash", "oauth_pending_tickets", ["ticket_hash"], unique=True)
    op.create_index("ix_oauth_pending_tickets_ticket_type", "oauth_pending_tickets", ["ticket_type"])
    op.create_index("ix_oauth_pending_tickets_user_id", "oauth_pending_tickets", ["user_id"])
    op.create_index("ix_oauth_pending_tickets_expires_at", "oauth_pending_tickets", ["expires_at"])


def downgrade() -> None:
    op.drop_index("ix_oauth_pending_tickets_expires_at", table_name="oauth_pending_tickets")
    op.drop_index("ix_oauth_pending_tickets_user_id", table_name="oauth_pending_tickets")
    op.drop_index("ix_oauth_pending_tickets_ticket_type", table_name="oauth_pending_tickets")
    op.drop_index("ix_oauth_pending_tickets_ticket_hash", table_name="oauth_pending_tickets")
    op.drop_table("oauth_pending_tickets")

    op.drop_index("ix_oauth_auth_states_expires_at", table_name="oauth_auth_states")
    op.drop_index("ix_oauth_auth_states_user_id", table_name="oauth_auth_states")
    op.drop_index("ix_oauth_auth_states_provider", table_name="oauth_auth_states")
    op.drop_index("ix_oauth_auth_states_state_hash", table_name="oauth_auth_states")
    op.drop_table("oauth_auth_states")

    op.drop_index("ix_user_oauth_identities_user_provider", table_name="user_oauth_identities")
    op.drop_index("ix_user_oauth_identities_provider_subject", table_name="user_oauth_identities")
    op.drop_index("ix_user_oauth_identities_provider_email", table_name="user_oauth_identities")
    op.drop_index("ix_user_oauth_identities_provider", table_name="user_oauth_identities")
    op.drop_index("ix_user_oauth_identities_user_id", table_name="user_oauth_identities")
    op.drop_table("user_oauth_identities")

    # Note: If passwordless OAuth users exist, alter_column nullable=False would fail unless cleaned up.
    op.alter_column(
        "users",
        "password_hash",
        existing_type=sa.String(length=255),
        nullable=False,
    )
