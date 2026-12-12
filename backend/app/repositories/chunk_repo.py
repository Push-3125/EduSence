"""Document chunk repository and SQLAlchemy model for pgvector storage (TASK-M3-05 / US 2.10).

Adheres strictly to EduSense Invariant 6:
"Retrieval always filters by permission (user_id, document_scope). Never run unscoped vector queries."
And Invariant 8:
"Every worker task passes through the Idempotency Guard before execution.
Chunks table has UNIQUE(document_id, chunk_index) with ON CONFLICT DO UPDATE."
"""

import hashlib
import logging
import math
import re
import unicodedata
import uuid
from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import delete, func, literal_column, select, text, update
from sqlalchemy.dialects.postgresql import (
    insert as pg_insert,
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import contains_eager, defer

from app.core.config import settings
from app.core.database import get_db
from app.models.chunk import DocumentChunk
from app.repositories.chapter_repo import CourseChapter, assert_course_chapter_lock_held  # noqa: F401
from app.repositories.document_repo import Document

logger = logging.getLogger("edusense.repositories.chunk")

_LEXICAL_TOKEN_RE = re.compile(r"[^\W_]{2,}", re.UNICODE)
_LEXICAL_STOPWORDS = frozenset(
    {
        # Vietnamese function words & interrogatives (topic-agnostic)
        "là",
        "của",
        "và",
        "các",
        "những",
        "trong",
        "cho",
        "với",
        "từ",
        "đến",
        "khi",
        "nào",
        "gì",
        "đâu",
        "sao",
        "vì",
        "tại",
        "bởi",
        "được",
        "bị",
        "đã",
        "đang",
        "sẽ",
        "có",
        "không",
        "chưa",
        "còn",
        "hay",
        "hoặc",
        "nhưng",
        "mà",
        "nếu",
        "thì",
        "nên",
        "để",
        "về",
        "trên",
        "dưới",
        "theo",
        "như",
        "rằng",
        "này",
        "kia",
        "đó",
        "ấy",
        "ta",
        "họ",
        "hãy",
        "cũng",
        "đều",
        "chỉ",
        "rất",
        "quá",
        "lắm",
        "lại",
        "nữa",
        "vào",
        "ra",
        "lên",
        "xuống",
        "qua",
        "bằng",
        "cùng",
        "tức",
        "thế",
        "bao",
        "nhiêu",
        # English function words & interrogatives
        "the",
        "is",
        "are",
        "was",
        "were",
        "be",
        "been",
        "being",
        "have",
        "has",
        "had",
        "do",
        "does",
        "did",
        "will",
        "would",
        "could",
        "should",
        "can",
        "may",
        "might",
        "a",
        "an",
        "of",
        "in",
        "on",
        "at",
        "to",
        "for",
        "from",
        "with",
        "by",
        "about",
        "as",
        "into",
        "through",
        "during",
        "before",
        "after",
        "above",
        "below",
        "between",
        "and",
        "or",
        "but",
        "if",
        "then",
        "than",
        "that",
        "this",
        "these",
        "those",
        "what",
        "which",
        "who",
        "whom",
        "whose",
        "when",
        "where",
        "why",
        "how",
        "all",
        "any",
        "each",
        "no",
        "not",
        "only",
        "very",
        "such",
        "own",
    }
)


def _extract_lexical_terms(query_text: str, *, max_terms: int = 16) -> list[str]:
    """Extract deduplicated alphanumeric content tokens for safe OR tsquery matching."""
    normalized = unicodedata.normalize("NFC", query_text or "").lower()
    raw_tokens = _LEXICAL_TOKEN_RE.findall(normalized)
    if not raw_tokens:
        return []

    deduped_content: list[str] = []
    seen_content: set[str] = set()
    deduped_raw: list[str] = []
    seen_raw: set[str] = set()

    for tok in raw_tokens:
        if tok not in seen_raw:
            seen_raw.add(tok)
            deduped_raw.append(tok)
        if tok not in _LEXICAL_STOPWORDS and tok not in seen_content:
            seen_content.add(tok)
            deduped_content.append(tok)

    if deduped_content:
        return deduped_content[:max_terms]
    return deduped_raw[: min(max_terms, 12)]


class ChunkIdGenerator:
    """Deterministic UUIDv5 generator for document chunks (C4 Level 4 / R-01 idempotency)."""

    @staticmethod
    def generate(
        document_id: uuid.UUID,
        chunk_index: int,
        content: str = "",
        content_hash: str | None = None,
    ) -> uuid.UUID:
        digest = content_hash or hashlib.sha256((content or "").encode("utf-8")).hexdigest()[:16]
        seed = f"edusense:chunk:{document_id}:{chunk_index}:{digest}"
        return uuid.uuid5(uuid.NAMESPACE_URL, seed)


class DocumentChunkRepository:
    """Repository handling database operations and semantic similarity queries for document chunks."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_chunks(
        self,
        document_id: uuid.UUID,
        chunks_data: list[dict[str, Any]],
    ) -> list[DocumentChunk]:
        """Insert or UPSERT chunks for a document.

        Uses PostgreSQL ON CONFLICT (document_id, chunk_index) DO UPDATE
        to keep worker task retries idempotent per Invariant 8.

        Args:
            document_id: Owner document UUID.
            chunks_data: List of chunk dictionaries containing:
                - chunk_index: int
                - content: str
                - page_number: int | None
                - token_count: int | None
                - embedding: list[float]

        Returns:
            List of created or updated DocumentChunk instances.
        """
        if not chunks_data:
            return []

        records = [
            {
                "id": c.get("id")
                or ChunkIdGenerator.generate(
                    document_id=document_id,
                    chunk_index=c["chunk_index"],
                    content=c["content"],
                ),
                "document_id": document_id,
                "chapter_id": c.get("chapter_id"),
                "chunk_index": c["chunk_index"],
                "content": c["content"],
                "page_number": c.get("page_number"),
                "token_count": c.get("token_count"),
                "embedding": c["embedding"],
            }
            for c in chunks_data
        ]

        insert_stmt = pg_insert(DocumentChunk).values(records)
        upsert_stmt = insert_stmt.on_conflict_do_update(
            index_elements=["document_id", "chunk_index"],
            set_={
                "chapter_id": func.coalesce(
                    insert_stmt.excluded.chapter_id,
                    DocumentChunk.chapter_id,
                ),
                "content": insert_stmt.excluded.content,
                "page_number": insert_stmt.excluded.page_number,
                "token_count": insert_stmt.excluded.token_count,
                "embedding": insert_stmt.excluded.embedding,
                "updated_at": func.now(),
            },
        ).returning(DocumentChunk)

        result = await self.session.execute(upsert_stmt)
        await self.session.flush()
        return list(result.scalars().all())

    async def upsert_chunks(
        self,
        document_id: uuid.UUID,
        chunks_data: list[dict[str, Any]],
    ) -> list[DocumentChunk]:
        """Idempotent micro-batch UPSERT alias for C4 Level 4 VectorRepository."""
        return await self.create_chunks(document_id=document_id, chunks_data=chunks_data)

    async def delete_chunks_above_index(
        self,
        document_id: uuid.UUID,
        max_exclusive_index: int,
    ) -> int:
        """Remove trailing stale chunks if re-indexing produces fewer chunks than prior runs."""
        stmt = delete(DocumentChunk).where(
            DocumentChunk.document_id == document_id,
            DocumentChunk.chunk_index >= max_exclusive_index,
        )
        res = await self.session.execute(stmt)
        await self.session.flush()
        return int(getattr(res, "rowcount", 0) or 0)

    async def get_chunks_by_document(self, document_id: uuid.UUID) -> list[DocumentChunk]:
        """Fetch all chunks belonging to a document ordered sequentially by chunk_index.

        Args:
            document_id: Document UUID.

        Returns:
            List of DocumentChunk instances in chunk_index ascending order.
        """
        stmt = (
            select(DocumentChunk)
            .where(DocumentChunk.document_id == document_id)
            .order_by(DocumentChunk.chunk_index.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_text_chunks_by_document(self, document_id: uuid.UUID) -> list[DocumentChunk]:
        """Fetch chunks belonging to a document ordered sequentially without loading embedding vectors."""
        if not hasattr(self, "session"):
            return await self.get_chunks_by_document(document_id)
        stmt = (
            select(DocumentChunk)
            .options(defer(DocumentChunk.embedding))
            .where(DocumentChunk.document_id == document_id)
            .order_by(DocumentChunk.chunk_index.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def assign_chapter_to_document_chunks(
        self,
        document_id: uuid.UUID,
        chapter_id: uuid.UUID,
        start_chunk_index: int | None = None,
        end_chunk_index: int | None = None,
        course_id: uuid.UUID | None = None,
    ) -> int:
        """Assign chapter_id to document chunks, optionally bounded by chunk_index range."""
        if course_id is not None:
            assert_course_chapter_lock_held(self.session, course_id)
        stmt = (
            update(DocumentChunk)
            .where(DocumentChunk.document_id == document_id)
            .values(chapter_id=chapter_id, updated_at=func.now())
        )
        if start_chunk_index is not None:
            stmt = stmt.where(DocumentChunk.chunk_index >= start_chunk_index)
        if end_chunk_index is not None:
            stmt = stmt.where(DocumentChunk.chunk_index <= end_chunk_index)
        result = await self.session.execute(stmt)
        await self.session.flush()
        return int(getattr(result, "rowcount", 0) or 0)

    async def get_chunks_by_chapter(
        self,
        user_id: uuid.UUID,
        chapter_id: uuid.UUID,
    ) -> list[DocumentChunk]:
        """Fetch all chunks assigned to a chapter enforcing tenant isolation via Document."""
        stmt = (
            select(DocumentChunk)
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(
                DocumentChunk.chapter_id == chapter_id,
                Document.user_id == user_id,
            )
            .order_by(Document.created_at.asc(), Document.id.asc(), DocumentChunk.chunk_index.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_text_chunks_by_chapter(
        self,
        user_id: uuid.UUID,
        chapter_id: uuid.UUID,
    ) -> list[DocumentChunk]:
        """Fetch text chunks assigned to a chapter without loading embedding vectors."""
        if not hasattr(self, "session"):
            return await self.get_chunks_by_chapter(user_id=user_id, chapter_id=chapter_id)
        stmt = (
            select(DocumentChunk)
            .options(defer(DocumentChunk.embedding))
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(
                DocumentChunk.chapter_id == chapter_id,
                Document.user_id == user_id,
            )
            .order_by(Document.created_at.asc(), Document.id.asc(), DocumentChunk.chunk_index.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_text_chunks_with_role_by_chapter(
        self,
        user_id: uuid.UUID,
        chapter_id: uuid.UUID,
    ) -> list[tuple[DocumentChunk, str]]:
        """Fetch (chunk, document_role) pairs for a chapter ordered deterministically."""
        stmt = (
            select(DocumentChunk, Document.document_role)
            .options(defer(DocumentChunk.embedding))
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(
                DocumentChunk.chapter_id == chapter_id,
                Document.user_id == user_id,
            )
            .order_by(Document.created_at.asc(), Document.id.asc(), DocumentChunk.chunk_index.asc())
        )
        result = await self.session.execute(stmt)
        return [(chunk, (role or "lecture")) for chunk, role in result.all()]

    async def count_chunks_by_chapter(
        self,
        user_id: uuid.UUID,
        chapter_id: uuid.UUID,
    ) -> int:
        """Count chunks belonging to a chapter enforcing tenant isolation via Document."""
        stmt = (
            select(func.count(DocumentChunk.id))
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(
                DocumentChunk.chapter_id == chapter_id,
                Document.user_id == user_id,
            )
        )
        return int((await self.session.scalar(stmt)) or 0)

    async def get_text_chunks_by_documents(
        self,
        document_ids: list[uuid.UUID],
    ) -> dict[uuid.UUID, list[DocumentChunk]]:
        """Batch-fetch text chunks for multiple documents without loading embeddings (P5.5 [M5])."""
        grouped: dict[uuid.UUID, list[DocumentChunk]] = {did: [] for did in document_ids}
        if not document_ids:
            return grouped
        stmt = (
            select(DocumentChunk)
            .options(defer(DocumentChunk.embedding))
            .where(DocumentChunk.document_id.in_(document_ids))
            .order_by(DocumentChunk.document_id.asc(), DocumentChunk.chunk_index.asc())
        )
        result = await self.session.execute(stmt)
        for chunk in result.scalars().all():
            grouped.setdefault(chunk.document_id, []).append(chunk)
        return grouped

    async def get_text_chunks_by_chapters(
        self,
        user_id: uuid.UUID,
        chapter_ids: list[uuid.UUID],
    ) -> dict[uuid.UUID, list[DocumentChunk]]:
        """Batch-fetch tenant-scoped text chunks for multiple chapters without embeddings (P5.5 [M5])."""
        grouped: dict[uuid.UUID, list[DocumentChunk]] = {cid: [] for cid in chapter_ids}
        if not chapter_ids:
            return grouped
        stmt = (
            select(DocumentChunk)
            .options(defer(DocumentChunk.embedding))
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(
                DocumentChunk.chapter_id.in_(chapter_ids),
                Document.user_id == user_id,
            )
            .order_by(
                DocumentChunk.chapter_id.asc(),
                Document.created_at.asc(),
                Document.id.asc(),
                DocumentChunk.chunk_index.asc(),
            )
        )
        result = await self.session.execute(stmt)
        for chunk in result.scalars().all():
            if chunk.chapter_id is not None:
                grouped.setdefault(chunk.chapter_id, []).append(chunk)
        return grouped

    async def delete_chunks_by_document(self, document_id: uuid.UUID) -> int:
        """Delete all chunks belonging to a document.

        Args:
            document_id: Document UUID.

        Returns:
            Count of deleted chunk rows.
        """
        stmt = delete(DocumentChunk).where(DocumentChunk.document_id == document_id)
        result = await self.session.execute(stmt)
        await self.session.flush()
        return int(getattr(result, "rowcount", 0) or 0)

    async def search_similar_chunks(
        self,
        user_id: uuid.UUID,
        query_embedding: list[float],
        limit: int = 5,
        min_similarity: float = 0.0,
        course_id: uuid.UUID | None = None,
        document_id: uuid.UUID | None = None,
        document_ids: list[uuid.UUID] | None = None,
        chapter_id: uuid.UUID | None = None,
        chapter_ids: list[uuid.UUID] | None = None,
    ) -> list[tuple[DocumentChunk, float]]:
        """Perform semantic similarity search on chunks with strict tenant isolation.

        Adheres strictly to Invariant 6 and Invariant 9:
        - Must join Document on Document.id == DocumentChunk.document_id and filter Document.user_id == user_id.
        - Never run unscoped vector queries.
        - Calculates cosine similarity = 1.0 - distance.
        - Orders results by similarity descending.

        Args:
            user_id: Authenticated student UUID (strict tenant isolation).
            query_embedding: Dense query vector matching configured EMBEDDING_DIMENSION (384-dim).
            limit: Maximum chunks to return.
            min_similarity: Minimum cosine similarity threshold [0.0, 1.0].
            course_id: Optional course filter.
            document_id: Optional single document filter.
            document_ids: Optional list of document UUIDs to scope retrieval.

        Returns:
            List of tuples (DocumentChunk, similarity_score) sorted descending by similarity.
        """
        if document_ids is not None and len(document_ids) == 0:
            return []
        if chapter_ids is not None and len(chapter_ids) == 0:
            return []

        await self._enable_hnsw_iterative_scan()

        distance = DocumentChunk.embedding.cosine_distance(query_embedding)
        similarity = (1.0 - distance).label("similarity")

        # pgvector >= 0.8.0 relaxed_order iterative scan can return slightly out-of-order rows;
        # materialize candidate IDs + exact distance and re-sort in the outer query (P5.2 [H13]).
        inner_stmt = (
            select(
                DocumentChunk.id.label("chunk_id"),
                distance.label("distance"),
            )
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(
                Document.user_id == user_id,
                Document.status == "embedded",
                DocumentChunk.embedding.is_not(None),
            )
        )

        if course_id is not None:
            inner_stmt = inner_stmt.where(Document.course_id == course_id)
        if document_id is not None:
            inner_stmt = inner_stmt.where(Document.id == document_id)
        if document_ids is not None:
            inner_stmt = inner_stmt.where(Document.id.in_(document_ids))
        if chapter_id is not None:
            inner_stmt = inner_stmt.where(DocumentChunk.chapter_id == chapter_id)
        if chapter_ids is not None:
            inner_stmt = inner_stmt.where(DocumentChunk.chapter_id.in_(chapter_ids))

        if min_similarity > 0.0:
            inner_stmt = inner_stmt.where(similarity >= min_similarity)

        candidates = (
            inner_stmt.order_by(distance.asc())
            .limit(limit)
            .cte("hnsw_candidates")
            .prefix_with("MATERIALIZED")
        )

        stmt = (
            select(DocumentChunk, (1.0 - candidates.c.distance).label("similarity"))
            .join(candidates, candidates.c.chunk_id == DocumentChunk.id)
            .join(Document, Document.id == DocumentChunk.document_id)
            .options(contains_eager(DocumentChunk.document))
            .order_by(candidates.c.distance.asc())
        )

        result = await self.session.execute(stmt)
        rows = result.all()
        return [(row[0], float(row[1])) for row in rows]

    async def _enable_hnsw_iterative_scan(self) -> None:
        """Enable pgvector 0.8+ HNSW iterative_scan within the current PostgreSQL transaction."""
        bind = getattr(self.session, "bind", None)
        dialect_name = getattr(getattr(bind, "dialect", None), "name", None)
        if dialect_name == "postgresql":
            try:
                async with self.session.begin_nested():
                    await self.session.execute(text("SET LOCAL hnsw.iterative_scan = relaxed_order"))
            except Exception:
                logger.debug("pgvector hnsw.iterative_scan is unsupported on this server; continuing with default scan")

    async def search_lexical_chunks(
        self,
        user_id: uuid.UUID,
        query_text: str,
        limit: int = 10,
        course_id: uuid.UUID | None = None,
        document_id: uuid.UUID | None = None,
        document_ids: list[uuid.UUID] | None = None,
        chapter_id: uuid.UUID | None = None,
        chapter_ids: list[uuid.UUID] | None = None,
    ) -> list[tuple[DocumentChunk, float]]:
        """Tenant-scoped PostgreSQL tsvector / ts_rank_cd lexical search for Hybrid BM25+Vector RRF."""
        if document_ids is not None and len(document_ids) == 0:
            return []
        if chapter_ids is not None and len(chapter_ids) == 0:
            return []

        terms = _extract_lexical_terms(query_text)
        if not terms:
            return []

        # Literal regconfig matches idx_document_chunks_content_gin even under asyncpg prepared generic plans (P5.2).
        ts_cfg: Any = literal_column("'simple'::regconfig")
        ts_vec = func.to_tsvector(ts_cfg, DocumentChunk.content)
        ts_query = func.to_tsquery(ts_cfg, " | ".join(terms))
        rank = func.ts_rank_cd(ts_vec, ts_query).label("lexical_score")

        safe_limit = max(1, int(limit))
        candidate_limit = max(safe_limit * 3, int(settings.rag_lexical_candidate_limit))

        stmt = (
            select(DocumentChunk, rank)
            .join(Document, DocumentChunk.document_id == Document.id)
            .options(contains_eager(DocumentChunk.document))
            .where(
                Document.user_id == user_id,
                Document.status == "embedded",
                ts_vec.op("@@")(ts_query),
            )
        )
        if course_id is not None:
            stmt = stmt.where(Document.course_id == course_id)
        if document_id is not None:
            stmt = stmt.where(Document.id == document_id)
        if document_ids is not None:
            stmt = stmt.where(Document.id.in_(document_ids))
        if chapter_id is not None:
            stmt = stmt.where(DocumentChunk.chapter_id == chapter_id)
        if chapter_ids is not None:
            stmt = stmt.where(DocumentChunk.chapter_id.in_(chapter_ids))

        stmt = stmt.order_by(rank.desc()).limit(candidate_limit)
        result = await self.session.execute(stmt)

        # Require content-word overlap + bigram phrase support to avoid Vietnamese syllable noise.
        min_overlap = min(len(terms), max(2, math.ceil(len(terms) * 0.50)))
        high_overlap = min(len(terms), max(2, math.ceil(len(terms) * 0.70)))
        query_bigrams = [f"{terms[i]} {terms[i + 1]}" for i in range(len(terms) - 1)]
        scored: list[tuple[int, int, float, DocumentChunk]] = []
        for chunk, raw_score in result.all():
            raw_rank = float(raw_score or 0.0)
            if raw_rank <= 0.0:
                continue
            chunk_tokens_list = _LEXICAL_TOKEN_RE.findall(
                unicodedata.normalize("NFC", chunk.content or "").lower()
            )
            chunk_tokens = set(chunk_tokens_list)
            matched_count = sum(1 for t in terms if t in chunk_tokens)
            if matched_count < min_overlap:
                continue
            norm_chunk = " ".join(chunk_tokens_list)
            matched_bigrams = sum(1 for bg in query_bigrams if bg in norm_chunk)
            if len(query_bigrams) >= 2 and matched_bigrams == 0 and matched_count < high_overlap:
                continue
            uni_cov = matched_count / len(terms)
            bi_cov = (matched_bigrams / len(query_bigrams)) if query_bigrams else 1.0
            combined_score = min(
                0.95,
                round(0.45 * uni_cov + 0.30 * bi_cov + 0.25 * min(1.0, raw_rank), 6),
            )
            scored.append((matched_bigrams, matched_count, combined_score, chunk))

        scored.sort(key=lambda item: (item[0], item[1], item[2]), reverse=True)
        return [(chunk, score) for _, _, score, chunk in scored[:safe_limit]]

    async def get_system_chunk_stats(self) -> dict[str, int]:
        """Aggregate total document chunks and total embedded chunks across the system.

        Returns:
            Dictionary containing:
            - total_chunks: int
            - embedded_chunks: int
        """
        stmt = select(
            func.count(DocumentChunk.id).label("total_chunks"),
            func.count(DocumentChunk.id)
            .filter(DocumentChunk.embedding.isnot(None))
            .label("embedded_chunks"),
        )
        res = await self.session.execute(stmt)
        row = res.one()
        return {
            "total_chunks": int(row.total_chunks or 0),
            "embedded_chunks": int(row.embedded_chunks or 0),
        }

    async def get_scoped_chunk_with_document_name(
        self,
        chunk_id: uuid.UUID,
        user_id: uuid.UUID,
        course_id: uuid.UUID | None = None,
    ) -> tuple[DocumentChunk, str | None] | None:
        """Fetch a single chunk and its document filename strictly scoped by user_id."""
        stmt = (
            select(DocumentChunk, Document.original_file_name)
            .join(Document, DocumentChunk.document_id == Document.id)
            .where(
                DocumentChunk.id == chunk_id,
                Document.user_id == user_id,
            )
        )
        if course_id is not None:
            stmt = stmt.where(Document.course_id == course_id)
        res = await self.session.execute(stmt)
        row = res.first()
        if row is None:
            return None
        return row[0], row[1]

    async def find_nearest_chunk_for_question(
        self,
        owner_user_id: uuid.UUID,
        question_embedding: list[float],
        doc_id: uuid.UUID | None = None,
        course_id: uuid.UUID | None = None,
    ) -> tuple[str | None, int | None, str | None] | None:
        """Find nearest embedded chunk for a question rationale, strictly tenant-scoped."""
        await self._enable_hnsw_iterative_scan()

        distance = DocumentChunk.embedding.cosine_distance(question_embedding)
        inner_stmt = (
            select(
                Document.original_file_name.label("original_file_name"),
                DocumentChunk.page_number.label("page_number"),
                DocumentChunk.content.label("content"),
                distance.label("distance"),
            )
            .join(Document, DocumentChunk.document_id == Document.id)
            .where(
                Document.user_id == owner_user_id,
                DocumentChunk.embedding.is_not(None),
            )
        )
        if doc_id is not None:
            inner_stmt = inner_stmt.where(Document.id == doc_id)
        elif course_id is not None:
            inner_stmt = inner_stmt.where(Document.course_id == course_id)
        else:
            return None

        candidates = (
            inner_stmt.order_by(distance.asc())
            .limit(1)
            .cte("nearest_chunk_candidate")
            .prefix_with("MATERIALIZED")
        )
        stmt = select(
            candidates.c.original_file_name,
            candidates.c.page_number,
            candidates.c.content,
        ).order_by(candidates.c.distance.asc())
        res = await self.session.execute(stmt)
        row = res.first()
        if row is None:
            return None
        return row[0], row[1], row[2]

    async def list_chunks_missing_embedding(self, limit: int = 64) -> list[DocumentChunk]:
        """Fetch oldest document chunks whose vector embedding is NULL."""
        stmt = (
            select(DocumentChunk)
            .where(DocumentChunk.embedding.is_(None))
            .order_by(DocumentChunk.created_at.asc())
            .limit(limit)
        )
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def count_null_embedding_chunks(self, document_id: uuid.UUID) -> int:
        """Count chunks belonging to a document that still have NULL embeddings."""
        stmt = select(func.count(DocumentChunk.id)).where(
            DocumentChunk.document_id == document_id,
            DocumentChunk.embedding.is_(None),
        )
        res = await self.session.execute(stmt)
        return int(res.scalar_one())


def get_chunk_repo(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> DocumentChunkRepository:
    """FastAPI dependency provider for DocumentChunkRepository."""
    return DocumentChunkRepository(session)


__all__ = [
    "DocumentChunk",
    "DocumentChunkRepository",
    "get_chunk_repo",
]
