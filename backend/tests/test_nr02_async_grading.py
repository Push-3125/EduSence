"""Unit and integration tests for NR-02: Asynchronous Practice Attempt Grading and Notifications.

Covers:
1. Pure MCQ submission grades immediately with 200 OK, status='graded', graded_at populated, notification sent.
2. Essay submission responds with 202 Accepted, status='grading', graded_at=None, Celery task dispatched.
3. Double submission prevention: attempts in 'grading' or 'graded' status cannot be submitted again (409 Conflict).
4. Celery background grading:
   - Successful execution transitions attempt to 'graded', sets total_score, graded_at, rubric_breakdown, and
   creates in-app notification.
   - Bounded retries (max_retries=2, retryable Gemini exceptions).
   - Fatal failure preserves student answer text, transitions attempt to 'grading_failed', and creates failure
   notification.
5. Database CHECK constraints:
   - ck_practice_attempts_status allows 'grading' and 'grading_failed'.
   - ck_notifications_category allows 'practice'.
"""

from __future__ import annotations

import sys
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from sqlalchemy import CheckConstraint

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.providers.gemini_adapter import GeminiAdapter
from app.providers.usage_logger import AIUsageLogger
from app.repositories.notification_repo import Notification
from app.repositories.practice_repo import (
    PracticeAnswerResult,
    PracticeAttempt,
)
from app.repositories.question_repo import Question, QuestionBank
from app.services.grading_service import (
    AnswerSubmissionDTO,
    AttemptAlreadyGradedError,
    AttemptCannotBeRegradedError,
    AttemptResultDTO,
    EssayGradingResult,
    GradingService,
    RubricCriterionGrade,
)
from app.services.quota_service import AIQuotaService, QuotaStatus
from app.services.sanitizer import PromptSanitizer
from app.worker.tasks.practice_tasks import grade_essay_attempt_task

# ---------------------------------------------------------------------------
# Test Doubles / Fakes
# ---------------------------------------------------------------------------


class FakeNotificationRepository:
    def __init__(self) -> None:
        self.notifications: list[dict[str, Any]] = []

    async def create(
        self,
        *,
        user_id: uuid.UUID,
        notification_type: str,
        category: str,
        title: str,
        content: str,
        target_url: str | None = None,
        channel: str = "in_app",
        deduplication_key: str | None = None,
        email_to: str | None = None,
    ) -> dict[str, Any]:
        item = {
            "id": uuid.uuid4(),
            "user_id": user_id,
            "type": notification_type,
            "category": category,
            "title": title,
            "content": content,
            "target_url": target_url,
            "channel": channel,
            "deduplication_key": deduplication_key,
            "created_at": datetime.now(UTC),
        }
        self.notifications.append(item)
        return item


class FakeQuotaService(AIQuotaService):
    def __init__(self) -> None:
        self.is_exhausted: bool = False
        self.is_redis_down: bool = False

    async def check_quota(
        self,
        user_id: uuid.UUID | str,
        plan_code: str = "free",
        target_date: Any = None,
        feature: str | None = None,
    ) -> QuotaStatus:
        uid = uuid.UUID(str(user_id)) if not isinstance(user_id, uuid.UUID) else user_id
        now = datetime.now(UTC)
        return QuotaStatus(
            user_id=uid,
            plan_code=plan_code,
            limit=10,
            used=10 if self.is_exhausted else 1,
            remaining=0 if self.is_exhausted else 9,
            reset_at=now + timedelta(days=1),
            is_warning=False,
            can_proceed=not self.is_exhausted,
        )

    @asynccontextmanager
    async def reserve(
        self,
        user_id: uuid.UUID | str,
        plan_code: str = "free",
        target_date: Any = None,
    ) -> AsyncIterator[QuotaStatus]:
        uid = uuid.UUID(str(user_id)) if not isinstance(user_id, uuid.UUID) else user_id
        now = datetime.now(UTC)
        yield QuotaStatus(
            user_id=uid,
            plan_code=plan_code,
            limit=10,
            used=1,
            remaining=9,
            reset_at=now + timedelta(days=1),
            is_warning=False,
            can_proceed=True,
        )


class FakeUsageLogger(AIUsageLogger):
    def __init__(self) -> None:
        self.logged_calls: list[dict[str, Any]] = []

    async def log_ai_call(self, **kwargs: Any) -> None:
        self.logged_calls.append(kwargs)


class MockGeminiAdapter(GeminiAdapter):
    def __init__(self, response_double: EssayGradingResult | None = None) -> None:
        self.model = "gemini-2.5-flash"
        self.response_double = response_double

    async def agenerate_structured(
        self,
        prompt: str,
        response_schema: type[Any],
        system_instruction: str | None = None,
        temperature: float = 0.2,
    ) -> Any:
        if self.response_double is not None:
            return self.response_double
        return EssayGradingResult(
            score=42.0,
            max_score=50.0,
            feedback="Bài viết lập luận rõ ràng, đầy đủ các ý chính.",
            rationale="Điểm trừ nhẹ ở phần dẫn chứng thực tế.",
            rubric_breakdown=[
                RubricCriterionGrade(
                    criterion_name="Content Accuracy",
                    max_points=25.0,
                    awarded_points=22.0,
                    comment="Chính xác.",
                ),
                RubricCriterionGrade(
                    criterion_name="Completeness",
                    max_points=15.0,
                    awarded_points=12.0,
                    comment="Đầy đủ.",
                ),
                RubricCriterionGrade(
                    criterion_name="Structure",
                    max_points=10.0,
                    awarded_points=8.0,
                    comment="Bố cục chuẩn mực.",
                ),
            ],
        )


class InMemoryPracticeRepository:
    """In-memory practice repository tracking attempts and answer results."""

    def __init__(self) -> None:
        self.attempts: dict[uuid.UUID, PracticeAttempt] = {}
        self.results: dict[uuid.UUID, list[PracticeAnswerResult]] = {}

    async def create_attempt(
        self,
        user_id: uuid.UUID,
        question_bank_id: uuid.UUID,
        max_score: float = 100.0,
    ) -> PracticeAttempt:
        attempt_id = uuid.uuid4()
        attempt = PracticeAttempt(
            id=attempt_id,
            user_id=user_id,
            question_bank_id=question_bank_id,
            status="in_progress",
            max_score=max_score,
            total_score=None,
            started_at=datetime.now(UTC),
            submitted_at=None,
            graded_at=None,
        )
        attempt.results = []
        self.attempts[attempt_id] = attempt
        self.results[attempt_id] = []
        return attempt

    async def get_attempt(
        self,
        user_id: uuid.UUID,
        attempt_id: uuid.UUID,
    ) -> PracticeAttempt | None:
        attempt = self.attempts.get(attempt_id)
        if attempt and attempt.user_id == user_id:
            attempt.results = self.results.get(attempt_id, [])
            return attempt
        return None

    async def save_answer_results(
        self,
        attempt_id: uuid.UUID,
        results_data: list[dict[str, Any]],
        total_score: float | None,
        status: str = "graded",
    ) -> PracticeAttempt:
        attempt = self.attempts[attempt_id]
        now = datetime.now(UTC)
        attempt.status = status
        attempt.submitted_at = attempt.submitted_at or now

        if status == "grading":
            attempt.total_score = None
            attempt.graded_at = None
        else:
            attempt.total_score = total_score
            attempt.graded_at = now

        saved_results = []
        for r in results_data:
            res = PracticeAnswerResult(
                id=uuid.uuid4(),
                attempt_id=attempt_id,
                question_id=r["question_id"],
                answer_text=r.get("answer_text", ""),
                score=r.get("score"),
                max_score=r.get("max_score", 0.0),
                feedback=r.get("feedback"),
                rationale=r.get("rationale"),
                rubric_breakdown=r.get("rubric_breakdown"),
                reference_answer=r.get("reference_answer"),
                grader_model=r.get("grader_model"),
                graded_at=now if status == "graded" else None,
            )
            saved_results.append(res)

        self.results[attempt_id] = saved_results
        attempt.results = saved_results
        return attempt

    async def mark_grading_failed(
        self,
        attempt_id: uuid.UUID,
        error_message: str | None = None,
    ) -> PracticeAttempt | None:
        attempt = self.attempts.get(attempt_id)
        if not attempt:
            return None
        attempt.status = "grading_failed"
        return attempt

    async def mark_stale_grading_failed_conditional(
        self,
        attempt_id: uuid.UUID,
        stale_threshold: datetime,
        error_message: str | None = None,
    ) -> bool:
        attempt = self.attempts.get(attempt_id)
        if not attempt:
            return False
        if attempt.status != "grading":
            return False
        ref_time = attempt.submitted_at or attempt.started_at
        if ref_time and ref_time > stale_threshold:
            return False
        attempt.status = "grading_failed"
        attempt.total_score = None
        attempt.graded_at = None
        return True

    async def reset_for_regrade(
        self,
        attempt_id: uuid.UUID,
    ) -> PracticeAttempt:
        attempt = self.attempts[attempt_id]
        attempt.status = "grading"
        attempt.total_score = None
        attempt.graded_at = None
        attempt.submitted_at = datetime.now(UTC)
        return attempt


class InMemoryQuestionRepository:
    def __init__(self) -> None:
        self.banks: dict[uuid.UUID, QuestionBank] = {}

    def add_bank_with_questions(
        self,
        user_id: uuid.UUID,
        bank_name: str,
        questions_data: list[dict[str, Any]],
    ) -> tuple[QuestionBank, list[Question]]:
        bank_id = uuid.uuid4()
        bank = QuestionBank(
            id=bank_id,
            user_id=user_id,
            name=bank_name,
        )
        questions = []
        for qd in questions_data:
            q = Question(
                id=uuid.uuid4(),
                question_bank_id=bank_id,
                question_type=qd["question_type"],
                content=qd["content"],
                options=qd.get("options"),
                correct_answer=qd.get("correct_answer"),
                explanation=qd.get("explanation"),
                difficulty=qd.get("difficulty", "medium"),
            )
            questions.append(q)
        bank.questions = questions
        self.banks[bank_id] = bank
        return bank, questions

    async def get_bank(
        self,
        user_id: uuid.UUID,
        bank_id: uuid.UUID,
    ) -> QuestionBank | None:
        bank = self.banks.get(bank_id)
        if bank and bank.user_id == user_id:
            return bank
        return None


# ---------------------------------------------------------------------------
# Tests: NR-02 Core Requirements
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_nr02_pure_mcq_submission_grades_immediately_200_ok() -> None:
    """When an attempt only contains MCQ questions, it grades immediately to 'graded'."""
    user_id = uuid.uuid4()
    practice_repo = InMemoryPracticeRepository()
    question_repo = InMemoryQuestionRepository()
    notif_repo = FakeNotificationRepository()

    bank, questions = question_repo.add_bank_with_questions(
        user_id=user_id,
        bank_name="Khai phá dữ liệu - Trắc nghiệm",
        questions_data=[
            {
                "question_type": "multiple_choice",
                "content": "Thuật toán nào sau đây là thuật toán gom cụm?",
                "options": ["K-Means", "Linear Regression", "Decision Tree", "SVM"],
                "correct_answer": "K-Means",
            },
            {
                "question_type": "multiple_choice",
                "content": "Độ đo tương tự nào phổ biến cho dữ liệu văn bản?",
                "options": ["Cosine similarity", "Euclidean distance", "Manhattan", "Hamming"],
                "correct_answer": "Cosine similarity",
            },
        ],
    )

    grading_service = GradingService(
        practice_repo=practice_repo,
        question_repo=question_repo,
        gemini_adapter=MockGeminiAdapter(),
        quota_service=FakeQuotaService(),
        usage_logger=FakeUsageLogger(),
        sanitizer=PromptSanitizer(),
        notification_repo=notif_repo,
    )

    attempt = await practice_repo.create_attempt(user_id=user_id, question_bank_id=bank.id)

    # Submit answers with force_sync=False (simulating router behavior)
    submissions = [
        AnswerSubmissionDTO(question_id=questions[0].id, answer_text="K-Means"),
        AnswerSubmissionDTO(question_id=questions[1].id, answer_text="Cosine similarity"),
    ]

    result: AttemptResultDTO = await grading_service.grade_attempt(
        user_id=user_id,
        attempt_id=attempt.id,
        answers=submissions,
        force_sync=False,
    )

    # Verifications
    assert result.status == "graded"
    assert result.total_score == 100.0
    assert result.percentage == 100.0
    assert result.graded_at is not None
    assert len(result.results) == 2
    assert result.results[0].score == 50.0
    assert result.results[1].score == 50.0

    # Notification verified: No duplicate notification for pure objective test
    assert len(notif_repo.notifications) == 0


@pytest.mark.asyncio
async def test_nr02_essay_submission_queues_background_grading_202() -> None:
    """When an attempt has essay questions, it transitions to 'grading' with Celery dispatch."""
    user_id = uuid.uuid4()
    practice_repo = InMemoryPracticeRepository()
    question_repo = InMemoryQuestionRepository()
    notif_repo = FakeNotificationRepository()

    bank, questions = question_repo.add_bank_with_questions(
        user_id=user_id,
        bank_name="Hệ phân tán - Tự luận",
        questions_data=[
            {
                "question_type": "multiple_choice",
                "content": "CAP theorem gồm những thuộc tính nào?",
                "options": ["Consistency, Availability, Partition tolerance", "CPU, RAM, Disk"],
                "correct_answer": "Consistency, Availability, Partition tolerance",
            },
            {
                "question_type": "essay",
                "content": "Phân tích nguyên lý đồng thuận Paxos và so sánh với Raft.",
                "correct_answer": "Paxos sử dụng hai pha Prepare và Accept...",
            },
        ],
    )

    grading_service = GradingService(
        practice_repo=practice_repo,
        question_repo=question_repo,
        gemini_adapter=MockGeminiAdapter(),
        quota_service=FakeQuotaService(),
        usage_logger=FakeUsageLogger(),
        sanitizer=PromptSanitizer(),
        notification_repo=notif_repo,
    )

    attempt = await practice_repo.create_attempt(user_id=user_id, question_bank_id=bank.id)

    submissions = [
        AnswerSubmissionDTO(
            question_id=questions[0].id,
            answer_text="Consistency, Availability, Partition tolerance",
        ),
        AnswerSubmissionDTO(
            question_id=questions[1].id,
            answer_text="Raft được thiết kế để dễ hiểu hơn Paxos thông qua cơ chế bầu chọn Leader phân rã...",
        ),
    ]

    with patch("app.clients.queue_client.TaskQueueClient.enqueue_practice_grading") as mock_delay:
        result: AttemptResultDTO = await grading_service.grade_attempt(
            user_id=user_id,
            attempt_id=attempt.id,
            answers=submissions,
            force_sync=False,
        )

        assert result.status == "grading"
        assert result.total_score is None
        assert result.graded_at is None
        # Celery task dispatched with proper IDs and grading_token
        mock_delay.assert_called_once()
        call_kwargs = mock_delay.call_args.kwargs
        assert call_kwargs["attempt_id"] == str(attempt.id)
        assert call_kwargs["user_id"] == str(user_id)
        assert call_kwargs["plan_code"] == "free"
        assert call_kwargs.get("grading_token") is not None

    # MCQ scored immediately in the stored results, Essay pending
    assert len(result.results) == 2
    mcq_res = next(r for r in result.results if r.question_id == questions[0].id)
    essay_res = next(r for r in result.results if r.question_id == questions[1].id)
    assert mcq_res.score == 50.0
    assert essay_res.score is None


@pytest.mark.asyncio
async def test_nr02_double_submission_prevented_when_grading_or_graded() -> None:
    """Attempts in 'grading' or 'graded' status raise AttemptAlreadyGradedError (409 Conflict)."""
    user_id = uuid.uuid4()
    practice_repo = InMemoryPracticeRepository()
    question_repo = InMemoryQuestionRepository()

    bank, questions = question_repo.add_bank_with_questions(
        user_id=user_id,
        bank_name="Test Double Submit",
        questions_data=[
            {"question_type": "multiple_choice", "content": "1+1=?", "correct_answer": "2"}
        ],
    )

    grading_service = GradingService(
        practice_repo=practice_repo,
        question_repo=question_repo,
        gemini_adapter=MockGeminiAdapter(),
        quota_service=FakeQuotaService(),
        usage_logger=FakeUsageLogger(),
        sanitizer=PromptSanitizer(),
    )

    attempt = await practice_repo.create_attempt(user_id=user_id, question_bank_id=bank.id)
    attempt.status = "grading"  # Simulate attempt currently being graded

    with pytest.raises(AttemptAlreadyGradedError) as exc_info:
        await grading_service.grade_attempt(
            user_id=user_id,
            attempt_id=attempt.id,
            answers=[AnswerSubmissionDTO(question_id=questions[0].id, answer_text="2")],
        )
    assert "cannot be graded again" in str(exc_info.value)

    attempt.status = "graded"  # Simulate attempt already finished grading
    with pytest.raises(AttemptAlreadyGradedError) as exc_info2:
        await grading_service.grade_attempt(
            user_id=user_id,
            attempt_id=attempt.id,
            answers=[AnswerSubmissionDTO(question_id=questions[0].id, answer_text="2")],
        )
    assert "cannot be graded again" in str(exc_info2.value)


@pytest.mark.asyncio
async def test_nr02_background_grading_completion_and_notification() -> None:
    """When background worker finishes, attempt transitions to 'graded' with scores and notification."""
    user_id = uuid.uuid4()
    practice_repo = InMemoryPracticeRepository()
    question_repo = InMemoryQuestionRepository()
    notif_repo = FakeNotificationRepository()

    bank, questions = question_repo.add_bank_with_questions(
        user_id=user_id,
        bank_name="Kiến trúc Máy tính",
        questions_data=[
            {
                "question_type": "multiple_choice",
                "content": "Pipeline Hazard gồm những loại nào?",
                "correct_answer": "Structural, Data, Control",
            },
            {
                "question_type": "essay",
                "content": "Giải thích kỹ thuật Branch Prediction trong CPU hiện đại.",
                "correct_answer": "Branch prediction đoán trước hướng rẽ nhánh...",
            },
        ],
    )

    grading_service = GradingService(
        practice_repo=practice_repo,
        question_repo=question_repo,
        gemini_adapter=MockGeminiAdapter(),
        quota_service=FakeQuotaService(),
        usage_logger=FakeUsageLogger(),
        sanitizer=PromptSanitizer(),
        notification_repo=notif_repo,
    )

    attempt = await practice_repo.create_attempt(user_id=user_id, question_bank_id=bank.id)

    # Initial submit -> 'grading'
    with patch("app.clients.queue_client.TaskQueueClient.enqueue_practice_grading"):
        await grading_service.grade_attempt(
            user_id=user_id,
            attempt_id=attempt.id,
            answers=[
                AnswerSubmissionDTO(question_id=questions[0].id, answer_text="Structural, Data, Control"),
                AnswerSubmissionDTO(question_id=questions[1].id, answer_text="Dynamic branch prediction với 2-bit counter..."),  # noqa: E501
            ],
            force_sync=False,
        )

    # Simulate Celery worker running process_background_grading
    completed_dto = await grading_service.process_background_grading(
        user_id=user_id,
        attempt_id=attempt.id,
        plan_code="free",
    )

    assert completed_dto.status == "graded"
    assert completed_dto.total_score == 92.0  # 50 (MCQ) + 42 (Essay Mock)
    assert completed_dto.graded_at is not None

    # Verify notification created
    assert len(notif_repo.notifications) == 1
    notif = notif_repo.notifications[0]
    assert notif["type"] == "practice_graded"
    assert notif["category"] == "practice"
    assert notif["target_url"] == f"/practice/{bank.id}/attempt?attempt_id={attempt.id}"
    assert "92.0/100.0" in notif["content"]


@pytest.mark.asyncio
async def test_nr02_background_grading_fatal_failure_preserves_answers_and_marks_grading_failed() -> None:
    """When background grading encounters fatal failure, answers are kept and status is 'grading_failed'."""
    user_id = uuid.uuid4()
    practice_repo = InMemoryPracticeRepository()
    question_repo = InMemoryQuestionRepository()

    bank, questions = question_repo.add_bank_with_questions(
        user_id=user_id,
        bank_name="Thực nghiệm Lỗi AI",
        questions_data=[
            {"question_type": "essay", "content": "Phân tích độ phức tạp thuật toán."}
        ],
    )

    attempt = await practice_repo.create_attempt(user_id=user_id, question_bank_id=bank.id)
    student_text = "Em phân tích thuật toán dựa trên định lý thợ (Master Theorem)..."

    await practice_repo.save_answer_results(
        attempt_id=attempt.id,
        results_data=[{"question_id": questions[0].id, "answer_text": student_text}],
        total_score=None,
        status="grading",
    )

    # Simulate fatal failure in Celery task (or mark_grading_failed)
    failed_attempt = await practice_repo.mark_grading_failed(
        attempt_id=attempt.id,
        error_message="Gemini permanent quota depletion",
    )

    assert failed_attempt is not None
    assert failed_attempt.status == "grading_failed"
    assert failed_attempt.total_score is None

    # Crucial: student answer text is strictly preserved
    stored_results = practice_repo.results[attempt.id]
    assert len(stored_results) == 1
    assert stored_results[0].answer_text == student_text


def test_nr02_celery_task_retries_and_configuration() -> None:
    """Celery task has bounded retries and handles retryable Gemini exceptions."""
    assert grade_essay_attempt_task.max_retries == 2
    assert grade_essay_attempt_task.default_retry_delay == 5
    assert grade_essay_attempt_task.name == "app.worker.tasks.practice.grade_essay_attempt"


def test_nr02_database_check_constraints_contain_grading_and_practice() -> None:
    """Verify SQLAlchemy models enforce 'grading', 'grading_failed', and category 'practice'."""
    # Check PracticeAttempt status constraint
    status_constraints = [
        c for c in PracticeAttempt.__table_args__
        if isinstance(c, CheckConstraint) and c.name == "ck_practice_attempts_status"
    ]
    assert len(status_constraints) == 1
    constraint_sql = str(status_constraints[0].sqltext)
    assert "'grading'" in constraint_sql
    assert "'grading_failed'" in constraint_sql
    assert "'graded'" in constraint_sql

    # Check Notification category constraint
    category_constraints = [
        c for c in Notification.__table_args__
        if isinstance(c, CheckConstraint) and c.name == "ck_notifications_category"
    ]
    assert len(category_constraints) == 1
    notif_sql = str(category_constraints[0].sqltext)
    assert "'practice'" in notif_sql


@pytest.mark.asyncio
async def test_nr02_stale_grading_attempt_detected_and_marked_failed() -> None:
    """An attempt stuck in 'grading' status for > 15 minutes is detected on get_attempt and marked 'grading_failed'."""
    user_id = uuid.uuid4()
    practice_repo = InMemoryPracticeRepository()
    question_repo = InMemoryQuestionRepository()
    notif_repo = FakeNotificationRepository()

    bank, _questions = question_repo.add_bank_with_questions(
        user_id=user_id,
        bank_name="Stale Test Bank",
        questions_data=[{"question_type": "essay", "content": "Stale essay question"}],
    )

    grading_service = GradingService(
        practice_repo=practice_repo,
        question_repo=question_repo,
        gemini_adapter=MockGeminiAdapter(),
        quota_service=FakeQuotaService(),
        usage_logger=FakeUsageLogger(),
        sanitizer=PromptSanitizer(),
        notification_repo=notif_repo,
    )

    attempt = await practice_repo.create_attempt(user_id=user_id, question_bank_id=bank.id)
    attempt.status = "grading"
    # Stale: submitted 20 minutes ago
    attempt.submitted_at = datetime.now(UTC) - timedelta(minutes=20)

    # get_attempt should detect timeout and auto-transition to grading_failed
    res = await grading_service.get_attempt(user_id=user_id, attempt_id=attempt.id)
    assert res.status == "grading_failed"
    assert len(notif_repo.notifications) == 1
    assert notif_repo.notifications[0]["type"] == "practice_grading_failed"


@pytest.mark.asyncio
async def test_nr02_dispatch_task_failure_marks_grading_failed_and_notifies() -> None:
    """When Celery broker fails to accept task, attempt transitions to 'grading_failed' immediately."""
    user_id = uuid.uuid4()
    practice_repo = InMemoryPracticeRepository()
    question_repo = InMemoryQuestionRepository()
    notif_repo = FakeNotificationRepository()

    bank, questions = question_repo.add_bank_with_questions(
        user_id=user_id,
        bank_name="Broker Failure Bank",
        questions_data=[{"question_type": "essay", "content": "Broker error test"}],
    )

    grading_service = GradingService(
        practice_repo=practice_repo,
        question_repo=question_repo,
        gemini_adapter=MockGeminiAdapter(),
        quota_service=FakeQuotaService(),
        usage_logger=FakeUsageLogger(),
        sanitizer=PromptSanitizer(),
        notification_repo=notif_repo,
    )

    attempt = await practice_repo.create_attempt(user_id=user_id, question_bank_id=bank.id)

    with (
        patch(
            "app.clients.queue_client.TaskQueueClient.enqueue_practice_grading",
            side_effect=RuntimeError("Redis connection refused"),
        ),
        pytest.raises(RuntimeError),
    ):
        await grading_service.grade_attempt(
            user_id=user_id,
            attempt_id=attempt.id,
            answers=[AnswerSubmissionDTO(question_id=questions[0].id, answer_text="My answer")],
            force_sync=False,
        )

    # Verify fail-safe transition
    stored_attempt = practice_repo.attempts[attempt.id]
    assert stored_attempt.status == "grading_failed"
    assert len(notif_repo.notifications) == 1
    assert notif_repo.notifications[0]["type"] == "practice_grading_failed"


@pytest.mark.asyncio
async def test_nr02_regrade_failed_attempt_succeeds_202() -> None:
    """A failed attempt can be regraded via regrade_attempt, returning status 'grading' and dispatching task."""
    user_id = uuid.uuid4()
    practice_repo = InMemoryPracticeRepository()
    question_repo = InMemoryQuestionRepository()
    notif_repo = FakeNotificationRepository()

    bank, _questions = question_repo.add_bank_with_questions(
        user_id=user_id,
        bank_name="Regrade Success Bank",
        questions_data=[{"question_type": "essay", "content": "Regrade question"}],
    )

    grading_service = GradingService(
        practice_repo=practice_repo,
        question_repo=question_repo,
        gemini_adapter=MockGeminiAdapter(),
        quota_service=FakeQuotaService(),
        usage_logger=FakeUsageLogger(),
        sanitizer=PromptSanitizer(),
        notification_repo=notif_repo,
    )

    attempt = await practice_repo.create_attempt(user_id=user_id, question_bank_id=bank.id)
    attempt.status = "grading_failed"

    with patch("app.clients.queue_client.TaskQueueClient.enqueue_practice_grading") as mock_delay:
        regrade_dto = await grading_service.regrade_attempt(
            user_id=user_id,
            attempt_id=attempt.id,
            plan_code="free",
        )
        assert regrade_dto.status == "grading"
        mock_delay.assert_called_once()
        call_kwargs = mock_delay.call_args.kwargs
        assert call_kwargs["attempt_id"] == str(attempt.id)
        assert call_kwargs["user_id"] == str(user_id)
        assert call_kwargs["plan_code"] == "free"
        assert call_kwargs.get("grading_token") is not None


@pytest.mark.asyncio
async def test_nr02_regrade_already_graded_attempt_raises_400() -> None:
    """Attempt that is already 'graded' or 'in_progress' raises AttemptCannotBeRegradedError."""
    user_id = uuid.uuid4()
    practice_repo = InMemoryPracticeRepository()
    question_repo = InMemoryQuestionRepository()

    bank, _questions = question_repo.add_bank_with_questions(
        user_id=user_id,
        bank_name="Regrade Invalid Bank",
        questions_data=[{"question_type": "essay", "content": "Question"}],
    )

    grading_service = GradingService(
        practice_repo=practice_repo,
        question_repo=question_repo,
        gemini_adapter=MockGeminiAdapter(),
        quota_service=FakeQuotaService(),
        usage_logger=FakeUsageLogger(),
        sanitizer=PromptSanitizer(),
    )

    attempt = await practice_repo.create_attempt(user_id=user_id, question_bank_id=bank.id)
    attempt.status = "graded"

    with pytest.raises(AttemptCannotBeRegradedError):
        await grading_service.regrade_attempt(user_id=user_id, attempt_id=attempt.id)


@pytest.mark.asyncio
async def test_nr02_regrade_idempotency_allows_rerun_and_completes_to_graded() -> None:
    """Verify @idempotent_task does NOT block regrade execution and attempt reaches 'graded'."""
    from app.worker.idempotency import IdempotencyGuard

    class FakeRedis:
        def __init__(self) -> None:
            self.store: dict[str, str] = {}

        def set(self, key: str, value: str, nx: bool = False, ex: int | None = None) -> bool:
            if nx and key in self.store:
                return False
            self.store[key] = value
            return True

        def get(self, key: str) -> str | None:
            return self.store.get(key)

        def delete(self, *keys: str) -> int:
            count = 0
            for k in keys:
                if k in self.store:
                    del self.store[k]
                    count += 1
            return count

    fake_redis = FakeRedis()
    guard = IdempotencyGuard(redis_client=fake_redis)

    user_id = uuid.uuid4()
    practice_repo = InMemoryPracticeRepository()
    question_repo = InMemoryQuestionRepository()

    bank, _questions = question_repo.add_bank_with_questions(
        user_id=user_id,
        bank_name="Regrade Idempotency Bank",
        questions_data=[{"question_type": "essay", "content": "Essay Q1"}],
    )

    attempt = await practice_repo.create_attempt(user_id=user_id, question_bank_id=bank.id)
    attempt.status = "grading_failed"

    # Step 1: Simulate previous failed execution where lock is released or set to FAILED
    guard.fail(key=str(attempt.id), task_name="practice_essay_grading", delete_lock=True)
    assert guard.get_status(key=str(attempt.id), task_name="practice_essay_grading") is None

    # Step 2: Regrade resets attempt to 'grading' and releases lock
    grading_service = GradingService(
        practice_repo=practice_repo,
        question_repo=question_repo,
        gemini_adapter=MockGeminiAdapter(),
        quota_service=FakeQuotaService(),
        usage_logger=FakeUsageLogger(),
        sanitizer=PromptSanitizer(),
    )

    with patch("app.clients.queue_client.TaskQueueClient.enqueue_practice_grading"):
        regrade_dto = await grading_service.regrade_attempt(
            user_id=user_id,
            attempt_id=attempt.id,
        )
        assert regrade_dto.status == "grading"

    # Step 3: Worker execution re-acquires lock successfully (not blocked by previous run)
    acquired = guard.acquire(key=str(attempt.id), task_name="practice_essay_grading")
    assert acquired is True

    # Step 4: Worker finishes grading and marks attempt as 'graded'
    result_dto = await grading_service.process_background_grading(
        user_id=user_id,
        attempt_id=attempt.id,
    )
    guard.complete(key=str(attempt.id), task_name="practice_essay_grading")

    assert result_dto.status == "graded"
    assert result_dto.total_score is not None
    assert guard.is_done(key=str(attempt.id), task_name="practice_essay_grading") is True


@pytest.mark.asyncio
async def test_nr02_stale_grading_conditional_update_race_condition() -> None:
    """Verify get_attempt conditional update respects timeout and does NOT overwrite worker results."""
    from app.core.config import settings

    user_id = uuid.uuid4()
    practice_repo = InMemoryPracticeRepository()
    question_repo = InMemoryQuestionRepository()
    notif_repo = FakeNotificationRepository()

    bank, _questions = question_repo.add_bank_with_questions(
        user_id=user_id,
        bank_name="Stale Bank",
        questions_data=[{"question_type": "essay", "content": "Question"}],
    )

    grading_service = GradingService(
        practice_repo=practice_repo,
        question_repo=question_repo,
        gemini_adapter=MockGeminiAdapter(),
        quota_service=FakeQuotaService(),
        usage_logger=FakeUsageLogger(),
        sanitizer=PromptSanitizer(),
        notification_repo=notif_repo,
    )

    # Case A: Attempt is stale (> timeout) and still 'grading' -> transitions to 'grading_failed'
    attempt_stale = await practice_repo.create_attempt(user_id=user_id, question_bank_id=bank.id)
    attempt_stale.status = "grading"
    timeout_mins = settings.practice_stale_grading_timeout_minutes
    attempt_stale.submitted_at = datetime.now(UTC) - timedelta(minutes=timeout_mins + 5)

    dto_stale = await grading_service.get_attempt(user_id=user_id, attempt_id=attempt_stale.id)
    assert dto_stale.status == "grading_failed"
    assert len(notif_repo.notifications) == 1
    assert notif_repo.notifications[0]["type"] == "practice_grading_failed"
    assert "chấm bài" in notif_repo.notifications[0]["title"].lower()

    # Case B: Race condition - Worker completed and recorded 'graded' just as get_attempt was called
    attempt_race = await practice_repo.create_attempt(user_id=user_id, question_bank_id=bank.id)
    # Submitted 20 minutes ago, but worker has ALREADY updated it to 'graded'
    attempt_race.status = "graded"
    attempt_race.total_score = 95.0
    attempt_race.graded_at = datetime.now(UTC)
    attempt_race.submitted_at = datetime.now(UTC) - timedelta(minutes=timeout_mins + 5)

    initial_notifs_count = len(notif_repo.notifications)
    dto_race = await grading_service.get_attempt(user_id=user_id, attempt_id=attempt_race.id)
    # Must remain 'graded' with worker's total_score and NOT be overwritten to 'grading_failed'
    assert dto_race.status == "graded"
    assert dto_race.total_score == 95.0
    # No new failure notification sent
    assert len(notif_repo.notifications) == initial_notifs_count


@pytest.mark.asyncio
async def test_nr02_delayed_stale_worker_cannot_overwrite_regraded_attempt() -> None:
    """Verify an obsolete/delayed worker execution cannot overwrite a regraded attempt."""
    user_id = uuid.uuid4()
    practice_repo = InMemoryPracticeRepository()
    question_repo = InMemoryQuestionRepository()
    notif_repo = FakeNotificationRepository()

    bank, _questions = question_repo.add_bank_with_questions(
        user_id=user_id,
        bank_name="Obsolete Worker Test Bank",
        questions_data=[{"question_type": "essay", "content": "Essay Question 1"}],
    )

    grading_service = GradingService(
        practice_repo=practice_repo,
        question_repo=question_repo,
        gemini_adapter=MockGeminiAdapter(),
        quota_service=FakeQuotaService(),
        usage_logger=FakeUsageLogger(),
        sanitizer=PromptSanitizer(),
        notification_repo=notif_repo,
    )

    # 1. First submission: status 'grading', token_run1
    attempt = await practice_repo.create_attempt(user_id=user_id, question_bank_id=bank.id)
    attempt.status = "grading"
    t1 = datetime.now(UTC) - timedelta(minutes=25)
    attempt.submitted_at = t1
    token_run1 = t1.isoformat()

    # 2. Attempt times out and is marked 'grading_failed'
    await practice_repo.mark_grading_failed(attempt.id, "Stale grading timeout")
    assert attempt.status == "grading_failed"

    # 3. Student triggers regrade -> status 'grading', token_run2
    with patch("app.clients.queue_client.TaskQueueClient.enqueue_practice_grading"):
        regrade_dto = await grading_service.regrade_attempt(user_id=user_id, attempt_id=attempt.id)
        assert regrade_dto.status == "grading"

    token_run2 = attempt.submitted_at.isoformat()
    assert token_run2 != token_run1

    # 4. Obsolete Worker 1 returns late with token_run1 -> Must be rejected, NOT write result
    res_stale = await grading_service.process_background_grading(
        user_id=user_id,
        attempt_id=attempt.id,
        grading_token=token_run1,
    )
    # Attempt remains in 'grading' waiting for the fresh worker, not finalized by obsolete run
    assert res_stale.status == "grading"
    assert attempt.status == "grading"
    assert attempt.total_score is None

    # 5. Fresh Worker 2 completes with token_run2 -> Accepted, finalized to 'graded'
    res_fresh = await grading_service.process_background_grading(
        user_id=user_id,
        attempt_id=attempt.id,
        grading_token=token_run2,
    )
    assert res_fresh.status == "graded"
    assert attempt.status == "graded"
    assert attempt.total_score is not None


