"""Quota policy repository and SQLAlchemy model for plan-level AI limits (US 2.23 / TASK-M6-05).

Adheres strictly to:
- Invariant 2: Thin router -> Service -> Repository layering.
- Table schema from initial baseline: quota_policies.
- Constraints:
  * ck_quota_policies_requests: request_limit_per_day >= 0
  * ck_quota_policies_tokens: token_limit_per_day IS NULL OR token_limit_per_day >= 0
  * ck_quota_policies_warning: warning_threshold_percent BETWEEN 1 AND 100
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.quota import AIQuota as AIQuota
from app.models.quota import QuotaPolicy
from app.repositories.audit_repo import SystemSetting
from app.repositories.user_repo import SubscriptionPlan


class QuotaPolicyNotFoundError(Exception):
    """Raised when a quota policy for a requested subscription plan code does not exist."""


class QuotaPolicyRepository:
    """Repository handling database operations for plan-level AI quota policies."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_all_policies(self) -> list[QuotaPolicy]:
        """Return list of all quota policies joined with plan and updater."""
        stmt = (
            select(QuotaPolicy)
            .join(QuotaPolicy.plan)
            .order_by(SubscriptionPlan.code.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_by_plan_code(self, plan_code: str) -> QuotaPolicy | None:
        """Find quota policy by subscription plan code (case-insensitive)."""
        norm_code = plan_code.strip().lower()
        stmt = (
            select(QuotaPolicy)
            .join(QuotaPolicy.plan)
            .where(func.lower(SubscriptionPlan.code) == norm_code)
        )
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def update_policy(
        self,
        plan_code: str,
        request_limit_per_day: int,
        token_limit_per_day: int | None,
        warning_threshold_percent: int,
        updated_by: uuid.UUID,
    ) -> QuotaPolicy:
        """Update or create quota policy limits for a plan and flush changes.

        Args:
            plan_code: Subscription plan code (e.g. 'free', 'pro').
            request_limit_per_day: Daily request ceiling (>= 0).
            token_limit_per_day: Daily token ceiling (>= 0 or None).
            warning_threshold_percent: Usage percent triggering warning (1..100).
            updated_by: UUID of the administrator performing the update.

        Returns:
            The updated QuotaPolicy instance.

        Raises:
            ValueError: If constraints are violated.
            QuotaPolicyNotFoundError: If plan does not exist.
        """
        if request_limit_per_day < 0:
            raise ValueError("request_limit_per_day must be non-negative (>= 0)")
        if token_limit_per_day is not None and token_limit_per_day < 0:
            raise ValueError("token_limit_per_day must be non-negative (>= 0) or None")
        if not (1 <= warning_threshold_percent <= 100):
            raise ValueError("warning_threshold_percent must be between 1 and 100")

        norm_code = plan_code.strip().lower()
        policy = await self.get_by_plan_code(norm_code)

        if not policy:
            plan_stmt = select(SubscriptionPlan).where(
                func.lower(SubscriptionPlan.code) == norm_code
            )
            plan_result = await self.session.execute(plan_stmt)
            plan = plan_result.scalars().first()
            if not plan:
                raise QuotaPolicyNotFoundError(
                    f"Subscription plan '{plan_code}' not found."
                )

            policy = QuotaPolicy(
                plan_id=plan.id,
                request_limit_per_day=request_limit_per_day,
                token_limit_per_day=token_limit_per_day,
                warning_threshold_percent=warning_threshold_percent,
                updated_by=updated_by,
                created_at=datetime.now(UTC),
                updated_at=datetime.now(UTC),
            )
            self.session.add(policy)
        else:
            policy.request_limit_per_day = request_limit_per_day
            policy.token_limit_per_day = token_limit_per_day
            policy.warning_threshold_percent = warning_threshold_percent
            policy.updated_by = updated_by
            policy.updated_at = datetime.now(UTC)

        await self.session.flush()
        # Re-fetch policy with joined relationships to ensure plan and updater are loaded
        refetched = await self.get_by_plan_code(norm_code)
        return refetched or policy

    async def get_system_setting_json(self, key: str) -> dict | None:
        """Read a JSONB configuration payload from system_settings by key."""
        stmt = select(SystemSetting).where(SystemSetting.key == key)
        result = await self.session.execute(stmt)
        row = result.scalars().first()
        if row is None or not isinstance(row.value_json, dict):
            return None
        return dict(row.value_json)


def get_quota_repo(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> QuotaPolicyRepository:
    """FastAPI dependency provider for QuotaPolicyRepository."""
    return QuotaPolicyRepository(session)


__all__ = [
    "QuotaPolicy",
    "QuotaPolicyNotFoundError",
    "QuotaPolicyRepository",
    "SystemSetting",
    "get_quota_repo",
]
