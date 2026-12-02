"""Update Pro pricing to 99,000 VND / 30 days, quota policies (50/300 req, 15k/80k tokens), and plan_entitlements setting.

Revision ID: 0018_pro_99k_pricing_quotas
Revises: 0017_chapter_pending_status
Create Date: 2026-12-02 13:06:00.000000
"""

from collections.abc import Sequence
import json

from alembic import op

revision: str = "0018_pro_99k_pricing_quotas"
down_revision: str | None = "0017_chapter_pending_status"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PLAN_ENTITLEMENTS: dict[str, object] = {
    "free": {
        "max_file_mb": 20,
        "max_pages": 100,
        "max_courses": 5,
        "question_gen_limit_per_day": 5,
        "features": {
            "essay_grading_mode": "basic",
            "attempt_file_upload": False,
            "export_with_answers": False,
            "weakness_remediation_70_30": False,
            "priority_queue": False,
        },
    },
    "pro": {
        "max_file_mb": 50,
        "max_pages": 500,
        "max_courses": None,
        "question_gen_limit_per_day": 50,
        "features": {
            "essay_grading_mode": "full_rubric",
            "attempt_file_upload": True,
            "export_with_answers": True,
            "weakness_remediation_70_30": True,
            "priority_queue": True,
        },
    },
}


def upgrade() -> None:
    op.execute(
        """
        UPDATE subscription_plans
        SET price_vnd = 99000,
            duration_days = 30,
            is_active = TRUE,
            updated_at = CURRENT_TIMESTAMP
        WHERE code = 'pro';
        """
    )

    op.execute(
        """
        INSERT INTO quota_policies (
            plan_id,
            request_limit_per_day,
            token_limit_per_day,
            warning_threshold_percent
        )
        SELECT id,
               CASE code WHEN 'free' THEN 50 WHEN 'pro' THEN 300 END,
               CASE code WHEN 'free' THEN 15000 WHEN 'pro' THEN 80000 END,
               80
        FROM subscription_plans
        WHERE code IN ('free', 'pro')
        ON CONFLICT (plan_id) DO UPDATE
        SET request_limit_per_day = EXCLUDED.request_limit_per_day,
            token_limit_per_day = EXCLUDED.token_limit_per_day,
            warning_threshold_percent = EXCLUDED.warning_threshold_percent,
            updated_at = CURRENT_TIMESTAMP;
        """
    )

    entitlements_json = json.dumps(_PLAN_ENTITLEMENTS).replace("'", "''")
    op.execute(
        f"""
        INSERT INTO system_settings (key, value_json, description)
        VALUES (
            'plan_entitlements',
            '{entitlements_json}'::jsonb,
            'Per-plan limits (max_file_mb, max_pages, max_courses, question_gen_limit_per_day) and feature flags for Free vs Pro.'
        )
        ON CONFLICT (key) DO UPDATE
        SET value_json = EXCLUDED.value_json,
            description = EXCLUDED.description,
            updated_at = CURRENT_TIMESTAMP;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        UPDATE subscription_plans
        SET price_vnd = 50000,
            duration_days = 30,
            is_active = TRUE,
            updated_at = CURRENT_TIMESTAMP
        WHERE code = 'pro';
        """
    )

    op.execute(
        """
        UPDATE quota_policies AS qp
        SET request_limit_per_day = CASE sp.code WHEN 'free' THEN 10 WHEN 'pro' THEN 150 END,
            token_limit_per_day = NULL,
            warning_threshold_percent = 80,
            updated_at = CURRENT_TIMESTAMP
        FROM subscription_plans AS sp
        WHERE qp.plan_id = sp.id
          AND sp.code IN ('free', 'pro');
        """
    )

    op.execute("DELETE FROM system_settings WHERE key = 'plan_entitlements';")
