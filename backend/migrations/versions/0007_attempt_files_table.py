"""Create attempt_files table for practice file submissions (NR-04).

Revision ID: 0007_attempt_files_table
Revises: 0006_practice_grading_and_notif
Create Date: 2026-11-10 17:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0007_attempt_files_table"
down_revision: str | None = "0006_practice_grading_and_notif"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "attempt_files",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "attempt_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("practice_attempts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "question_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("questions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("minio_key", sa.String(length=512), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("file_type", sa.String(length=100), nullable=False),
        sa.Column("file_size_bytes", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "idx_attempt_files_attempt_id",
        "attempt_files",
        ["attempt_id"],
    )
    op.create_index(
        "idx_attempt_files_question_id",
        "attempt_files",
        ["question_id"],
    )
    op.create_index(
        "idx_attempt_files_user_id",
        "attempt_files",
        ["user_id"],
    )
    op.create_index(
        "idx_attempt_files_attempt_question",
        "attempt_files",
        ["attempt_id", "question_id"],
    )


def downgrade() -> None:
    op.drop_index("idx_attempt_files_attempt_question", table_name="attempt_files")
    op.drop_index("idx_attempt_files_user_id", table_name="attempt_files")
    op.drop_index("idx_attempt_files_question_id", table_name="attempt_files")
    op.drop_index("idx_attempt_files_attempt_id", table_name="attempt_files")
    op.drop_table("attempt_files")
