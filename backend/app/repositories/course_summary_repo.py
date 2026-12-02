"""Course summary repository and SQLAlchemy model for course-level synthesis (NotebookLM style)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.course_summary import CourseSummary


@dataclass
class CourseSummaryDTO:
    """Decoupled domain DTO for course summaries."""

    id: uuid.UUID
    course_id: uuid.UUID
    user_id: uuid.UUID
    overview: str
    chapters: list[dict[str, Any]]
    key_concepts: list[dict[str, Any]]
    status: str
    model_name: str | None
    source_document_ids: list[str]
    created_at: datetime
    updated_at: datetime
    is_edited: bool = False
    clo_ids: list[str] = field(default_factory=list)
    summary_scope_mode: str = "document_outline"

    @classmethod
    def from_orm(cls, summary: CourseSummary) -> CourseSummaryDTO:
        return cls(
            id=summary.id,
            course_id=summary.course_id,
            user_id=summary.user_id,
            overview=summary.overview,
            chapters=summary.chapters or [],
            key_concepts=summary.key_concepts or [],
            status=summary.status,
            model_name=summary.model_name,
            source_document_ids=[str(doc_id) for doc_id in (summary.source_document_ids or [])],
            created_at=summary.created_at,
            updated_at=summary.updated_at,
            is_edited=bool(getattr(summary, "is_edited", False)),
            clo_ids=[str(c) for c in (getattr(summary, "clo_ids", None) or [])],
            summary_scope_mode=getattr(summary, "summary_scope_mode", None) or "document_outline",
        )


class CourseSummaryRepository:
    """Repository handling persistence operations for course summaries."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_course_id(
        self, course_id: uuid.UUID, user_id: uuid.UUID
    ) -> CourseSummary | None:
        """Get course summary enforcing tenant isolation."""
        stmt = select(CourseSummary).where(
            CourseSummary.course_id == course_id,
            CourseSummary.user_id == user_id,
        )
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def upsert_summary(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        overview: str,
        chapters: list[dict[str, Any]],
        key_concepts: list[dict[str, Any]],
        source_document_ids: list[uuid.UUID],
        model_name: str | None = None,
        status: str = "completed",
        is_edited: bool = False,
        clo_ids: list[str] | None = None,
        summary_scope_mode: str = "document_outline",
    ) -> CourseSummary:
        """Create or update course summary record."""
        existing = await self.get_by_course_id(course_id=course_id, user_id=user_id)
        if existing:
            existing.overview = overview
            existing.chapters = chapters
            existing.key_concepts = key_concepts
            existing.source_document_ids = [str(d) for d in source_document_ids]
            existing.model_name = model_name
            existing.status = status
            existing.is_edited = is_edited
            if clo_ids is not None:
                existing.clo_ids = clo_ids
            existing.summary_scope_mode = summary_scope_mode
            existing.updated_at = datetime.now(UTC)
            await self.session.flush()
            return existing

        bind = self.session.get_bind() if hasattr(self.session, "get_bind") else None
        if bind is not None and getattr(bind.dialect, "name", None) == "postgresql":
            from sqlalchemy.dialects.postgresql import insert as pg_insert

            stmt = (
                pg_insert(CourseSummary)
                .values(
                    course_id=course_id,
                    user_id=user_id,
                    overview=overview,
                    chapters=chapters,
                    key_concepts=key_concepts,
                    source_document_ids=[str(d) for d in source_document_ids],
                    model_name=model_name,
                    status=status,
                    is_edited=is_edited,
                    clo_ids=clo_ids if clo_ids is not None else [],
                    summary_scope_mode=summary_scope_mode,
                )
                .on_conflict_do_update(
                    constraint="uq_course_summaries_course",
                    set_={
                        "user_id": user_id,
                        "overview": overview,
                        "chapters": chapters,
                        "key_concepts": key_concepts,
                        "source_document_ids": [str(d) for d in source_document_ids],
                        "model_name": model_name,
                        "status": status,
                        "is_edited": is_edited,
                        "clo_ids": clo_ids if clo_ids is not None else [],
                        "summary_scope_mode": summary_scope_mode,
                        "updated_at": datetime.now(UTC),
                    },
                )
                .returning(CourseSummary)
            )
            result = await self.session.execute(stmt)
            return result.scalar_one()

        summary = CourseSummary(
            course_id=course_id,
            user_id=user_id,
            overview=overview,
            chapters=chapters,
            key_concepts=key_concepts,
            source_document_ids=[str(d) for d in source_document_ids],
            model_name=model_name,
            status=status,
            is_edited=is_edited,
            clo_ids=clo_ids if clo_ids is not None else [],
            summary_scope_mode=summary_scope_mode,
        )
        self.session.add(summary)
        await self.session.flush()
        return summary

    async def update_summary(
        self,
        summary: CourseSummary,
        *,
        overview: str | None = None,
        chapters: list[dict[str, Any]] | None = None,
        key_concepts: list[dict[str, Any]] | None = None,
        is_edited: bool | None = None,
        clo_ids: list[str] | None = None,
        summary_scope_mode: str | None = None,
    ) -> CourseSummary:
        """Partially update an existing course summary inline (YC 1)."""
        if overview is not None:
            summary.overview = overview
        if chapters is not None:
            summary.chapters = chapters
        if key_concepts is not None:
            summary.key_concepts = key_concepts
        if is_edited is not None:
            summary.is_edited = is_edited
        if clo_ids is not None:
            summary.clo_ids = clo_ids
        if summary_scope_mode is not None:
            summary.summary_scope_mode = summary_scope_mode
        summary.updated_at = datetime.now(UTC)
        await self.session.flush()
        return summary


def get_course_summary_repo(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> CourseSummaryRepository:
    """FastAPI dependency provider for CourseSummaryRepository."""
    return CourseSummaryRepository(session)


__all__ = [
    "CourseSummary",
    "CourseSummaryDTO",
    "CourseSummaryRepository",
    "get_course_summary_repo",
]
