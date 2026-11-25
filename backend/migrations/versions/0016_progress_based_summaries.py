"""Add progress-based summarization scope columns, unique scope_key, and pending chapter status.

Revision ID: 0016_progress_summaries
Revises: 0015_inline_summary_edit
Create Date: 2026-11-25 22:40:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0016_progress_summaries"
down_revision: str | None = "0015_inline_summary_edit"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Extend course_chapters status check to support 0-token 'pending' chapter skeletons
    op.execute(
        "ALTER TABLE course_chapters DROP CONSTRAINT IF EXISTS ck_course_chapters_status;"
    )
    op.create_check_constraint(
        "ck_course_chapters_status",
        "course_chapters",
        "status IN ('pending', 'generating', 'ready', 'failed')",
    )

    # 2. Extend document_summaries for progress-based scope modes (chapter_current, chapter_cluster, document_outline)
    op.alter_column(
        "document_summaries",
        "document_id",
        existing_type=postgresql.UUID(as_uuid=True),
        nullable=True,
    )
    op.add_column(
        "document_summaries",
        sa.Column("course_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_document_summaries_course",
        "document_summaries",
        "courses",
        ["course_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index(
        "idx_document_summaries_course_id",
        "document_summaries",
        ["course_id"],
    )

    op.add_column(
        "document_summaries",
        sa.Column(
            "scope_mode",
            sa.String(length=30),
            server_default="document_outline",
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "ck_document_summaries_scope_mode",
        "document_summaries",
        "scope_mode IN ('chapter_current', 'chapter_cluster', 'document_outline')",
    )

    op.add_column(
        "document_summaries",
        sa.Column("chapter_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_document_summaries_chapter",
        "document_summaries",
        "course_chapters",
        ["chapter_id"],
        ["id"],
        ondelete="CASCADE",
    )

    op.add_column(
        "document_summaries",
        sa.Column(
            "chapter_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )

    op.add_column(
        "document_summaries",
        sa.Column(
            "scope_key",
            sa.String(length=255),
            server_default="outline",
            nullable=False,
        ),
    )

    # Backfill existing rows with unique scope_key values before enforcing UNIQUE(user_id, scope_key)
    op.execute(
        "UPDATE document_summaries SET scope_key = 'legacy:' || id::text WHERE scope_key = 'outline';"
    )

    op.create_unique_constraint(
        "uq_document_summaries_user_scope_key",
        "document_summaries",
        ["user_id", "scope_key"],
    )
    op.create_check_constraint(
        "ck_document_summaries_owner_target",
        "document_summaries",
        "document_id IS NOT NULL OR course_id IS NOT NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_document_summaries_owner_target",
        "document_summaries",
        type_="check",
    )
    op.drop_constraint(
        "uq_document_summaries_user_scope_key",
        "document_summaries",
        type_="unique",
    )
    op.drop_column("document_summaries", "scope_key")
    op.drop_column("document_summaries", "chapter_ids")
    op.drop_constraint(
        "fk_document_summaries_chapter",
        "document_summaries",
        type_="foreignkey",
    )
    op.drop_column("document_summaries", "chapter_id")
    op.drop_constraint(
        "ck_document_summaries_scope_mode",
        "document_summaries",
        type_="check",
    )
    op.drop_column("document_summaries", "scope_mode")
    op.drop_index(
        "idx_document_summaries_course_id",
        table_name="document_summaries",
    )
    op.drop_constraint(
        "fk_document_summaries_course",
        "document_summaries",
        type_="foreignkey",
    )
    op.drop_column("document_summaries", "course_id")

    op.execute("DELETE FROM document_summaries WHERE document_id IS NULL;")
    op.alter_column(
        "document_summaries",
        "document_id",
        existing_type=postgresql.UUID(as_uuid=True),
        nullable=False,
    )

    op.execute(
        "UPDATE course_chapters SET status = 'ready' WHERE status = 'pending';"
    )
    op.execute(
        "ALTER TABLE course_chapters DROP CONSTRAINT IF EXISTS ck_course_chapters_status;"
    )
    op.create_check_constraint(
        "ck_course_chapters_status",
        "course_chapters",
        "status IN ('generating', 'ready', 'failed')",
    )
