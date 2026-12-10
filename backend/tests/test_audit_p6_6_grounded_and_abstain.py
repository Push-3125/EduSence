"""Regression & snapshot tests for P6.6 [M8]: unified grounded generation & chat abstain dedup."""

from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.services.grounded_generation import run_grounded_generation
from app.services.grounding_checker import GroundingEvaluation


class _FakeQuotaService:
    def __init__(self) -> None:
        self.reserve_calls = 0

    @asynccontextmanager
    async def reserve(self, *, user_id: uuid.UUID, plan_code: str = "free"):
        self.reserve_calls += 1
        yield


class _FakeTokenBudget:
    def __init__(self) -> None:
        self.reserved: list[int] = []
        self.reconciled: list[tuple[int, int]] = []

    async def check_and_reserve_daily_tokens(
        self, *, user_id: uuid.UUID, estimated_tokens: int, plan_code: str = "free"
    ) -> SimpleNamespace:
        self.reserved.append(estimated_tokens)
        return SimpleNamespace(route_to_ollama=False)

    async def reconcile_actual_tokens(
        self, *, user_id: uuid.UUID, estimated_tokens: int, actual_tokens: int
    ) -> None:
        self.reconciled.append((estimated_tokens, actual_tokens))


@pytest.mark.asyncio
async def test_p6_6_run_grounded_generation_retries_strictly_and_keeps_better_score(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When initial grounding fails, strict retry runs once and higher-scoring result wins."""
    evals = iter(
        [
            GroundingEvaluation(
                is_grounded=False,
                grounding_score=0.25,
                unsupported_claims=["claim-1", "claim-2"],
            ),
            GroundingEvaluation(
                is_grounded=True,
                grounding_score=0.88,
                unsupported_claims=[],
            ),
        ]
    )

    async def _fake_eval(**kwargs):
        return next(evals)

    monkeypatch.setattr(
        "app.services.grounded_generation.evaluate_summary_grounding",
        _fake_eval,
    )

    prompts_seen: list[str] = []

    async def _gen(sys_inst: str, route_ollama: bool) -> str:
        prompts_seen.append(sys_inst)
        return "initial-text" if len(prompts_seen) == 1 else "strict-grounded-text"

    quota = _FakeQuotaService()
    budget = _FakeTokenBudget()
    outcome = await run_grounded_generation(
        user_id=uuid.uuid4(),
        plan_code="pro",
        system_instruction="BASE_SYS",
        user_content="Summarize chapter",
        max_output_tokens=500,
        source_texts=["Source paragraph 1"],
        generate_fn=_gen,
        extract_text_fn=lambda s: s,
        token_budget_service=budget,
        quota_service=quota,
        embedding_adapter=MagicMock(),
        log_label="SnapshotTest",
    )

    assert len(prompts_seen) == 2
    assert prompts_seen[0] == "BASE_SYS"
    assert "BASE_SYS" in prompts_seen[1] and len(prompts_seen[1]) > len("BASE_SYS")
    assert outcome.result == "strict-grounded-text"
    assert outcome.grounding_eval is not None and outcome.grounding_eval.is_grounded is True
    assert outcome.confidence_score == pytest.approx(0.88)
    assert quota.reserve_calls == 1
    assert len(budget.reserved) == 1
    assert budget.reconciled == []


@pytest.mark.asyncio
async def test_p6_6_run_grounded_generation_refunds_tokens_on_llm_error() -> None:
    """If LLM generation fails, reserved daily tokens must be refunded with actual_tokens=0."""
    budget = _FakeTokenBudget()

    async def _failing_gen(sys_inst: str, route_ollama: bool) -> str:
        raise RuntimeError("simulated llm outage")

    with pytest.raises(RuntimeError, match="simulated llm outage"):
        await run_grounded_generation(
            user_id=uuid.uuid4(),
            plan_code="free",
            system_instruction="SYS",
            user_content="USER",
            max_output_tokens=300,
            source_texts=["src"],
            generate_fn=_failing_gen,
            extract_text_fn=lambda s: s,
            token_budget_service=budget,
            quota_service=_FakeQuotaService(),
            embedding_adapter=None,
        )

    assert len(budget.reserved) == 1
    assert budget.reconciled == [(budget.reserved[0], 0)]


@pytest.mark.asyncio
async def test_p6_6_primary_rag_provider_reuses_pre_gate_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Passing pre_gate_result prevents PrimaryRAGProvider from calling evaluate_rag_retrieval_gate twice."""
    from app.services.chat_orchestrator import PrimaryRAGProvider
    from app.services.retrieval_service import RetrievedChunk

    gate_spy = MagicMock(side_effect=AssertionError("gate should not be re-evaluated"))
    monkeypatch.setattr("app.services.chat_orchestrator.evaluate_rag_retrieval_gate", gate_spy)

    llm = MagicMock()
    llm.agenerate_text = AsyncMock(
        return_value=SimpleNamespace(
            text="Grounded answer [1]",
            model="deepseek-chat",
            prompt_tokens=10,
            completion_tokens=5,
            total_tokens=15,
        )
    )
    provider = PrimaryRAGProvider(
        retrieval_service=MagicMock(),
        gemini_adapter=llm,
    )
    chunk = RetrievedChunk(
        chunk_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        document_title="Doc",
        chunk_index=0,
        page_number=1,
        content="Relevant lecture content",
        similarity_score=0.9,
    )

    res = await provider.generate_reply(
        user_id=uuid.uuid4(),
        course_id=uuid.uuid4(),
        query="What is in the lecture?",
        history=[],
        pre_retrieved=(True, [chunk]),
        pre_gate_result=("answer", 0.9),
    )

    gate_spy.assert_not_called()
    assert res.has_relevant_context is True
    assert res.gate_decision == "answer"
    assert res.retrieval_score == pytest.approx(0.9)
