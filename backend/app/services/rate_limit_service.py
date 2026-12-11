"""Atomic fixed-window Redis rate-limiting service using a single Lua script (C1).

Adheres strictly to EduSense Redis & architecture guidelines:
- Single atomic Lua script executes INCR + conditional PEXPIRE so keys can never lose TTL.
- Key format: `edusense:rl:{policy}:{subject}:{window}`.
- Fail-open with warning log on Redis outage so API availability is never broken
  (daily AI quota in `quota_service.py` remains strictly fail-closed).
"""

from __future__ import annotations

import logging
import math
import time
from dataclasses import dataclass
from typing import Any

from app.clients.redis_client import REDIS_ERRORS, get_redis_client

logger = logging.getLogger("edusense.services.rate_limit")

RATE_LIMIT_KEY_PREFIX = "edusense:rl"

# Atomic fixed-window counter Lua script:
# KEYS[1] = rate limit key
# ARGV[1] = window TTL in milliseconds
# Returns {current_count, remaining_pttl_ms}
FIXED_WINDOW_LUA_SCRIPT: str = """
local current = redis.call('INCR', KEYS[1])
local pttl = redis.call('PTTL', KEYS[1])
if current == 1 or pttl < 0 then
    redis.call('PEXPIRE', KEYS[1], tonumber(ARGV[1]))
    pttl = tonumber(ARGV[1])
end
return {current, pttl}
"""

_FAIL_OPEN_ERRORS: tuple[type[BaseException], ...] = (
    *REDIS_ERRORS,
    OSError,
    TimeoutError,
    ValueError,
    TypeError,
    RuntimeError,
)


@dataclass(frozen=True)
class RateLimitResult:
    """Result of a rate-limit evaluation."""

    allowed: bool
    count: int
    limit: int
    remaining: int
    reset_ms: int
    reset_epoch: int
    retry_after: int
    key: str
    degraded: bool = False


class RateLimitService:
    """Atomic Redis fixed-window rate limiter."""

    def __init__(self, redis: Any | None = None) -> None:
        self._redis = redis

    def _client(self) -> Any:
        return self._redis if self._redis is not None else get_redis_client()

    @staticmethod
    def build_key(
        policy: str,
        subject: str,
        window_seconds: int = 60,
        now: float | None = None,
    ) -> tuple[str, int]:
        """Build `edusense:rl:{policy}:{subject}:{window}` and return (key, window_index)."""
        ts = time.time() if now is None else now
        window = int(ts // max(1, window_seconds))
        return f"{RATE_LIMIT_KEY_PREFIX}:{policy}:{subject}:{window}", window

    async def _atomic_increment(
        self,
        redis: Any,
        key: str,
        window_seconds: int,
    ) -> tuple[int, int]:
        """Increment counter atomically with guaranteed PEXPIRE TTL; returns (count, reset_ms)."""
        window_ms = max(1, window_seconds) * 1000
        eval_fn = getattr(redis, "eval", None)
        if callable(eval_fn):
            raw = await eval_fn(FIXED_WINDOW_LUA_SCRIPT, 1, key, str(window_ms))
            count = int(raw[0])
            pttl = int(raw[1])
            reset_ms = pttl if pttl > 0 else window_ms
            return count, reset_ms

        # Compatibility fallback ONLY for minimal test stubs that do not implement .eval()
        count = int(await redis.incr(key))
        if count == 1:
            await redis.expire(key, window_seconds)
        ttl_s = int(await redis.ttl(key))
        if ttl_s < 0:
            await redis.expire(key, window_seconds)
            ttl_s = window_seconds
        return count, max(1, ttl_s) * 1000

    async def check_and_increment(
        self,
        *,
        policy: str,
        subject: str,
        limit: int,
        window_seconds: int = 60,
        key_override: str | None = None,
        now: float | None = None,
    ) -> RateLimitResult:
        """Atomically increment fixed-window counter and evaluate whether request is allowed."""
        ts = time.time() if now is None else now
        key = key_override if key_override is not None else self.build_key(policy, subject, window_seconds, ts)[0]
        safe_limit = max(1, limit)
        window_ms = max(1, window_seconds) * 1000

        try:
            redis = self._client()
            count, reset_ms = await self._atomic_increment(redis, key, window_seconds)
            allowed = count <= safe_limit
            remaining = max(0, safe_limit - count)
            retry_after = max(1, math.ceil(reset_ms / 1000))
            reset_epoch = int(math.ceil(ts + (reset_ms / 1000.0)))
            return RateLimitResult(
                allowed=allowed,
                count=count,
                limit=safe_limit,
                remaining=remaining,
                reset_ms=reset_ms,
                reset_epoch=reset_epoch,
                retry_after=retry_after,
                key=key,
                degraded=False,
            )
        except _FAIL_OPEN_ERRORS as exc:
            logger.warning(
                "RateLimitService fail-open on Redis error (policy=%s, subject=%s): %s",
                policy,
                subject,
                exc,
            )
            return RateLimitResult(
                allowed=True,
                count=0,
                limit=safe_limit,
                remaining=safe_limit,
                reset_ms=window_ms,
                reset_epoch=int(ts) + window_seconds,
                retry_after=window_seconds,
                key=key,
                degraded=True,
            )

    async def check_only(
        self,
        *,
        policy: str,
        subject: str,
        limit: int,
        window_seconds: int = 60,
        key_override: str | None = None,
        now: float | None = None,
    ) -> RateLimitResult:
        """Read-only rate-limit check (used for failed-only login throttling). Fail-open on Redis error."""
        ts = time.time() if now is None else now
        key = key_override if key_override is not None else self.build_key(policy, subject, window_seconds, ts)[0]
        safe_limit = max(1, limit)
        window_ms = max(1, window_seconds) * 1000

        try:
            redis = self._client()
            raw_count = await redis.get(key)
            count = int(raw_count) if raw_count is not None else 0
            allowed = count < safe_limit
            remaining = max(0, safe_limit - count)

            pttl_fn = getattr(redis, "pttl", None)
            if callable(pttl_fn):
                raw_pttl = int(await pttl_fn(key))
                reset_ms = raw_pttl if raw_pttl > 0 else window_ms
            else:
                raw_ttl = int(await redis.ttl(key))
                reset_ms = raw_ttl * 1000 if raw_ttl > 0 else window_ms

            retry_after = max(1, math.ceil(reset_ms / 1000))
            reset_epoch = int(math.ceil(ts + (reset_ms / 1000.0)))
            return RateLimitResult(
                allowed=allowed,
                count=count,
                limit=safe_limit,
                remaining=remaining,
                reset_ms=reset_ms,
                reset_epoch=reset_epoch,
                retry_after=retry_after,
                key=key,
                degraded=False,
            )
        except _FAIL_OPEN_ERRORS as exc:
            logger.warning(
                "RateLimitService read-only check fail-open (policy=%s, subject=%s): %s",
                policy,
                subject,
                exc,
            )
            return RateLimitResult(
                allowed=True,
                count=0,
                limit=safe_limit,
                remaining=safe_limit,
                reset_ms=window_ms,
                reset_epoch=int(ts) + window_seconds,
                retry_after=window_seconds,
                key=key,
                degraded=True,
            )

    async def record_hit(
        self,
        *,
        policy: str,
        subject: str,
        window_seconds: int = 60,
        key_override: str | None = None,
        now: float | None = None,
    ) -> tuple[int, int]:
        """Atomically record a single hit with guaranteed TTL (used for failed-login recording)."""
        ts = time.time() if now is None else now
        key = key_override if key_override is not None else self.build_key(policy, subject, window_seconds, ts)[0]
        window_ms = max(1, window_seconds) * 1000
        try:
            redis = self._client()
            return await self._atomic_increment(redis, key, window_seconds)
        except _FAIL_OPEN_ERRORS as exc:
            logger.warning(
                "RateLimitService record_hit fail-open (policy=%s, subject=%s): %s",
                policy,
                subject,
                exc,
            )
            return 0, window_ms


_rate_limit_service: RateLimitService | None = None


def get_rate_limit_service() -> RateLimitService:
    """Return shared RateLimitService instance."""
    global _rate_limit_service
    if _rate_limit_service is None:
        _rate_limit_service = RateLimitService()
    return _rate_limit_service


__all__ = [
    "FIXED_WINDOW_LUA_SCRIPT",
    "RATE_LIMIT_KEY_PREFIX",
    "RateLimitResult",
    "RateLimitService",
    "get_rate_limit_service",
]
