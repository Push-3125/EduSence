"""Pydantic request and response schemas for clos API."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class CLOData(BaseModel):
    id: uuid.UUID
    course_id: uuid.UUID
    code: str
    description: str
    source: str
    created_at: datetime
    updated_at: datetime


class CLOResponse(BaseModel):
    success: bool = True
    data: CLOData
    message: str = "CLO operation successful."


class CLOListResponse(BaseModel):
    success: bool = True
    data: list[CLOData]
    message: str = "CLOs retrieved successfully."


class CLOActionResponse(BaseModel):
    success: bool = True
    message: str


class CLOCreateRequest(BaseModel):
    code: str = Field(..., min_length=1, max_length=50, description="CLO code e.g. CLO1")
    description: str = Field(..., min_length=1, max_length=2000)


class CLOUpdateRequest(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=50)
    description: str | None = Field(default=None, min_length=1, max_length=2000)


class CLOExtractRequest(BaseModel):
    document_id: uuid.UUID | None = Field(
        default=None,
        description="Optional specific syllabus document ID to extract CLOs from.",
    )


class ChapterCLOMappingRequest(BaseModel):
    clo_ids: list[uuid.UUID] = Field(default_factory=list)


class CLOAutoMapResponse(BaseModel):
    success: bool = True
    data: dict[str, list[str]]
    message: str = "CLOs mapped to chapters successfully."


__all__ = [
    "CLOData",
    "CLOResponse",
    "CLOListResponse",
    "CLOActionResponse",
    "CLOCreateRequest",
    "CLOUpdateRequest",
    "CLOExtractRequest",
    "ChapterCLOMappingRequest",
    "CLOAutoMapResponse",
]
