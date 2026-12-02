"""Pydantic request and response schemas for calendar API."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class CalendarEventResponse(BaseModel):
    """Schema representing an individual academic calendar event."""

    id: uuid.UUID
    event_type: str = Field(
        ...,
        description="Event type: 'class_session', 'exam', or 'study_plan_item'",
    )
    title: str = Field(..., description="Event title or course name")
    course_id: uuid.UUID | None = Field(default=None, description="Associated course UUID")
    course_name: str | None = Field(default=None, description="Associated course name")
    course_code: str | None = Field(
        default=None,
        description="Course code (e.g. CS101)",
    )
    start_time: datetime = Field(..., description="Event start datetime (UTC)")
    end_time: datetime | None = Field(
        default=None,
        description="Event end datetime (UTC) if applicable",
    )
    location: str | None = Field(
        default=None,
        description="Classroom, hall, or location URL",
    )
    status: str | None = Field(
        default=None,
        description="Event status if applicable ('scheduled', 'pending', etc.)",
    )
    priority: str | None = Field(
        default=None,
        description="Event priority if applicable ('low', 'medium', 'high')",
    )
    description: str | None = Field(
        default=None,
        description="Event description, notes, or instructions",
    )
    color: str | None = Field(
        default=None,
        description="Hex color code for calendar rendering",
    )
    item_type: str | None = Field(
        default=None,
        description="Alias for event_type",
    )


class CalendarData(BaseModel):
    """Data payload schema containing aggregated calendar events across a date range."""

    from_date: datetime
    to_date: datetime
    total_events: int
    events: list[CalendarEventResponse]


class CalendarResponse(BaseModel):
    """Standardized API response envelope for academic calendar events."""

    success: bool = True
    data: CalendarData
    message: str = "Calendar events retrieved successfully."


__all__ = [
    "CalendarEventResponse",
    "CalendarData",
    "CalendarResponse",
]
