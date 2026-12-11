"""Permission-Scoped Vector Retrieval Service with pgvector (US 2.14 / TASK-M4-05).

Adheres strictly to EduSense Invariants:
- Invariant 6 & 9: Retrieval ALWAYS filters by permission (user_id, document_scope).
  NEVER run unscoped vector queries. User A can NEVER retrieve chunks from User B's
  documents, even if specifically requesting User B's document IDs or course IDs.
- Invariant 4: Call embedding ONLY through shared `EmbeddingAdapter.aembed_text(...)`.
- US 2.14: Document-grounded retrieval. Answers must be grounded in student's documents.
  If nothing meets similarity threshold, flag as no information found.
"""

from __future__ import annotations

import hashlib
import logging
import re
import unicodedata
import uuid
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Depends

from app.clients.ai_client import get_embedding_client
from app.core.ai_types import RetrievedChunk as RetrievedChunk
from app.core.config import settings
from app.core.interfaces import EmbeddingAdapterProtocol
from app.repositories.chunk_repo import DocumentChunkRepository, get_chunk_repo

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Domain Exceptions
# ---------------------------------------------------------------------------


class RetrievalError(Exception):
    """Base exception for vector retrieval operations."""


class EmptyQueryError(RetrievalError):
    """Raised when the retrieval query is empty or contains only whitespace."""


# ---------------------------------------------------------------------------
# Data Transfer Objects
# ---------------------------------------------------------------------------


# RetrievedChunk is re-exported from app.core.ai_types above.


@dataclass
class RetrievalResult:
    """Consolidated DTO representing retrieval results with RAG context blocks."""

    chunks: list[RetrievedChunk]
    query: str
    total_found: int
    has_relevant_context: bool
    formatted_context: str


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _normalize_chunk_content_hash(content: str) -> str:
    """Compute SHA-256 over whitespace-collapsed, NFC-normalized, lowercased content."""
    normalized = re.sub(
        r"\s+", " ", unicodedata.normalize("NFC", content or "").strip()
    ).lower()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def format_context_block(chunk: RetrievedChunk) -> str:
    """Format a single retrieved chunk into a standardized RAG context block.

    Preserves document title, page number, and chunk content.
    Format:
        [Document: {title}, Page {page_number}] {content}
        or
        [Document: {title}] {content} (if page_number is None)
    """
    if chunk.page_number is not None:
        header = f"[Document: {chunk.document_title}, Slide/Trang {chunk.page_number}]"
    else:
        header = f"[Document: {chunk.document_title}]"
    return f"{header} {chunk.content}"


def format_compact_rag_blocks(chunks: list[RetrievedChunk]) -> list[str]:
    """Format retrieved chunks with numbered inline citation headers and deduplicated document titles."""
    blocks: list[str] = []
    seen_docs: set[str] = set()
    for idx, chunk in enumerate(chunks, start=1):
        doc_key = str(chunk.document_id or chunk.document_title or "")
        is_first = doc_key not in seen_docs
        seen_docs.add(doc_key)
        page = chunk.page_number
        if is_first:
            meta = (
                f" ({chunk.document_title}, tr.{page})"
                if page is not None
                else f" ({chunk.document_title})"
            )
        else:
            meta = f" (tr.{page})" if page is not None else ""
        blocks.append(f"[{idx}]{meta} {chunk.content}")
    return blocks


# ---------------------------------------------------------------------------
# Service
# ---------------------------------------------------------------------------


class RetrievalService:
    """Service orchestrating permission-scoped pgvector vector retrieval."""

    def __init__(
        self,
        chunk_repo: DocumentChunkRepository,
        embedding_adapter: EmbeddingAdapterProtocol,
    ) -> None:
        self.chunk_repo = chunk_repo
        self.embedding_adapter = embedding_adapter

    async def retrieve_context(
        self,
        user_id: uuid.UUID,
        query: str,
        document_ids: list[uuid.UUID] | None = None,
        course_id: uuid.UUID | None = None,
        top_k: int = 5,
        min_similarity: float = 0.5,
        chapter_id: uuid.UUID | None = None,
    ) -> RetrievalResult:
        """Perform permission-scoped semantic search and format context for RAG.

        Steps:
        1. Validates query is non-empty.
        2. Generates query vector via `embedding_adapter.aembed_text(query)` (384 dimensions).
        3. Queries `chunk_repo` with strict `user_id` filtering, and optional `document_ids` or `course_id` filters.
        4. Filters results by `similarity >= min_similarity`.
        5. Limits to `top_k`.
        6. Formats chunks into clean RAG context blocks:
           `[Document: {title}, Page {page_number}] {content}`.
        7. If no chunks found or none meet threshold: `has_relevant_context = False`, `formatted_context = ""`.

        Args:
            user_id: Authenticated user UUID for strict tenant isolation (Invariant 6 & 9).
            query: User search or study question.
            document_ids: Optional list of document UUIDs to scope retrieval.
            course_id: Optional course UUID to scope retrieval.
            top_k: Maximum number of chunks to return (default: 5).
            min_similarity: Minimum cosine similarity threshold [0.0, 1.0] (default: 0.5).

        Returns:
            RetrievalResult containing matched chunks, metadata, and formatted context.

        Raises:
            EmptyQueryError: If query is empty or whitespace-only.
            RetrievalError: If validation fails or downstream search errors occur.
        """
        # Step 1: Validate query is non-empty
        if query is None or not query.strip():
            raise EmptyQueryError("Query must not be empty or contain only whitespace.")
        cleaned_query = query.strip()

        if top_k < 1:
            raise RetrievalError("top_k must be at least 1.")
        if not (0.0 <= min_similarity <= 1.0):
            raise RetrievalError("min_similarity must be between 0.0 and 1.0.")

        # Step 2: Generate query vector via shared EmbeddingAdapter (Invariant 4)
        try:
            embed_query_fn = getattr(self.embedding_adapter, "aembed_query", None)
            if callable(embed_query_fn):
                query_vector = await embed_query_fn(cleaned_query)
            else:
                query_vector = await self.embedding_adapter.aembed_text(cleaned_query)
        except Exception as exc:
            if isinstance(exc, RetrievalError):
                raise
            logger.error("Embedding generation failed for query: %s", exc)
            raise RetrievalError(f"Embedding generation failed: {exc}") from exc

        # Step 3: Query chunk_repo with strict user_id filtering (Invariant 6 & 9)
        optional_scope: dict[str, Any] = {"chapter_id": chapter_id} if chapter_id is not None else {}
        try:
            raw_results = await self.chunk_repo.search_similar_chunks(
                user_id=user_id,
                query_embedding=query_vector,
                limit=(
                    max(top_k * 6, int(settings.rag_vector_candidate_limit))
                    if settings.hybrid_bm25_enabled
                    else top_k
                ),
                min_similarity=min_similarity,
                course_id=course_id,
                document_ids=document_ids,
                **optional_scope,
            )
        except Exception as exc:
            if isinstance(exc, RetrievalError):
                raise
            logger.error("Similarity search failed for user %s: %s", user_id, exc)
            raise RetrievalError(f"Vector search failed: {exc}") from exc

        # Step 3b: Optional Hybrid BM25/ts_rank_cd lexical search fused via Reciprocal Rank Fusion (RRF)
        lexical_results: list[tuple[Any, float]] = []
        if settings.hybrid_bm25_enabled and hasattr(self.chunk_repo, "search_lexical_chunks"):
            try:
                lexical_results = await self.chunk_repo.search_lexical_chunks(
                    user_id=user_id,
                    query_text=cleaned_query,
                    limit=max(top_k * 4, 20),
                    course_id=course_id,
                    document_ids=document_ids,
                    **optional_scope,
                )
            except Exception as exc:
                logger.warning("Hybrid lexical search failed; continuing with vector results: %s", exc)

        # Step 4 & 5: Filter by min_similarity, deduplicate by normalized content hash (keeping highest score),
        # apply RRF fusion if lexical hits exist, and limit to top_k.
        rrf_k = 60.0
        best_vector_by_hash: dict[str, tuple[Any, float]] = {}
        for chunk, score in raw_results:
            score_float = float(score)
            if score_float < min_similarity:
                continue
            content_hash = _normalize_chunk_content_hash(getattr(chunk, "content", "") or "")
            existing = best_vector_by_hash.get(content_hash)
            if existing is None or score_float > existing[1]:
                best_vector_by_hash[content_hash] = (chunk, score_float)

        dedup_vector = sorted(
            best_vector_by_hash.items(), key=lambda item: item[1][1], reverse=True
        )

        best_lexical_by_hash: dict[str, tuple[Any, float]] = {}
        for chunk, lex_score in lexical_results:
            lex_float = float(lex_score)
            if lex_float <= 0.0:
                continue
            content_hash = _normalize_chunk_content_hash(getattr(chunk, "content", "") or "")
            existing = best_lexical_by_hash.get(content_hash)
            if existing is None or lex_float > existing[1]:
                best_lexical_by_hash[content_hash] = (chunk, lex_float)

        dedup_lexical = sorted(
            best_lexical_by_hash.items(), key=lambda item: item[1][1], reverse=True
        )

        chunk_map: dict[str, Any] = {}
        vector_scores: dict[str, float] = {}
        rrf_scores: dict[str, float] = {}

        for rank_idx, (content_hash, (chunk, score_float)) in enumerate(dedup_vector, start=1):
            chunk_map[content_hash] = chunk
            vector_scores[content_hash] = score_float
            rrf_scores[content_hash] = rrf_scores.get(content_hash, 0.0) + (1.0 / (rrf_k + rank_idx))

        for rank_idx, (content_hash, (chunk, lex_float)) in enumerate(dedup_lexical, start=1):
            if content_hash not in chunk_map:
                chunk_map[content_hash] = chunk
                vector_scores[content_hash] = max(min_similarity, min(0.95, lex_float))
            rrf_scores[content_hash] = rrf_scores.get(content_hash, 0.0) + (1.0 / (rrf_k + rank_idx))

        ordered_hashes = (
            sorted(
                rrf_scores.keys(),
                key=lambda h: (rrf_scores[h], vector_scores[h]),
                reverse=True,
            )
            if dedup_lexical
            else [h for h, _ in dedup_vector]
        )

        filtered_chunks: list[RetrievedChunk] = []
        for content_hash in ordered_hashes[:top_k]:
            chunk = chunk_map[content_hash]
            score_float = vector_scores[content_hash]

            # Safely determine document title
            doc_title = "Untitled Document"
            if hasattr(chunk, "document") and chunk.document is not None:
                doc_title = getattr(chunk.document, "title", "Untitled Document") or "Untitled Document"
            elif hasattr(chunk, "document_title") and chunk.document_title:
                doc_title = str(chunk.document_title)

            filtered_chunks.append(
                RetrievedChunk(
                    chunk_id=chunk.id,
                    document_id=chunk.document_id,
                    document_title=doc_title,
                    chunk_index=chunk.chunk_index,
                    page_number=chunk.page_number,
                    content=chunk.content,
                    similarity_score=score_float,
                )
            )

        final_chunks = filtered_chunks[:top_k]

        # Step 6 & 7: Format chunks into clean RAG context blocks or flag no context
        if not final_chunks:
            return RetrievalResult(
                chunks=[],
                query=cleaned_query,
                total_found=0,
                has_relevant_context=False,
                formatted_context="",
            )

        context_blocks = [format_context_block(c) for c in final_chunks]
        formatted_context = "\n\n".join(context_blocks)

        return RetrievalResult(
            chunks=final_chunks,
            query=cleaned_query,
            total_found=len(final_chunks),
            has_relevant_context=True,
            formatted_context=formatted_context,
        )


# ---------------------------------------------------------------------------
# Dependency Provider
# ---------------------------------------------------------------------------


def get_retrieval_service(
    chunk_repo: Annotated[DocumentChunkRepository, Depends(get_chunk_repo)],
    embedding_adapter: Annotated[EmbeddingAdapterProtocol, Depends(get_embedding_client)],
) -> RetrievalService:
    """FastAPI dependency provider for RetrievalService."""
    return RetrievalService(
        chunk_repo=chunk_repo,
        embedding_adapter=embedding_adapter,
    )


__all__ = [
    "EmptyQueryError",
    "RetrievalError",
    "RetrievalResult",
    "RetrievalService",
    "RetrievedChunk",
    "format_compact_rag_blocks",
    "format_context_block",
    "get_retrieval_service",
]
