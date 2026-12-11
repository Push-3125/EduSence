"""ASGI Correlation ID & structured request-logging middleware.

Generates or propagates `X-Correlation-ID` across HTTP requests (edusense-backend
and edusense-ai) and attaches latency_ms to structured JSON logs.
"""

from __future__ import annotations

import logging
import re
import time
from typing import Any

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.ai_types import start_llm_usage_scope
from app.core.logging import (
    CORRELATION_ID_HEADER,
    correlation_id_ctx,
    set_correlation_id,
    set_log_user_id,
)

logger = logging.getLogger("edusense.http")

_CORRELATION_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


class CorrelationIDMiddleware:
    """Pure ASGI middleware propagating X-Correlation-ID and logging request latency."""

    def __init__(self, app: ASGIApp, service_name: str = "edusense-backend") -> None:
        self.app = app
        self.service_name = service_name

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        header_key = CORRELATION_ID_HEADER.lower().encode("ascii")
        incoming_cid: str | None = None
        for k, v in scope.get("headers", ()):
            if k.lower() == header_key:
                candidate = v.decode("latin-1", errors="ignore").strip()
                if _CORRELATION_ID_RE.fullmatch(candidate):
                    incoming_cid = candidate
                break

        cid = set_correlation_id(incoming_cid)
        set_log_user_id(None)
        start = time.perf_counter()
        status_code = 500

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message.get("status", 200))
                headers: list[tuple[bytes, bytes]] = list(message.get("headers", []))
                headers = [h for h in headers if h[0].lower() != header_key]
                headers.append((header_key, cid.encode("ascii")))
                message["headers"] = headers
            await send(message)

        try:
            with start_llm_usage_scope():
                await self.app(scope, receive, send_wrapper)
        finally:
            latency_ms = (time.perf_counter() - start) * 1000.0
            method = scope.get("method", "")
            path = scope.get("path", "")
            extra: dict[str, Any] = {
                "service": self.service_name,
                "correlation_id": cid,
                "method": method,
                "path": path,
                "status_code": status_code,
                "latency_ms": latency_ms,
            }
            logger.info("%s %s -> %d (%.1fms)", method, path, status_code, latency_ms, extra=extra)
            correlation_id_ctx.set("")
            set_log_user_id(None)


__all__ = ["CorrelationIDMiddleware"]
