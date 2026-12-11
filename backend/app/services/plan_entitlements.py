"""Cached plan quota policies & entitlement guard (Pro 99k upgrade, 0 new tables).

Reads `quota_policies` and `system_settings['plan_entitlements']` through
QuotaPolicyRepository with a short Redis cache (60s TTL) and safe fallbacks
so API workers and Celery workers stay in sync when Admin edits policies.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any

from app.clients.redis_client import REDIS_ERRORS
from app.core.config import is_test_env, settings
from app.core.database import async_session_factory
from app.core.errors import PlanLimitExceededError as PlanLimitExceededError
from app.repositories.quota_repo import QuotaPolicyRepository

logger = logging.getLogger("edusense.services.plan_entitlements")

POLICY_CACHE_TTL_SECONDS: int = 60
QUOTA_POLICY_CACHE_PREFIX: str = "edusense:policy:quota:"
ENTITLEMENTS_CACHE_KEY: str = "edusense:policy:entitlements"
_POLICY_CACHE_READ_ERRORS: tuple[type[BaseException], ...] = (*REDIS_ERRORS, ValueError, TypeError)


@dataclass(frozen=True)
class CachedQuotaPolicy:
    plan_code: str
    request_limit_per_day: int
    token_limit_per_day: int
    warning_threshold_percent: float = 80.0


@dataclass(frozen=True)
class PlanEntitlements:
    plan_code: str
    max_file_mb: int
    max_pages: int
    max_courses: int | None
    question_gen_limit_per_day: int
    features: dict[str, Any] = field(default_factory=dict)


DEFAULT_QUOTA_POLICIES: dict[str, CachedQuotaPolicy] = {
    "free": CachedQuotaPolicy(
        plan_code="free",
        request_limit_per_day=50,
        token_limit_per_day=15000,
        warning_threshold_percent=80.0,
    ),
    "pro": CachedQuotaPolicy(
        plan_code="pro",
        request_limit_per_day=300,
        token_limit_per_day=80000,
        warning_threshold_percent=80.0,
    ),
}

DEFAULT_PLAN_ENTITLEMENTS: dict[str, PlanEntitlements] = {
    "free": PlanEntitlements(
        plan_code="free",
        max_file_mb=20,
        max_pages=100,
        max_courses=5,
        question_gen_limit_per_day=5,
        features={
            "essay_grading_mode": "basic",
            "attempt_file_upload": False,
            "export_with_answers": False,
            "weakness_remediation_70_30": False,
            "priority_queue": False,
        },
    ),
    "pro": PlanEntitlements(
        plan_code="pro",
        max_file_mb=50,
        max_pages=500,
        max_courses=None,
        question_gen_limit_per_day=50,
        features={
            "essay_grading_mode": "full_rubric",
            "attempt_file_upload": True,
            "export_with_answers": True,
            "weakness_remediation_70_30": True,
            "priority_queue": True,
        },
    ),
}


def normalize_plan_code(plan_code: str | None) -> str:
    norm = (plan_code or "free").strip().lower()
    return "pro" if norm == "pro" else "free"


def _is_test_env() -> bool:
    return is_test_env()


def default_quota_policy(plan_code: str | None) -> CachedQuotaPolicy:
    norm = normalize_plan_code(plan_code)
    if norm == "pro":
        return CachedQuotaPolicy(
            plan_code="pro",
            request_limit_per_day=DEFAULT_QUOTA_POLICIES["pro"].request_limit_per_day,
            token_limit_per_day=max(
                1000, int(getattr(settings, "pro_daily_token_budget", 80000))
            ),
            warning_threshold_percent=80.0,
        )
    return CachedQuotaPolicy(
        plan_code="free",
        request_limit_per_day=DEFAULT_QUOTA_POLICIES["free"].request_limit_per_day,
        token_limit_per_day=max(
            1000, int(getattr(settings, "daily_user_token_budget", 15000))
        ),
        warning_threshold_percent=80.0,
    )


def default_plan_entitlements(plan_code: str | None) -> PlanEntitlements:
    norm = normalize_plan_code(plan_code)
    base = DEFAULT_PLAN_ENTITLEMENTS[norm]
    qgen_limit = (
        int(getattr(settings, "pro_daily_question_gen_limit", base.question_gen_limit_per_day))
        if norm == "pro"
        else int(getattr(settings, "free_daily_question_gen_limit", base.question_gen_limit_per_day))
    )
    return PlanEntitlements(
        plan_code=norm,
        max_file_mb=base.max_file_mb,
        max_pages=base.max_pages,
        max_courses=base.max_courses,
        question_gen_limit_per_day=qgen_limit,
        features=dict(base.features),
    )


def _parse_entitlements_entry(plan_code: str, raw: Any) -> PlanEntitlements:
    fallback = default_plan_entitlements(plan_code)
    if not isinstance(raw, dict):
        return fallback
    raw_max_courses = raw.get("max_courses", fallback.max_courses)
    max_courses = None if raw_max_courses is None else int(raw_max_courses)
    raw_features = raw.get("features")
    features = dict(fallback.features)
    if isinstance(raw_features, dict):
        features.update(raw_features)
    return PlanEntitlements(
        plan_code=plan_code,
        max_file_mb=max(1, int(raw.get("max_file_mb", fallback.max_file_mb))),
        max_pages=max(1, int(raw.get("max_pages", fallback.max_pages))),
        max_courses=max_courses,
        question_gen_limit_per_day=max(
            0, int(raw.get("question_gen_limit_per_day", fallback.question_gen_limit_per_day))
        ),
        features=features,
    )


async def get_cached_quota_policy(
    plan_code: str | None,
    *,
    redis_client: Any = None,
    session: Any = None,
    allow_db_fallback: bool = True,
) -> CachedQuotaPolicy:
    """Resolve daily request & token policy: Redis cache -> DB quota_policies -> safe defaults."""
    norm = normalize_plan_code(plan_code)
    fallback = default_quota_policy(norm)
    cache_key = f"{QUOTA_POLICY_CACHE_PREFIX}{norm}"

    if redis_client is not None:
        try:
            raw_cached = await redis_client.get(cache_key)
            if raw_cached:
                parsed = json.loads(raw_cached)
                if isinstance(parsed, dict) and "request_limit_per_day" in parsed:
                    tok = parsed.get("token_limit_per_day")
                    return CachedQuotaPolicy(
                        plan_code=norm,
                        request_limit_per_day=int(parsed["request_limit_per_day"]),
                        token_limit_per_day=(
                            int(tok) if tok is not None else fallback.token_limit_per_day
                        ),
                        warning_threshold_percent=float(
                            parsed.get("warning_threshold_percent", 80.0)
                        ),
                    )
        # Fail-open on cache read: fall back to DB / static defaults (quota enforcement itself stays fail-closed).
        except _POLICY_CACHE_READ_ERRORS as exc:
            logger.warning("Redis cache read failed for plan_entitlements: %s", exc)

    if not allow_db_fallback or (session is None and _is_test_env()):
        return fallback

    try:
        if session is not None:
            policy = await QuotaPolicyRepository(session).get_by_plan_code(norm)
        else:
            from app.core.database import get_worker_session_factory, is_running_in_worker_loop

            session_factory = (
                get_worker_session_factory()
                if is_running_in_worker_loop()
                else async_session_factory
            )
            async with session_factory() as db_session:
                policy = await QuotaPolicyRepository(db_session).get_by_plan_code(norm)
        if policy is not None:
            resolved = CachedQuotaPolicy(
                plan_code=norm,
                request_limit_per_day=int(policy.request_limit_per_day),
                token_limit_per_day=(
                    int(policy.token_limit_per_day)
                    if policy.token_limit_per_day is not None
                    else fallback.token_limit_per_day
                ),
                warning_threshold_percent=float(policy.warning_threshold_percent),
            )
            if redis_client is not None:
                try:
                    await redis_client.set(
                        cache_key,
                        json.dumps(
                            {
                                "request_limit_per_day": resolved.request_limit_per_day,
                                "token_limit_per_day": resolved.token_limit_per_day,
                                "warning_threshold_percent": resolved.warning_threshold_percent,
                            }
                        ),
                        ex=POLICY_CACHE_TTL_SECONDS,
                    )
                # Fail-open on cache write: DB policy was resolved; log and continue.
                except REDIS_ERRORS as exc:
                    logger.warning("Redis cache write failed for plan_entitlements: %s", exc)
            return resolved
    except Exception as exc:
        logger.debug("Falling back to default quota policy for '%s': %s", norm, exc)

    return fallback


async def invalidate_quota_policy_cache(
    plan_code: str | None,
    *,
    redis_client: Any = None,
) -> None:
    """Clear cached quota policy in Redis so workers immediately read Admin updates."""
    norm = normalize_plan_code(plan_code)
    client = redis_client
    if client is None:
        try:
            from app.clients.redis_client import get_redis_client

            client = get_redis_client()
        except Exception:
            return
    try:
        await client.delete(f"{QUOTA_POLICY_CACHE_PREFIX}{norm}")
    # Fail-open on cache invalidation: TTL expires automatically; log warning for visibility.
    except REDIS_ERRORS as exc:
        logger.warning("Redis cache invalidation failed for quota policy '%s': %s", norm, exc)


async def get_all_plan_entitlements(
    *,
    redis_client: Any = None,
    session: Any = None,
    allow_db_fallback: bool = True,
) -> dict[str, PlanEntitlements]:
    """Read `plan_entitlements` JSON from Redis cache or `system_settings`, with safe defaults."""
    raw_map: dict[str, Any] | None = None

    if redis_client is not None:
        try:
            raw_cached = await redis_client.get(ENTITLEMENTS_CACHE_KEY)
            if raw_cached:
                parsed = json.loads(raw_cached)
                if isinstance(parsed, dict):
                    raw_map = parsed
        # Fail-open on cache read: fall back to DB / static defaults (quota enforcement itself stays fail-closed).
        except _POLICY_CACHE_READ_ERRORS as exc:
            logger.warning("Redis cache read failed for plan_entitlements: %s", exc)

    if raw_map is None and allow_db_fallback and not (session is None and _is_test_env()):
        try:
            if session is not None:
                raw_map = await QuotaPolicyRepository(session).get_system_setting_json(
                    "plan_entitlements"
                )
            else:
                from app.core.database import get_worker_session_factory, is_running_in_worker_loop

                session_factory = (
                    get_worker_session_factory()
                    if is_running_in_worker_loop()
                    else async_session_factory
                )
                async with session_factory() as db_session:
                    raw_map = await QuotaPolicyRepository(db_session).get_system_setting_json(
                        "plan_entitlements"
                    )
            if raw_map is not None and redis_client is not None:
                try:
                    await redis_client.set(
                        ENTITLEMENTS_CACHE_KEY,
                        json.dumps(raw_map),
                        ex=POLICY_CACHE_TTL_SECONDS,
                    )
                # Fail-open on cache write: DB policy was resolved; log and continue.
                except REDIS_ERRORS as exc:
                    logger.warning("Redis cache write failed for plan_entitlements: %s", exc)
        except Exception as exc:
            logger.debug("Falling back to default plan_entitlements: %s", exc)

    return {
        code: _parse_entitlements_entry(code, raw_map.get(code) if raw_map else None)
        for code in ("free", "pro")
    }


async def get_plan_entitlements(
    plan_code: str | None,
    *,
    redis_client: Any = None,
    session: Any = None,
    allow_db_fallback: bool = True,
) -> PlanEntitlements:
    """Return effective PlanEntitlements for 'free' or 'pro'."""
    norm = normalize_plan_code(plan_code)
    all_ent = await get_all_plan_entitlements(
        redis_client=redis_client,
        session=session,
        allow_db_fallback=allow_db_fallback,
    )
    return all_ent[norm]


async def invalidate_plan_entitlements_cache(*, redis_client: Any = None) -> None:
    """Clear cached `plan_entitlements` JSON in Redis so limits refresh immediately."""
    client = redis_client
    if client is None:
        try:
            from app.clients.redis_client import get_redis_client

            client = get_redis_client()
        except Exception:
            return
    try:
        await client.delete(ENTITLEMENTS_CACHE_KEY)
    except REDIS_ERRORS as exc:
        logger.warning("Redis cache invalidation failed for plan_entitlements: %s", exc)
