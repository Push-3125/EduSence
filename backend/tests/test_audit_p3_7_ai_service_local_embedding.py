"""Regression tests for P3.7 [H9][L2]: Local embedding injection in ai_service (no loopback HTTP, Tier 2 works)."""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.ai_service.quota_router import (
    InternalChatRequest,
    InternalChunkPayload,
    InternalGradeRequest,
    RequestRouter,
)
from app.ai_service.rag.generation import GenerationModule
from app.core.ai_types import GeminiResponse, RetrievedChunk


class _UnitEmbeddingAdapter:
    """Deterministic local embedding adapter producing high cosine similarity for matching texts."""

    model = "local-unit-test"
    dimension = 4

    async def aembed_batch(self, texts: list[str], **_kw: object) -> list[list[float]]:
        return [[1.0, 0.0, 0.0, 0.0] for _ in texts]

    async def aembed_text(self, text: str, **_kw: object) -> list[float]:
        return [1.0, 0.0, 0.0, 0.0]


@pytest.mark.asyncio
async def test_p3_7_grounding_in_ai_service_uses_local_embedding_no_http_loopback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """GenerationModule and RequestRouter.handle_chat must NOT trigger HTTP loopback to /internal/v1/embed."""
    local_adapter = _UnitEmbeddingAdapter()
    monkeypatch.setattr("app.ai_service.rag.generation.get_embedding_adapter", lambda: local_adapter)
    monkeypatch.setattr("app.ai_service.quota_router._resolve_embedding_adapter", lambda: local_adapter)
    monkeypatch.setattr(
        "app.clients.ai_client.AIRequestClient._post",
        AsyncMock(side_effect=AssertionError("Loopback HTTP /internal/v1/embed must not be called!")),
    )

    fake_llm = MagicMock()
    fake_llm.agenerate_text = AsyncMock(
        return_value=GeminiResponse(
            text="Raft guarantees leader election safety across distributed nodes [1].",
            model="deepseek-chat",
            prompt_tokens=20,
            completion_tokens=10,
            total_tokens=30,
            provider_used="deepseek",
            fallback_reason="none",
        )
    )

    chunk = RetrievedChunk(
        chunk_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        document_title="Distributed.pdf",
        chunk_index=0,
        page_number=1,
        content="Raft guarantees leader election safety across distributed nodes.",
        similarity_score=0.92,
    )

    # 1. GenerationModule
    gen = GenerationModule(llm_provider=fake_llm)
    ans = await gen.generate(prompt="Explain Raft safety", chunks=[chunk])
    assert ans.grounding_score > 0.5

    # 2. RequestRouter.handle_chat
    monkeypatch.setattr("app.ai_service.quota_router._resolve_gemini_adapter", lambda: fake_llm)
    router = RequestRouter()
    res = await router.handle_chat(
        InternalChatRequest(
            user_id=uuid.uuid4(),
            plan_code="pro",
            prompt="Explain Raft safety",
            retrieved_chunks=[
                InternalChunkPayload(
                    chunk_id=chunk.chunk_id,
                    document_id=chunk.document_id,
                    document_title=chunk.document_title,
                    chunk_index=0,
                    page_number=1,
                    content=chunk.content,
                    similarity_score=0.92,
                )
            ],
            run_grounding=True,
            enforce_quota=False,
        )
    )
    assert res["is_grounded"] is True


@pytest.mark.asyncio
async def test_p3_7_handle_grade_resolves_near_match_at_tier2_without_llm(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Short-answer grading with semantically equivalent answer finishes at Tier 2 without calling LLM."""
    local_adapter = _UnitEmbeddingAdapter()
    llm_spy = MagicMock()
    llm_spy.agenerate_text = AsyncMock(side_effect=AssertionError("LLM must not be called for Tier 2 match!"))
    monkeypatch.setattr("app.ai_service.quota_router._resolve_embedding_adapter", lambda: local_adapter)
    monkeypatch.setattr("app.ai_service.quota_router._resolve_gemini_adapter", lambda: llm_spy)

    router = RequestRouter()
    res = await router.handle_grade(
        InternalGradeRequest(
            user_id=uuid.uuid4(),
            plan_code="pro",
            question_type="short_answer",
            question_content="What is CAP theorem?",
            expected_answer=(
                "Consistency, Availability, and Partition tolerance cannot all be guaranteed simultaneously."
            ),
            student_answer=(
                "A distributed system cannot simultaneously ensure consistency, "
                "availability, and partition tolerance."
            ),
            max_score=10.0,
            enforce_quota=False,
        )
    )
    assert res["needs_llm"] is False
    assert "tier2" in str(res["tier_decision"])
    assert res["score"] == 10.0
    llm_spy.agenerate_text.assert_not_awaited()
