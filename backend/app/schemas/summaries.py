"""Pydantic request and response schemas for summaries API."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.jobs import JobDTO


class SummaryDTO(BaseModel):
    """Data Transfer Object representing a document summary."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_id: uuid.UUID
    user_id: uuid.UUID
    summary_type: str
    content: str
    model_name: str | None = None
    is_edited: bool = False
    clo_ids: list[str] = Field(default_factory=list)
    summary_scope_mode: str = "document_outline"
    total_batches: int = 1
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_orm(cls, summary: Any, *, total_batches: int = 1) -> SummaryDTO:
        return cls(
            id=summary.id,
            document_id=summary.document_id,
            user_id=summary.user_id,
            summary_type=summary.summary_type,
            content=summary.content,
            model_name=summary.model_name,
            is_edited=bool(getattr(summary, "is_edited", False)),
            clo_ids=[str(c) for c in (getattr(summary, "clo_ids", None) or [])],
            summary_scope_mode=getattr(summary, "summary_scope_mode", None) or "document_outline",
            total_batches=total_batches,
            created_at=summary.created_at,
            updated_at=summary.updated_at,
        )


class SummaryCreateRequest(BaseModel):
    """Optional request body schema for creating a scoped summary (YC 4)."""

    summary_type: str | None = Field(
        default=None,
        description="Depth type of summary ('brief', 'general', 'detailed')",
    )
    summary_scope_mode: str = Field(
        default="document_outline",
        description="Scope mode: 'chapter_current', 'chapter_cluster', or 'document_outline' ('full_document' blocked).",  # noqa: E501
    )
    chapter_id: uuid.UUID | None = Field(
        default=None,
        description="Target chapter ID when summary_scope_mode='chapter_current'.",
    )
    chapter_ids: list[uuid.UUID] | None = Field(
        default=None,
        description="Target chapter IDs when summary_scope_mode='chapter_cluster'.",
    )


class SummaryUpdateRequest(BaseModel):
    """Payload for inline editing a document summary (YC 1)."""

    content: str = Field(..., min_length=1, description="Edited Markdown summary content")


class SummaryResponse(BaseModel):
    """Standardized API single summary response envelope."""

    success: bool = True
    data: SummaryDTO
    message: str = "Summary generated successfully."


class SummaryListResponse(BaseModel):
    """Standardized API list response envelope for summaries."""

    success: bool = True
    data: list[SummaryDTO]
    message: str = "Summaries retrieved successfully."


class JobResponse(BaseModel):
    """Standardized API response envelope for background jobs."""

    success: bool = True
    data: JobDTO
    message: str = "Summary generation job queued."


class DeleteSummaryResponse(BaseModel):
    """Standardized API response envelope for summary deletion."""

    success: bool = True
    data: Any | None = None
    message: str = "Summary deleted successfully."


__all__ = [
    "SummaryCreateRequest",
    "SummaryUpdateRequest",
    "SummaryResponse",
    "SummaryListResponse",
    "JobResponse",
    "DeleteSummaryResponse",
]
