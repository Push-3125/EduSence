"""Add shared question pool columns, question_bank_items M2M table, and user_question_history.

Revision ID: 0010_shared_question_pool
Revises: 0009_chapters_qb_notebooklm
Create Date: 2026-11-16 21:12:00.000000
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0010_shared_question_pool"
down_revision: str | None = "0009_chapters_qb_notebooklm"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


_UPGRADE_STATEMENTS: tuple[str, ...] = (
    # 1. Extend questions table for shared pool ownership, soft-hide, and reuse counter
    """
    ALTER TABLE questions
    ADD COLUMN IF NOT EXISTS created_by UUID NULL REFERENCES users(id) ON DELETE SET NULL;
    """,
    """
    ALTER TABLE questions
    ADD COLUMN IF NOT EXISTS is_visible_to_creator BOOLEAN NOT NULL DEFAULT TRUE;
    """,
    """
    ALTER TABLE questions
    ADD COLUMN IF NOT EXISTS usage_count INTEGER NOT NULL DEFAULT 1;
    """,
    # Backfill created_by from parent question_banks.user_id for existing questions
    """
    UPDATE questions q
    SET created_by = qb.user_id
    FROM question_banks qb
    WHERE q.question_bank_id = qb.id
      AND q.created_by IS NULL;
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_questions_creator_visible
    ON questions(created_by, is_visible_to_creator);
    """,
    # 2. Many-to-Many junction table between question_banks and questions
    """
    CREATE TABLE IF NOT EXISTS question_bank_items (
        bank_id UUID NOT NULL REFERENCES question_banks(id) ON DELETE CASCADE,
        question_id UUID NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
        position INTEGER NOT NULL DEFAULT 0,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        PRIMARY KEY (bank_id, question_id)
    );
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_question_bank_items_bank_pos
    ON question_bank_items(bank_id, position);
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_question_bank_items_question_id
    ON question_bank_items(question_id);
    """,
    # Backfill existing questions into question_bank_items
    """
    INSERT INTO question_bank_items (bank_id, question_id, position, created_at)
    SELECT
        q.question_bank_id,
        q.id,
        ROW_NUMBER() OVER (PARTITION BY q.question_bank_id ORDER BY q.created_at ASC, q.id ASC) - 1,
        q.created_at
    FROM questions q
    WHERE q.question_bank_id IS NOT NULL
    ON CONFLICT (bank_id, question_id) DO NOTHING;
    """,
    # 3. User question history table to avoid repeating recently answered questions
    """
    CREATE TABLE IF NOT EXISTS user_question_history (
        id UUID PRIMARY KEY,
        user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        question_id UUID NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
        answered_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        CONSTRAINT uq_user_question_history_user_question UNIQUE (user_id, question_id)
    );
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_user_question_history_user_answered
    ON user_question_history(user_id, answered_at DESC);
    """,
)


_DOWNGRADE_STATEMENTS: tuple[str, ...] = (
    "DROP TABLE IF EXISTS user_question_history;",
    "DROP TABLE IF EXISTS question_bank_items;",
    "DROP INDEX IF EXISTS idx_questions_creator_visible;",
    "ALTER TABLE questions DROP COLUMN IF EXISTS usage_count;",
    "ALTER TABLE questions DROP COLUMN IF EXISTS is_visible_to_creator;",
    "ALTER TABLE questions DROP COLUMN IF EXISTS created_by;",
)


def upgrade() -> None:
    """Apply shared question pool schema changes."""
    for stmt in _UPGRADE_STATEMENTS:
        op.execute(stmt)


def downgrade() -> None:
    """Revert shared question pool schema changes."""
    for stmt in _DOWNGRADE_STATEMENTS:
        op.execute(stmt)
