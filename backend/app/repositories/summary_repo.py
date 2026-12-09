"""Document summary repository and SQLAlchemy model (TASK-M5-01 / US 2.14).

Adheres strictly to:
- Invariant 2: Repositories encapsulate database operations.
- Invariant 6: Strict tenant isolation. Every query and operation filters by user_id.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.summary import DocumentSummary


class SummaryRepository:
    """Repository handling database operations for DocumentSummary model."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_summary(
        self,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
        summary_type: str,
        content: str,
        model_name: str | None = None,
        is_edited: bool = False,
        clo_ids: list[str] | None = None,
        summary_scope_mode: str = "document_outline",
    ) -> DocumentSummary:
        """Create and persist a new document summary."""
        summary = DocumentSummary(
            document_id=document_id,
            user_id=user_id,
            summary_type=summary_type,
            content=content,
            model_name=model_name,
            is_edited=is_edited,
            clo_ids=clo_ids if clo_ids is not None else [],
            summary_scope_mode=summary_scope_mode,
        )
        self.session.add(summary)
        await self.session.flush()
        return summary

    async def update_summary(
        self,
        summary: DocumentSummary,
        *,
        content: str | None = None,
        is_edited: bool | None = None,
        clo_ids: list[str] | None = None,
        summary_scope_mode: str | None = None,
    ) -> DocumentSummary:
        """Update an existing document summary inline (YC 1)."""
        if content is not None:
            summary.content = content
        if is_edited is not None:
            summary.is_edited = is_edited
        if clo_ids is not None:
            summary.clo_ids = clo_ids
        if summary_scope_mode is not None:
            summary.summary_scope_mode = summary_scope_mode
        summary.updated_at = datetime.now(UTC)
        await self.session.flush()
        return summary

    async def get_summary(
        self,
        user_id: uuid.UUID,
        summary_id: uuid.UUID,
    ) -> DocumentSummary | None:
        """Fetch summary by ID ensuring strict tenant isolation.

        Args:
            user_id: Authenticated student UUID.
            summary_id: Summary UUID.

        Returns:
            DocumentSummary instance if found and owned by user_id, else None.
        """
        stmt = select(DocumentSummary).where(
            DocumentSummary.id == summary_id,
            DocumentSummary.user_id == user_id,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_summaries_by_document(
        self,
        user_id: uuid.UUID,
        document_id: uuid.UUID,
    ) -> list[DocumentSummary]:
        """List all summaries for a specific document scoped to authenticated user.

        Args:
            user_id: Authenticated student UUID.
            document_id: Document UUID.

        Returns:
            List of DocumentSummary instances ordered by created_at descending.
        """
        stmt = (
            select(DocumentSummary)
            .where(
                DocumentSummary.document_id == document_id,
                DocumentSummary.user_id == user_id,
            )
            .order_by(DocumentSummary.created_at.desc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def delete_summary(
        self,
        user_id: uuid.UUID,
        summary_id: uuid.UUID,
    ) -> bool:
        """Delete summary by ID ensuring strict tenant isolation.

        Args:
            user_id: Authenticated student UUID.
            summary_id: Summary UUID.

        Returns:
            True if deleted, False if not found or unauthorized.
        """
        summary = await self.get_summary(user_id=user_id, summary_id=summary_id)
        if not summary:
            return False
        await self.session.delete(summary)
        await self.session.flush()
        return True


async def get_summary_repo(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> SummaryRepository:
    """FastAPI dependency provider for SummaryRepository."""
    return SummaryRepository(session)
