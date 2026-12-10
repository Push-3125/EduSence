"""Course NotebookLM mapping repository and SQLAlchemy model."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.notebook_mapping import CourseNotebookMapping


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
        """Atomically insert or retrieve mapping for (course_id, user_id) without check-then-act race (P5.7)."""
        bind = getattr(self.session, "bind", None)
        dialect_name = getattr(getattr(bind, "dialect", None), "name", "postgresql")
        insert_fn = sqlite_insert if dialect_name == "sqlite" else pg_insert
        stmt = (
            insert_fn(CourseNotebookMapping)
            .values(
                course_id=course_id,
                user_id=user_id,
                notebook_id=notebook_id,
                sync_status=sync_status,
            )
            .on_conflict_do_nothing(index_elements=["course_id"])
        )
        await self.session.execute(stmt)
        await self.session.flush()
        mapping = await self.get_by_course_id(course_id=course_id, user_id=user_id)
        assert mapping is not None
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
