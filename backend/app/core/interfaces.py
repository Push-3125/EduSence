"""Dependency Inversion Principle (DIP) Protocol interfaces for core Repositories and Services.

Defines structural contracts (`typing.Protocol`) so high-level services and workers
depend on abstractions rather than concrete SQLAlchemy or external client implementations.
"""

from __future__ import annotations

import uuid
from typing import Any, Protocol, runtime_checkable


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

    async def chat_reply(self, payload: dict[str, Any]) -> dict[str, Any]: ...
    async def embed_texts(self, payload: dict[str, Any]) -> dict[str, Any]: ...
    async def summarize(self, payload: dict[str, Any]) -> dict[str, Any]: ...
    async def generate_questions(self, payload: dict[str, Any]) -> dict[str, Any]: ...
    async def grade_answer(self, payload: dict[str, Any]) -> dict[str, Any]: ...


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

    def verify_webhook_auth(self, auth_header: str | None) -> None: ...


__all__ = [
    "AIClientProtocol",
    "DocumentRepositoryProtocol",
    "JobRepositoryProtocol",
    "PaymentClientProtocol",
    "TaskQueueClientProtocol",
    "VectorChunkRepositoryProtocol",
]
