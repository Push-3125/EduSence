"""Health check service verifying PostgreSQL, Redis, and MinIO readiness (P6.1 [H18])."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from app.clients.redis_client import get_redis_client
from app.clients.storage_client import get_storage_client
from app.core.config import settings
from app.repositories.health_repo import HealthRepository

logger = logging.getLogger("edusense.services.health")

CHECK_TIMEOUT_SECONDS = 2.0


async def check_database() -> dict[str, Any]:
    """Verify PostgreSQL connectivity and query execution via HealthRepository."""
    try:
        async with asyncio.timeout(CHECK_TIMEOUT_SECONDS):
            row = await HealthRepository().ping_database()
            if row == 1:
                return {"status": "ok"}
            logger.warning("Database readiness check returned unexpected result: %r", row)
            return {"status": "error", "message": "Database unavailable"}
    except TimeoutError:
        logger.warning("Database readiness check timed out after %ss", CHECK_TIMEOUT_SECONDS)
        return {"status": "error", "message": "Database timed out"}
    except Exception as exc:
        logger.warning("Database readiness check failed: %s", exc)
        return {"status": "error", "message": "Database unavailable"}


async def check_redis() -> dict[str, Any]:
    """Verify Redis server connectivity with PING using shared connection pool."""
    try:
        async with asyncio.timeout(CHECK_TIMEOUT_SECONDS):
            pong = await get_redis_client().ping()
            if pong:
                return {"status": "ok"}
            logger.warning("Redis readiness check PING returned False")
            return {"status": "error", "message": "Redis unavailable"}
    except TimeoutError:
        logger.warning("Redis readiness check timed out after %ss", CHECK_TIMEOUT_SECONDS)
        return {"status": "error", "message": "Redis timed out"}
    except Exception as exc:
        logger.warning("Redis readiness check failed: %s", exc)
        return {"status": "error", "message": "Redis unavailable"}


def _check_minio_sync() -> dict[str, Any]:
    """Synchronous check for MinIO bucket inspection using singleton storage client."""
    get_storage_client().client.bucket_exists(settings.minio_bucket_name)
    return {"status": "ok"}


async def check_minio() -> dict[str, Any]:
    """Verify MinIO object storage connectivity."""
    try:
        async with asyncio.timeout(CHECK_TIMEOUT_SECONDS):
            return await asyncio.to_thread(_check_minio_sync)
    except TimeoutError:
        logger.warning("MinIO readiness check timed out after %ss", CHECK_TIMEOUT_SECONDS)
        return {"status": "error", "message": "Storage timed out"}
    except Exception as exc:
        logger.warning("MinIO readiness check failed: %s", exc)
        return {"status": "error", "message": "Storage unavailable"}


class HealthService:
    """Service orchestrating concurrent infrastructure readiness probes."""

    async def check_readiness(self) -> tuple[bool, dict[str, dict[str, Any]]]:
        """Run database, Redis, and MinIO probes concurrently."""
        db_result, redis_result, minio_result = await asyncio.gather(
            check_database(),
            check_redis(),
            check_minio(),
            return_exceptions=False,
        )
        checks = {
            "database": db_result,
            "redis": redis_result,
            "minio": minio_result,
        }
        all_healthy = all(res.get("status") == "ok" for res in checks.values())
        return all_healthy, checks


__all__ = [
    "CHECK_TIMEOUT_SECONDS",
    "HealthService",
    "_check_minio_sync",
    "check_database",
    "check_minio",
    "check_redis",
]
