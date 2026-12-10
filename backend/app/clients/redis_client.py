"""Shared asynchronous Redis and HTTP client connection pools."""

from __future__ import annotations

import asyncio
import logging

import httpx
from redis.asyncio import Redis
from redis.asyncio import from_url as redis_from_url
from redis.exceptions import RedisError

from app.core.config import settings

logger = logging.getLogger("edusense.clients.pool")

REDIS_ERRORS: tuple[type[BaseException], ...] = (
    RedisError,
    ConnectionError,
    TimeoutError,
    OSError,
)

_redis_client: Redis | None = None
_redis_loop_id: int | None = None

_http_client: httpx.AsyncClient | None = None
_http_loop_id: int | None = None


def get_redis_client() -> Redis:
    """Return a shared, event-loop-aware asynchronous Redis client pool."""
    global _redis_client, _redis_loop_id
    try:
        current_loop_id = id(asyncio.get_running_loop())
    except RuntimeError:
        current_loop_id = None

    if _redis_client is None or (
        _redis_loop_id is not None and _redis_loop_id != current_loop_id
    ):
        old_client = _redis_client
        if old_client is not None:
            try:
                old_pool = getattr(old_client, "connection_pool", None)
                if old_pool is not None:
                    old_pool.reset()
            except Exception as exc:
                logger.debug("Cleanup of superseded Redis pool skipped: %s", exc)
        _redis_client = redis_from_url(
            settings.redis_url,
            encoding="utf-8",
            decode_responses=True,
            max_connections=32,
            socket_connect_timeout=2.0,
            socket_timeout=2.0,
        )
        _redis_loop_id = current_loop_id
    assert _redis_client is not None
    return _redis_client


async def close_redis_client() -> None:
    """Close and reset the shared asynchronous Redis client pool."""
    global _redis_client, _redis_loop_id
    if _redis_client is not None:
        try:
            await _redis_client.aclose()
        except Exception as exc:
            logger.debug("Error closing shared Redis client: %s", exc)
        _redis_client = None
        _redis_loop_id = None


def get_shared_http_client() -> httpx.AsyncClient:
    """Return a shared, event-loop-aware httpx.AsyncClient with TCP/TLS pooling."""
    global _http_client, _http_loop_id
    try:
        current_loop_id = id(asyncio.get_running_loop())
    except RuntimeError:
        current_loop_id = None

    if (
        _http_client is None
        or _http_client.is_closed
        or (_http_loop_id is not None and _http_loop_id != current_loop_id)
    ):
        _http_client = httpx.AsyncClient(
            timeout=10.0,
            limits=httpx.Limits(max_keepalive_connections=20, max_connections=50),
        )
        _http_loop_id = current_loop_id
    assert _http_client is not None
    return _http_client


async def close_shared_http_client() -> None:
    """Close and reset the shared httpx.AsyncClient pool."""
    global _http_client, _http_loop_id
    if _http_client is not None:
        try:
            await _http_client.aclose()
        except Exception as exc:
            logger.debug("Error closing shared HTTP client: %s", exc)
        _http_client = None
        _http_loop_id = None


__all__ = [
    "REDIS_ERRORS",
    "close_redis_client",
    "close_shared_http_client",
    "get_redis_client",
    "get_shared_http_client",
]
