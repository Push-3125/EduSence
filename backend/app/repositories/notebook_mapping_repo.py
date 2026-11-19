"""Course NotebookLM mapping repository and SQLAlchemy model."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    delete,
    func,
    select,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, get_db
from app.repositories.course_repo import Course
from app.repositories.user_repo import User


class CourseNotebookMapping(Base):
    """Isolated 1-1 mapping between a course and a NotebookLM notebook."""

    __tablename__ = "course_notebook_mappings"

    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("courses.id", ondelete="CASCADE"),
        primary_key=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    notebook_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    sync_status: Mapped[str] = mapped_column(
        String(20), default="PENDING", server_default="PENDING", nullable=False
    )
    last_synced_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    course: Mapped[Course] = relationship("Course", lazy="select")
    user: Mapped[User] = relationship("User", lazy="select")

    __table_args__ = (
        UniqueConstraint("notebook_id", name="uq_course_notebook_mappings_notebook_id"),
        CheckConstraint(
            "sync_status IN ('PENDING', 'SYNCED', 'FAILED')",
            name="ck_course_notebook_mappings_sync_status",
        ),
    )


class NotebookMappingRepository:
    """Repository handling database operations for CourseNotebookMapping model."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_course_id(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> CourseNotebookMapping | None:
        """Fetch NotebookLM mapping for a course enforcing strict tenant isolation."""
        stmt = select(CourseNotebookMapping).where(
            CourseNotebookMapping.course_id == course_id,
            CourseNotebookMapping.user_id == user_id,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_or_create(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        notebook_id: str | None = None,
        sync_status: str = "PENDING",
    ) -> CourseNotebookMapping:
        """Return existing mapping for (course_id, user_id) or create a new PENDING record."""
        existing = await self.get_by_course_id(course_id=course_id, user_id=user_id)
        if existing is not None:
            return existing

        mapping = CourseNotebookMapping(
            course_id=course_id,
            user_id=user_id,
            notebook_id=notebook_id,
            sync_status=sync_status,
        )
        self.session.add(mapping)
        await self.session.flush()
        return mapping

    async def upsert_mapping(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        notebook_id: str | None = None,
        sync_status: str = "PENDING",
        last_synced_at: datetime | None = None,
        error_message: str | None = None,
    ) -> CourseNotebookMapping:
        """Idempotently insert or update the 1-1 course-to-notebook mapping."""
        values = {
            "course_id": course_id,
            "user_id": user_id,
            "notebook_id": notebook_id,
            "sync_status": sync_status,
            "last_synced_at": last_synced_at,
            "error_message": error_message,
        }
        insert_stmt = pg_insert(CourseNotebookMapping).values(values)
        upsert_stmt = insert_stmt.on_conflict_do_update(
            index_elements=["course_id"],
            set_={
                "notebook_id": func.coalesce(
                    insert_stmt.excluded.notebook_id,
                    CourseNotebookMapping.notebook_id,
                ),
                "sync_status": insert_stmt.excluded.sync_status,
                "last_synced_at": insert_stmt.excluded.last_synced_at,
                "error_message": insert_stmt.excluded.error_message,
                "updated_at": func.now(),
            },
        ).returning(CourseNotebookMapping)
        result = await self.session.execute(upsert_stmt)
        await self.session.flush()
        return result.scalar_one()

    async def update_sync_status(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        sync_status: str,
        notebook_id: str | None = None,
        last_synced_at: datetime | None = None,
        error_message: str | None = None,
    ) -> CourseNotebookMapping | None:
        """Update sync status and optional notebook_id/timestamp/error for an owned course."""
        mapping = await self.get_by_course_id(course_id=course_id, user_id=user_id)
        if mapping is None:
            return None
        mapping.sync_status = sync_status
        if notebook_id is not None:
            mapping.notebook_id = notebook_id
        if last_synced_at is not None:
            mapping.last_synced_at = last_synced_at
        mapping.error_message = error_message
        mapping.updated_at = datetime.now(UTC)
        await self.session.flush()
        return mapping

    async def delete_by_course_id(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> bool:
        """Delete the NotebookLM mapping for an owned course."""
        stmt = delete(CourseNotebookMapping).where(
            CourseNotebookMapping.course_id == course_id,
            CourseNotebookMapping.user_id == user_id,
        )
        result = await self.session.execute(stmt)
        await self.session.flush()
        return int(getattr(result, "rowcount", 0) or 0) > 0


def get_notebook_mapping_repo(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> NotebookMappingRepository:
    """FastAPI dependency provider for NotebookMappingRepository."""
    return NotebookMappingRepository(session)


__all__ = [
    "CourseNotebookMapping",
    "NotebookMappingRepository",
    "get_notebook_mapping_repo",
]
