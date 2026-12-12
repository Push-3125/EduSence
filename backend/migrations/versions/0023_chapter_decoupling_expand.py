"""Expand migration for chapter decoupling: version counters, origin_mode, syllabus_outline,
question_banks.chapter_id, documents.target_chapter_id, and chapter_match_suggestions.

Revision ID: 0023_chapter_decoupling_expand
Revises: 0022_add_search_hotpath_indexes
Create Date: 2026-12-12 18:05:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0023_chapter_decoupling_expand"
down_revision: str | None = "0022_add_search_hotpath_indexes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. courses: structure version counter + monotonic Final Exam unlock timestamp
    op.add_column(
        "courses",
        sa.Column("chapter_structure_version", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "courses",
        sa.Column("final_exam_unlocked_at", sa.DateTime(timezone=True), nullable=True),
    )

    # 2. course_summaries: compare-and-set version + monotonic sequence
    op.add_column(
        "course_summaries",
        sa.Column("based_on_structure_version", sa.Integer(), nullable=True),
    )
    op.add_column(
        "course_summaries",
        sa.Column("summary_generation_seq", sa.BigInteger(), server_default="0", nullable=False),
    )

    # 3. course_chapters: origin_mode (nullable in Expand) + per-chapter CAS counters + syllabus_outline mode
    op.add_column(
        "course_chapters",
        sa.Column("origin_mode", sa.String(length=30), nullable=True),
    )
    op.add_column(
        "course_chapters",
        sa.Column("content_version", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "course_chapters",
        sa.Column("summary_based_on_version", sa.Integer(), nullable=True),
    )
    op.add_column(
        "course_chapters",
        sa.Column("summary_generation_seq", sa.BigInteger(), server_default="0", nullable=False),
    )
    op.execute("UPDATE course_chapters SET origin_mode = source_mode")
    op.drop_constraint("ck_course_chapters_source_mode", "course_chapters", type_="check")
    op.create_check_constraint(
        "ck_course_chapters_source_mode",
        "course_chapters",
        "source_mode IN ('lecture_1to1', 'textbook_toc', 'syllabus_outline')",
    )
    op.create_check_constraint(
        "ck_course_chapters_origin_mode",
        "course_chapters",
        "origin_mode IS NULL OR origin_mode IN ('lecture_1to1', 'textbook_toc', 'syllabus_outline')",
    )

    # 4. question_banks: canonical chapter_id FK + index
    op.add_column(
        "question_banks",
        sa.Column("chapter_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_question_banks_chapter",
        "question_banks",
        "course_chapters",
        ["chapter_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("idx_question_banks_chapter_id", "question_banks", ["chapter_id"])

    # 5. documents: target_chapter_id FK + index + idempotent chapters_processed_at
    op.add_column(
        "documents",
        sa.Column("target_chapter_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "documents",
        sa.Column("chapters_processed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_documents_target_chapter",
        "documents",
        "course_chapters",
        ["target_chapter_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("idx_documents_target_chapter_id", "documents", ["target_chapter_id"])

    # 6. chapter_match_suggestions: ambiguous alignment confirmation queue
    op.create_table(
        "chapter_match_suggestions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_chapter_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("target_chapter_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("similarity_score", sa.Float(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="pending", nullable=False),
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
        sa.CheckConstraint(
            "status IN ('pending', 'accepted', 'rejected')",
            name="ck_chapter_match_suggestions_status",
        ),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_chapter_id"], ["course_chapters.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["target_chapter_id"], ["course_chapters.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_chapter_match_suggestions_pending_pair",
        "chapter_match_suggestions",
        ["course_id", "source_chapter_id", "target_chapter_id"],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.create_index(
        "idx_chapter_match_suggestions_course_status",
        "chapter_match_suggestions",
        ["course_id", "status"],
    )
    op.create_index(
        "idx_chapter_match_suggestions_source_chapter_id",
        "chapter_match_suggestions",
        ["source_chapter_id"],
    )
    op.create_index(
        "idx_chapter_match_suggestions_target_chapter_id",
        "chapter_match_suggestions",
        ["target_chapter_id"],
    )


def downgrade() -> None:
    bind = op.get_bind()
    syllabus_count = bind.execute(
        sa.text(
            "SELECT COUNT(*) FROM course_chapters "
            "WHERE source_mode = 'syllabus_outline' OR origin_mode = 'syllabus_outline'"
        )
    ).scalar_one()
    if syllabus_count and int(syllabus_count) > 0:
        raise RuntimeError(
            f"Cannot safely downgrade 0023_chapter_decoupling_expand while {syllabus_count} "
            "syllabus_outline chapter(s) exist; archive or remove them explicitly first."
        )

    op.drop_index(
        "idx_chapter_match_suggestions_target_chapter_id", table_name="chapter_match_suggestions"
    )
    op.drop_index(
        "idx_chapter_match_suggestions_source_chapter_id", table_name="chapter_match_suggestions"
    )
    op.drop_index(
        "idx_chapter_match_suggestions_course_status", table_name="chapter_match_suggestions"
    )
    op.drop_index(
        "uq_chapter_match_suggestions_pending_pair", table_name="chapter_match_suggestions"
    )
    op.drop_table("chapter_match_suggestions")

    op.drop_index("idx_documents_target_chapter_id", table_name="documents")
    op.drop_constraint("fk_documents_target_chapter", "documents", type_="foreignkey")
    op.drop_column("documents", "chapters_processed_at")
    op.drop_column("documents", "target_chapter_id")

    op.drop_index("idx_question_banks_chapter_id", table_name="question_banks")
    op.drop_constraint("fk_question_banks_chapter", "question_banks", type_="foreignkey")
    op.drop_column("question_banks", "chapter_id")

    op.drop_constraint("ck_course_chapters_origin_mode", "course_chapters", type_="check")
    op.drop_constraint("ck_course_chapters_source_mode", "course_chapters", type_="check")
    op.create_check_constraint(
        "ck_course_chapters_source_mode",
        "course_chapters",
        "source_mode IN ('lecture_1to1', 'textbook_toc')",
    )
    op.drop_column("course_chapters", "summary_generation_seq")
    op.drop_column("course_chapters", "summary_based_on_version")
    op.drop_column("course_chapters", "content_version")
    op.drop_column("course_chapters", "origin_mode")

    op.drop_column("course_summaries", "summary_generation_seq")
    op.drop_column("course_summaries", "based_on_structure_version")

    op.drop_column("courses", "final_exam_unlocked_at")
    op.drop_column("courses", "chapter_structure_version")
