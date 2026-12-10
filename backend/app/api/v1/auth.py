"""Authentication API router: Registration, login, refresh, logout, password reset, and profile endpoints."""

import hashlib
import logging
import secrets
from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse, RedirectResponse

from app.clients.redis_client import REDIS_ERRORS, get_redis_client
from app.core.config import settings
from app.core.security import InvalidTokenError, get_client_ip, get_current_active_user
from app.schemas.auth import (
    ChangePasswordRequest,
    GoogleAuthRequest,
    GoogleLoginUrlData,
    GoogleLoginUrlResponse,
    LoginRequest,
    LogoutRequest,
    LogoutResponse,
    PasswordResetConfirmRequest,
    PasswordResetConfirmResponse,
    PasswordResetRequest,
    PasswordResetRequestResponse,
    RefreshRequest,
    RefreshTokenData,
    RefreshTokenResponse,
    RegisterRequest,
    RegisterResponse,
    ResendOtpRequest,
    ResendOtpResponse,
    TokenResponse,
    TokenResponseData,
    UserData,
    UserMeResponse,
    VerifyOtpRequest,
)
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


def _rate_limit_key(scope: str, identifier: str) -> str:
    digest = hashlib.sha256(identifier.strip().lower().encode("utf-8")).hexdigest()[:32]
    return f"edusense:auth_rl:{scope}:{digest}"


def _rate_limit_429_response(
    retry_after: int,
    message: str = "Too many requests. Please try again later.",
) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        headers={"Retry-After": str(retry_after)},
        content={
            "success": False,
            "error": {
                "code": "RATE_LIMIT_EXCEEDED",
                "message": message,
                "retry_after": retry_after,
            },
        },
    )


async def _check_redis_rate_limit(
    *,
    scope: str,
    identifier: str,
    limit: int,
    window_seconds: int,
) -> JSONResponse | None:
    """Increment Redis counter for (scope, identifier); return 429 JSONResponse if limit exceeded.

    Fail-open with warning log if Redis is unavailable so auth is not globally locked out.
    """
    if not identifier:
        return None
    key = _rate_limit_key(scope, identifier)
    try:
        redis = get_redis_client()
        count = int(await redis.incr(key))
        if count == 1:
            await redis.expire(key, window_seconds)
        if count > limit:
            ttl = int(await redis.ttl(key))
            retry_after = ttl if ttl > 0 else window_seconds
            return _rate_limit_429_response(retry_after)
    except Exception as exc:
        logger.warning("Auth rate-limit Redis check unavailable for scope=%s: %s", scope, exc)
    return None


async def _is_redis_rate_limited(
    *,
    scope: str,
    identifier: str,
    limit: int,
    window_seconds: int,
) -> JSONResponse | None:
    """Read-only Redis rate-limit check (used for failed-only login throttling). Fail-open on Redis error."""
    if not identifier:
        return None
    key = _rate_limit_key(scope, identifier)
    try:
        redis = get_redis_client()
        raw_count = await redis.get(key)
        count = int(raw_count) if raw_count is not None else 0
        if count >= limit:
            ttl = int(await redis.ttl(key))
            retry_after = ttl if ttl > 0 else window_seconds
            return _rate_limit_429_response(
                retry_after,
                message="Too many failed login attempts. Please try again later.",
            )
    except Exception as exc:
        logger.warning("Auth failed-login Redis check unavailable for scope=%s: %s", scope, exc)
    return None


async def _record_redis_rate_limit_hit(
    *,
    scope: str,
    identifier: str,
    window_seconds: int,
) -> None:
    """Increment Redis counter for a failed attempt (fail-open on Redis error)."""
    if not identifier:
        return
    key = _rate_limit_key(scope, identifier)
    try:
        redis = get_redis_client()
        count = int(await redis.incr(key))
        if count == 1:
            await redis.expire(key, window_seconds)
    except Exception as exc:
        logger.warning("Auth failed-login Redis increment unavailable for scope=%s: %s", scope, exc)


# ---------------------------------------------------------------------------
# Request and Response Schemas
# ---------------------------------------------------------------------------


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
    """Dispatch a 6-digit OTP email in the background via Celery `emails` queue.

    SMTP credentials live exclusively in the background worker container (§4.2.1),
    so the API backend always enqueues and lets the worker handle SMTP delivery.
    """
    if not otp:
        return
    try:
        from app.services.email_service import get_email_service

        dedup_digest = hashlib.sha256(
            f"otp:{to_email.strip().lower()}:{subject}:{otp}".encode("utf-8")
        ).hexdigest()[:24]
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
                f"<div style='padding: 12px 24px; background: #f3f4f6; border-radius: 8px; font-size: 24px; font-weight: bold; letter-spacing: 6px; display: inline-block; color: #1e293b;'>{otp}</div>"  # noqa: E501
                f"<p style='color: #6b7280; font-size: 13px;'>Mã có hiệu lực trong vòng {expire_text}. Nếu bạn không thực hiện yêu cầu này, vui lòng bỏ qua email.</p>"  # noqa: E501
                "</div>"
            ),
            notification_type="auth_otp",
            category="auth",
            deduplication_key=f"otp:{dedup_digest}",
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
    request: Request,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> RegisterResponse | JSONResponse:
    """Register a new student account, create verification OTP, and dispatch email."""
    client_ip = get_client_ip(request)
    if client_ip:
        rl = await _check_redis_rate_limit(
            scope="register_ip",
            identifier=client_ip,
            limit=settings.auth_register_max_per_ip,
            window_seconds=settings.auth_register_window_seconds,
        )
        if rl is not None:
            return rl
    rl_email = await _check_redis_rate_limit(
        scope="register_email",
        identifier=payload.email,
        limit=settings.auth_register_max_per_email,
        window_seconds=settings.auth_register_window_seconds,
    )
    if rl_email is not None:
        return rl_email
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


# Client IP extraction moved to app.core.security.get_client_ip (P6.2 [M7], re-exported above).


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
    if ip_address:
        rl_ip = await _is_redis_rate_limited(
            scope="login_ip",
            identifier=ip_address,
            limit=settings.auth_login_max_failures_per_ip,
            window_seconds=settings.auth_login_window_seconds,
        )
        if rl_ip is not None:
            return rl_ip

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
        if ip_address:
            await _record_redis_rate_limit_hit(
                scope="login_ip",
                identifier=ip_address,
                window_seconds=settings.auth_login_window_seconds,
            )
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


OAUTH_STATE_COOKIE_NAME = "edusense_oauth_state"
OAUTH_STATE_REDIS_PREFIX = "oauth:google:state:"
OAUTH_STATE_TTL_SECONDS = 600


@router.get(
    "/google/url",
    status_code=status.HTTP_200_OK,
    response_model=GoogleLoginUrlResponse,
    summary="Generate Google OAuth authorization URL",
    description="Generates Google OAuth 2.0 authorization URL for student social login.",
)
async def get_google_auth_url(
    request: Request,
    response: Response,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> GoogleLoginUrlResponse:
    """Generate Google OAuth 2.0 authorization URL with server-issued Login CSRF state (P4.3 [H6])."""
    oauth_state = secrets.token_urlsafe(32)
    try:
        url = auth_service.generate_google_auth_url(state=oauth_state)
    except AuthServiceError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    try:
        redis = get_redis_client()
        await redis.set(
            f"{OAUTH_STATE_REDIS_PREFIX}{oauth_state}",
            "1",
            ex=OAUTH_STATE_TTL_SECONDS,
        )
    except REDIS_ERRORS as exc:
        logger.warning("Failed to persist Google OAuth state in Redis: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service is temporarily unavailable. Please try again.",
        ) from exc

    is_secure = (
        settings.app_env.lower() not in ("development", "test")
        or request.url.scheme == "https"
    )
    response.set_cookie(
        key=OAUTH_STATE_COOKIE_NAME,
        value=oauth_state,
        max_age=OAUTH_STATE_TTL_SECONDS,
        httponly=True,
        secure=is_secure,
        samesite="lax",
        path="/api/v1/auth/google",
    )
    return GoogleLoginUrlResponse(
        success=True,
        data=GoogleLoginUrlData(url=url),
        message="Google OAuth authorization URL generated successfully.",
    )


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
    response: Response,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> TokenResponse:
    """Authenticate student via Google OAuth code exchange with CSRF state verification (P4.3 [H6])."""
    user_agent = request.headers.get("user-agent")
    ip_address = get_client_ip(request)

    payload_state = (payload.state or "").strip()
    cookie_state = (request.cookies.get(OAUTH_STATE_COOKIE_NAME) or "").strip()
    response.delete_cookie(key=OAUTH_STATE_COOKIE_NAME, path="/api/v1/auth/google")

    if (
        not payload_state
        or not cookie_state
        or not secrets.compare_digest(payload_state, cookie_state)
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or missing Google OAuth state.",
        )

    try:
        redis = get_redis_client()
        consumed = await redis.delete(f"{OAUTH_STATE_REDIS_PREFIX}{payload_state}")
    except REDIS_ERRORS as exc:
        logger.warning("Failed to verify Google OAuth state in Redis: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service is temporarily unavailable. Please try again.",
        ) from exc

    if not consumed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Expired or already-used Google OAuth state.",
        )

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
        if ip_address:
            await _record_redis_rate_limit_hit(
                scope="login_ip",
                identifier=ip_address,
                window_seconds=settings.auth_login_window_seconds,
            )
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
    request: Request,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> RegisterResponse | JSONResponse:
    """Verify the 6-digit email verification OTP."""
    client_ip = get_client_ip(request)
    if client_ip:
        rl_ip = await _check_redis_rate_limit(
            scope="verify_otp_ip",
            identifier=client_ip,
            limit=settings.auth_verify_otp_max_per_ip,
            window_seconds=settings.auth_verify_otp_window_seconds,
        )
        if rl_ip is not None:
            return rl_ip
    rl_email = await _check_redis_rate_limit(
        scope="verify_otp_email",
        identifier=payload.email,
        limit=settings.auth_verify_otp_max_per_email,
        window_seconds=settings.auth_verify_otp_window_seconds,
    )
    if rl_email is not None:
        return rl_email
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
    request: Request,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> ResendOtpResponse | JSONResponse:
    """Resend a new 6-digit email verification OTP."""
    client_ip = get_client_ip(request)
    if client_ip:
        rl_ip = await _check_redis_rate_limit(
            scope="resend_otp_ip",
            identifier=client_ip,
            limit=settings.auth_pwd_reset_req_max_per_ip,
            window_seconds=settings.auth_pwd_reset_req_window_seconds,
        )
        if rl_ip is not None:
            return rl_ip
    rl_email = await _check_redis_rate_limit(
        scope="resend_otp_email",
        identifier=payload.email,
        limit=settings.auth_pwd_reset_req_max_per_email,
        window_seconds=settings.auth_pwd_reset_req_window_seconds,
    )
    if rl_email is not None:
        return rl_email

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
    request: Request,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> PasswordResetRequestResponse | JSONResponse:
    """Request a 6-digit password reset OTP."""
    client_ip = get_client_ip(request)
    if client_ip:
        rl_ip = await _check_redis_rate_limit(
            scope="pwd_reset_req_ip",
            identifier=client_ip,
            limit=settings.auth_pwd_reset_req_max_per_ip,
            window_seconds=settings.auth_pwd_reset_req_window_seconds,
        )
        if rl_ip is not None:
            return rl_ip
    rl_email = await _check_redis_rate_limit(
        scope="pwd_reset_req_email",
        identifier=payload.email,
        limit=settings.auth_pwd_reset_req_max_per_email,
        window_seconds=settings.auth_pwd_reset_req_window_seconds,
    )
    if rl_email is not None:
        return rl_email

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
    request: Request,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> PasswordResetConfirmResponse | JSONResponse:
    """Reset account password using an email-scoped single-use verification OTP."""
    client_ip = get_client_ip(request)
    if client_ip:
        rl_ip = await _check_redis_rate_limit(
            scope="pwd_reset_confirm_ip",
            identifier=client_ip,
            limit=settings.auth_pwd_reset_confirm_max_per_ip,
            window_seconds=settings.auth_pwd_reset_confirm_window_seconds,
        )
        if rl_ip is not None:
            return rl_ip
    rl_email = await _check_redis_rate_limit(
        scope="pwd_reset_confirm_email",
        identifier=payload.email,
        limit=settings.auth_pwd_reset_confirm_max_per_email,
        window_seconds=settings.auth_pwd_reset_confirm_window_seconds,
    )
    if rl_email is not None:
        return rl_email

    try:
        await auth_service.reset_password(
            token=payload.token,
            new_password=payload.new_password,
            email=payload.email,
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


@router.post(
    "/change-password",
    status_code=status.HTTP_200_OK,
    response_model=PasswordResetConfirmResponse,
    summary="Change current user password",
    description="Verify current password and set a new password for the authenticated user.",
)
async def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> PasswordResetConfirmResponse:
    """Change the authenticated user's password, revoke prior sessions, and issue fresh tokens."""
    try:
        tokens = await auth_service.change_password(
            user_id=current_user.id,
            current_password=payload.current_password,
            new_password=payload.new_password,
            ip_address=get_client_ip(request),
            user_agent=request.headers.get("user-agent"),
        )
        return PasswordResetConfirmResponse(
            success=True,
            data={
                "access_token": tokens.access_token,
                "refresh_token": tokens.refresh_token,
                "token_type": tokens.token_type,
            },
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
