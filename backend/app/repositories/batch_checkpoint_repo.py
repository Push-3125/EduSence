"""Repository & ORM model for resumable Map-Reduce summarization checkpoints (YC 2, Audit #1)."""

from __future__ import annotations

import inspect
import uuid
from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.batch_checkpoint import BatchJobCheckpoint


class BatchCheckpointRepository:
    """Persists per-batch Map-Reduce checkpoints with explicit commit durability (Audit #1)."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_by_job(self, job_id: uuid.UUID) -> list[BatchJobCheckpoint]:
        stmt = (
            select(BatchJobCheckpoint)
            .where(BatchJobCheckpoint.job_id == job_id)
            .order_by(BatchJobCheckpoint.batch_index.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def upsert_checkpoint(
        self,
        *,
        job_id: uuid.UUID,
        batch_index: int,
        total_batches: int,
        status: str,
        partial_result: dict[str, Any] | None = None,
        error_message: str | None = None,
        commit: bool = True,
    ) -> BatchJobCheckpoint:
        """Upsert a batch checkpoint and immediately commit so completed batches survive retries."""
        stmt = pg_insert(BatchJobCheckpoint).values(
            id=uuid.uuid4(),
            job_id=job_id,
            batch_index=batch_index,
            total_batches=total_batches,
            status=status,
            partial_result=partial_result,
            error_message=error_message,
        )
        upsert_stmt = stmt.on_conflict_do_update(
            index_elements=["job_id", "batch_index"],
            set_={
                "total_batches": stmt.excluded.total_batches,
                "status": stmt.excluded.status,
                "partial_result": stmt.excluded.partial_result,
                "error_message": stmt.excluded.error_message,
                "updated_at": func.now(),
            },
        ).returning(BatchJobCheckpoint)
        res = await self.session.execute(upsert_stmt)
        row = res.scalar_one()
        await self.session.flush()
        if commit and hasattr(self.session, "commit"):
            commit_res = self.session.commit()
            if inspect.isawaitable(commit_res):
                await commit_res
        return row


def get_batch_checkpoint_repo(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> BatchCheckpointRepository:
    """FastAPI dependency provider for BatchCheckpointRepository."""
    return BatchCheckpointRepository(session)


__all__ = [
    "BatchCheckpointRepository",
    "BatchJobCheckpoint",
    "get_batch_checkpoint_repo",
]
