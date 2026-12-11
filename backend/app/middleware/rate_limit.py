"""Per-minute API rate-limiting ASGI middleware for EduSense API Backend (C3).

Policies:
- `general`: authenticated `/api/v1/*` endpoints (default 300 req/min/user)
- `anon_ip`: unauthenticated `/api/v1/*` endpoints (default 600 req/min/IP, NAT-safe)
- `ai_burst`: AI generation/chat/grading POST endpoints (Free 12, Pro 30 req/min/user)
- `heavy_io`: uploads, PDF/DOCX exports, payment QR creation (default 20 req/min/user)

Exemptions:
- `OPTIONS` (CORS preflight)
- `/health`, `/health/ready`, and non-`/api/v1/` documentation routes
- SePay webhook `/api/v1/payments/sepay/webhook*`
- Frontend polling GET endpoints (jobs, single document status, course documents poll,
  course summary poll, practice attempt status poll, payment status poll)
"""

from __future__ import annotations

import logging
import re
import uuid
from urllib.parse import parse_qs

from fastapi import Request, status
from fastapi.responses import JSONResponse
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.auth_cache import get_cached_auth_user
from app.core.config import settings
from app.core.security import TokenError, decode_jwt_token, get_client_ip
from app.services.rate_limit_service import RateLimitService, get_rate_limit_service

logger = logging.getLogger("edusense.middleware.rate_limit")

# Exempt polling GET paths (audited from frontend/src in A3)
_POLLING_GET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^/api/v1/jobs/[^/]+$"),
    re.compile(r"^/api/v1/documents/[^/]+$"),
    re.compile(r"^/api/v1/courses/[^/]+/summary$"),
    re.compile(r"^/api/v1/practice/attempts/[^/]+$"),
    re.compile(r"^/api/v1/payments/[^/]+/status$"),
)

# AI burst POST paths (chat, summary, question generation, grading, study plan, CLO AI)
_AI_BURST_POST_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^/api/v1/chat/conversations/[^/]+/messages$"),
    re.compile(r"^/api/v1/documents/[^/]+/summaries$"),
    re.compile(r"^/api/v1/courses/[^/]+/summary$"),
    re.compile(r"^/api/v1/courses/[^/]+/chapters/[^/]+/summarize$"),
    re.compile(r"^/api/v1/courses/[^/]+/clos/(?:extract|auto-map)$"),
    re.compile(r"^/api/v1/question-banks/generate(?:-custom)?$"),
    re.compile(r"^/api/v1/courses/[^/]+/question-banks/generate(?:-custom)?$"),
    re.compile(r"^/api/v1/practice/generate$"),
    re.compile(r"^/api/v1/practice/attempts/[^/]+/(?:submit|regrade)$"),
    re.compile(r"^/api/v1/study-plans/generate$"),
)

# Heavy I/O paths (uploads, retries, exports, payment QR creation)
_HEAVY_IO_POST_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^/api/v1/documents(?:/upload)?$"),
    re.compile(r"^/api/v1/documents/[^/]+/retry$"),
    re.compile(r"^/api/v1/practice/attempts/[^/]+/files$"),
    re.compile(r"^/api/v1/payments/create-qr$"),
)
_HEAVY_IO_GET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^/api/v1/question-banks/[^/]+/export$"),
    re.compile(r"^/api/v1/practice/attempts/[^/]+/export$"),
    re.compile(r"^/api/v1/calendar/export$"),
)


def is_rate_limit_exempt(method: str, path: str, query_string: str = "") -> bool:
    """Return True if request must bypass API rate limiting completely."""
    upper_method = method.upper()
    if upper_method == "OPTIONS":
        return True

    norm_path = path.rstrip("/") or "/"
    if norm_path in ("/health", "/health/ready"):
        return True
    if not norm_path.startswith("/api/v1/"):
        return True
    if norm_path.startswith("/api/v1/payments/sepay/webhook"):
        return True

    if upper_method == "GET":
        if norm_path == "/api/v1/documents" and query_string:
            qs = parse_qs(query_string, keep_blank_values=False)
            if "course_id" in qs:
                return True
        if any(pattern.match(norm_path) for pattern in _POLLING_GET_PATTERNS):
            return True

    return False


def classify_policy(method: str, path: str, *, is_authenticated: bool) -> str:
    """Classify a non-exempt `/api/v1/*` request into a rate-limit policy bucket."""
    if not is_authenticated:
        return "anon_ip"

    upper_method = method.upper()
    norm_path = path.rstrip("/") or "/"

    if upper_method == "POST":
        if any(pattern.match(norm_path) for pattern in _AI_BURST_POST_PATTERNS):
            return "ai_burst"
        if any(pattern.match(norm_path) for pattern in _HEAVY_IO_POST_PATTERNS):
            return "heavy_io"
    elif upper_method == "GET":
        if any(pattern.match(norm_path) for pattern in _HEAVY_IO_GET_PATTERNS):
            return "heavy_io"

    return "general"


class RateLimitMiddleware:
    """ASGI middleware enforcing per-minute fixed-window Redis rate limits on API Backend."""

    def __init__(
        self,
        app: ASGIApp,
        rate_limit_service: RateLimitService | None = None,
    ) -> None:
        self.app = app
        self._rate_limit_service = rate_limit_service

    def _service(self) -> RateLimitService:
        return self._rate_limit_service if self._rate_limit_service is not None else get_rate_limit_service()

    async def _resolve_subject_and_plan(self, scope: Scope) -> tuple[str, bool, str]:
        """Resolve (subject, is_authenticated, plan_code) without hitting PostgreSQL."""
        request = Request(scope)
        auth_header = request.headers.get("authorization", "")
        if auth_header.lower().startswith("bearer "):
            token = auth_header[7:].strip()
            if token:
                try:
                    payload = decode_jwt_token(token)
                    if payload.get("type") == "access":
                        sub = str(payload.get("sub") or "").strip()
                        if sub:
                            plan_code = str(payload.get("plan_code") or "free").lower()
                            try:
                                cached = await get_cached_auth_user(uuid.UUID(sub))
                                if cached is not None and cached.current_plan_code:
                                    plan_code = str(cached.current_plan_code).lower()
                            except ValueError:
                                pass
                            return f"user:{sub}", True, plan_code
                except TokenError:
                    pass

        client_ip = get_client_ip(request)
        return f"ip:{client_ip}", False, "free"

    @staticmethod
    def _limit_for_policy(policy: str, plan_code: str) -> int:
        if policy == "anon_ip":
            return settings.rate_limit_anon_ip_per_min
        if policy == "ai_burst":
            return (
                settings.rate_limit_ai_burst_pro_per_min
                if plan_code == "pro"
                else settings.rate_limit_ai_burst_free_per_min
            )
        if policy == "heavy_io":
            return settings.rate_limit_heavy_io_per_min
        return settings.rate_limit_general_per_min

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        method = str(scope.get("method", "GET"))
        path = str(scope.get("path", "/"))
        raw_qs = scope.get("query_string", b"")
        query_string = raw_qs.decode("latin1") if isinstance(raw_qs, (bytes, bytearray)) else str(raw_qs)

        if is_rate_limit_exempt(method, path, query_string):
            await self.app(scope, receive, send)
            return

        subject, is_authenticated, plan_code = await self._resolve_subject_and_plan(scope)
        policy = classify_policy(method, path, is_authenticated=is_authenticated)
        limit = self._limit_for_policy(policy, plan_code)
        window_seconds = settings.rate_limit_window_seconds

        result = await self._service().check_and_increment(
            policy=policy,
            subject=subject,
            limit=limit,
            window_seconds=window_seconds,
        )

        rl_headers = {
            "X-RateLimit-Limit": str(result.limit),
            "X-RateLimit-Remaining": str(result.remaining),
            "X-RateLimit-Reset": str(result.reset_epoch),
        }

        if not result.allowed:
            if settings.rate_limit_enforce:
                logger.warning(
                    "rate_limit_blocked policy=%s subject=%s count=%d limit=%d path=%s",
                    policy,
                    subject,
                    result.count,
                    result.limit,
                    path,
                )
                response = JSONResponse(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    headers={
                        **rl_headers,
                        "Retry-After": str(result.retry_after),
                    },
                    content={
                        "success": False,
                        "error": {
                            "code": "RATE_LIMIT_EXCEEDED",
                            "message": (
                                f"Bạn thao tác hơi nhanh, vui lòng thử lại sau {result.retry_after} giây."
                            ),
                            "details": {
                                "policy": policy,
                                "limit": result.limit,
                                "retry_after": result.retry_after,
                            },
                        },
                    },
                )
                await response(scope, receive, send)
                return

            logger.warning(
                "rate_limit_would_block policy=%s subject=%s count=%d limit=%d path=%s",
                policy,
                subject,
                result.count,
                result.limit,
                path,
            )

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for k, v in rl_headers.items():
                    headers[k] = v
            await send(message)

        await self.app(scope, receive, send_with_headers)


__all__ = [
    "RateLimitMiddleware",
    "classify_policy",
    "is_rate_limit_exempt",
]
