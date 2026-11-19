"""Create assignment_files table and AI review columns on assignments.

Revision ID: 0011_assignment_files_ai_review
Revises: 0010_shared_question_pool
Create Date: 2026-11-18 18:10:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0011_assignment_files_ai_review"
down_revision: str | None = "0010_shared_question_pool"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "assignment_files",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "assignment_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("assignments.id", ondelete="CASCADE"),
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
        "idx_assignment_files_assignment_id",
        "assignment_files",
        ["assignment_id"],
    )
    op.create_index(
        "idx_assignment_files_user_id",
        "assignment_files",
        ["user_id"],
    )

    op.add_column(
        "assignments",
        sa.Column(
            "ai_review_status",
            sa.String(length=20),
            server_default="none",
            nullable=False,
        ),
    )
    op.add_column(
        "assignments",
        sa.Column("ai_score", sa.Float(), nullable=True),
    )
    op.add_column(
        "assignments",
        sa.Column(
            "ai_max_score",
            sa.Float(),
            server_default="10.0",
            nullable=False,
        ),
    )
    op.add_column(
        "assignments",
        sa.Column("ai_feedback", sa.Text(), nullable=True),
    )
    op.add_column(
        "assignments",
        sa.Column(
            "ai_rubric_breakdown",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
    )
    op.add_column(
        "assignments",
        sa.Column("ai_reviewed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_check_constraint(
        "ck_assignments_ai_review_status",
        "assignments",
        "ai_review_status IN ('none', 'grading', 'graded', 'grading_failed')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_assignments_ai_review_status", "assignments", type_="check")
    op.drop_column("assignments", "ai_reviewed_at")
    op.drop_column("assignments", "ai_rubric_breakdown")
    op.drop_column("assignments", "ai_feedback")
    op.drop_column("assignments", "ai_max_score")
    op.drop_column("assignments", "ai_score")
    op.drop_column("assignments", "ai_review_status")
    op.drop_index("idx_assignment_files_user_id", table_name="assignment_files")
    op.drop_index("idx_assignment_files_assignment_id", table_name="assignment_files")
    op.drop_table("assignment_files")
