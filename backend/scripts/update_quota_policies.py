"""Idempotent Option A quota & plan_entitlements update script (localhost / approved environments).

Usage:
    python scripts/update_quota_policies.py --dry-run
    python scripts/update_quota_policies.py --apply
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

_BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.clients.redis_client import close_redis_client, get_redis_client
from app.core.database import async_session_factory
from app.models.audit import SystemSetting
from app.models.user import User
from app.repositories.quota_repo import QuotaPolicyRepository
from app.services.plan_entitlements import (
    default_plan_entitlements,
    invalidate_plan_entitlements_cache,
    invalidate_quota_policy_cache,
)

logger = logging.getLogger("edusense.scripts.update_quota_policies")


@dataclass(frozen=True, slots=True)
class PlanOptionATarget:
    plan_code: str
    request_limit_per_day: int
    token_limit_per_day: int
    question_gen_limit_per_day: int


OPTION_A_TARGETS: dict[str, PlanOptionATarget] = {
    "free": PlanOptionATarget(
        plan_code="free",
        request_limit_per_day=30,
        token_limit_per_day=25000,
        question_gen_limit_per_day=5,
    ),
    "pro": PlanOptionATarget(
        plan_code="pro",
        request_limit_per_day=200,
        token_limit_per_day=120000,
        question_gen_limit_per_day=30,
    ),
}


@dataclass(slots=True)
class QuotaUpdateSummary:
    dry_run: bool
    plans: dict[str, dict[str, Any]]


async def _resolve_actor_id(session: AsyncSession, existing_actor: uuid.UUID | None) -> uuid.UUID:
    if existing_actor is not None:
        return existing_actor
    fallback_id = (await session.execute(select(User.id).limit(1))).scalar_one_or_none()
    if fallback_id is not None:
        return fallback_id
    raise RuntimeError("No user found in users table to attribute quota_policies update.")


async def _upsert_system_setting_json(
    session: AsyncSession,
    key: str,
    value_json: dict[str, Any],
) -> None:
    row = (
        await session.execute(select(SystemSetting).where(SystemSetting.key == key))
    ).scalar_one_or_none()
    if row is None:
        session.add(
            SystemSetting(
                key=key,
                value_json=value_json,
                description="Plan entitlements (Free / Pro)",
            )
        )
    else:
        row.value_json = value_json
        row.updated_at = datetime.now(UTC)
    await session.flush()


async def apply_option_a_policies(
    *,
    session: AsyncSession,
    redis_client: Any = None,
    dry_run: bool = True,
) -> QuotaUpdateSummary:
    """Inspect and optionally apply Option A quota_policies & plan_entitlements."""
    repo = QuotaPolicyRepository(session)
    current_entitlements = await repo.get_system_setting_json("plan_entitlements") or {}
    merged_entitlements: dict[str, Any] = dict(current_entitlements)
    report: dict[str, dict[str, Any]] = {}

    for plan_code, target in OPTION_A_TARGETS.items():
        existing_policy = await repo.get_by_plan_code(plan_code)
        before_req = existing_policy.request_limit_per_day if existing_policy else None
        before_tok = existing_policy.token_limit_per_day if existing_policy else None
        existing_entry = dict(merged_entitlements.get(plan_code) or {})
        if not existing_entry:
            existing_entry = asdict(default_plan_entitlements(plan_code))
            existing_entry.pop("plan_code", None)
        before_qgen = existing_entry.get("question_gen_limit_per_day")

        report[plan_code] = {
            "before": {
                "request_limit_per_day": before_req,
                "token_limit_per_day": before_tok,
                "question_gen_limit_per_day": before_qgen,
            },
            "after": {
                "request_limit_per_day": target.request_limit_per_day,
                "token_limit_per_day": target.token_limit_per_day,
                "question_gen_limit_per_day": target.question_gen_limit_per_day,
            },
        }

        if not dry_run:
            actor_id = await _resolve_actor_id(
                session,
                getattr(existing_policy, "updated_by", None),
            )
            warning_pct = (
                int(existing_policy.warning_threshold_percent)
                if existing_policy is not None
                else 80
            )
            await repo.update_policy(
                plan_code=plan_code,
                request_limit_per_day=target.request_limit_per_day,
                token_limit_per_day=target.token_limit_per_day,
                warning_threshold_percent=warning_pct,
                updated_by=actor_id,
            )
            existing_entry["question_gen_limit_per_day"] = target.question_gen_limit_per_day
            merged_entitlements[plan_code] = existing_entry

    if not dry_run:
        await _upsert_system_setting_json(session, "plan_entitlements", merged_entitlements)
        await session.commit()
        for plan_code in OPTION_A_TARGETS:
            await invalidate_quota_policy_cache(plan_code, redis_client=redis_client)
        await invalidate_plan_entitlements_cache(redis_client=redis_client)

    return QuotaUpdateSummary(dry_run=dry_run, plans=report)


async def _main_async(apply: bool) -> int:
    redis_client: Any = None
    try:
        redis_client = get_redis_client()
    except Exception as exc:
        logger.warning("Redis unavailable for cache invalidation: %s", exc)

    try:
        async with async_session_factory() as session:
            summary = await apply_option_a_policies(
                session=session,
                redis_client=redis_client,
                dry_run=not apply,
            )
        mode = "APPLIED" if not summary.dry_run else "DRY-RUN"
        print(f"[{mode}] Option A Quota & Plan Entitlements:")
        for plan_code, delta in summary.plans.items():
            print(f"  {plan_code}: before={delta['before']} -> after={delta['after']}")
    finally:
        await close_redis_client()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Update Free/Pro quota_policies & plan_entitlements to Option A.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--dry-run", action="store_true", help="Preview changes without modifying DB (default).")
    group.add_argument("--apply", action="store_true", help="Apply Option A limits and invalidate caches.")
    args = parser.parse_args()
    return asyncio.run(_main_async(apply=bool(args.apply)))


if __name__ == "__main__":
    raise SystemExit(main())
