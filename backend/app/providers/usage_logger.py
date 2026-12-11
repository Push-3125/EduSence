"""Centralized AI usage logging, real provider token capture, and accurate cost calculation.

Part of the `Providers` shared package (Architecture Design v1.5 Figure 3, 5, 9):
- Called by AI Service, Background Worker, and the shared LLM & Embedding Adapter.
- Never logs prompts, document content, or user messages in plain form.
- Zero imports from `app.services` or `app.api`.
"""

from __future__ import annotations

import inspect
import logging
import uuid
from decimal import Decimal
from typing import Annotated, Any

from fastapi import Depends
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.clients.redis_client import get_redis_client
from app.core.ai_types import (
    DEFAULT_MODEL_PRICING as DEFAULT_MODEL_PRICING,
)
from app.core.ai_types import (
    MODEL_PRICING_TABLE as MODEL_PRICING_TABLE,
)
from app.core.ai_types import (
    NON_DAILY_BUDGET_FEATURES as NON_DAILY_BUDGET_FEATURES,
)
from app.core.ai_types import (
    ZERO_PRICING as ZERO_PRICING,
)
from app.core.ai_types import (
    LLMUsageAccumulator as LLMUsageAccumulator,
)
from app.core.ai_types import (
    LLMUsageEntry as LLMUsageEntry,
)
from app.core.ai_types import (
    ModelPricing as ModelPricing,
)
from app.core.ai_types import (
    RecordedLLMUsage as RecordedLLMUsage,
)
from app.core.ai_types import (
    calculate_cost as calculate_cost,
)
from app.core.ai_types import (
    consume_last_llm_usage as consume_last_llm_usage,
)
from app.core.ai_types import (
    consume_reserved_daily_tokens as consume_reserved_daily_tokens,
)
from app.core.ai_types import (
    daily_token_budget_key,
    get_ai_usage_context,
    start_llm_usage_scope,
    summarize_usage_cost_and_billable,
)
from app.core.ai_types import (
    get_model_pricing as get_model_pricing,
)
from app.core.ai_types import (
    infer_provider_from_model as _infer_provider_from_model,
)
from app.core.ai_types import (
    peek_last_llm_usage as peek_last_llm_usage,
)
from app.core.ai_types import (
    record_last_llm_usage as record_last_llm_usage,
)
from app.core.ai_types import (
    sanitize_error_message as sanitize_error_message,
)
from app.core.database import (
    async_session_factory,
    get_worker_session_factory,
    is_running_in_worker_loop,
)
from app.core.interfaces import TokenBudgetProtocol
from app.repositories.ai_usage_repo import (
    VALID_REQUEST_STATUSES,
    AIUsageLog,
    AIUsageRepository,
    get_ai_usage_repo,
)

logger = logging.getLogger("edusense.providers.usage_logger")

_FREE_PROVIDERS = frozenset({"ollama", "local_ollama", "degraded", "notebooklm"})
_BUDGET_TTL_SECONDS = 86400 * 2


class _RedisDailyTokenCounter:
    """Lightweight Redis daily token counter avoiding upward imports into app.services."""

    def __init__(self, redis_client: Redis | None = None) -> None:
        self._redis = redis_client

    @staticmethod
    def _daily_budget_key(user_id: uuid.UUID) -> str:
        return daily_token_budget_key(user_id)

    async def record_daily_tokens(self, *, user_id: uuid.UUID, tokens: int) -> int:
        amount = max(0, int(tokens))
        if self._redis is None or amount <= 0:
            return 0
        key = self._daily_budget_key(user_id)
        try:
            updated = int(await self._redis.incrby(key, amount))
            await self._redis.expire(key, _BUDGET_TTL_SECONDS)
            return updated
        except RedisError:
            logger.warning("Failed to record daily token usage in Redis for user %s", user_id)
            return 0

    async def reconcile_actual_tokens(
        self,
        *,
        user_id: uuid.UUID,
        estimated_tokens: int,
        actual_tokens: int,
    ) -> None:
        if self._redis is None:
            return
        delta = int(actual_tokens) - int(estimated_tokens)
        if delta == 0:
            return
        key = self._daily_budget_key(user_id)
        try:
            updated = await self._redis.incrby(key, delta)
            if updated < 0:
                await self._redis.set(key, 0, ex=_BUDGET_TTL_SECONDS)
            else:
                await self._redis.expire(key, _BUDGET_TTL_SECONDS)
        except RedisError:
            logger.warning("Failed to reconcile actual token delta for user %s", user_id)


class AIUsageLogger:
    """Centralized telemetry logger for AI token consumption and usage costs (Invariant 4 & 7)."""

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
        prompt_cache_hit_tokens: int = 0,
        prompt_cache_miss_tokens: int | None = None,
    ) -> float:
        return calculate_cost(
            model_name,
            prompt_tokens,
            completion_tokens,
            provider=provider,
            prompt_cache_hit_tokens=prompt_cache_hit_tokens,
            prompt_cache_miss_tokens=prompt_cache_miss_tokens,
        )

    async def log_ai_call(
        self,
        user_id: uuid.UUID,
        feature: str,
        model_name: str,
        prompt_tokens: int | None = None,
        completion_tokens: int | None = None,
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
        deduct_daily_tokens: bool | None = None,
    ) -> AIUsageLog | None:
        """Record an AI invocation using real provider token counts and resolved model pricing."""
        captured = consume_last_llm_usage()

        target_repo = repository or self._repository
        if target_repo is None:
            logger.warning(
                "AIUsageLogger: No repository provided or configured; skipping persistent logging."
            )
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
            or _infer_provider_from_model(effective_model_name, provider)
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

        computed_cost, billable_tokens = summarize_usage_cost_and_billable(
            captured,
            fallback_model=effective_model_name,
            fallback_provider=effective_provider_used,
            fallback_prompt_tokens=safe_prompt_tokens,
            fallback_completion_tokens=safe_completion_tokens,
            fallback_total_tokens=safe_total_tokens,
        )
        cost_value = computed_cost if estimated_cost is None else max(0.0, float(estimated_cost))

        safe_latency = max(0, latency_ms) if latency_ms is not None else None
        sanitized_error = sanitize_error_message(error_message)

        feature_key = (feature or "").strip().lower()
        should_deduct_daily = (
            deduct_daily_tokens
            if deduct_daily_tokens is not None
            else (feature_key not in NON_DAILY_BUDGET_FEATURES)
        )
        budget_svc = token_budget_service or self._token_budget_service
        if budget_svc is not None and should_deduct_daily:
            reserved_est = consume_reserved_daily_tokens(user_id)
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
            "latency_ms": safe_latency,
            "request_status": normalized_status,
            "error_message": sanitized_error,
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
            logger.exception(
                "Graceful degradation: Failed to persist AI usage log for user %s",
                user_id,
            )
            return None


async def auto_persist_adapter_usage(
    *,
    model_name: str,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    total_tokens: int | None = None,
    latency_ms: int | None = None,
    request_status: str = "success",
    error_message: str | None = None,
    provider_used: str | None = None,
    fallback_reason: str | None = None,
    confidence_score: float | None = None,
    confidence_level: str | None = None,
) -> AIUsageLog | None:
    """Persist AI usage directly from the shared Adapter when AIUsageContext is bound.

    Ensures 100% of AI Service and Background Worker provider calls are logged through
    the shared `UsageLogger` component inside `Providers` (Architecture Design §4.3.1/§4.3.3).
    """
    ctx = get_ai_usage_context()
    if ctx is None or not ctx.auto_persist:
        return None
    try:
        redis_client = get_redis_client()
        session_factory = (
            get_worker_session_factory() if is_running_in_worker_loop() else async_session_factory
        )
        async with session_factory() as session:
            usage_logger = AIUsageLogger(
                repository=AIUsageRepository(session),
                token_budget_service=_RedisDailyTokenCounter(redis_client=redis_client),
            )
            row = await usage_logger.log_ai_call(
                user_id=ctx.user_id,
                feature=ctx.feature,
                model_name=model_name,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                latency_ms=latency_ms,
                request_status=request_status,
                error_message=error_message,
                conversation_id=ctx.conversation_id,
                message_id=ctx.message_id,
                provider_used=provider_used,
                fallback_reason=fallback_reason,
                confidence_score=confidence_score,
                confidence_level=confidence_level,
            )
            await session.commit()
            return row
    except Exception:
        logger.debug("Adapter-level automatic usage logging skipped due to DB/context error.")
        return None


def get_ai_usage_logger(
    repo: Annotated[AIUsageRepository, Depends(get_ai_usage_repo)],
    redis_client: Annotated[Redis | None, Depends(get_redis_client)] = None,
) -> AIUsageLogger:
    """FastAPI dependency provider for AIUsageLogger with injected repository and Redis counter."""
    return AIUsageLogger(
        repository=repo,
        token_budget_service=_RedisDailyTokenCounter(redis_client=redis_client),
    )


__all__ = [
    "AIUsageLogger",
    "DEFAULT_MODEL_PRICING",
    "MODEL_PRICING_TABLE",
    "ModelPricing",
    "RecordedLLMUsage",
    "ZERO_PRICING",
    "auto_persist_adapter_usage",
    "calculate_cost",
    "consume_last_llm_usage",
    "consume_reserved_daily_tokens",
    "get_ai_usage_logger",
    "get_model_pricing",
    "peek_last_llm_usage",
    "record_last_llm_usage",
    "sanitize_error_message",
    "start_llm_usage_scope",
]
