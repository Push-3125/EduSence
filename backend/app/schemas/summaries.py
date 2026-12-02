"""Pydantic request and response schemas for summaries API."""

from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel, Field

from app.services.summary_service import JobDTO, SummaryDTO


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
