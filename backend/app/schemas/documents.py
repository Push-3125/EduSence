"""Pydantic request and response schemas for documents API."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field, field_validator
from pydantic_core import PydanticCustomError


class TagData(BaseModel):
    """Data payload representing a document tag."""

    id: uuid.UUID
    name: str
    document_count: int = 0
    created_at: datetime | None = None


class TagResponse(BaseModel):
    """Standardized API single tag response envelope."""

    success: bool = True
    data: TagData
    message: str = "Tag operation successful."


class TagListData(BaseModel):
    """Data payload for tag listing."""

    items: list[TagData]
    total: int


class TagListResponse(BaseModel):
    """Standardized API list response envelope for tags."""

    success: bool = True
    data: TagListData
    message: str = "Tags retrieved successfully."


class TagCreateRequest(BaseModel):
    """Payload schema for creating or attaching a tag."""

    name: str = Field(
        ..., min_length=1, max_length=100, description="Tag name"
    )

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        """Ensure tag name is not empty or composed solely of whitespace."""
        stripped = value.strip()
        if not stripped:
            raise PydanticCustomError("value_error", "Tag name cannot be empty or whitespace.")
        return stripped


class DocumentData(BaseModel):
    """Data payload representing a study document and its processing metadata."""

    id: uuid.UUID
    user_id: uuid.UUID
    course_id: uuid.UUID | None = None
    title: str
    original_file_name: str
    storage_object_key: str
    file_type: str
    file_size_bytes: int
    page_count: int | None = None
    status: str
    total_chunks: int = 0
    chunks_processed: int = 0
    processing_error_code: str | None = None
    created_at: datetime
    updated_at: datetime
    download_url: str | None = None
    tags: list[str] = []
    document_role: str = "lecture"
    target_chapter_id: uuid.UUID | None = None
    notebook_source_id: str | None = None
    notebook_sync_status: str = "PENDING"
    is_scanned_pdf: bool = False
    scan_warning: str | None = None


class DocumentResponse(BaseModel):
    """Standardized API single document response envelope."""

    success: bool = True
    data: DocumentData
    message: str = "Document operation successful."


class DocumentListData(BaseModel):
    """Data payload for paginated document listing."""

    items: list[DocumentData]
    total: int
    skip: int
    limit: int


class DocumentListResponse(BaseModel):
    """Standardized API list response envelope for documents."""

    success: bool = True
    data: DocumentListData
    message: str = "Documents retrieved successfully."


class DocumentActionResponse(BaseModel):
    """Standardized API response envelope for mutation operations."""

    success: bool = True
    message: str


__all__ = [
    "TagData",
    "TagResponse",
    "TagListData",
    "TagListResponse",
    "TagCreateRequest",
    "DocumentData",
    "DocumentResponse",
    "DocumentListData",
    "DocumentListResponse",
    "DocumentActionResponse",
]
