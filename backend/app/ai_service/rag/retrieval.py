"""RetrievalModule inside AI Service (C4 Level 3 Figure 4/5 & Level 4 Figure 12/13).

Enforces strict tenant and document-scope permission filtering INSIDE the pgvector query (R-06)
and embeds queries using the exact same model used during Background Worker indexing.
"""

from __future__ import annotations

import uuid

from app.core.config import settings
from app.core.database import async_session_factory
from app.core.interfaces import EmbeddingAdapterProtocol
from app.providers.embedding_adapter import get_embedding_adapter
from app.repositories.chunk_repo import DocumentChunkRepository
from app.services.retrieval_service import RetrievalResult, RetrievalService


class RetrievalModule:
    """Permission-scoped pgvector Top-K retrieval module for AI Service."""

    def __init__(
        self,
        embedding_adapter: EmbeddingAdapterProtocol | None = None,
        retrieval_service: RetrievalService | None = None,
    ) -> None:
        self._embedding_adapter = embedding_adapter
        self._retrieval_service = retrieval_service

    async def retrieve_top_k(
        self,
        *,
        question: str,
        user_id: uuid.UUID,
        document_scope: list[uuid.UUID] | None = None,
        course_id: uuid.UUID | None = None,
        k: int = 5,
        min_similarity: float | None = None,
    ) -> RetrievalResult:
        """Embed the question and query pgvector strictly within user_id & document_scope."""
        effective_min = (
            min_similarity
            if min_similarity is not None
            else float(getattr(settings, "rag_chat_abstain_threshold", 0.35))
        )
        if self._retrieval_service is not None:
            return await self._retrieval_service.retrieve_context(
                user_id=user_id,
                query=question,
                document_ids=document_scope,
                course_id=course_id,
                top_k=max(1, int(k)),
                min_similarity=effective_min,
            )

        adapter = self._embedding_adapter or get_embedding_adapter()
        async with async_session_factory() as session:
            chunk_repo = DocumentChunkRepository(session)
            svc = RetrievalService(chunk_repo=chunk_repo, embedding_adapter=adapter)
            return await svc.retrieve_context(
                user_id=user_id,
                query=question,
                document_ids=document_scope,
                course_id=course_id,
                top_k=max(1, int(k)),
                min_similarity=effective_min,
            )

    # Architecture Design C4 Level 4 camelCase alias (Figure 12)
    async def retrieveTopK(
        self,
        question: str,
        scope: list[uuid.UUID] | None,
        k: int = 5,
        *,
        user_id: uuid.UUID,
        course_id: uuid.UUID | None = None,
    ) -> RetrievalResult:
        return await self.retrieve_top_k(
            question=question,
            user_id=user_id,
            document_scope=scope,
            course_id=course_id,
            k=k,
        )


__all__ = ["RetrievalModule"]
