"""Authentication API router: Registration, login, refresh, logout, password reset, and profile endpoints."""

import ipaddress
import logging
import re
import uuid
from datetime import datetime
from typing import Annotated, Any
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field, field_validator
from pydantic_core import PydanticCustomError

from app.core.config import settings
from app.core.security import InvalidTokenError, get_current_active_user
from app.services.auth_service import (
    AuthService,
    AuthServiceError,
    InactiveUserError,
    InvalidCredentialsError,
    InvalidSessionError,
    RateLimitExceededError,
    UserAlreadyExistsError,
    UserDTO,
    WeakPasswordError,
    get_auth_service,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

EMAIL_REGEX = re.compile(r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$")


# ---------------------------------------------------------------------------
# Request and Response Schemas
# ---------------------------------------------------------------------------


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
    """Payload schema for confirming password reset with verification token."""

    token: str = Field(..., min_length=1, description="Password reset verification token")
    new_password: str = Field(
        ..., min_length=1, max_length=128, description="New account password"
    )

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


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


def _dispatch_otp_email(
    *,
    to_email: str,
    otp: str,
    subject: str,
    title: str,
    intro: str,
    expire_text: str,
) -> None:
    """Dispatch a 6-digit OTP email in the background if SMTP credentials are configured."""
    if not (otp and settings.smtp_user and settings.smtp_password):
        return
    try:
        from app.services.email_service import get_email_service

        email_svc = get_email_service()
        email_svc.send_email_background(
            to_email=to_email,
            subject=subject,
            body_text=(
                f"Xin chào,\n\n{intro}\nMã OTP 6 số của bạn là: {otp}\n"
                f"Mã có hiệu lực trong vòng {expire_text}.\n\n"
                "Trân trọng,\nĐội ngũ EduSense"
            ),
            body_html=(
                "<div style='font-family: sans-serif; line-height: 1.6;'>"
                f"<h2 style='color: #7c3aed;'>{title}</h2>"
                "<p>Xin chào,</p>"
                f"<p>{intro}</p>"
                "<p>Mã OTP 6 số của bạn là:</p>"
                f"<div style='padding: 12px 24px; background: #f3f4f6; border-radius: 8px; font-size: 24px; font-weight: bold; letter-spacing: 6px; display: inline-block; color: #1e293b;'>{otp}</div>"
                f"<p style='color: #6b7280; font-size: 13px;'>Mã có hiệu lực trong vòng {expire_text}. Nếu bạn không thực hiện yêu cầu này, vui lòng bỏ qua email.</p>"
                "</div>"
            ),
        )
    except Exception as exc:
        logger.warning("Failed to dispatch OTP email to %s: %s", to_email, exc)


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    response_model=RegisterResponse,
    summary="Register a new student account",
    description="Create a new student account and send a 6-digit email verification OTP.",
)
async def register(
    payload: RegisterRequest,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> RegisterResponse:
    """Register a new student account, create verification OTP, and dispatch email."""
    try:
        user_dto = await auth_service.register_user(
            email=payload.email,
            password=payload.password,
            full_name=payload.full_name,
        )
        otp = await auth_service.create_email_verification_otp(user_dto.id)
        _dispatch_otp_email(
            to_email=user_dto.email,
            otp=otp,
            subject="[EduSense] Mã OTP xác thực tài khoản",
            title="EduSense - Xác thực tài khoản",
            intro=f"Cảm ơn bạn đã đăng ký tài khoản EduSense cho email <b>{user_dto.email}</b>.",
            expire_text="10 phút",
        )
        is_dev_mode = settings.debug and settings.app_env.strip().lower() != "production"
        return RegisterResponse(
            success=True,
            data=UserData(
                id=user_dto.id,
                email=user_dto.email,
                full_name=user_dto.full_name,
                role=user_dto.role,
                current_plan_code=user_dto.current_plan_code,
                is_active=user_dto.is_active,
                is_email_verified=user_dto.is_email_verified,
                created_at=user_dto.created_at,
                display_name=user_dto.display_name,
                avatar_url=user_dto.avatar_url,
            ),
            dev_otp=otp if is_dev_mode else None,
            message="User registered successfully. Please verify the 6-digit OTP sent to your email.",
        )
    except UserAlreadyExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except WeakPasswordError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc


def _parse_valid_ip(val: str | None) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    """Validate and parse an IP address string, rejecting invalid or non-IP strings."""
    if not val or not isinstance(val, str):
        return None
    try:
        return ipaddress.ip_address(val.strip())
    except ValueError:
        return None


def _is_ip_in_networks(
    ip: ipaddress.IPv4Address | ipaddress.IPv6Address,
    trusted_networks: list[ipaddress.IPv4Network | ipaddress.IPv6Network],
) -> bool:
    """Check if a validated IP address belongs to any of the trusted network CIDRs."""
    return any(ip in net for net in trusted_networks)


def get_client_ip(request: Request) -> str | None:
    """Extract validated client IP address adhering strictly to the rightmost-untrusted algorithm.

    1. Parse and validate direct peer IP (request.client.host).
    2. Check if direct peer is within FORWARDED_ALLOW_IPS (trusted reverse proxy).
       If NOT trusted:
         Direct peer is the originating client. Ignore X-Forwarded-For to prevent IP spoofing.
         Return validated direct peer IP string.
    3. If direct peer IS trusted:
       Inspect X-Forwarded-For from right to left (reverse order):
       - Validate each IP. Skip invalid entries.
       - If IP is trusted, continue left.
       - The first IP from the right that is NOT in trusted networks is the true client (rightmost untrusted).
       If all entries are trusted, return the leftmost valid entry.
       Fallback to direct IP if no valid X-Forwarded-For entry exists.
    """
    raw_host = (
        request.client.host.strip()
        if (request.client and isinstance(request.client.host, str))
        else None
    )
    direct_ip = _parse_valid_ip(raw_host)

    raw_trusted = [p.strip() for p in settings.forwarded_allow_ips.split(",") if p.strip()]
    wildcard_trusted = "*" in raw_trusted

    trusted_networks: list[ipaddress.IPv4Network | ipaddress.IPv6Network] = []
    for raw in raw_trusted:
        if raw == "*":
            continue
        try:
            trusted_networks.append(ipaddress.ip_network(raw, strict=False))
        except ValueError:
            continue

    forwarded = request.headers.get("x-forwarded-for")
    forwarded_ips: list[str] = []
    if forwarded and isinstance(forwarded, str):
        forwarded_ips = [item.strip() for item in forwarded.split(",") if item.strip()]

    # If direct connection is NOT from a trusted reverse proxy, ignore X-Forwarded-For
    if direct_ip is not None and not wildcard_trusted and not _is_ip_in_networks(direct_ip, trusted_networks):
        return str(direct_ip)

    # Direct connection is trusted (or client was None/unspecified): parse X-Forwarded-For
    if forwarded_ips:
        valid_chain: list[tuple[str, ipaddress.IPv4Address | ipaddress.IPv6Address]] = []
        for raw in forwarded_ips:
            parsed = _parse_valid_ip(raw)
            if parsed is not None:
                valid_chain.append((raw, parsed))

        if valid_chain:
            if wildcard_trusted:
                return str(valid_chain[0][1])

            # Traverse from right to left (rightmost-untrusted algorithm)
            for _raw_str, parsed_ip in reversed(valid_chain):
                if not _is_ip_in_networks(parsed_ip, trusted_networks):
                    return str(parsed_ip)

            # If all IPs in chain are trusted, return leftmost valid IP
            return str(valid_chain[0][1])

    return str(direct_ip) if direct_ip is not None else (raw_host if raw_host else None)


@router.post(
    "/login",
    status_code=status.HTTP_200_OK,
    response_model=TokenResponse,
    summary="User login and token issuance",
    description="Authenticate user with email and password, returning JWT access and refresh tokens.",
)
async def login(
    payload: LoginRequest,
    request: Request,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> TokenResponse | JSONResponse:
    """Authenticate credentials and issue JWT access and refresh token pair."""
    user_agent = request.headers.get("user-agent")
    ip_address = get_client_ip(request)

    try:
        token_dto = await auth_service.login_user(
            email=payload.email,
            password=payload.password,
            user_agent=user_agent,
            ip_address=ip_address,
        )
        return TokenResponse(
            success=True,
            data=TokenResponseData(
                access_token=token_dto.access_token,
                refresh_token=token_dto.refresh_token,
                token_type=token_dto.token_type,
                user=UserData(
                    id=token_dto.user.id,
                    email=token_dto.user.email,
                    full_name=token_dto.user.full_name,
                    role=token_dto.user.role,
                    current_plan_code=token_dto.user.current_plan_code,
                    is_active=token_dto.user.is_active,
                    is_email_verified=token_dto.user.is_email_verified,
                    created_at=token_dto.user.created_at,
                    display_name=token_dto.user.display_name,
                    avatar_url=token_dto.user.avatar_url,
                ),
            ),
            message="Login successful.",
        )
    except RateLimitExceededError as exc:
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            headers={"Retry-After": str(exc.retry_after_seconds)},
            content={
                "success": False,
                "error": {
                    "code": "RATE_LIMIT_EXCEEDED",
                    "message": "Too many failed login attempts. Please try again later.",
                    "retry_after": exc.retry_after_seconds,
                },
            },
        )
    except InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except InactiveUserError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc


@router.post(
    "/refresh",
    status_code=status.HTTP_200_OK,
    response_model=RefreshTokenResponse,
    summary="Refresh access token",
    description="Renew an expired access token using an active refresh token.",
)
async def refresh_token(
    payload: RefreshRequest,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> RefreshTokenResponse:
    """Validate refresh token and generate a new access token."""
    try:
        new_access_token = await auth_service.refresh_access_token(
            refresh_token=payload.refresh_token
        )
        return RefreshTokenResponse(
            success=True,
            data=RefreshTokenData(
                access_token=new_access_token,
                token_type="bearer",
            ),
            message="Token refreshed successfully.",
        )
    except InvalidSessionError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except InactiveUserError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc


@router.post(
    "/logout",
    status_code=status.HTTP_200_OK,
    response_model=LogoutResponse,
    summary="Revoke refresh token session",
    description="Revoke the provided refresh token session, preventing subsequent token refresh.",
)
async def logout(
    payload: LogoutRequest,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> LogoutResponse:
    """Revoke the current refresh token session."""
    await auth_service.logout_user(refresh_token=payload.refresh_token)
    return LogoutResponse(
        success=True,
        data={},
        message="Logged out successfully.",
    )


@router.get(
    "/me",
    status_code=status.HTTP_200_OK,
    response_model=UserMeResponse,
    summary="Get current user profile",
    description="Retrieve the authenticated user's profile and RBAC role.",
)
async def get_me(
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
) -> UserMeResponse:
    """Fetch current authenticated user profile."""
    return UserMeResponse(
        success=True,
        data=UserData(
            id=current_user.id,
            email=current_user.email,
            full_name=current_user.full_name,
            role=current_user.role,
            current_plan_code=current_user.current_plan_code,
            is_active=current_user.is_active,
            is_email_verified=current_user.is_email_verified,
            created_at=current_user.created_at,
            display_name=current_user.display_name,
            avatar_url=current_user.avatar_url,
        ),
        message="Current user profile retrieved successfully.",
    )


@router.get(
    "/google/url",
    status_code=status.HTTP_200_OK,
    response_model=GoogleLoginUrlResponse,
    summary="Generate Google OAuth authorization URL",
    description="Generates Google OAuth 2.0 authorization URL for student social login.",
)
async def get_google_auth_url(
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
    state: str | None = None,
) -> GoogleLoginUrlResponse:
    """Generate Google OAuth 2.0 authorization URL."""
    try:
        url = auth_service.generate_google_auth_url(state=state)
        return GoogleLoginUrlResponse(
            success=True,
            data=GoogleLoginUrlData(url=url),
            message="Google OAuth authorization URL generated successfully.",
        )
    except AuthServiceError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.get(
    "/google/callback",
    status_code=status.HTTP_307_TEMPORARY_REDIRECT,
    summary="Google OAuth browser redirect callback",
    description="Receives GET redirect from Google, then redirects browser to frontend SPA callback.",
    response_class=RedirectResponse,
)
async def google_callback_redirect(
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    error_description: str | None = None,
) -> RedirectResponse:
    """Forward browser from Google OAuth GET callback to frontend SPA callback."""
    frontend_base = settings.frontend_base_url.rstrip("/")
    if error:
        logger.warning(
            "Google OAuth error callback: error=%s, description=%s",
            error,
            error_description,
        )
        err_msg = error_description or error or "OAuth authorization failed"
        query_str = urlencode({"error": err_msg})
        return RedirectResponse(
            url=f"{frontend_base}/login?{query_str}",
            status_code=status.HTTP_307_TEMPORARY_REDIRECT,
        )

    if not code or not code.strip():
        logger.warning("Google OAuth callback received without code parameter")
        query_str = urlencode({"error": "Missing authorization code from Google"})
        return RedirectResponse(
            url=f"{frontend_base}/login?{query_str}",
            status_code=status.HTTP_307_TEMPORARY_REDIRECT,
        )

    params: dict[str, str] = {"code": code.strip()}
    if state and state.strip():
        params["state"] = state.strip()

    target_url = f"{frontend_base}/auth/google/callback?{urlencode(params)}"
    return RedirectResponse(
        url=target_url,
        status_code=status.HTTP_307_TEMPORARY_REDIRECT,
    )


@router.post(
    "/google/callback",
    status_code=status.HTTP_200_OK,
    response_model=TokenResponse,
    summary="Google OAuth login callback",
    description="Exchange Google authorization code for JWT access and refresh tokens.",
)
async def google_callback(
    payload: GoogleAuthRequest,
    request: Request,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> TokenResponse:
    """Authenticate student via Google OAuth code exchange."""
    user_agent = request.headers.get("user-agent")
    ip_address = get_client_ip(request)

    try:
        token_dto = await auth_service.authenticate_google_user(
            code=payload.code,
            user_agent=user_agent,
            ip_address=ip_address,
        )
        return TokenResponse(
            success=True,
            data=TokenResponseData(
                access_token=token_dto.access_token,
                refresh_token=token_dto.refresh_token,
                token_type=token_dto.token_type,
                user=UserData(
                    id=token_dto.user.id,
                    email=token_dto.user.email,
                    full_name=token_dto.user.full_name,
                    role=token_dto.user.role,
                    current_plan_code=token_dto.user.current_plan_code,
                    is_active=token_dto.user.is_active,
                    is_email_verified=token_dto.user.is_email_verified,
                    created_at=token_dto.user.created_at,
                    display_name=token_dto.user.display_name,
                    avatar_url=token_dto.user.avatar_url,
                ),
            ),
            message="Login successful.",
        )
    except InactiveUserError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
    except InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except AuthServiceError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.post(
    "/verify-otp",
    status_code=status.HTTP_200_OK,
    response_model=RegisterResponse,
    summary="Verify 6-digit registration OTP",
    description="Verify a 6-digit OTP code to mark the registered email address as verified.",
)
async def verify_otp(
    payload: VerifyOtpRequest,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> RegisterResponse:
    """Verify the 6-digit email verification OTP."""
    try:
        user_dto = await auth_service.verify_registration_otp(
            email=payload.email,
            otp=payload.otp,
        )
        return RegisterResponse(
            success=True,
            data=UserData(
                id=user_dto.id,
                email=user_dto.email,
                full_name=user_dto.full_name,
                role=user_dto.role,
                current_plan_code=user_dto.current_plan_code,
                is_active=user_dto.is_active,
                is_email_verified=user_dto.is_email_verified,
                created_at=user_dto.created_at,
                display_name=user_dto.display_name,
                avatar_url=user_dto.avatar_url,
            ),
            message="Email verified successfully.",
        )
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.post(
    "/resend-otp",
    status_code=status.HTTP_200_OK,
    response_model=ResendOtpResponse,
    summary="Resend 6-digit registration OTP",
    description="Issue and send a new 6-digit OTP to an unverified registered email.",
)
async def resend_otp(
    payload: ResendOtpRequest,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> ResendOtpResponse:
    """Resend a new 6-digit email verification OTP."""
    _found, otp = await auth_service.resend_registration_otp(email=payload.email)
    if otp:
        _dispatch_otp_email(
            to_email=payload.email,
            otp=otp,
            subject="[EduSense] Mã OTP xác thực tài khoản",
            title="EduSense - Xác thực tài khoản",
            intro=f"Bạn đã yêu cầu gửi lại mã xác thực cho tài khoản <b>{payload.email}</b>.",
            expire_text="10 phút",
        )
    is_dev_mode = settings.debug and settings.app_env.strip().lower() != "production"
    dev_otp_val = otp if (otp and is_dev_mode) else None
    return ResendOtpResponse(
        success=True,
        data={"dev_otp": dev_otp_val} if dev_otp_val else {},
        dev_otp=dev_otp_val,
        message="If the account exists and is unverified, a new 6-digit OTP has been sent.",
    )


@router.post(
    "/password-reset/request",
    status_code=status.HTTP_200_OK,
    response_model=PasswordResetRequestResponse,
    summary="Request password reset OTP",
    description="Generate a single-use 6-digit password reset OTP for the specified email.",
)
async def request_password_reset(
    payload: PasswordResetRequest,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> PasswordResetRequestResponse:
    """Request a 6-digit password reset OTP."""
    _user_found, raw_token = await auth_service.request_password_reset(
        email=payload.email
    )
    if raw_token:
        _dispatch_otp_email(
            to_email=payload.email,
            otp=raw_token,
            subject="[EduSense] Mã OTP đặt lại mật khẩu",
            title="EduSense - Đặt lại mật khẩu",
            intro=f"Hệ thống nhận được yêu cầu đặt lại mật khẩu cho tài khoản <b>{payload.email}</b>.",
            expire_text=f"{settings.password_reset_token_expire_hours} giờ",
        )

    is_dev_mode = settings.debug and settings.app_env.strip().lower() != "production"
    dev_token_val = raw_token if is_dev_mode else None
    data_dict = {"dev_token": dev_token_val} if dev_token_val else {}
    return PasswordResetRequestResponse(
        success=True,
        data=data_dict,
        dev_token=dev_token_val,
        message="If an account exists with this email, a 6-digit OTP has been sent.",
    )


@router.post(
    "/password-reset/confirm",
    status_code=status.HTTP_200_OK,
    response_model=PasswordResetConfirmResponse,
    summary="Confirm password reset",
    description="Reset account password using a single-use verification token.",
)
async def confirm_password_reset(
    payload: PasswordResetConfirmRequest,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> PasswordResetConfirmResponse:
    """Reset account password using a valid single-use verification token."""
    try:
        await auth_service.reset_password(
            token=payload.token,
            new_password=payload.new_password,
        )
        return PasswordResetConfirmResponse(
            success=True,
            data={},
            message="Password has been reset successfully.",
        )
    except WeakPasswordError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc


class ChangePasswordRequest(BaseModel):
    """Payload schema for authenticated password change."""

    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)


@router.post(
    "/change-password",
    status_code=status.HTTP_200_OK,
    response_model=PasswordResetConfirmResponse,
    summary="Change current user password",
    description="Verify current password and set a new password for the authenticated user.",
)
async def change_password(
    payload: ChangePasswordRequest,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> PasswordResetConfirmResponse:
    """Change the authenticated user's password."""
    try:
        await auth_service.change_password(
            user_id=current_user.id,
            current_password=payload.current_password,
            new_password=payload.new_password,
        )
        return PasswordResetConfirmResponse(
            success=True,
            data={},
            message="Mật khẩu đã được cập nhật thành công.",
        )
    except InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except WeakPasswordError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except InactiveUserError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
