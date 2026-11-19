"""Short-TTL Redis cache for authenticated UserDTO resolution.

Adheres to EduSense Redis guidelines:
- Cache keys are namespaced with a bounded TTL (`cache:auth:user:{user_id}`, 60s).
- PostgreSQL remains the source of truth; Redis errors fail open to PostgreSQL.
- Explicitly invalidated whenever user status, plan, profile, verification, or credentials change.
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from app.clients.redis_client import get_redis_client

if TYPE_CHECKING:
    from app.services.auth_service import UserDTO

logger = logging.getLogger("edusense.core.auth_cache")

AUTH_USER_CACHE_PREFIX = "cache:auth:user:"
AUTH_USER_CACHE_TTL_SECONDS = 60


def _build_key(user_id: uuid.UUID) -> str:
    return f"{AUTH_USER_CACHE_PREFIX}{user_id}"


async def get_cached_auth_user(user_id: uuid.UUID) -> UserDTO | None:
    """Retrieve a cached UserDTO from Redis, returning None on miss or Redis error."""
    try:
        raw = await get_redis_client().get(_build_key(user_id))
        if not raw:
            return None
        payload = json.loads(raw)
        from app.services.auth_service import UserDTO

        return UserDTO(
            id=uuid.UUID(payload["id"]),
            email=payload["email"],
            full_name=payload["full_name"],
            role=payload["role"],
            current_plan_code=payload["current_plan_code"],
            is_active=bool(payload["is_active"]),
            is_email_verified=bool(payload["is_email_verified"]),
            created_at=datetime.fromisoformat(payload["created_at"]),
            display_name=payload.get("display_name"),
            avatar_url=payload.get("avatar_url"),
        )
    except Exception as exc:
        logger.debug("Auth cache lookup fallback to DB for %s: %s", user_id, exc)
        return None


async def set_cached_auth_user(
    user_dto: UserDTO,
    ttl_seconds: int = AUTH_USER_CACHE_TTL_SECONDS,
) -> None:
    """Store an authenticated UserDTO in Redis with a bounded TTL."""
    try:
        payload = {
            "id": str(user_dto.id),
            "email": user_dto.email,
            "full_name": user_dto.full_name,
            "role": user_dto.role,
            "current_plan_code": user_dto.current_plan_code,
            "is_active": user_dto.is_active,
            "is_email_verified": user_dto.is_email_verified,
            "created_at": user_dto.created_at.isoformat(),
            "display_name": user_dto.display_name,
            "avatar_url": user_dto.avatar_url,
        }
        await get_redis_client().set(
            _build_key(user_dto.id),
            json.dumps(payload),
            ex=ttl_seconds,
        )
    except Exception as exc:
        logger.debug("Auth cache store skipped for %s: %s", user_dto.id, exc)


async def invalidate_cached_auth_user(user_id: uuid.UUID) -> None:
    """Evict a user's cached UserDTO immediately upon account/profile/plan mutation."""
    try:
        await get_redis_client().delete(_build_key(user_id))
    except Exception as exc:
        logger.debug("Auth cache invalidation skipped for %s: %s", user_id, exc)


__all__ = [
    "AUTH_USER_CACHE_PREFIX",
    "AUTH_USER_CACHE_TTL_SECONDS",
    "get_cached_auth_user",
    "invalidate_cached_auth_user",
    "set_cached_auth_user",
]
