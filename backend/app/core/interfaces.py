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
class DocumentRepositoryProtocol(Protocol):
    """Contract for tenant-scoped document persistence and atomic ingestion claiming."""

    async def get_by_id_and_user(
        self, document_id: uuid.UUID, user_id: uuid.UUID
    ) -> Any | None: ...

    async def claim_for_processing(
        self, document_id: uuid.UUID, user_id: uuid.UUID
    ) -> Any | None: ...

    async def update_processing_status(
        self,
        document_id: uuid.UUID,
        status: str,
        **kwargs: Any,
    ) -> Any | None: ...


@runtime_checkable
class VectorChunkRepositoryProtocol(Protocol):
    """Contract for vector chunk storage, idempotent UPSERT, and scoped retrieval."""

    async def upsert_chunks(
        self,
        document_id: uuid.UUID,
        chunks_data: list[dict[str, Any]],
    ) -> list[Any]: ...

    async def similarity_search(
        self,
        user_id: uuid.UUID,
        query_embedding: list[float],
        **kwargs: Any,
    ) -> list[tuple[Any, float]]: ...


@runtime_checkable
class JobRepositoryProtocol(Protocol):
    """Contract for PostgreSQL background_jobs persistence."""

    async def create_job(
        self,
        user_id: uuid.UUID,
        job_type: str,
        idempotency_key: str | None = None,
    ) -> Any: ...

    async def update_job_status(
        self,
        job_id: uuid.UUID,
        status: str,
        progress_percent: int = 0,
        result_payload: dict[str, Any] | None = None,
        error_message: str | None = None,
    ) -> Any | None: ...


@runtime_checkable
class AIClientProtocol(Protocol):
    """Contract for communicating with the isolated AI Service over internal REST."""

    async def rag_answer(self, payload: dict[str, Any]) -> dict[str, Any]: ...
    async def generate(self, payload: dict[str, Any]) -> dict[str, Any]: ...
    async def chat_reply(self, payload: dict[str, Any]) -> dict[str, Any]: ...
    async def embed_texts(self, payload: dict[str, Any]) -> dict[str, Any]: ...
    async def summarize(self, payload: dict[str, Any]) -> dict[str, Any]: ...
    async def generate_questions(self, payload: dict[str, Any]) -> dict[str, Any]: ...
    async def generate_study_plan(self, payload: dict[str, Any]) -> dict[str, Any]: ...
    async def grade_answer(self, payload: dict[str, Any]) -> dict[str, Any]: ...
    async def jev_filter(self, payload: dict[str, Any]) -> dict[str, Any]: ...
    async def jev_grade(self, payload: dict[str, Any]) -> dict[str, Any]: ...
    async def notebooklm_ask(self, payload: dict[str, Any]) -> dict[str, Any]: ...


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
        repository: Any = None,
        confidence_score: float | None = None,
        confidence_level: str | None = None,
        confidence_breakdown: dict[str, Any] | None = None,
        provider_used: str | None = None,
        fallback_reason: str | None = None,
        token_budget_service: TokenBudgetProtocol | None = None,
    ) -> Any: ...


@runtime_checkable
class TaskQueueClientProtocol(Protocol):
    """Contract for enqueueing asynchronous Celery worker tasks."""

    def enqueue_document_ingestion(
        self,
        document_id: str,
        user_id: str,
        **kwargs: Any,
    ) -> str: ...

    def enqueue_email(
        self,
        to_email: str,
        subject: str,
        body_text: str,
        **kwargs: Any,
    ) -> str: ...


@runtime_checkable
class PaymentClientProtocol(Protocol):
    """Contract for SePay VietQR generation and webhook credential verification."""

    def build_vietqr_url(
        self,
        amount_vnd: int,
        reference_code: str,
    ) -> str: ...

    def verify_webhook_auth(
        self,
        auth_header: str | None,
        *,
        raw_body: bytes | None = None,
        signature_header: str | None = None,
        timestamp_header: str | None = None,
    ) -> None: ...


__all__ = [
    "AIClientProtocol",
    "DocumentRepositoryProtocol",
    "EmbeddingAdapterProtocol",
    "JevAdapterProtocol",
    "JobRepositoryProtocol",
    "LLMAdapterProtocol",
    "NotebookLMProviderProtocol",
    "PaymentClientProtocol",
    "TaskQueueClientProtocol",
    "TokenBudgetProtocol",
    "UsageLoggerProtocol",
    "VectorChunkRepositoryProtocol",
]
