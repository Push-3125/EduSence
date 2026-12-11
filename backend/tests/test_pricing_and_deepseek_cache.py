"""TDD tests for Mục 2: Official DeepSeek & Google pricing, -preview matching, and cache-hit billing."""

from __future__ import annotations

import uuid
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.core.ai_types import (
    MODEL_PRICING_TABLE,
    calculate_cost,
    consume_last_llm_usage,
    get_model_pricing,
    start_llm_usage_scope,
)
from app.providers.deepseek_adapter import DeepSeekAdapter
from app.providers.usage_logger import AIUsageLogger


class _FakeUsageRepo:
    def __init__(self) -> None:
        self.rows: list[dict] = []

    async def create_log(self, **kwargs):
        self.rows.append(kwargs)
        return SimpleNamespace(**kwargs)


def test_preview_models_resolve_exact_table_not_fallback() -> None:
    """-preview suffixes must resolve to their exact model family rate instead of $0.075/$0.30."""
    p_lite = get_model_pricing("gemini-3.1-flash-lite-preview")
    assert p_lite.input_cost_per_million == 0.25
    assert p_lite.output_cost_per_million == 1.50

    p_lite_prefixed = get_model_pricing("models/gemini-3.1-flash-lite-preview")
    assert p_lite_prefixed == p_lite

    p_flash3 = get_model_pricing("gemini-3-flash-preview")
    assert p_flash3.input_cost_per_million == 0.50
    assert p_flash3.output_cost_per_million == 3.00

    p_pro31 = get_model_pricing("gemini-3.1-pro-preview")
    assert p_pro31.input_cost_per_million == 2.00
    assert p_pro31.output_cost_per_million == 12.00

    p_emb2 = get_model_pricing("gemini-embedding-2-preview")
    assert p_emb2.input_cost_per_million == 0.20
    assert p_emb2.output_cost_per_million == 0.0


def test_verified_official_pricing_rates_2026_12_11() -> None:
    """Verify official rates checked 2026-12-11 from DeepSeek & Google Gemini API docs."""
    ds_flash = get_model_pricing("deepseek-flash", provider="deepseek")
    assert ds_flash.input_cost_per_million == 0.30
    assert getattr(ds_flash, "cache_hit_input_cost_per_million", None) == 0.006
    assert ds_flash.output_cost_per_million == 1.20
    assert get_model_pricing("deepseek-v4-flash", provider="deepseek") == ds_flash

    ds_pro = get_model_pricing("deepseek-v4-pro", provider="deepseek")
    assert ds_pro.input_cost_per_million == 1.32
    assert getattr(ds_pro, "cache_hit_input_cost_per_million", None) == 0.044
    assert ds_pro.output_cost_per_million == 3.96

    assert MODEL_PRICING_TABLE["gemini-3.8-flash"].input_cost_per_million == 0.75
    assert MODEL_PRICING_TABLE["gemini-3.8-flash"].output_cost_per_million == 3.75

    assert MODEL_PRICING_TABLE["gemini-3.6-flash"].input_cost_per_million == 0.75
    assert MODEL_PRICING_TABLE["gemini-3.6-flash"].output_cost_per_million == 3.75

    assert MODEL_PRICING_TABLE["gemini-3.5-flash-lite"].input_cost_per_million == 0.30
    assert MODEL_PRICING_TABLE["gemini-3.5-flash-lite"].output_cost_per_million == 2.50

    assert MODEL_PRICING_TABLE["gemini-3.1-flash-lite"].input_cost_per_million == 0.25
    assert MODEL_PRICING_TABLE["gemini-3.1-flash-lite"].output_cost_per_million == 1.50

    assert MODEL_PRICING_TABLE["gemini-2.5-flash"].input_cost_per_million == 0.30
    assert MODEL_PRICING_TABLE["gemini-2.5-flash"].output_cost_per_million == 2.50

    assert MODEL_PRICING_TABLE["gemini-2.5-flash-lite"].input_cost_per_million == 0.10
    assert MODEL_PRICING_TABLE["gemini-2.5-flash-lite"].output_cost_per_million == 0.40

    assert MODEL_PRICING_TABLE["gemini-2.5-pro"].input_cost_per_million == 1.25
    assert MODEL_PRICING_TABLE["gemini-2.5-pro"].output_cost_per_million == 10.00

    assert MODEL_PRICING_TABLE["gemini-embedding-2"].input_cost_per_million == 0.20
    assert MODEL_PRICING_TABLE["gemini-embedding-2"].output_cost_per_million == 0.0

    assert MODEL_PRICING_TABLE["gemini-embedding-001"].input_cost_per_million == 0.15
    assert MODEL_PRICING_TABLE["gemini-embedding-001"].output_cost_per_million == 0.0


def test_unverified_and_retired_models_keep_prior_rates() -> None:
    """Retired models absent from official 2026-12-11 pricing pages keep existing rates."""
    assert MODEL_PRICING_TABLE["deepseek-chat"].input_cost_per_million == 0.27
    assert MODEL_PRICING_TABLE["deepseek-chat"].output_cost_per_million == 1.10
    assert MODEL_PRICING_TABLE["deepseek-reasoner"].input_cost_per_million == 0.55
    assert MODEL_PRICING_TABLE["deepseek-reasoner"].output_cost_per_million == 2.19
    assert MODEL_PRICING_TABLE["gemini-2.0-flash"].input_cost_per_million == 0.075
    assert MODEL_PRICING_TABLE["gemini-2.0-flash"].output_cost_per_million == 0.30
    assert MODEL_PRICING_TABLE["gemini-1.5-flash"].input_cost_per_million == 0.075
    assert MODEL_PRICING_TABLE["gemini-1.5-flash-8b"].input_cost_per_million == 0.0375
    assert MODEL_PRICING_TABLE["gemini-1.5-pro"].input_cost_per_million == 1.25
    assert MODEL_PRICING_TABLE["gemini-1.5-pro"].output_cost_per_million == 5.00
    assert MODEL_PRICING_TABLE["text-embedding-004"].input_cost_per_million == 0.02


@pytest.mark.asyncio
async def test_deepseek_cache_hit_and_miss_tokens_parsed_and_billed() -> None:
    """DeepSeekAdapter extracts cache hit/miss tokens and AIUsageLogger bills cache hit at discount."""
    adapter = DeepSeekAdapter(api_key="test-key", model="deepseek-flash")
    payload = {
        "model": "deepseek-flash",
        "choices": [{"message": {"content": "Hello"}, "finish_reason": "stop"}],
        "usage": {
            "prompt_tokens": 10000,
            "completion_tokens": 2000,
            "total_tokens": 12000,
            "prompt_cache_hit_tokens": 8000,
            "prompt_cache_miss_tokens": 2000,
        },
    }

    with start_llm_usage_scope():
        resp = adapter._parse_response(payload)
        assert resp.prompt_cache_hit_tokens == 8000
        assert resp.prompt_cache_miss_tokens == 2000

        repo = _FakeUsageRepo()
        logger_svc = AIUsageLogger(repository=repo)
        await logger_svc.log_ai_call(
            user_id=uuid.uuid4(),
            feature="chat",
            model_name="deepseek-flash",
        )
        assert consume_last_llm_usage() is None

    assert len(repo.rows) == 1
    # 8000 * 0.006/1M + 2000 * 0.30/1M + 2000 * 1.20/1M = 0.000048 + 0.0006 + 0.0024 = 0.003048
    assert repo.rows[0]["estimated_cost"] == Decimal("0.003048")

    # Verify fallback to OpenAI-compatible prompt_tokens_details.cached_tokens when cache fields omitted
    with start_llm_usage_scope():
        resp2 = adapter._parse_response(
            {
                "model": "deepseek-flash",
                "choices": [{"message": {"content": "Hi"}, "finish_reason": "stop"}],
                "usage": {
                    "prompt_tokens": 10000,
                    "completion_tokens": 2000,
                    "total_tokens": 12000,
                    "prompt_tokens_details": {"cached_tokens": 8000},
                },
            }
        )
        assert resp2.prompt_cache_hit_tokens == 8000
        assert resp2.prompt_cache_miss_tokens == 2000

    # Direct calculate_cost with explicit hit/miss counts
    direct_cost = calculate_cost(
        "deepseek-flash",
        prompt_tokens=10000,
        completion_tokens=2000,
        provider="deepseek",
        prompt_cache_hit_tokens=8000,
        prompt_cache_miss_tokens=2000,
    )
    assert direct_cost == pytest.approx(0.003048, rel=1e-6)
