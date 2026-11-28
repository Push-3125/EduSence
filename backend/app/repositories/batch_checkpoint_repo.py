"""Repository & ORM model for resumable Map-Reduce batch checkpoints (YC 2)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    select,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, get_db


class BatchJobCheckpoint(Base):
    """Stores per-batch Map-Reduce intermediate outputs so interrupted jobs resume from batch k."""

    __tablename__ = "batch_job_checkpoints"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("background_jobs.id", ondelete="CASCADE"),
        nullable=False,
    )
    batch_index: Mapped[int] = mapped_column(Integer, nullable=False)
    total_batches: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    partial_result: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("job_id", "batch_index", name="uq_batch_checkpoint_job_idx"),
        Index("idx_batch_job_checkpoints_job_id", "job_id"),
        CheckConstraint(
            "status IN ('pending', 'processing', 'completed', 'failed')",
            name="ck_batch_job_checkpoints_status",
        ),
        CheckConstraint(
            "batch_index >= 0 AND total_batches > 0",
            name="ck_batch_job_checkpoints_bounds",
        ),
    )


class BatchCheckpointRepository:
    """Persistence operations for Map-Reduce batch checkpoints."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def upsert_checkpoint(
        self,
        *,
        job_id: uuid.UUID,
        batch_index: int,
        total_batches: int,
        status: str,
        partial_result: dict[str, Any] | None = None,
        error_message: str | None = None,
    ) -> BatchJobCheckpoint:
        """Idempotently create or update a batch checkpoint."""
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
        await self.session.flush()
        return res.scalar_one()

    async def list_checkpoints(self, job_id: uuid.UUID) -> list[BatchJobCheckpoint]:
        """List all checkpoints for a job ordered by batch_index."""
        stmt = (
            select(BatchJobCheckpoint)
            .where(BatchJobCheckpoint.job_id == job_id)
            .order_by(BatchJobCheckpoint.batch_index.asc())
        )
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def get_completed_map(self, job_id: uuid.UUID) -> dict[int, dict[str, Any]]:
        """Return mapping of completed batch_index -> partial_result for resume."""
        rows = await self.list_checkpoints(job_id)
        return {
            r.batch_index: (r.partial_result or {})
            for r in rows
            if r.status == "completed" and r.partial_result is not None
        }


async def get_batch_checkpoint_repo(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> BatchCheckpointRepository:
    return BatchCheckpointRepository(session=session)
