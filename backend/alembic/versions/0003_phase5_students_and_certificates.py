"""Phase 5 student management, Excel/CSV import batches, and certificate generation

Revision ID: 0003_phase5_students_certs
Revises: 0002_phase4_trust_management
Create Date: 2026-12-17
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0003_phase5_students_certs"
down_revision: Union[str, None] = "0002_phase4_trust_management"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Institution branding assets
    op.add_column("institutions", sa.Column("logo_storage_path", sa.String(length=512), nullable=True))
    op.add_column("institutions", sa.Column("seal_storage_path", sa.String(length=512), nullable=True))
    op.add_column("institutions", sa.Column("signature_storage_path", sa.String(length=512), nullable=True))

    # Student import batches
    op.create_table(
        "student_import_batches",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("institution_id", sa.Uuid(), nullable=False),
        sa.Column("uploaded_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("file_format", sa.String(length=16), nullable=False),
        sa.Column("total_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("imported_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("skipped_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "error_rows_json",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["institution_id"], ["institutions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["uploaded_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_student_import_batches_institution_id", "student_import_batches", ["institution_id"], unique=False)

    # Expand students table
    op.add_column("students", sa.Column("import_batch_id", sa.Uuid(), nullable=True))
    op.add_column("students", sa.Column("roll_number", sa.String(length=100), nullable=True))
    op.add_column("students", sa.Column("specialization", sa.String(length=150), nullable=True))
    op.add_column("students", sa.Column("academic_year", sa.String(length=32), nullable=True))
    op.add_column("students", sa.Column("academic_status", sa.String(length=32), nullable=False, server_default="ACTIVE"))
    op.add_column("students", sa.Column("is_archived", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column("students", sa.Column("cgpa_or_percentage", sa.String(length=32), nullable=True))
    op.add_column("students", sa.Column("honors_or_distinctions", sa.String(length=255), nullable=True))
    op.add_column("students", sa.Column("photo_storage_path", sa.String(length=512), nullable=True))
    op.add_column("students", sa.Column("link_status", sa.String(length=32), nullable=False, server_default="UNLINKED"))
    op.add_column("students", sa.Column("link_token_hash", sa.String(length=128), nullable=True))
    op.add_column("students", sa.Column("link_invited_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("students", sa.Column("link_verified_at", sa.DateTime(timezone=True), nullable=True))
    op.create_foreign_key(
        "fk_students_import_batch_id",
        "students",
        "student_import_batches",
        ["import_batch_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_students_academic_status", "students", ["academic_status"], unique=False)
    op.create_index("ix_students_department", "students", ["department"], unique=False)
    op.create_index("ix_students_graduation_year", "students", ["graduation_year"], unique=False)
    op.create_index("ix_students_is_archived", "students", ["is_archived"], unique=False)
    op.create_index("ix_students_link_token_hash", "students", ["link_token_hash"], unique=False)
    op.create_index("ix_students_program", "students", ["program"], unique=False)

    # Expand certificates table
    op.alter_column("certificates", "status", type_=sa.String(length=40), existing_type=sa.String(length=32))
    op.add_column("certificates", sa.Column("certificate_title", sa.String(length=200), nullable=True))
    op.add_column("certificates", sa.Column("signatory_name", sa.String(length=150), nullable=True))
    op.add_column("certificates", sa.Column("signatory_designation", sa.String(length=150), nullable=True))
    op.add_column("certificates", sa.Column("achievement_details", sa.Text(), nullable=True))
    op.add_column("certificates", sa.Column("template_id", sa.String(length=64), nullable=False, server_default="classic_university"))
    op.add_column("certificates", sa.Column("template_version", sa.String(length=32), nullable=False, server_default="v1.0"))
    op.add_column("certificates", sa.Column("orientation", sa.String(length=16), nullable=False, server_default="landscape"))
    op.add_column("certificates", sa.Column("accent_color", sa.String(length=16), nullable=False, server_default="#312E81"))
    op.add_column("certificates", sa.Column("file_size_bytes", sa.BigInteger(), nullable=True))
    op.add_column("certificates", sa.Column("generated_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("certificates", sa.Column("version", sa.Integer(), nullable=False, server_default="1"))
    op.add_column("certificates", sa.Column("is_superseded", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column("certificates", sa.Column("replaced_certificate_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_certificates_replaced_certificate_id",
        "certificates",
        "certificates",
        ["replaced_certificate_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_certificates_is_superseded", "certificates", ["is_superseded"], unique=False)

    # Replace rigid unique constraint with partial unique index allowing controlled replacements
    op.drop_constraint("uq_certificate_no_duplicate", "certificates", type_="unique")
    op.create_index(
        "uq_certificate_active_no_duplicate",
        "certificates",
        ["institution_id", "student_id", "certificate_type", "degree_or_course", "graduation_year"],
        unique=True,
        postgresql_where=sa.text("is_superseded = false"),
    )


def downgrade() -> None:
    op.drop_index("uq_certificate_active_no_duplicate", table_name="certificates")
    op.create_unique_constraint(
        "uq_certificate_no_duplicate",
        "certificates",
        ["institution_id", "student_id", "certificate_type", "degree_or_course", "graduation_year"],
    )
    op.drop_index("ix_certificates_is_superseded", table_name="certificates")
    op.drop_constraint("fk_certificates_replaced_certificate_id", "certificates", type_="foreignkey")
    for col in (
        "replaced_certificate_id",
        "is_superseded",
        "version",
        "generated_at",
        "file_size_bytes",
        "accent_color",
        "orientation",
        "template_version",
        "template_id",
        "achievement_details",
        "signatory_designation",
        "signatory_name",
        "certificate_title",
    ):
        op.drop_column("certificates", col)
    op.alter_column("certificates", "status", type_=sa.String(length=32), existing_type=sa.String(length=40))

    for idx in (
        "ix_students_program",
        "ix_students_link_token_hash",
        "ix_students_is_archived",
        "ix_students_graduation_year",
        "ix_students_department",
        "ix_students_academic_status",
    ):
        op.drop_index(idx, table_name="students")
    op.drop_constraint("fk_students_import_batch_id", "students", type_="foreignkey")
    for col in (
        "link_verified_at",
        "link_invited_at",
        "link_token_hash",
        "link_status",
        "photo_storage_path",
        "honors_or_distinctions",
        "cgpa_or_percentage",
        "is_archived",
        "academic_status",
        "academic_year",
        "specialization",
        "roll_number",
        "import_batch_id",
    ):
        op.drop_column("students", col)

    op.drop_table("student_import_batches")
    op.drop_column("institutions", "signature_storage_path")
    op.drop_column("institutions", "seal_storage_path")
    op.drop_column("institutions", "logo_storage_path")
