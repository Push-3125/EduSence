"""Pydantic request and response schemas for schedules API."""

from __future__ import annotations

import uuid
from datetime import date, datetime, time

from pydantic import BaseModel, Field, field_validator, model_validator
from pydantic_core import PydanticCustomError


class ScheduleCreateRequest(BaseModel):
    """Payload schema for creating a weekly recurring class schedule."""

    course_id: uuid.UUID = Field(..., description="Target course UUID")
    day_of_week: int = Field(
        ...,
        ge=0,
        le=6,
        description="Day of week (0=Monday, 1=Tuesday, ..., 6=Sunday)",
    )
    start_time: time = Field(
        ...,
        description="Daily class start time (HH:MM:SS or HH:MM)",
    )
    end_time: time = Field(
        ...,
        description="Daily class end time (HH:MM:SS or HH:MM, must be > start_time)",
    )
    start_date: date = Field(
        ...,
        description="Schedule start date (YYYY-MM-DD)",
    )
    end_date: date = Field(
        ...,
        description="Schedule end date (YYYY-MM-DD, must be >= start_date)",
    )
    location: str | None = Field(
        default=None,
        max_length=255,
        description="Physical classroom, hall, or online link",
    )

    @field_validator("location")
    @classmethod
    def strip_location(cls, value: str | None) -> str | None:
        """Strip whitespace from optional location."""
        if value is not None:
            stripped = value.strip()
            return stripped or None
        return None

    @model_validator(mode="after")
    def validate_time_and_date_ranges(self) -> "ScheduleCreateRequest":
        """Enforce end_time > start_time and end_date >= start_date."""
        if self.end_time <= self.start_time:
            raise PydanticCustomError(
                "value_error",
                "end_time must be strictly after start_time.",
            )
        if self.end_date < self.start_date:
            raise PydanticCustomError(
                "value_error",
                "end_date must be greater than or equal to start_date.",
            )
        return self


class ScheduleData(BaseModel):
    """Data payload representing schedule attributes."""

    id: uuid.UUID
    course_id: uuid.UUID
    day_of_week: int
    start_time: time
    end_time: time
    start_date: date
    end_date: date
    location: str | None = None
    created_at: datetime
    updated_at: datetime


class ScheduleResponse(BaseModel):
    """Standardized API single schedule response envelope."""

    success: bool = True
    data: ScheduleData
    message: str = "Class schedule operation successful."


class ScheduleListData(BaseModel):
    """Data payload for paginated schedule listing."""

    items: list[ScheduleData]
    total: int
    skip: int
    limit: int


class ScheduleListResponse(BaseModel):
    """Standardized API list response envelope for class schedules."""

    success: bool = True
    data: ScheduleListData
    message: str = "Class schedules retrieved successfully."


class SessionData(BaseModel):
    """Data payload representing an individual class session instance."""

    id: uuid.UUID
    schedule_id: uuid.UUID
    starts_at: datetime
    ends_at: datetime
    location: str | None = None
    status: str
    created_at: datetime
    updated_at: datetime


class SessionResponse(BaseModel):
    """Standardized API single session response envelope."""

    success: bool = True
    data: SessionData
    message: str = "Class session operation successful."


class SessionListData(BaseModel):
    """Data payload for class session instances."""

    items: list[SessionData]
    total: int


class SessionListResponse(BaseModel):
    """Standardized API list response envelope for class sessions."""

    success: bool = True
    data: SessionListData
    message: str = "Class sessions retrieved successfully."


class SessionStatusUpdateRequest(BaseModel):
    """Payload schema for updating a class session status."""

    status: str = Field(
        ...,
        description="Target status: 'scheduled', 'completed', or 'cancelled'",
    )

    @field_validator("status")
    @classmethod
    def validate_status(cls, value: str) -> str:
        """Validate and normalize session status."""
        normalized = value.strip().lower()
        if normalized not in ("scheduled", "completed", "cancelled"):
            raise PydanticCustomError(
                "value_error",
                "Status must be one of: 'scheduled', 'completed', 'cancelled'.",
            )
        return normalized


class ScheduleActionResponse(BaseModel):
    """Standardized API response envelope for mutation actions without data payload."""

    success: bool = True
    message: str


__all__ = [
    "ScheduleCreateRequest",
    "ScheduleData",
    "ScheduleResponse",
    "ScheduleListData",
    "ScheduleListResponse",
    "SessionData",
    "SessionResponse",
    "SessionListData",
    "SessionListResponse",
    "SessionStatusUpdateRequest",
    "ScheduleActionResponse",
]
