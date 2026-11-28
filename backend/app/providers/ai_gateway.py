"""Unified 3-Tier AI Gateway & Routing Context for EduSense (YC 12 & YC 13).

Enforces EduSense Invariant 4 (Single AI Gateway in `app/providers/`):
  Tier 1: Primary Cloud Provider (DeepSeek or Gemini, 15–20s timeout, CircuitBreaker 3 fails / 180s)
     │ (network / timeout / HTTP 429, 5xx / Circuit OPEN)
     ▼
  Tier 2: Secondary Cloud Provider (Gemini or DeepSeek, 15–20s timeout, CircuitBreaker 3 fails / 180s)
     │ (both Clouds unavailable OR YC 3 daily Token Budget exceeded)
     ▼
  Tier 3: Local Ollama (`OLLAMA_BASE_URL`, `OLLAMA_MODEL`, 60–90s timeout, Semaphore 1–2, prompt compaction)
     │ (Ollama stopped / timeout / overloaded / Circuit OPEN)
     ▼
  Tier 4: Graceful Degradation (`AllAIProvidersUnavailableError` -> HTTP 200/202, NEVER HTTP 500)
"""

from __future__ import annotations

import contextvars
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Literal, TypeVar

from pydantic import BaseModel

from app.providers.circuit_breaker import CircuitBreaker, CircuitState
from app.providers.deepseek_adapter import DeepSeekAdapter
from app.providers.gemini_adapter import (
    AllAIProvidersUnavailableError,
    ChatMessage,
    GeminiAdapter,
    GeminiResponse,
    get_gemini_adapter,
)
from app.providers.ollama_adapter import OllamaAdapter

ModelT = TypeVar("ModelT", bound=BaseModel)
FallbackReason = Literal["none", "cloud_outage", "budget_exceeded"]


@dataclass(frozen=True)
class AIRoutingContext:
    """Task-local routing overrides (e.g. YC 3 daily token budget exceeded -> Ollama)."""

    route_to_ollama: bool = False
    fallback_reason: FallbackReason = "none"


_AI_ROUTING_CTX: contextvars.ContextVar[AIRoutingContext | None] = contextvars.ContextVar(
    "edusense_ai_routing_ctx",
    default=None,
)


def get_current_routing_context() -> AIRoutingContext:
    """Return the active task-local AI routing context."""
    return _AI_ROUTING_CTX.get() or AIRoutingContext()


@contextmanager
def ai_routing_scope(
    *,
    route_to_ollama: bool = False,
    fallback_reason: FallbackReason = "none",
) -> Iterator[AIRoutingContext]:
    """Temporarily override AI Gateway routing within the current async/sync scope."""
    ctx = AIRoutingContext(
        route_to_ollama=route_to_ollama,
        fallback_reason=fallback_reason,
    )
    token = _AI_ROUTING_CTX.set(ctx)
    try:
        yield ctx
    finally:
        _AI_ROUTING_CTX.reset(token)


class AIGateway:
    """Unified 3-tier AI Gateway facade exposing explicit multi-provider orchestration and health."""

    def __init__(
        self,
        *,
        adapter: GeminiAdapter | None = None,
        deepseek_adapter: DeepSeekAdapter | None = None,
        ollama_adapter: OllamaAdapter | None = None,
        gemini_circuit_breaker: CircuitBreaker | None = None,
        deepseek_circuit_breaker: CircuitBreaker | None = None,
        ollama_circuit_breaker: CircuitBreaker | None = None,
    ) -> None:
        if adapter is not None:
            self._adapter = adapter
            if deepseek_adapter is not None:
                self._adapter._deepseek_adapter = deepseek_adapter
            if ollama_adapter is not None:
                self._adapter._ollama_adapter = ollama_adapter
            if deepseek_circuit_breaker is not None:
                self._adapter._deepseek_circuit_breaker = deepseek_circuit_breaker
            if ollama_circuit_breaker is not None:
                self._adapter._ollama_circuit_breaker = ollama_circuit_breaker
        else:
            self._adapter = GeminiAdapter(
                circuit_breaker=gemini_circuit_breaker,
                deepseek_adapter=deepseek_adapter,
                ollama_adapter=ollama_adapter,
                deepseek_circuit_breaker=deepseek_circuit_breaker,
                ollama_circuit_breaker=ollama_circuit_breaker,
            )

    @property
    def adapter(self) -> GeminiAdapter:
        """Return underlying unified GeminiAdapter orchestrating all 3 tiers."""
        return self._adapter

    @property
    def model(self) -> str:
        """Return active primary model identifier."""
        return self._adapter.model

    def get_circuit_breaker_states(self) -> dict[str, dict[str, Any]]:
        """Inspect current CircuitBreaker states across DeepSeek, Gemini, and Ollama."""
        breakers = {
            "deepseek": self._adapter.deepseek_circuit_breaker,
            "gemini": self._adapter.circuit_breaker,
            "ollama": self._adapter.ollama_circuit_breaker,
        }
        return {
            name: {
                "state": cb.state.value if isinstance(cb.state, CircuitState) else str(cb.state),
                "failure_count": cb.failure_count,
                "failure_threshold": cb.failure_threshold,
                "recovery_timeout_seconds": cb.recovery_timeout,
            }
            for name, cb in breakers.items()
        }

    async def agenerate_text(
        self,
        prompt: str,
        system_instruction: str | None = None,
        temperature: float = 0.7,
        max_output_tokens: int | None = None,
        *,
        route_to_ollama: bool = False,
        fallback_reason: FallbackReason = "none",
    ) -> GeminiResponse:
        if route_to_ollama:
            with ai_routing_scope(
                route_to_ollama=True,
                fallback_reason=fallback_reason if fallback_reason != "none" else "budget_exceeded",
            ):
                return await self._adapter.agenerate_text(
                    prompt=prompt,
                    system_instruction=system_instruction,
                    temperature=temperature,
                    max_output_tokens=max_output_tokens,
                )
        return await self._adapter.agenerate_text(
            prompt=prompt,
            system_instruction=system_instruction,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
        )

    def generate_text(
        self,
        prompt: str,
        system_instruction: str | None = None,
        temperature: float = 0.7,
        max_output_tokens: int | None = None,
        *,
        route_to_ollama: bool = False,
        fallback_reason: FallbackReason = "none",
    ) -> GeminiResponse:
        if route_to_ollama:
            with ai_routing_scope(
                route_to_ollama=True,
                fallback_reason=fallback_reason if fallback_reason != "none" else "budget_exceeded",
            ):
                return self._adapter.generate_text(
                    prompt=prompt,
                    system_instruction=system_instruction,
                    temperature=temperature,
                    max_output_tokens=max_output_tokens,
                )
        return self._adapter.generate_text(
            prompt=prompt,
            system_instruction=system_instruction,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
        )

    async def agenerate_chat(
        self,
        messages: list[ChatMessage],
        system_instruction: str | None = None,
        temperature: float = 0.7,
        *,
        route_to_ollama: bool = False,
        fallback_reason: FallbackReason = "none",
    ) -> GeminiResponse:
        if route_to_ollama:
            with ai_routing_scope(
                route_to_ollama=True,
                fallback_reason=fallback_reason if fallback_reason != "none" else "budget_exceeded",
            ):
                return await self._adapter.agenerate_chat(
                    messages=messages,
                    system_instruction=system_instruction,
                    temperature=temperature,
                )
        return await self._adapter.agenerate_chat(
            messages=messages,
            system_instruction=system_instruction,
            temperature=temperature,
        )

    def generate_chat(
        self,
        messages: list[ChatMessage],
        system_instruction: str | None = None,
        temperature: float = 0.7,
        *,
        route_to_ollama: bool = False,
        fallback_reason: FallbackReason = "none",
    ) -> GeminiResponse:
        if route_to_ollama:
            with ai_routing_scope(
                route_to_ollama=True,
                fallback_reason=fallback_reason if fallback_reason != "none" else "budget_exceeded",
            ):
                return self._adapter.generate_chat(
                    messages=messages,
                    system_instruction=system_instruction,
                    temperature=temperature,
                )
        return self._adapter.generate_chat(
            messages=messages,
            system_instruction=system_instruction,
            temperature=temperature,
        )

    async def agenerate_structured(
        self,
        prompt: str,
        response_schema: type[ModelT],
        system_instruction: str | None = None,
        temperature: float = 0.2,
        *,
        route_to_ollama: bool = False,
        fallback_reason: FallbackReason = "none",
    ) -> ModelT:
        if route_to_ollama:
            with ai_routing_scope(
                route_to_ollama=True,
                fallback_reason=fallback_reason if fallback_reason != "none" else "budget_exceeded",
            ):
                return await self._adapter.agenerate_structured(
                    prompt=prompt,
                    response_schema=response_schema,
                    system_instruction=system_instruction,
                    temperature=temperature,
                )
        return await self._adapter.agenerate_structured(
            prompt=prompt,
            response_schema=response_schema,
            system_instruction=system_instruction,
            temperature=temperature,
        )

    def generate_structured(
        self,
        prompt: str,
        response_schema: type[ModelT],
        system_instruction: str | None = None,
        temperature: float = 0.2,
        *,
        route_to_ollama: bool = False,
        fallback_reason: FallbackReason = "none",
    ) -> ModelT:
        if route_to_ollama:
            with ai_routing_scope(
                route_to_ollama=True,
                fallback_reason=fallback_reason if fallback_reason != "none" else "budget_exceeded",
            ):
                return self._adapter.generate_structured(
                    prompt=prompt,
                    response_schema=response_schema,
                    system_instruction=system_instruction,
                    temperature=temperature,
                )
        return self._adapter.generate_structured(
            prompt=prompt,
            response_schema=response_schema,
            system_instruction=system_instruction,
            temperature=temperature,
        )


@lru_cache
def get_ai_gateway() -> AIGateway:
    """Return cached AIGateway singleton wrapping the central GeminiAdapter."""
    return AIGateway(adapter=get_gemini_adapter())


__all__ = [
    "AIGateway",
    "AIRoutingContext",
    "AllAIProvidersUnavailableError",
    "FallbackReason",
    "ai_routing_scope",
    "get_ai_gateway",
    "get_current_routing_context",
]
