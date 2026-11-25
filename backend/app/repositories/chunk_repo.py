"""Document chunk repository and SQLAlchemy model for pgvector storage (TASK-M3-05 / US 2.10).

Adheres strictly to EduSense Invariant 6:
"Retrieval always filters by permission (user_id, document_scope). Never run unscoped vector queries."
And Invariant 8:
"Every worker task passes through the Idempotency Guard before execution.
Chunks table has UNIQUE(document_id, chunk_index) with ON CONFLICT DO UPDATE."
"""

import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import Depends
from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    delete,
    func,
    or_,
    select,
    update,
)
from sqlalchemy.dialects.postgresql import (
    UUID,
)
from sqlalchemy.dialects.postgresql import (
    insert as pg_insert,
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, backref, contains_eager, defer, mapped_column, relationship

from app.core.database import Base, get_db
from app.repositories.chapter_repo import CourseChapter  # noqa: F401
from app.repositories.document_repo import Document


class DocumentChunk(Base):
    """DocumentChunk model representing document_chunks table with 768-dim pgvector embeddings."""

    __tablename__ = "document_chunks"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    chapter_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("course_chapters.id", ondelete="SET NULL"),
        nullable=True,
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    token_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    embedding: Mapped[list[float]] = mapped_column(Vector(768), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # Relationship back to Document
    document: Mapped["Document"] = relationship(
        "Document",
        backref=backref("chunks", cascade="all, delete-orphan", passive_deletes=True),
        lazy="select",
    )

    __table_args__ = (
        UniqueConstraint("document_id", "chunk_index", name="uq_document_chunks_index"),
        Index("idx_document_chunks_document_id", "document_id"),
        Index("idx_document_chunks_chapter_id", "chapter_id"),
        CheckConstraint("chunk_index >= 0", name="ck_document_chunks_index"),
        CheckConstraint("page_number IS NULL OR page_number > 0", name="ck_document_chunks_page"),
        CheckConstraint("token_count IS NULL OR token_count >= 0", name="ck_document_chunks_tokens"),
        CheckConstraint("length(btrim(content)) > 0", name="ck_document_chunks_content"),
        Index(
            "idx_document_chunks_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )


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
                "id": c.get("id") or uuid.uuid4(),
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
        """Fetch chunks belonging to a document ordered sequentially without loading 768-dim embedding vectors."""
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

    async def get_outline_chunks_by_document(
        self,
        document_id: uuid.UUID,
        intro_chunk_count: int = 3,
        max_chunks: int = 20,
    ) -> list[DocumentChunk]:
        """Fetch only opening TOC/intro chunks and heading-bearing chunks without loading full body chunks."""
        if not hasattr(self, "session"):
            all_chunks = await self.get_chunks_by_document(document_id)
            return all_chunks[:max_chunks]
        heading_pattern = (
            r"(^|\n)\s*(#{1,4}\s+|(chương|chapter|phần|part|bài|mục|module|unit)\s+(\d+|[ivxlcdm]+)\b|\d+(\.\d+){0,2}[\.\)]\s+[A-ZÀ-Ỹ])"
        )
        stmt = (
            select(DocumentChunk)
            .options(defer(DocumentChunk.embedding))
            .where(
                DocumentChunk.document_id == document_id,
                or_(
                    DocumentChunk.chunk_index < intro_chunk_count,
                    DocumentChunk.content.op("~*")(heading_pattern),
                ),
            )
            .order_by(DocumentChunk.chunk_index.asc())
            .limit(max_chunks)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def assign_chapter_to_document_chunks(
        self,
        document_id: uuid.UUID,
        chapter_id: uuid.UUID,
        start_chunk_index: int | None = None,
        end_chunk_index: int | None = None,
    ) -> int:
        """Assign chapter_id to document chunks, optionally bounded by chunk_index range."""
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
            .order_by(DocumentChunk.chunk_index.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_text_chunks_by_chapter(
        self,
        user_id: uuid.UUID,
        chapter_id: uuid.UUID,
    ) -> list[DocumentChunk]:
        """Fetch text chunks assigned to a chapter without loading 768-dim embedding vectors."""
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
            .order_by(DocumentChunk.chunk_index.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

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
            query_embedding: 768-dimensional query vector.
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

        distance = DocumentChunk.embedding.cosine_distance(query_embedding)
        similarity = (1.0 - distance).label("similarity")

        stmt = (
            select(DocumentChunk, similarity)
            .join(Document, Document.id == DocumentChunk.document_id)
            .options(contains_eager(DocumentChunk.document))
            .where(
                Document.user_id == user_id,
                Document.status == "embedded",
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

        if min_similarity > 0.0:
            stmt = stmt.where(similarity >= min_similarity)

        stmt = stmt.order_by(distance.asc()).limit(limit)

        result = await self.session.execute(stmt)
        rows = result.all()
        return [(row[0], float(row[1])) for row in rows]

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
