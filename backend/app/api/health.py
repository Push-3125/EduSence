"""Health check and readiness verification endpoints (thin router delegating to HealthService)."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, Response, status

from app.core.config import settings
from app.core.logging import get_correlation_id
from app.services.health_service import (
    CHECK_TIMEOUT_SECONDS,
    _check_minio_sync,
    check_database,
    check_minio,
    check_redis,
)

router = APIRouter(tags=["health"])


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


__all__ = [
    "CHECK_TIMEOUT_SECONDS",
    "_check_minio_sync",
    "check_database",
    "check_minio",
    "check_redis",
    "health_liveness",
    "health_readiness",
    "router",
]
