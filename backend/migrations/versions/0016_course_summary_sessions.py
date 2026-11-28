"""Create course_summary_sessions table for document-scoped summary sessions.

Enables multi-session summarization where each session stores its chosen
document scope (from lecture/syllabus/textbook/other), YC 4 progress scope mode,
YC 1 inline edit state, and YC 5 CLO mappings.

Revision ID: 0016_course_summary_sessions
Revises: 0015_summary_edit_scope_clos
Create Date: 2026-11-25 22:25:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0016_course_summary_sessions"
down_revision: str | None = "0015_summary_edit_scope_clos"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "course_summary_sessions",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column(
            "selected_document_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "summary_scope_mode",
            sa.String(length=30),
            server_default="document_outline",
            nullable=False,
        ),
        sa.Column("chapter_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "chapter_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("overview", sa.Text(), nullable=False),
        sa.Column(
            "chapters",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "key_concepts",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default="completed",
            nullable=False,
        ),
        sa.Column("model_name", sa.String(length=100), nullable=True),
        sa.Column(
            "is_edited",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column(
            "clo_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["chapter_id"], ["course_chapters.id"], ondelete="SET NULL"),
        sa.CheckConstraint(
            "status IN ('pending', 'processing', 'completed', 'failed')",
            name="ck_course_summary_sessions_status",
        ),
        sa.CheckConstraint(
            "summary_scope_mode IN ('chapter_current', 'chapter_cluster', 'document_outline')",
            name="ck_course_summary_sessions_scope_mode",
        ),
    )
    op.create_index(
        "idx_course_summary_sessions_course_created",
        "course_summary_sessions",
        ["course_id", sa.text("created_at DESC")],
    )
    op.create_index(
        "idx_course_summary_sessions_user_course",
        "course_summary_sessions",
        ["user_id", "course_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "idx_course_summary_sessions_user_course",
        table_name="course_summary_sessions",
    )
    op.drop_index(
        "idx_course_summary_sessions_course_created",
        table_name="course_summary_sessions",
    )
    op.drop_table("course_summary_sessions")
