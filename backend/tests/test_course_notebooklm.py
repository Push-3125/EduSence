"""Tests for Course NotebookLM features: Course summaries, chapter extraction, preset exam generation, and deduplication."""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.providers.gemini_adapter import GeminiRateLimitError
from app.repositories.course_repo import Course
from app.repositories.course_summary_repo import CourseSummary
from app.repositories.document_repo import Document
from app.repositories.question_repo import QuestionBank, QuestionRepository
from app.services.course_summary_service import CourseSummaryService, GeneratedCourseSummary
from app.services.question_generation_service import (
    GeneratedQuestionItem,
    GeneratedQuestionSet,
    QuestionGenerationService,
)
from app.services.quota_service import QuotaExceededError


@pytest.mark.asyncio
async def test_course_summary_generated_once_and_cached() -> None:
    """Ensure course summary adheres to 'Tóm tắt 1 lần duy nhất' unless force_refresh is True."""
    user_id = uuid.uuid4()
    course_id = uuid.uuid4()

    mock_course = MagicMock(spec=Course)
    mock_course.id = course_id
    mock_course.name = "Kiến trúc phần mềm"

    course_repo = MagicMock()
    course_repo.get_by_id = AsyncMock(return_value=mock_course)

    mock_existing_summary = MagicMock(spec=CourseSummary)
    mock_existing_summary.id = uuid.uuid4()
    mock_existing_summary.course_id = course_id
    mock_existing_summary.user_id = user_id
    mock_existing_summary.overview = "Existing summary content"
    mock_existing_summary.chapters = [{"chapter_index": 1, "title": "Chương 1", "description": "Desc"}]
    mock_existing_summary.key_concepts = [{"concept": "Microservices", "definition": "Arch style", "chapter_index": 1}]
    mock_existing_summary.status = "completed"
    mock_existing_summary.model_name = "test-model"
    mock_existing_summary.source_document_ids = []
    mock_existing_summary.created_at = datetime.now(UTC)
    mock_existing_summary.updated_at = datetime.now(UTC)

    summary_repo = MagicMock()
    summary_repo.get_by_course_id = AsyncMock(return_value=mock_existing_summary)

    gemini_adapter = MagicMock()
    gemini_adapter.agenerate_structured = AsyncMock()

    service = CourseSummaryService(
        course_repo=course_repo,
        document_repo=MagicMock(),
        chunk_repo=MagicMock(),
        summary_repo=summary_repo,
        gemini_adapter=gemini_adapter,
        usage_logger=MagicMock(),
        quota_service=MagicMock(),
        sanitizer=MagicMock(),
    )

    # 1. Calling without force_refresh returns cached summary without invoking Gemini
    dto = await service.generate_or_update_summary(
        user_id=user_id,
        course_id=course_id,
        force_refresh=False,
    )
    assert dto.overview == "Existing summary content"
    gemini_adapter.agenerate_structured.assert_not_called()


@pytest.mark.asyncio
async def test_generate_course_questions_preset_midterm() -> None:
    """Verify generating question bank with midterm preset produces expected bank configuration."""
    user_id = uuid.uuid4()
    course_id = uuid.uuid4()

    mock_course = MagicMock(spec=Course)
    mock_course.id = course_id
    mock_course.name = "Toán rời rạc"
    mock_course.question_generation_count = 0

    course_repo = MagicMock()
    course_repo.get_by_id = AsyncMock(return_value=mock_course)
    course_repo.increment_question_generation_count = AsyncMock(return_value=1)

    mock_doc = MagicMock(spec=Document)
    mock_doc.id = uuid.uuid4()
    mock_doc.title = "Giao_trinh_toan_roi_rac.pdf"

    doc_repo = MagicMock()
    doc_repo.list_documents = AsyncMock(return_value=([mock_doc], 1))

    chunk_repo = MagicMock()
    chunk_mock = MagicMock()
    chunk_mock.content = "Nội dung lý thuyết đồ thị và logic mệnh đề."
    chunk_repo.get_text_chunks_by_document = AsyncMock(return_value=[chunk_mock])

    created_bank_id = uuid.uuid4()
    mock_created_bank = MagicMock(spec=QuestionBank)
    mock_created_bank.id = created_bank_id
    mock_created_bank.user_id = user_id
    mock_created_bank.course_id = course_id
    mock_created_bank.document_id = None
    mock_created_bank.name = "[Toán rời rạc] Đề thi Giữa kỳ"
    mock_created_bank.description = "Đề thi 25 câu"
    mock_created_bank.bank_type = "course_preset"
    mock_created_bank.preset_type = "midterm"
    mock_created_bank.chapter_index = None
    mock_created_bank.chapter_name = None
    mock_created_bank.questions = []
    mock_created_bank.created_at = datetime.now(UTC)
    mock_created_bank.updated_at = datetime.now(UTC)

    question_repo = MagicMock()
    question_repo.create_bank = AsyncMock(return_value=mock_created_bank)
    question_repo.add_questions = AsyncMock()
    question_repo.get_bank = AsyncMock(return_value=mock_created_bank)

    # Mock Gemini returning 25 questions
    gen_items = [
        GeneratedQuestionItem(
            question_type="multiple_choice",
            content=f"Câu hỏi trắc nghiệm {i}",
            options=["A", "B", "C", "D"],
            correct_answer="A",
            explanation="Giải thích chuẩn",
            difficulty="medium",
            taxonomy_level="comprehension",
        )
        for i in range(25)
    ]
    mock_gen_set = GeneratedQuestionSet(
        bank_name="Đề thi Giữa kỳ",
        description="25 câu chuẩn",
        questions=gen_items,
    )

    gemini_adapter = MagicMock()
    gemini_adapter.model = "gemini-3.8-flash"
    gemini_adapter.agenerate_structured = AsyncMock(return_value=mock_gen_set)

    quota_service = MagicMock()
    quota_context = AsyncMock()
    quota_service.reserve.return_value.__aenter__ = AsyncMock(return_value=quota_context)
    quota_service.reserve.return_value.__aexit__ = AsyncMock()

    usage_logger = MagicMock()
    usage_logger.log_ai_call = AsyncMock()

    sanitizer = MagicMock()
    isolated_mock = MagicMock()
    isolated_mock.user_content = "Prompt"
    isolated_mock.system_instruction = "System"
    sanitizer.build_isolated_prompt = MagicMock(return_value=isolated_mock)

    service = QuestionGenerationService(
        question_repo=question_repo,
        document_repo=doc_repo,
        chunk_repo=chunk_repo,
        gemini_adapter=gemini_adapter,
        usage_logger=usage_logger,
        quota_service=quota_service,
        sanitizer=sanitizer,
        course_repo=course_repo,
    )

    bank_dto = await service.generate_questions_for_course(
        user_id=user_id,
        course_id=course_id,
        preset="midterm",
    )

    assert bank_dto.name == "[Toán rời rạc] Đề thi Giữa kỳ"
    assert bank_dto.preset_type == "midterm"
    course_repo.increment_question_generation_count.assert_called_once_with(
        course_id=course_id, user_id=user_id
    )


@pytest.mark.asyncio
async def test_course_summary_reraises_quota_and_rate_limit_and_logs_adapter_model() -> None:
    """Ensure QuotaExceededError/GeminiRateLimitError propagate instead of turning into 500."""
    user_id = uuid.uuid4()
    course_id = uuid.uuid4()

    mock_course = MagicMock(spec=Course)
    mock_course.id = course_id
    mock_course.name = "Mạng máy tính"

    course_repo = MagicMock()
    course_repo.get_by_id = AsyncMock(return_value=mock_course)

    mock_doc = MagicMock(spec=Document)
    mock_doc.id = uuid.uuid4()
    mock_doc.title = "Slides.pdf"

    doc_repo = MagicMock()
    doc_repo.list_documents = AsyncMock(return_value=([mock_doc], 1))

    chunk_repo = MagicMock()
    chunk_mock = MagicMock()
    chunk_mock.content = "TCP/IP và tầng vận chuyển."
    chunk_repo.get_text_chunks_by_document = AsyncMock(return_value=[chunk_mock])

    summary_repo = MagicMock()
    summary_repo.get_by_course_id = AsyncMock(return_value=None)

    mock_saved_summary = MagicMock(spec=CourseSummary)
    mock_saved_summary.id = uuid.uuid4()
    mock_saved_summary.course_id = course_id
    mock_saved_summary.user_id = user_id
    mock_saved_summary.overview = "Tổng quan"
    mock_saved_summary.chapters = []
    mock_saved_summary.key_concepts = []
    mock_saved_summary.status = "completed"
    mock_saved_summary.model_name = "gemini-3.8-flash"
    mock_saved_summary.source_document_ids = [mock_doc.id]
    mock_saved_summary.created_at = datetime.now(UTC)
    mock_saved_summary.updated_at = datetime.now(UTC)
    summary_repo.upsert_summary = AsyncMock(return_value=mock_saved_summary)

    quota_service = MagicMock()
    quota_service.reserve.return_value.__aenter__ = AsyncMock(return_value=AsyncMock())
    quota_service.reserve.return_value.__aexit__ = AsyncMock(return_value=False)

    sanitizer = MagicMock()
    isolated = MagicMock()
    isolated.user_content = "Prompt"
    isolated.system_instruction = "System"
    sanitizer.build_isolated_prompt.return_value = isolated

    usage_logger = MagicMock()
    usage_logger.log_ai_call = AsyncMock()

    gemini_adapter = MagicMock()
    gemini_adapter.model = "gemini-3.8-flash"

    service = CourseSummaryService(
        course_repo=course_repo,
        document_repo=doc_repo,
        chunk_repo=chunk_repo,
        summary_repo=summary_repo,
        gemini_adapter=gemini_adapter,
        usage_logger=usage_logger,
        quota_service=quota_service,
        sanitizer=sanitizer,
    )

    gemini_adapter.agenerate_structured = AsyncMock(side_effect=GeminiRateLimitError("429 upstream"))
    with pytest.raises(GeminiRateLimitError):
        await service.generate_or_update_summary(user_id=user_id, course_id=course_id)

    gemini_adapter.agenerate_structured = AsyncMock(side_effect=QuotaExceededError("Daily quota reached"))
    with pytest.raises(QuotaExceededError):
        await service.generate_or_update_summary(user_id=user_id, course_id=course_id)

    gemini_adapter.agenerate_structured = AsyncMock(
        return_value=GeneratedCourseSummary(overview="Tổng quan chuẩn", chapters=[], key_concepts=[])
    )
    dto = await service.generate_or_update_summary(user_id=user_id, course_id=course_id)
    assert dto.model_name == "gemini-3.8-flash"
    assert summary_repo.upsert_summary.await_args.kwargs["model_name"] == "gemini-3.8-flash"
    assert usage_logger.log_ai_call.await_args.kwargs["model_name"] == "gemini-3.8-flash"


@pytest.mark.asyncio
async def test_question_repo_get_and_list_use_populate_existing() -> None:
    """Ensure get_bank and list_banks pass populate_existing=True so newly added questions reload."""
    captured: list[object] = []

    mock_session = AsyncMock()
    mock_session.scalar = AsyncMock(return_value=0)

    async def _capture_execute(stmt: object, *args: object, **kwargs: object) -> MagicMock:
        captured.append(stmt)
        res = MagicMock()
        res.scalar_one_or_none.return_value = None
        res.scalars.return_value.all.return_value = []
        return res

    mock_session.execute.side_effect = _capture_execute

    repo = QuestionRepository(mock_session)
    await repo.get_bank(user_id=uuid.uuid4(), bank_id=uuid.uuid4())
    await repo.list_banks(user_id=uuid.uuid4())

    assert len(captured) == 2
    assert captured[0]._execution_options.get("populate_existing") is True  # type: ignore[attr-defined]
    assert captured[1]._execution_options.get("populate_existing") is True  # type: ignore[attr-defined]


@pytest.mark.asyncio
async def test_consolidate_course_questions_handles_ndarray_embeddings_and_run_key() -> None:
    """Verify pgvector numpy.ndarray-like vectors do not raise ValueError and run_key drives idempotency."""
    from app.worker.tasks.question_tasks import _extract_consolidation_key, _run_consolidation

    class _NdArrayDouble:
        def __init__(self, vals: list[float]) -> None:
            self._vals = vals

        def __bool__(self) -> bool:
            raise ValueError("The truth value of an array with more than one element is ambiguous.")

        def __len__(self) -> int:
            return len(self._vals)

        def __iter__(self):
            return iter(self._vals)

    assert _extract_consolidation_key(None, "c1", "u1") == "c1:u1"
    assert _extract_consolidation_key("c1", "u1", run_key="c1:abc") == "c1:abc"

    user_id = uuid.uuid4()
    course_id = uuid.uuid4()
    bank_id = uuid.uuid4()

    mock_course = MagicMock()
    mock_course.name = "Trí tuệ nhân tạo"

    # Two identical embeddings (sim=1.0 -> deduplicated) + 3 distinct orthogonal-ish embeddings
    vectors = [
        _NdArrayDouble([1.0, 0.0, 0.0]),
        _NdArrayDouble([1.0, 0.0, 0.0]),
        _NdArrayDouble([0.0, 1.0, 0.0]),
        _NdArrayDouble([0.0, 0.0, 1.0]),
        None,
    ]
    contents = ["Short q", "Longer duplicate question text", "Topic B", "Topic C", "Topic D"]
    questions = []
    for idx, (vec, text) in enumerate(zip(vectors, contents)):
        q = MagicMock()
        q.id = uuid.uuid4()
        q.question_type = "multiple_choice"
        q.content = text
        q.options = ["A", "B"]
        q.correct_answer = "A"
        q.explanation = "Exp"
        q.difficulty = "medium"
        q.taxonomy_level = "comprehension"
        q.chapter_index = 1
        q.chapter_name = f"Ch {idx}"
        q.question_embedding = vec
        questions.append(q)

    mock_session = AsyncMock()
    mock_session.flush = AsyncMock()
    mock_session.commit = AsyncMock()

    mock_factory = MagicMock()
    mock_factory.return_value.__aenter__ = AsyncMock(return_value=mock_session)
    mock_factory.return_value.__aexit__ = AsyncMock(return_value=False)

    mock_course_repo = MagicMock()
    mock_course_repo.get_by_id = AsyncMock(return_value=mock_course)
    mock_course_repo.reset_question_generation_count = AsyncMock()

    mock_bank = MagicMock()
    mock_bank.id = bank_id
    mock_question_repo = MagicMock()
    mock_question_repo.get_all_questions_for_course = AsyncMock(return_value=questions)
    mock_question_repo.create_bank = AsyncMock(return_value=mock_bank)
    mock_question_repo.add_questions = AsyncMock()

    mock_notif_repo = MagicMock()
    mock_notif_repo.create = AsyncMock()

    mock_emb = MagicMock()
    mock_emb.aembed_batch = AsyncMock(return_value=[_NdArrayDouble([0.5, 0.5, 0.5])])

    with (
        patch("app.worker.tasks.question_tasks.async_session_factory", mock_factory),
        patch("app.worker.tasks.question_tasks.get_embedding_adapter", return_value=mock_emb),
        patch("app.worker.tasks.question_tasks.CourseRepository", return_value=mock_course_repo),
        patch("app.worker.tasks.question_tasks.QuestionRepository", return_value=mock_question_repo),
        patch("app.worker.tasks.question_tasks.NotificationRepository", return_value=mock_notif_repo),
    ):
        result = await _run_consolidation(str(course_id), str(user_id))

    assert result["status"] == "success"
    assert result["original_count"] == 5
    assert result["retained_count"] == 4
    cloned_arg = mock_question_repo.add_questions.await_args.kwargs["questions_data"]
    assert all(isinstance(item["question_embedding"], list) for item in cloned_arg)



@pytest.mark.asyncio
async def test_generate_course_project_from_content_creates_one_project() -> None:
    """Verify auto-generating a single course project assignment from course content."""
    from app.repositories.assignment_repo import Assignment
    from app.services.assignment_service import AssignmentService, GeneratedCourseProject
    from app.services.sanitizer import PromptSanitizer

    user_id = uuid.uuid4()
    course_id = uuid.uuid4()
    due_at = datetime(2026, 12, 18, 16, 59, 0, tzinfo=UTC)

    created_model = MagicMock(spec=Assignment)
    created_model.id = uuid.uuid4()
    created_model.course_id = course_id
    created_model.title = "Đồ án môn học: Xây dựng hệ thống phân tích dữ liệu"
    created_model.description = "1) Mục tiêu...\n2) Yêu cầu...\n3) Sản phẩm nộp..."
    created_model.due_at = due_at
    created_model.priority = "high"
    created_model.status = "pending"
    created_model.completed_at = None
    created_model.ai_review_status = "none"
    created_model.ai_score = None
    created_model.ai_max_score = 10.0
    created_model.ai_feedback = None
    created_model.ai_rubric_breakdown = None
    created_model.ai_reviewed_at = None
    created_model.created_at = datetime.now(UTC)
    created_model.updated_at = datetime.now(UTC)
    created_model.files = []

    assignment_repo = MagicMock()
    assignment_repo.list_by_course = AsyncMock(return_value=[])
    assignment_repo.create = AsyncMock(return_value=created_model)

    gemini_adapter = MagicMock()
    gemini_adapter.model = "gemini-test"
    gemini_adapter.agenerate_structured = AsyncMock(
        return_value=GeneratedCourseProject(
            title="Đồ án môn học: Xây dựng hệ thống phân tích dữ liệu",
            description="1) Mục tiêu...\n2) Yêu cầu...\n3) Sản phẩm nộp...",
        )
    )

    usage_logger = MagicMock()
    usage_logger.log_ai_call = AsyncMock()

    service = AssignmentService(
        assignment_repo=assignment_repo,
        course_repo=MagicMock(),
        gemini_adapter=gemini_adapter,
        usage_logger=usage_logger,
        sanitizer=PromptSanitizer(),
    )

    dto = await service.generate_course_project_from_content(
        user_id=user_id,
        course_id=course_id,
        course_name="Khoa học dữ liệu",
        course_contexts=["Chương 1: Thu thập dữ liệu", "Chương 2: Tiền xử lý"],
        due_at=due_at,
        reserve_quota=False,
    )

    assert dto is not None
    assert dto.title == "Đồ án môn học: Xây dựng hệ thống phân tích dữ liệu"
    assert dto.priority == "high"
    assert dto.status == "pending"
    assert dto.due_at == due_at
    assignment_repo.create.assert_awaited_once()
    usage_logger.log_ai_call.assert_awaited_once()
    assert usage_logger.log_ai_call.await_args.kwargs["feature"] == "assignment_gen"


@pytest.mark.asyncio
async def test_generate_course_project_from_content_skips_when_assignment_exists() -> None:
    """Ensure no duplicate project is created when the course already has assignments."""
    from app.services.assignment_service import AssignmentService
    from app.services.sanitizer import PromptSanitizer

    user_id = uuid.uuid4()
    course_id = uuid.uuid4()

    assignment_repo = MagicMock()
    assignment_repo.list_by_course = AsyncMock(return_value=[MagicMock()])
    assignment_repo.create = AsyncMock()

    gemini_adapter = MagicMock()
    gemini_adapter.agenerate_structured = AsyncMock()

    service = AssignmentService(
        assignment_repo=assignment_repo,
        course_repo=MagicMock(),
        gemini_adapter=gemini_adapter,
        sanitizer=PromptSanitizer(),
    )

    dto = await service.generate_course_project_from_content(
        user_id=user_id,
        course_id=course_id,
        course_name="Khoa học dữ liệu",
        course_contexts=["Chương 1: Giới thiệu"],
        due_at=datetime.now(UTC),
        reserve_quota=False,
    )

    assert dto is None
    gemini_adapter.agenerate_structured.assert_not_called()
    assignment_repo.create.assert_not_called()


def test_estimate_chapter_study_days_and_dynamic_schedule() -> None:
    """Verify chapter workload estimation and dynamic midterm/final schedule calculation."""
    from types import SimpleNamespace

    from app.worker.tasks.question_tasks import (
        compute_dynamic_schedule_days,
        estimate_chapter_study_days,
    )

    light = SimpleNamespace(
        chapter_index=1,
        key_topics=["T1", "T2"],
        short_description="Short summary",
        detailed_summary="Brief content",
    )
    heavy = SimpleNamespace(
        chapter_index=2,
        key_topics=["T1", "T2", "T3", "T4"],
        short_description="Longer summary",
        detailed_summary="Detailed content",
    )
    missing_meta = SimpleNamespace(
        chapter_index=3,
        key_topics=[],
        short_description="",
        detailed_summary="",
    )

    assert estimate_chapter_study_days(light) == 1.0
    assert estimate_chapter_study_days(heavy) == 2.0
    assert estimate_chapter_study_days(missing_meta) == 1.5

    # Single chapter (n = 1): no midterm, final >= 3 days
    assert compute_dynamic_schedule_days([light]) == (None, 3)

    # 2 light chapters: midterm = max(2, 1) = 2, final = max(2 + 2, 2) = 4
    assert compute_dynamic_schedule_days([light, light]) == (2, 4)

    # 6 chapters (4 light + 2 heavy, 1 heavy in first half, 1 heavy in second half)
    six_chapters = [
        SimpleNamespace(chapter_index=1, key_topics=["A"], short_description="s", detailed_summary=""),
        SimpleNamespace(chapter_index=2, key_topics=["A", "B", "C", "D"], short_description="s", detailed_summary=""),
        SimpleNamespace(chapter_index=3, key_topics=["A", "B"], short_description="s", detailed_summary=""),
        SimpleNamespace(chapter_index=4, key_topics=["A"], short_description="s", detailed_summary=""),
        SimpleNamespace(chapter_index=5, key_topics=["A", "B", "C", "D"], short_description="s", detailed_summary=""),
        SimpleNamespace(chapter_index=6, key_topics=["A"], short_description="s", detailed_summary=""),
    ]
    mid_days, fin_days = compute_dynamic_schedule_days(six_chapters)
    assert mid_days == 4
    assert fin_days == 8


@pytest.mark.asyncio
async def test_upsert_exam_schedule_respects_manual_schedule_flag() -> None:
    """Ensure auto recalculation updates exam_at only when not manually edited."""
    from types import SimpleNamespace

    from app.worker.tasks.question_tasks import _upsert_exam_schedule

    course_id = uuid.uuid4()
    old_date = datetime(2026, 12, 1, 1, 30, tzinfo=UTC)
    new_date = datetime(2026, 12, 10, 1, 30, tzinfo=UTC)

    auto_exam = SimpleNamespace(title="Thi Cuối kỳ: Môn A", exam_at=old_date, is_manual_schedule=False)
    manual_exam = SimpleNamespace(title="Thi Cuối kỳ: Môn B", exam_at=old_date, is_manual_schedule=True)

    exam_repo = MagicMock()
    exam_repo.update = AsyncMock()

    await _upsert_exam_schedule(
        exam_repo=exam_repo,
        course_id=course_id,
        existing_exams=[auto_exam],
        keyword="cuối kỳ",
        title="Thi Cuối kỳ: Môn A",
        exam_at=new_date,
        duration_minutes=90,
        notes="Updated notes",
        recalculate_exam_at=True,
    )
    assert exam_repo.update.await_args.kwargs["exam_at"] == new_date

    exam_repo.update.reset_mock()
    await _upsert_exam_schedule(
        exam_repo=exam_repo,
        course_id=course_id,
        existing_exams=[manual_exam],
        keyword="cuối kỳ",
        title="Thi Cuối kỳ: Môn B",
        exam_at=new_date,
        duration_minutes=90,
        notes="Updated notes",
        recalculate_exam_at=True,
    )
    assert "exam_at" not in exam_repo.update.await_args.kwargs
    assert exam_repo.update.await_args.kwargs["notes"] == "Updated notes"
