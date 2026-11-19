"""Add course_chapters, question bank composite indexes, and NotebookLM sync schema.

Revision ID: 0009_chapters_qb_notebooklm
Revises: 0008_add_pptx_file_type
Create Date: 2026-11-16 09:45:00.000000
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0009_chapters_qb_notebooklm"
down_revision: str | None = "0008_add_pptx_file_type"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


_UPGRADE_STATEMENTS: tuple[str, ...] = (
    # 1. Extend documents table for document role and NotebookLM source sync
    "ALTER TABLE documents ADD COLUMN IF NOT EXISTS document_role VARCHAR(30) NOT NULL DEFAULT 'lecture';",
    "ALTER TABLE documents DROP CONSTRAINT IF EXISTS ck_documents_document_role;",
    """
    ALTER TABLE documents ADD CONSTRAINT ck_documents_document_role CHECK (
        document_role IN ('lecture', 'textbook', 'syllabus', 'other')
    );
    """,
    "ALTER TABLE documents ADD COLUMN IF NOT EXISTS notebook_source_id VARCHAR(255) NULL;",
    "ALTER TABLE documents ADD COLUMN IF NOT EXISTS notebook_sync_status VARCHAR(20) NOT NULL DEFAULT 'PENDING';",
    "ALTER TABLE documents DROP CONSTRAINT IF EXISTS ck_documents_notebook_sync_status;",
    """
    ALTER TABLE documents ADD CONSTRAINT ck_documents_notebook_sync_status CHECK (
        notebook_sync_status IN ('PENDING', 'SYNCED', 'FAILED')
    );
    """,
    # 2. Extend courses table for syllabus CLOs and reference mode
    "ALTER TABLE courses ADD COLUMN IF NOT EXISTS has_syllabus BOOLEAN NOT NULL DEFAULT FALSE;",
    "ALTER TABLE courses ADD COLUMN IF NOT EXISTS syllabus_clos JSONB NOT NULL DEFAULT '[]'::jsonb;",
    "ALTER TABLE courses ADD COLUMN IF NOT EXISTS reference_mode VARCHAR(30) NOT NULL DEFAULT 'content_driven';",
    "ALTER TABLE courses DROP CONSTRAINT IF EXISTS ck_courses_reference_mode;",
    """
    ALTER TABLE courses ADD CONSTRAINT ck_courses_reference_mode CHECK (
        reference_mode IN ('syllabus', 'content_driven')
    );
    """,
    # 3. Create course_chapters table
    """
    CREATE TABLE IF NOT EXISTS course_chapters (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        course_id UUID NOT NULL,
        user_id UUID NOT NULL,
        source_document_id UUID NULL,
        chapter_index INTEGER NOT NULL,
        title VARCHAR(500) NOT NULL,
        short_description TEXT NOT NULL DEFAULT '',
        detailed_summary TEXT NOT NULL DEFAULT '',
        key_topics JSONB NOT NULL DEFAULT '[]'::jsonb,
        key_concepts JSONB NOT NULL DEFAULT '[]'::jsonb,
        start_page INTEGER NULL,
        end_page INTEGER NULL,
        start_chunk_index INTEGER NULL,
        end_chunk_index INTEGER NULL,
        source_mode VARCHAR(30) NOT NULL DEFAULT 'lecture_1to1',
        status VARCHAR(20) NOT NULL DEFAULT 'ready',
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT fk_course_chapters_course FOREIGN KEY (course_id)
            REFERENCES courses(id) ON DELETE CASCADE,
        CONSTRAINT fk_course_chapters_user FOREIGN KEY (user_id)
            REFERENCES users(id) ON DELETE CASCADE,
        CONSTRAINT fk_course_chapters_source_document FOREIGN KEY (source_document_id)
            REFERENCES documents(id) ON DELETE SET NULL,
        CONSTRAINT uq_course_chapters_course_index UNIQUE (course_id, chapter_index),
        CONSTRAINT ck_course_chapters_source_mode CHECK (
            source_mode IN ('lecture_1to1', 'textbook_toc')
        ),
        CONSTRAINT ck_course_chapters_status CHECK (
            status IN ('generating', 'ready', 'failed')
        )
    );
    """,
    "CREATE INDEX IF NOT EXISTS idx_course_chapters_course_id ON course_chapters (course_id);",
    # 4. Link document_chunks to course_chapters
    "ALTER TABLE document_chunks ADD COLUMN IF NOT EXISTS chapter_id UUID NULL;",
    "ALTER TABLE document_chunks DROP CONSTRAINT IF EXISTS fk_document_chunks_chapter;",
    """
    ALTER TABLE document_chunks ADD CONSTRAINT fk_document_chunks_chapter
        FOREIGN KEY (chapter_id) REFERENCES course_chapters(id) ON DELETE SET NULL;
    """,
    "CREATE INDEX IF NOT EXISTS idx_document_chunks_chapter_id ON document_chunks (chapter_id);",
    # 5. Extend questions for centralized course/chapter question bank + backfill
    "ALTER TABLE questions ADD COLUMN IF NOT EXISTS course_id UUID NULL;",
    "ALTER TABLE questions DROP CONSTRAINT IF EXISTS fk_questions_course;",
    """
    ALTER TABLE questions ADD CONSTRAINT fk_questions_course
        FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE CASCADE;
    """,
    """
    UPDATE questions q
    SET course_id = qb.course_id
    FROM question_banks qb
    WHERE q.question_bank_id = qb.id
      AND q.course_id IS NULL;
    """,
    "ALTER TABLE questions ADD COLUMN IF NOT EXISTS chapter_id UUID NULL;",
    "ALTER TABLE questions DROP CONSTRAINT IF EXISTS fk_questions_chapter;",
    """
    ALTER TABLE questions ADD CONSTRAINT fk_questions_chapter
        FOREIGN KEY (chapter_id) REFERENCES course_chapters(id) ON DELETE SET NULL;
    """,
    "CREATE INDEX IF NOT EXISTS idx_questions_course_chapter_type ON questions (course_id, chapter_id, question_type);",
    "CREATE INDEX IF NOT EXISTS idx_questions_course_type_diff ON questions (course_id, question_type, difficulty);",
    # 6. Create course_notebook_mappings table for isolated 1-1 NotebookLM sync
    """
    CREATE TABLE IF NOT EXISTS course_notebook_mappings (
        course_id UUID PRIMARY KEY,
        user_id UUID NOT NULL,
        notebook_id VARCHAR(255) NULL,
        sync_status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
        last_synced_at TIMESTAMPTZ NULL,
        error_message TEXT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT fk_course_notebook_mappings_course FOREIGN KEY (course_id)
            REFERENCES courses(id) ON DELETE CASCADE,
        CONSTRAINT fk_course_notebook_mappings_user FOREIGN KEY (user_id)
            REFERENCES users(id) ON DELETE CASCADE,
        CONSTRAINT uq_course_notebook_mappings_notebook_id UNIQUE (notebook_id),
        CONSTRAINT ck_course_notebook_mappings_sync_status CHECK (
            sync_status IN ('PENDING', 'SYNCED', 'FAILED')
        )
    );
    """,
)


_DOWNGRADE_STATEMENTS: tuple[str, ...] = (
    # 6. Drop course_notebook_mappings
    "DROP TABLE IF EXISTS course_notebook_mappings CASCADE;",
    # 5. Revert questions extensions
    "DROP INDEX IF EXISTS idx_questions_course_type_diff;",
    "DROP INDEX IF EXISTS idx_questions_course_chapter_type;",
    "ALTER TABLE questions DROP CONSTRAINT IF EXISTS fk_questions_chapter;",
    "ALTER TABLE questions DROP COLUMN IF EXISTS chapter_id;",
    "ALTER TABLE questions DROP CONSTRAINT IF EXISTS fk_questions_course;",
    "ALTER TABLE questions DROP COLUMN IF EXISTS course_id;",
    # 4. Revert document_chunks.chapter_id
    "DROP INDEX IF EXISTS idx_document_chunks_chapter_id;",
    "ALTER TABLE document_chunks DROP CONSTRAINT IF EXISTS fk_document_chunks_chapter;",
    "ALTER TABLE document_chunks DROP COLUMN IF EXISTS chapter_id;",
    # 3. Drop course_chapters
    "DROP INDEX IF EXISTS idx_course_chapters_course_id;",
    "DROP TABLE IF EXISTS course_chapters CASCADE;",
    # 2. Revert courses extensions
    "ALTER TABLE courses DROP CONSTRAINT IF EXISTS ck_courses_reference_mode;",
    "ALTER TABLE courses DROP COLUMN IF EXISTS reference_mode;",
    "ALTER TABLE courses DROP COLUMN IF EXISTS syllabus_clos;",
    "ALTER TABLE courses DROP COLUMN IF EXISTS has_syllabus;",
    # 1. Revert documents extensions
    "ALTER TABLE documents DROP CONSTRAINT IF EXISTS ck_documents_notebook_sync_status;",
    "ALTER TABLE documents DROP COLUMN IF EXISTS notebook_sync_status;",
    "ALTER TABLE documents DROP COLUMN IF EXISTS notebook_source_id;",
    "ALTER TABLE documents DROP CONSTRAINT IF EXISTS ck_documents_document_role;",
    "ALTER TABLE documents DROP COLUMN IF EXISTS document_role;",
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
