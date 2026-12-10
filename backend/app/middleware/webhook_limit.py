"""ASGI streaming body-size limit middleware for SePay webhook endpoints (P6.2 [M7])."""

from __future__ import annotations

from typing import Any

from fastapi import status
from starlette.exceptions import HTTPException as StarletteHTTPException


class WebhookPayloadLimitMiddleware:
    """ASGI streaming middleware enforcing a 64KB body size limit for webhook endpoints.

    Evaluates Content-Length early if present, and streams chunks with cumulative byte counting
    to immediately reject oversized requests (413) even when Content-Length is missing or chunked.
    """

    def __init__(
        self,
        app: Any,
        max_bytes: int = 65536,
        path_prefix: str = "/api/v1/payments/sepay/webhook",
    ) -> None:
        self.app = app
        self.max_bytes = max_bytes
        self.path_prefix = path_prefix

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] != "http" or not scope.get("path", "").startswith(self.path_prefix):
            await self.app(scope, receive, send)
            return

        content_length: int | None = None
        for name, val in scope.get("headers", []):
            if name.lower() == b"content-length":
                try:
                    content_length = int(val.decode("latin1"))
                except ValueError:
                    pass
                break

        received_bytes = 0

        async def limited_receive() -> dict[str, Any]:
            nonlocal received_bytes
            if content_length is not None and content_length > self.max_bytes:
                raise StarletteHTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail="Payload exceeds maximum limit (64KB).",
                )
            message = await receive()
            if message.get("type") == "http.request":
                body = message.get("body", b"")
                received_bytes += len(body)
                if received_bytes > self.max_bytes:
                    raise StarletteHTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail="Payload exceeds maximum limit (64KB).",
                    )
            return message

        await self.app(scope, limited_receive, send)


__all__ = ["WebhookPayloadLimitMiddleware"]
