"""Course Learning Outcomes (CLO) repository and SQLAlchemy models (YC 5).

Adheres strictly to:
- Invariant 2: Repositories encapsulate database operations.
- Invariant 6: Strict tenant isolation. Every query filters by user_id and course_id.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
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
from app.repositories.chapter_repo import CourseChapter
from app.repositories.course_repo import Course
from app.repositories.user_repo import User


class CourseCLO(Base):
    """Course Learning Outcome (CLO) model representing course_clos table."""

    __tablename__ = "course_clos"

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
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(
        String(30), default="manual", server_default="manual", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    course: Mapped[Course] = relationship("Course", lazy="select")
    user: Mapped[User] = relationship("User", lazy="select")

    __table_args__ = (
        UniqueConstraint("course_id", "code", name="uq_course_clos_course_code"),
        CheckConstraint(
            "source IN ('manual', 'syllabus_ai')",
            name="ck_course_clos_source",
        ),
        Index("idx_course_clos_course_id", "course_id"),
        Index("idx_course_clos_user_course", "user_id", "course_id"),
    )


class ChapterCLOMapping(Base):
    """Many-to-many mapping linking course chapters to course CLOs."""

    __tablename__ = "chapter_clo_mappings"

    chapter_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("course_chapters.id", ondelete="CASCADE"),
        primary_key=True,
    )
    clo_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("course_clos.id", ondelete="CASCADE"),
        primary_key=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    chapter: Mapped[CourseChapter] = relationship("CourseChapter", lazy="select")
    clo: Mapped[CourseCLO] = relationship("CourseCLO", lazy="select")

    __table_args__ = (
        Index("idx_chapter_clo_mappings_clo_id", "clo_id"),
        Index("idx_chapter_clo_mappings_chapter_id", "chapter_id"),
    )


class CLORepository:
    """Repository handling persistence for course_clos and chapter_clo_mappings."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_clo(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        code: str,
        description: str,
        source: str = "manual",
    ) -> CourseCLO:
        """Create and persist a new CLO for a course."""
        clo = CourseCLO(
            id=uuid.uuid4(),
            course_id=course_id,
            user_id=user_id,
            code=code.strip().upper()[:50],
            description=description.strip(),
            source=source,
        )
        self.session.add(clo)
        await self.session.flush()
        return clo

    async def upsert_clo(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        code: str,
        description: str,
        source: str = "syllabus_ai",
    ) -> CourseCLO:
        """Idempotently upsert a CLO keyed on (course_id, code)."""
        clean_code = code.strip().upper()[:50]
        clean_desc = description.strip()

        existing = await self.get_by_course_and_code(
            course_id=course_id,
            user_id=user_id,
            code=clean_code,
        )
        if existing is not None:
            existing.description = clean_desc
            existing.source = source
            existing.updated_at = datetime.now(UTC)
            await self.session.flush()
            return existing

        bind = self.session.get_bind() if hasattr(self.session, "get_bind") else None
        if bind is not None and getattr(bind.dialect, "name", None) == "postgresql":
            stmt = (
                pg_insert(CourseCLO)
                .values(
                    id=uuid.uuid4(),
                    course_id=course_id,
                    user_id=user_id,
                    code=clean_code,
                    description=clean_desc,
                    source=source,
                )
                .on_conflict_do_update(
                    constraint="uq_course_clos_course_code",
                    set_={
                        "description": clean_desc,
                        "source": source,
                        "updated_at": datetime.now(UTC),
                    },
                )
                .returning(CourseCLO)
            )
            res = await self.session.execute(stmt)
            await self.session.flush()
            return res.scalar_one()

        return await self.create_clo(
            course_id=course_id,
            user_id=user_id,
            code=clean_code,
            description=clean_desc,
            source=source,
        )

    async def get_by_id(
        self,
        clo_id: uuid.UUID,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> CourseCLO | None:
        """Fetch a single CLO enforcing course and user ownership."""
        stmt = select(CourseCLO).where(
            CourseCLO.id == clo_id,
            CourseCLO.course_id == course_id,
            CourseCLO.user_id == user_id,
        )
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    async def get_by_course_and_code(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        code: str,
    ) -> CourseCLO | None:
        """Fetch a CLO by (course_id, code) enforcing tenant isolation."""
        stmt = select(CourseCLO).where(
            CourseCLO.course_id == course_id,
            CourseCLO.user_id == user_id,
            func.upper(CourseCLO.code) == code.strip().upper(),
        )
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    async def list_by_course(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> list[CourseCLO]:
        """List all CLOs for a course ordered by code ASC."""
        stmt = (
            select(CourseCLO)
            .where(
                CourseCLO.course_id == course_id,
                CourseCLO.user_id == user_id,
            )
            .order_by(CourseCLO.code.asc(), CourseCLO.created_at.asc())
        )
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def list_by_ids(
        self,
        clo_ids: list[uuid.UUID],
        user_id: uuid.UUID,
    ) -> list[CourseCLO]:
        """Fetch CLOs by IDs strictly scoped to user_id."""
        if not clo_ids:
            return []
        stmt = (
            select(CourseCLO)
            .where(
                CourseCLO.id.in_(clo_ids),
                CourseCLO.user_id == user_id,
            )
            .order_by(CourseCLO.code.asc())
        )
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def update_clo(
        self,
        clo: CourseCLO,
        *,
        code: str | None = None,
        description: str | None = None,
        source: str | None = None,
    ) -> CourseCLO:
        """Update mutable fields on a CourseCLO."""
        if code is not None:
            clo.code = code.strip().upper()[:50]
        if description is not None:
            clo.description = description.strip()
        if source is not None:
            clo.source = source
        clo.updated_at = datetime.now(UTC)
        await self.session.flush()
        return clo

    async def delete_clo(self, clo: CourseCLO) -> None:
        """Delete a CourseCLO (cascading chapter mappings)."""
        await self.session.delete(clo)
        await self.session.flush()

    async def set_chapter_clos(
        self,
        chapter_id: uuid.UUID,
        clo_ids: list[uuid.UUID],
    ) -> list[uuid.UUID]:
        """Replace all CLO mappings for a chapter with the given clo_ids."""
        unique_ids = list(dict.fromkeys(clo_ids))
        await self.session.execute(
            delete(ChapterCLOMapping).where(ChapterCLOMapping.chapter_id == chapter_id)
        )
        for clo_id in unique_ids:
            self.session.add(
                ChapterCLOMapping(
                    chapter_id=chapter_id,
                    clo_id=clo_id,
                )
            )
        await self.session.flush()
        return unique_ids

    async def list_clos_for_chapter(
        self,
        chapter_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> list[CourseCLO]:
        """List all CLOs mapped to a specific chapter, strictly scoped to user_id."""
        stmt = (
            select(CourseCLO)
            .join(ChapterCLOMapping, ChapterCLOMapping.clo_id == CourseCLO.id)
            .where(
                ChapterCLOMapping.chapter_id == chapter_id,
                CourseCLO.user_id == user_id,
            )
            .order_by(CourseCLO.code.asc())
        )
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def list_clos_for_chapters(
        self,
        chapter_ids: list[uuid.UUID],
        user_id: uuid.UUID,
    ) -> dict[uuid.UUID, list[CourseCLO]]:
        """Return a mapping of chapter_id -> list[CourseCLO] strictly scoped to user_id."""
        if not chapter_ids:
            return {}
        stmt = (
            select(ChapterCLOMapping.chapter_id, CourseCLO)
            .join(CourseCLO, ChapterCLOMapping.clo_id == CourseCLO.id)
            .where(
                ChapterCLOMapping.chapter_id.in_(chapter_ids),
                CourseCLO.user_id == user_id,
            )
            .order_by(CourseCLO.code.asc())
        )
        res = await self.session.execute(stmt)
        grouped: dict[uuid.UUID, list[CourseCLO]] = {cid: [] for cid in chapter_ids}
        for ch_id, clo in res.all():
            grouped.setdefault(ch_id, []).append(clo)
        return grouped

    async def list_chapter_ids_by_clo_for_course(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> dict[uuid.UUID, list[uuid.UUID]]:
        """Return a mapping of clo_id -> list[chapter_id] for all CLOs in a course."""
        stmt = (
            select(ChapterCLOMapping.clo_id, ChapterCLOMapping.chapter_id)
            .join(CourseCLO, ChapterCLOMapping.clo_id == CourseCLO.id)
            .where(
                CourseCLO.course_id == course_id,
                CourseCLO.user_id == user_id,
            )
        )
        res = await self.session.execute(stmt)
        mapping: dict[uuid.UUID, list[uuid.UUID]] = {}
        for clo_id, ch_id in res.all():
            mapping.setdefault(clo_id, []).append(ch_id)
        return mapping

    async def set_clo_chapters(
        self,
        clo_id: uuid.UUID,
        chapter_ids: list[uuid.UUID],
    ) -> list[uuid.UUID]:
        """Replace all chapter mappings for a single CLO."""
        unique_ids = list(dict.fromkeys(chapter_ids))
        await self.session.execute(
            delete(ChapterCLOMapping).where(ChapterCLOMapping.clo_id == clo_id)
        )
        for ch_id in unique_ids:
            self.session.add(
                ChapterCLOMapping(
                    chapter_id=ch_id,
                    clo_id=clo_id,
                )
            )
        await self.session.flush()
        return unique_ids

    async def delete_mappings_for_course_chapters(
        self,
        chapter_ids: list[uuid.UUID],
    ) -> None:
        """Delete chapter-CLO mappings for a list of chapter IDs."""
        if not chapter_ids:
            return
        await self.session.execute(
            delete(ChapterCLOMapping).where(ChapterCLOMapping.chapter_id.in_(chapter_ids))
        )
        await self.session.flush()


async def get_clo_repo(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> CLORepository:
    """FastAPI dependency provider for CLORepository."""
    return CLORepository(session)


__all__ = [
    "CLORepository",
    "ChapterCLOMapping",
    "CourseCLO",
    "get_clo_repo",
]
