"""Unit & integration tests for T-H07: Chat history #51+, Dense GroundingChecker, 3-Tier Semantic Grading, Confidence &
Tier 4 Degraded.
"""

from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.errors import AllAIProvidersUnavailableError
from app.services.chat_service import ChatService
from app.services.confidence_service import (
    RAG_CAUTION_WARNING,
    classify_confidence_level,
    compute_rag_confidence,
    evaluate_rag_retrieval_gate,
)
from app.services.grounding_checker import FALLBACK_NO_INFO_TEXT, GroundingChecker
from app.services.retrieval_service import RetrievalResult, RetrievedChunk
from app.services.sanitizer import PromptSanitizer
from app.services.semantic_grading_helper import (
    contains_negation_trap,
    evaluate_short_answer_tiers,
)
from app.worker.idempotency import IdempotencyGuard, idempotent_task


class _FakeEmbeddingAdapter:
    """Deterministic unit-vector embedding mock for offline tests."""

    def __init__(self, vectors: dict[str, list[float]]) -> None:
        self._vectors = vectors

    async def aembed_batch(self, texts: list[str], **_kwargs: object) -> list[list[float]]:
        out: list[list[float]] = []
        for t in texts:
            vec = self._vectors.get(t.strip())
            if vec is None:
                # Default orthogonal vector
                vec = [0.0, 0.0, 1.0]
            out.append(vec)
        return out


def _make_chunk(content: str, *, similarity: float = 0.85, title: str = "Slide Chương 1") -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        document_title=title,
        chunk_index=0,
        page_number=3,
        content=content,
        similarity_score=similarity,
    )


def test_negation_trap_detects_accented_and_unaccented_vietnamese() -> None:
    """Audit #19: Both accented and unaccented negation mismatches must escalate to Tier 3 LLM."""
    ref = "Cây AVL luôn tự cân bằng sau mỗi phép chèn."
    assert contains_negation_trap("Cây AVL không tự cân bằng sau phép chèn.", ref) is True
    assert contains_negation_trap("Cay AVL khong tu can bang sau phep chen.", ref) is True
    assert contains_negation_trap("Cay AVL chua can bang.", ref) is True
    assert contains_negation_trap("Ngoai tru truong hop xoa nut goc.", ref) is True
    assert contains_negation_trap("Cây AVL tự cân bằng chiều cao.", ref) is False


@pytest.mark.asyncio
async def test_short_answer_3_tier_pipeline() -> None:
    """YC 7: Tier 1 synonym (0 token), Tier 2 high/low cosine, and negation trap -> Tier 3."""
    ref = "Cây tìm kiếm nhị phân tự cân bằng"
    adapter = _FakeEmbeddingAdapter(
        {
            "BST tự cân bằng chiều cao": [0.95, 0.31, 0.0],
            ref: [1.0, 0.0, 0.0],
            "Mạng máy tính TCP/IP": [0.1, 0.99, 0.0],
            "Cấu trúc dữ liệu dạng cây": [0.65, 0.76, 0.0],
        }
    )

    # Tier 1: accepted_synonyms match (0 embedding/LLM calls)
    d1 = await evaluate_short_answer_tiers(
        student_ans="AVL Tree.",
        reference_ans=ref,
        accepted_synonyms=["AVL Tree", "Cây AVL"],
        max_score=2.0,
        embedding_adapter=adapter,
    )
    assert d1.tier == "tier1_synonym"
    assert d1.awarded_score == 2.0

    # Negation trap (unaccented) -> Tier 3 LLM even if words look similar
    d_neg = await evaluate_short_answer_tiers(
        student_ans="Cay tim kiem nhi phan khong tu can bang",
        reference_ans=ref,
        accepted_synonyms=["AVL Tree"],
        max_score=2.0,
        embedding_adapter=adapter,
    )
    assert d_neg.tier == "tier3_llm_needed"
    assert d_neg.has_negation_risk is True

    # Tier 2 high (>= 0.82) -> full score without LLM
    d2_hi = await evaluate_short_answer_tiers(
        student_ans="BST tự cân bằng chiều cao",
        reference_ans=ref,
        accepted_synonyms=[],
        max_score=2.0,
        embedding_adapter=adapter,
    )
    assert d2_hi.tier == "tier2_semantic_high"
    assert d2_hi.awarded_score == 2.0

    # Tier 2 low (<= 0.45) -> 0.0 without LLM
    d2_lo = await evaluate_short_answer_tiers(
        student_ans="Mạng máy tính TCP/IP",
        reference_ans=ref,
        accepted_synonyms=[],
        max_score=2.0,
        embedding_adapter=adapter,
    )
    assert d2_lo.tier == "tier2_semantic_low"
    assert d2_lo.awarded_score == 0.0

    # Middle band (0.45 < sim < 0.82) -> Tier 3 LLM
    d3 = await evaluate_short_answer_tiers(
        student_ans="Cấu trúc dữ liệu dạng cây",
        reference_ans=ref,
        accepted_synonyms=[],
        max_score=2.0,
        embedding_adapter=adapter,
    )
    assert d3.tier == "tier3_llm_needed"
    assert d3.awarded_score is None


@pytest.mark.asyncio
async def test_grounding_checker_ignores_technical_brackets_and_flags_fake_docs() -> None:
    """Audit #20: [mid] and [CLO1] must not be treated as hallucinated citations."""
    chunk = _make_chunk(
        "Thuật toán tìm kiếm nhị phân tính chỉ số giữa arr[mid] và đáp ứng chuẩn đầu ra.",
        similarity=0.88,
        title="Giải thuật",
    )
    claim_ok = "Trong tìm kiếm nhị phân, ta so sánh phần tử arr[mid] theo mục tiêu [CLO1] [1]."
    fake_adapter = _FakeEmbeddingAdapter(
        {
            "Trong tìm kiếm nhị phân, ta so sánh phần tử arr theo mục tiêu  .": [1.0, 0.0, 0.0],
            chunk.content: [0.95, 0.31, 0.0],
        }
    )
    checker = GroundingChecker(embedding_adapter=fake_adapter)
    eval_ok = await checker.verify_and_ground(
        generated_text=claim_ok,
        retrieved_chunks=[chunk],
    )
    assert eval_ok.is_grounded is True
    assert eval_ok.unsupported_claims == []
    assert len(eval_ok.verified_citations) == 1

    # Explicit fake doc citation must still be flagged as hallucinated
    eval_bad = await checker.verify_and_ground(
        generated_text="Nội dung này trích từ [Doc: Sách Hư Cấu, Page 99].",
        retrieved_chunks=[chunk],
    )
    assert eval_bad.is_grounded is False
    assert len(eval_bad.unsupported_claims) == 1


@pytest.mark.asyncio
async def test_rag_chat_abstain_skips_llm_and_quota_and_caution_returns_low_confidence() -> None:
    """YC 8 + Audit #18 + Audit #25: <0.35 abstains with 0 LLM/quota; 0.35-0.49 returns low + warning."""
    user_id = uuid.uuid4()
    conv_id = uuid.uuid4()
    course_id = uuid.uuid4()
    now = datetime.now(UTC)
    conv = SimpleNamespace(
        id=conv_id,
        user_id=user_id,
        course_id=course_id,
        conversation_type="rag",
        title="Test RAG",
    )

    chat_repo = MagicMock()
    chat_repo.get_conversation = AsyncMock(return_value=conv)
    chat_repo.get_messages = AsyncMock(return_value=[])
    chat_repo.update_conversation_title = AsyncMock()
    chat_repo.add_message = AsyncMock(
        side_effect=lambda **kw: SimpleNamespace(
            id=uuid.uuid4(),
            conversation_id=conv_id,
            role=kw["role"],
            content=kw["content"],
            model_name=kw.get("model_name"),
            prompt_tokens=kw.get("prompt_tokens", 0),
            completion_tokens=kw.get("completion_tokens", 0),
            latency_ms=kw.get("latency_ms", 0),
            created_at=now,
            confidence_score=kw.get("confidence_score"),
            confidence_level=kw.get("confidence_level"),
            confidence_breakdown=kw.get("confidence_breakdown"),
            gate_decision=kw.get("gate_decision"),
        )
    )

    quota_calls = 0

    @asynccontextmanager
    async def _reserve(**_kw: object):
        nonlocal quota_calls
        quota_calls += 1
        yield SimpleNamespace(remaining=10)

    quota_service = MagicMock()
    quota_service.reserve = _reserve
    usage_logger = MagicMock(log_ai_call=AsyncMock())
    gemini_adapter = MagicMock()
    gemini_adapter.agenerate_text = AsyncMock(
        return_value=SimpleNamespace(
            text="Định nghĩa cơ bản được nêu trong tài liệu [1].",
            model="deepseek-chat",
            prompt_tokens=50,
            completion_tokens=20,
            total_tokens=70,
        )
    )

    # Case 1: retrieval_score = 0.20 (< 0.35) -> ABSTAIN, 0 LLM calls, 0 quota reserved
    low_chunk = _make_chunk("Nội dung không liên quan", similarity=0.20)
    retrieval_abstain = MagicMock()
    retrieval_abstain.retrieve_context = AsyncMock(
        return_value=RetrievalResult(
            query="q",
            chunks=[low_chunk],
            total_found=1,
            formatted_context=low_chunk.content,
            has_relevant_context=True,
        )
    )
    svc_abstain = ChatService(
        chat_repo=chat_repo,
        gemini_adapter=gemini_adapter,
        quota_service=quota_service,
        usage_logger=usage_logger,
        retrieval_service=retrieval_abstain,
        sanitizer=PromptSanitizer(),
        grounding_checker=GroundingChecker(embedding_adapter=_FakeEmbeddingAdapter({})),
    )
    res_abstain = await svc_abstain.send_message(
        user_id=user_id, conversation_id=conv_id, content="Câu hỏi ngoài tài liệu"
    )
    assert res_abstain.message.content == FALLBACK_NO_INFO_TEXT
    assert res_abstain.gate_decision == "abstain"
    assert res_abstain.confidence_level == "low"
    assert quota_calls == 0
    gemini_adapter.agenerate_text.assert_not_awaited()

    # Case 2: retrieval_score = 0.42 (0.35-0.49) -> CAUTION, warning appended AFTER grounding, level='low'
    caution_chunk = _make_chunk("Định nghĩa cơ bản về hàng đợi ưu tiên.", similarity=0.42)
    retrieval_caution = MagicMock()
    retrieval_caution.retrieve_context = AsyncMock(
        return_value=RetrievalResult(
            query="q",
            chunks=[caution_chunk],
            total_found=1,
            formatted_context=caution_chunk.content,
            has_relevant_context=True,
        )
    )
    svc_caution = ChatService(
        chat_repo=chat_repo,
        gemini_adapter=gemini_adapter,
        quota_service=quota_service,
        usage_logger=usage_logger,
        retrieval_service=retrieval_caution,
        sanitizer=PromptSanitizer(),
        grounding_checker=GroundingChecker(
            embedding_adapter=_FakeEmbeddingAdapter(
                {
                    "Định nghĩa cơ bản được nêu trong tài liệu .": [1.0, 0.0, 0.0],
                    caution_chunk.content: [0.95, 0.31, 0.0],
                }
            )
        ),
    )
    res_caution = await svc_caution.send_message(
        user_id=user_id, conversation_id=conv_id, content="Hàng đợi ưu tiên là gì?"
    )
    assert res_caution.gate_decision == "caution"
    assert res_caution.confidence_level == "low"
    assert RAG_CAUTION_WARNING.strip() in res_caution.message.content
    assert quota_calls == 1

    # Case 3: Tier 4 AllAIProvidersUnavailableError -> raw Vector DB excerpts + citations (HTTP 200 degraded)
    gemini_down = MagicMock()
    gemini_down.agenerate_text = AsyncMock(
        side_effect=AllAIProvidersUnavailableError("All tiers down", fallback_reason="cloud_outage")
    )
    high_chunk = _make_chunk("Cây đỏ đen đảm bảo chiều cao O(log n).", similarity=0.88)
    retrieval_ok = MagicMock()
    retrieval_ok.retrieve_context = AsyncMock(
        return_value=RetrievalResult(
            query="q",
            chunks=[high_chunk],
            total_found=1,
            formatted_context=high_chunk.content,
            has_relevant_context=True,
        )
    )
    svc_t4 = ChatService(
        chat_repo=chat_repo,
        gemini_adapter=gemini_down,
        quota_service=quota_service,
        usage_logger=usage_logger,
        retrieval_service=retrieval_ok,
        sanitizer=PromptSanitizer(),
        grounding_checker=GroundingChecker(embedding_adapter=_FakeEmbeddingAdapter({})),
    )
    res_t4 = await svc_t4.send_message(
        user_id=user_id, conversation_id=conv_id, content="Cây đỏ đen có độ cao bao nhiêu?"
    )
    assert res_t4.degraded is True
    assert len(res_t4.citations) == 1
    assert "Cây đỏ đen đảm bảo chiều cao" in res_t4.message.content


def test_idempotency_releases_lock_on_pending_regrade() -> None:
    """Audit #47: pending_regrade must release the idempotency lock so user can regrade immediately."""
    store: dict[str, str] = {}

    class _FakeRedis:
        def set(self, k: str, v: str, nx: bool = False, ex: int | None = None) -> bool:
            if nx and k in store:
                return False
            store[k] = v
            return True

        def get(self, k: str) -> str | None:
            return store.get(k)

        def delete(self, k: str) -> int:
            return 1 if store.pop(k, None) is not None else 0

    guard = IdempotencyGuard(redis_client=_FakeRedis())

    @idempotent_task(task_name="practice_essay_grading", key_param="attempt_id", guard=guard)
    def _grade(attempt_id: str) -> dict[str, str]:
        return {"status": "pending_regrade"}

    r1 = _grade(attempt_id="att-123")
    assert r1 == {"status": "pending_regrade"}
    assert guard.get_status(key="att-123", task_name="practice_essay_grading") is None
    # Subsequent regrade call must be allowed (not skipped as COMPLETED)
    r2 = _grade(attempt_id="att-123")
    assert r2 == {"status": "pending_regrade"}


def test_confidence_classification_caution_always_low() -> None:
    """Audit #18: caution/abstain must always map to confidence_level='low'."""
    assert classify_confidence_level(0.85, gate_decision="caution") == "low"
    assert classify_confidence_level(0.85, gate_decision="answer") == "high"
    assert classify_confidence_level(0.60, gate_decision="answer") == "medium"
    res = compute_rag_confidence(
        retrieval_score=0.45, grounding_score=0.95, gate_decision="caution", cited_count=2
    )
    assert res.level == "low"
    gate, avg = evaluate_rag_retrieval_gate([_make_chunk("x", similarity=0.42)])
    assert gate == "caution" and avg == 0.42


@pytest.mark.asyncio
async def test_rag_llm_out_of_scope_marker_abstains_without_citations_while_general_chat_unchanged() -> None:
    """RAG uses strict RAG_SYSTEM_INSTRUCTION and converts [OUT_OF_SCOPE] into abstain with 0 citations."""
    from app.core.ai_types import GeminiResponse
    from app.services.chat_orchestrator import RAG_OUT_OF_SCOPE_MARKER, is_llm_out_of_scope_response

    assert is_llm_out_of_scope_response("[OUT_OF_SCOPE]") is True
    assert is_llm_out_of_scope_response("`[OUT_OF_SCOPE]`") is True
    assert is_llm_out_of_scope_response(FALLBACK_NO_INFO_TEXT) is True
    assert is_llm_out_of_scope_response("Theo tài liệu [1], phần này không phải [OUT_OF_SCOPE].") is False

    user_id = uuid.uuid4()
    conv_rag_id = uuid.uuid4()
    conv_gen_id = uuid.uuid4()
    course_id = uuid.uuid4()

    rag_conv = SimpleNamespace(
        id=conv_rag_id,
        user_id=user_id,
        title="Test RAG",
        course_id=course_id,
        conversation_type="rag",
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    gen_conv = SimpleNamespace(
        id=conv_gen_id,
        user_id=user_id,
        title="Test General",
        course_id=None,
        conversation_type="general",
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )

    chat_repo = MagicMock()
    chat_repo.get_conversation = AsyncMock(
        side_effect=lambda *, user_id, conversation_id: rag_conv if conversation_id == conv_rag_id else gen_conv
    )
    chat_repo.get_messages = AsyncMock(return_value=[])
    chat_repo.add_message = AsyncMock(
        side_effect=lambda **kw: SimpleNamespace(
            id=uuid.uuid4(),
            conversation_id=kw["conversation_id"],
            role=kw["role"],
            content=kw["content"],
            model_name=kw.get("model_name"),
            prompt_tokens=kw.get("prompt_tokens", 0),
            completion_tokens=kw.get("completion_tokens", 0),
            latency_ms=kw.get("latency_ms", 10),
            created_at=datetime.now(UTC),
            confidence_score=kw.get("confidence_score"),
            confidence_level=kw.get("confidence_level"),
            confidence_breakdown=kw.get("confidence_breakdown"),
            gate_decision=kw.get("gate_decision"),
        )
    )

    quota_service = MagicMock()

    @asynccontextmanager
    async def _reserve(**_kw: object):
        yield

    quota_service.reserve = _reserve
    usage_logger = MagicMock()
    usage_logger.log_ai_call = AsyncMock()

    unrelated_chunk = _make_chunk("Homework Assignment: Investigate Cost of Quality.", similarity=0.80)
    retrieval_service = MagicMock()
    retrieval_service.retrieve_context = AsyncMock(
        return_value=RetrievalResult(
            chunks=[unrelated_chunk],
            query="Công thức diện tích hình vuông là gì?",
            total_found=1,
            formatted_context=unrelated_chunk.content,
            has_relevant_context=True,
        )
    )

    llm_adapter = MagicMock()
    llm_adapter.agenerate_text = AsyncMock(
        return_value=GeminiResponse(
            text=RAG_OUT_OF_SCOPE_MARKER,
            model="deepseek-flash",
            prompt_tokens=120,
            completion_tokens=6,
            total_tokens=126,
            latency_ms=200,
        )
    )
    llm_adapter.agenerate_chat = AsyncMock(
        return_value=GeminiResponse(
            text="Diện tích hình vuông là S = a^2.",
            model="deepseek-flash",
            prompt_tokens=60,
            completion_tokens=20,
            total_tokens=80,
            latency_ms=150,
        )
    )

    svc = ChatService(
        chat_repo=chat_repo,
        gemini_adapter=llm_adapter,
        quota_service=quota_service,
        usage_logger=usage_logger,
        retrieval_service=retrieval_service,
        sanitizer=PromptSanitizer(),
        grounding_checker=GroundingChecker(embedding_adapter=_FakeEmbeddingAdapter({})),
    )

    # 1. RAG session: uses RAG_SYSTEM_INSTRUCTION and abstains cleanly with 0 citations
    rag_res = await svc.send_message(
        user_id=user_id,
        conversation_id=conv_rag_id,
        content="Công thức diện tích hình vuông là gì?",
    )
    rag_sys_prompt = llm_adapter.agenerate_text.call_args.kwargs["system_instruction"]
    assert RAG_OUT_OF_SCOPE_MARKER in rag_sys_prompt
    assert rag_res.gate_decision == "abstain"
    assert rag_res.confidence_level == "low"
    assert rag_res.confidence_score == 0.0
    assert rag_res.citations == []
    assert rag_res.message.content == FALLBACK_NO_INFO_TEXT

    # 2. General session ("Tất cả môn học"): still uses DEFAULT_SYSTEM_INSTRUCTION and answers freely
    gen_res = await svc.send_message(
        user_id=user_id,
        conversation_id=conv_gen_id,
        content="Công thức diện tích hình vuông là gì?",
    )
    gen_sys_prompt = llm_adapter.agenerate_chat.call_args.kwargs["system_instruction"]
    assert RAG_OUT_OF_SCOPE_MARKER not in gen_sys_prompt
    assert gen_res.gate_decision is None
    assert "S = a^2" in gen_res.message.content
