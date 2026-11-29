"""Standardized API error envelope and global exception handlers."""

import inspect
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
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


from app.providers.notebooklm_provider import (  # noqa: E402
    NotebookLMNotSyncedError,
    NotebookLMQuotaError,
    NotebookLMServiceError,
    NotebookLMSessionExpiredError,
)
from app.providers.usage_logger import sanitize_error_message

logger = logging.getLogger("edusense.errors")

DEGRADED_MESSAGE_QUOTA_OR_SERVICE: str = (
    "Trợ lý AI hiện đang quá tải hoặc tạm hết hạn mức xử lý. Bạn vui lòng thử lại sau ít phút nhé."
)
DEGRADED_MESSAGE_SESSION_EXPIRED: str = (
    "Hệ thống trợ lý AI đang được bảo trì kết nối. Bạn có thể tham khảo nội dung tại mục Tóm tắt chương trong lúc chờ đợi."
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


class ErrorDetail(BaseModel):
    """Payload format for standardized error responses."""

    code: str
    message: str
    details: Any = None


class ErrorEnvelope(BaseModel):
    """Standardized API error response envelope: {success: false, error: {...}}."""

    success: bool = False
    error: ErrorDetail


def create_error_response(
    status_code: int,
    code: str,
    message: str,
    details: Any = None,
) -> JSONResponse:
    """Construct a standardized JSONResponse with ErrorEnvelope structure."""
    payload = {
        "success": False,
        "error": {
            "code": code,
            "message": message,
            "details": details,
        },
    }
    return JSONResponse(status_code=status_code, content=payload)


def register_exception_handlers(app: FastAPI) -> None:
    """Register application-wide exception handlers with standard error envelope."""

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = f"HTTP_{exc.status_code}"
        message = exc.detail if isinstance(exc.detail, str) else "HTTP Exception"
        details = exc.detail if not isinstance(exc.detail, str) else None
        return create_error_response(
            status_code=exc.status_code,
            code=code,
            message=message,
            details=details,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
        return create_error_response(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="VALIDATION_ERROR",
            message="Request input validation failed.",
            details=exc.errors(),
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

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled server error: %s", exc)
        return create_error_response(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="INTERNAL_SERVER_ERROR",
            message="An unexpected internal server error occurred.",
            details=None,
        )
