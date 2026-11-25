"""Add summary editing/scope fields, question clo_ids, course_clos and chapter_clo_mappings.

Implements schema changes for YC 1, YC 4, and YC 5:
- document_summaries, course_summaries, course_chapters: is_edited, clo_ids, summary_scope_mode
- questions: clo_ids
- New tables: course_clos, chapter_clo_mappings

Revision ID: 0015_summary_edit_scope_clos
Revises: 0014_practice_answer_jev
Create Date: 2026-11-25 16:45:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0015_summary_edit_scope_clos"
down_revision: str | None = "0014_practice_answer_jev"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. document_summaries: is_edited, clo_ids, summary_scope_mode
    op.add_column(
        "document_summaries",
        sa.Column(
            "is_edited",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    op.add_column(
        "document_summaries",
        sa.Column(
            "clo_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )
    op.add_column(
        "document_summaries",
        sa.Column(
            "summary_scope_mode",
            sa.String(length=30),
            server_default="document_outline",
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "ck_document_summaries_scope_mode",
        "document_summaries",
        "summary_scope_mode IN ('chapter_current', 'chapter_cluster', 'document_outline')",
    )

    # 2. course_summaries: is_edited, clo_ids, summary_scope_mode
    op.add_column(
        "course_summaries",
        sa.Column(
            "is_edited",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    op.add_column(
        "course_summaries",
        sa.Column(
            "clo_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )
    op.add_column(
        "course_summaries",
        sa.Column(
            "summary_scope_mode",
            sa.String(length=30),
            server_default="document_outline",
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "ck_course_summaries_scope_mode",
        "course_summaries",
        "summary_scope_mode IN ('chapter_current', 'chapter_cluster', 'document_outline')",
    )

    # 3. course_chapters: is_edited, clo_ids, summary_scope_mode
    op.add_column(
        "course_chapters",
        sa.Column(
            "is_edited",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    op.add_column(
        "course_chapters",
        sa.Column(
            "clo_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )
    op.add_column(
        "course_chapters",
        sa.Column(
            "summary_scope_mode",
            sa.String(length=30),
            server_default="chapter_current",
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "ck_course_chapters_scope_mode",
        "course_chapters",
        "summary_scope_mode IN ('chapter_current', 'chapter_cluster', 'document_outline')",
    )

    # 4. questions: clo_ids
    op.add_column(
        "questions",
        sa.Column(
            "clo_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )

    # 5. New table: course_clos
    op.create_table(
        "course_clos",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "course_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("courses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column(
            "source",
            sa.String(length=30),
            server_default="manual",
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint("course_id", "code", name="uq_course_clos_course_code"),
        sa.CheckConstraint(
            "source IN ('manual', 'syllabus_ai')",
            name="ck_course_clos_source",
        ),
    )
    op.create_index("idx_course_clos_course_id", "course_clos", ["course_id"])
    op.create_index("idx_course_clos_user_course", "course_clos", ["user_id", "course_id"])

    # 6. New table: chapter_clo_mappings
    op.create_table(
        "chapter_clo_mappings",
        sa.Column(
            "chapter_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("course_chapters.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "clo_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("course_clos.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("idx_chapter_clo_mappings_clo_id", "chapter_clo_mappings", ["clo_id"])
    op.create_index("idx_chapter_clo_mappings_chapter_id", "chapter_clo_mappings", ["chapter_id"])


def downgrade() -> None:
    op.drop_index("idx_chapter_clo_mappings_chapter_id", table_name="chapter_clo_mappings")
    op.drop_index("idx_chapter_clo_mappings_clo_id", table_name="chapter_clo_mappings")
    op.drop_table("chapter_clo_mappings")

    op.drop_index("idx_course_clos_user_course", table_name="course_clos")
    op.drop_index("idx_course_clos_course_id", table_name="course_clos")
    op.drop_table("course_clos")

    op.drop_column("questions", "clo_ids")

    op.drop_constraint("ck_course_chapters_scope_mode", "course_chapters", type_="check")
    op.drop_column("course_chapters", "summary_scope_mode")
    op.drop_column("course_chapters", "clo_ids")
    op.drop_column("course_chapters", "is_edited")

    op.drop_constraint("ck_course_summaries_scope_mode", "course_summaries", type_="check")
    op.drop_column("course_summaries", "summary_scope_mode")
    op.drop_column("course_summaries", "clo_ids")
    op.drop_column("course_summaries", "is_edited")

    op.drop_constraint("ck_document_summaries_scope_mode", "document_summaries", type_="check")
    op.drop_column("document_summaries", "summary_scope_mode")
    op.drop_column("document_summaries", "clo_ids")
    op.drop_column("document_summaries", "is_edited")
