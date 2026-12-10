"""Regression tests for R-10: grounded generation token refund & worker usage_logger token_budget_service."""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.chapter_service import ChapterGroundingError, ChapterService
from app.services.grounded_generation import run_grounded_generation
from app.services.grounding_checker import GroundingEvaluation
from app.services.token_budget_service import set_reserved_daily_tokens


class _RecordingTokenBudgetService:
    def __init__(self) -> None:
        self.reserved: list[int] = []
        self.reconciled: list[tuple[int, int]] = []

    async def check_and_reserve_daily_tokens(
        self, *, user_id: uuid.UUID, estimated_tokens: int, plan_code: str
    ) -> SimpleNamespace:
        self.reserved.append(estimated_tokens)
        set_reserved_daily_tokens(user_id, estimated_tokens)
        return SimpleNamespace(route_to_ollama=False)

    async def reconcile_actual_tokens(
        self, *, user_id: uuid.UUID, estimated_tokens: int, actual_tokens: int
    ) -> None:
        self.reconciled.append((estimated_tokens, actual_tokens))


@pytest.mark.asyncio
async def test_r10_strict_retry_failure_does_not_refund_initial_successful_llm_tokens() -> None:
    """R-10 (1): If initial LLM call succeeds and strict retry fails, do NOT refund initial tokens to 0."""
    uid = uuid.uuid4()
    budget = _RecordingTokenBudgetService()
    calls = 0

    async def _gen(sys_prompt: str, route_to_ollama: bool) -> str:
        nonlocal calls
        calls += 1
        if calls == 1:
            return "Initial ungrounded summary that already consumed tokens."
        raise TimeoutError("Strict retry timed out")

    ungrounded = GroundingEvaluation(
        is_grounded=False,
        grounding_score=0.25,
        unsupported_claims=["claim"],
    )

    with patch(
        "app.services.grounded_generation.evaluate_summary_grounding",
        new=AsyncMock(return_value=ungrounded),
    ):
        with pytest.raises(TimeoutError, match="Strict retry timed out"):
            await run_grounded_generation(
                user_id=uid,
                plan_code="free",
                system_instruction="Summarize strictly.",
                user_content="Document content.",
                max_output_tokens=512,
                source_texts=["Document content."],
                generate_fn=_gen,
                extract_text_fn=lambda x: x,
                token_budget_service=budget,  # type: ignore[arg-type]
                embedding_adapter=MagicMock(),
                log_label="TestSummary",
            )

    assert calls == 2
    assert len(budget.reserved) == 1
    assert budget.reconciled == [], (
        f"Initial successful LLM call tokens were erroneously refunded to 0 on retry failure: {budget.reconciled}"
    )


@pytest.mark.asyncio
async def test_r10_chapter_grounding_error_reconciles_tokens_when_usage_logger_lacks_budget_service() -> None:
    """R-10 (2): Raising ChapterGroundingError must not leave reserved daily tokens stranded."""
    uid = uuid.uuid4()
    budget = _RecordingTokenBudgetService()

    # Usage logger WITHOUT token_budget_service (e.g. worker/mock context)
    usage_logger = MagicMock()
    usage_logger.log_ai_call = AsyncMock()

    gemini_adapter = MagicMock()
    gemini_adapter.model = "gemini-test"
    gemini_adapter.agenerate_structured = AsyncMock(
        return_value=SimpleNamespace(
            title="Ch1",
            short_description="Desc",
            detailed_summary="Hallucinated summary content.",
            key_topics=[],
            key_concepts=[],
        )
    )

    sanitizer = MagicMock()
    sanitizer.build_isolated_prompt.return_value = SimpleNamespace(
        system_instruction="sys",
        user_content="content",
    )
    sanitizer.sanitize_document_context.side_effect = lambda s, **_kw: s

    svc = ChapterService(
        course_repo=MagicMock(),
        chapter_repo=MagicMock(),
        chunk_repo=MagicMock(),
        summary_repo=MagicMock(),
        clo_repo=MagicMock(),
        gemini_adapter=gemini_adapter,
        embedding_adapter=MagicMock(),
        usage_logger=usage_logger,
        quota_service=None,
        token_budget_service=budget,  # type: ignore[arg-type]
        sanitizer=sanitizer,
    )

    ungrounded = GroundingEvaluation(
        is_grounded=False,
        grounding_score=0.20,
        unsupported_claims=["x"],
    )

    course = SimpleNamespace(id=uuid.uuid4(), name="SE101", syllabus_clos=[])
    chunks = [SimpleNamespace(content="Source text chunk 1.")]

    with patch(
        "app.services.grounded_generation.evaluate_summary_grounding",
        new=AsyncMock(return_value=ungrounded),
    ):
        with pytest.raises(ChapterGroundingError):
            await svc._generate_chapter_summary(
                course=course,  # type: ignore[arg-type]
                default_title="Chapter 1",
                chunks=chunks,  # type: ignore[arg-type]
                user_id=uid,
                plan_code="free",
            )

    assert len(budget.reserved) == 1
    assert len(budget.reconciled) == 1, (
        "Reserved tokens were left stranded after ChapterGroundingError when usage_logger lacked token_budget_service"
    )
    assert budget.reconciled[0][0] == budget.reserved[0]
