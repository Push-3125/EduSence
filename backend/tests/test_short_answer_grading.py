"""Comprehensive tests for Short-Answer Question Grading (TASK-SHORT-ANSWER-GRADING).

Verifies:
1. Exact string matching (deterministic) for short answers with case-insensitivity,
   whitespace trimming, and trailing punctuation normalization.
2. Candidate delimiter support (e.g., 'MVC; Model View Controller').
3. Empty short answers returning 0.0 points with deterministic guard.
4. Semantic AI evaluation via Gemini for conceptual short answers (force_sync=True and async Celery).
5. Mixed practice attempts (MCQ, Short Answer, Essay).
6. Background regrade via process_background_grading for short answers.
"""

from __future__ import annotations

import uuid
from typing import Any
import pytest

from app.services.grading_service import (
    AnswerSubmissionDTO,
    AttemptResultDTO,
    EssayGradingResult,
    GradingService,
    RubricCriterionGrade,
)
from app.services.sanitizer import PromptSanitizer
from tests.test_essay_grading import (
    FakePracticeRepository,
    FakeQuestionRepository,
    MockGeminiAdapter,
    MockQuotaService,
    MockUsageLogger,
)


@pytest.fixture
def fake_practice_repo() -> FakePracticeRepository:
    return FakePracticeRepository()


@pytest.fixture
def fake_question_repo() -> FakeQuestionRepository:
    return FakeQuestionRepository()


@pytest.fixture
def mock_gemini() -> MockGeminiAdapter:
    return MockGeminiAdapter()


@pytest.fixture
def mock_quota() -> MockQuotaService:
    return MockQuotaService()


@pytest.fixture
def mock_usage() -> MockUsageLogger:
    return MockUsageLogger()


@pytest.fixture
def real_sanitizer() -> PromptSanitizer:
    return PromptSanitizer()


@pytest.fixture
def grading_service(
    fake_practice_repo: FakePracticeRepository,
    fake_question_repo: FakeQuestionRepository,
    mock_gemini: MockGeminiAdapter,
    mock_quota: MockQuotaService,
    mock_usage: MockUsageLogger,
    real_sanitizer: PromptSanitizer,
) -> GradingService:
    return GradingService(
        practice_repo=fake_practice_repo,
        question_repo=fake_question_repo,
        gemini_adapter=mock_gemini,
        quota_service=mock_quota,
        usage_logger=mock_usage,
        sanitizer=real_sanitizer,
    )


@pytest.mark.asyncio
async def test_short_answer_deterministic_exact_match(
    grading_service: GradingService,
    fake_practice_repo: FakePracticeRepository,
    fake_question_repo: FakeQuestionRepository,
) -> None:
    """Short answer matching reference answer deterministically receives full score."""
    user_id = uuid.uuid4()
    bank = await fake_question_repo.create_bank(user_id=user_id, name="Software Architecture Quiz")
    questions = await fake_question_repo.add_questions(
        bank.id,
        [
            {
                "question_type": "short_answer",
                "content": "Mô hình kiến trúc nào chia ứng dụng thành 3 thành phần Model, View và Controller?",
                "options": None,
                "correct_answer": "Model-View-Controller; MVC",
                "explanation": "MVC là mô hình phổ biến trong phát triển phần mềm giao diện người dùng.",
            },
        ],
    )

    attempt = await fake_practice_repo.create_attempt(
        user_id=user_id, question_bank_id=bank.id, max_score=10.0
    )
    attempt.bank = bank

    # Student submits "  mvc.  " -> normalized to "mvc", matches candidate "MVC"
    answers = [
        AnswerSubmissionDTO(question_id=questions[0].id, answer_text="  mvc.  "),
    ]

    result: AttemptResultDTO = await grading_service.grade_attempt(
        user_id=user_id, attempt_id=attempt.id, answers=answers, force_sync=True
    )

    assert result.status == "graded"
    assert result.total_score == 10.0
    assert len(result.results) == 1
    r = result.results[0]
    assert r.score == 10.0
    assert r.max_score == 10.0
    assert r.grader_model == "deterministic_short_answer_evaluator"
    assert "Chính xác" in (r.feedback or "")


@pytest.mark.asyncio
async def test_short_answer_empty_submission(
    grading_service: GradingService,
    fake_practice_repo: FakePracticeRepository,
    fake_question_repo: FakeQuestionRepository,
) -> None:
    """Empty short answer gets 0.0 points with informative feedback without calling AI."""
    user_id = uuid.uuid4()
    bank = await fake_question_repo.create_bank(user_id=user_id, name="Philosophy Quiz")
    questions = await fake_question_repo.add_questions(
        bank.id,
        [
            {
                "question_type": "short_answer",
                "content": "Tư tưởng Hồ Chí Minh là kết quả của sự vận dụng và phát triển sáng tạo yếu tố nào?",
                "options": None,
                "correct_answer": "Chủ nghĩa Mác - Lênin",
                "explanation": "Vận dụng sáng tạo chủ nghĩa Mác - Lênin vào điều kiện cụ thể của Việt Nam.",
            },
        ],
    )

    attempt = await fake_practice_repo.create_attempt(
        user_id=user_id, question_bank_id=bank.id, max_score=10.0
    )
    attempt.bank = bank

    answers = [
        AnswerSubmissionDTO(question_id=questions[0].id, answer_text="   "),
    ]

    result: AttemptResultDTO = await grading_service.grade_attempt(
        user_id=user_id, attempt_id=attempt.id, answers=answers, force_sync=True
    )

    assert result.status == "graded"
    assert result.total_score == 0.0
    assert len(result.results) == 1
    r = result.results[0]
    assert r.score == 0.0
    assert r.grader_model == "deterministic_empty_short_answer_guard"
    assert "Bạn chưa nhập câu trả lời cho câu hỏi ngắn này" in (r.feedback or "")


@pytest.mark.asyncio
async def test_short_answer_semantic_ai_evaluation(
    grading_service: GradingService,
    fake_practice_repo: FakePracticeRepository,
    fake_question_repo: FakeQuestionRepository,
) -> None:
    """Non-exact short answer is evaluated semantically via Gemini adapter."""
    user_id = uuid.uuid4()
    bank = await fake_question_repo.create_bank(user_id=user_id, name="History Quiz")
    questions = await fake_question_repo.add_questions(
        bank.id,
        [
            {
                "question_type": "short_answer",
                "content": "Giải thích ngắn gọn ý nghĩa của Đại hội Đại biểu toàn quốc lần thứ XI đối với định nghĩa Tư tưởng Hồ Chí Minh.",
                "options": None,
                "correct_answer": "Đại hội XI đã hoàn thiện định nghĩa toàn diện và sâu sắc về bản chất cách mạng, khoa học của Tư tưởng Hồ Chí Minh.",
                "explanation": "Văn kiện Đại hội XI khẳng định Tư tưởng Hồ Chí Minh là hệ thống quan điểm toàn diện và sâu sắc.",
            },
        ],
    )

    attempt = await fake_practice_repo.create_attempt(
        user_id=user_id, question_bank_id=bank.id, max_score=10.0
    )
    attempt.bank = bank

    # Student provides a conceptual explanation (not exact string match)
    answers = [
        AnswerSubmissionDTO(
            question_id=questions[0].id,
            answer_text="Đại hội 11 đã bổ sung và hoàn chỉnh bản chất khoa học cũng như tính cách mạng của tư tưởng Bác.",
        ),
    ]

    result: AttemptResultDTO = await grading_service.grade_attempt(
        user_id=user_id, attempt_id=attempt.id, answers=answers, force_sync=True
    )

    assert result.status == "graded"
    assert len(result.results) == 1
    r = result.results[0]
    # Check that score was evaluated by AI (Mock returns mock score around 9.0)
    assert r.score is not None
    assert r.score > 0.0
    assert r.grader_model == grading_service.gemini_adapter.model
    assert r.rubric_breakdown is not None
    assert len(r.rubric_breakdown) > 0


@pytest.mark.asyncio
async def test_mixed_quiz_attempt_scoring_with_short_answer(
    grading_service: GradingService,
    fake_practice_repo: FakePracticeRepository,
    fake_question_repo: FakeQuestionRepository,
) -> None:
    """Quiz containing multiple_choice, short_answer, and essay correctly scores all types."""
    user_id = uuid.uuid4()
    bank = await fake_question_repo.create_bank(user_id=user_id, name="Comprehensive Exam")
    questions = await fake_question_repo.add_questions(
        bank.id,
        [
            # Q1: Multiple choice
            {
                "question_type": "multiple_choice",
                "content": "HTTP Status Code nào biểu thị tài nguyên được tạo thành công?",
                "options": ["200 OK", "201 Created", "400 Bad Request", "500 Server Error"],
                "correct_answer": "201 Created",
                "explanation": "201 Created là mã thành công khi POST tạo mới tài nguyên.",
            },
            # Q2: Short answer (exact match)
            {
                "question_type": "short_answer",
                "content": "Giao thức truyền tải siêu văn bản bảo mật viết tắt là gì?",
                "options": None,
                "correct_answer": "HTTPS",
                "explanation": "Hypertext Transfer Protocol Secure.",
            },
            # Q3: Essay
            {
                "question_type": "essay",
                "content": "Phân tích ưu và nhược điểm của kiến trúc Microservices so với Monolith.",
                "options": None,
                "correct_answer": "Microservices giúp mở rộng độc lập nhưng tăng độ phức tạp vận hành.",
                "explanation": "So sánh tính độc lập, khả năng mở rộng, độ trễ mạng và phân tán dữ liệu.",
            },
        ],
    )

    attempt = await fake_practice_repo.create_attempt(
        user_id=user_id, question_bank_id=bank.id, max_score=30.0
    )
    attempt.bank = bank

    answers = [
        AnswerSubmissionDTO(question_id=questions[0].id, answer_text="201 Created"),
        AnswerSubmissionDTO(question_id=questions[1].id, answer_text="https"),
        AnswerSubmissionDTO(
            question_id=questions[2].id,
            answer_text="Microservices cho phép deploy độc lập các dịch vụ nhưng cần quản lý mạng phức tạp hơn.",
        ),
    ]

    result: AttemptResultDTO = await grading_service.grade_attempt(
        user_id=user_id, attempt_id=attempt.id, answers=answers, force_sync=True
    )

    assert result.status == "graded"
    assert result.max_score == 30.0
    assert len(result.results) == 3

    # Q1: MCQ (10 pts)
    assert result.results[0].score == 10.0
    assert result.results[0].grader_model == "deterministic_mcq_evaluator"

    # Q2: Short Answer (10 pts)
    assert result.results[1].score == 10.0
    assert result.results[1].grader_model == "deterministic_short_answer_evaluator"

    # Q3: Essay (evaluated by AI)
    assert result.results[2].score is not None
    assert result.results[2].score > 0.0
    assert result.results[2].grader_model == grading_service.gemini_adapter.model


@pytest.mark.asyncio
async def test_process_background_grading_handles_short_answer(
    grading_service: GradingService,
    fake_practice_repo: FakePracticeRepository,
    fake_question_repo: FakeQuestionRepository,
) -> None:
    """Celery background grading properly evaluates short_answer questions."""
    user_id = uuid.uuid4()
    bank = await fake_question_repo.create_bank(user_id=user_id, name="Celery Background Quiz")
    questions = await fake_question_repo.add_questions(
        bank.id,
        [
            {
                "question_type": "short_answer",
                "content": "Khái niệm ACID trong cơ sở dữ liệu bao gồm những thuộc tính nào?",
                "options": None,
                "correct_answer": "Atomicity, Consistency, Isolation, Durability",
                "explanation": "Tính nguyên tố, nhất quán, cô lập và bền vững.",
            },
        ],
    )

    attempt = await fake_practice_repo.create_attempt(
        user_id=user_id, question_bank_id=bank.id, max_score=10.0
    )
    attempt.bank = bank

    # 1. Submit asynchronously (force_sync=False)
    answers = [
        AnswerSubmissionDTO(
            question_id=questions[0].id,
            answer_text="Bao gồm nguyên tố, nhất quán, độc lập và độ bền.",
        ),
    ]

    pending_result = await grading_service.grade_attempt(
        user_id=user_id, attempt_id=attempt.id, answers=answers, force_sync=False
    )

    assert pending_result.status == "grading"
    assert pending_result.results[0].grader_model == "pending_celery_ai_grader"

    # 2. Simulate Celery background worker executing process_background_grading
    final_result = await grading_service.process_background_grading(
        user_id=user_id,
        attempt_id=attempt.id,
        plan_code="free",
    )

    assert final_result.status == "graded"
    assert final_result.results[0].score is not None
    assert final_result.results[0].score > 0.0
    assert final_result.results[0].grader_model == grading_service.gemini_adapter.model
    assert "Loại câu hỏi không được hỗ trợ" not in (final_result.results[0].feedback or "")
