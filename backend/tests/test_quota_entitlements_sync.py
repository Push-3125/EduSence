"""TDD tests for Item 4: AIQuotaService question_gen sync with plan_entitlements & Option A script."""

from __future__ import annotations

import json
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from app.services.plan_entitlements import ENTITLEMENTS_CACHE_KEY, PlanEntitlements
from app.services.quota_service import AIQuotaService, QuotaExceededError


@pytest.mark.asyncio
async def test_ai_quota_service_reads_question_gen_limit_from_plan_entitlements(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """check_quota and reserve_quota with feature='question_gen' must follow plan_entitlements, not .env."""
    monkeypatch.setattr("app.services.quota_service.settings.pro_daily_question_gen_limit", 50)
    monkeypatch.setattr("app.services.quota_service.settings.free_daily_question_gen_limit", 5)

    entitlements_payload = json.dumps(
        {
            "free": {"question_gen_limit_per_day": 5},
            "pro": {"question_gen_limit_per_day": 30},
        }
    )

    fake_redis = AsyncMock()

    async def fake_get(key: str) -> str | None:
        if key == ENTITLEMENTS_CACHE_KEY:
            return entitlements_payload
        if key.startswith("quota:ai:question_gen:"):
            return "29"
        return None

    fake_redis.get = AsyncMock(side_effect=fake_get)
    fake_redis.eval = AsyncMock(return_value=-2)

    svc = AIQuotaService(redis_client=fake_redis)
    uid = uuid.uuid4()

    status = await svc.check_quota(user_id=uid, plan_code="pro", feature="question_gen")
    assert status.limit == 30
    assert status.used == 29
    assert status.remaining == 1
    assert status.can_proceed is True

    with pytest.raises(QuotaExceededError) as exc_info:
        await svc.reserve_quota(user_id=uid, plan_code="pro", feature="question_gen")
    assert "30" in str(exc_info.value)
    # 5th eval arg is str(feature_limit) -> must be "30", NOT "50"
    eval_args = fake_redis.eval.await_args.args
    assert eval_args[5] == "30"

    # Explicit constructor override in tests remains respected
    custom_svc = AIQuotaService(redis_client=fake_redis, pro_question_gen_limit=7)
    custom_status = await custom_svc.check_quota(user_id=uid, plan_code="pro", feature="question_gen")
    assert custom_status.limit == 7


@pytest.mark.asyncio
async def test_update_quota_policies_option_a_dry_run_and_apply() -> None:
    from scripts.update_quota_policies import OPTION_A_TARGETS, apply_option_a_policies

    policies = {
        "free": SimpleNamespace(
            request_limit_per_day=50,
            token_limit_per_day=15000,
            warning_threshold_percent=80,
            updated_by=uuid.uuid4(),
        ),
        "pro": SimpleNamespace(
            request_limit_per_day=300,
            token_limit_per_day=80000,
            warning_threshold_percent=80,
            updated_by=uuid.uuid4(),
        ),
    }
    entitlements_row = SimpleNamespace(
        key="plan_entitlements",
        value_json={
            "free": {"max_file_mb": 20, "question_gen_limit_per_day": 5, "features": {"priority_queue": False}},
            "pro": {"max_file_mb": 50, "question_gen_limit_per_day": 50, "features": {"priority_queue": True}},
        },
    )

    class _FakeRepo:
        def __init__(self) -> None:
            self.updated_calls: list[dict[str, object]] = []

        async def get_by_plan_code(self, code: str) -> SimpleNamespace | None:
            return policies.get(code)

        async def get_system_setting_json(self, key: str) -> dict | None:
            if key == "plan_entitlements":
                return dict(entitlements_row.value_json)
            return None

        async def update_policy(self, **kwargs: object) -> SimpleNamespace:
            self.updated_calls.append(kwargs)
            p = policies[str(kwargs["plan_code"])]
            p.request_limit_per_day = int(kwargs["request_limit_per_day"])  # type: ignore[arg-type]
            p.token_limit_per_day = int(kwargs["token_limit_per_day"])  # type: ignore[arg-type]
            return p

    written_settings: dict[str, dict] = {}

    async def _save_setting(session: object, key: str, value_json: dict) -> None:
        written_settings[key] = value_json
        entitlements_row.value_json = value_json

    fake_session = AsyncMock()
    fake_redis = AsyncMock()

    # 1. Dry run: 0 writes, 0 commits, 0 cache invalidations
    dry_repo = _FakeRepo()
    with (
        patch("scripts.update_quota_policies.QuotaPolicyRepository", return_value=dry_repo),
        patch("scripts.update_quota_policies._upsert_system_setting_json", side_effect=_save_setting),
    ):
        summary = await apply_option_a_policies(
            session=fake_session,
            redis_client=fake_redis,
            dry_run=True,
        )
    assert summary.dry_run is True
    assert len(dry_repo.updated_calls) == 0
    assert written_settings == {}
    fake_session.commit.assert_not_awaited()
    fake_redis.delete.assert_not_awaited()

    # 2. Apply: updates Option A limits & preserves other entitlement keys & invalidates caches
    apply_repo = _FakeRepo()
    with (
        patch("scripts.update_quota_policies.QuotaPolicyRepository", return_value=apply_repo),
        patch("scripts.update_quota_policies._upsert_system_setting_json", side_effect=_save_setting),
    ):
        applied = await apply_option_a_policies(
            session=fake_session,
            redis_client=fake_redis,
            dry_run=False,
        )
    assert applied.dry_run is False
    assert policies["free"].token_limit_per_day == OPTION_A_TARGETS["free"].token_limit_per_day == 25000
    assert policies["free"].request_limit_per_day == OPTION_A_TARGETS["free"].request_limit_per_day == 30
    assert policies["pro"].token_limit_per_day == OPTION_A_TARGETS["pro"].token_limit_per_day == 120000
    assert policies["pro"].request_limit_per_day == OPTION_A_TARGETS["pro"].request_limit_per_day == 200
    saved_ent = written_settings["plan_entitlements"]
    assert saved_ent["free"]["question_gen_limit_per_day"] == 5
    assert saved_ent["pro"]["question_gen_limit_per_day"] == 30
    assert saved_ent["pro"]["max_file_mb"] == 50
    assert saved_ent["pro"]["features"] == {"priority_queue": True}
    fake_session.commit.assert_awaited_once()
    deleted_keys = {call.args[0] for call in fake_redis.delete.await_args_list}
    assert ENTITLEMENTS_CACHE_KEY in deleted_keys
    assert "edusense:policy:quota:free" in deleted_keys
    assert "edusense:policy:quota:pro" in deleted_keys
    _ = PlanEntitlements
