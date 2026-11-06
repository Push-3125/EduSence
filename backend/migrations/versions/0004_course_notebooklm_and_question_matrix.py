"""Add course summaries, chapter indexing, and question matrix support.

Revision ID: 0004_course_nb_and_matrix
Revises: 0003_optimize_backend_indexes
Create Date: 2026-11-06 15:15:00.000000
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0004_course_nb_and_matrix"
down_revision: str | None = "0003_optimize_backend_indexes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_UPGRADE_STATEMENTS: tuple[str, ...] = (
    # 1. Create table course_summaries
    """
    CREATE TABLE IF NOT EXISTS course_summaries (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        course_id UUID NOT NULL,
        user_id UUID NOT NULL,
        overview TEXT NOT NULL,
        chapters JSONB NOT NULL DEFAULT '[]'::jsonb,
        key_concepts JSONB NOT NULL DEFAULT '[]'::jsonb,
        status VARCHAR(20) NOT NULL DEFAULT 'completed',
        model_name VARCHAR(100),
        source_document_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT fk_course_summaries_course FOREIGN KEY (course_id)
            REFERENCES courses(id) ON DELETE CASCADE,
        CONSTRAINT fk_course_summaries_user FOREIGN KEY (user_id)
            REFERENCES users(id) ON DELETE CASCADE,
        CONSTRAINT uq_course_summaries_course UNIQUE (course_id),
        CONSTRAINT ck_course_summaries_status CHECK (
            status IN ('pending', 'processing', 'completed', 'failed')
        )
    );
    """,
    "CREATE INDEX IF NOT EXISTS idx_course_summaries_user_id ON course_summaries(user_id);",
    "CREATE INDEX IF NOT EXISTS idx_course_summaries_course_id ON course_summaries(course_id);",

    # 2. Add question generation tracker columns to courses
    "ALTER TABLE courses ADD COLUMN IF NOT EXISTS question_generation_count INTEGER NOT NULL DEFAULT 0;",
    "ALTER TABLE courses ADD COLUMN IF NOT EXISTS last_consolidated_at TIMESTAMPTZ;",

    # 3. Add bank_type, preset_type, chapter columns to question_banks
    "ALTER TABLE question_banks ADD COLUMN IF NOT EXISTS bank_type VARCHAR(30) NOT NULL DEFAULT 'document';",
    "ALTER TABLE question_banks ADD COLUMN IF NOT EXISTS preset_type VARCHAR(30);",
    "ALTER TABLE question_banks ADD COLUMN IF NOT EXISTS chapter_index INTEGER;",
    "ALTER TABLE question_banks ADD COLUMN IF NOT EXISTS chapter_name VARCHAR(255);",
    "CREATE INDEX IF NOT EXISTS idx_question_banks_course_preset ON question_banks(course_id, preset_type);",

    # 4. Modify questions table to support short_answer, taxonomy_level, chapter, and vector embedding
    "ALTER TABLE questions DROP CONSTRAINT IF EXISTS ck_questions_type;",
    "ALTER TABLE questions DROP CONSTRAINT IF EXISTS ck_questions_options;",
    "ALTER TABLE questions ADD CONSTRAINT ck_questions_type CHECK (question_type IN ('multiple_choice', 'short_answer', 'essay'));",
    """
    ALTER TABLE questions ADD CONSTRAINT ck_questions_options CHECK (
        (question_type = 'multiple_choice' AND options IS NOT NULL AND jsonb_typeof(options) = 'array')
        OR (question_type IN ('short_answer', 'essay'))
    );
    """,
    "ALTER TABLE questions ADD COLUMN IF NOT EXISTS taxonomy_level VARCHAR(30) DEFAULT 'comprehension';",
    "ALTER TABLE questions ADD COLUMN IF NOT EXISTS chapter_index INTEGER;",
    "ALTER TABLE questions ADD COLUMN IF NOT EXISTS chapter_name VARCHAR(255);",
    "ALTER TABLE questions ADD COLUMN IF NOT EXISTS question_embedding vector(768);",
    "ALTER TABLE questions DROP CONSTRAINT IF EXISTS ck_questions_taxonomy_level;",
    """
    ALTER TABLE questions ADD CONSTRAINT ck_questions_taxonomy_level CHECK (
        taxonomy_level IS NULL OR taxonomy_level IN ('recognition', 'comprehension', 'application', 'advanced_application')
    );
    """,
    "CREATE INDEX IF NOT EXISTS idx_questions_bank_chapter ON questions(question_bank_id, chapter_index);",
    "CREATE INDEX IF NOT EXISTS idx_questions_embedding_hnsw ON questions USING hnsw (question_embedding vector_cosine_ops);",
)

_DOWNGRADE_STATEMENTS: tuple[str, ...] = (
    "DROP INDEX IF EXISTS idx_questions_embedding_hnsw;",
    "DROP INDEX IF EXISTS idx_questions_bank_chapter;",
    "ALTER TABLE questions DROP CONSTRAINT IF EXISTS ck_questions_taxonomy_level;",
    "ALTER TABLE questions DROP COLUMN IF EXISTS question_embedding;",
    "ALTER TABLE questions DROP COLUMN IF EXISTS chapter_name;",
    "ALTER TABLE questions DROP COLUMN IF EXISTS chapter_index;",
    "ALTER TABLE questions DROP COLUMN IF EXISTS taxonomy_level;",
    "ALTER TABLE questions DROP CONSTRAINT IF EXISTS ck_questions_type;",
    "ALTER TABLE questions DROP CONSTRAINT IF EXISTS ck_questions_options;",
    "ALTER TABLE questions ADD CONSTRAINT ck_questions_type CHECK (question_type IN ('multiple_choice', 'essay'));",
    """
    ALTER TABLE questions ADD CONSTRAINT ck_questions_options CHECK (
        (question_type = 'multiple_choice' AND options IS NOT NULL AND jsonb_typeof(options) = 'array')
        OR (question_type = 'essay')
    );
    """,
    "DROP INDEX IF EXISTS idx_question_banks_course_preset;",
    "ALTER TABLE question_banks DROP COLUMN IF EXISTS chapter_name;",
    "ALTER TABLE question_banks DROP COLUMN IF EXISTS chapter_index;",
    "ALTER TABLE question_banks DROP COLUMN IF EXISTS preset_type;",
    "ALTER TABLE question_banks DROP COLUMN IF EXISTS bank_type;",
    "ALTER TABLE courses DROP COLUMN IF EXISTS last_consolidated_at;",
    "ALTER TABLE courses DROP COLUMN IF EXISTS question_generation_count;",
    "DROP TABLE IF EXISTS course_summaries CASCADE;",
)


def upgrade() -> None:
    for stmt in _UPGRADE_STATEMENTS:
        cleaned = stmt.strip()
        if cleaned:
            op.execute(cleaned)


def downgrade() -> None:
    for stmt in _DOWNGRADE_STATEMENTS:
        cleaned = stmt.strip()
        if cleaned:
            op.execute(cleaned)
