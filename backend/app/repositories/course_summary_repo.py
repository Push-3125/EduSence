"""Course summary repository and SQLAlchemy model for course-level synthesis (NotebookLM style)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
    select,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, get_db
from app.repositories.course_repo import Course
from app.repositories.user_repo import User


class CourseSummary(Base):
    """Course summary model representing course_summaries table."""

    __tablename__ = "course_summaries"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("courses.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    overview: Mapped[str] = mapped_column(Text, nullable=False)
    chapters: Mapped[Any] = mapped_column(JSONB, server_default="[]", default=list, nullable=False)
    key_concepts: Mapped[Any] = mapped_column(JSONB, server_default="[]", default=list, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), server_default="completed", default="completed", nullable=False
    )
    model_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    source_document_ids: Mapped[Any] = mapped_column(
        JSONB, server_default="[]", default=list, nullable=False
    )
    is_edited: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )
    clo_ids: Mapped[list[Any]] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb"), nullable=False
    )
    summary_scope_mode: Mapped[str] = mapped_column(
        String(30),
        default="document_outline",
        server_default="document_outline",
        nullable=False,
    )
    cluster_summary: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB,
        nullable=True,
        default=None,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    course: Mapped[Course] = relationship("Course", lazy="select")
    user: Mapped[User] = relationship("User", lazy="select")

    __table_args__ = (
        UniqueConstraint("course_id", name="uq_course_summaries_course"),
        CheckConstraint(
            "status IN ('pending', 'processing', 'completed', 'failed')",
            name="ck_course_summaries_status",
        ),
        CheckConstraint(
            "summary_scope_mode IN ('chapter_current', 'chapter_cluster', 'document_outline')",
            name="ck_course_summaries_scope_mode",
        ),
        Index("idx_course_summaries_user_id", "user_id"),
        Index("idx_course_summaries_course_id", "course_id"),
    )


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
    clo_ids: list[str] | None = None
    clo_codes: list[str] | None = None
    summary_scope_mode: str = "document_outline"
    cluster_summary: dict[str, Any] | None = None

    @classmethod
    def from_orm(
        cls,
        summary: CourseSummary,
        *,
        clo_codes: list[str] | None = None,
    ) -> CourseSummaryDTO:
        raw_clo_ids = getattr(summary, "clo_ids", None)
        resolved_clo_ids = [str(cid) for cid in raw_clo_ids] if isinstance(raw_clo_ids, list) else []
        raw_scope = getattr(summary, "summary_scope_mode", None)
        resolved_scope = (
            raw_scope
            if isinstance(raw_scope, str)
            and raw_scope in ("chapter_current", "chapter_cluster", "document_outline")
            else "document_outline"
        )
        raw_cluster = getattr(summary, "cluster_summary", None)
        resolved_cluster = dict(raw_cluster) if isinstance(raw_cluster, dict) else None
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
            is_edited=bool(getattr(summary, "is_edited", False) or False),
            clo_ids=resolved_clo_ids,
            clo_codes=list(clo_codes) if clo_codes is not None else [],
            summary_scope_mode=resolved_scope,
            cluster_summary=resolved_cluster,
            created_at=summary.created_at,
            updated_at=summary.updated_at,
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

    async def update_overview_content(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        content: str,
    ) -> CourseSummary | None:
        """Overwrite course summary overview directly and mark is_edited=True (YC 1)."""
        existing = await self.get_by_course_id(course_id=course_id, user_id=user_id)
        if not existing:
            return None
        existing.overview = content
        existing.is_edited = True
        existing.updated_at = datetime.now(UTC)
        await self.session.flush()
        return existing

    async def update_cluster_summary(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        cluster_summary: dict[str, Any] | None,
    ) -> CourseSummary | None:
        """Persist chapter_cluster synthesis separately without overwriting document_outline overview."""
        existing = await self.get_by_course_id(course_id=course_id, user_id=user_id)
        if not existing:
            return None
        existing.cluster_summary = cluster_summary
        existing.updated_at = datetime.now(UTC)
        await self.session.flush()
        return existing

    async def update_cluster_overview_content(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        content: str,
    ) -> CourseSummary | None:
        """Inline-edit cluster_summary.overview directly and mark cluster is_edited=True (YC 1)."""
        existing = await self.get_by_course_id(course_id=course_id, user_id=user_id)
        if not existing:
            return None
        now = datetime.now(UTC)
        base = dict(existing.cluster_summary) if isinstance(existing.cluster_summary, dict) else {}
        base["overview"] = content
        base["is_edited"] = True
        base["updated_at"] = now.isoformat()
        existing.cluster_summary = base
        existing.updated_at = now
        await self.session.flush()
        return existing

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
        cluster_summary: dict[str, Any] | None = None,
        preserve_cluster_summary: bool = True,
    ) -> CourseSummary:
        """Create or update course summary record."""
        clean_clo_ids = [str(cid) for cid in (clo_ids or [])]
        existing = await self.get_by_course_id(course_id=course_id, user_id=user_id)
        if existing:
            existing.overview = overview
            existing.chapters = chapters
            existing.key_concepts = key_concepts
            existing.source_document_ids = [str(d) for d in source_document_ids]
            existing.model_name = model_name
            existing.status = status
            existing.is_edited = is_edited
            existing.clo_ids = clean_clo_ids
            existing.summary_scope_mode = summary_scope_mode
            if cluster_summary is not None or not preserve_cluster_summary:
                existing.cluster_summary = cluster_summary
            existing.updated_at = datetime.now(UTC)
            await self.session.flush()
            return existing

        bind = self.session.get_bind() if hasattr(self.session, "get_bind") else None
        if bind is not None and getattr(bind.dialect, "name", None) == "postgresql":
            from sqlalchemy.dialects.postgresql import insert as pg_insert

            conflict_set: dict[str, Any] = {
                "user_id": user_id,
                "overview": overview,
                "chapters": chapters,
                "key_concepts": key_concepts,
                "source_document_ids": [str(d) for d in source_document_ids],
                "model_name": model_name,
                "status": status,
                "is_edited": is_edited,
                "clo_ids": clean_clo_ids,
                "summary_scope_mode": summary_scope_mode,
                "updated_at": datetime.now(UTC),
            }
            if cluster_summary is not None or not preserve_cluster_summary:
                conflict_set["cluster_summary"] = cluster_summary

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
                    clo_ids=clean_clo_ids,
                    summary_scope_mode=summary_scope_mode,
                    cluster_summary=cluster_summary,
                )
                .on_conflict_do_update(
                    constraint="uq_course_summaries_course",
                    set_=conflict_set,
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
            clo_ids=clean_clo_ids,
            summary_scope_mode=summary_scope_mode,
            cluster_summary=cluster_summary,
        )
        self.session.add(summary)
        await self.session.flush()
        return summary


def get_course_summary_repo(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> CourseSummaryRepository:
    """FastAPI dependency provider for CourseSummaryRepository."""
    return CourseSummaryRepository(session)


class CourseSummarySession(Base):
    """Document-scoped summary session model representing course_summary_sessions table."""

    __tablename__ = "course_summary_sessions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("courses.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    selected_document_ids: Mapped[list[Any]] = mapped_column(
        JSONB, server_default=text("'[]'::jsonb"), default=list, nullable=False
    )
    summary_scope_mode: Mapped[str] = mapped_column(
        String(30),
        default="document_outline",
        server_default="document_outline",
        nullable=False,
    )
    chapter_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("course_chapters.id", ondelete="SET NULL"),
        nullable=True,
    )
    chapter_ids: Mapped[list[Any]] = mapped_column(
        JSONB, server_default=text("'[]'::jsonb"), default=list, nullable=False
    )
    overview: Mapped[str] = mapped_column(Text, nullable=False)
    chapters: Mapped[list[Any]] = mapped_column(
        JSONB, server_default=text("'[]'::jsonb"), default=list, nullable=False
    )
    key_concepts: Mapped[list[Any]] = mapped_column(
        JSONB, server_default=text("'[]'::jsonb"), default=list, nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(20), server_default="completed", default="completed", nullable=False
    )
    model_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    is_edited: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )
    clo_ids: Mapped[list[Any]] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    course: Mapped[Course] = relationship("Course", lazy="select")
    user: Mapped[User] = relationship("User", lazy="select")

    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'processing', 'completed', 'failed')",
            name="ck_course_summary_sessions_status",
        ),
        CheckConstraint(
            "summary_scope_mode IN ('chapter_current', 'chapter_cluster', 'document_outline')",
            name="ck_course_summary_sessions_scope_mode",
        ),
        Index(
            "idx_course_summary_sessions_course_created",
            "course_id",
            text("created_at DESC"),
        ),
        Index("idx_course_summary_sessions_user_course", "user_id", "course_id"),
    )


@dataclass
class CourseSummarySessionDTO:
    """Decoupled domain DTO for a document-scoped course summary session."""

    id: uuid.UUID
    course_id: uuid.UUID
    user_id: uuid.UUID
    title: str
    selected_document_ids: list[str]
    selected_document_titles: list[str]
    summary_scope_mode: str
    chapter_id: uuid.UUID | None
    chapter_ids: list[str]
    overview: str
    chapters: list[dict[str, Any]]
    key_concepts: list[dict[str, Any]]
    status: str
    model_name: str | None
    is_edited: bool
    clo_ids: list[str]
    clo_codes: list[str]
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_orm(
        cls,
        sess: CourseSummarySession,
        *,
        clo_codes: list[str] | None = None,
        document_titles_map: dict[str, str] | None = None,
    ) -> CourseSummarySessionDTO:
        raw_doc_ids = [str(d) for d in (getattr(sess, "selected_document_ids", None) or [])]
        doc_titles = (
            [document_titles_map[d] for d in raw_doc_ids if d in document_titles_map]
            if document_titles_map
            else []
        )
        raw_clo_ids = [str(c) for c in (getattr(sess, "clo_ids", None) or [])]
        raw_ch_ids = [str(c) for c in (getattr(sess, "chapter_ids", None) or [])]
        raw_scope = getattr(sess, "summary_scope_mode", None)
        resolved_scope = (
            raw_scope
            if isinstance(raw_scope, str)
            and raw_scope in ("chapter_current", "chapter_cluster", "document_outline")
            else "document_outline"
        )
        return cls(
            id=sess.id,
            course_id=sess.course_id,
            user_id=sess.user_id,
            title=sess.title,
            selected_document_ids=raw_doc_ids,
            selected_document_titles=doc_titles,
            summary_scope_mode=resolved_scope,
            chapter_id=getattr(sess, "chapter_id", None),
            chapter_ids=raw_ch_ids,
            overview=sess.overview,
            chapters=list(sess.chapters or []),
            key_concepts=list(sess.key_concepts or []),
            status=sess.status,
            model_name=sess.model_name,
            is_edited=bool(getattr(sess, "is_edited", False) or False),
            clo_ids=raw_clo_ids,
            clo_codes=list(clo_codes) if clo_codes is not None else [],
            created_at=sess.created_at,
            updated_at=sess.updated_at,
        )


class CourseSummarySessionRepository:
    """Repository handling persistence for document-scoped course summary sessions."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_by_course(
        self, course_id: uuid.UUID, user_id: uuid.UUID
    ) -> list[CourseSummarySession]:
        """List all summary sessions for a course newest first, enforcing tenant isolation."""
        stmt = (
            select(CourseSummarySession)
            .where(
                CourseSummarySession.course_id == course_id,
                CourseSummarySession.user_id == user_id,
            )
            .order_by(CourseSummarySession.created_at.desc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_by_id(
        self, session_id: uuid.UUID, course_id: uuid.UUID, user_id: uuid.UUID
    ) -> CourseSummarySession | None:
        """Fetch a single summary session strictly scoped to (session_id, course_id, user_id)."""
        stmt = select(CourseSummarySession).where(
            CourseSummarySession.id == session_id,
            CourseSummarySession.course_id == course_id,
            CourseSummarySession.user_id == user_id,
        )
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def get_latest_edited_for_course(
        self, course_id: uuid.UUID, user_id: uuid.UUID
    ) -> CourseSummarySession | None:
        """Fetch the most recently updated hand-edited session for downstream question sync."""
        stmt = (
            select(CourseSummarySession)
            .where(
                CourseSummarySession.course_id == course_id,
                CourseSummarySession.user_id == user_id,
                CourseSummarySession.is_edited.is_(True),
            )
            .order_by(CourseSummarySession.updated_at.desc())
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def create_session(
        self,
        *,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        title: str,
        selected_document_ids: list[uuid.UUID],
        summary_scope_mode: str,
        overview: str,
        chapters: list[dict[str, Any]],
        key_concepts: list[dict[str, Any]],
        chapter_id: uuid.UUID | None = None,
        chapter_ids: list[uuid.UUID] | None = None,
        model_name: str | None = None,
        status: str = "completed",
        is_edited: bool = False,
        clo_ids: list[str] | None = None,
    ) -> CourseSummarySession:
        """Create a new summary session."""
        now = datetime.now(UTC)
        record = CourseSummarySession(
            course_id=course_id,
            user_id=user_id,
            title=title[:255],
            selected_document_ids=[str(d) for d in selected_document_ids],
            summary_scope_mode=summary_scope_mode,
            chapter_id=chapter_id,
            chapter_ids=[str(c) for c in (chapter_ids or [])],
            overview=overview,
            chapters=chapters,
            key_concepts=key_concepts,
            status=status,
            model_name=model_name,
            is_edited=is_edited,
            clo_ids=[str(c) for c in (clo_ids or [])],
            created_at=now,
            updated_at=now,
        )
        self.session.add(record)
        await self.session.flush()
        return record

    async def update_session(
        self,
        sess: CourseSummarySession,
        *,
        title: str | None = None,
        selected_document_ids: list[uuid.UUID] | None = None,
        summary_scope_mode: str | None = None,
        chapter_id: uuid.UUID | None = None,
        chapter_ids: list[uuid.UUID] | None = None,
        overview: str | None = None,
        chapters: list[dict[str, Any]] | None = None,
        key_concepts: list[dict[str, Any]] | None = None,
        model_name: str | None = None,
        status: str | None = None,
        is_edited: bool | None = None,
        clo_ids: list[str] | None = None,
    ) -> CourseSummarySession:
        """Update fields of an existing summary session (e.g. re-run YC 4 mode inside session)."""
        if title is not None:
            sess.title = title[:255]
        if selected_document_ids is not None:
            sess.selected_document_ids = [str(d) for d in selected_document_ids]
        if summary_scope_mode is not None:
            sess.summary_scope_mode = summary_scope_mode
        sess.chapter_id = chapter_id
        if chapter_ids is not None:
            sess.chapter_ids = [str(c) for c in chapter_ids]
        if overview is not None:
            sess.overview = overview
        if chapters is not None:
            sess.chapters = chapters
        if key_concepts is not None:
            sess.key_concepts = key_concepts
        if model_name is not None:
            sess.model_name = model_name
        if status is not None:
            sess.status = status
        if is_edited is not None:
            sess.is_edited = is_edited
        if clo_ids is not None:
            sess.clo_ids = [str(c) for c in clo_ids]
        sess.updated_at = datetime.now(UTC)
        await self.session.flush()
        return sess

    async def update_session_content(
        self,
        *,
        session_id: uuid.UUID,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        content: str,
        title: str | None = None,
    ) -> CourseSummarySession | None:
        """Inline-edit a session's summary overview and mark is_edited=True (YC 1)."""
        existing = await self.get_by_id(
            session_id=session_id,
            course_id=course_id,
            user_id=user_id,
        )
        if not existing:
            return None
        existing.overview = content
        if title is not None and title.strip():
            existing.title = title.strip()[:255]
        existing.is_edited = True
        existing.updated_at = datetime.now(UTC)
        await self.session.flush()
        return existing

    async def delete_session(
        self,
        *,
        session_id: uuid.UUID,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> bool:
        """Delete a summary session strictly scoped to owner & course."""
        existing = await self.get_by_id(
            session_id=session_id,
            course_id=course_id,
            user_id=user_id,
        )
        if not existing:
            return False
        await self.session.delete(existing)
        await self.session.flush()
        return True


def get_course_summary_session_repo(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> CourseSummarySessionRepository:
    """FastAPI dependency provider for CourseSummarySessionRepository."""
    return CourseSummarySessionRepository(session)


__all__ = [
    "CourseSummary",
    "CourseSummaryDTO",
    "CourseSummaryRepository",
    "CourseSummarySession",
    "CourseSummarySessionDTO",
    "CourseSummarySessionRepository",
    "get_course_summary_repo",
    "get_course_summary_session_repo",
]
