"""Internal HTTP Client for communicating with the isolated EduSense AI Service.

Features:
- Pooled httpx.AsyncClient with configurable timeout.
- Exponential backoff retries on transient 502/503/504 and transport errors.
- Lightweight circuit breaker to prevent cascading failures when ai-service is down.
- Mandatory `X-Internal-Service-Token` authentication and `X-Correlation-ID` propagation.
- Supports injecting custom `httpx.AsyncBaseTransport` (e.g. `ASGITransport`) for tests.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

import httpx

from app.core.config import Settings, settings
from app.core.errors import (
    AllAIProvidersUnavailableError,
    GeminiCircuitOpenError,
    GeminiRateLimitError,
    GeminiTimeoutError,
)
from app.core.logging import CORRELATION_ID_HEADER, get_correlation_id

logger = logging.getLogger("edusense.clients.ai")

INTERNAL_SERVICE_TOKEN_HEADER = "X-Internal-Service-Token"
_TRANSIENT_STATUS_CODES = frozenset({502, 503, 504})


class AIServiceClientError(RuntimeError):
    """Base error raised when calling the isolated AI Service fails."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class AIRequestClient:
    """Async REST client for calling `edusense-ai` internal endpoints."""

    def __init__(
        self,
        *,
        base_url: str | None = None,
        service_token: str | None = None,
        timeout_seconds: float | None = None,
        max_retries: int = 2,
        failure_threshold: int | None = None,
        recovery_seconds: int | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        app_settings: Settings | None = None,
    ) -> None:
        cfg = app_settings or settings
        self.base_url = (base_url or cfg.ai_service_url).rstrip("/")
        self.service_token = (
            service_token if service_token is not None else cfg.internal_ai_service_token
        )
        self.timeout_seconds = float(timeout_seconds or cfg.ai_service_timeout_seconds)
        self.max_retries = max(0, int(max_retries))
        self.failure_threshold = int(failure_threshold or cfg.circuit_breaker_failure_threshold)
        self.recovery_seconds = int(recovery_seconds or cfg.circuit_breaker_recovery_seconds)
        self._transport = transport
        self._client: httpx.AsyncClient | None = None
        self._consecutive_failures = 0
        self._circuit_opened_at: float | None = None

    def _get_http_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                timeout=httpx.Timeout(self.timeout_seconds),
                transport=self._transport,
            )
        return self._client

    async def aclose(self) -> None:
        """Close the underlying pooled HTTP client."""
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()
            self._client = None

    def _check_circuit(self) -> None:
        if self._circuit_opened_at is None:
            return
        elapsed = time.monotonic() - self._circuit_opened_at
        if elapsed < self.recovery_seconds:
            remaining = max(1.0, self.recovery_seconds - elapsed)
            raise GeminiCircuitOpenError(
                f"AI Service circuit breaker OPEN; retry after {remaining:.1f}s.",
                retry_after=remaining,
            )
        # Half-open: allow probe request
        self._circuit_opened_at = None
        self._consecutive_failures = max(0, self.failure_threshold - 1)

    def _record_success(self) -> None:
        self._consecutive_failures = 0
        self._circuit_opened_at = None

    def _record_failure(self) -> None:
        self._consecutive_failures += 1
        if self._consecutive_failures >= self.failure_threshold:
            self._circuit_opened_at = time.monotonic()
            logger.error(
                "AIRequestClient circuit breaker OPENED after %d consecutive failures.",
                self._consecutive_failures,
            )

    def _build_headers(self) -> dict[str, str]:
        headers: dict[str, str] = {
            "Content-Type": "application/json",
            INTERNAL_SERVICE_TOKEN_HEADER: self.service_token,
        }
        cid = get_correlation_id()
        if cid:
            headers[CORRELATION_ID_HEADER] = cid
        return headers

    async def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        self._check_circuit()
        client = self._get_http_client()
        last_exc: Exception | None = None

        for attempt in range(self.max_retries + 1):
            try:
                response = await client.post(
                    path,
                    json=payload,
                    headers=self._build_headers(),
                )
            except httpx.TimeoutException as exc:
                last_exc = exc
                self._record_failure()
                if attempt < self.max_retries:
                    await asyncio.sleep(0.4 * (2**attempt))
                    continue
                raise GeminiTimeoutError(f"AI Service timed out on {path}: {exc}") from exc
            except httpx.HTTPError as exc:
                last_exc = exc
                self._record_failure()
                if attempt < self.max_retries:
                    await asyncio.sleep(0.4 * (2**attempt))
                    continue
                raise AllAIProvidersUnavailableError(
                    f"AI Service unreachable on {path}: {exc}"
                ) from exc

            if response.status_code in _TRANSIENT_STATUS_CODES:
                self._record_failure()
                if attempt < self.max_retries:
                    await asyncio.sleep(0.4 * (2**attempt))
                    continue
                raise AllAIProvidersUnavailableError(
                    f"AI Service returned transient HTTP {response.status_code} on {path}."
                )

            if response.status_code == 429:
                raise GeminiRateLimitError(
                    f"AI Service rate/quota limit exceeded on {path}: {response.text[:300]}"
                )

            if response.status_code >= 400:
                raise AIServiceClientError(
                    f"AI Service error {response.status_code} on {path}: {response.text[:300]}",
                    status_code=response.status_code,
                )

            self._record_success()
            data = response.json()
            return data if isinstance(data, dict) else {"result": data}

        raise AIServiceClientError(f"AI Service call failed on {path}: {last_exc}")

    async def chat_reply(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Invoke `/internal/v1/chat` on the isolated AI Service."""
        return await self._post("/internal/v1/chat", payload)

    async def embed_texts(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Invoke `/internal/v1/embed` on the isolated AI Service."""
        return await self._post("/internal/v1/embed", payload)

    async def summarize(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Invoke `/internal/v1/summarize` on the isolated AI Service."""
        return await self._post("/internal/v1/summarize", payload)

    async def generate_questions(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Invoke `/internal/v1/generate-questions` on the isolated AI Service."""
        return await self._post("/internal/v1/generate-questions", payload)

    async def grade_answer(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Invoke `/internal/v1/grade` on the isolated AI Service."""
        return await self._post("/internal/v1/grade", payload)


_default_ai_client: AIRequestClient | None = None


def get_ai_client() -> AIRequestClient:
    """FastAPI dependency returning AIRequestClient singleton."""
    global _default_ai_client
    if _default_ai_client is None:
        _default_ai_client = AIRequestClient()
    return _default_ai_client


def set_ai_client(client: AIRequestClient | None) -> None:
    """Override AIRequestClient singleton (primarily for testing with ASGITransport)."""
    global _default_ai_client
    _default_ai_client = client


__all__ = [
    "AIRequestClient",
    "AIServiceClientError",
    "INTERNAL_SERVICE_TOKEN_HEADER",
    "get_ai_client",
    "set_ai_client",
]
