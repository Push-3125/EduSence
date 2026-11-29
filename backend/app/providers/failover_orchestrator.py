"""3-Tier AI Failover Orchestrator (DeepSeek <-> Gemini -> Local Ollama -> Tier 4 HTTP 202).

Keeps failover orchestration decoupled from `GeminiAdapter` (minimal diff on `origin/main`):
- Tier 1: Primary Cloud (DeepSeek or Gemini per `LLM_PRIMARY_PROVIDER`)
- Tier 2: Secondary Cloud (the other cloud provider, if configured)
- Tier 3: Local Ollama (`OLLAMA_MODEL`, $0.00 cost) on cloud outage OR `route_to_ollama=True`
- Tier 4: Raises `AllAIProvidersUnavailableError` (handled as HTTP 202 degraded response)
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import TypeVar

from app.core.errors import AllAIProvidersUnavailableError
from app.providers.circuit_breaker import CircuitBreaker, CircuitBreakerOpenError
from app.providers.usage_logger import sanitize_error_message

logger = logging.getLogger("edusense.providers.failover")

T = TypeVar("T")


def _classify_fallback_reason(exc: Exception | None, default: str = "cloud_outage") -> str:
    if exc is None:
        return default
    name = type(exc).__name__.lower()
    msg = str(exc).lower()
    if "ratelimit" in name or "429" in msg or "quota" in msg:
        return "rate_limit"
    if "timeout" in name or "timed out" in msg:
        return "timeout"
    if "circuitopen" in name:
        return "circuit_open"
    return default


class FailoverOrchestrator:
    """Executes AI provider callables across Cloud Tier 1 -> Cloud Tier 2 -> Local Ollama -> Tier 4."""

    def __init__(
        self,
        *,
        deepseek_cb: CircuitBreaker,
        gemini_cb: CircuitBreaker | None,
        ollama_cb: CircuitBreaker,
    ) -> None:
        self._deepseek_cb = deepseek_cb
        self._gemini_cb = gemini_cb
        self._ollama_cb = ollama_cb

    async def aexecute(
        self,
        *,
        primary_provider: str,
        deepseek_call: Callable[[], Awaitable[T]] | None,
        gemini_call: Callable[[], Awaitable[T]] | None,
        ollama_call: Callable[[str], Awaitable[T]] | None,
        route_to_ollama: bool = False,
        fallback_reason: str = "none",
    ) -> T:
        """Execute an async LLM call across configured failover tiers."""
        if route_to_ollama:
            reason = fallback_reason if fallback_reason != "none" else "budget_exceeded"
            if ollama_call is not None:
                try:
                    return await self._ollama_cb.acall(lambda: ollama_call(reason))
                except (CircuitBreakerOpenError, Exception) as exc:
                    logger.warning(
                        "Direct Ollama route (%s) failed: %s",
                        reason,
                        sanitize_error_message(str(exc)),
                    )
            raise AllAIProvidersUnavailableError(
                "Daily token budget exceeded and Local Ollama is unavailable.",
                fallback_reason=reason,
            )

        cloud_chain: list[tuple[str, CircuitBreaker | None, Callable[[], Awaitable[T]]]] = []
        if primary_provider == "deepseek":
            if deepseek_call is not None:
                cloud_chain.append(("deepseek", self._deepseek_cb, deepseek_call))
            if gemini_call is not None:
                cloud_chain.append(("gemini", self._gemini_cb, gemini_call))
        else:
            if gemini_call is not None:
                cloud_chain.append(("gemini", self._gemini_cb, gemini_call))
            if deepseek_call is not None:
                cloud_chain.append(("deepseek", self._deepseek_cb, deepseek_call))

        last_cloud_exc: Exception | None = None
        for idx, (tier_name, cb, fn) in enumerate(cloud_chain):
            try:
                return await (cb.acall(fn) if cb is not None else fn())
            except Exception as exc:
                last_cloud_exc = exc
                logger.warning(
                    "AI Cloud Tier %d (%s) failed (%s); trying next tier.",
                    idx + 1,
                    tier_name,
                    sanitize_error_message(str(exc)),
                )

        # Tier 3: Local Ollama fallback
        resolved_reason = _classify_fallback_reason(last_cloud_exc)
        if ollama_call is not None:
            try:
                logger.warning(
                    "All cloud AI tiers failed (%s); falling back to Tier 3 Local Ollama.",
                    resolved_reason,
                )
                return await self._ollama_cb.acall(lambda: ollama_call(resolved_reason))
            except Exception as ollama_exc:
                logger.error(
                    "Tier 3 Local Ollama fallback failed: %s",
                    sanitize_error_message(str(ollama_exc)),
                )

        raise AllAIProvidersUnavailableError(
            "All configured AI tiers (Cloud + Local Ollama) failed.",
            fallback_reason=resolved_reason,
        ) from last_cloud_exc

    def execute_sync(
        self,
        *,
        primary_provider: str,
        deepseek_call: Callable[[], T] | None,
        gemini_call: Callable[[], T] | None,
        ollama_call: Callable[[str], T] | None,
        route_to_ollama: bool = False,
        fallback_reason: str = "none",
    ) -> T:
        """Execute a synchronous LLM call across configured failover tiers."""
        if route_to_ollama:
            reason = fallback_reason if fallback_reason != "none" else "budget_exceeded"
            if ollama_call is not None:
                try:
                    return self._ollama_cb.call(lambda: ollama_call(reason))
                except Exception as exc:
                    logger.warning(
                        "Direct sync Ollama route (%s) failed: %s",
                        reason,
                        sanitize_error_message(str(exc)),
                    )
            raise AllAIProvidersUnavailableError(
                "Daily token budget exceeded and Local Ollama is unavailable.",
                fallback_reason=reason,
            )

        cloud_chain: list[tuple[str, CircuitBreaker | None, Callable[[], T]]] = []
        if primary_provider == "deepseek":
            if deepseek_call is not None:
                cloud_chain.append(("deepseek", self._deepseek_cb, deepseek_call))
            if gemini_call is not None:
                cloud_chain.append(("gemini", self._gemini_cb, gemini_call))
        else:
            if gemini_call is not None:
                cloud_chain.append(("gemini", self._gemini_cb, gemini_call))
            if deepseek_call is not None:
                cloud_chain.append(("deepseek", self._deepseek_cb, deepseek_call))

        last_cloud_exc: Exception | None = None
        for idx, (tier_name, cb, fn) in enumerate(cloud_chain):
            try:
                return cb.call(fn) if cb is not None else fn()
            except Exception as exc:
                last_cloud_exc = exc
                logger.warning(
                    "Sync AI Cloud Tier %d (%s) failed (%s); trying next tier.",
                    idx + 1,
                    tier_name,
                    sanitize_error_message(str(exc)),
                )

        resolved_reason = _classify_fallback_reason(last_cloud_exc)
        if ollama_call is not None:
            try:
                logger.warning(
                    "All sync cloud AI tiers failed (%s); falling back to Tier 3 Local Ollama.",
                    resolved_reason,
                )
                return self._ollama_cb.call(lambda: ollama_call(resolved_reason))
            except Exception as ollama_exc:
                logger.error(
                    "Tier 3 sync Local Ollama fallback failed: %s",
                    sanitize_error_message(str(ollama_exc)),
                )

        raise AllAIProvidersUnavailableError(
            "All configured AI tiers (Cloud + Local Ollama) failed.",
            fallback_reason=resolved_reason,
        ) from last_cloud_exc


__all__ = ["FailoverOrchestrator"]
