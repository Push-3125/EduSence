"""Repository and SQLAlchemy ORM models for Course CLOs & Chapter-CLO Mappings (YC 5)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.clo import ChapterCLOMapping, CourseCLO


class CLORepository:
    """Repository handling CRUD and chapter mappings for CourseCLO."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_by_course(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> list[CourseCLO]:
        stmt = (
            select(CourseCLO)
            .where(CourseCLO.course_id == course_id, CourseCLO.user_id == user_id)
            .order_by(CourseCLO.code.asc(), CourseCLO.created_at.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_by_id(
        self,
        clo_id: uuid.UUID,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> CourseCLO | None:
        stmt = select(CourseCLO).where(
            CourseCLO.id == clo_id,
            CourseCLO.course_id == course_id,
            CourseCLO.user_id == user_id,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_code(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        code: str,
    ) -> CourseCLO | None:
        stmt = select(CourseCLO).where(
            CourseCLO.course_id == course_id,
            CourseCLO.user_id == user_id,
            func.lower(CourseCLO.code) == code.strip().lower(),
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_ids(
        self,
        clo_ids: list[uuid.UUID],
        course_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> list[CourseCLO]:
        if not clo_ids:
            return []
        stmt = (
            select(CourseCLO)
            .where(
                CourseCLO.id.in_(clo_ids),
                CourseCLO.course_id == course_id,
                CourseCLO.user_id == user_id,
            )
            .order_by(CourseCLO.code.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        code: str,
        description: str,
        source: str = "manual",
    ) -> CourseCLO:
        clo = CourseCLO(
            course_id=course_id,
            user_id=user_id,
            code=code.strip()[:50],
            description=description.strip(),
            source=source,
        )
        self.session.add(clo)
        await self.session.flush()
        return clo

    async def upsert_bulk(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        items: list[dict[str, str]],
        source: str = "syllabus_ai",
    ) -> list[CourseCLO]:
        """Idempotently insert or update CLOs keyed by (course_id, code)."""
        results: list[CourseCLO] = []
        seen_codes: set[str] = set()
        for item in items:
            code = str(item.get("code") or "").strip()[:50]
            desc = str(item.get("description") or "").strip()
            if not code or not desc or code.lower() in seen_codes:
                continue
            seen_codes.add(code.lower())
            stmt = pg_insert(CourseCLO).values(
                id=uuid.uuid4(),
                course_id=course_id,
                user_id=user_id,
                code=code,
                description=desc,
                source=source,
            )
            upsert_stmt = stmt.on_conflict_do_update(
                index_elements=["course_id", "code"],
                set_={
                    "description": stmt.excluded.description,
                    "source": stmt.excluded.source,
                    "updated_at": func.now(),
                },
            ).returning(CourseCLO)
            res = await self.session.execute(upsert_stmt)
            results.append(res.scalar_one())
        await self.session.flush()
        return results

    async def update(self, clo: CourseCLO, **kwargs: Any) -> CourseCLO:
        allowed = {"code", "description", "source"}
        for key, value in kwargs.items():
            if key in allowed and value is not None:
                setattr(clo, key, str(value).strip())
        clo.updated_at = datetime.now(UTC)
        await self.session.flush()
        return clo

    async def delete(self, clo: CourseCLO) -> None:
        await self.session.delete(clo)
        await self.session.flush()

    async def get_chapter_clos(
        self,
        chapter_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> list[CourseCLO]:
        stmt = (
            select(CourseCLO)
            .join(ChapterCLOMapping, ChapterCLOMapping.clo_id == CourseCLO.id)
            .where(
                ChapterCLOMapping.chapter_id == chapter_id,
                CourseCLO.user_id == user_id,
            )
            .order_by(CourseCLO.code.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_clos_by_chapter_ids(
        self,
        chapter_ids: list[uuid.UUID],
        user_id: uuid.UUID,
    ) -> dict[uuid.UUID, list[CourseCLO]]:
        """Batch fetch CLOs mapped to multiple chapters (eliminates N+1 queries)."""
        mapping: dict[uuid.UUID, list[CourseCLO]] = {cid: [] for cid in chapter_ids}
        if not chapter_ids:
            return mapping
        stmt = (
            select(ChapterCLOMapping.chapter_id, CourseCLO)
            .join(CourseCLO, ChapterCLOMapping.clo_id == CourseCLO.id)
            .where(
                ChapterCLOMapping.chapter_id.in_(chapter_ids),
                CourseCLO.user_id == user_id,
            )
            .order_by(CourseCLO.code.asc())
        )
        result = await self.session.execute(stmt)
        for ch_id, clo in result.all():
            mapping.setdefault(ch_id, []).append(clo)
        return mapping

    async def replace_chapter_clos(
        self,
        chapter_id: uuid.UUID,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        clo_ids: list[uuid.UUID],
    ) -> list[CourseCLO]:
        """Atomically replace CLO mappings for a chapter after verifying tenant ownership."""
        valid_clos = await self.list_by_ids(
            clo_ids=list(dict.fromkeys(clo_ids)),
            course_id=course_id,
            user_id=user_id,
        )
        await self.session.execute(
            delete(ChapterCLOMapping).where(ChapterCLOMapping.chapter_id == chapter_id)
        )
        for clo in valid_clos:
            self.session.add(ChapterCLOMapping(chapter_id=chapter_id, clo_id=clo.id))
        await self.session.flush()
        return valid_clos


def get_clo_repo(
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
