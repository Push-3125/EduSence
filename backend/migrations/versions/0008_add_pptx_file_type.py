"""Add pptx mime type to ck_documents_file_type constraint.

Revision ID: 0008_add_pptx_file_type
Revises: 0007_attempt_files_table
Create Date: 2026-11-12 09:00:00.000000
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0008_add_pptx_file_type"
down_revision: str | None = "0007_attempt_files_table"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("ck_documents_file_type", "documents", type_="check")
    op.create_check_constraint(
        "ck_documents_file_type",
        "documents",
        "file_type IN ('application/pdf', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document', 'application/vnd.openxmlformats-officedocument.presentationml.presentation') OR file_type LIKE 'image/%'",
    )


def downgrade() -> None:
    op.drop_constraint("ck_documents_file_type", "documents", type_="check")
    op.create_check_constraint(
        "ck_documents_file_type",
        "documents",
        "file_type IN ('application/pdf', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document') OR file_type LIKE 'image/%'",
    )
