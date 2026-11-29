"""Focused tests for T-H03: BS-02 Admin/User Token & Cost Accuracy + YC 3 Token Budget."""

from __future__ import annotations

import asyncio
import uuid
from decimal import Decimal
from unittest.mock import AsyncMock, patch

import pytest
from redis.exceptions import ConnectionError as RedisConnectionError

from app.core.errors import TokenBudgetUnavailableError
from app.providers.usage_logger import (
    AIUsageLogger,
    calculate_cost,
    consume_last_llm_usage,
    record_last_llm_usage,
)
from app.services.token_budget_service import (
    TokenBudgetService,
    compute_input_cache_key,
    count_tokens,
    prefilter_document_pages,
)


class _FakeUsageRepo:
    def __init__(self) -> None:
        self.rows: list[dict] = []

    async def create_log(self, **kwargs):
        assert kwargs["total_tokens"] == kwargs["prompt_tokens"] + kwargs["completion_tokens"]
        self.rows.append(kwargs)
        return kwargs


def test_real_provider_usage_overrides_zero_and_split_estimates() -> None:
    """BS-02: actual provider tokens override caller 0 and .split() estimates; Ollama is $0."""
    repo = _FakeUsageRepo()
    logger_svc = AIUsageLogger(repository=repo)
    uid = uuid.uuid4()

    # 1. DeepSeek real usage overrides a caller passing `.split()` estimate (e.g. 50/10)
    record_last_llm_usage(
        prompt_tokens=1200,
        completion_tokens=400,
        total_tokens=1600,
        model_name="deepseek-chat",
        provider_used="deepseek",
    )
    asyncio.run(
        logger_svc.log_ai_call(
            user_id=uid,
            feature="course_summary",
            model_name="gemini-3.8-flash",
            prompt_tokens=50,
            completion_tokens=10,
        )
    )
    assert len(repo.rows) == 1
    row = repo.rows[0]
    assert row["prompt_tokens"] == 1200
    assert row["completion_tokens"] == 400
    assert row["total_tokens"] == 1600
    assert row["model_name"] == "deepseek-chat"
    assert row["provider_used"] == "deepseek"
    expected_ds_cost = Decimal(str(calculate_cost("deepseek-chat", 1200, 400, provider="deepseek")))
    assert row["estimated_cost"] == expected_ds_cost
    assert float(row["estimated_cost"]) > 0.0

    # 2. Ollama fallback bills $0.00 even if caller passed DeepSeek/Gemini model name
    async def _run_ollama_log() -> None:
        record_last_llm_usage(
            prompt_tokens=900,
            completion_tokens=300,
            total_tokens=1200,
            model_name="qwen2.5:3b",
            provider_used="ollama",
            fallback_reason="budget_exceeded",
        )
        await logger_svc.log_ai_call(
            user_id=uid,
            feature="chat",
            model_name="deepseek-chat",
            prompt_tokens=0,
            completion_tokens=0,
        )
        assert consume_last_llm_usage() is None

    asyncio.run(_run_ollama_log())
    ollama_row = repo.rows[1]
    assert ollama_row["model_name"] == "qwen2.5:3b"
    assert ollama_row["provider_used"] == "ollama"
    assert ollama_row["fallback_reason"] == "budget_exceeded"
    assert float(ollama_row["estimated_cost"]) == 0.0


def test_token_budget_fail_closed_when_redis_down() -> None:
    """Audit #4: Redis unreachable must raise TokenBudgetUnavailableError (HTTP 503)."""
    broken_redis = AsyncMock()
    broken_redis.eval.side_effect = RedisConnectionError("Redis offline")
    svc = TokenBudgetService(redis_client=broken_redis)
    with patch.object(TokenBudgetService, "_is_test_env", return_value=False):
        with pytest.raises(TokenBudgetUnavailableError):
            asyncio.run(
                svc.check_and_reserve_daily_tokens(
                    user_id=uuid.uuid4(),
                    estimated_tokens=500,
                )
            )


def test_reconcile_prevents_double_counting() -> None:
    """Audit #5: pre-reserve 1000 then actual 1250 adjusts Redis by +250, never +1250."""
    fake_redis = AsyncMock()
    fake_redis.eval.return_value = [1, 1000, 100000]
    fake_redis.incrby.return_value = 1250
    budget_svc = TokenBudgetService(redis_client=fake_redis)
    repo = _FakeUsageRepo()
    logger_svc = AIUsageLogger(repository=repo, token_budget_service=budget_svc)
    uid = uuid.uuid4()

    async def _run() -> None:
        await budget_svc.check_and_reserve_daily_tokens(user_id=uid, estimated_tokens=1000)
        record_last_llm_usage(
            prompt_tokens=900,
            completion_tokens=350,
            total_tokens=1250,
            model_name="deepseek-chat",
            provider_used="deepseek",
        )
        await logger_svc.log_ai_call(user_id=uid, feature="chat", model_name="deepseek-chat")

    asyncio.run(_run())
    # incrby called once with delta = 1250 - 1000 = +250 (NOT +1250!)
    fake_redis.incrby.assert_awaited_once()
    args = fake_redis.incrby.await_args.args
    assert args[1] == 250


def test_cache_key_tenant_isolation_and_prefilter() -> None:
    """Audit #37: cache key includes user_id & course_id; prefilter strips boilerplate."""
    k1 = compute_input_cache_key(content_text="hello", user_id="u1", course_id="c1")
    k2 = compute_input_cache_key(content_text="hello", user_id="u2", course_id="c1")
    assert k1 != k2
    assert count_tokens("Xin chào sinh viên EduSense!") > 0
    cleaned = prefilter_document_pages(
        [
            "Header Chung\nTrang 1\nNoi dung 1",
            "Header Chung\nTrang 2\nNoi dung 2",
            "Header Chung\nTrang 3\nNoi dung 3",
            "Header Chung\nReferences\n[1] Ref",
        ]
    )
    assert all("Header Chung" not in p for p in cleaned)
    assert "[1] Ref" not in cleaned[-1]
