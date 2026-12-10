"""Health check and readiness verification endpoints."""

import asyncio
import logging
from typing import Any

from fastapi import APIRouter, Response, status
from sqlalchemy import text

from app.clients.redis_client import get_redis_client
from app.clients.storage_client import get_storage_client
from app.core.config import settings
from app.core.database import async_session_factory
from app.core.logging import get_correlation_id

logger = logging.getLogger("edusense.api.health")

router = APIRouter(tags=["health"])

CHECK_TIMEOUT_SECONDS = 2.0


async def check_database() -> dict[str, Any]:
    """Verify PostgreSQL connectivity and query execution."""
    try:
        async with asyncio.timeout(CHECK_TIMEOUT_SECONDS):
            async with async_session_factory() as session:
                result = await session.execute(text("SELECT 1"))
                row = result.scalar_one_or_none()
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


@router.get("/health", status_code=status.HTTP_200_OK)
def health_liveness() -> dict[str, str]:
    """Liveness probe: returns 200 if the process is responsive."""
    return {"status": "ok", "app": settings.app_name}


@router.get("/health/ready")
async def health_readiness(response: Response) -> dict[str, Any]:
    """Readiness probe: verifies connectivity to PostgreSQL, Redis, and MinIO."""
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

    if not all_healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {
            "status": "unhealthy",
            "app": settings.app_name,
            "correlation_id": get_correlation_id(),
            "checks": checks,
        }

    return {
        "status": "ready",
        "app": settings.app_name,
        "checks": checks,
    }
