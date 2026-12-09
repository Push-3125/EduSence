"""Pydantic request and response schemas for admin_users API."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field, field_validator
from pydantic_core import PydanticCustomError


class StudentProfileData(BaseModel):
    """Student profile attributes."""

    id: uuid.UUID | None = None
    user_id: uuid.UUID
    full_name: str
    display_name: str | None = None
    avatar_url: str | None = None
    phone_number: str | None = None
    university: str | None = None
    major: str | None = None
    academic_year: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class StudentSubscriptionData(BaseModel):
    """Student active subscription information."""

    id: uuid.UUID | None = None
    plan_code: str
    plan_name: str
    status: str
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    is_active: bool
    days_remaining: int = 0


class StudentListItemData(BaseModel):
    """Student summary representation for paginated lists."""

    id: uuid.UUID
    email: str
    full_name: str
    display_name: str | None = None
    avatar_url: str | None = None
    is_active: bool
    is_email_verified: bool
    current_plan_code: str
    roles: list[str]
    university: str | None = None
    major: str | None = None
    created_at: datetime
    last_login_at: datetime | None = None


class StudentDetailData(BaseModel):
    """Comprehensive student account details."""

    id: uuid.UUID
    email: str
    full_name: str
    display_name: str | None = None
    avatar_url: str | None = None
    is_active: bool
    is_email_verified: bool
    current_plan_code: str
    roles: list[str]
    created_at: datetime
    updated_at: datetime
    last_login_at: datetime | None = None
    profile: StudentProfileData | None = None
    subscription: StudentSubscriptionData | None = None


class PaginationMeta(BaseModel):
    """Pagination metadata block."""

    page: int
    page_size: int
    total_count: int
    total_pages: int


class StudentListResponse(BaseModel):
    """Standard envelope for paginated student listing."""

    success: bool = True
    data: list[StudentListItemData]
    meta: PaginationMeta
    message: str = "Student accounts retrieved successfully."


class StudentDetailResponse(BaseModel):
    """Standard envelope for single student account detail."""

    success: bool = True
    data: StudentDetailData
    message: str = "Student account details retrieved successfully."


class UpdateStudentStatusRequest(BaseModel):
    """Payload to activate or suspend a student account."""

    is_active: bool
    reason: str = Field(
        ...,
        min_length=1,
        max_length=500,
        description="Audit reason for status change (required)",
    )

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value: str) -> str:
        """Ensure reason contains meaningful non-whitespace text."""
        stripped = value.strip()
        if not stripped:
            raise PydanticCustomError(
                "value_error", "Reason cannot be empty or whitespace."
            )
        return stripped


class OverrideStudentPlanRequest(BaseModel):
    """Payload to manually override a student's subscription plan."""

    plan_code: str = Field(
        ...,
        min_length=1,
        max_length=20,
        description="Target subscription plan code (e.g. 'free', 'pro')",
    )
    duration_days: int | None = Field(
        default=None,
        ge=1,
        le=3650,
        description="Duration in days for paid plans (defaults to plan default or 30)",
    )
    reason: str = Field(
        default="",
        max_length=500,
        description="Optional audit justification for overriding plan",
    )

    @field_validator("plan_code")
    @classmethod
    def validate_plan_code(cls, value: str) -> str:
        """Strip and validate plan_code."""
        stripped = value.strip().lower()
        if not stripped:
            raise PydanticCustomError(
                "value_error", "Plan code cannot be empty or whitespace."
            )
        return stripped


__all__ = [
    "StudentProfileData",
    "StudentSubscriptionData",
    "StudentListItemData",
    "StudentDetailData",
    "PaginationMeta",
    "StudentListResponse",
    "StudentDetailResponse",
    "UpdateStudentStatusRequest",
    "OverrideStudentPlanRequest",
]
