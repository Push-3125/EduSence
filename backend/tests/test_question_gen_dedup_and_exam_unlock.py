"""Unit tests for T-H09: non-destructive bank creation, E5 dedup + deficit regen (12->12),
tenant-isolated global pool (QĐ #7), <=30 cap, weakness_70_30, edited chapter bypass,
midterm unlocked & final QĐ #1 unlock gate.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.api.v1.question_banks import GenerateCustomQuestionsRequest
from app.services.practice_service import ExamLockedError, PracticeService
from app.services.question_generation_service import (
    GeneratedQuestionItem,
    GeneratedQuestionSet,
    InvalidQuestionConfigError,
    QuestionGenerationService,
)
from app.services.sanitizer import PromptSanitizer


def test_request_schema_caps_total_questions_at_30() -> None:
    """Audit #21: Total requested questions > 30 must fail Pydantic validation."""
    with pytest.raises(Exception, match="30"):
        GenerateCustomQuestionsRequest(
            course_id=uuid.uuid4(),
            num_multiple_choice=25,
            num_short_answer=10,
            num_essay=0,
        )
    valid = GenerateCustomQuestionsRequest(
        course_id=uuid.uuid4(),
        num_multiple_choice=20,
        num_short_answer=8,
        num_essay=2,
        mode="weakness_70_30",
    )
    assert valid.mode == "weakness_70_30"


def test_calibrated_e5_semantic_near_duplicate_avoids_false_drops() -> None:
    """Fixes 12->9 bug: distinct same-course questions at 0.89 cosine with low lexical overlap are kept."""
    fn = QuestionGenerationService._is_semantic_near_duplicate
    q1 = QuestionGenerationService._normalize_question_text("Ai chịu trách nhiệm quản lý Product Backlog trong Scrum?")
    q2 = QuestionGenerationService._normalize_question_text("Độ dài tiêu chuẩn của một vòng lặp Sprint kéo dài bao lâu?")  # noqa: E501
    # Same-course distinct Vietnamese questions often score 0.88-0.90 on E5
    assert fn(0.895, q1, q2, 0.88) is False

    # Genuine paraphrase with overlapping terms at 0.90 is caught
    q1_dup = QuestionGenerationService._normalize_question_text("Trong Scrum ai là người chịu trách nhiệm quản lý Product Backlog?")  # noqa: E501
    assert fn(0.90, q1, q1_dup, 0.88) is True

    # Unconditional semantic duplicate >= 0.94 is caught even with lower lexical overlap
    assert fn(0.95, q1, q2, 0.88) is True


@pytest.mark.asyncio
async def test_resolve_or_create_bank_preserves_old_banks_by_default_audit_8() -> None:
    """Audit #8: Default allow_duplicate=True never calls clear_bank_questions on old banks."""
    q_repo = MagicMock()
    q_repo.find_duplicate_bank = AsyncMock()
    q_repo.clear_bank_questions = AsyncMock(side_effect=AssertionError("Must NOT wipe old bank questions!"))
    created_bank = SimpleNamespace(id=uuid.uuid4())
    q_repo.create_bank = AsyncMock(return_value=created_bank)

    svc = QuestionGenerationService(
        question_repo=q_repo,
        document_repo=MagicMock(),
        chunk_repo=MagicMock(),
        gemini_adapter=MagicMock(),
        usage_logger=MagicMock(),
        quota_service=MagicMock(),
        sanitizer=PromptSanitizer(),
    )
    bank = await svc._resolve_or_create_bank(
        user_id=uuid.uuid4(),
        name="Chương 1",
        description="Desc",
        course_id=uuid.uuid4(),
        document_id=None,
        bank_type="chapter",
    )
    assert bank.id == created_bank.id
    q_repo.clear_bank_questions.assert_not_awaited()


@pytest.mark.asyncio
async def test_edited_chapter_bypasses_pool_and_deficit_regen_delivers_exact_12() -> None:
    """Audit #22 + 12->9 fix: Edited chapter skips stale pool; deficit regen fills dropped MCQ so 12/12 returned."""
    user_id = uuid.uuid4()
    course_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    ch1 = SimpleNamespace(
        id=uuid.uuid4(),
        course_id=course_id,
        chapter_index=1,
        title="Chương 1: Scrum",
        detailed_summary="BẢN_SỬA_TAY_SCRUM: Product Owner quản lý backlog, Sprint kéo dài 2 tuần.",
        is_edited=True,
        source_document_id=doc_id,
        start_chunk_index=0,
        end_chunk_index=1,
        key_topics=["Scrum"],
        key_concepts=[],
    )
    course = SimpleNamespace(id=course_id, user_id=user_id, name="SPQM", course_code="SE301", has_syllabus=False, syllabus_clos=[])  # noqa: E501
    doc = SimpleNamespace(id=doc_id, course_id=course_id, title="Slide 1", original_file_name="s1.pdf", status="embedded")  # noqa: E501

    q_repo = MagicMock()
    q_repo.query_global_pool = AsyncMock(side_effect=AssertionError("Edited chapter MUST bypass global pool!"))
    q_repo.create_bank = AsyncMock(return_value=SimpleNamespace(id=uuid.uuid4()))
    persisted_questions: list[dict] = []

    async def _add_questions(bank_id, questions_data):
        persisted_questions.extend(questions_data)
        return []

    q_repo.add_questions = AsyncMock(side_effect=_add_questions)
    q_repo.get_bank = AsyncMock(
        side_effect=lambda user_id, bank_id: SimpleNamespace(
            id=bank_id, user_id=user_id, course_id=course_id, document_id=doc_id,
            name="Test Bank", description="", bank_type="custom", preset_type=None,
            chapter_index=1, chapter_name="Chương 1: Scrum", status="ACTIVE",
            question_count=len(persisted_questions), source_type="custom",
            questions=[], effective_questions=[],
            created_at=datetime.now(UTC), updated_at=datetime.now(UTC),
        )
    )

    doc_repo = MagicMock()
    doc_repo.list_documents = AsyncMock(return_value=([doc], 1))
    chunk_repo = MagicMock()
    chunk_repo.get_text_chunks_by_chapter = AsyncMock(return_value=[])
    chunk_repo.get_text_chunks_by_document = AsyncMock(return_value=[SimpleNamespace(id=uuid.uuid4(), document_id=doc_id, chunk_index=0, page_number=1, content="Scrum framework overview")])  # noqa: E501
    course_repo = MagicMock()
    course_repo.get_by_id = AsyncMock(return_value=course)
    chapter_repo = MagicMock()
    chapter_repo.list_by_course = AsyncMock(return_value=[ch1])

    # First AI call returns 9 MCQs (1 duplicated intentionally -> 8 kept) + 2 SAs -> deficit = 2 MCQs
    first_qs = [
        GeneratedQuestionItem(question_type="multiple_choice", content=f"Câu hỏi trắc nghiệm độc lập số {i} về Scrum?", options=["A", "B", "C", "D"], correct_answer="A")  # noqa: E501
        for i in range(1, 9)
    ] + [
        GeneratedQuestionItem(question_type="multiple_choice", content="Câu hỏi trắc nghiệm độc lập số 1 về Scrum?", options=["A", "B", "C", "D"], correct_answer="A"),  # noqa: E501
        GeneratedQuestionItem(question_type="short_answer", content="Vai trò của Product Owner là gì?", correct_answer="Quản lý Product Backlog", accepted_synonyms=["quản lý backlog", "PO quản lý backlog"]),  # noqa: E501
        GeneratedQuestionItem(question_type="short_answer", content="Mỗi Sprint thường kéo dài bao lâu?", correct_answer="1 đến 4 tuần", accepted_synonyms=["1-4 tuần", "hai tuần"]),  # noqa: E501
    ]
    regen_qs = [
        GeneratedQuestionItem(question_type="multiple_choice", content="Câu bổ sung số 9 về Daily Standup?", options=["A", "B", "C", "D"], correct_answer="B"),  # noqa: E501
        GeneratedQuestionItem(question_type="multiple_choice", content="Câu bổ sung số 10 về Sprint Retrospective?", options=["A", "B", "C", "D"], correct_answer="C"),  # noqa: E501
    ]
    gemini = MagicMock()
    gemini.model = "deepseek-chat"
    gemini.agenerate_structured = AsyncMock(
        side_effect=[
            GeneratedQuestionSet(bank_name="Đề 12 câu", questions=first_qs),
            GeneratedQuestionSet(bank_name="Bổ sung", questions=regen_qs),
        ]
    )

    class _QuotaOk:
        def reserve(self, **kwargs):
            class _Ctx:
                async def __aenter__(self_inner): return None
                async def __aexit__(self_inner, *a): return False
            return _Ctx()

    usage_logger = MagicMock()
    usage_logger.log_ai_call = AsyncMock()

    svc = QuestionGenerationService(
        question_repo=q_repo,
        document_repo=doc_repo,
        chunk_repo=chunk_repo,
        gemini_adapter=gemini,
        usage_logger=usage_logger,
        quota_service=_QuotaOk(),  # type: ignore[arg-type]
        sanitizer=PromptSanitizer(),
        course_repo=course_repo,
        chapter_repo=chapter_repo,
    )

    with pytest.raises(InvalidQuestionConfigError):
        await svc.generate_custom_question_bank(user_id=user_id, course_id=course_id, num_multiple_choice=25, num_short_answer=10)  # noqa: E501

    await svc.generate_custom_question_bank(
        user_id=user_id,
        course_id=course_id,
        chapter_ids=[ch1.id],
        num_multiple_choice=10,
        num_short_answer=2,
        num_essay=0,
    )
    assert len(persisted_questions) == 12
    assert sum(1 for q in persisted_questions if q["question_type"] == "multiple_choice") == 10
    assert sum(1 for q in persisted_questions if q["question_type"] == "short_answer") == 2
    sa_with_syn = [q for q in persisted_questions if q["question_type"] == "short_answer" and q["accepted_synonyms"]]
    assert len(sa_with_syn) == 2
    q_repo.query_global_pool.assert_not_awaited()


@pytest.mark.asyncio
async def test_midterm_never_locked_and_final_enforces_qd1() -> None:
    """QĐ #1 (BS-06): midterm opens immediately; final requires 100% chapters summarized + final chapter exercise
    completed (including pending_regrade).
    """
    user_id = uuid.uuid4()
    course_id = uuid.uuid4()
    midterm_bank_id = uuid.uuid4()
    final_bank_id = uuid.uuid4()
    ch2_bank_id = uuid.uuid4()

    ch1 = SimpleNamespace(id=uuid.uuid4(), chapter_index=1, title="C1", status="ready", detailed_summary="Tóm tắt C1")
    ch2_pending = SimpleNamespace(id=uuid.uuid4(), chapter_index=2, title="C2", status="pending", detailed_summary="")
    ch2_ready = SimpleNamespace(id=ch2_pending.id, chapter_index=2, title="C2", status="ready", detailed_summary="Tóm tắt C2")  # noqa: E501

    midterm_bank = SimpleNamespace(id=midterm_bank_id, course_id=course_id, name="Bài ôn tập", preset_type="midterm", bank_type="course_preset", questions=[])  # noqa: E501
    final_bank = SimpleNamespace(id=final_bank_id, course_id=course_id, name="Bài tập tổng kết", preset_type="final", bank_type="course_preset", questions=[])  # noqa: E501
    ch2_bank = SimpleNamespace(id=ch2_bank_id, course_id=course_id, name="BT Chương 2", preset_type="chapter_review", bank_type="chapter", chapter_index=2)  # noqa: E501

    q_repo = MagicMock()
    q_repo.get_bank = AsyncMock(side_effect=lambda user_id, bank_id: midterm_bank if bank_id == midterm_bank_id else final_bank)  # noqa: E501
    q_repo.list_banks = AsyncMock(return_value=([ch2_bank, midterm_bank, final_bank], 3))

    p_repo = MagicMock()
    p_repo.list_attempts = AsyncMock(return_value=([], 0))
    p_repo.create_attempt = AsyncMock(return_value=SimpleNamespace(id=uuid.uuid4(), status="in_progress", started_at=datetime.now(UTC)))  # noqa: E501

    ch_repo = MagicMock()
    ch_repo.list_by_course = AsyncMock(return_value=[ch1, ch2_pending])

    svc = PracticeService(
        practice_repo=p_repo,
        question_repo=q_repo,
        grading_service=MagicMock(),
        storage_client=MagicMock(),
        chapter_repo=ch_repo,
    )

    # 1. Midterm ("Bài ôn tập") MUST open immediately even when chapters are unsummarized & 0 attempts
    mid_started = await svc.start_attempt(user_id=user_id, bank_id=midterm_bank_id)
    assert mid_started.bank_id == midterm_bank_id

    # 2. Final blocked when chapter 2 not summarized
    with pytest.raises(ExamLockedError, match="tóm tắt xong toàn bộ 2 chương"):
        await svc.start_attempt(user_id=user_id, bank_id=final_bank_id)

    # 3. All chapters summarized, but final chapter exercise not completed -> still locked
    ch_repo.list_by_course = AsyncMock(return_value=[ch1, ch2_ready])
    with pytest.raises(ExamLockedError, match="chương cuối cùng"):
        await svc.start_attempt(user_id=user_id, bank_id=final_bank_id)

    # 4. Final chapter exercise completed (even in 'pending_regrade') -> UNLOCKED!
    p_repo.list_attempts = AsyncMock(
        return_value=([SimpleNamespace(question_bank_id=ch2_bank_id, status="pending_regrade")], 1)
    )
    final_started = await svc.start_attempt(user_id=user_id, bank_id=final_bank_id)
    assert final_started.bank_id == final_bank_id
