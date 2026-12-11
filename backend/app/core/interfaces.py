"""Dependency Inversion Principle (DIP) Protocol interfaces for core Repositories and Services.

Defines structural contracts (`typing.Protocol`) so high-level services and workers
depend on abstractions rather than concrete SQLAlchemy or external client implementations.
"""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any, Literal, Protocol, TypeVar, runtime_checkable

from pydantic import BaseModel

from app.core.ai_types import (
    ChatMessage,
    GeminiResponse,
    JevGradingResult,
    RetrievedChunk,
    RubricSpec,
)

ModelT = TypeVar("ModelT", bound=BaseModel)


@runtime_checkable
class LLMAdapterProtocol(Protocol):
    """Structural contract for local (Providers) or remote (AI Client) LLM adapters."""

    model: str

    async def agenerate_text(
        self,
        prompt: str,
        system_instruction: str | None = None,
        temperature: float = 0.7,
        max_output_tokens: int | None = None,
        *,
        route_to_ollama: bool = False,
        fallback_reason: str = "none",
    ) -> GeminiResponse: ...

    async def agenerate_structured(
        self,
        prompt: str,
        response_schema: type[ModelT],
        system_instruction: str | None = None,
        temperature: float = 0.2,
        *,
        route_to_ollama: bool = False,
        fallback_reason: str = "none",
    ) -> ModelT: ...

    async def agenerate_chat(
        self,
        messages: list[ChatMessage],
        system_instruction: str | None = None,
        temperature: float = 0.7,
        *,
        route_to_ollama: bool = False,
        fallback_reason: str = "none",
    ) -> GeminiResponse: ...

    async def aextract_text_from_image(
        self,
        image_bytes: bytes,
        mime_type: str = "image/png",
        prompt: str | None = None,
    ) -> str: ...


@runtime_checkable
class EmbeddingAdapterProtocol(Protocol):
    """Structural contract for local (Providers) or remote (AI Client) embedding adapters."""

    model: str
    dimension: int

    async def aembed_batch(
        self,
        texts: list[str],
        *,
        input_type: Literal["query", "passage"] = "passage",
    ) -> list[list[float]]: ...

    async def aembed_text(
        self,
        text: str,
        *,
        input_type: Literal["query", "passage"] = "passage",
    ) -> list[float]: ...

    async def aembed_query(self, query: str) -> list[float]: ...
    async def aembed_passages(self, passages: list[str]) -> list[list[float]]: ...
    async def acompute_similarity(self, text_a: str, text_b: str) -> float: ...


@runtime_checkable
class JevAdapterProtocol(Protocol):
    """Structural contract for local (Providers) or remote (AI Client) Jev adapters."""

    def is_configured(self) -> bool: ...

    async def filter_relevant_chunks(
        self,
        question: str,
        reference_answer: str,
        chunks: list[RetrievedChunk],
    ) -> list[RetrievedChunk]: ...

    async def grade_rubric(
        self,
        question: str,
        reference_answer: str,
        contexts: list[str],
        student_answer: str,
        criteria: list[RubricSpec],
    ) -> JevGradingResult: ...


@runtime_checkable
class NotebookLMProviderProtocol(Protocol):
    """Structural contract for local (Providers) or remote (AI Client) NotebookLM fallback."""

    def open_circuit(self) -> None: ...
    async def ask(
        self, *, notebook_id: str, query: str, history_context: str = ""
    ) -> Any: ...


@runtime_checkable
class TokenBudgetProtocol(Protocol):
    """Structural contract for daily token counter reconciliation."""

    async def reconcile_actual_tokens(
        self, *, user_id: uuid.UUID, estimated_tokens: int, actual_tokens: int
    ) -> None: ...
    async def record_daily_tokens(self, *, user_id: uuid.UUID, tokens: int) -> int: ...


@runtime_checkable
class UsageLoggerProtocol(Protocol):
    """Structural contract for AI usage telemetry persistence."""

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
        repository: Any = None,
        confidence_score: float | None = None,
        confidence_level: str | None = None,
        confidence_breakdown: dict[str, Any] | None = None,
        provider_used: str | None = None,
        fallback_reason: str | None = None,
        token_budget_service: TokenBudgetProtocol | None = None,
        deduct_daily_tokens: bool | None = None,
    ) -> Any: ...


__all__ = [
    "EmbeddingAdapterProtocol",
    "JevAdapterProtocol",
    "LLMAdapterProtocol",
    "NotebookLMProviderProtocol",
    "TokenBudgetProtocol",
    "UsageLoggerProtocol",
]
