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
from app.repositories.chapter_repo import assert_course_chapter_lock_held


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
        """Idempotently batch-upsert CLOs keyed by (course_id, code) in a single query per batch (P5.5 [M5])."""
        records: list[dict[str, Any]] = []
        seen_codes: set[str] = set()
        for item in items:
            code = str(item.get("code") or "").strip()[:50]
            desc = str(item.get("description") or "").strip()
            if not code or not desc or code.lower() in seen_codes:
                continue
            seen_codes.add(code.lower())
            records.append(
                {
                    "id": uuid.uuid4(),
                    "course_id": course_id,
                    "user_id": user_id,
                    "code": code,
                    "description": desc,
                    "source": source,
                }
            )
        if not records:
            return []

        results: list[CourseCLO] = []
        batch_size = 200
        for i in range(0, len(records), batch_size):
            batch = records[i : i + batch_size]
            stmt = pg_insert(CourseCLO).values(batch)
            upsert_stmt = stmt.on_conflict_do_update(
                index_elements=["course_id", "code"],
                set_={
                    "description": stmt.excluded.description,
                    "source": stmt.excluded.source,
                    "updated_at": func.now(),
                },
            ).returning(CourseCLO)
            res = await self.session.execute(upsert_stmt)
            results.extend(res.scalars().all())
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
        assert_course_chapter_lock_held(self.session, course_id)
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

    async def replace_chapters_clos_bulk(
        self,
        chapter_to_clo_ids: dict[uuid.UUID, list[uuid.UUID]],
        course_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> dict[uuid.UUID, list[CourseCLO]]:
        """Batch-replace CLO mappings for multiple chapters in 1 SELECT + 1 DELETE + bulk INSERT (P5.5)."""
        assert_course_chapter_lock_held(self.session, course_id)
        if not chapter_to_clo_ids:
            return {}
        all_clo_ids = list(
            dict.fromkeys(cid for ids in chapter_to_clo_ids.values() for cid in ids)
        )
        valid_clos = await self.list_by_ids(
            clo_ids=all_clo_ids,
            course_id=course_id,
            user_id=user_id,
        )
        valid_by_id = {c.id: c for c in valid_clos}

        chapter_ids = list(chapter_to_clo_ids.keys())
        await self.session.execute(
            delete(ChapterCLOMapping).where(ChapterCLOMapping.chapter_id.in_(chapter_ids))
        )
        new_mappings: list[ChapterCLOMapping] = []
        resolved: dict[uuid.UUID, list[CourseCLO]] = {}
        for ch_id, requested_ids in chapter_to_clo_ids.items():
            matched: list[CourseCLO] = []
            seen: set[uuid.UUID] = set()
            for cid in requested_ids:
                if cid in valid_by_id and cid not in seen:
                    seen.add(cid)
                    matched.append(valid_by_id[cid])
                    new_mappings.append(ChapterCLOMapping(chapter_id=ch_id, clo_id=cid))
            resolved[ch_id] = matched
        if new_mappings:
            self.session.add_all(new_mappings)
        await self.session.flush()
        return resolved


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
