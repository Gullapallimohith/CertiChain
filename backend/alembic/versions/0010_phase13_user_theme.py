"""Phase 13 user appearance theme preference persistence

Revision ID: 0010_phase13_user_theme
Revises: 0009_phase12_user_language
Create Date: 2026-12-25
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0010_phase13_user_theme"
down_revision: Union[str, None] = "0009_phase12_user_language"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "preferred_theme",
            sa.String(length=16),
            server_default="system",
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("users", "preferred_theme")
