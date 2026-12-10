"""Pydantic request and response schemas for auth API."""

from __future__ import annotations

import re
import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator
from pydantic_core import PydanticCustomError

EMAIL_REGEX = re.compile(r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$")


class RegisterRequest(BaseModel):
    """Payload schema for email and password student registration."""

    email: str = Field(..., max_length=255, description="Valid student email address")
    password: str = Field(..., min_length=1, max_length=128, description="Account password")
    full_name: str = Field(..., min_length=1, max_length=150, description="Student full name")

    @field_validator("email")
    @classmethod
    def validate_email_format(cls, value: str) -> str:
        """Ensure email conforms to a valid standard email address pattern."""
        normalized = value.strip().lower()
        if not normalized or not EMAIL_REGEX.match(normalized):
            raise PydanticCustomError("value_error", "Invalid email address format.")
        return normalized

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: str) -> str:
        """Ensure full name is not composed solely of whitespace."""
        stripped = value.strip()
        if not stripped:
            raise PydanticCustomError(
                "value_error", "Full name cannot be empty or whitespace."
            )
        return stripped

    @field_validator("password")
    @classmethod
    def validate_password_non_empty(cls, value: str) -> str:
        """Ensure password is provided."""
        if not value:
            raise PydanticCustomError("value_error", "Password cannot be empty.")
        return value


class LoginRequest(BaseModel):
    """Payload schema for student and admin authentication."""

    email: str = Field(..., max_length=255, description="Registered account email")
    password: str = Field(..., min_length=1, max_length=128, description="Account password")

    @field_validator("email")
    @classmethod
    def validate_email_format(cls, value: str) -> str:
        """Normalize and validate email format."""
        normalized = value.strip().lower()
        if not normalized or not EMAIL_REGEX.match(normalized):
            raise PydanticCustomError("value_error", "Invalid email address format.")
        return normalized

    @field_validator("password")
    @classmethod
    def validate_password_non_empty(cls, value: str) -> str:
        """Ensure password is provided."""
        if not value:
            raise PydanticCustomError("value_error", "Password cannot be empty.")
        return value


class RefreshRequest(BaseModel):
    """Payload schema for renewing an access token using a refresh token."""

    refresh_token: str = Field(..., min_length=1, description="Active refresh token")


class LogoutRequest(BaseModel):
    """Payload schema for revoking a refresh token session."""

    refresh_token: str = Field(..., min_length=1, description="Refresh token to revoke")


class UserData(BaseModel):
    """Serialized public user information without credentials or hashes."""

    id: uuid.UUID
    email: str
    full_name: str
    role: str
    current_plan_code: str
    is_active: bool
    is_email_verified: bool
    created_at: datetime
    display_name: str | None = None
    avatar_url: str | None = None


class GoogleLoginUrlData(BaseModel):
    """Payload containing Google OAuth authorization URL."""

    url: str


class GoogleLoginUrlResponse(BaseModel):
    """Standardized response envelope for Google OAuth URL."""

    success: bool = True
    data: GoogleLoginUrlData
    message: str = "Google OAuth authorization URL generated successfully."


class GoogleAuthRequest(BaseModel):
    """Payload schema for Google OAuth2 code exchange."""

    code: str = Field(..., min_length=1, description="Google OAuth authorization code")
    state: str | None = Field(default=None, description="Optional OAuth state parameter")


class RegisterResponse(BaseModel):
    """Standardized success response envelope for user registration."""

    success: bool = True
    data: UserData
    message: str = "User registered successfully."
    dev_otp: str | None = None


class VerifyOtpRequest(BaseModel):
    """Payload schema for verifying a 6-digit registration OTP code."""

    email: str = Field(..., max_length=255, description="Registered account email")
    otp: str = Field(..., min_length=6, max_length=6, description="6-digit numeric OTP code")

    @field_validator("email")
    @classmethod
    def validate_email_format(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not normalized or not EMAIL_REGEX.match(normalized):
            raise PydanticCustomError("value_error", "Invalid email address format.")
        return normalized

    @field_validator("otp")
    @classmethod
    def validate_otp_digits(cls, value: str) -> str:
        stripped = value.strip()
        if len(stripped) != 6 or not stripped.isdigit():
            raise PydanticCustomError("value_error", "OTP must be a 6-digit numeric code.")
        return stripped


class ResendOtpRequest(BaseModel):
    """Payload schema for resending a 6-digit registration OTP code."""

    email: str = Field(..., max_length=255, description="Registered account email")

    @field_validator("email")
    @classmethod
    def validate_email_format(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not normalized or not EMAIL_REGEX.match(normalized):
            raise PydanticCustomError("value_error", "Invalid email address format.")
        return normalized


class ResendOtpResponse(BaseModel):
    """Standardized response envelope for OTP resend requests."""

    success: bool = True
    data: dict[str, Any] = Field(default_factory=dict)
    message: str = "If the account exists and is unverified, a new 6-digit OTP has been sent."
    dev_otp: str | None = None


class TokenResponseData(BaseModel):
    """Payload containing access token, refresh token, and authenticated user details."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: UserData


class TokenResponse(BaseModel):
    """Standardized success response envelope for user login."""

    success: bool = True
    data: TokenResponseData
    message: str = "Login successful."


class RefreshTokenData(BaseModel):
    """Payload containing a newly issued access token."""

    access_token: str
    token_type: str = "bearer"
    refresh_token: str | None = None


class RefreshTokenResponse(BaseModel):
    """Standardized response envelope for refreshed access token."""

    success: bool = True
    data: RefreshTokenData
    message: str = "Token refreshed successfully."


class LogoutResponse(BaseModel):
    """Standardized response envelope for session revocation."""

    success: bool = True
    data: dict[str, Any] = Field(default_factory=dict)
    message: str = "Logged out successfully."


class UserMeResponse(BaseModel):
    """Standardized response envelope for current authenticated user profile."""

    success: bool = True
    data: UserData
    message: str = "Current user profile retrieved successfully."


class PasswordResetRequest(BaseModel):
    """Payload schema for requesting a password reset token."""

    email: str = Field(..., max_length=255, description="Registered account email")

    @field_validator("email")
    @classmethod
    def validate_email_format(cls, value: str) -> str:
        """Normalize and validate email format."""
        normalized = value.strip().lower()
        if not normalized or not EMAIL_REGEX.match(normalized):
            raise PydanticCustomError("value_error", "Invalid email address format.")
        return normalized


class PasswordResetConfirmRequest(BaseModel):
    """Payload schema for confirming password reset with email-scoped OTP token."""

    email: str = Field(..., max_length=255, description="Registered account email")
    token: str = Field(..., min_length=1, description="Password reset verification token")
    new_password: str = Field(
        ..., min_length=1, max_length=128, description="New account password"
    )

    @field_validator("email")
    @classmethod
    def validate_email_format(cls, value: str) -> str:
        """Normalize and validate email format."""
        normalized = value.strip().lower()
        if not normalized or not EMAIL_REGEX.match(normalized):
            raise PydanticCustomError("value_error", "Invalid email address format.")
        return normalized

    @field_validator("token")
    @classmethod
    def validate_token_non_empty(cls, value: str) -> str:
        """Ensure token is not empty or whitespace."""
        stripped = value.strip()
        if not stripped:
            raise PydanticCustomError("value_error", "Token cannot be empty.")
        return stripped

    @field_validator("new_password")
    @classmethod
    def validate_password_non_empty(cls, value: str) -> str:
        """Ensure new password is provided."""
        if not value:
            raise PydanticCustomError("value_error", "New password cannot be empty.")
        return value


class PasswordResetRequestResponse(BaseModel):
    """Standardized response envelope for password reset request."""

    success: bool = True
    data: dict[str, Any] = Field(default_factory=dict)
    message: str = (
        "If an account exists with this email, a password reset link has been sent."
    )
    dev_token: str | None = None


class PasswordResetConfirmResponse(BaseModel):
    """Standardized response envelope for password reset confirmation."""

    success: bool = True
    data: dict[str, Any] = Field(default_factory=dict)
    message: str = "Password has been reset successfully."


class ChangePasswordRequest(BaseModel):
    """Payload schema for authenticated password change."""

    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)


__all__ = [
    "RegisterRequest",
    "LoginRequest",
    "RefreshRequest",
    "LogoutRequest",
    "UserData",
    "GoogleLoginUrlData",
    "GoogleLoginUrlResponse",
    "GoogleAuthRequest",
    "RegisterResponse",
    "VerifyOtpRequest",
    "ResendOtpRequest",
    "ResendOtpResponse",
    "TokenResponseData",
    "TokenResponse",
    "RefreshTokenData",
    "RefreshTokenResponse",
    "LogoutResponse",
    "UserMeResponse",
    "PasswordResetRequest",
    "PasswordResetConfirmRequest",
    "PasswordResetRequestResponse",
    "PasswordResetConfirmResponse",
    "ChangePasswordRequest",
]
