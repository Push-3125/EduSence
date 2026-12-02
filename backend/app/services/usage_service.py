"""User-facing AI Token Usage & Cost Summary Service (YC 3).

Adheres strictly to EduSense Invariant 2 (Router -> Service -> Repository)
and Invariant 6 (strictly scoped to authenticated user_id).
"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import Depends
from pydantic import BaseModel, Field

from app.core.errors import TokenBudgetUnavailableError
from app.repositories.ai_usage_repo import AIUsageRepository, get_ai_usage_repo
from app.services.token_budget_service import (
    TokenBudgetService,
    get_token_budget_service,
)


class FeatureUsageItemDTO(BaseModel):
    feature: str
    total_requests: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    estimated_cost: float = 0.0


class ProviderUsageItemDTO(BaseModel):
    provider: str
    total_requests: int = 0
    total_tokens: int = 0
    estimated_cost: float = 0.0


class UserUsageSummaryDTO(BaseModel):
    window_days: int = 30
    total_requests: int = 0
    total_prompt_tokens: int = 0
    total_completion_tokens: int = 0
    total_tokens: int = 0
    estimated_cost: float = 0.0
    daily_tokens_used: int = 0
    daily_token_budget: int = 15000
    by_feature: list[FeatureUsageItemDTO] = Field(default_factory=list)
    by_provider: list[ProviderUsageItemDTO] = Field(default_factory=list)


class UsageService:
    """Service computing per-user AI token & cost analytics for YC 3 Cost Dashboard."""

    def __init__(
        self,
        usage_repo: AIUsageRepository,
        token_budget_service: TokenBudgetService | None = None,
    ) -> None:
        self.usage_repo = usage_repo
        self.token_budget_service = token_budget_service

    async def get_user_usage_summary(
        self,
        *,
        user_id: uuid.UUID,
        plan_code: str = "free",
        days: int = 30,
    ) -> UserUsageSummaryDTO:
        """Return user-scoped token and cost breakdown by feature & provider plus daily budget."""
        safe_days = max(1, min(365, int(days)))
        data = await self.usage_repo.get_user_usage_breakdown(user_id=user_id, days=safe_days)

        db_today_tokens = int(data.get("today_tokens", 0))
        daily_used = db_today_tokens
        daily_budget = (
            self.token_budget_service.resolve_daily_budget(plan_code)
            if self.token_budget_service is not None
            else (80000 if (plan_code or "").strip().lower() == "pro" else 15000)
        )
        if self.token_budget_service is not None:
            try:
                redis_used, daily_budget = await self.token_budget_service.get_daily_usage(
                    user_id=user_id, plan_code=plan_code
                )
                daily_used = max(redis_used, db_today_tokens)
            except TokenBudgetUnavailableError:
                daily_used = db_today_tokens

        return UserUsageSummaryDTO(
            window_days=safe_days,
            total_requests=int(data.get("total_requests", 0)),
            total_prompt_tokens=int(data.get("total_prompt_tokens", 0)),
            total_completion_tokens=int(data.get("total_completion_tokens", 0)),
            total_tokens=int(data.get("total_tokens", 0)),
            estimated_cost=round(float(data.get("estimated_cost", 0.0)), 6),
            daily_tokens_used=daily_used,
            daily_token_budget=daily_budget,
            by_feature=[FeatureUsageItemDTO(**item) for item in data.get("by_feature", [])],
            by_provider=[ProviderUsageItemDTO(**item) for item in data.get("by_provider", [])],
        )


async def get_usage_service(
    usage_repo: Annotated[AIUsageRepository, Depends(get_ai_usage_repo)],
    token_budget_service: Annotated[TokenBudgetService, Depends(get_token_budget_service)],
) -> UsageService:
    """FastAPI dependency provider for UsageService."""
    return UsageService(
        usage_repo=usage_repo,
        token_budget_service=token_budget_service,
    )
