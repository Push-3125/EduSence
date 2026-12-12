"""Standardized API error envelope and global exception handlers."""

import inspect
import logging
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


class AllAIProvidersUnavailableError(RuntimeError):
    """Raised when all configured AI tiers (Cloud + Local Ollama) are unavailable."""

    def __init__(
        self,
        message: str = "All AI providers are unavailable.",
        *,
        fallback_reason: str = "all_tiers_failed",
    ) -> None:
        super().__init__(message)
        self.fallback_reason = fallback_reason


class TokenBudgetUnavailableError(RuntimeError):
    """Raised when the token budget backend (Redis) is unreachable (fail-closed)."""


class TokenBudgetError(Exception):
    """Base error for token budget service."""


class TokenBudgetExceededError(TokenBudgetError):
    """Raised when daily cloud token budget is reached while Local Ollama is disabled (HTTP 429)."""

    def __init__(self, used_tokens: int, daily_budget: int, plan_code: str = "free") -> None:
        self.used_tokens = int(used_tokens)
        self.daily_budget = int(daily_budget)
        self.plan_code = (plan_code or "free").strip().lower()
        super().__init__(
            f"Daily token budget exceeded ({self.used_tokens}/{self.daily_budget}) for {self.plan_code} plan."
        )


class GeminiAdapterError(Exception):
    """Base exception for all Gemini adapter errors."""


class GeminiRateLimitError(GeminiAdapterError):
    """Raised when Gemini API rate limit or quota is exceeded (HTTP 429)."""


class GeminiServiceUnavailableError(GeminiAdapterError):
    """Raised when Gemini API is temporarily overloaded or unavailable (HTTP 503)."""


class GeminiTimeoutError(GeminiAdapterError):
    """Raised when a request to Gemini API times out."""


class GeminiConfigurationError(GeminiAdapterError):
    """Raised when Gemini adapter is misconfigured."""


class GeminiCircuitOpenError(GeminiAdapterError):
    """Raised when a request is rejected because the circuit breaker is OPEN."""

    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class EmbeddingAdapterError(Exception):
    """Base exception for all embedding adapter errors."""


class EmbeddingConfigurationError(EmbeddingAdapterError):
    """Raised when the embedding provider is misconfigured."""


class EmbeddingProviderError(EmbeddingAdapterError):
    """Raised when generating embeddings fails."""


class JevAdapterError(Exception):
    """Raised when Jev API communication, rate limit, timeout, or parsing fails."""


class NotebookLMError(Exception):
    """Base exception for all NotebookLM provider errors."""


class NotebookLMConfigurationError(NotebookLMError):
    """Raised when NotebookLM fallback is disabled or session encryption config is invalid."""


class NotebookLMQuotaError(NotebookLMError):
    """Raised when NotebookLM upstream rejects a request due to quota/rate limits."""


class NotebookLMServiceError(NotebookLMError):
    """Raised when NotebookLM upstream encounters 5xx, timeout, network, or circuit-open errors."""

    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class NotebookLMSessionExpiredError(NotebookLMError):
    """Raised when NotebookLM session/cookies are expired or rejected (401/403)."""


class NotebookLMNotSyncedError(NotebookLMError):
    """Raised when a course has not been synced to an isolated NotebookLM notebook yet."""

    def __init__(self, message: str, course_id: Any = None) -> None:
        super().__init__(message)
        self.course_id = course_id


class PlanLimitExceededError(Exception):
    """Raised when a student hits a plan-level limit (file size, page count, active courses)."""

    def __init__(
        self,
        message: str,
        *,
        limit_type: str,
        current_value: int | float,
        max_value: int | float,
        plan_code: str = "free",
    ) -> None:
        super().__init__(message)
        self.message = message
        self.limit_type = limit_type
        self.current_value = current_value
        self.max_value = max_value
        self.plan_code = (plan_code or "free").strip().lower()


class ChapterLockTimeoutError(Exception):
    """Raised when a course chapter advisory lock cannot be acquired within lock_timeout."""

    def __init__(
        self,
        message: str = "Khóa học đang có thay đổi cấu trúc chương, vui lòng thử lại.",
    ) -> None:
        super().__init__(message)
        self.message = message


class ChapterLockRequiredError(RuntimeError):
    """Raised when a ChapterRepository write occurs without an active course advisory lock."""


from app.core.ai_types import sanitize_error_message  # noqa: E402

logger = logging.getLogger("edusense.errors")

DEGRADED_MESSAGE_QUOTA_OR_SERVICE: str = (
    "Trợ lý AI hiện đang quá tải hoặc tạm hết hạn mức xử lý. Bạn vui lòng thử lại sau ít phút nhé."
)
DEGRADED_MESSAGE_SESSION_EXPIRED: str = (
    "Hệ thống trợ lý AI đang được bảo trì kết nối. Bạn có thể tham khảo nội dung tại mục Tóm tắt chương trong lúc"
    " chờ đợi."
)
DEGRADED_MESSAGE_SYNC_IN_PROGRESS: str = (
    "Tài liệu của khóa học đang được đồng bộ lên hệ thống dự phòng. Vui lòng thử lại sau giây lát."
)


@dataclass(frozen=True)
class ChatDegradationSpec:
    """Standardized graceful degradation metadata for chat fallback failures."""

    reason: str
    degraded_message: str


class GlobalChatExceptionHandler:
    """Centralized handler converting NotebookLM fallback errors into graceful degradation."""

    @staticmethod
    def classify(exc: Exception) -> ChatDegradationSpec | None:
        """Map a NotebookLM fallback exception to its exact Vietnamese degradation spec."""
        if isinstance(exc, (NotebookLMQuotaError, NotebookLMServiceError)):
            return ChatDegradationSpec(
                reason="quota_or_service_error",
                degraded_message=DEGRADED_MESSAGE_QUOTA_OR_SERVICE,
            )
        if isinstance(exc, NotebookLMSessionExpiredError):
            return ChatDegradationSpec(
                reason="session_expired",
                degraded_message=DEGRADED_MESSAGE_SESSION_EXPIRED,
            )
        if isinstance(exc, NotebookLMNotSyncedError):
            return ChatDegradationSpec(
                reason="sync_in_progress",
                degraded_message=DEGRADED_MESSAGE_SYNC_IN_PROGRESS,
            )
        return None

    @classmethod
    async def handle(
        cls,
        exc: Exception,
        *,
        on_quota_or_service: Callable[[], Any | Awaitable[Any]] | None = None,
        on_session_expired: Callable[[], Any | Awaitable[Any]] | None = None,
        on_not_synced: Callable[[], Any | Awaitable[Any]] | None = None,
    ) -> ChatDegradationSpec:
        """Execute scenario-specific side effects and return the degradation specification."""
        spec = cls.classify(exc)
        if spec is None:
            raise exc

        safe_err = sanitize_error_message(str(exc), max_length=500) or type(exc).__name__

        if spec.reason == "quota_or_service_error":
            logger.error("NotebookLM fallback unavailable (%s): %s", type(exc).__name__, safe_err)
            if on_quota_or_service is not None:
                res = on_quota_or_service()
                if inspect.isawaitable(res):
                    await res
        elif spec.reason == "session_expired":
            logger.error("NotebookLM fallback session expired: %s", safe_err)
            if on_session_expired is not None:
                res = on_session_expired()
                if inspect.isawaitable(res):
                    await res
        elif spec.reason == "sync_in_progress":
            logger.warning("NotebookLM course sync required before fallback: %s", safe_err)
            if on_not_synced is not None:
                res = on_not_synced()
                if inspect.isawaitable(res):
                    await res

        return spec


def _sanitize_validation_errors(errors: Sequence[Any]) -> list[dict[str, Any]]:
    """Strip echoed raw user inputs and stringify ctx values in 422 validation errors (P4.5 [M1])."""
    sanitized: list[dict[str, Any]] = []
    for err in errors:
        item = dict(err) if isinstance(err, dict) else {"msg": str(err)}
        item.pop("input", None)
        ctx = item.get("ctx")
        if isinstance(ctx, dict):
            item["ctx"] = {k: str(v) for k, v in ctx.items()}
        elif ctx is not None:
            item["ctx"] = str(ctx)
        sanitized.append(item)
    return sanitized


def create_error_response(
    status_code: int,
    code: str,
    message: str,
    details: Any = None,
    *,
    headers: dict[str, str] | None = None,
    correlation_id: str | None = None,
) -> JSONResponse:
    """Construct a standardized JSONResponse with ErrorEnvelope structure."""
    error_body: dict[str, Any] = {
        "code": code,
        "message": message,
        "details": details,
    }
    if correlation_id is not None:
        error_body["correlation_id"] = correlation_id
    payload = {
        "success": False,
        "error": error_body,
    }
    return JSONResponse(status_code=status_code, content=payload, headers=headers)


def register_exception_handlers(app: FastAPI) -> None:
    """Register application-wide exception handlers with standard error envelope."""

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        from app.core.logging import get_correlation_id

        code = f"HTTP_{exc.status_code}"
        message = exc.detail if isinstance(exc.detail, str) else "HTTP Exception"
        details = exc.detail if not isinstance(exc.detail, str) else None
        cid = get_correlation_id() if exc.status_code >= 500 else None
        return create_error_response(
            status_code=exc.status_code,
            code=code,
            message=message,
            details=details,
            headers=dict(exc.headers) if exc.headers else None,
            correlation_id=cid,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
        return create_error_response(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="VALIDATION_ERROR",
            message="Request input validation failed.",
            details=_sanitize_validation_errors(exc.errors()),
        )

    @app.exception_handler(NotebookLMQuotaError)
    @app.exception_handler(NotebookLMServiceError)
    @app.exception_handler(NotebookLMSessionExpiredError)
    @app.exception_handler(NotebookLMNotSyncedError)
    async def notebooklm_degradation_handler(_: Request, exc: Exception) -> JSONResponse:
        spec = GlobalChatExceptionHandler.classify(exc)
        if spec is None:
            spec = ChatDegradationSpec(
                reason="quota_or_service_error",
                degraded_message=DEGRADED_MESSAGE_QUOTA_OR_SERVICE,
            )
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={
                "success": True,
                "data": {
                    "message": None,
                    "is_ai_generated": False,
                    "degraded": True,
                    "reason": spec.reason,
                    "degraded_message": spec.degraded_message,
                },
                "message": spec.degraded_message,
            },
        )

    @app.exception_handler(AllAIProvidersUnavailableError)
    async def all_ai_providers_unavailable_handler(
        _: Request, exc: AllAIProvidersUnavailableError
    ) -> JSONResponse:
        """Tier 4 Graceful Degradation safety net: return HTTP 202 when all AI tiers fail."""
        degraded_msg = (
            "Hệ thống AI hiện đang tạm gián đoạn hoặc đã vượt hạn mức token hôm nay "
            "(cả Cloud AI và Local Ollama đều tạm không khả dụng). "
            "Vui lòng nhấn Thử lại sau ít phút."
        )
        return JSONResponse(
            status_code=status.HTTP_202_ACCEPTED,
            content={
                "success": True,
                "degraded": True,
                "retryable": True,
                "provider_used": "degraded",
                "fallback_reason": exc.fallback_reason,
                "data": None,
                "message": degraded_msg,
            },
        )

    @app.exception_handler(TokenBudgetUnavailableError)
    async def token_budget_unavailable_handler(
        _: Request, _exc: TokenBudgetUnavailableError
    ) -> JSONResponse:
        """Fail-closed response when Redis token budget store is unavailable."""
        return create_error_response(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            code="TOKEN_BUDGET_UNAVAILABLE",
            message="Hệ thống kiểm soát hạn mức AI tạm thời không khả dụng. Vui lòng thử lại sau ít phút.",
            details=None,
        )

    @app.exception_handler(TokenBudgetExceededError)
    async def token_budget_exceeded_handler(
        _: Request, exc: TokenBudgetExceededError
    ) -> JSONResponse:
        """Return HTTP 429 when daily token budget is reached (never auto-falls back to Ollama)."""
        if exc.plan_code == "free":
            msg = (
                f"Bạn đã dùng hết hạn mức token AI trong ngày ({exc.used_tokens:,}/{exc.daily_budget:,} tokens). "
                "Nâng cấp gói Pro để nhận 80.000 tokens/ngày và 300 lượt AI mỗi ngày."
            )
        else:
            msg = (
                f"Bạn đã dùng hết hạn mức token AI trong ngày ({exc.used_tokens:,}/{exc.daily_budget:,} tokens). "
                "Hạn mức sẽ được đặt lại vào 00:00 UTC ngày mai."
            )
        return create_error_response(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            code="TOKEN_BUDGET_EXCEEDED",
            message=msg,
            details={
                "plan_code": exc.plan_code,
                "used_tokens": exc.used_tokens,
                "daily_budget": exc.daily_budget,
                "upgrade_url": "/pricing" if exc.plan_code == "free" else None,
            },
        )

    @app.exception_handler(PlanLimitExceededError)
    async def plan_limit_exceeded_handler(
        _: Request, exc: PlanLimitExceededError
    ) -> JSONResponse:
        """Return HTTP 403 PLAN_LIMIT_EXCEEDED when user exceeds plan file/page/course cap."""
        return create_error_response(
            status_code=status.HTTP_403_FORBIDDEN,
            code="PLAN_LIMIT_EXCEEDED",
            message=exc.message,
            details={
                "limit_type": exc.limit_type,
                "current_value": exc.current_value,
                "max_value": exc.max_value,
                "plan_code": exc.plan_code,
                "upgrade_url": "/pricing",
            },
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_: Request, exc: Exception) -> JSONResponse:
        from app.core.logging import get_correlation_id

        logger.exception("Unhandled server error: %s", exc)
        return create_error_response(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="INTERNAL_SERVER_ERROR",
            message="An unexpected internal server error occurred.",
            details=None,
            correlation_id=get_correlation_id(),
        )
