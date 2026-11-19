"""Create payment webhook events ledger and expand transaction review fields.

Revision ID: 0005_webhook_events_ledger
Revises: 0004_course_nb_and_matrix
Create Date: 2026-11-07 17:30:00.000000
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0005_webhook_events_ledger"
down_revision: str | None = "0004_course_nb_and_matrix"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


_UPGRADE_STATEMENTS: tuple[str, ...] = (
    # 1. Create table payment_webhook_events
    """
    CREATE TABLE IF NOT EXISTS payment_webhook_events (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        provider VARCHAR(30) NOT NULL DEFAULT 'sepay',
        sepay_transaction_id VARCHAR(255) NOT NULL,
        reference_code VARCHAR(255),
        transfer_amount BIGINT NOT NULL,
        transfer_type VARCHAR(20) NOT NULL,
        transaction_date TIMESTAMPTZ,
        raw_payload JSONB NOT NULL,
        filtered_headers JSONB NOT NULL,
        status VARCHAR(30) NOT NULL DEFAULT 'pending',
        outcome VARCHAR(50),
        transaction_id UUID REFERENCES payment_transactions(id) ON DELETE SET NULL,
        user_id UUID REFERENCES users(id) ON DELETE SET NULL,
        error_message TEXT,
        retry_count INTEGER NOT NULL DEFAULT 0,
        locked_at TIMESTAMPTZ,
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        processed_at TIMESTAMPTZ,
        CONSTRAINT uq_payment_webhook_events_provider_sepay_id UNIQUE (provider, sepay_transaction_id),
        CONSTRAINT ck_payment_webhook_events_status CHECK (
            status IN ('pending', 'processing', 'processed', 'ignored', 'needs_review', 'failed')
        )
    );
    """,
    # 2. Indexes for payment_webhook_events
    """
    CREATE INDEX IF NOT EXISTS ix_payment_webhook_events_status
        ON payment_webhook_events(status);
    """,
    """
    CREATE INDEX IF NOT EXISTS ix_payment_webhook_events_reference_code
        ON payment_webhook_events(reference_code);
    """,
    """
    CREATE INDEX IF NOT EXISTS ix_payment_webhook_events_transaction_id
        ON payment_webhook_events(transaction_id);
    """,
    """
    CREATE INDEX IF NOT EXISTS ix_payment_webhook_events_created_at
        ON payment_webhook_events(created_at DESC);
    """,
    # 3. Add audit and review columns to payment_transactions
    """
    ALTER TABLE payment_transactions
        ADD COLUMN IF NOT EXISTS amount_received_vnd BIGINT,
        ADD COLUMN IF NOT EXISTS amount_overpaid_vnd BIGINT NOT NULL DEFAULT 0,
        ADD COLUMN IF NOT EXISTS review_reason VARCHAR(50),
        ADD COLUMN IF NOT EXISTS refund_status VARCHAR(30);
    """,
    # 4. Standardize check constraint on payment_transactions status (chốt completed, thêm needs_review)
    """
    ALTER TABLE payment_transactions
        DROP CONSTRAINT IF EXISTS ck_payment_transactions_status;
    """,
    """
    ALTER TABLE payment_transactions
        ADD CONSTRAINT ck_payment_transactions_status
        CHECK (status IN ('pending', 'completed', 'failed', 'refunded', 'needs_review'));
    """,
    # 5. Allow 'payments' in notifications category check constraint
    """
    ALTER TABLE notifications
        DROP CONSTRAINT IF EXISTS ck_notifications_category;
    """,
    """
    ALTER TABLE notifications
        ADD CONSTRAINT ck_notifications_category
        CHECK (category IN ('assignments', 'exams', 'progress', 'study_plans', 'ai', 'payments'));
    """,
)

_DOWNGRADE_STATEMENTS: tuple[str, ...] = (
    # 0. Clean up any notifications with category='payments' before restoring 0004 constraint
    """
    DELETE FROM notifications WHERE category = 'payments';
    """,
    # 1. Revert notifications category check constraint
    """
    ALTER TABLE notifications
        DROP CONSTRAINT IF EXISTS ck_notifications_category;
    """,
    """
    ALTER TABLE notifications
        ADD CONSTRAINT ck_notifications_category
        CHECK (category IN ('assignments', 'exams', 'progress', 'study_plans', 'ai'));
    """,
    # 2. Revert check constraint on payment_transactions (migrate needs_review to failed)
    """
    UPDATE payment_transactions SET status = 'failed' WHERE status = 'needs_review';
    """,
    """
    ALTER TABLE payment_transactions
        DROP CONSTRAINT IF EXISTS ck_payment_transactions_status;
    """,
    """
    ALTER TABLE payment_transactions
        ADD CONSTRAINT ck_payment_transactions_status
        CHECK (status IN ('pending', 'completed', 'succeeded', 'failed', 'refunded'));
    """,
    # 3. Drop added columns from payment_transactions
    """
    ALTER TABLE payment_transactions
        DROP COLUMN IF EXISTS amount_received_vnd,
        DROP COLUMN IF EXISTS amount_overpaid_vnd,
        DROP COLUMN IF EXISTS review_reason,
        DROP COLUMN IF EXISTS refund_status;
    """,
    # 3. Drop payment_webhook_events table
    """
    DROP TABLE IF EXISTS payment_webhook_events CASCADE;
    """,
)


def upgrade() -> None:
    """Apply schema modifications in order."""
    for stmt in _UPGRADE_STATEMENTS:
        op.execute(stmt)


def downgrade() -> None:
    """Revert schema modifications in reverse order.

    WARNING: DESTRUCTIVE OPERATION - DO NOT EXECUTE IN PRODUCTION!
    This downgrade permanently drops the payment_webhook_events ledger table,
    deletes all in-app payment notifications (category='payments'), forces
    transactions in 'needs_review' status to 'failed', and drops financial
    tracking columns (amount_received_vnd, amount_overpaid_vnd, review_reason).
    This operation is destructive and must NEVER be executed in production environments.
    """
    for stmt in _DOWNGRADE_STATEMENTS:
        op.execute(stmt)
