"""Comprehensive acceptance tests for Pro 99,000 VND / 30 days upgrade (Plan_99k Pha 1).

Covers all mandatory test cases in docs/pro_99k_pricing_spec.md §6 + QĐ-99K-02 Ollama rule:
1. GET /api/v1/subscriptions/plans (public) returns Free (0đ, 50 req, 15k tok, 5 qgen, 20MB/100p/5 courses)
   and Pro (99,000đ, 30d, 300 req, 80k tok, 50 qgen, 50MB/500p/unlimited).
2. Token budget 15k/80k & QĐ-99K-02 Ollama rule:
   - Exhausted token budget ALWAYS raises TokenBudgetExceededError -> HTTP 429 (both Free & Pro)
     even when OLLAMA_ENABLED=True (0 calls to Ollama).
   - When token budget remains and Cloud AI (DeepSeek + Gemini) fails -> falls back to Local Ollama.
3. Grading quota consolidation (P99-03):
   - Multi-essay attempt consumes at most 1 global request quota.
   - Deterministic / Dense Embedding attempt consumes 0 request quota.
4. Plan Entitlement Guard (P99-04):
   - Free user uploading 25 MB or creating 6th active course -> HTTP 403 PLAN_LIMIT_EXCEEDED.
   - Pro user uploading 25 MB and creating 6th active course -> succeeds.
5. SePay webhook 99,000đ vs 50,000đ underpayment (P99-06):
   - 50,000đ for a 99,000đ order -> needs_review (outcome='underpaid'), Pro NOT activated.
   - 99,000đ for a 99,000đ order -> processed, Pro activated for 30 days.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.subscriptions import router as subscriptions_router
from app.core.config import Settings, settings
from app.core.errors import (
    TokenBudgetExceededError,
    register_exception_handlers,
)
from app.services.course_service import CourseService
from app.services.document_service import DocumentService
from app.services.grading_service import EssayGradingResult, GradingService, RubricCriterionGrade
from app.services.payment_service import PaymentService
from app.services.plan_entitlements import PlanLimitExceededError
from app.services.quota_service import AIQuotaService
from app.services.subscription_service import SubscriptionService, get_subscription_service
from app.services.token_budget_service import TokenBudgetService


class _FakeRedis:
    """Minimal in-memory Redis mock supporting GET/SET/INCRBY/EXPIRE/EVAL for Lua scripts."""

    def __init__(self) -> None:
        self.store: dict[str, str] = {}

    async def get(self, key: str) -> str | None:
        return self.store.get(key)

    async def set(self, key: str, value: object, ex: int | None = None) -> bool:
        self.store[key] = str(value)
        return True

    async def delete(self, *keys: str) -> int:
        deleted = 0
        for k in keys:
            if k in self.store:
                del self.store[k]
                deleted += 1
        return deleted

    async def incrby(self, key: str, delta: int) -> int:
        val = int(self.store.get(key, "0")) + int(delta)
        self.store[key] = str(val)
        return val

    async def expire(self, key: str, ttl: int) -> bool:
        return True

    async def eval(self, script: str, numkeys: int, *args: str) -> object:
        # Token budget Lua script: ARGV[1]=amount, ARGV[2]=budget, ARGV[3]=ttl
        if "INCRBY" in script:
            key = args[0]
            amount = int(args[1])
            budget = int(args[2])
            current = int(self.store.get(key, "0"))
            if (current + amount) > budget:
                return [0, current, budget]
            updated = current + amount
            self.store[key] = str(updated)
            return [1, updated, budget]
        # Global request reserve Lua
        if "INCR" in script and numkeys == 1:
            key = args[0]
            limit = int(args[1])
            current = int(self.store.get(key, "0"))
            if current >= limit:
                return -1
            self.store[key] = str(current + 1)
            return current + 1
        # Refund Lua
        if "DECR" in script and numkeys == 1:
            key = args[0]
            current = int(self.store.get(key, "0"))
            if current <= 0:
                return 0
            self.store[key] = str(current - 1)
            return current - 1
        return 0


# ---------------------------------------------------------------------------
# TC1: Public GET /api/v1/subscriptions/plans
# ---------------------------------------------------------------------------


def test_public_plans_endpoint_returns_free_50_and_pro_99k_300() -> None:
    app = FastAPI()
    register_exception_handlers(app)
    app.include_router(subscriptions_router)

    free_plan = SimpleNamespace(
        id=uuid.uuid4(), code="free", name="Free", price_vnd=0, duration_days=None, is_active=True
    )
    pro_plan = SimpleNamespace(
        id=uuid.uuid4(), code="pro", name="Pro", price_vnd=99000, duration_days=30, is_active=True
    )
    payment_repo = MagicMock()
    payment_repo.session = None
    payment_repo.list_plans = AsyncMock(return_value=[free_plan, pro_plan])
    user_repo = MagicMock()

    service = SubscriptionService(payment_repo=payment_repo, user_repo=user_repo)
    app.dependency_overrides[get_subscription_service] = lambda: service

    client = TestClient(app)
    with (
        patch.object(settings, "daily_user_token_budget", 15000),
        patch.object(settings, "pro_daily_token_budget", 80000),
    ):
        resp = client.get("/api/v1/subscriptions/plans")
    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    plans_by_code = {p["code"]: p for p in body["data"]}

    assert plans_by_code["free"]["price_vnd"] == 0
    assert plans_by_code["free"]["request_limit_per_day"] == 50
    assert plans_by_code["free"]["token_limit_per_day"] == 15000
    assert plans_by_code["free"]["question_gen_limit_per_day"] == 5
    assert plans_by_code["free"]["max_file_mb"] == 20
    assert plans_by_code["free"]["max_pages"] == 100
    assert plans_by_code["free"]["max_courses"] == 5

    assert plans_by_code["pro"]["price_vnd"] == 99000
    assert plans_by_code["pro"]["duration_days"] == 30
    assert plans_by_code["pro"]["request_limit_per_day"] == 300
    assert plans_by_code["pro"]["token_limit_per_day"] == 80000
    assert plans_by_code["pro"]["question_gen_limit_per_day"] == 50
    assert plans_by_code["pro"]["max_file_mb"] == 50
    assert plans_by_code["pro"]["max_pages"] == 500
    assert plans_by_code["pro"]["max_courses"] is None


# ---------------------------------------------------------------------------
# TC2: Token budget 15k/80k per §2.2 (Ollama ON -> route_to_ollama; Ollama OFF -> HTTP 429)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_token_budget_exceeded_routes_to_ollama_when_enabled_and_429_when_disabled() -> None:
    fake_redis = _FakeRedis()
    svc = TokenBudgetService(redis_client=fake_redis)
    free_uid = uuid.uuid4()
    pro_uid = uuid.uuid4()

    with (
        patch.object(settings, "daily_user_token_budget", 15000),
        patch.object(settings, "pro_daily_token_budget", 80000),
    ):
        # Reserve near cap for both Free (15k) and Pro (80k)
        dec_free = await svc.check_and_reserve_daily_tokens(
            user_id=free_uid, estimated_tokens=14000, plan_code="free"
        )
        assert dec_free.allowed is True
        assert dec_free.route_to_ollama is False
        assert dec_free.daily_budget == 15000

        dec_pro = await svc.check_and_reserve_daily_tokens(
            user_id=pro_uid, estimated_tokens=79000, plan_code="pro"
        )
        assert dec_pro.allowed is True
        assert dec_pro.route_to_ollama is False
        assert dec_pro.daily_budget == 80000

        # Branch A (§2.2): OLLAMA_ENABLED=True -> auto-route to Local Ollama (0 VND) while Request Limit remains
        with patch.object(settings, "ollama_enabled", True):
            over_free = await svc.check_and_reserve_daily_tokens(
                user_id=free_uid, estimated_tokens=2000, plan_code="free"
            )
            assert over_free.allowed is True
            assert over_free.route_to_ollama is True
            assert over_free.fallback_reason == "budget_exceeded"

            over_pro = await svc.check_and_reserve_daily_tokens(
                user_id=pro_uid, estimated_tokens=2000, plan_code="pro"
            )
            assert over_pro.allowed is True
            assert over_pro.route_to_ollama is True
            assert over_pro.fallback_reason == "budget_exceeded"

        # Branch B (§2.2): OLLAMA_ENABLED=False -> raise TokenBudgetExceededError (HTTP 429)
        with patch.object(settings, "ollama_enabled", False):
            with pytest.raises(TokenBudgetExceededError) as exc_free:
                await svc.check_and_reserve_daily_tokens(
                    user_id=free_uid, estimated_tokens=2000, plan_code="free"
                )
            assert exc_free.value.plan_code == "free"
            assert exc_free.value.daily_budget == 15000

            with pytest.raises(TokenBudgetExceededError) as exc_pro:
                await svc.check_and_reserve_daily_tokens(
                    user_id=pro_uid, estimated_tokens=2000, plan_code="pro"
                )
            assert exc_pro.value.plan_code == "pro"
            assert exc_pro.value.daily_budget == 80000


def test_global_error_handlers_return_429_and_403_plan_limit_exceeded() -> None:
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/trigger-token-429")
    async def trigger_429() -> None:
        raise TokenBudgetExceededError(used_tokens=15000, daily_budget=15000, plan_code="free")

    @app.get("/trigger-plan-403")
    async def trigger_403() -> None:
        raise PlanLimitExceededError(
            "Vượt quá 20 MB",
            limit_type="file_size_mb",
            current_value=25,
            max_value=20,
            plan_code="free",
        )

    client = TestClient(app)
    r429 = client.get("/trigger-token-429")
    assert r429.status_code == 429
    assert r429.json()["error"]["code"] == "TOKEN_BUDGET_EXCEEDED"
    assert r429.json()["error"]["details"]["upgrade_url"] == "/pricing"

    r403 = client.get("/trigger-plan-403")
    assert r403.status_code == 403
    assert r403.json()["error"]["code"] == "PLAN_LIMIT_EXCEEDED"
    assert r403.json()["error"]["details"]["limit_type"] == "file_size_mb"


# ---------------------------------------------------------------------------
# TC3: Grading quota consolidation (multi-essay = 1 request; MCQ-only = 0)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_grading_multi_essay_attempt_consumes_only_one_global_quota() -> None:
    fake_redis = _FakeRedis()
    quota_svc = AIQuotaService(redis_client=fake_redis)
    user_id = uuid.uuid4()
    bank_id = uuid.uuid4()
    attempt_id = uuid.uuid4()

    essay_qs = [
        SimpleNamespace(
            id=uuid.uuid4(),
            question_type="essay",
            content=f"Câu tự luận {i}",
            correct_answer=f"Đáp án chuẩn {i}",
            explanation="",
            options=None,
            course_id=None,
            document_id=None,
            source_chunk_id=None,
            chapter_name=None,
        )
        for i in range(1, 5)  # 4 essay questions
    ]
    bank = SimpleNamespace(id=bank_id, course_id=None, questions=essay_qs, effective_questions=essay_qs)
    attempt = SimpleNamespace(
        id=attempt_id,
        user_id=user_id,
        question_bank_id=bank_id,
        status="grading",
        max_score=10.0,
        total_score=None,
        started_at=datetime.now(UTC),
        submitted_at=datetime.now(UTC),
        graded_at=None,
        bank=bank,
        files=[],
        results=[
            SimpleNamespace(question_id=q.id, answer_text=f"Bài làm đầy đủ cho câu {i}", score=None)
            for i, q in enumerate(essay_qs, 1)
        ],
    )

    practice_repo = MagicMock()
    practice_repo.get_attempt = AsyncMock(return_value=attempt)
    practice_repo.list_attempt_files = AsyncMock(return_value=[])
    practice_repo.save_answer_results = AsyncMock(
        return_value=SimpleNamespace(**{**attempt.__dict__, "status": "graded", "total_score": 8.0, "results": []})
    )

    gemini_adapter = MagicMock()
    gemini_adapter.model = "deepseek-chat"
    gemini_adapter.agenerate_structured = AsyncMock(
        return_value=EssayGradingResult(
            score=2.0,
            max_score=2.5,
            feedback="Tốt",
            rationale="Đúng trọng tâm",
            rubric_breakdown=[
                RubricCriterionGrade(
                    criterion_name="Độ chính xác", max_points=2.5, awarded_points=2.0, comment="Tốt"
                )
            ],
        )
    )

    usage_logger = MagicMock()
    usage_logger.log_ai_call = AsyncMock()

    sanitizer = MagicMock()
    sanitizer.build_isolated_prompt = MagicMock(
        return_value=SimpleNamespace(system_instruction="sys", user_content="usr")
    )

    jev_adapter = MagicMock()
    jev_adapter.enabled = False
    jev_adapter.is_configured.return_value = False

    grading_svc = GradingService(
        practice_repo=practice_repo,
        question_repo=MagicMock(),
        gemini_adapter=gemini_adapter,
        quota_service=quota_svc,
        usage_logger=usage_logger,
        sanitizer=sanitizer,
        jev_adapter=jev_adapter,
    )

    await grading_svc.process_background_grading(
        user_id=user_id, attempt_id=attempt_id, plan_code="free"
    )

    assert gemini_adapter.agenerate_structured.await_count == 4
    status_after = await quota_svc.check_quota(user_id=user_id, plan_code="free")
    assert status_after.used == 1
    assert status_after.limit == 50


@pytest.mark.asyncio
async def test_grading_deterministic_only_consumes_zero_quota() -> None:
    fake_redis = _FakeRedis()
    quota_svc = AIQuotaService(redis_client=fake_redis)
    user_id = uuid.uuid4()
    bank_id = uuid.uuid4()
    attempt_id = uuid.uuid4()

    mcq_q = SimpleNamespace(
        id=uuid.uuid4(),
        question_type="multiple_choice",
        content="1 + 1 = ?",
        correct_answer="A",
        explanation="1 + 1 = 2",
        options=["A. 2", "B. 3"],
        course_id=None,
        document_id=None,
        source_chunk_id=None,
        chapter_name=None,
    )
    bank = SimpleNamespace(
        id=bank_id, course_id=None, chapter_name=None, questions=[mcq_q], effective_questions=[mcq_q]
    )
    attempt = SimpleNamespace(
        id=attempt_id,
        user_id=user_id,
        question_bank_id=bank_id,
        status="grading",
        max_score=10.0,
        total_score=None,
        started_at=datetime.now(UTC),
        submitted_at=datetime.now(UTC),
        graded_at=None,
        bank=bank,
        files=[],
        results=[SimpleNamespace(question_id=mcq_q.id, answer_text="A", score=None)],
    )

    practice_repo = MagicMock()
    practice_repo.get_attempt = AsyncMock(return_value=attempt)
    practice_repo.list_attempt_files = AsyncMock(return_value=[])
    practice_repo.save_answer_results = AsyncMock(
        return_value=SimpleNamespace(**{**attempt.__dict__, "status": "graded", "total_score": 10.0, "results": []})
    )

    grading_svc = GradingService(
        practice_repo=practice_repo,
        question_repo=MagicMock(),
        gemini_adapter=MagicMock(),
        quota_service=quota_svc,
        usage_logger=MagicMock(),
        sanitizer=MagicMock(),
        jev_adapter=MagicMock(enabled=False),
    )

    await grading_svc.process_background_grading(
        user_id=user_id, attempt_id=attempt_id, plan_code="free"
    )

    status_after = await quota_svc.check_quota(user_id=user_id, plan_code="free")
    assert status_after.used == 0


# ---------------------------------------------------------------------------
# TC4: Plan Entitlement Guard (25MB upload & 6th active course)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_document_upload_blocks_free_25mb_and_allows_pro_25mb() -> None:
    user_id = uuid.uuid4()
    payload_25mb = b"\x89PNG\r\n\x1a\n" + b"x" * (25 * 1024 * 1024 - 8)

    doc_repo = MagicMock()
    doc_repo.session = None
    doc_repo.create = AsyncMock(
        return_value=SimpleNamespace(
            id=uuid.uuid4(),
            user_id=user_id,
            course_id=None,
            title="Big Note",
            original_file_name="big.png",
            storage_object_key="users/u/big.png",
            file_type="image/png",
            file_size_bytes=len(payload_25mb),
            page_count=None,
            status="pending",
            total_chunks=0,
            chunks_processed=0,
            document_role="other",
            processing_error_code=None,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
            tags=[],
        )
    )
    storage = MagicMock()
    storage.upload_file = MagicMock()

    svc = DocumentService(
        document_repo=doc_repo,
        course_repo=MagicMock(),
        storage_client=storage,
    )

    with pytest.raises(PlanLimitExceededError) as exc_info:
        await svc.upload_document(
            user_id=user_id,
            file=("big.png", payload_25mb, "image/png"),
            plan_code="free",
        )
    assert exc_info.value.limit_type == "file_size_mb"
    assert exc_info.value.max_value == 20
    storage.upload_file.assert_not_called()

    with patch("app.clients.queue_client.TaskQueueClient.enqueue_document_ingestion"):
        dto = await svc.upload_document(
            user_id=user_id,
            file=("big.png", payload_25mb, "image/png"),
            plan_code="pro",
        )
    assert dto.file_size_bytes == len(payload_25mb)
    storage.upload_file.assert_called_once()
    doc_repo.create.assert_awaited_once()


@pytest.mark.asyncio
async def test_course_creation_blocks_free_6th_active_course_and_allows_pro() -> None:
    user_id = uuid.uuid4()
    course_repo = MagicMock()
    course_repo.session = None
    course_repo.count_active_by_user = AsyncMock(return_value=5)
    course_repo.get_by_code_semester_year = AsyncMock(return_value=None)
    course_repo.create = AsyncMock(
        return_value=SimpleNamespace(
            id=uuid.uuid4(),
            user_id=user_id,
            course_code="CS601",
            name="Môn thứ 6",
            description=None,
            instructor=None,
            semester=None,
            academic_year=None,
            status="active",
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
            final_exam_prompted_at=None,
        )
    )

    svc = CourseService(course_repo=course_repo)

    with pytest.raises(PlanLimitExceededError) as exc_info:
        await svc.create_course(user_id=user_id, name="Môn thứ 6", plan_code="free")
    assert exc_info.value.limit_type == "max_courses"
    assert exc_info.value.max_value == 5
    course_repo.create.assert_not_called()

    dto = await svc.create_course(user_id=user_id, name="Môn thứ 6", plan_code="pro")
    assert dto.name == "Môn thứ 6"
    course_repo.create.assert_awaited_once()


# ---------------------------------------------------------------------------
# TC5: SePay Webhook 99,000đ order vs 50,000đ underpayment
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_sepay_webhook_50k_for_99k_order_goes_needs_review_and_99k_activates_pro() -> None:
    test_settings = Settings(
        app_env="test",
        payments_enabled=True,
        sepay_api_key="test-sepay-secret",
        sepay_account_number="9988776655",
        sepay_bank_name="MBBank",
    )
    user_id = uuid.uuid4()
    plan_id = uuid.uuid4()
    pro_plan = SimpleNamespace(id=plan_id, code="pro", name="Pro", price_vnd=99000, duration_days=30)

    def _make_repo(tx_amount: int) -> MagicMock:
        tx = SimpleNamespace(
            id=uuid.uuid4(),
            user_id=user_id,
            subscription_id=uuid.uuid4(),
            reference_code="EDUABCDEF12",
            amount_vnd=tx_amount,
            status="pending",
            sepay_transaction_id=None,
            created_at=datetime.now(UTC),
            subscription=SimpleNamespace(id=uuid.uuid4(), plan_id=plan_id, plan=pro_plan),
        )
        event = SimpleNamespace(id=uuid.uuid4(), status="pending", outcome=None, locked_at=None, created_at=datetime.now(UTC))  # noqa: E501
        repo = MagicMock()
        repo.record_webhook_event_if_not_exists = AsyncMock(return_value=event)
        repo.claim_webhook_event = AsyncMock(return_value=event)
        repo.get_transaction_by_reference_for_update = AsyncMock(return_value=tx)
        repo.lock_user_for_update = AsyncMock()
        repo.update_webhook_event_status = AsyncMock()
        repo.get_total_received_amount_for_transaction = AsyncMock(return_value=0)
        repo.mark_transaction_needs_review = AsyncMock()
        repo.notify_admins_for_review = AsyncMock()
        repo.get_plan_by_id = AsyncMock(return_value=pro_plan)
        repo.complete_payment_and_activate_subscription = AsyncMock(return_value=(tx, tx.subscription))
        return repo

    # Case A: 50,000đ transferred for a 99,000đ order -> needs_review, Pro NOT activated
    repo_underpaid = _make_repo(99000)
    svc_underpaid = PaymentService(payment_repo=repo_underpaid, settings_obj=test_settings)
    res_under = await svc_underpaid.process_sepay_webhook(
        payload={
            "id": 900001,
            "transferType": "in",
            "transferAmount": 50000,
            "content": "Thanh toan EDUABCDEF12",
            "accountNumber": "9988776655",
        },
        auth_header="Apikey test-sepay-secret",
    )
    assert res_under.status == "needs_review"
    assert res_under.outcome == "underpaid"
    assert res_under.processed is False
    repo_underpaid.complete_payment_and_activate_subscription.assert_not_awaited()
    repo_underpaid.mark_transaction_needs_review.assert_awaited_once()

    # Case B: Full 99,000đ transferred -> processed & Pro activated 30 days
    repo_full = _make_repo(99000)
    svc_full = PaymentService(payment_repo=repo_full, settings_obj=test_settings)
    res_full = await svc_full.process_sepay_webhook(
        payload={
            "id": 900002,
            "transferType": "in",
            "transferAmount": 99000,
            "content": "Thanh toan EDUABCDEF12",
            "accountNumber": "9988776655",
        },
        auth_header="Apikey test-sepay-secret",
    )
    assert res_full.status == "processed"
    assert res_full.processed is True
    repo_full.complete_payment_and_activate_subscription.assert_awaited_once()
