"""User-facing AI Token Usage & Cost Summary Service (YC 3).

Adheres strictly to EduSense Invariant 2 (Router -> Service -> Repository)
and Invariant 6 (strictly scoped to authenticated user_id).
"""

from __future__ import annotations

import inspect
import logging
import uuid
from decimal import Decimal
from typing import Annotated, Any

from fastapi import Depends
from pydantic import BaseModel, Field

from app.core.ai_types import (
    calculate_cost,
    consume_last_llm_usage,
    consume_reserved_daily_tokens,
    infer_provider_from_model,
    sanitize_error_message,
)
from app.core.errors import TokenBudgetUnavailableError
from app.core.interfaces import TokenBudgetProtocol
from app.repositories.ai_usage_repo import (
    VALID_REQUEST_STATUSES,
    AIUsageLog,
    AIUsageRepository,
    get_ai_usage_repo,
)
from app.services.token_budget_service import (
    TokenBudgetService,
    get_token_budget_service,
)

logger = logging.getLogger("edusense.services.usage")

_FREE_PROVIDERS = frozenset({"ollama", "local_ollama", "degraded", "notebooklm"})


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


class AIUsageRecorder:
    """API Backend usage telemetry logger persisting token/cost metrics via AIUsageRepository.

    Decouples API Backend services from `app.providers.usage_logger` while keeping identical
    token reconciliation and billing semantics (Architecture Design v1.5 Figure 3 & 7).
    """

    def __init__(
        self,
        repository: AIUsageRepository | None = None,
        token_budget_service: TokenBudgetProtocol | None = None,
    ) -> None:
        self._repository = repository
        self._token_budget_service = token_budget_service

    @property
    def repository(self) -> AIUsageRepository | None:
        return self._repository

    @staticmethod
    def calculate_cost(
        model_name: str,
        prompt_tokens: int,
        completion_tokens: int = 0,
        *,
        provider: str | None = None,
    ) -> float:
        return calculate_cost(model_name, prompt_tokens, completion_tokens, provider=provider)

    async def log_ai_call(
        self,
        user_id: uuid.UUID,
        feature: str,
        model_name: str,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        total_tokens: int | None = None,
        latency_ms: int | None = None,
        request_status: str = "success",
        error_message: str | None = None,
        conversation_id: uuid.UUID | None = None,
        message_id: uuid.UUID | None = None,
        estimated_cost: float | Decimal | None = None,
        provider: str = "google",
        repository: AIUsageRepository | None = None,
        confidence_score: float | None = None,
        confidence_level: str | None = None,
        confidence_breakdown: dict[str, Any] | None = None,
        provider_used: str | None = None,
        fallback_reason: str | None = None,
        token_budget_service: TokenBudgetProtocol | None = None,
    ) -> AIUsageLog | None:
        captured = consume_last_llm_usage()
        target_repo = repository or self._repository
        if target_repo is None:
            return None

        normalized_status = request_status.strip().lower() if request_status else "success"
        if normalized_status not in VALID_REQUEST_STATUSES:
            normalized_status = "failed"

        if captured is not None and (
            captured.prompt_tokens > 0 or captured.completion_tokens > 0 or captured.total_tokens > 0
        ):
            safe_prompt_tokens = max(0, captured.prompt_tokens)
            safe_completion_tokens = max(0, captured.completion_tokens)
            raw_total = max(safe_prompt_tokens + safe_completion_tokens, captured.total_tokens)
            if raw_total > safe_prompt_tokens + safe_completion_tokens:
                safe_completion_tokens += raw_total - (safe_prompt_tokens + safe_completion_tokens)
            safe_total_tokens = safe_prompt_tokens + safe_completion_tokens
        else:
            safe_prompt_tokens = max(0, int(prompt_tokens or 0))
            safe_completion_tokens = max(0, int(completion_tokens or 0))
            if total_tokens is not None and int(total_tokens) > (
                safe_prompt_tokens + safe_completion_tokens
            ):
                safe_completion_tokens += int(total_tokens) - (
                    safe_prompt_tokens + safe_completion_tokens
                )
            safe_total_tokens = safe_prompt_tokens + safe_completion_tokens

        effective_model_name = (
            (captured.model_name if captured and captured.model_name else None)
            or model_name
            or "unknown"
        ).strip()
        effective_provider_used = (
            provider_used
            or (captured.provider_used if captured and captured.provider_used else None)
            or infer_provider_from_model(effective_model_name, provider)
        ).strip().lower()
        effective_provider = (
            effective_provider_used
            if provider == "google" and effective_provider_used != "google"
            else (provider or effective_provider_used).strip().lower()
        )
        effective_fallback_reason = (
            fallback_reason
            or (captured.fallback_reason if captured and captured.fallback_reason else None)
            or "none"
        ).strip().lower()

        cost_value = (
            self.calculate_cost(
                effective_model_name,
                safe_prompt_tokens,
                safe_completion_tokens,
                provider=effective_provider_used,
            )
            if estimated_cost is None
            else max(0.0, float(estimated_cost))
        )

        budget_svc = token_budget_service or self._token_budget_service
        if budget_svc is not None:
            reserved_est = consume_reserved_daily_tokens(user_id)
            billable_tokens = (
                0 if effective_provider_used in _FREE_PROVIDERS else safe_total_tokens
            )
            if reserved_est is not None:
                await budget_svc.reconcile_actual_tokens(
                    user_id=user_id,
                    estimated_tokens=reserved_est,
                    actual_tokens=billable_tokens,
                )
            elif billable_tokens > 0 and normalized_status == "success":
                await budget_svc.record_daily_tokens(user_id=user_id, tokens=billable_tokens)

        create_kwargs: dict[str, Any] = {
            "user_id": user_id,
            "feature": feature,
            "model_name": effective_model_name,
            "prompt_tokens": safe_prompt_tokens,
            "completion_tokens": safe_completion_tokens,
            "total_tokens": safe_total_tokens,
            "latency_ms": max(0, latency_ms) if latency_ms is not None else None,
            "request_status": normalized_status,
            "error_message": sanitize_error_message(error_message),
            "conversation_id": conversation_id,
            "message_id": message_id,
            "estimated_cost": Decimal(str(cost_value)),
            "provider": effective_provider,
        }
        extra_kwargs = {
            "confidence_score": confidence_score,
            "confidence_level": confidence_level,
            "confidence_breakdown": confidence_breakdown,
            "provider_used": effective_provider_used,
            "fallback_reason": effective_fallback_reason,
        }
        try:
            sig = inspect.signature(target_repo.create_log)
            accepts_var_kw = any(
                p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
            )
            for k, v in extra_kwargs.items():
                if accepts_var_kw or k in sig.parameters:
                    create_kwargs[k] = v
        except (TypeError, ValueError):
            create_kwargs.update(extra_kwargs)

        try:
            return await target_repo.create_log(**create_kwargs)
        except Exception:
            logger.exception("Failed to persist AI usage log for user %s", user_id)
            return None


def get_usage_logger(
    usage_repo: Annotated[AIUsageRepository, Depends(get_ai_usage_repo)],
    token_budget_service: Annotated[TokenBudgetService, Depends(get_token_budget_service)],
) -> AIUsageRecorder:
    """FastAPI dependency returning API Backend AIUsageRecorder (zero app.providers import)."""
    return AIUsageRecorder(
        repository=usage_repo,
        token_budget_service=token_budget_service,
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
