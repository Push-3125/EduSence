"""Tests for Global Pool ('Lấy 1 nuôi nhiều') Delta AI Generation & Personal Question Bank API."""

from __future__ import annotations

import sys
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import pytest
from httpx import ASGITransport, AsyncClient

from app.api.v1.question_banks import router as qb_router
from app.core.security import create_access_token, hash_password
from app.main import app
from app.repositories.chapter_repo import CourseChapter
from app.repositories.course_repo import Course
from app.repositories.document_repo import Document
from app.repositories.question_repo import Question, QuestionBank, QuestionRepository
from app.repositories.user_repo import Role, User, UserProfile, UserRepository, get_user_repo
from app.services.practice_service import PracticeService, StartAttemptDTO, get_practice_service
from app.services.question_generation_service import (
    GeneratedQuestionItem,
    GeneratedQuestionSet,
    PersonalQuestionBankItemDTO,
    QuestionGenerationService,
    QuestionNotFoundError,
    get_question_service,
)
from app.services.sanitizer import get_prompt_sanitizer

if not any(getattr(route, "path", "").startswith("/api/v1/question-bank") for route in app.routes):
    app.include_router(qb_router)


class FakeUserRepo(UserRepository):
    def __init__(self) -> None:
        self.users: dict[uuid.UUID, User] = {}
        self.role = Role(
            id=uuid.uuid4(),
            name="student",
            description="Student",
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        return self.users.get(user_id)

    async def create_test_user(self, email: str) -> User:
        uid = uuid.uuid4()
        now = datetime.now(UTC)
        u = User(
            id=uid,
            email=email,
            password_hash=hash_password("ValidPass123!"),
            is_active=True,
            is_email_verified=True,
            current_plan_code="free",
            created_at=now,
            updated_at=now,
        )
        u.roles = [self.role]
        u.profile = UserProfile(user_id=uid, full_name="Student", created_at=now, updated_at=now)
        self.users[uid] = u
        return u


def _make_question(
    *,
    q_id: uuid.UUID | None = None,
    bank_id: uuid.UUID,
    course_id: uuid.UUID,
    chapter_id: uuid.UUID | None,
    created_by: uuid.UUID,
    q_type: str = "multiple_choice",
    difficulty: str = "medium",
    content: str = "Sample question?",
    is_visible: bool = True,
) -> Question:
    now = datetime.now(UTC)
    return Question(
        id=q_id or uuid.uuid4(),
        question_bank_id=bank_id,
        course_id=course_id,
        chapter_id=chapter_id,
        question_type=q_type,
        content=content,
        options=["A", "B", "C", "D"] if q_type == "multiple_choice" else None,
        correct_answer="A" if q_type == "multiple_choice" else "Answer",
        explanation="Detailed explanation",
        difficulty=difficulty,
        taxonomy_level="comprehension",
        chapter_index=1,
        chapter_name="Chương 1",
        created_by=created_by,
        is_visible_to_creator=is_visible,
        usage_count=1,
        created_at=now,
        updated_at=now,
    )


def _auth_headers(user_id: uuid.UUID) -> dict[str, str]:
    token = create_access_token(subject=str(user_id), expires_delta=timedelta(hours=1))
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_delta_generation_zero_ai_when_pool_is_sufficient() -> None:
    """When Global Pool already has N matching questions, return immediately with 0 AI calls."""
    user_id = uuid.uuid4()
    other_user_id = uuid.uuid4()
    course_id = uuid.uuid4()
    chapter_id = uuid.uuid4()
    other_bank_id = uuid.uuid4()

    pooled_questions = [
        _make_question(
            bank_id=other_bank_id,
            course_id=course_id,
            chapter_id=chapter_id,
            created_by=other_user_id,
            content=f"Pooled MC {i}",
        )
        for i in range(3)
    ]

    mock_course = MagicMock(spec=Course)
    mock_course.id = course_id
    mock_course.name = "Software Process"
    mock_course.course_code = "CMU 433"
    course_repo = MagicMock()
    course_repo.get_by_id = AsyncMock(return_value=mock_course)

    mock_chap = MagicMock(spec=CourseChapter)
    mock_chap.id = chapter_id
    mock_chap.chapter_index = 1
    mock_chap.title = "Tổng quan"
    mock_chap.is_edited = False
    mock_chap.detailed_summary = None
    chapter_repo = MagicMock()
    chapter_repo.list_by_course = AsyncMock(return_value=[mock_chap])

    created_bank_id = uuid.uuid4()
    created_bank = MagicMock(spec=QuestionBank)
    created_bank.id = created_bank_id
    created_bank.user_id = user_id
    created_bank.course_id = course_id
    created_bank.document_id = None
    created_bank.name = "[Software Process] Đề luyện tập (3 câu)"
    created_bank.description = "From pool"
    created_bank.bank_type = "custom"
    created_bank.preset_type = None
    created_bank.chapter_index = 1
    created_bank.chapter_name = "Tổng quan"
    created_bank.effective_questions = pooled_questions
    created_bank.questions = pooled_questions
    created_bank.created_at = datetime.now(UTC)
    created_bank.updated_at = datetime.now(UTC)

    question_repo = MagicMock(spec=QuestionRepository)
    question_repo.get_recently_answered_question_ids = AsyncMock(return_value=[])
    question_repo.query_global_pool = AsyncMock(return_value=pooled_questions)
    question_repo.create_bank = AsyncMock(return_value=created_bank)
    question_repo.attach_questions_to_bank = AsyncMock()
    question_repo.increment_usage_count = AsyncMock()
    question_repo.get_bank = AsyncMock(return_value=created_bank)

    gemini_adapter = MagicMock()
    gemini_adapter.agenerate_structured = AsyncMock()

    service = QuestionGenerationService(
        question_repo=question_repo,
        document_repo=MagicMock(),
        chunk_repo=MagicMock(),
        gemini_adapter=gemini_adapter,
        usage_logger=MagicMock(),
        quota_service=MagicMock(),
        sanitizer=get_prompt_sanitizer(),
        course_repo=course_repo,
        chapter_repo=chapter_repo,
    )

    dto = await service.generate_custom_question_bank(
        user_id=user_id,
        course_id=course_id,
        chapter_ids=[chapter_id],
        num_multiple_choice=3,
        num_short_answer=0,
        num_essay=0,
        difficulty="medium",
    )

    gemini_adapter.agenerate_structured.assert_not_called()
    question_repo.attach_questions_to_bank.assert_awaited_once()
    question_repo.increment_usage_count.assert_awaited_once_with([q.id for q in pooled_questions])
    assert len(dto.questions) == 3


@pytest.mark.asyncio
async def test_delta_generation_calls_ai_only_for_missing_questions() -> None:
    """When pool has K=2 and user requests N=5, AI is prompted for only N-K=3 questions."""
    user_id = uuid.uuid4()
    course_id = uuid.uuid4()
    chapter_id = uuid.uuid4()
    doc_id = uuid.uuid4()

    pooled_2 = [
        _make_question(
            bank_id=uuid.uuid4(),
            course_id=course_id,
            chapter_id=chapter_id,
            created_by=uuid.uuid4(),
            content=f"Pooled {i}",
        )
        for i in range(2)
    ]
    new_3 = [
        _make_question(
            bank_id=uuid.uuid4(),
            course_id=course_id,
            chapter_id=chapter_id,
            created_by=user_id,
            content=f"AI New {i}",
        )
        for i in range(3)
    ]

    mock_course = MagicMock(spec=Course)
    mock_course.id = course_id
    mock_course.name = "Software Process"
    mock_course.course_code = "CMU 433"
    course_repo = MagicMock()
    course_repo.get_by_id = AsyncMock(return_value=mock_course)
    course_repo.increment_question_generation_count = AsyncMock()

    mock_chap = MagicMock(spec=CourseChapter)
    mock_chap.id = chapter_id
    mock_chap.chapter_index = 1
    mock_chap.title = "Tổng quan"
    mock_chap.source_document_id = doc_id
    mock_chap.start_chunk_index = 0
    mock_chap.end_chunk_index = 5
    mock_chap.is_edited = False
    mock_chap.detailed_summary = None
    chapter_repo = MagicMock()
    chapter_repo.list_by_course = AsyncMock(return_value=[mock_chap])

    mock_doc = MagicMock(spec=Document)
    mock_doc.id = doc_id
    mock_doc.title = "Lecture 1"
    doc_repo = MagicMock()
    doc_repo.list_documents = AsyncMock(return_value=([mock_doc], 1))

    mock_chunk = MagicMock()
    mock_chunk.chunk_index = 0
    mock_chunk.content = "Nội dung quy trình phần mềm."
    chunk_repo = MagicMock()
    chunk_repo.get_text_chunks_by_document = AsyncMock(return_value=[mock_chunk])

    created_bank = MagicMock(spec=QuestionBank)
    created_bank.id = uuid.uuid4()
    created_bank.user_id = user_id
    created_bank.course_id = course_id
    created_bank.document_id = doc_id
    created_bank.name = "Đề hỗn hợp"
    created_bank.description = "5 câu"
    created_bank.bank_type = "custom"
    created_bank.preset_type = None
    created_bank.chapter_index = 1
    created_bank.chapter_name = "Tổng quan"
    created_bank.effective_questions = pooled_2 + new_3
    created_bank.questions = pooled_2 + new_3
    created_bank.created_at = datetime.now(UTC)
    created_bank.updated_at = datetime.now(UTC)

    question_repo = MagicMock(spec=QuestionRepository)
    question_repo.get_recently_answered_question_ids = AsyncMock(return_value=[])
    question_repo.query_global_pool = AsyncMock(return_value=pooled_2)
    question_repo.create_bank = AsyncMock(return_value=created_bank)
    question_repo.attach_questions_to_bank = AsyncMock()
    question_repo.increment_usage_count = AsyncMock()
    question_repo.add_questions = AsyncMock(return_value=new_3)
    question_repo.get_bank = AsyncMock(return_value=created_bank)
    question_repo.find_similar_question = AsyncMock(return_value=None)

    ai_items = [
        GeneratedQuestionItem(
            question_type="multiple_choice",
            content=f"AI Question {i}",
            options=["A", "B", "C", "D"],
            correct_answer="A",
            explanation="Exp",
            difficulty="medium",
            taxonomy_level="comprehension",
        )
        for i in range(3)
    ]
    gemini_adapter = MagicMock()
    gemini_adapter.model = "gemini-3.8-flash"
    gemini_adapter.agenerate_structured = AsyncMock(
        return_value=GeneratedQuestionSet(bank_name="Đề hỗn hợp", description="3 new", questions=ai_items)
    )

    quota_service = MagicMock()
    quota_service.reserve.return_value.__aenter__ = AsyncMock(return_value=AsyncMock())
    quota_service.reserve.return_value.__aexit__ = AsyncMock(return_value=False)

    usage_logger = MagicMock()
    usage_logger.log_ai_call = AsyncMock()

    emb_adapter = MagicMock()
    emb_adapter.aembed_batch = AsyncMock(
        return_value=[
            [1.0] + [0.0] * 767,
            [0.0, 1.0] + [0.0] * 766,
            [0.0, 0.0, 1.0] + [0.0] * 765,
        ]
    )

    service = QuestionGenerationService(
        question_repo=question_repo,
        document_repo=doc_repo,
        chunk_repo=chunk_repo,
        gemini_adapter=gemini_adapter,
        usage_logger=usage_logger,
        quota_service=quota_service,
        sanitizer=get_prompt_sanitizer(),
        course_repo=course_repo,
        embedding_adapter=emb_adapter,
        chapter_repo=chapter_repo,
    )

    dto = await service.generate_custom_question_bank(
        user_id=user_id,
        course_id=course_id,
        chapter_ids=[chapter_id],
        num_multiple_choice=5,
        num_short_answer=0,
        num_essay=0,
        difficulty="medium",
    )

    # Prompt must ask for 3 delta questions, not 5
    prompt_arg = gemini_adapter.agenerate_structured.await_args.kwargs["prompt"]
    assert "3 câu hỏi" in prompt_arg
    assert len(dto.questions) == 5
    added_payload = question_repo.add_questions.await_args.args[1]
    assert len(added_payload) == 3
    assert all(item["created_by"] == user_id for item in added_payload)
    assert all(item["is_visible_to_creator"] is True for item in added_payload)


@pytest.mark.asyncio
async def test_personal_question_bank_api_privacy_soft_delete_and_create_quiz() -> None:
    """Verify GET /question-bank, DELETE /question-bank/{id} soft-hide, and POST /question-bank/create-quiz."""
    user_repo = FakeUserRepo()
    student_a = await user_repo.create_test_user("a@edusense.test")
    student_b = await user_repo.create_test_user("b@edusense.test")

    q_a_id = uuid.uuid4()
    q_b_id = uuid.uuid4()
    course_id = uuid.uuid4()
    chapter_id = uuid.uuid4()

    personal_store: dict[uuid.UUID, dict[str, Any]] = {
        q_a_id: {
            "user_id": student_a.id,
            "visible": True,
            "dto": PersonalQuestionBankItemDTO(
                id=q_a_id,
                course_id=course_id,
                course_name="CMU 433",
                chapter_id=chapter_id,
                chapter_index=1,
                chapter_name="Tổng quan",
                question_type="multiple_choice",
                difficulty="medium",
                content="Câu hỏi của A?",
                options=["A", "B", "C", "D"],
                correct_answer="A",
                explanation="Giải thích của A",
                usage_count=2,
                created_at=datetime.now(UTC),
            ),
        },
        q_b_id: {
            "user_id": student_b.id,
            "visible": True,
            "dto": PersonalQuestionBankItemDTO(
                id=q_b_id,
                course_id=course_id,
                course_name="CMU 433",
                chapter_id=chapter_id,
                chapter_index=1,
                chapter_name="Tổng quan",
                question_type="multiple_choice",
                difficulty="hard",
                content="Câu hỏi của B?",
                options=["A", "B", "C", "D"],
                correct_answer="B",
                explanation="Giải thích của B",
                usage_count=1,
                created_at=datetime.now(UTC),
            ),
        },
    }

    mock_q_service = MagicMock(spec=QuestionGenerationService)

    async def _list_personal(user_id: uuid.UUID, **kwargs: Any):
        items = [
            entry["dto"]
            for entry in personal_store.values()
            if entry["user_id"] == user_id and entry["visible"] is True
        ]
        counts = {
            "all": len(items),
            "multiple_choice": sum(1 for i in items if i.question_type == "multiple_choice"),
            "short_answer": sum(1 for i in items if i.question_type == "short_answer"),
            "essay": sum(1 for i in items if i.question_type == "essay"),
        }
        return items, len(items), counts

    async def _soft_hide(user_id: uuid.UUID, question_id: uuid.UUID):
        entry = personal_store.get(question_id)
        if not entry or entry["user_id"] != user_id or not entry["visible"]:
            raise QuestionNotFoundError("Not found")
        entry["visible"] = False
        return True

    created_quiz_bank_id = uuid.uuid4()
    created_attempt_id = uuid.uuid4()

    async def _create_quiz(user_id: uuid.UUID, question_ids: list[uuid.UUID], title: str | None = None):
        from app.services.question_generation_service import QuestionBankDTO

        return QuestionBankDTO(
            id=created_quiz_bank_id,
            user_id=user_id,
            course_id=course_id,
            name="Đề tự chọn từ Ngân hàng (1 câu)",
            bank_type="custom",
            questions=[],
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )

    mock_q_service.list_personal_question_bank = AsyncMock(side_effect=_list_personal)
    mock_q_service.soft_hide_personal_question = AsyncMock(side_effect=_soft_hide)
    mock_q_service.create_quiz_from_personal_bank = AsyncMock(side_effect=_create_quiz)

    mock_practice_service = MagicMock(spec=PracticeService)
    mock_practice_service.start_attempt = AsyncMock(
        return_value=StartAttemptDTO(
            attempt_id=created_attempt_id,
            bank_id=created_quiz_bank_id,
            bank_name="Đề tự chọn",
            status="in_progress",
            started_at=datetime.now(UTC),
            max_score=10.0,
            question_count=1,
        )
    )

    app.dependency_overrides[get_user_repo] = lambda: user_repo
    app.dependency_overrides[get_question_service] = lambda: mock_q_service
    app.dependency_overrides[get_practice_service] = lambda: mock_practice_service

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            # 1. Student A only sees Student A's question with correct_answer & explanation
            res_a = await ac.get("/api/v1/question-bank", headers=_auth_headers(student_a.id))
            assert res_a.status_code == 200
            items_a = res_a.json()["data"]["items"]
            assert len(items_a) == 1
            assert items_a[0]["id"] == str(q_a_id)
            assert items_a[0]["correct_answer"] == "A"
            assert items_a[0]["explanation"] == "Giải thích của A"

            # 2. Student A can create a quiz from selected question IDs
            res_quiz = await ac.post(
                "/api/v1/question-bank/create-quiz",
                json={"question_ids": [str(q_a_id)]},
                headers=_auth_headers(student_a.id),
            )
            assert res_quiz.status_code == 201
            assert res_quiz.json()["data"]["bank"]["id"] == str(created_quiz_bank_id)
            assert res_quiz.json()["data"]["attempt_id"] == str(created_attempt_id)

            # 3. Student A cannot soft-delete Student B's question
            res_del_b = await ac.delete(
                f"/api/v1/question-bank/{q_b_id}",
                headers=_auth_headers(student_a.id),
            )
            assert res_del_b.status_code == 404

            # 4. Student A soft-deletes own question -> hidden from GET /question-bank
            res_del_a = await ac.delete(
                f"/api/v1/question-bank/{q_a_id}",
                headers=_auth_headers(student_a.id),
            )
            assert res_del_a.status_code == 200

            res_a_after = await ac.get("/api/v1/question-bank", headers=_auth_headers(student_a.id))
            assert res_a_after.status_code == 200
            assert res_a_after.json()["data"]["total"] == 0
    finally:
        app.dependency_overrides.clear()
