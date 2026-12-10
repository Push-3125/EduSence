"""Pydantic request and response schemas for users API."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field, field_validator
from pydantic_core import PydanticCustomError


class ProfileData(BaseModel):
    """Payload schema containing student profile details."""

    id: uuid.UUID
    user_id: uuid.UUID
    email: str
    full_name: str
    display_name: str | None = None
    avatar_url: str | None = None
    phone_number: str | None = None
    university: str | None = None
    major: str | None = None
    academic_year: int | None = None
    created_at: datetime
    updated_at: datetime


class ProfileResponse(BaseModel):
    """Standardized API success response envelope for profile data."""

    success: bool = True
    data: ProfileData
    message: str = "User profile retrieved successfully."


class UpdateProfileRequest(BaseModel):
    """Payload schema for updating user profile and student information."""

    full_name: str | None = Field(
        default=None, max_length=150, description="Student full name (1-150 characters)"
    )
    display_name: str | None = Field(
        default=None, max_length=100, description="Student display name (up to 100 characters)"
    )
    avatar_url: str | None = Field(
        default=None, max_length=2048, description="Public HTTPS avatar image URL"
    )
    phone_number: str | None = Field(
        default=None, max_length=20, description="Contact phone number"
    )
    university: str | None = Field(
        default=None, max_length=255, description="University name"
    )
    major: str | None = Field(
        default=None, max_length=255, description="Major of study"
    )
    academic_year: int | None = Field(
        default=None, description="Academic year (between 1 and 10, or null)"
    )

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: str | None) -> str | None:
        """Ensure full name is not composed solely of whitespace."""
        if value is not None:
            stripped = value.strip()
            if not stripped:
                raise PydanticCustomError(
                    "value_error", "Full name cannot be empty or whitespace."
                )
            return stripped
        return value

    @field_validator("academic_year")
    @classmethod
    def validate_academic_year(cls, value: int | None) -> int | None:
        """Validate academic year is within allowable university range 1-10."""
        if value is not None and (value < 1 or value > 10):
            raise PydanticCustomError(
                "value_error", "Academic year must be between 1 and 10."
            )
        return value

    @field_validator("avatar_url")
    @classmethod
    def validate_avatar_url(cls, value: str | None) -> str | None:
        """Allow only HTTPS avatar URLs with a valid host (P4.7 [L1])."""
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            return None
        from urllib.parse import urlsplit

        parsed = urlsplit(stripped)
        if parsed.scheme.lower() != "https" or not parsed.netloc:
            raise PydanticCustomError(
                "value_error",
                "Avatar URL must use the https:// scheme with a valid host.",
            )
        return stripped

    @field_validator("display_name", "phone_number", "university", "major")
    @classmethod
    def strip_optional_strings(cls, value: str | None) -> str | None:
        """Strip leading/trailing whitespace from optional text attributes."""
        if value is not None:
            stripped = value.strip()
            return stripped or None
        return None


class AIDataConsentRequest(BaseModel):
    """Request payload for updating student AI document processing consent."""

    ai_data_consent: bool = Field(
        ...,
        description="Whether the student consents to sending personal study materials to AI pipelines",
    )


class AIDataConsentData(BaseModel):
    """Response payload representing current AI data consent status."""

    user_id: uuid.UUID
    ai_data_consent: bool
    ai_consent_accepted_at: datetime | None = None


class AIDataConsentResponse(BaseModel):
    """Standard envelope for AI data consent endpoints."""

    success: bool = True
    data: AIDataConsentData
    message: str = "AI data consent updated successfully."


__all__ = [
    "AIDataConsentData",
    "AIDataConsentRequest",
    "AIDataConsentResponse",
    "ProfileData",
    "ProfileResponse",
    "UpdateProfileRequest",
]
