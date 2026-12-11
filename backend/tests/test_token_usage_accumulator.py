"""TDD reproduction tests for Mục 1: Mutable LLMUsageAccumulator & quota reconciliation."""

from __future__ import annotations

import asyncio
import inspect
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

import app.core.ai_types as ai_types
from app.core.errors import GeminiTimeoutError
from app.providers.usage_logger import (
    AIUsageLogger,
    _RedisDailyTokenCounter,
    calculate_cost,
    consume_last_llm_usage,
    record_last_llm_usage,
)
from app.services.batch_summary_service import BatchSummaryService
from app.services.course_summary_service import (
    ChapterItem,
    CourseSummaryService,
    GeneratedCourseSummary,
)
from app.services.question_generation_service import (
    GeneratedQuestionItem,
    GeneratedQuestionSet,
    QuestionGenerationService,
)
from app.services.sanitizer import get_prompt_sanitizer
from app.services.token_budget_service import TokenBudgetService
from app.services.usage_service import AIUsageRecorder


class _FakeUsageRepo:
    def __init__(self) -> None:
        self.rows: list[dict] = []

    async def create_log(self, **kwargs):
        assert kwargs["total_tokens"] == kwargs["prompt_tokens"] + kwargs["completion_tokens"]
        self.rows.append(kwargs)
        return SimpleNamespace(**kwargs)


class _FakeRedis:
    def __init__(self) -> None:
        self.store: dict[str, int] = {}

    async def eval(self, _script: str, _numkeys: int, key: str, amount_s: str, budget_s: str, _ttl_s: str):
        amount = int(amount_s)
        budget = int(budget_s)
        current = self.store.get(key, 0)
        if current + amount > budget:
            return [0, current, budget]
        updated = current + amount
        self.store[key] = updated
        return [1, updated, budget]

    async def incrby(self, key: str, delta: int) -> int:
        updated = self.store.get(key, 0) + int(delta)
        self.store[key] = updated
        return updated

    async def set(self, key: str, value: int, ex: int | None = None) -> None:
        _ = ex
        self.store[key] = int(value)

    async def expire(self, _key: str, _ttl: int) -> None:
        return None

    async def get(self, key: str):
        val = self.store.get(key)
        return str(val) if val is not None else None


def _make_quota_service() -> MagicMock:
    qs = MagicMock()

    @asynccontextmanager
    async def _reserve(**_kwargs):
        yield

    qs.reserve = _reserve
    return qs


@pytest.mark.asyncio
async def test_accumulator_supports_asyncio_gather_without_dropping_tokens() -> None:
    """Multiple concurrent child tasks under asyncio.gather write into ONE mutable accumulator."""
    scope_fn = getattr(ai_types, "start_llm_usage_scope", None)
    assert callable(scope_fn), "start_llm_usage_scope must exist in app.core.ai_types"

    with scope_fn():
        async def _worker(p: int, c: int) -> None:
            await asyncio.sleep(0)
            record_last_llm_usage(
                prompt_tokens=p,
                completion_tokens=c,
                total_tokens=p + c,
                model_name="deepseek-chat",
                provider_used="deepseek",
            )

        await asyncio.gather(_worker(100, 20), _worker(200, 30), _worker(300, 50))
        captured = consume_last_llm_usage()
        assert captured is not None
        assert getattr(captured, "call_count", None) == 3
        assert captured.prompt_tokens == 600
        assert captured.completion_tokens == 100
        assert captured.total_tokens == 700
        assert consume_last_llm_usage() is None


@pytest.mark.asyncio
async def test_retry_and_failover_accumulation_and_billable_quota_reconciliation() -> None:
    """Retry + failover accumulate all calls; Ollama fallback is logged but excluded from billable quota."""
    scope_fn = getattr(ai_types, "start_llm_usage_scope", None)
    assert callable(scope_fn), "start_llm_usage_scope must exist in app.core.ai_types"

    # Case A: Cloud DeepSeek -> Cloud Gemini fallback (both billable)
    redis_a = _FakeRedis()
    budget_a = TokenBudgetService(redis_client=redis_a)  # type: ignore[arg-type]
    repo_a = _FakeUsageRepo()
    logger_a = AIUsageLogger(repository=repo_a, token_budget_service=budget_a)
    uid_a = uuid.uuid4()

    with scope_fn():
        await budget_a.check_and_reserve_daily_tokens(user_id=uid_a, estimated_tokens=5000)
        record_last_llm_usage(
            prompt_tokens=1000,
            completion_tokens=200,
            total_tokens=1200,
            model_name="deepseek-chat",
            provider_used="deepseek",
        )
        record_last_llm_usage(
            prompt_tokens=1100,
            completion_tokens=300,
            total_tokens=1400,
            model_name="gemini-2.5-flash",
            provider_used="google",
            fallback_reason="timeout",
        )
        await logger_a.log_ai_call(user_id=uid_a, feature="chat", model_name="deepseek-chat")

    row_a = repo_a.rows[0]
    assert row_a["prompt_tokens"] == 2100
    assert row_a["completion_tokens"] == 500
    assert row_a["total_tokens"] == 2600
    expected_cost_a = round(
        calculate_cost("deepseek-chat", 1000, 200, provider="deepseek")
        + calculate_cost("gemini-2.5-flash", 1100, 300, provider="google"),
        6,
    )
    assert float(row_a["estimated_cost"]) == pytest.approx(expected_cost_a, rel=1e-6)
    used_a, _ = await budget_a.get_daily_usage(uid_a)
    assert used_a == 2600

    # Case B: Cloud DeepSeek (1200 tok) -> Local Ollama (600 tok, free)
    redis_b = _FakeRedis()
    budget_b = TokenBudgetService(redis_client=redis_b)  # type: ignore[arg-type]
    repo_b = _FakeUsageRepo()
    logger_b = AIUsageLogger(repository=repo_b, token_budget_service=budget_b)
    uid_b = uuid.uuid4()

    with scope_fn():
        await budget_b.check_and_reserve_daily_tokens(user_id=uid_b, estimated_tokens=5000)
        record_last_llm_usage(
            prompt_tokens=1000,
            completion_tokens=200,
            total_tokens=1200,
            model_name="deepseek-chat",
            provider_used="deepseek",
        )
        record_last_llm_usage(
            prompt_tokens=500,
            completion_tokens=100,
            total_tokens=600,
            model_name="qwen2.5:3b",
            provider_used="ollama",
            fallback_reason="timeout",
        )
        await logger_b.log_ai_call(user_id=uid_b, feature="chat", model_name="deepseek-chat")

    row_b = repo_b.rows[0]
    assert row_b["total_tokens"] == 1800
    expected_cost_b = round(calculate_cost("deepseek-chat", 1000, 200, provider="deepseek"), 6)
    assert float(row_b["estimated_cost"]) == pytest.approx(expected_cost_b, rel=1e-6)
    used_b, _ = await budget_b.get_daily_usage(uid_b)
    assert used_b == 1200


@pytest.mark.asyncio
async def test_course_summary_grounding_retry_logs_all_steps_and_deducts_quota(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """course_summary with 2 LLM calls (initial + grounding retry) logs 3200 tokens and deducts 3200."""
    scope_fn = getattr(ai_types, "start_llm_usage_scope", None)
    assert callable(scope_fn), "start_llm_usage_scope must exist in app.core.ai_types"

    uid = uuid.uuid4()
    cid = uuid.uuid4()
    doc_id = uuid.uuid4()
    now = datetime.now(UTC)

    fake_redis = _FakeRedis()
    budget_svc = TokenBudgetService(redis_client=fake_redis)  # type: ignore[arg-type]
    usage_repo = _FakeUsageRepo()
    recorder = AIUsageRecorder(repository=usage_repo, token_budget_service=budget_svc)

    course_repo = MagicMock()
    course_repo.get_by_id = AsyncMock(
        return_value=SimpleNamespace(id=cid, name="CS101", syllabus_clos=[], has_syllabus=False)
    )
    document_repo = MagicMock()
    document_repo.list_documents = AsyncMock(
        return_value=(
            [SimpleNamespace(id=doc_id, title="Lecture 1", original_file_name="lec1.pdf", created_at=now)],
            1,
        )
    )
    chunk_repo = MagicMock()
    chunk_repo.get_text_chunks_by_document = AsyncMock(
        return_value=[SimpleNamespace(content="Binary search runs in O(log n) time.", chunk_index=0)]
    )
    summary_repo = MagicMock()
    summary_repo.get_by_course_id = AsyncMock(return_value=None)
    summary_repo.upsert_summary = AsyncMock(
        return_value=SimpleNamespace(
            id=uuid.uuid4(),
            course_id=cid,
            user_id=uid,
            overview="Overview",
            chapters=[{"chapter_index": 1, "title": "Ch1", "description": "Desc", "key_topics": []}],
            key_concepts=[],
            status="completed",
            model_name="deepseek-chat",
            source_document_ids=[str(doc_id)],
            created_at=now,
            updated_at=now,
            is_edited=False,
            clo_ids=[],
            summary_scope_mode="document_outline",
        )
    )

    call_idx = 0

    async def _gen_structured(**_kwargs):
        nonlocal call_idx
        call_idx += 1
        if call_idx == 1:
            record_last_llm_usage(
                prompt_tokens=1100,
                completion_tokens=400,
                total_tokens=1500,
                model_name="deepseek-chat",
                provider_used="deepseek",
            )
            return GeneratedCourseSummary(
                overview="Draft 1",
                chapters=[ChapterItem(chapter_index=1, title="Ch1", description="Draft desc", key_topics=[])],
                key_concepts=[],
            )
        record_last_llm_usage(
            prompt_tokens=1300,
            completion_tokens=400,
            total_tokens=1700,
            model_name="deepseek-chat",
            provider_used="deepseek",
        )
        return GeneratedCourseSummary(
            overview="Binary search runs in O(log n) time.",
            chapters=[ChapterItem(chapter_index=1, title="Ch1", description="Binary search", key_topics=[])],
            key_concepts=[],
        )

    adapter = MagicMock()
    adapter.model = "deepseek-chat"
    adapter.agenerate_structured = AsyncMock(side_effect=_gen_structured)

    emb = MagicMock()
    eval_calls = 0

    async def _fake_eval(**_kwargs):
        nonlocal eval_calls
        eval_calls += 1
        if eval_calls == 1:
            return SimpleNamespace(is_grounded=False, grounding_score=0.35, unsupported_claims=["c1"])
        return SimpleNamespace(is_grounded=True, grounding_score=0.92, unsupported_claims=[])

    monkeypatch.setattr("app.services.grounded_generation.evaluate_summary_grounding", _fake_eval)

    svc = CourseSummaryService(
        course_repo=course_repo,
        document_repo=document_repo,
        chunk_repo=chunk_repo,
        summary_repo=summary_repo,
        gemini_adapter=adapter,
        embedding_adapter=emb,
        usage_logger=recorder,
        quota_service=_make_quota_service(),
        sanitizer=get_prompt_sanitizer(),
        token_budget_service=budget_svc,
        redis_client=None,
    )

    with scope_fn():
        await svc.generate_or_update_summary(
            user_id=uid,
            course_id=cid,
            summary_scope_mode="document_outline",
        )

    assert call_idx == 2
    assert len(usage_repo.rows) == 1
    row = usage_repo.rows[0]
    assert row["feature"] == "course_summary"
    assert row["total_tokens"] == 3200
    assert row["prompt_tokens"] == 2400
    assert row["completion_tokens"] == 800
    used, _ = await budget_svc.get_daily_usage(uid)
    assert used == 3200


@pytest.mark.asyncio
async def test_question_generation_course_accumulates_regen_and_worker_wires_budget_service() -> None:
    """question_generation_course sums main + deficit regen tokens and reconciles quota; worker passes budget svc."""
    scope_fn = getattr(ai_types, "start_llm_usage_scope", None)
    assert callable(scope_fn), "start_llm_usage_scope must exist in app.core.ai_types"

    # 1. Verify worker question_tasks passes token_budget_service into QuestionGenerationService
    worker_src = (
        Path(__file__).resolve().parents[1] / "app" / "worker" / "tasks" / "question_tasks.py"
    ).read_text(encoding="utf-8")
    assert worker_src.count("QuestionGenerationService(") == worker_src.count(
        "token_budget_service=token_budget_service,"
    ) or worker_src.count("token_budget_service=token_budget_service") >= 4

    uid = uuid.uuid4()
    cid = uuid.uuid4()
    doc_id = uuid.uuid4()
    bank_id = uuid.uuid4()

    fake_redis = _FakeRedis()
    budget_svc = TokenBudgetService(redis_client=fake_redis)  # type: ignore[arg-type]
    usage_repo = _FakeUsageRepo()
    logger_svc = AIUsageLogger(repository=usage_repo, token_budget_service=budget_svc)

    course_repo = MagicMock()
    course_repo.get_by_id = AsyncMock(
        return_value=SimpleNamespace(id=cid, name="CS101", syllabus_clos=[], has_syllabus=False)
    )
    doc_repo = MagicMock()
    doc_repo.list_documents = AsyncMock(
        return_value=([SimpleNamespace(id=doc_id, title="Doc 1", original_file_name="doc1.pdf")], 1)
    )
    chunk_repo = MagicMock()
    chunk_repo.get_text_chunks_by_document = AsyncMock(
        return_value=[SimpleNamespace(id=uuid.uuid4(), content="OSI model has 7 layers.", chunk_index=0, page_number=1)]
    )

    question_repo = MagicMock()
    question_repo.list_banks = AsyncMock(return_value=([], 0))
    created_bank = SimpleNamespace(
        id=bank_id,
        user_id=uid,
        name="Chương 1",
        description="desc",
        course_id=cid,
        document_id=None,
        bank_type="chapter",
        preset_type="chapter_review",
        chapter_index=1,
        chapter_name="Ch1",
        source_type="chapter",
        quiz_set_id=None,
        question_count=12,
        status="ACTIVE",
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
        questions=[],
    )
    question_repo.create_bank = AsyncMock(return_value=created_bank)
    question_repo.add_questions = AsyncMock(return_value=[])
    question_repo.get_bank = AsyncMock(return_value=created_bank)
    question_repo.sample_questions_by_type = AsyncMock(return_value=[])

    llm_calls = 0

    async def _gen_q(**_kwargs):
        nonlocal llm_calls
        llm_calls += 1
        if llm_calls == 1:
            record_last_llm_usage(
                prompt_tokens=1600,
                completion_tokens=400,
                total_tokens=2000,
                model_name="deepseek-chat",
                provider_used="deepseek",
            )
            # Return fewer items (9 instead of 10 MC + 2 SA) so deficit regeneration runs!
            items = [
                GeneratedQuestionItem(
                    question_type="multiple_choice",
                    content=f"Câu hỏi trắc nghiệm số {i}?",
                    options=["A", "B", "C", "D"],
                    correct_answer="A",
                    explanation="Vì A đúng.",
                    difficulty="medium",
                    taxonomy_level="comprehension",
                )
                for i in range(9)
            ] + [
                GeneratedQuestionItem(
                    question_type="short_answer",
                    content=f"Câu hỏi ngắn số {i}?",
                    correct_answer="7 tầng",
                    accepted_synonyms=["7 layer", "bảy tầng"],
                    difficulty="medium",
                    taxonomy_level="comprehension",
                )
                for i in range(2)
            ]
            return GeneratedQuestionSet(bank_name="Bank 1", description="Desc", questions=items)

        record_last_llm_usage(
            prompt_tokens=700,
            completion_tokens=200,
            total_tokens=900,
            model_name="deepseek-chat",
            provider_used="deepseek",
        )
        return GeneratedQuestionSet(
            bank_name="Regen",
            description="Regen",
            questions=[
                GeneratedQuestionItem(
                    question_type="multiple_choice",
                    content="Câu hỏi bổ sung hoàn toàn khác biệt về tầng vật lý OSI?",
                    options=["A", "B", "C", "D"],
                    correct_answer="B",
                    explanation="Vì B đúng.",
                    difficulty="medium",
                    taxonomy_level="application",
                )
            ],
        )

    adapter = MagicMock()
    adapter.model = "deepseek-chat"
    adapter.agenerate_structured = AsyncMock(side_effect=_gen_q)

    svc = QuestionGenerationService(
        question_repo=question_repo,
        document_repo=doc_repo,
        chunk_repo=chunk_repo,
        course_repo=course_repo,
        gemini_adapter=adapter,
        usage_logger=logger_svc,
        quota_service=_make_quota_service(),
        sanitizer=get_prompt_sanitizer(),
        token_budget_service=budget_svc,
    )

    with scope_fn():
        await svc.generate_questions_for_course(
            user_id=uid,
            course_id=cid,
            preset="chapter_review",
            plan_code="free",
        )

    assert llm_calls >= 2
    assert len(usage_repo.rows) == 1
    row = usage_repo.rows[0]
    assert row["feature"] == "question_generation_course"
    assert row["total_tokens"] == 2900
    assert row["prompt_tokens"] == 2300
    assert row["completion_tokens"] == 600
    used, _ = await budget_svc.get_daily_usage(uid)
    assert used == 2900


@pytest.mark.asyncio
async def test_question_generation_course_refunds_reserved_tokens_on_db_fallback() -> None:
    """When agenerate_structured fails and falls back to DB bank, pre-reserved quota must be refunded."""
    scope_fn = getattr(ai_types, "start_llm_usage_scope", None)
    assert callable(scope_fn), "start_llm_usage_scope must exist in app.core.ai_types"

    uid = uuid.uuid4()
    cid = uuid.uuid4()
    doc_id = uuid.uuid4()
    fake_redis = _FakeRedis()
    budget_svc = TokenBudgetService(redis_client=fake_redis)  # type: ignore[arg-type]

    course_repo = MagicMock()
    course_repo.get_by_id = AsyncMock(
        return_value=SimpleNamespace(id=cid, name="CS101", syllabus_clos=[], has_syllabus=False)
    )
    doc_repo = MagicMock()
    doc_repo.list_documents = AsyncMock(
        return_value=([SimpleNamespace(id=doc_id, title="Doc 1", original_file_name="doc1.pdf")], 1)
    )
    chunk_repo = MagicMock()
    chunk_repo.get_text_chunks_by_document = AsyncMock(
        return_value=[SimpleNamespace(id=uuid.uuid4(), content="Content block.", chunk_index=0, page_number=1)]
    )
    question_repo = MagicMock()
    adapter = MagicMock()
    adapter.model = "deepseek-chat"
    adapter.agenerate_structured = AsyncMock(side_effect=GeminiTimeoutError("timeout"))

    svc = QuestionGenerationService(
        question_repo=question_repo,
        document_repo=doc_repo,
        chunk_repo=chunk_repo,
        course_repo=course_repo,
        gemini_adapter=adapter,
        usage_logger=MagicMock(),
        quota_service=_make_quota_service(),
        sanitizer=get_prompt_sanitizer(),
        token_budget_service=budget_svc,
    )
    svc._fallback_from_course_question_bank = AsyncMock(return_value=SimpleNamespace(id=uuid.uuid4()))  # type: ignore[method-assign]

    with scope_fn():
        await svc.generate_questions_for_course(user_id=uid, course_id=cid, preset="midterm")

    used, _ = await budget_svc.get_daily_usage(uid)
    assert used == 0


@pytest.mark.asyncio
async def test_batch_summary_accumulates_reservations_and_map_reduce_usage() -> None:
    """BatchSummaryService reserves & calls LLM across 2 Map batches + 1 Reduce call without overwriting."""
    scope_fn = getattr(ai_types, "start_llm_usage_scope", None)
    assert callable(scope_fn), "start_llm_usage_scope must exist in app.core.ai_types"

    uid = uuid.uuid4()
    job_id = uuid.uuid4()
    fake_redis = _FakeRedis()
    budget_svc = TokenBudgetService(redis_client=fake_redis)  # type: ignore[arg-type]
    usage_repo = _FakeUsageRepo()
    logger_svc = AIUsageLogger(repository=usage_repo, token_budget_service=budget_svc)

    checkpoint_repo = MagicMock()
    checkpoint_repo.list_by_job = AsyncMock(return_value=[])
    checkpoint_repo.upsert_checkpoint = AsyncMock()

    step = 0

    async def _gen_text(**_kwargs):
        nonlocal step
        step += 1
        p = 500 * step
        c = 100 * step
        record_last_llm_usage(
            prompt_tokens=p,
            completion_tokens=c,
            total_tokens=p + c,
            model_name="deepseek-chat",
            provider_used="deepseek",
        )
        return SimpleNamespace(text=f"## Phần {step}\nNội dung {step}")

    adapter = MagicMock()
    adapter.model = "deepseek-chat"
    adapter.agenerate_text = AsyncMock(side_effect=_gen_text)

    svc = BatchSummaryService(
        checkpoint_repo=checkpoint_repo,
        gemini_adapter=adapter,
        embedding_adapter=None,
        token_budget_service=budget_svc,
        usage_logger=logger_svc,
        sanitizer=get_prompt_sanitizer(),
    )

    with scope_fn():
        # Force 2 batches with max_batch_tokens=500 and >500-token chunks
        await svc.summarize_in_batches(
            job_id=job_id,
            user_id=uid,
            title="Long Doc",
            texts=["Alpha " * 600, "Beta " * 600],
            max_batch_tokens=500,
            plan_code="free",
        )

    assert step == 3
    # Total tokens across steps: (500+100) + (1000+200) + (1500+300) = 3600
    assert len(usage_repo.rows) == 1
    row = usage_repo.rows[0]
    assert row["prompt_tokens"] == 3000
    assert row["completion_tokens"] == 600
    assert row["total_tokens"] == 3600
    used, _ = await budget_svc.get_daily_usage(uid)
    assert used == 3600


def test_unified_redis_daily_budget_key() -> None:
    """_RedisDailyTokenCounter and TokenBudgetService must share the exact same Redis key prefix."""
    uid = uuid.uuid4()
    assert _RedisDailyTokenCounter._daily_budget_key(uid) == TokenBudgetService._daily_budget_key(uid)


def test_no_split_token_estimation_in_services() -> None:
    """grading_service, study_plan_service, and question_generation_service must not count tokens via .split()."""
    services_dir = Path(__file__).resolve().parents[1] / "app" / "services"
    for filename in ("grading_service.py", "study_plan_service.py", "question_generation_service.py"):
        src = (services_dir / filename).read_text(encoding="utf-8")
        assert ".split()))" not in src, f"Found .split() token estimation still in {filename}"


def test_log_ai_call_defaults_none_and_accepts_omit() -> None:
    """log_ai_call allows omitting prompt_tokens/completion_tokens so callers stop passing 0."""
    for fn in (AIUsageLogger.log_ai_call, AIUsageRecorder.log_ai_call):
        sig = inspect.signature(fn)
        assert sig.parameters["prompt_tokens"].default is None
        assert sig.parameters["completion_tokens"].default is None
        assert sig.parameters["total_tokens"].default is None
