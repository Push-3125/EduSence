"""Selective ASGI GZip compression middleware for EduSense API Backend (B1).

Compresses eligible responses (JSON, HTML, text, etc.) >= minimum_size at a balanced
CPU level (default compresslevel=5) while bypassing already-compressed binary formats
(PDF, DOCX/XLSX/PPTX, ZIP, images, audio, video, octet-stream), SSE streams, and
responses that already carry a Content-Encoding header.
"""

from __future__ import annotations

import gzip
import io
from typing import Any

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

NON_COMPRESSIBLE_EXACT_TYPES: frozenset[str] = frozenset(
    {
        "application/pdf",
        "application/zip",
        "application/octet-stream",
        "text/event-stream",
    }
)

NON_COMPRESSIBLE_PREFIXES: tuple[str, ...] = (
    "application/vnd.openxmlformats-",
    "image/",
    "video/",
    "audio/",
)


def is_compressible_content_type(content_type: str | None) -> bool:
    """Return False for pre-compressed binary formats and streaming SSE responses."""
    if not content_type:
        return True
    media_type = content_type.split(";", 1)[0].strip().lower()
    if media_type in NON_COMPRESSIBLE_EXACT_TYPES:
        return False
    return not media_type.startswith(NON_COMPRESSIBLE_PREFIXES)


class SelectiveGZipMiddleware:
    """ASGI middleware applying selective GZip compression controllable via ENABLE_APP_GZIP."""

    def __init__(
        self,
        app: ASGIApp,
        minimum_size: int = 1000,
        compresslevel: int = 5,
        enabled: bool = True,
    ) -> None:
        self.app = app
        self.minimum_size = minimum_size
        self.compresslevel = compresslevel
        self.enabled = enabled

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if not self.enabled or scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        accept_encoding = headers.get("accept-encoding", "")
        if "gzip" not in accept_encoding.lower():
            await self.app(scope, receive, send)
            return

        responder = _SelectiveGZipResponder(
            app=self.app,
            minimum_size=self.minimum_size,
            compresslevel=self.compresslevel,
        )
        await responder(scope, receive, send)


class _SelectiveGZipResponder:
    """Per-request ASGI responder handling selective GZip compression."""

    def __init__(self, app: ASGIApp, minimum_size: int, compresslevel: int) -> None:
        self.app = app
        self.minimum_size = minimum_size
        self.compresslevel = compresslevel
        self.send: Send = _unattached_send
        self.initial_message: Message = {}
        self.started = False
        self.passthrough = False
        self.gzip_buffer = io.BytesIO()
        self.gzip_file = gzip.GzipFile(
            mode="wb", fileobj=self.gzip_buffer, compresslevel=compresslevel
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        self.send = send
        with self.gzip_buffer, self.gzip_file:
            await self.app(scope, receive, self.send_with_gzip)

    async def send_with_gzip(self, message: Message) -> None:
        message_type = message["type"]
        if message_type == "http.response.start":
            self.initial_message = message
            headers = Headers(raw=message.get("headers", []))
            existing_encoding = headers.get("content-encoding", "").strip().lower()
            content_type = headers.get("content-type", "")
            if (existing_encoding and existing_encoding != "identity") or not is_compressible_content_type(
                content_type
            ):
                self.passthrough = True
                self.started = True
                await self.send(message)
            return

        if message_type == "http.response.body":
            if self.passthrough:
                await self.send(message)
                return

            body: bytes = message.get("body", b"")
            more_body: bool = message.get("more_body", False)

            if not self.started and not more_body:
                self.started = True
                if len(body) < self.minimum_size:
                    await self.send(self.initial_message)
                    await self.send(message)
                    return

                self.gzip_file.write(body)
                self.gzip_file.close()
                compressed = self.gzip_buffer.getvalue()

                headers = MutableHeaders(raw=self.initial_message["headers"])
                headers["Content-Encoding"] = "gzip"
                headers["Content-Length"] = str(len(compressed))
                headers.add_vary_header("Accept-Encoding")
                message["body"] = compressed

                await self.send(self.initial_message)
                await self.send(message)
                return

            if not self.started:
                self.started = True
                headers = MutableHeaders(raw=self.initial_message["headers"])
                headers["Content-Encoding"] = "gzip"
                headers.add_vary_header("Accept-Encoding")
                if "content-length" in headers:
                    del headers["content-length"]

                self.gzip_file.write(body)
                if not more_body:
                    self.gzip_file.close()
                compressed = self.gzip_buffer.getvalue()
                self.gzip_buffer.seek(0)
                self.gzip_buffer.truncate()
                message["body"] = compressed

                await self.send(self.initial_message)
                await self.send(message)
                return

            self.gzip_file.write(body)
            if not more_body:
                self.gzip_file.close()
            compressed = self.gzip_buffer.getvalue()
            self.gzip_buffer.seek(0)
            self.gzip_buffer.truncate()
            message["body"] = compressed
            await self.send(message)


async def _unattached_send(message: Message) -> Any:
    raise RuntimeError("send awaitable not set")


__all__ = ["SelectiveGZipMiddleware", "is_compressible_content_type"]
