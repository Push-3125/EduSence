"""SQLAlchemy ORM models for document domain."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.chapter import CourseChapter
    from app.models.course import Course
    from app.models.user import User


class Document(Base):
    """Document metadata model representing documents table."""

    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    course_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("courses.id", ondelete="SET NULL"),
        nullable=True,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    original_file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_object_key: Mapped[str] = mapped_column(Text, nullable=False)
    file_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    total_chunks: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    chunks_processed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    embedding_model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    embedding_dimension: Mapped[int | None] = mapped_column(Integer, nullable=True)
    processing_error_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    document_role: Mapped[str] = mapped_column(
        String(30), default="lecture", server_default="lecture", nullable=False
    )
    target_chapter_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("course_chapters.id", name="fk_documents_target_chapter", ondelete="SET NULL"),
        nullable=True,
    )
    chapters_processed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    notebook_source_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    notebook_sync_status: Mapped[str] = mapped_column(
        String(20), default="PENDING", server_default="PENDING", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    user: Mapped["User"] = relationship("User", lazy="select")
    course: Mapped["Course | None"] = relationship("Course", lazy="select")
    target_chapter: Mapped["CourseChapter | None"] = relationship(
        "CourseChapter", foreign_keys=[target_chapter_id], lazy="select"
    )

    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_documents_id_user"),
        Index("idx_documents_course_id", "course_id"),
        Index("idx_documents_target_chapter_id", "target_chapter_id"),
        Index("idx_documents_user_created", "user_id", text("created_at DESC")),
        Index("idx_documents_user_status_created", "user_id", "status", text("created_at DESC")),
        Index("idx_documents_status_updated_at", "status", "updated_at"),
        CheckConstraint(
            "status IN ('pending', 'processing', 'embedded', 'failed')",
            name="ck_documents_status",
        ),
        CheckConstraint("file_size_bytes >= 0", name="ck_documents_file_size"),
        CheckConstraint(
            "file_type IN ('application/pdf', "
            "'application/vnd.openxmlformats-officedocument.wordprocessingml.document', "
            "'application/vnd.openxmlformats-officedocument.presentationml.presentation') OR file_type LIKE "
            "'image/%'",
            name="ck_documents_file_type",
        ),
        CheckConstraint("page_count IS NULL OR page_count > 0", name="ck_documents_page_count"),
        CheckConstraint(
            "total_chunks >= 0 AND chunks_processed >= 0 AND chunks_processed <= total_chunks",
            name="ck_documents_chunk_counts",
        ),
        CheckConstraint(
            "status <> 'embedded' OR (total_chunks > 0 AND chunks_processed = total_chunks)",
            name="ck_documents_embedded_complete",
        ),
        CheckConstraint(
            "document_role IN ('lecture', 'textbook', 'syllabus', 'other')",
            name="ck_documents_document_role",
        ),
        CheckConstraint(
            "notebook_sync_status IN ('PENDING', 'SYNCED', 'FAILED')",
            name="ck_documents_notebook_sync_status",
        ),
    )


__all__ = [
    "Document",
]
