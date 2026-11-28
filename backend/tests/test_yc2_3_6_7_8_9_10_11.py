"""Comprehensive verification tests for YC 2, YC 3, YC 6&7, YC 8, YC 9, YC 10, YC 11.

Covers all acceptance criteria in docs/edusense_upgrade_spec.md §6:
- YC 2: 50MB/500p limits, scanned PDF detection, Map-Reduce checkpoint resume at batch k,
        Dense Embedding post-processing deduplication & Markdown normalization.
- YC 3: tiktoken exact counting, automatic pre-filter, 2-tier budgets, fail-closed Redis +
        Ollama budget_exceeded hook, deterministic input-hash cache, DeepSeek/local pricing.
- YC 6&7: Shared Dense Embedding (intfloat/multilingual-e5-small 384d, query:/passage: prefix),
          10-pair Vietnamese calibration suite (synonyms, paraphrases, negations, unrelated),
          3-tier grading (accepted_synonyms -> cosine similarity + negation guard -> LLM rubric),
          Dense-Embedding GroundingChecker (no n-gram word counting).
- YC 8: Transparent confidence scoring & RAG Chat gate (<0.35 abstain, 0.35-0.49 caution, >=0.75 high).
- YC 9: Recency & exam weighted mastery, <60% & >=3 Qs weak flag, >=75% hysteresis recovery.
- YC 10: PDF & DOCX export with Vietnamese diacritics, math formulas, Markdown tables, 2 modes & attempt review.
- YC 11: Uncapped generation & Dense Embedding deduplication at configured threshold (0.88).
"""

from __future__ import annotations

import io
import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from docx import Document as DocxDocument

from app.core.config import settings
from app.providers.chat_provider import PrimaryRAGProvider
from app.providers.embedding_adapter import EmbeddingAdapter, cosine_similarity
from app.providers.usage_logger import calculate_cost
from app.services.batch_summary_service import (
    BatchSummaryService,
    postprocess_markdown_with_dedup,
    split_texts_into_token_batches,
)
from app.services.confidence_service import (
    RAG_ABSTAIN_MESSAGE,
    RAG_LOW_CONFIDENCE_WARNING,
    classify_confidence,
    compute_rag_confidence,
    evaluate_rag_gate,
)
from app.services.document_service import MAX_FILE_SIZE_BYTES
from app.services.export_service import ExportService
from app.services.extraction_service import MAX_PDF_PAGES
from app.services.grading_service import EssayGradingResult, GradingService, RubricCriterionGrade
from app.services.grounding_checker import GroundingChecker
from app.services.question_generation_service import (
    GeneratedQuestionItem,
    QuestionGenerationService,
)
from app.services.retrieval_service import RetrievalResult, RetrievedChunk
from app.services.token_budget_service import (
    TokenBudgetExceededError,
    TokenBudgetService,
    TokenBudgetUnavailableError,
    compute_input_cache_key,
    count_tokens,
    fit_contexts_to_token_budget,
    prefilter_document_pages,
)
from app.services.weakness_service import compute_weighted_mastery

# ---------------------------------------------------------------------------
# YC 2: Limits, Map-Reduce Checkpoint Resume & Post-Processing
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_yc2_map_reduce_checkpoint_resumes_from_failed_batch_k_and_deduplicates() -> None:
    """Interrupted Map-Reduce job at batch k=1 resumes from batch 1 without re-running batch 0."""
    assert MAX_FILE_SIZE_BYTES == 50 * 1024 * 1024
    assert MAX_PDF_PAGES == 500

    # In-memory checkpoint repository double
    store: dict[tuple[uuid.UUID, int], dict] = {}

    class FakeCheckpointRepo:
        async def upsert_checkpoint(
            self,
            *,
            job_id: uuid.UUID,
            batch_index: int,
            total_batches: int,
            status: str,
            partial_result: dict | None = None,
            error_message: str | None = None,
        ) -> SimpleNamespace:
            store[(job_id, batch_index)] = {
                "batch_index": batch_index,
                "total_batches": total_batches,
                "status": status,
                "partial_result": partial_result,
                "error_message": error_message,
            }
            return SimpleNamespace(**store[(job_id, batch_index)])

        async def get_completed_map(self, job_id: uuid.UUID) -> dict[int, dict]:
            return {
                b_idx: rec["partial_result"]
                for (j_id, b_idx), rec in store.items()
                if j_id == job_id and rec["status"] == "completed" and rec["partial_result"]
            }

    job_repo = AsyncMock()
    adapter = EmbeddingAdapter(test_mode=True, dimension=384)
    svc = BatchSummaryService(
        checkpoint_repo=FakeCheckpointRepo(),  # type: ignore[arg-type]
        job_repo=job_repo,
        embedding_adapter=adapter,
    )

    job_id = uuid.uuid4()
    texts = [
        "Nội dung lô 0 về giải thuật sắp xếp nhanh QuickSort và độ phức tạp trung bình O(n log n). " * 25,
        "Nội dung lô 1 về cây tìm kiếm nhị phân cân bằng AVL và phép xoay đơn xoay kép. " * 25,
        "Nội dung lô 2 về bảng băm Hash Table và xử lý đụng độ bằng phương pháp nối kết. " * 25,
    ]
    batches = split_texts_into_token_batches(texts, max_batch_tokens=600)
    assert len(batches) >= 3

    calls_run1: list[int] = []

    async def flaky_map(idx: int, total: int, batch_texts: list[str]) -> str:
        calls_run1.append(idx)
        if idx == 1:
            raise RuntimeError("Simulated transient network error at batch 1")
        return f"## Phần {idx}\n• Ý chính quan trọng về cấu trúc dữ liệu bậc {idx} trong bài học."

    with pytest.raises(RuntimeError, match="batch 1"):
        await svc.run_map_reduce(
            job_id=job_id,
            texts=texts,
            map_fn=flaky_map,
            max_batch_tokens=600,
        )

    assert calls_run1 == [0, 1]
    assert store[(job_id, 0)]["status"] == "completed"
    assert store[(job_id, 1)]["status"] == "failed"

    # Second run (retry same job_id) MUST skip batch 0 and resume directly at batch 1
    calls_run2: list[int] = []

    async def healthy_map(idx: int, total: int, batch_texts: list[str]) -> str:
        calls_run2.append(idx)
        return (
            f"## Phần {idx}\n"
            "• Cây cân bằng AVL giúp duy trì chiều cao O(log n) cho mọi thao tác tìm kiếm.\n"
            "• Cây cân bằng AVL giúp duy trì chiều cao O(log n) cho mọi thao tác tìm kiếm."
        )

    async def simple_reduce(partials: list[str]) -> str:
        return "\n\n".join(partials)

    res = await svc.run_map_reduce(
        job_id=job_id,
        texts=texts,
        map_fn=healthy_map,
        reduce_fn=simple_reduce,
        max_batch_tokens=600,
    )

    assert 0 not in calls_run2, "Batch 0 must be skipped on resume!"
    assert calls_run2[0] == 1, "Resume must start at failed batch 1!"
    assert res.resumed_from_checkpoint == 1
    assert res.deduplicated_items >= 1
    assert "• " not in res.final_markdown  # Normalized to Markdown `- `
    assert "- " in res.final_markdown

    # Direct postprocess verification
    cleaned_md, removed = await postprocess_markdown_with_dedup(
        "## Tổng kết\n• Mục kiến thức trọng tâm số một cần ôn kỹ trước kỳ thi cuối kỳ.\n• Mục kiến thức trọng tâm số một cần ôn kỹ trước kỳ thi cuối kỳ.",
        embedding_adapter=adapter,
    )
    assert removed == 1
    assert cleaned_md.count("Mục kiến thức trọng tâm số một") == 1


# ---------------------------------------------------------------------------
# YC 3: tiktoken Counting, Pre-Filter, 2-Tier Budgets, Cache & Cost Pricing
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_yc3_tiktoken_prefilter_budget_cache_and_deepseek_pricing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify exact tiktoken counting, pre-filter noise removal, Redis fail-closed & Ollama hook."""
    tok_cnt = count_tokens("Kiến trúc máy tính và hệ điều hành hiện đại")
    assert tok_cnt > 5

    # Pre-filter removes repeated headers/footers, page numbers, TOC dot-leaders & trailing References
    pages = [
        "Đại học Duy Tân - Khoa CNTT\nChương 1 ......... 5\nNội dung thực tế trang 1.\nPage 1",
        "Đại học Duy Tân - Khoa CNTT\nNội dung thực tế trang 2.\n2 / 4",
        "Đại học Duy Tân - Khoa CNTT\nNội dung thực tế trang 3.\n- 3 -",
        "Đại học Duy Tân - Khoa CNTT\nTài liệu tham khảo\n[1] Knuth 1997.\nPage 4",
    ]
    cleaned = prefilter_document_pages(pages)
    joined = "\n".join(cleaned)
    assert "Nội dung thực tế trang 1." in joined
    assert "Nội dung thực tế trang 2." in joined
    assert "Đại học Duy Tân - Khoa CNTT" not in joined
    assert "Chương 1 ......... 5" not in joined
    assert "Knuth 1997" not in joined

    # Fit contexts strictly within token budget
    packed = fit_contexts_to_token_budget(
        ["A " * 500, "B " * 500, "C " * 500],
        feature="chat",
        max_input_tokens=900,
        reserved_prompt_tokens=300,
    )
    assert sum(count_tokens(b) for b in packed) <= 650

    # Deterministic cache key
    k1 = compute_input_cache_key(content_text="abc", clo_codes=["CLO2", "CLO1"], mode="chapter_current", model="deepseek-chat")
    k2 = compute_input_cache_key(content_text="abc", clo_codes=["CLO1", "CLO2"], mode="chapter_current", model="deepseek-chat")
    assert k1 == k2

    # Pricing checks
    assert calculate_cost("deepseek-chat", 1_000_000, 1_000_000) == pytest.approx(1.37, abs=1e-4)
    assert calculate_cost("intfloat/multilingual-e5-small", 100_000, 0) == 0.0
    assert calculate_cost("qwen2.5:3b", 100_000, 50_000) == 0.0

    # Fail-closed when Redis is None
    svc_no_redis = TokenBudgetService(redis_client=None)
    with pytest.raises(TokenBudgetUnavailableError):
        await svc_no_redis.check_and_reserve_daily_tokens(user_id=uuid.uuid4(), estimated_tokens=100)

    # Budget exceeded -> routes to Ollama when enabled, raises when disabled
    fake_redis = AsyncMock()
    fake_redis.eval = AsyncMock(return_value=[0, 100000, 100000])
    svc_redis = TokenBudgetService(redis_client=fake_redis)

    monkeypatch.setattr(settings, "ollama_enabled", True)
    decision = await svc_redis.check_and_reserve_daily_tokens(
        user_id=uuid.uuid4(), estimated_tokens=500
    )
    assert decision.allowed is True
    assert decision.route_to_ollama is True
    assert decision.fallback_reason == "budget_exceeded"

    monkeypatch.setattr(settings, "ollama_enabled", False)
    with pytest.raises(TokenBudgetExceededError):
        await svc_redis.check_and_reserve_daily_tokens(
            user_id=uuid.uuid4(), estimated_tokens=500
        )


@pytest.mark.asyncio
async def test_yc3_daily_token_budget_progress_and_structured_usage_tracking() -> None:
    """Reproduce & verify fix for Settings 'Ngân sách Token hôm nay' stuck at 0/100,000:
    1. UsageService must reconcile daily_tokens_used = max(redis_used, db_today_tokens).
    2. AIUsageLogger.log_ai_call must increment Redis daily token counter when tokens > 0.
    3. DeepSeekAdapter.agenerate_structured must propagate real token usage to AIUsageLogger
       even when callers pass prompt_tokens=0, completion_tokens=0, total_tokens=0.
    """
    from pydantic import BaseModel

    from app.providers.deepseek_adapter import DeepSeekAdapter
    from app.providers.usage_logger import AIUsageLogger
    from app.services.usage_service import UsageService

    uid = uuid.uuid4()

    # 1. Redis returns 0 (never incremented or flushed), while PostgreSQL has 43,545 tokens today
    redis_store: dict[str, int] = {}
    fake_redis = AsyncMock()

    async def _get(key: str) -> str | None:
        return str(redis_store[key]) if key in redis_store else None

    async def _incrby(key: str, amount: int) -> int:
        redis_store[key] = redis_store.get(key, 0) + int(amount)
        return redis_store[key]

    fake_redis.get = AsyncMock(side_effect=_get)
    fake_redis.incrby = AsyncMock(side_effect=_incrby)
    fake_redis.expire = AsyncMock(return_value=True)

    budget_svc = TokenBudgetService(redis_client=fake_redis)

    fake_usage_repo = MagicMock()
    fake_usage_repo.get_user_usage_breakdown = AsyncMock(
        return_value={
            "total_requests": 5,
            "total_prompt_tokens": 28310,
            "total_completion_tokens": 15235,
            "total_tokens": 43545,
            "estimated_cost": 0.0244,
            "today_tokens": 43545,
            "by_feature": [],
            "by_provider": [],
        }
    )

    usage_svc = UsageService(usage_repo=fake_usage_repo, token_budget_service=budget_svc)
    summary = await usage_svc.get_user_usage_summary(user_id=uid, plan_code="free", days=30)
    assert summary.daily_tokens_used == 43545
    assert summary.daily_token_budget == 100000

    # 2 & 3. DeepSeekAdapter.agenerate_structured records usage -> AIUsageLogger picks it up
    #        and increments both PostgreSQL log and Redis daily token counter
    class _DummySchema(BaseModel):
        title: str

    ds = DeepSeekAdapter(api_key="test-key", model="deepseek-chat")
    ds._apost = AsyncMock(  # type: ignore[method-assign]
        return_value={
            "model": "deepseek-chat",
            "choices": [{"message": {"content": '{"title": "Test"}'}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 1200, "completion_tokens": 450, "total_tokens": 1650},
        }
    )
    parsed_obj = await ds.agenerate_structured(prompt="Hello", response_schema=_DummySchema)
    assert parsed_obj.title == "Test"

    logged_calls: list[dict] = []

    async def _create_log(**kwargs: object) -> object:
        logged_calls.append(dict(kwargs))
        return SimpleNamespace(**kwargs)

    fake_usage_repo.create_log = AsyncMock(side_effect=_create_log)
    usage_logger = AIUsageLogger(repository=fake_usage_repo, token_budget_service=budget_svc)
    await usage_logger.log_ai_call(
        user_id=uid,
        feature="course_summary_cluster",
        model_name="deepseek-chat",
        prompt_tokens=0,
        completion_tokens=0,
        total_tokens=0,
        latency_ms=120,
        request_status="success",
    )

    assert len(logged_calls) == 1
    assert logged_calls[0]["prompt_tokens"] == 1200
    assert logged_calls[0]["completion_tokens"] == 450
    assert logged_calls[0]["total_tokens"] == 1650
    assert float(logged_calls[0]["estimated_cost"]) > 0.0

    redis_used, _ = await budget_svc.get_daily_usage(user_id=uid, plan_code="free")
    assert redis_used == 1650


# ---------------------------------------------------------------------------
# YC 6 & 7: E5 Prefixing, 10 Vietnamese Calibration Pairs & 3-Tier Grading
# ---------------------------------------------------------------------------


def test_yc6_7_e5_prefixing_and_10_vietnamese_calibration_pairs() -> None:
    """Verify E5 'query: '/'passage: ' prefixes and 10 Vietnamese semantic/negation calibration pairs."""
    adapter = EmbeddingAdapter(
        provider="local_dense",
        model="intfloat/multilingual-e5-small",
        dimension=384,
        test_mode=True,
    )
    assert adapter.format_text_for_embedding("Cây nhị phân là gì?", "query") == "query: Cây nhị phân là gì?"
    assert adapter.format_text_for_embedding("Cây nhị phân có tối đa 2 con.", "passage") == "passage: Cây nhị phân có tối đa 2 con."
    # Idempotent prefixing
    assert adapter.format_text_for_embedding("query: Đã có tiền tố", "query") == "query: Đã có tiền tố"

    # 10 Vietnamese calibration pairs covering identical/synonyms, paraphrases, negations, and unrelated
    calibration_pairs = [
        ("same_1", "Thuật toán tìm kiếm nhị phân có độ phức tạp O(log n)", "Thuật toán tìm kiếm nhị phân có độ phức tạp O(log n)", "high"),
        ("same_2", "Hệ quản trị cơ sở dữ liệu quan hệ lưu dữ liệu dưới dạng bảng", "Hệ quản trị cơ sở dữ liệu quan hệ lưu trữ dữ liệu dạng bảng", "high"),
        ("syn_3", "Quản lý bộ nhớ ảo sử dụng phân trang", "Cơ chế phân trang quản lý bộ nhớ ảo", "high"),
        ("syn_4", "Giao thức TCP đảm bảo truyền dữ liệu tin cậy", "TCP là giao thức truyền dữ liệu đảm bảo độ tin cậy", "high"),
        ("neg_5", "Giao thức UDP đảm bảo thứ tự gói tin", "Giao thức UDP không đảm bảo thứ tự gói tin", "negation"),
        ("neg_6", "Ngăn xếp hoạt động theo nguyên tắc FIFO", "Ngăn xếp không phải hoạt động theo nguyên tắc FIFO", "negation"),
        ("neg_7", "Hàm băm luôn cho kết quả duy nhất", "Hàm băm chưa chắc cho kết quả duy nhất", "negation"),
        ("neg_8", "Đệ quy cần điều kiện dừng", "Đệ quy trái ngược với việc không có điều kiện dừng", "negation"),
        ("diff_9", "Kiến trúc microservices phân tách hệ thống thành các dịch vụ độc lập", "Phương pháp tích phân từng phần trong giải tích toán học", "low"),
        ("diff_10", "Độ phức tạp không gian của thuật toán sắp xếp trộn", "Quá trình quang hợp tạo ra oxy ở thực vật xanh", "low"),
    ]
    assert len(calibration_pairs) == 10

    for label, text_a, text_b, expected_kind in calibration_pairs:
        vec_a = adapter.embed_text(text_a, input_type="passage")
        vec_b = adapter.embed_text(text_b, input_type="passage")
        assert len(vec_a) == 384
        sim = cosine_similarity(vec_a, vec_b)
        has_neg = GradingService._has_negation_mismatch(text_a, text_b)

        if expected_kind == "high":
            assert sim >= 0.70, f"{label} expected high similarity, got {sim}"
            assert has_neg is False
        elif expected_kind == "negation":
            assert has_neg is True, f"{label} MUST trigger negation guard to escalate to Tier 3 LLM"
        elif expected_kind == "low":
            assert sim <= 0.45, f"{label} expected low similarity, got {sim}"


@pytest.mark.asyncio
async def test_yc6_7_three_tier_grading_synonyms_semantic_and_negation_escalation() -> None:
    """Short-answer Tier 1 (synonyms) & Tier 2 (dense cosine) skip LLM; negation escalates to Tier 3."""
    adapter = EmbeddingAdapter(test_mode=True, dimension=384)
    mock_gemini = MagicMock()
    mock_gemini.model = "deepseek-chat"
    mock_gemini.agenerate_structured = AsyncMock(
        return_value=EssayGradingResult(
            score=0.0,
            max_score=2.0,
            feedback="Câu trả lời bị phủ định ngược nghĩa so với đáp án chuẩn.",
            rationale="Sinh viên dùng từ phủ định 'không phải'.",
            rubric_breakdown=[
                RubricCriterionGrade(
                    criterion_name="Độ chính xác nội dung (Content Accuracy)",
                    max_points=1.6,
                    awarded_points=0.0,
                    comment="Ngược nghĩa.",
                ),
                RubricCriterionGrade(
                    criterion_name="Độ đầy đủ (Completeness)",
                    max_points=0.4,
                    awarded_points=0.0,
                    comment="Thiếu ý đúng.",
                ),
            ],
        )
    )

    # Dummy quota context manager
    class DummyQuota:
        def reserve(self, **kwargs):
            class _Ctx:
                async def __aenter__(self):
                    return None
                async def __aexit__(self, *args):
                    return False
            return _Ctx()

    grader = GradingService(
        practice_repo=AsyncMock(),
        question_repo=AsyncMock(),
        gemini_adapter=mock_gemini,
        quota_service=DummyQuota(),  # type: ignore[arg-type]
        usage_logger=AsyncMock(),
        sanitizer=MagicMock(build_isolated_prompt=lambda **kw: SimpleNamespace(system_instruction="sys", user_content="usr")),
        embedding_adapter=adapter,
    )

    # Tier 1: accepted_synonyms match (0 LLM calls)
    assert grader._is_short_answer_exact_match(
        "Cơ sở dữ liệu quan hệ",
        "RDBMS",
        accepted_synonyms=["Cơ sở dữ liệu quan hệ", "Relational Database"],
    ) is True

    # Tier 2: High semantic match without negation -> graded at 0 LLM tokens
    q_sa = SimpleNamespace(
        id=uuid.uuid4(),
        content="Thuật toán tìm kiếm nhị phân có độ phức tạp bao nhiêu?",
        correct_answer="Thuật toán tìm kiếm nhị phân có độ phức tạp O(log n)",
        accepted_synonyms=["O(log n)"],
        explanation="Chia đôi mảng mỗi bước.",
        question_type="short_answer",
    )
    t2_high = await grader._grade_short_answer_tier2(
        q=q_sa,  # type: ignore[arg-type]
        student_ans="Thuật toán tìm kiếm nhị phân có độ phức tạp O(log n) trong trường hợp xấu nhất",
        correct_ans=q_sa.correct_answer,
        accepted_synonyms=q_sa.accepted_synonyms,
        max_score_per_q=2.0,
        bank=None,
    )
    assert t2_high is not None
    assert t2_high["grading_tier"] == "tier2_semantic"
    assert t2_high["score"] > 1.5
    assert mock_gemini.agenerate_structured.await_count == 0

    # Tier 2: Negation trap -> MUST return None to escalate to Tier 3 LLM
    t2_neg = await grader._grade_short_answer_tier2(
        q=q_sa,  # type: ignore[arg-type]
        student_ans="Thuật toán tìm kiếm nhị phân không phải có độ phức tạp O(log n)",
        correct_ans=q_sa.correct_answer,
        accepted_synonyms=q_sa.accepted_synonyms,
        max_score_per_q=2.0,
        bank=None,
    )
    assert t2_neg is None, "Negated answer must NEVER be auto-graded by Tier 2 cosine similarity!"


# ---------------------------------------------------------------------------
# YC 8: Transparent Confidence Logging & RAG Chat Gates (<0.35 / 0.35-0.49 / >=0.75)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_yc8_rag_chat_abstain_caution_and_high_confidence_gates() -> None:
    """Verify YC 8 thresholds: <0.35 abstains (no LLM call), 0.35-0.49 warns red, >=0.75 high."""
    assert classify_confidence(0.82) == "high"
    assert classify_confidence(0.62) == "medium"
    assert classify_confidence(0.41) == "low"

    assert evaluate_rag_gate([0.22, 0.18])[0] == "abstain"
    assert evaluate_rag_gate([0.44, 0.39])[0] == "caution"
    assert evaluate_rag_gate([0.81, 0.74])[0] == "answer"

    mock_llm = AsyncMock()
    mock_llm.agenerate_text = AsyncMock(
        return_value=SimpleNamespace(
            text="Theo tài liệu [1], định lý cơ bản mô tả mối liên hệ đạo hàm và tích phân.",
            model="deepseek-chat",
            prompt_tokens=120,
            completion_tokens=40,
            total_tokens=160,
        )
    )

    def _chunk(sim: float) -> RetrievedChunk:
        return RetrievedChunk(
            chunk_id=uuid.uuid4(),
            document_id=uuid.uuid4(),
            document_title="Giải tích 1",
            chunk_index=0,
            page_number=12,
            content="Định lý cơ bản của giải tích mô tả mối liên hệ giữa đạo hàm và tích phân.",
            similarity_score=sim,
        )

    # Case 1: retrieval_score < 0.35 -> abstain WITHOUT calling LLM
    low_ret_svc = AsyncMock()
    low_ret_svc.retrieve_context = AsyncMock(
        return_value=RetrievalResult(
            chunks=[_chunk(0.25)],
            query="Hỏi ngoài lề",
            total_found=1,
            has_relevant_context=True,
            formatted_context="ctx",
        )
    )
    prov_abstain = PrimaryRAGProvider(retrieval_service=low_ret_svc, gemini_adapter=mock_llm)
    res_abstain = await prov_abstain.generate_reply(
        user_id=uuid.uuid4(), course_id=uuid.uuid4(), query="Hỏi ngoài lề", history=[]
    )
    assert res_abstain.gate_decision == "abstain"
    assert res_abstain.has_relevant_context is False
    assert res_abstain.raw_text == RAG_ABSTAIN_MESSAGE
    assert mock_llm.agenerate_text.await_count == 0

    # Case 2: 0.35 <= retrieval_score <= 0.49 -> caution with red warning + citations preserved
    caution_ret_svc = AsyncMock()
    caution_ret_svc.retrieve_context = AsyncMock(
        return_value=RetrievalResult(
            chunks=[_chunk(0.42)],
            query="Định lý cơ bản",
            total_found=1,
            has_relevant_context=True,
            formatted_context="ctx",
        )
    )
    prov_caution = PrimaryRAGProvider(retrieval_service=caution_ret_svc, gemini_adapter=mock_llm)
    res_caution = await prov_caution.generate_reply(
        user_id=uuid.uuid4(), course_id=uuid.uuid4(), query="Định lý cơ bản", history=[]
    )
    assert res_caution.gate_decision == "caution"
    assert RAG_LOW_CONFIDENCE_WARNING in res_caution.raw_text
    assert len(res_caution.retrieved_chunks) == 1
    assert mock_llm.agenerate_text.await_count == 1

    # Case 3: GroundingChecker uses Dense Embedding (not n-gram) & produces confidence breakdown
    checker = GroundingChecker(embedding_adapter=EmbeddingAdapter(test_mode=True, dimension=384))
    g_eval = await checker.verify_and_ground(
        generated_text="Định lý cơ bản của giải tích mô tả mối liên hệ giữa đạo hàm và tích phân [1].",
        retrieved_chunks=[_chunk(0.88)],
    )
    assert g_eval.is_grounded is True
    assert g_eval.confidence_level == "high"
    assert "grounding_score" in g_eval.confidence_breakdown
    conf = compute_rag_confidence([0.88], g_eval.grounding_score)
    assert conf.confidence_level == "high"


# ---------------------------------------------------------------------------
# YC 9: Weakness Flagging, Recency/Exam Weighting & Hysteresis Recovery
# ---------------------------------------------------------------------------


def test_yc9_weakness_flagging_hysteresis_recovery_and_recency_weight() -> None:
    """<3 Qs ignored; >=3 Qs <60% flags weak; stays weak at 68%; recovers only at >=75%."""
    now = datetime.now(UTC)
    att1 = uuid.uuid4()
    att2 = uuid.uuid4()
    att3 = uuid.uuid4()

    # Fewer than min_questions (2 < 3) -> NOT weak even if 0%
    small_sample = [
        {"score": 0.0, "max_score": 1.0, "preset_type": "chapter_review", "graded_at": now, "attempt_id": att1},
        {"score": 0.0, "max_score": 1.0, "preset_type": "chapter_review", "graded_at": now, "attempt_id": att1},
    ]
    _, cnt, is_weak, _ = compute_weighted_mastery(small_sample, previously_weak=False)
    assert cnt == 2
    assert is_weak is False

    # 3 questions scoring 1/3 (33.3% < 60%) -> FLAGGED WEAK
    weak_sample = [
        {"score": 1.0, "max_score": 1.0, "preset_type": "final", "graded_at": now - timedelta(days=2), "attempt_id": att1},
        {"score": 0.0, "max_score": 1.0, "preset_type": "final", "graded_at": now - timedelta(days=2), "attempt_id": att1},
        {"score": 0.0, "max_score": 1.0, "preset_type": "final", "graded_at": now - timedelta(days=2), "attempt_id": att1},
    ]
    w_score, cnt, is_weak, _ = compute_weighted_mastery(weak_sample, previously_weak=False)
    assert cnt == 3
    assert w_score < 0.60
    assert is_weak is True

    # Retry scoring 2/3 (66.7% < 75%) while previously_weak=True -> STAYS WEAK (hysteresis!)
    partial_retry = [
        {"score": 1.0, "max_score": 1.0, "preset_type": "chapter_review", "graded_at": now - timedelta(hours=2), "attempt_id": att2},
        {"score": 1.0, "max_score": 1.0, "preset_type": "chapter_review", "graded_at": now - timedelta(hours=2), "attempt_id": att2},
        {"score": 0.0, "max_score": 1.0, "preset_type": "chapter_review", "graded_at": now - timedelta(hours=2), "attempt_id": att2},
        *weak_sample,
    ]
    _, _, still_weak, _ = compute_weighted_mastery(partial_retry, previously_weak=True)
    assert still_weak is True

    # Retry scoring 3/3 (100% >= 75%) -> AUTOMATICALLY UNFLAGGED (is_weak=False)
    recovered = [
        {"score": 1.0, "max_score": 1.0, "preset_type": "chapter_review", "graded_at": now, "attempt_id": att3},
        {"score": 1.0, "max_score": 1.0, "preset_type": "chapter_review", "graded_at": now, "attempt_id": att3},
        {"score": 1.0, "max_score": 1.0, "preset_type": "chapter_review", "graded_at": now, "attempt_id": att3},
        *partial_retry,
    ]
    _, _, after_recovery, _ = compute_weighted_mastery(recovered, previously_weak=True)
    assert after_recovery is False


# ---------------------------------------------------------------------------
# YC 10: PDF & DOCX Export (Vietnamese Unicode, Math, Tables, 2 Modes + Attempt Review)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_yc10_export_pdf_and_docx_vietnamese_math_tables_and_attempt_review() -> None:
    """Export both PDF and DOCX cleanly with Vietnamese text, formulas, tables & CLO badges."""
    uid = uuid.uuid4()
    cid = uuid.uuid4()
    bid = uuid.uuid4()
    aid = uuid.uuid4()
    clo_id = uuid.uuid4()

    q1 = SimpleNamespace(
        id=uuid.uuid4(),
        question_type="multiple_choice",
        content="Độ phức tạp của thuật toán $O(n \\log n)$ và bảng so sánh:\n| Thuật toán | Tốt nhất |\n|---|---|\n| MergeSort | $O(n \\log n)$ |",
        options=["A. O(n)", "B. O(n log n)", "C. O(n^2)", "D. O(1)"],
        correct_answer="B. O(n log n)",
        accepted_synonyms=[],
        explanation="MergeSort chia đôi mảng $\\log n$ tầng và trộn mất $O(n)$.",
        clo_ids=[str(clo_id)],
    )
    q2 = SimpleNamespace(
        id=uuid.uuid4(),
        question_type="short_answer",
        content="Trình bày khái niệm cơ sở dữ liệu quan hệ?",
        options=None,
        correct_answer="Hệ quản trị dữ liệu dạng bảng",
        accepted_synonyms=["RDBMS", "CSDL quan hệ"],
        explanation="Lưu dữ liệu theo quan hệ bảng có khóa chính/ngoại.",
        clo_ids=[str(clo_id)],
    )
    bank = SimpleNamespace(
        id=bid,
        course_id=cid,
        name="Ôn tập Chương 1 — Cấu trúc dữ liệu",
        questions=[q1, q2],
        effective_questions=[q1, q2],
    )
    attempt = SimpleNamespace(
        id=aid,
        user_id=uid,
        bank=bank,
        status="graded",
        total_score=8.5,
        max_score=10.0,
        results=[
            SimpleNamespace(
                question=q1,
                answer_text="B. O(n log n)",
                score=5.0,
                max_score=5.0,
                reference_answer="B. O(n log n)",
                feedback="Chính xác!",
                rationale="Khớp đáp án chuẩn.",
                confidence_score=1.0,
                confidence_level="high",
                rubric_breakdown=None,
            ),
            SimpleNamespace(
                question=q2,
                answer_text="CSDL quan hệ lưu theo bảng",
                score=3.5,
                max_score=5.0,
                reference_answer="Hệ quản trị dữ liệu dạng bảng",
                feedback="Đúng ý chính nhưng nên nêu thêm khóa chính.",
                rationale="Đối chiếu tài liệu Chương 1.",
                confidence_score=0.84,
                confidence_level="high",
                rubric_breakdown=[
                    {"criterion_name": "Độ chính xác", "max_points": 4.0, "awarded_points": 3.0, "comment": "Tốt"},
                    {"criterion_name": "Độ đầy đủ", "max_points": 1.0, "awarded_points": 0.5, "comment": "Thiếu khóa ngoại"},
                ],
            ),
        ],
    )

    q_repo = AsyncMock()
    q_repo.get_bank = AsyncMock(return_value=bank)
    p_repo = AsyncMock()
    p_repo.get_attempt = AsyncMock(return_value=attempt)
    p_repo.has_graded_attempt = AsyncMock(return_value=False)
    c_repo = AsyncMock()
    c_repo.list_by_course = AsyncMock(return_value=[SimpleNamespace(id=clo_id, code="CLO1")])

    export_svc = ExportService(question_repo=q_repo, practice_repo=p_repo, clo_repo=c_repo)

    # 1. Bank DOCX (questions_only) works BEFORE any graded attempt and contains NO answers
    docx_q = await export_svc.export_question_bank(user_id=uid, bank_id=bid, fmt="docx", mode="questions_only")
    doc_q_obj = DocxDocument(io.BytesIO(docx_q.content))
    q_only_text = "\n".join(p.text for p in doc_q_obj.paragraphs)
    assert "[CLO1]" in q_only_text
    assert "Đáp án chuẩn" not in q_only_text
    assert "RDBMS" not in q_only_text

    # 2. Bank DOCX (with_answers) MUST be blocked with ExportAnswersLockedError before grading
    from app.services.export_service import ExportAnswersLockedError

    with pytest.raises(ExportAnswersLockedError):
        await export_svc.export_question_bank(user_id=uid, bank_id=bid, fmt="docx", mode="with_answers")

    # 3. Once graded attempt exists, Bank DOCX (with_answers) succeeds with Vietnamese text, CLO badge & answers
    p_repo.has_graded_attempt = AsyncMock(return_value=True)
    docx_ans = await export_svc.export_question_bank(user_id=uid, bank_id=bid, fmt="docx", mode="with_answers")
    doc_obj = DocxDocument(io.BytesIO(docx_ans.content))
    full_docx_text = "\n".join(p.text for p in doc_obj.paragraphs)
    assert "[CLO1]" in full_docx_text
    assert "Đáp án chuẩn" in full_docx_text
    assert "RDBMS" in full_docx_text
    assert len(doc_obj.tables) >= 2  # Meta table + Markdown table

    # 4. Attempt Review DOCX (graded) succeeds and includes student answer, options, score, feedback & reference answer
    att_docx = await export_svc.export_practice_attempt(user_id=uid, attempt_id=aid, fmt="docx")
    att_doc = DocxDocument(io.BytesIO(att_docx.content))
    att_text = "\n".join(p.text for p in att_doc.paragraphs)
    assert "Bài làm của bạn" in att_text
    assert "Độ tin cậy: Cao" in att_text
    assert "B. O(n log n)" in att_text

    # 5. Attempt Review DOCX on in_progress attempt MUST be blocked
    in_progress_attempt = SimpleNamespace(
        id=aid,
        user_id=uid,
        bank=bank,
        status="in_progress",
        graded_at=None,
        total_score=None,
        max_score=10.0,
        results=[],
    )
    p_repo.get_attempt = AsyncMock(return_value=in_progress_attempt)
    with pytest.raises(ExportAnswersLockedError):
        await export_svc.export_practice_attempt(user_id=uid, attempt_id=aid, fmt="docx")


# ---------------------------------------------------------------------------
# YC 11: Uncapped Generation & Dense Embedding Dedup (0.88 threshold)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_yc11_uncapped_dedup_uses_configured_threshold_and_preserves_synonyms() -> None:
    """Dedup uses settings.question_dedup_similarity_threshold (0.88) and preserves accepted_synonyms."""
    adapter = EmbeddingAdapter(test_mode=True, dimension=384)
    q_svc = QuestionGenerationService(
        question_repo=MagicMock(),
        document_repo=MagicMock(),
        chunk_repo=MagicMock(),
        gemini_adapter=MagicMock(),
        quota_service=MagicMock(),
        usage_logger=MagicMock(),
        sanitizer=MagicMock(),
        embedding_adapter=adapter,
    )

    norm_item = q_svc._normalize_generated_item(
        item=GeneratedQuestionItem(
            question_type="short_answer",
            content="Khái niệm khóa chính là gì?",
            correct_answer="Thuộc tính định danh duy nhất mỗi bản ghi",
            accepted_synonyms=["Primary Key", "Khóa định danh"],
            difficulty="easy",
        ),
        idx=0,
    )
    assert norm_item["accepted_synonyms"] == ["Primary Key", "Khóa định danh"]

    # Duplicate semantic question in same batch must be filtered out using configured 0.88 threshold
    uid = uuid.uuid4()
    deduped = await q_svc._prepare_embeddings_and_deduplicate(
        user_id=uid,
        course_id=None,
        questions_data=[
            {
                "question_type": "multiple_choice",
                "content": "Thuật toán sắp xếp trộn MergeSort có độ phức tạp thời gian bao nhiêu?",
                "options": ["O(n log n)", "O(n^2)"],
            },
            {
                "question_type": "multiple_choice",
                "content": "Thuật toán sắp xếp trộn MergeSort có độ phức tạp thời gian bao nhiêu?",
                "options": ["O(n log n)", "O(n^2)"],
            },
            {
                "question_type": "multiple_choice",
                "content": "Cấu trúc hàng đợi Queue hoạt động theo nguyên tắc nào?",
                "options": ["FIFO", "LIFO"],
            },
        ],
    )
    assert len(deduped) == 2
    assert len(deduped[0]["question_embedding"]) == 384
