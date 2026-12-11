"""Short-TTL Redis cache for authenticated UserDTO resolution.

Adheres to EduSense Redis guidelines:
- Cache keys are namespaced with a bounded TTL (`cache:auth:user:{user_id}`, 60s).
- PostgreSQL remains the source of truth; Redis errors fail open to PostgreSQL.
- Explicitly invalidated whenever user status, plan, profile, verification, or credentials change.
"""

from __future__ import annotations

import json
import logging
import time
import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from app.clients.redis_client import REDIS_ERRORS, get_redis_client
from app.core.config import settings

if TYPE_CHECKING:
    from app.services.auth_service import UserDTO

logger = logging.getLogger("edusense.core.auth_cache")

AUTH_USER_CACHE_PREFIX = "cache:auth:user:"
AUTH_USER_CACHE_TTL_SECONDS = 60
TOKEN_INVALID_BEFORE_PREFIX = "token_invalid_before:"
PENDING_AUTH_CACHE_INVALIDATIONS_KEY = "_edusense_pending_auth_cache_invalidations"
_TOKEN_INVALIDATION_ERRORS: tuple[type[BaseException], ...] = (*REDIS_ERRORS, ValueError, TypeError)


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


async def invalidate_cached_auth_user(
    user_id: uuid.UUID,
    *,
    session: Any = None,
) -> None:
    """Evict a user's cached UserDTO after DB commit (or immediately if outside a transaction) (R-8)."""
    if (
        session is not None
        and getattr(session, "_supports_post_commit_invalidation", False) is True
        and callable(getattr(session, "in_transaction", None))
        and session.in_transaction() is True
    ):
        pending = session.info.setdefault(PENDING_AUTH_CACHE_INVALIDATIONS_KEY, set())
        pending.add(user_id)
        return
    try:
        await get_redis_client().delete(_build_key(user_id))
    except Exception as exc:
        logger.debug("Auth cache invalidation skipped for %s: %s", user_id, exc)


async def set_token_invalid_before(
    user_id: uuid.UUID,
    *,
    ttl_seconds: int | None = None,
) -> float:
    """Record a cutoff timestamp so all prior access tokens for user_id are rejected (P4.8 [H7]).

    Fail-open with warning if Redis is unavailable (access token TTL is bounded to 15 min).
    """
    cutoff = time.time() + 0.001
    ttl = ttl_seconds or max(int(settings.access_token_expire_minutes) * 60 + 60, 60)
    try:
        client = get_redis_client()
        await client.set(f"{TOKEN_INVALID_BEFORE_PREFIX}{user_id}", f"{cutoff:.6f}", ex=ttl)
        await client.delete(_build_key(user_id))
    except REDIS_ERRORS as exc:
        # Fail-open per P4.8 policy: access token expires naturally within 15 minutes.
        logger.warning("Redis unavailable setting token_invalid_before for %s: %s", user_id, exc)
    return cutoff


async def is_token_invalidated(user_id: uuid.UUID, token_issued_at: float) -> bool:
    """Return True if user_id has a revocation cutoff strictly newer than token_issued_at."""
    try:
        raw = await get_redis_client().get(f"{TOKEN_INVALID_BEFORE_PREFIX}{user_id}")
        if not raw:
            return False
        return token_issued_at < float(raw)
    except _TOKEN_INVALIDATION_ERRORS as exc:
        # Fail-open with warning when Redis is unavailable (P4.8 default policy).
        logger.warning("Redis unavailable checking token_invalid_before for %s: %s", user_id, exc)
        return False


__all__ = [
    "AUTH_USER_CACHE_PREFIX",
    "AUTH_USER_CACHE_TTL_SECONDS",
    "PENDING_AUTH_CACHE_INVALIDATIONS_KEY",
    "TOKEN_INVALID_BEFORE_PREFIX",
    "get_cached_auth_user",
    "invalidate_cached_auth_user",
    "is_token_invalidated",
    "set_cached_auth_user",
    "set_token_invalid_before",
]
