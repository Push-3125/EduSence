"""Regression tests for P1.4 [H17][H10]: RAG token estimation, single usage persistence, and error refund."""

from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.ai_service.rag.generation import GenerationModule
from app.core.ai_types import GeminiResponse, RetrievedChunk
from app.providers.gemini_adapter import GeminiAdapter
from app.services.chapter_service import ChapterService
from app.services.chat_service import ChatService, PrimaryRAGProvider
from app.services.course_summary_service import CourseSummaryError, CourseSummaryService
from app.services.sanitizer import PromptSanitizer
from app.services.token_budget_service import count_tokens, get_feature_token_budget


class _FakeQuotaService:
    @asynccontextmanager
    async def reserve(self, *, user_id: uuid.UUID, plan_code: str = "free"):
        yield SimpleNamespace(quota_warning=False)


class _SpyTokenBudgetService:
    def __init__(self) -> None:
        self.reserved: list[int] = []
        self.reconciled: list[tuple[int, int]] = []

    async def check_and_reserve_daily_tokens(
        self, *, user_id: uuid.UUID, estimated_tokens: int, plan_code: str = "free"
    ) -> SimpleNamespace:
        self.reserved.append(estimated_tokens)
        return SimpleNamespace(
            allowed=True,
            route_to_ollama=False,
            daily_used=estimated_tokens,
            daily_limit=80000,
        )

    async def reconcile_actual_tokens(
        self, *, user_id: uuid.UUID, estimated_tokens: int, actual_tokens: int
    ) -> None:
        self.reconciled.append((estimated_tokens, actual_tokens))


@pytest.mark.asyncio
async def test_p1_4_chat_service_estimates_rag_chunk_tokens_from_pre_retrieved_tuple() -> None:
    """H17: pre_retrieved=(bool, list[RetrievedChunk]) must unpack chunks so chunk tokens > 0."""
    user_id = uuid.uuid4()
    conv_id = uuid.uuid4()
    course_id = uuid.uuid4()

    chunks = [
        RetrievedChunk(
            chunk_id=uuid.uuid4(),
            document_id=uuid.uuid4(),
            document_title="Lecture 1",
            chunk_index=i,
            page_number=i + 1,
            content=f"Detailed distributed consensus algorithm content block number {i} " * 150,
            similarity_score=0.88,
        )
        for i in range(3)
    ]
    expected_chunk_tokens = sum(count_tokens(c.content) for c in chunks)
    assert expected_chunk_tokens > 3000

    conv = SimpleNamespace(
        id=conv_id,
        user_id=user_id,
        course_id=course_id,
        title="Test Conv",
        selected_document_ids=[],
        chapter_id=None,
        conversation_type="rag",
    )
    user_msg = SimpleNamespace(
        id=uuid.uuid4(),
        conversation_id=conv_id,
        role="user",
        content="Explain consensus",
        created_at=None,
    )
    assistant_msg = SimpleNamespace(
        id=uuid.uuid4(),
        conversation_id=conv_id,
        role="assistant",
        content="Consensus explanation [1]",
        created_at=None,
        model_name="deepseek-chat",
        prompt_tokens=100,
        completion_tokens=20,
        latency_ms=50,
    )

    chat_repo = MagicMock()
    chat_repo.get_conversation = AsyncMock(return_value=conv)
    chat_repo.get_conversation_by_id = AsyncMock(return_value=conv)
    chat_repo.get_messages = AsyncMock(return_value=[])
    chat_repo.list_messages = AsyncMock(return_value=[])
    chat_repo.add_message = AsyncMock(side_effect=[user_msg, assistant_msg])
    chat_repo.create_message = AsyncMock(side_effect=[user_msg, assistant_msg])
    chat_repo.touch_conversation = AsyncMock()
    chat_repo.update_conversation = AsyncMock()
    chat_repo.replace_message_citations = AsyncMock()

    primary_provider = MagicMock(spec=PrimaryRAGProvider)
    primary_provider.retrieve_for_query = AsyncMock(return_value=(True, chunks))
    primary_provider.generate_reply = AsyncMock(
        return_value=SimpleNamespace(
            raw_text="Consensus explanation [1]",
            text="Consensus explanation [1]",
            model_name="deepseek-chat",
            provider="primary_rag",
            has_relevant_context=True,
            retrieved_chunks=chunks,
            raw_references=[],
            citations=[],
            verified_citations=[],
            prompt_tokens=100,
            completion_tokens=20,
            total_tokens=120,
            degraded=False,
            degraded_reason=None,
            confidence_score=0.9,
            confidence_level="high",
            confidence_breakdown={},
            gate_decision="answer",
        )
    )

    usage_logger = MagicMock()
    usage_logger.log_ai_call = AsyncMock()

    token_budget = _SpyTokenBudgetService()
    service = ChatService(
        chat_repo=chat_repo,
        gemini_adapter=MagicMock(),
        quota_service=_FakeQuotaService(),
        usage_logger=usage_logger,
        chat_provider=primary_provider,
        token_budget_service=token_budget,
    )

    await service._send_rag_message(
        user_id=user_id,
        conv=conv,
        clean_content="Explain consensus",
        plan_code="pro",
    )

    assert len(token_budget.reserved) == 1
    chat_budget = get_feature_token_budget("chat")
    base_without_chunks = count_tokens("Explain consensus") + chat_budget.max_output_tokens
    assert token_budget.reserved[0] >= base_without_chunks + expected_chunk_tokens


@pytest.mark.asyncio
async def test_p1_4_rag_generation_persists_usage_exactly_once_for_gemini_and_deepseek(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """H10: One GenerationModule.generate call must trigger auto_persist_adapter_usage exactly once."""
    persist_calls: list[dict[str, object]] = []

    async def _spy_persist(**kwargs: object) -> None:
        persist_calls.append(kwargs)

    monkeypatch.setattr("app.providers.usage_logger.auto_persist_adapter_usage", _spy_persist)
    monkeypatch.setattr(
        "app.ai_service.rag.generation.auto_persist_adapter_usage",
        _spy_persist,
        raising=False,
    )

    chunk = RetrievedChunk(
        chunk_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        document_title="Notes.pdf",
        chunk_index=0,
        page_number=1,
        content="Distributed consensus ensures all nodes agree on a single value.",
        similarity_score=0.92,
    )

    fake_grounding = MagicMock()
    fake_grounding.verify_and_ground = AsyncMock(
        return_value=SimpleNamespace(
            is_grounded=True,
            grounding_score=0.9,
            final_text="Nodes agree on a value [1].",
            verified_citations=[],
        )
    )

    for provider_name, model_name in [("gemini", "gemini-2.5-flash"), ("deepseek", "deepseek-chat")]:
        persist_calls.clear()
        fake_response = GeminiResponse(
            text="Nodes agree on a value [1].",
            model=model_name,
            prompt_tokens=150,
            completion_tokens=40,
            total_tokens=190,
            provider_used=provider_name,
            fallback_reason="none",
        )
        adapter = GeminiAdapter(api_key="test-key", test_mode=False)
        monkeypatch.setattr(adapter, "_use_direct_gemini_only", lambda _r: True)
        monkeypatch.setattr(
            adapter, "_execute_with_retry_async", AsyncMock(return_value=fake_response)
        )

        gen = GenerationModule(llm_provider=adapter, grounding_checker=fake_grounding)
        await gen.generate(prompt="What is consensus?", chunks=[chunk])

        assert len(persist_calls) == 1, (
            f"Expected 1 persist call for {provider_name}, got {len(persist_calls)}"
        )
        assert persist_calls[0]["provider_used"] == provider_name


@pytest.mark.asyncio
async def test_p1_4_course_summary_refunds_daily_tokens_on_llm_error() -> None:
    """CourseSummaryService must reconcile reserved tokens back to 0 if LLM call fails."""
    user_id = uuid.uuid4()
    course_id = uuid.uuid4()
    doc_id = uuid.uuid4()

    course = SimpleNamespace(
        id=course_id,
        user_id=user_id,
        name="Distributed Systems",
        course_code="CS401",
        syllabus_clos=[],
    )
    doc = SimpleNamespace(
        id=doc_id,
        course_id=course_id,
        user_id=user_id,
        title="Lecture 1",
        original_file_name="lecture1.pdf",
        created_at=None,
        processing_status="completed",
        status="embedded",
    )
    chunk = SimpleNamespace(
        id=uuid.uuid4(),
        document_id=doc_id,
        content="Consensus protocols and fault tolerance fundamentals.",
        page_number=1,
        chunk_index=0,
    )

    course_repo = MagicMock()
    course_repo.get_course_by_id = AsyncMock(return_value=course)
    course_repo.get_by_id = AsyncMock(return_value=course)
    doc_repo = MagicMock()
    doc_repo.list_documents = AsyncMock(return_value=([doc], 1))
    chunk_repo = MagicMock()
    chunk_repo.get_text_chunks_by_document = AsyncMock(return_value=[chunk])
    chunk_repo.get_chunks_by_documents = AsyncMock(return_value=[chunk])
    chunk_repo.list_chunks_by_document_ids = AsyncMock(return_value=[chunk])
    chunk_repo.list_by_document = AsyncMock(return_value=[chunk])
    chapter_repo = MagicMock()
    chapter_repo.list_by_course = AsyncMock(return_value=[])
    chapter_repo.get_chapters_by_course = AsyncMock(return_value=[])
    summary_repo = MagicMock()
    summary_repo.get_by_course_id = AsyncMock(return_value=None)
    summary_repo.get_by_course = AsyncMock(return_value=None)

    failing_llm = MagicMock()
    failing_llm.agenerate_structured = AsyncMock(side_effect=RuntimeError("LLM backend down"))

    usage_logger = MagicMock()
    usage_logger.log_ai_call = AsyncMock()

    token_budget = _SpyTokenBudgetService()
    service = CourseSummaryService(
        course_repo=course_repo,
        document_repo=doc_repo,
        chunk_repo=chunk_repo,
        summary_repo=summary_repo,
        gemini_adapter=failing_llm,
        usage_logger=usage_logger,
        quota_service=_FakeQuotaService(),
        sanitizer=PromptSanitizer(),
        chapter_repo=chapter_repo,
        token_budget_service=token_budget,
    )
    service._acquire_summary_lock = AsyncMock(return_value=(None, "k", "t"))
    service._release_summary_lock = AsyncMock()

    with pytest.raises(CourseSummaryError):
        await service.generate_or_update_summary(
            user_id=user_id, course_id=course_id, plan_code="pro"
        )

    assert len(token_budget.reserved) == 1
    assert token_budget.reconciled == [(token_budget.reserved[0], 0)]


@pytest.mark.asyncio
async def test_p1_4_chapter_summary_refunds_daily_tokens_on_llm_error() -> None:
    """ChapterService must reconcile reserved tokens back to 0 if LLM call fails."""
    user_id = uuid.uuid4()
    course_id = uuid.uuid4()

    course = SimpleNamespace(id=course_id, user_id=user_id, name="CS401", syllabus_clos=[])
    chunk = SimpleNamespace(
        id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        content="Distributed systems chapter 1 lecture notes about Paxos and Raft.",
        page_number=1,
        chunk_index=0,
    )

    failing_llm = MagicMock()
    failing_llm.agenerate_structured = AsyncMock(side_effect=RuntimeError("LLM timeout"))

    usage_logger = MagicMock()
    usage_logger.log_ai_call = AsyncMock()

    token_budget = _SpyTokenBudgetService()
    service = ChapterService(
        course_repo=MagicMock(),
        chapter_repo=MagicMock(),
        gemini_adapter=failing_llm,
        usage_logger=usage_logger,
        sanitizer=PromptSanitizer(),
        quota_service=_FakeQuotaService(),
        token_budget_service=token_budget,
    )

    _content, status_label, _conf, _lvl = await service._generate_chapter_summary(
        course=course,
        default_title="Chapter 1",
        chunks=[chunk],
        user_id=user_id,
        plan_code="pro",
    )

    assert status_label == "failed"
    assert len(token_budget.reserved) == 1
    assert token_budget.reconciled == [(token_budget.reserved[0], 0)]
