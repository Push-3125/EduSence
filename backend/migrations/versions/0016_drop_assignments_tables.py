"""Drop obsolete assignments and assignment_files tables (BS-07 / QĐ #2).

Explicitly approved by Product Owner (QĐ #2):
- Drops `assignment_files` and `assignments` tables (no other tables reference `assignments.id`).
- Preserves `'assignments'` in `ck_notifications_category` so historical notifications remain valid.
- Fully reversible via `downgrade()`.

Revision ID: 0016_drop_assignments_tables
Revises: 0015_edusense_yc1_13_upgrade
Create Date: 2026-11-29 22:40:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0016_drop_assignments_tables"
down_revision: str | None = "0015_edusense_yc1_13_upgrade"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("DROP TABLE IF EXISTS assignment_files")
    op.execute("DROP TABLE IF EXISTS assignments")


def downgrade() -> None:
    op.create_table(
        "assignments",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            primary_key=True,
        ),
        sa.Column(
            "course_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("courses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("priority", sa.String(length=10), server_default="medium", nullable=False),
        sa.Column("status", sa.String(length=20), server_default="pending", nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ai_review_status", sa.String(length=20), server_default="none", nullable=False),
        sa.Column("ai_score", sa.Float(), nullable=True),
        sa.Column("ai_max_score", sa.Float(), server_default="10.0", nullable=False),
        sa.Column("ai_feedback", sa.Text(), nullable=True),
        sa.Column("ai_rubric_breakdown", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("ai_reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "is_system_generated",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint("priority IN ('low', 'medium', 'high')", name="ck_assignments_priority"),
        sa.CheckConstraint(
            "status IN ('pending', 'in_progress', 'completed', 'ARCHIVED', 'archived')",
            name="ck_assignments_status",
        ),
        sa.CheckConstraint(
            "ai_review_status IN ('none', 'grading', 'graded', 'grading_failed')",
            name="ck_assignments_ai_review_status",
        ),
    )
    op.create_index("idx_assignments_course_id", "assignments", ["course_id"])
    op.create_index("idx_assignments_due_at", "assignments", ["due_at"])

    op.create_table(
        "assignment_files",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "assignment_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("assignments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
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
    op.create_index("idx_assignment_files_assignment_id", "assignment_files", ["assignment_id"])
    op.create_index("idx_assignment_files_user_id", "assignment_files", ["user_id"])
