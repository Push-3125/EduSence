"""Pydantic request and response schemas for exams API."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field, field_validator
from pydantic_core import PydanticCustomError


class ExamCreateRequest(BaseModel):
    """Payload schema for creating a new exam schedule."""

    course_id: uuid.UUID = Field(..., description="Target course UUID")
    title: str = Field(
        ..., min_length=1, max_length=255, description="Exam title (e.g., Midterm Exam)"
    )
    exam_at: datetime = Field(
        ..., description="Scheduled exam date and time with timezone"
    )
    duration_minutes: int | None = Field(
        default=None, gt=0, description="Exam duration in minutes (must be > 0)"
    )
    location: str | None = Field(
        default=None, max_length=255, description="Room number, hall, or online link"
    )
    notes: str | None = Field(
        default=None, description="Detailed topics, materials allowed, or instructions"
    )

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        """Ensure title is not empty or composed solely of whitespace."""
        stripped = value.strip()
        if not stripped:
            raise PydanticCustomError(
                "value_error", "Exam title cannot be empty or whitespace."
            )
        return stripped

    @field_validator("location")
    @classmethod
    def strip_location(cls, value: str | None) -> str | None:
        """Strip whitespace from optional location."""
        if value is not None:
            stripped = value.strip()
            return stripped or None
        return None

    @field_validator("notes")
    @classmethod
    def strip_notes(cls, value: str | None) -> str | None:
        """Strip whitespace from optional notes."""
        if value is not None:
            stripped = value.strip()
            return stripped or None
        return None


class ExamUpdateRequest(BaseModel):
    """Payload schema for updating existing exam attributes."""

    course_id: uuid.UUID | None = Field(
        default=None, description="Reassigned course UUID"
    )
    title: str | None = Field(
        default=None, min_length=1, max_length=255, description="Exam title"
    )
    exam_at: datetime | None = Field(
        default=None, description="Scheduled exam date and time with timezone"
    )
    duration_minutes: int | None = Field(
        default=None, gt=0, description="Exam duration in minutes (must be > 0)"
    )
    location: str | None = Field(
        default=None, max_length=255, description="Room number, hall, or online link"
    )
    notes: str | None = Field(
        default=None, description="Detailed topics, materials allowed, or instructions"
    )

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str | None) -> str | None:
        """Ensure title is not empty or whitespace if provided."""
        if value is not None:
            stripped = value.strip()
            if not stripped:
                raise PydanticCustomError(
                    "value_error", "Exam title cannot be empty or whitespace."
                )
            return stripped
        return None

    @field_validator("location")
    @classmethod
    def strip_location(cls, value: str | None) -> str | None:
        """Strip whitespace from optional location."""
        if value is not None:
            stripped = value.strip()
            return stripped or None
        return None

    @field_validator("notes")
    @classmethod
    def strip_notes(cls, value: str | None) -> str | None:
        """Strip whitespace from optional notes."""
        if value is not None:
            stripped = value.strip()
            return stripped or None
        return None


class ExamData(BaseModel):
    """Data payload representing exam attributes."""

    id: uuid.UUID
    course_id: uuid.UUID
    title: str
    exam_at: datetime
    duration_minutes: int | None = None
    location: str | None = None
    notes: str | None = None
    created_at: datetime
    updated_at: datetime


class ExamResponse(BaseModel):
    """Standardized API single exam response envelope."""

    success: bool = True
    data: ExamData
    message: str = "Exam operation successful."


class ExamListData(BaseModel):
    """Data payload for paginated exam listing."""

    items: list[ExamData]
    total: int
    skip: int
    limit: int


class ExamListResponse(BaseModel):
    """Standardized API list response envelope for exams."""

    success: bool = True
    data: ExamListData
    message: str = "Exams retrieved successfully."


class ExamActionResponse(BaseModel):
    """Standardized API response envelope for mutation actions without data payload."""

    success: bool = True
    message: str


__all__ = [
    "ExamCreateRequest",
    "ExamUpdateRequest",
    "ExamData",
    "ExamResponse",
    "ExamListData",
    "ExamListResponse",
    "ExamActionResponse",
]
