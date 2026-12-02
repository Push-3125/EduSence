"""Structured JSON logging and distributed X-Correlation-ID context management."""

from __future__ import annotations

import json
import logging
import sys
import uuid
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

CORRELATION_ID_HEADER = "X-Correlation-ID"

correlation_id_ctx: ContextVar[str] = ContextVar("correlation_id", default="")
user_id_ctx: ContextVar[str] = ContextVar("log_user_id", default="")


def get_correlation_id() -> str:
    """Return active correlation ID or empty string if unset."""
    return correlation_id_ctx.get()


def set_correlation_id(cid: str | None = None) -> str:
    """Set and return a correlation ID (generates UUID4 if none provided)."""
    value = (cid or "").strip() or str(uuid.uuid4())
    correlation_id_ctx.set(value)
    return value


def set_log_user_id(user_id: str | None) -> None:
    """Attach authenticated user identifier to structured log context."""
    user_id_ctx.set((user_id or "").strip())


class StructuredJSONFormatter(logging.Formatter):
    """Emit single-line JSON log records with correlation_id, service, user_id, and latency_ms."""

    def __init__(self, service_name: str = "edusense-backend") -> None:
        super().__init__()
        self.service_name = service_name

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "service": getattr(record, "service", self.service_name),
            "logger": record.name,
            "correlation_id": getattr(record, "correlation_id", "") or get_correlation_id() or None,
            "user_id": getattr(record, "user_id", "") or user_id_ctx.get() or None,
            "message": record.getMessage(),
        }
        latency_ms = getattr(record, "latency_ms", None)
        if latency_ms is not None:
            payload["latency_ms"] = round(float(latency_ms), 2)
        for extra_key in ("method", "path", "status_code", "task_id", "task_name"):
            val = getattr(record, extra_key, None)
            if val is not None:
                payload[extra_key] = val
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_structured_logging(
    service_name: str = "edusense-backend",
    level: int = logging.INFO,
) -> None:
    """Configure root Python logger to emit structured JSON records to stdout."""
    root_logger = logging.getLogger()
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(StructuredJSONFormatter(service_name=service_name))
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.setLevel(level)


__all__ = [
    "CORRELATION_ID_HEADER",
    "StructuredJSONFormatter",
    "configure_structured_logging",
    "correlation_id_ctx",
    "get_correlation_id",
    "set_correlation_id",
    "set_log_user_id",
    "user_id_ctx",
]
