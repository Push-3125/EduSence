"""Pydantic request and response schemas for study_plans API."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Any

from pydantic import BaseModel, Field

from app.services.study_plan_service import StudyPlanDTO, StudyPlanItemDTO


class GenerateStudyPlanRequest(BaseModel):
    """Request payload for AI-driven study plan generation."""

    name: str | None = Field(
        default=None, max_length=255, description="Optional custom study plan name"
    )
    start_date: date = Field(..., description="Plan start date (YYYY-MM-DD)")
    end_date: date = Field(..., description="Plan end date (YYYY-MM-DD)")
    target_goals: str | None = Field(
        default=None, description="Optional student revision goals and focus areas"
    )


class CreateStudyPlanRequest(BaseModel):
    """Request payload for manual study plan creation."""

    name: str = Field(..., min_length=1, max_length=255, description="Plan name")
    start_date: date = Field(..., description="Plan start date (YYYY-MM-DD)")
    end_date: date = Field(..., description="Plan end date (YYYY-MM-DD)")
    description: str | None = Field(default=None, description="Optional description")


class UpdatePlanItemStatusRequest(BaseModel):
    """Request payload for updating status of a study plan item."""

    status: str = Field(
        ...,
        description="Target status ('pending', 'accepted', 'in_progress', 'completed', 'dismissed')",
    )


class BulkItemActionRequest(BaseModel):
    """Request payload for bulk updating items in a study plan."""

    action: str = Field(
        ...,
        description="Action to perform: 'accept' or 'dismiss'",
    )
    item_ids: list[uuid.UUID] | None = Field(
        default=None,
        description="Optional list of item UUIDs to update. If omitted, all pending items in the plan are targeted.",
    )


class BulkItemActionData(BaseModel):
    """Data payload for bulk item action response."""

    updated_count: int


class BulkItemActionResponse(BaseModel):
    """Standardized bulk item action response envelope."""

    success: bool = True
    data: BulkItemActionData
    message: str = "Study plan items updated successfully."


class StudyPlanJobData(BaseModel):
    """Data payload for asynchronous study plan generation job."""

    job_id: uuid.UUID
    status: str = "pending"
    plan_id: uuid.UUID | None = None


class StudyPlanJobResponse(BaseModel):
    """Standardized asynchronous study plan job response envelope."""

    success: bool = True
    data: StudyPlanJobData
    message: str = "Study plan generation queued successfully."


class StudyPlanResponse(BaseModel):
    """Standardized single study plan response envelope."""

    success: bool = True
    data: StudyPlanDTO
    message: str = "Study plan retrieved successfully."


class StudyPlanListResponse(BaseModel):
    """Standardized study plan list response envelope."""

    success: bool = True
    data: list[StudyPlanDTO]
    message: str = "Study plans retrieved successfully."
    meta: dict[str, Any] | None = None


class StudyPlanItemResponse(BaseModel):
    """Standardized single study plan item response envelope."""

    success: bool = True
    data: StudyPlanItemDTO
    message: str = "Study plan item updated successfully."


class DeleteResponse(BaseModel):
    """Standardized deletion response envelope."""

    success: bool = True
    data: Any | None = None
    message: str = "Study plan deleted successfully."


__all__ = [
    "GenerateStudyPlanRequest",
    "CreateStudyPlanRequest",
    "UpdatePlanItemStatusRequest",
    "BulkItemActionRequest",
    "BulkItemActionData",
    "BulkItemActionResponse",
    "StudyPlanJobData",
    "StudyPlanJobResponse",
    "StudyPlanResponse",
    "StudyPlanListResponse",
    "StudyPlanItemResponse",
    "DeleteResponse",
]
