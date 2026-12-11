"""Atomic Quota Reservation and Redis Fail-Closed Manager for EduSense AI features.

Adheres strictly to:
- US 2.21: Student quota management and tracking.
- EduSense Invariant 7 (DECISION-CONFIRMED-05): Check and reserve quota before calling Gemini
  (atomic Redis counter); if Redis is down, fail closed. Refund on failure.
- DECISION-PROP-04: Free plan = 10 requests/day, Pro plan = 150 requests/day, warning at 80% usage.
"""

from __future__ import annotations

import inspect
import logging
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

from redis.asyncio import Redis

from app.clients.redis_client import REDIS_ERRORS, get_redis_client
from app.core.config import settings

logger = logging.getLogger("edusense.services.quota")

# Constants per DECISION-PO-02 / DECISION-PROP-04 (Pro 99k upgrade)
DEFAULT_FREE_DAILY_QUOTA: int = 50
DEFAULT_PRO_DAILY_QUOTA: int = 300
DEFAULT_FREE_QUESTION_GEN_QUOTA: int = 5
DEFAULT_PRO_QUESTION_GEN_QUOTA: int = 50
WARNING_THRESHOLD_PERCENT: float = 80.0
KEY_TTL_SECONDS: int = 86400 * 2  # 48 hours retention for daily counters
_POLICY_LOOKUP_ERRORS: tuple[type[BaseException], ...] = (*REDIS_ERRORS, ValueError, RuntimeError)
_FEATURE_POLICY_LOOKUP_ERRORS: tuple[type[BaseException], ...] = (
    *REDIS_ERRORS,
    ValueError,
    RuntimeError,
    TypeError,
)

# Lua script for atomic reservation:
# Checks if current usage >= limit; if so, returns -1 (quota exceeded).
# Otherwise, increments counter, ensures TTL is set if newly created, and returns new count.
RESERVE_LUA_SCRIPT: str = """
local current = redis.call('GET', KEYS[1])
local limit = tonumber(ARGV[1])
local ttl = tonumber(ARGV[2])

if current and tonumber(current) >= limit then
    return -1
end

local new_val = redis.call('INCR', KEYS[1])
if redis.call('TTL', KEYS[1]) < 0 then
    redis.call('EXPIRE', KEYS[1], ttl)
end
return new_val
"""

# Lua script for atomic refund with floor 0:
# Decrements counter if positive; does not create negative counters.
REFUND_LUA_SCRIPT: str = """
local current = redis.call('GET', KEYS[1])
if not current then
    return 0
end
local val = tonumber(current)
if val <= 0 then
    return 0
end
return redis.call('DECR', KEYS[1])
"""

# Lua script for atomic dual-key reservation (global daily + feature daily):
# KEYS[1] = global daily quota key, KEYS[2] = feature daily quota key
# ARGV[1] = global_limit, ARGV[2] = feature_limit, ARGV[3] = ttl
# Returns -2 if feature cap exceeded, -1 if global cap exceeded, else new feature count.
RESERVE_FEATURE_LUA_SCRIPT: str = """
local global_cur = redis.call('GET', KEYS[1])
local global_limit = tonumber(ARGV[1])
local feature_cur = redis.call('GET', KEYS[2])
local feature_limit = tonumber(ARGV[2])
local ttl = tonumber(ARGV[3])

if feature_cur and tonumber(feature_cur) >= feature_limit then
    return -2
end

if global_cur and tonumber(global_cur) >= global_limit then
    return -1
end

local new_global = redis.call('INCR', KEYS[1])
if redis.call('TTL', KEYS[1]) < 0 then
    redis.call('EXPIRE', KEYS[1], ttl)
end

local new_feature = redis.call('INCR', KEYS[2])
if redis.call('TTL', KEYS[2]) < 0 then
    redis.call('EXPIRE', KEYS[2], ttl)
end

return new_feature
"""

# Lua script for atomic dual-key refund with floor 0:
REFUND_FEATURE_LUA_SCRIPT: str = """
local global_cur = redis.call('GET', KEYS[1])
if global_cur and tonumber(global_cur) > 0 then
    redis.call('DECR', KEYS[1])
end

local feature_cur = redis.call('GET', KEYS[2])
if feature_cur and tonumber(feature_cur) > 0 then
    return redis.call('DECR', KEYS[2])
end

return 0
"""


# ---------------------------------------------------------------------------
# Domain Exceptions
# ---------------------------------------------------------------------------


class QuotaError(Exception):
    """Base exception for quota-related domain errors."""


class QuotaExceededError(QuotaError):
    """Raised when user has reached or exceeded their daily quota limit."""

    def __init__(self, message: str = "", feature: str | None = None) -> None:
        super().__init__(message)
        self.feature = feature


class QuotaServiceUnavailableError(QuotaError):
    """Raised when quota check/reservation fails due to Redis unavailability (fail-closed)."""


# ---------------------------------------------------------------------------
# Domain Data Transfer Objects
# ---------------------------------------------------------------------------


@dataclass
class QuotaStatus:
    """Represents current AI request quota usage and limits for a user."""

    user_id: uuid.UUID
    plan_code: str
    limit: int
    used: int
    remaining: int
    reset_at: datetime
    is_warning: bool
    can_proceed: bool
    feature: str | None = None


# ---------------------------------------------------------------------------
# AI Quota Service
# ---------------------------------------------------------------------------


class AIQuotaService:
    """Manages atomic reservation and refunding of AI generation quotas backed by Redis.

    Enforces EduSense Invariant 7:
    - Atomically increments counter before LLM execution via Lua script.
    - If Redis is unreachable, fails closed (raises QuotaServiceUnavailableError).
    - Context manager ensures automatic refund on downstream generation failures.
    """

    def __init__(
        self,
        redis_client: Redis | Any | None = None,
        free_limit: int = DEFAULT_FREE_DAILY_QUOTA,
        pro_limit: int = DEFAULT_PRO_DAILY_QUOTA,
        warning_threshold_percent: float = WARNING_THRESHOLD_PERCENT,
        key_ttl_seconds: int = KEY_TTL_SECONDS,
        free_question_gen_limit: int | None = None,
        pro_question_gen_limit: int | None = None,
    ) -> None:
        """Initialize AIQuotaService.

        Args:
            redis_client: Optional pre-configured Redis client (used for tests/dependency injection).
            free_limit: Daily quota limit for free plan users (default: 10).
            pro_limit: Daily quota limit for pro plan users (default: 150).
            warning_threshold_percent: Usage percent triggering warning flag (default: 80.0%).
            key_ttl_seconds: TTL in seconds for quota keys (default: 48 hours).
            free_question_gen_limit: Optional override for free daily question-gen limit.
            pro_question_gen_limit: Optional override for pro daily question-gen limit.
        """
        self._redis = redis_client
        self._free_limit = free_limit
        self._pro_limit = pro_limit
        self._custom_limits = (
            free_limit != DEFAULT_FREE_DAILY_QUOTA or pro_limit != DEFAULT_PRO_DAILY_QUOTA
        )
        self._free_question_gen_limit = free_question_gen_limit
        self._pro_question_gen_limit = pro_question_gen_limit
        self.warning_threshold_percent = warning_threshold_percent
        self.key_ttl_seconds = key_ttl_seconds

    @property
    def redis(self) -> Any:
        """Return asynchronous Redis client instance."""
        if self._redis is None:
            return get_redis_client()
        return self._redis

    @staticmethod
    def _coerce_uuid(user_id: uuid.UUID | str) -> uuid.UUID:
        """Ensure user_id is a valid UUID instance."""
        if isinstance(user_id, uuid.UUID):
            return user_id
        return uuid.UUID(str(user_id))

    @staticmethod
    def _normalize_feature(feature: str | None) -> str | None:
        """Normalize optional feature name."""
        if feature is None:
            return None
        cleaned = feature.strip().lower()
        return cleaned or None

    def get_limit_for_plan(
        self, plan_code: str | None = "free", feature: str | None = None
    ) -> int:
        """Return daily request limit for the specified plan code and optional feature.

        Maps:
            - global (feature=None): 'free' -> 10, 'pro' -> 150
            - 'question_gen': 'free' -> settings.free_daily_question_gen_limit (5),
                              'pro'  -> settings.pro_daily_question_gen_limit (50)
        """
        normalized = plan_code.strip().lower() if plan_code else "free"
        norm_feature = self._normalize_feature(feature)

        if norm_feature == "question_gen":
            if normalized == "pro":
                pro_q_limit = getattr(self, "_pro_question_gen_limit", None)
                if pro_q_limit is not None:
                    return pro_q_limit
                return int(getattr(settings, "pro_daily_question_gen_limit", DEFAULT_PRO_QUESTION_GEN_QUOTA))
            free_q_limit = getattr(self, "_free_question_gen_limit", None)
            if free_q_limit is not None:
                return free_q_limit
            return int(getattr(settings, "free_daily_question_gen_limit", DEFAULT_FREE_QUESTION_GEN_QUOTA))

        if normalized == "pro":
            return getattr(self, "_pro_limit", DEFAULT_PRO_DAILY_QUOTA)
        return getattr(self, "_free_limit", DEFAULT_FREE_DAILY_QUOTA)

    def update_limits(
        self,
        free_limit: int | None = None,
        pro_limit: int | None = None,
        warning_threshold_percent: float | None = None,
        free_question_gen_limit: int | None = None,
        pro_question_gen_limit: int | None = None,
    ) -> None:
        """Update in-memory plan request ceilings and warning threshold."""
        if free_limit is not None:
            self._free_limit = free_limit
        if pro_limit is not None:
            self._pro_limit = pro_limit
        if warning_threshold_percent is not None:
            self.warning_threshold_percent = warning_threshold_percent
        if free_question_gen_limit is not None:
            self._free_question_gen_limit = free_question_gen_limit
        if pro_question_gen_limit is not None:
            self._pro_question_gen_limit = pro_question_gen_limit

    async def _resolve_global_policy(self, plan_code: str | None) -> tuple[int, float]:
        """Resolve effective global daily request limit and warning % (prefers DB/Redis policy)."""
        if getattr(self, "_custom_limits", False):
            return self.get_limit_for_plan(plan_code), self.warning_threshold_percent
        try:
            from app.services.plan_entitlements import get_cached_quota_policy

            policy = await get_cached_quota_policy(plan_code, redis_client=self.redis)
            return policy.request_limit_per_day, policy.warning_threshold_percent
        # Fail-open on policy lookup only: fall back to static plan defaults (quota counters remain fail-closed).
        except _POLICY_LOOKUP_ERRORS as exc:
            logger.warning("Falling back to static quota limit for plan '%s': %s", plan_code, exc)
            return self.get_limit_for_plan(plan_code), self.warning_threshold_percent

    async def _resolve_feature_limit(self, plan_code: str | None, feature: str) -> int:
        """Resolve feature daily limit from DB/Redis plan_entitlements (respecting test overrides)."""
        normalized = plan_code.strip().lower() if plan_code else "free"
        norm_feature = self._normalize_feature(feature)
        if norm_feature == "question_gen":
            if normalized == "pro" and getattr(self, "_pro_question_gen_limit", None) is not None:
                return int(self._pro_question_gen_limit)  # type: ignore[arg-type]
            if normalized != "pro" and getattr(self, "_free_question_gen_limit", None) is not None:
                return int(self._free_question_gen_limit)  # type: ignore[arg-type]
            try:
                from app.services.plan_entitlements import get_plan_entitlements

                entitlements = await get_plan_entitlements(plan_code, redis_client=self.redis)
                return entitlements.question_gen_limit_per_day
            except _FEATURE_POLICY_LOOKUP_ERRORS as exc:
                logger.warning(
                    "Falling back to static feature quota limit for plan '%s' (%s): %s",
                    plan_code,
                    norm_feature,
                    exc,
                )
        return self.get_limit_for_plan(plan_code, feature=norm_feature)

    def get_quota_key(
        self,
        user_id: uuid.UUID | str,
        target_date: date | None = None,
        feature: str | None = None,
    ) -> str:
        """Generate namespaced Redis key for user quota on a given UTC date.

        Global format: `quota:ai:{user_id}:{date_utc}`.
        Feature format: `quota:ai:{feature}:{user_id}:{date_utc}`.
        """
        uid = self._coerce_uuid(user_id)
        if target_date is None:
            target_date = datetime.now(UTC).date()
        date_str = target_date.strftime("%Y-%m-%d")
        norm_feature = self._normalize_feature(feature)
        if norm_feature:
            return f"quota:ai:{norm_feature}:{uid}:{date_str}"
        return f"quota:ai:{uid}:{date_str}"

    @staticmethod
    def _get_next_reset_time(now: datetime | None = None) -> datetime:
        """Calculate next midnight UTC when daily quota resets."""
        if now is None:
            now = datetime.now(UTC)
        tomorrow = now.date() + timedelta(days=1)
        return datetime(
            year=tomorrow.year,
            month=tomorrow.month,
            day=tomorrow.day,
            hour=0,
            minute=0,
            second=0,
            microsecond=0,
            tzinfo=UTC,
        )

    async def check_quota(
        self,
        user_id: uuid.UUID | str,
        plan_code: str = "free",
        target_date: date | None = None,
        feature: str | None = None,
    ) -> QuotaStatus:
        """Read current quota usage and limits without modifying state.

        Args:
            user_id: Student user UUID.
            plan_code: User subscription plan ('free' or 'pro').
            target_date: Target UTC date (defaults to current UTC date).
            feature: Optional feature name (e.g. 'question_gen').

        Returns:
            QuotaStatus snapshot.

        Raises:
            QuotaServiceUnavailableError: If Redis is unreachable (fail-closed).
        """
        uid = self._coerce_uuid(user_id)
        norm_feature = self._normalize_feature(feature)
        if norm_feature is None:
            limit, warning_pct = await self._resolve_global_policy(plan_code)
        else:
            limit = await self._resolve_feature_limit(plan_code, norm_feature)
            warning_pct = self.warning_threshold_percent
        key = self.get_quota_key(uid, target_date=target_date, feature=norm_feature)

        try:
            raw_val = await self.redis.get(key)
        except REDIS_ERRORS as exc:
            logger.error("Redis error checking quota for user %s: %s", uid, exc)
            raise QuotaServiceUnavailableError(
                "AI quota service temporarily unavailable."
            ) from exc

        used = int(raw_val) if raw_val is not None else 0
        remaining = max(0, limit - used)
        warning_threshold = limit * (warning_pct / 100.0)
        is_warning = used >= warning_threshold
        can_proceed = used < limit
        reset_at = self._get_next_reset_time()

        return QuotaStatus(
            user_id=uid,
            plan_code=plan_code.lower().strip() if plan_code else "free",
            limit=limit,
            used=used,
            remaining=remaining,
            reset_at=reset_at,
            is_warning=is_warning,
            can_proceed=can_proceed,
            feature=norm_feature,
        )

    async def reserve_quota(
        self,
        user_id: uuid.UUID | str,
        plan_code: str = "free",
        target_date: date | None = None,
        feature: str | None = None,
    ) -> QuotaStatus:
        """Atomically reserve 1 request from user's daily quota (and feature quota if specified).

        Executes atomic Redis Lua script:
        - When feature is None: checks/increments global daily key (`quota:ai:{uid}:{date}`).
        - When feature is set (e.g. 'question_gen'): atomically checks/increments BOTH global daily key
          and feature daily key (`quota:ai:{feature}:{uid}:{date}`).
          Returns -2 if feature cap reached (raises QuotaExceededError(..., feature=feature)),
          returns -1 if global cap reached (raises QuotaExceededError(..., feature=None)).
        - If Redis fails: raises QuotaServiceUnavailableError (FAIL-CLOSED!).
        """
        uid = self._coerce_uuid(user_id)
        norm_feature = self._normalize_feature(feature)
        global_limit, warning_pct = await self._resolve_global_policy(plan_code)
        global_key = self.get_quota_key(uid, target_date=target_date)

        if norm_feature is None:
            try:
                result = await self.redis.eval(
                    RESERVE_LUA_SCRIPT,
                    1,
                    global_key,
                    str(global_limit),
                    str(self.key_ttl_seconds),
                )
            except REDIS_ERRORS as exc:
                logger.error("Redis error during AI quota reservation for user %s: %s", uid, exc)
                raise QuotaServiceUnavailableError(
                    "AI quota service temporarily unavailable."
                ) from exc

            used = int(result)
            if used == -1:
                logger.info("AI quota exceeded for user %s (limit %d)", uid, global_limit)
                raise QuotaExceededError(
                    f"Daily AI quota of {global_limit} requests reached for user {uid} ({plan_code} plan)."
                )
            limit = global_limit
        else:
            feature_limit = await self._resolve_feature_limit(plan_code, norm_feature)
            feature_key = self.get_quota_key(uid, target_date=target_date, feature=norm_feature)
            try:
                result = await self.redis.eval(
                    RESERVE_FEATURE_LUA_SCRIPT,
                    2,
                    global_key,
                    feature_key,
                    str(global_limit),
                    str(feature_limit),
                    str(self.key_ttl_seconds),
                )
            except REDIS_ERRORS as exc:
                logger.error("Redis error during AI feature quota reservation for user %s: %s", uid, exc)
                raise QuotaServiceUnavailableError(
                    "AI quota service temporarily unavailable."
                ) from exc

            used = int(result)
            if used == -2:
                logger.info(
                    "AI feature quota '%s' exceeded for user %s (limit %d)",
                    norm_feature,
                    uid,
                    feature_limit,
                )
                raise QuotaExceededError(
                    f"Daily {norm_feature} quota of {feature_limit} requests reached for user {uid} ({plan_code} plan).",  # noqa: E501
                    feature=norm_feature,
                )
            if used == -1:
                logger.info("AI global quota exceeded for user %s (limit %d)", uid, global_limit)
                raise QuotaExceededError(
                    f"Daily AI quota of {global_limit} requests reached for user {uid} ({plan_code} plan)."
                )
            limit = feature_limit

        remaining = max(0, limit - used)
        warning_threshold = limit * (warning_pct / 100.0)
        is_warning = used >= warning_threshold
        reset_at = self._get_next_reset_time()

        return QuotaStatus(
            user_id=uid,
            plan_code=plan_code.lower().strip() if plan_code else "free",
            limit=limit,
            used=used,
            remaining=remaining,
            reset_at=reset_at,
            is_warning=is_warning,
            can_proceed=True,
            feature=norm_feature,
        )

    async def refund_quota(
        self,
        user_id: uuid.UUID | str,
        target_date: date | None = None,
        feature: str | None = None,
    ) -> None:
        """Atomically refund 1 request (decrement with floor 0).

        When feature is specified, refunds BOTH global and feature counters atomically.
        If Redis is unreachable, logs a warning without crashing.
        """
        uid = self._coerce_uuid(user_id)
        norm_feature = self._normalize_feature(feature)
        global_key = self.get_quota_key(uid, target_date=target_date)

        try:
            if norm_feature is None:
                await self.redis.eval(REFUND_LUA_SCRIPT, 1, global_key)
                logger.debug("Refunded 1 AI quota request for user %s", uid)
            else:
                feature_key = self.get_quota_key(uid, target_date=target_date, feature=norm_feature)
                await self.redis.eval(REFUND_FEATURE_LUA_SCRIPT, 2, global_key, feature_key)
                logger.debug("Refunded 1 AI quota request (global + %s) for user %s", norm_feature, uid)
        except REDIS_ERRORS as exc:
            logger.warning("Failed to refund AI quota for user %s: %s", uid, exc)

    async def reset_quota(
        self,
        user_id: uuid.UUID | str,
        target_date: date | None = None,
        feature: str | None = None,
    ) -> None:
        """Delete quota key(s) for user (useful for admin overrides and testing)."""
        uid = self._coerce_uuid(user_id)
        norm_feature = self._normalize_feature(feature)
        keys = [self.get_quota_key(uid, target_date=target_date)]
        if norm_feature:
            keys.append(self.get_quota_key(uid, target_date=target_date, feature=norm_feature))

        try:
            await self.redis.delete(*keys)
            logger.info("Reset AI quota keys %s", keys)
        except REDIS_ERRORS as exc:
            logger.warning("Failed to reset quota keys %s: %s", keys, exc)

    @asynccontextmanager
    async def reserve(
        self,
        user_id: uuid.UUID | str,
        plan_code: str = "free",
        target_date: date | None = None,
        feature: str | None = None,
    ) -> AsyncIterator[QuotaStatus]:
        """Async context manager guaranteeing quota reservation and rollback on failure.

        Reserves quota before yield.
        If an exception is raised inside the context block, automatically refunds
        the reserved quota and re-raises. If block succeeds, reservation is finalized.
        """
        uid = self._coerce_uuid(user_id)
        norm_feature = self._normalize_feature(feature)

        reserve_kwargs: dict[str, Any] = {
            "user_id": uid,
            "plan_code": plan_code,
            "target_date": target_date,
        }
        if norm_feature is not None:
            reserve_sig = inspect.signature(self.reserve_quota)
            if "feature" in reserve_sig.parameters or any(
                p.kind == inspect.Parameter.VAR_KEYWORD
                for p in reserve_sig.parameters.values()
            ):
                reserve_kwargs["feature"] = norm_feature

        status = await self.reserve_quota(**reserve_kwargs)
        try:
            yield status
        except BaseException:
            refund_kwargs: dict[str, Any] = {
                "user_id": uid,
                "target_date": target_date,
            }
            if norm_feature is not None:
                refund_sig = inspect.signature(self.refund_quota)
                if "feature" in refund_sig.parameters or any(
                    p.kind == inspect.Parameter.VAR_KEYWORD
                    for p in refund_sig.parameters.values()
                ):
                    refund_kwargs["feature"] = norm_feature
            await self.refund_quota(**refund_kwargs)
            raise


# ---------------------------------------------------------------------------
# Dependency Provider
# ---------------------------------------------------------------------------

_quota_service: AIQuotaService | None = None


def get_quota_service() -> AIQuotaService:
    """FastAPI dependency provider returning shared AIQuotaService instance."""
    global _quota_service
    if _quota_service is None:
        _quota_service = AIQuotaService()
    return _quota_service


__all__ = [
    "DEFAULT_FREE_DAILY_QUOTA",
    "DEFAULT_FREE_QUESTION_GEN_QUOTA",
    "DEFAULT_PRO_DAILY_QUOTA",
    "DEFAULT_PRO_QUESTION_GEN_QUOTA",
    "KEY_TTL_SECONDS",
    "REFUND_FEATURE_LUA_SCRIPT",
    "REFUND_LUA_SCRIPT",
    "RESERVE_FEATURE_LUA_SCRIPT",
    "RESERVE_LUA_SCRIPT",
    "WARNING_THRESHOLD_PERCENT",
    "AIQuotaService",
    "QuotaError",
    "QuotaExceededError",
    "QuotaServiceUnavailableError",
    "QuotaStatus",
    "get_quota_service",
]
