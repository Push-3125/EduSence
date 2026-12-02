"""SQLAlchemy ORM models for citation domain."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import REAL, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.chat import AIMessage
    from app.models.chunk import DocumentChunk


class AnswerCitation(Base):
    """Answer citation model representing the answer_citations table.

    Maps an assistant message to the specific source document chunks used as evidence.
    """

    __tablename__ = "answer_citations"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    message_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ai_messages.id", ondelete="CASCADE"),
        nullable=False,
    )
    chunk_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("document_chunks.id", ondelete="CASCADE"),
        nullable=False,
    )
    citation_order: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    relevance_score: Mapped[float | None] = mapped_column(REAL, nullable=True)
    quoted_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    message: Mapped[AIMessage] = relationship("AIMessage", lazy="select")
    chunk: Mapped[DocumentChunk] = relationship("DocumentChunk", lazy="joined")

    __table_args__ = (
        UniqueConstraint("message_id", "chunk_id", name="uq_answer_citations_message_chunk"),
        UniqueConstraint("message_id", "citation_order", name="uq_answer_citations_order"),
        CheckConstraint("citation_order > 0", name="ck_answer_citations_order"),
        CheckConstraint(
            "relevance_score IS NULL OR relevance_score BETWEEN 0 AND 1",
            name="ck_answer_citations_score",
        ),
        Index("idx_answer_citations_chunk_id", "chunk_id"),
    )


__all__ = [
    "AnswerCitation",
]
