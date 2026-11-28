"""Upgrade schema for YC 2, YC 3, YC 6&7, YC 8, YC 9, YC 11.

Changes:
1. YC 6&7: Safely migrate pgvector columns document_chunks.embedding and
   questions.question_embedding from vector(768) -> vector(384)
   (DROP HNSW index -> ALTER COLUMN TYPE vector(384) USING NULL -> recreate HNSW index).
   Also adds questions.accepted_synonyms (JSONB).
2. YC 2: Create batch_job_checkpoints table for resumable Map-Reduce jobs.
3. YC 3 & YC 8: Add confidence_score, confidence_level, confidence_breakdown,
   provider_used, fallback_reason to ai_usage_logs; confidence & gate_decision
   columns to ai_messages; confidence_level, confidence_breakdown, grading_tier,
   semantic_similarity to practice_answer_results; allow pending_regrade status
   on practice_attempts.
4. YC 9: Create user_weakness_profiles table; add courses.final_exam_prompted_at.

Revision ID: 0017_yc2_3_6_7_8_9_11_upgrade
Revises: 0016_course_summary_sessions
Create Date: 2026-11-26 00:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0017_yc2_3_6_7_8_9_11_upgrade"
down_revision: str | None = "0016_course_summary_sessions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ------------------------------------------------------------------
    # 1. YC 6 & 7: Safe vector(768) -> vector(384) migration
    # ------------------------------------------------------------------
    op.execute("DROP INDEX IF EXISTS idx_document_chunks_embedding_hnsw")
    op.execute("ALTER TABLE document_chunks ALTER COLUMN embedding DROP NOT NULL")
    op.execute(
        "ALTER TABLE document_chunks "
        "ALTER COLUMN embedding TYPE vector(384) USING NULL"
    )
    op.execute(
        "CREATE INDEX idx_document_chunks_embedding_hnsw "
        "ON document_chunks USING hnsw (embedding vector_cosine_ops) "
        "WITH (m = 16, ef_construction = 64)"
    )

    op.execute("DROP INDEX IF EXISTS idx_questions_embedding_hnsw")
    op.execute(
        "ALTER TABLE questions "
        "ALTER COLUMN question_embedding TYPE vector(384) USING NULL"
    )
    op.execute(
        "CREATE INDEX idx_questions_embedding_hnsw "
        "ON questions USING hnsw (question_embedding vector_cosine_ops) "
        "WITH (m = 16, ef_construction = 64)"
    )

    # YC 6 & 7: accepted_synonyms on questions
    op.add_column(
        "questions",
        sa.Column(
            "accepted_synonyms",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )

    # ------------------------------------------------------------------
    # 2. YC 2: batch_job_checkpoints table
    # ------------------------------------------------------------------
    op.create_table(
        "batch_job_checkpoints",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("job_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("batch_index", sa.Integer(), nullable=False),
        sa.Column("total_batches", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default="pending",
            nullable=False,
        ),
        sa.Column(
            "partial_result",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column("error_message", sa.Text(), nullable=True),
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
        sa.ForeignKeyConstraint(
            ["job_id"], ["background_jobs.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("job_id", "batch_index", name="uq_batch_checkpoint_job_idx"),
        sa.CheckConstraint(
            "status IN ('pending', 'processing', 'completed', 'failed')",
            name="ck_batch_job_checkpoints_status",
        ),
        sa.CheckConstraint(
            "batch_index >= 0 AND total_batches > 0",
            name="ck_batch_job_checkpoints_bounds",
        ),
    )
    op.create_index(
        "idx_batch_job_checkpoints_job_id",
        "batch_job_checkpoints",
        ["job_id"],
    )

    # ------------------------------------------------------------------
    # 3. YC 3 & YC 8: Confidence & telemetry columns
    # ------------------------------------------------------------------
    op.add_column("ai_usage_logs", sa.Column("confidence_score", sa.Float(), nullable=True))
    op.add_column(
        "ai_usage_logs", sa.Column("confidence_level", sa.String(length=20), nullable=True)
    )
    op.add_column(
        "ai_usage_logs",
        sa.Column("confidence_breakdown", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "ai_usage_logs", sa.Column("provider_used", sa.String(length=50), nullable=True)
    )
    op.add_column(
        "ai_usage_logs", sa.Column("fallback_reason", sa.String(length=50), nullable=True)
    )

    op.add_column("ai_messages", sa.Column("confidence_score", sa.Float(), nullable=True))
    op.add_column(
        "ai_messages", sa.Column("confidence_level", sa.String(length=20), nullable=True)
    )
    op.add_column(
        "ai_messages",
        sa.Column("confidence_breakdown", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "ai_messages", sa.Column("gate_decision", sa.String(length=30), nullable=True)
    )

    op.add_column(
        "practice_answer_results",
        sa.Column("confidence_level", sa.String(length=20), nullable=True),
    )
    op.add_column(
        "practice_answer_results",
        sa.Column("confidence_breakdown", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "practice_answer_results",
        sa.Column("grading_tier", sa.String(length=30), nullable=True),
    )
    op.add_column(
        "practice_answer_results",
        sa.Column("semantic_similarity", sa.Float(), nullable=True),
    )

    op.execute(
        "ALTER TABLE practice_attempts DROP CONSTRAINT IF EXISTS ck_practice_attempts_status"
    )
    op.execute(
        "ALTER TABLE practice_attempts ADD CONSTRAINT ck_practice_attempts_status "
        "CHECK (status IN ('in_progress', 'submitted', 'grading', 'graded', 'failed', 'grading_failed', 'pending_regrade'))"
    )

    # ------------------------------------------------------------------
    # 4. YC 9: user_weakness_profiles & courses.final_exam_prompted_at
    # ------------------------------------------------------------------
    op.add_column(
        "courses",
        sa.Column("final_exam_prompted_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "user_weakness_profiles",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("chapter_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("clo_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("topic_name", sa.String(length=255), nullable=True),
        sa.Column("weighted_score", sa.Float(), server_default="0.0", nullable=False),
        sa.Column("questions_answered", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "is_weak",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("last_attempt_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["chapter_id"], ["course_chapters.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["clo_id"], ["course_clos.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "weighted_score >= 0.0 AND weighted_score <= 1.0",
            name="ck_user_weakness_score_bounds",
        ),
        sa.CheckConstraint(
            "questions_answered >= 0",
            name="ck_user_weakness_questions_answered",
        ),
    )
    op.create_index(
        "idx_user_weakness_user_course_weak",
        "user_weakness_profiles",
        ["user_id", "course_id", "is_weak"],
    )
    op.create_index(
        "idx_user_weakness_lookup",
        "user_weakness_profiles",
        ["user_id", "course_id", "chapter_id", "clo_id"],
    )


def downgrade() -> None:
    op.drop_index("idx_user_weakness_lookup", table_name="user_weakness_profiles")
    op.drop_index("idx_user_weakness_user_course_weak", table_name="user_weakness_profiles")
    op.drop_table("user_weakness_profiles")
    op.drop_column("courses", "final_exam_prompted_at")

    op.execute(
        "ALTER TABLE practice_attempts DROP CONSTRAINT IF EXISTS ck_practice_attempts_status"
    )
    op.execute(
        "UPDATE practice_attempts SET status = 'grading_failed' WHERE status = 'pending_regrade'"
    )
    op.execute(
        "ALTER TABLE practice_attempts ADD CONSTRAINT ck_practice_attempts_status "
        "CHECK (status IN ('in_progress', 'submitted', 'grading', 'graded', 'failed', 'grading_failed'))"
    )

    op.drop_column("practice_answer_results", "semantic_similarity")
    op.drop_column("practice_answer_results", "grading_tier")
    op.drop_column("practice_answer_results", "confidence_breakdown")
    op.drop_column("practice_answer_results", "confidence_level")

    op.drop_column("ai_messages", "gate_decision")
    op.drop_column("ai_messages", "confidence_breakdown")
    op.drop_column("ai_messages", "confidence_level")
    op.drop_column("ai_messages", "confidence_score")

    op.drop_column("ai_usage_logs", "fallback_reason")
    op.drop_column("ai_usage_logs", "provider_used")
    op.drop_column("ai_usage_logs", "confidence_breakdown")
    op.drop_column("ai_usage_logs", "confidence_level")
    op.drop_column("ai_usage_logs", "confidence_score")

    op.drop_index("idx_batch_job_checkpoints_job_id", table_name="batch_job_checkpoints")
    op.drop_table("batch_job_checkpoints")

    op.drop_column("questions", "accepted_synonyms")

    op.execute("DROP INDEX IF EXISTS idx_questions_embedding_hnsw")
    op.execute(
        "ALTER TABLE questions "
        "ALTER COLUMN question_embedding TYPE vector(768) USING NULL"
    )
    op.execute(
        "CREATE INDEX idx_questions_embedding_hnsw "
        "ON questions USING hnsw (question_embedding vector_cosine_ops) "
        "WITH (m = 16, ef_construction = 64)"
    )

    op.execute("DROP INDEX IF EXISTS idx_document_chunks_embedding_hnsw")
    op.execute(
        "ALTER TABLE document_chunks "
        "ALTER COLUMN embedding TYPE vector(768) USING NULL"
    )
    op.execute(
        "CREATE INDEX idx_document_chunks_embedding_hnsw "
        "ON document_chunks USING hnsw (embedding vector_cosine_ops) "
        "WITH (m = 16, ef_construction = 64)"
    )
