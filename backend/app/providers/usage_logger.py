"""Centralized AI usage logging, real provider token capture, and accurate cost calculation.

Adheres strictly to:
- Invariant 4 & 7: Never log prompts, document content, or user messages in plain form.
  Only record tokens, model, provider, feature, latency, status, confidence, and cost.
- BS-02 accuracy: Captures exact provider token usage via task-local ContextVar, resolves
  effective model/provider BEFORE calculating cost (Local Ollama = $0.00), and normalizes
  total_tokens = prompt_tokens + completion_tokens so valid rows are never dropped.
- Audit #5: Reconciles pre-reserved Redis daily tokens via ContextVar delta (never double-counts).
- Graceful Degradation: Telemetry logging failures never crash student-facing AI requests.
"""

from __future__ import annotations

import contextvars
import inspect
import logging
import re
import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING, Annotated, Any

from fastapi import Depends
from redis.asyncio import Redis

from app.clients.redis_client import get_redis_client
from app.repositories.ai_usage_repo import (
    VALID_REQUEST_STATUSES,
    AIUsageLog,
    AIUsageRepository,
    get_ai_usage_repo,
)

if TYPE_CHECKING:
    from app.services.token_budget_service import TokenBudgetService

logger = logging.getLogger("edusense.providers.usage_logger")

_FREE_PROVIDERS = frozenset({"ollama", "local_ollama", "degraded", "notebooklm"})
_FREE_MODEL_PREFIXES = ("ollama:", "qwen", "llama", "mistral", "gemma", "phi", "local")


# ---------------------------------------------------------------------------
# Task-Local Provider Usage Capture (BS-02)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RecordedLLMUsage:
    """Actual token usage and routing telemetry captured at the LLM provider boundary."""

    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    model_name: str | None = None
    provider_used: str | None = None
    fallback_reason: str | None = None


_LAST_LLM_USAGE: contextvars.ContextVar[RecordedLLMUsage | None] = contextvars.ContextVar(
    "edusense_last_llm_usage", default=None
)


def record_last_llm_usage(
    *,
    prompt_tokens: int,
    completion_tokens: int,
    total_tokens: int | None = None,
    model_name: str | None = None,
    provider_used: str | None = None,
    fallback_reason: str | None = None,
) -> None:
    """Store actual token counts and provider telemetry from the most recent provider call."""
    safe_p = max(0, int(prompt_tokens or 0))
    safe_c = max(0, int(completion_tokens or 0))
    raw_t = int(total_tokens or 0) if total_tokens is not None else (safe_p + safe_c)
    if raw_t > safe_p + safe_c:
        # Absorb reasoning/thinking tokens into completion_tokens so total == prompt + completion
        safe_c += raw_t - (safe_p + safe_c)
    safe_t = safe_p + safe_c
    if safe_t <= 0 and not provider_used and not fallback_reason:
        return
    _LAST_LLM_USAGE.set(
        RecordedLLMUsage(
            prompt_tokens=safe_p,
            completion_tokens=safe_c,
            total_tokens=safe_t,
            model_name=model_name,
            provider_used=provider_used,
            fallback_reason=fallback_reason,
        )
    )


def peek_last_llm_usage() -> RecordedLLMUsage | None:
    """Read the task-local provider telemetry without clearing it."""
    return _LAST_LLM_USAGE.get()


def consume_last_llm_usage() -> RecordedLLMUsage | None:
    """Read and clear the task-local provider token usage so it is never double-counted."""
    usage = _LAST_LLM_USAGE.get()
    if usage is not None:
        _LAST_LLM_USAGE.set(None)
    return usage


# ---------------------------------------------------------------------------
# Pricing Definitions & Cost Calculator
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ModelPricing:
    """Pricing configuration for an AI model in USD per 1,000,000 tokens."""

    input_cost_per_million: float
    output_cost_per_million: float


MODEL_PRICING_TABLE: dict[str, ModelPricing] = {
    # DeepSeek models (USD per 1M tokens)
    "deepseek-chat": ModelPricing(input_cost_per_million=0.27, output_cost_per_million=1.10),
    "deepseek-reasoner": ModelPricing(input_cost_per_million=0.55, output_cost_per_million=2.19),
    # Gemini 3.x Flash models
    "gemini-3.8-flash": ModelPricing(input_cost_per_million=0.75, output_cost_per_million=3.75),
    "gemini-3.6-flash": ModelPricing(input_cost_per_million=1.50, output_cost_per_million=7.50),
    "gemini-3.5-flash-lite": ModelPricing(input_cost_per_million=0.05, output_cost_per_million=0.20),
    "gemini-3.1-flash-lite": ModelPricing(input_cost_per_million=0.05, output_cost_per_million=0.20),
    # Gemini 2.5 / 2.0 / 1.5 Flash models
    "gemini-2.5-flash": ModelPricing(input_cost_per_million=0.075, output_cost_per_million=0.30),
    "gemini-2.0-flash": ModelPricing(input_cost_per_million=0.075, output_cost_per_million=0.30),
    "gemini-1.5-flash": ModelPricing(input_cost_per_million=0.075, output_cost_per_million=0.30),
    "gemini-1.5-flash-8b": ModelPricing(
        input_cost_per_million=0.0375, output_cost_per_million=0.15
    ),
    # Gemini Pro models
    "gemini-2.5-pro": ModelPricing(input_cost_per_million=1.25, output_cost_per_million=5.00),
    "gemini-1.5-pro": ModelPricing(input_cost_per_million=1.25, output_cost_per_million=5.00),
    # Embedding models
    "gemini-embedding-2": ModelPricing(input_cost_per_million=0.02, output_cost_per_million=0.0),
    "text-embedding-004": ModelPricing(input_cost_per_million=0.02, output_cost_per_million=0.0),
    "gemini-embedding-exp-03-07": ModelPricing(
        input_cost_per_million=0.02, output_cost_per_million=0.0
    ),
    # Free local models
    "intfloat/multilingual-e5-small": ModelPricing(input_cost_per_million=0.0, output_cost_per_million=0.0),
    "baai/bge-m3": ModelPricing(input_cost_per_million=0.0, output_cost_per_million=0.0),
}

DEFAULT_MODEL_PRICING = ModelPricing(input_cost_per_million=0.075, output_cost_per_million=0.30)
ZERO_PRICING = ModelPricing(input_cost_per_million=0.0, output_cost_per_million=0.0)


def get_model_pricing(model_name: str, *, provider: str | None = None) -> ModelPricing:
    """Resolve pricing configuration for a given model/provider (Local Ollama = $0.00)."""
    norm_provider = (provider or "").strip().lower()
    if norm_provider in _FREE_PROVIDERS:
        return ZERO_PRICING

    normalized = (model_name or "").strip().lower().removeprefix("models/")
    if not normalized or normalized.startswith(_FREE_MODEL_PREFIXES) or "ollama" in normalized:
        return ZERO_PRICING

    if normalized in MODEL_PRICING_TABLE:
        return MODEL_PRICING_TABLE[normalized]

    if "deepseek" in normalized:
        if "reasoner" in normalized:
            return MODEL_PRICING_TABLE["deepseek-reasoner"]
        return MODEL_PRICING_TABLE["deepseek-chat"]

    if "embed" in normalized:
        return ModelPricing(input_cost_per_million=0.02, output_cost_per_million=0.0)

    if "pro" in normalized:
        return ModelPricing(input_cost_per_million=1.25, output_cost_per_million=5.00)

    if "8b" in normalized:
        return ModelPricing(input_cost_per_million=0.0375, output_cost_per_million=0.15)

    if "flash" in normalized:
        return ModelPricing(input_cost_per_million=0.075, output_cost_per_million=0.30)

    return DEFAULT_MODEL_PRICING


def calculate_cost(
    model_name: str,
    prompt_tokens: int,
    completion_tokens: int = 0,
    *,
    provider: str | None = None,
) -> float:
    """Calculate estimated cost in USD for token consumption."""
    prompt_cnt = max(0, int(prompt_tokens))
    comp_cnt = max(0, int(completion_tokens))
    pricing = get_model_pricing(model_name, provider=provider)
    prompt_cost = (prompt_cnt / 1_000_000.0) * pricing.input_cost_per_million
    completion_cost = (comp_cnt / 1_000_000.0) * pricing.output_cost_per_million
    return round(prompt_cost + completion_cost, 6)


# ---------------------------------------------------------------------------
# Error Sanitizer (Invariant 4 & 7)
# ---------------------------------------------------------------------------

_COOKIE_NAMES = (
    r"__Secure-3PSIDTS|__Secure-1PSIDTS|__Secure-3PSIDCC|__Secure-1PSIDCC|"
    r"__Secure-3PAPISID|__Secure-1PAPISID|__Secure-3PSID|__Secure-1PSID|"
    r"SAPISID|APISID|HSID|SSID|SIDCC|OSID|SID|NID|LSID"
)

_CREDENTIAL_PATTERNS = [
    (re.compile(r"(?i)(?:set-)?cookie\s*[:=]\s*[^\r\n]+"), "Cookie: [REDACTED]"),
    (
        re.compile(
            rf"(?<![A-Za-z0-9_])(?:{_COOKIE_NAMES})\s*=\s*['\"]?[^\s;,'\"\]\}}]+['\"]?"
        ),
        "[REDACTED_COOKIE]",
    ),
    (
        re.compile(rf"['\"](?:{_COOKIE_NAMES})['\"]\s*:\s*['\"][^'\"]+['\"]"),
        '"[REDACTED_COOKIE]": "[REDACTED]"',
    ),
    (re.compile(r"gAAAAA[A-Za-z0-9_\-=]{20,}"), "[REDACTED_ENCRYPTED_SESSION]"),
    (re.compile(r"(?i)api[_-]?key['\":\s=]+([a-zA-Z0-9_\-]{8,})"), "api_key=[REDACTED]"),
    (re.compile(r"(?i)bearer\s+([a-zA-Z0-9_\-\.]{15,})"), "Bearer [REDACTED]"),
    (re.compile(r"(?i)AIza[0-9A-Za-z\-_]{35}"), "[REDACTED_GEMINI_KEY]"),
    (re.compile(r"(?i)password['\":\s=]+([^\s,;]+)"), "password=[REDACTED]"),
]


def sanitize_error_message(message: str | None, max_length: int = 500) -> str | None:
    """Sanitize error messages to prevent leaking secrets, credentials, or prompts."""
    if message is None:
        return None
    sanitized = message.strip()
    if not sanitized:
        return None
    for pattern, replacement in _CREDENTIAL_PATTERNS:
        sanitized = pattern.sub(replacement, sanitized)
    if len(sanitized) > max_length:
        sanitized = sanitized[:max_length] + "..."
    return sanitized


def _infer_provider_from_model(model_name: str, fallback_provider: str) -> str:
    norm = (model_name or "").strip().lower()
    if norm.startswith(_FREE_MODEL_PREFIXES) or "ollama" in norm:
        return "ollama"
    if "deepseek" in norm:
        return "deepseek"
    if "gemini" in norm:
        return "google"
    return (fallback_provider or "google").strip().lower()


# ---------------------------------------------------------------------------
# AI Usage Logger
# ---------------------------------------------------------------------------


class AIUsageLogger:
    """Centralized telemetry logger for AI token consumption and usage costs (Invariant 4 & 7)."""

    def __init__(
        self,
        repository: AIUsageRepository | None = None,
        token_budget_service: TokenBudgetService | None = None,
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
        token_budget_service: TokenBudgetService | None = None,
    ) -> AIUsageLog | None:
        """Record an AI invocation using real provider token counts and resolved model pricing."""
        # Always consume captured provider telemetry so it never leaks to the next request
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

        # 1. Prioritize actual provider-reported token counts over caller `.split()` or `0` estimates (BS-02)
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

        # 2. Resolve effective model & provider BEFORE calculating cost (fixes Ollama/DeepSeek billing)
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

        # 3. Calculate cost with the resolved effective model & provider
        if estimated_cost is None:
            cost_value = self.calculate_cost(
                effective_model_name,
                safe_prompt_tokens,
                safe_completion_tokens,
                provider=effective_provider_used,
            )
        else:
            cost_value = max(0.0, float(estimated_cost))

        safe_latency = max(0, latency_ms) if latency_ms is not None else None
        sanitized_error = sanitize_error_message(error_message)

        # 4. Sync Redis daily token counter without double-counting (Audit #5)
        budget_svc = token_budget_service or self._token_budget_service
        if budget_svc is not None:
            from app.services.token_budget_service import consume_reserved_daily_tokens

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
            "latency_ms": safe_latency,
            "request_status": normalized_status,
            "error_message": sanitized_error,
            "conversation_id": conversation_id,
            "message_id": message_id,
            "estimated_cost": Decimal(str(cost_value)),
            "provider": effective_provider,
        }

        # Pass new telemetry kwargs only if target_repo.create_log supports them (preserves mock tests)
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


def get_ai_usage_logger(
    repo: Annotated[AIUsageRepository, Depends(get_ai_usage_repo)],
    redis_client: Annotated[Redis | None, Depends(get_redis_client)] = None,
) -> AIUsageLogger:
    """FastAPI dependency provider for AIUsageLogger with injected repository and budget service."""
    from app.services.token_budget_service import TokenBudgetService

    return AIUsageLogger(
        repository=repo,
        token_budget_service=TokenBudgetService(redis_client=redis_client),
    )


__all__ = [
    "AIUsageLogger",
    "ModelPricing",
    "RecordedLLMUsage",
    "calculate_cost",
    "consume_last_llm_usage",
    "get_ai_usage_logger",
    "get_model_pricing",
    "peek_last_llm_usage",
    "record_last_llm_usage",
    "sanitize_error_message",
]
