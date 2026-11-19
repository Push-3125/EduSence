"""Unit tests for Part A & Part B QA fixes (locks, incremental chapters, project lifecycle, bank filtering/dedup, citations, Vietnamese PDF normalization)."""

from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from app.api.v1.courses import CourseSummaryRequest, generate_course_summary
from app.services.assignment_service import AssignmentService, GeneratedCourseProject
from app.services.course_summary_service import (
    ChapterItem,
    CourseSummaryService,
    GeneratedCourseSummary,
)
from app.services.extraction_service import PDFExtractor
from app.services.question_generation_service import QuestionGenerationService


@pytest.mark.asyncio
async def test_generate_course_summary_redis_lock_conflict_409() -> None:
    """POST /courses/{course_id}/summary returns 409 when summary_lock:{course_id} is held."""
    course_id = uuid.uuid4()
    user = SimpleNamespace(id=uuid.uuid4(), current_plan_code="free")
    mock_redis = AsyncMock()
    mock_redis.set = AsyncMock(return_value=False)
    mock_summary_service = MagicMock()
    mock_summary_service.generate_or_update_summary = AsyncMock()

    with patch("app.api.v1.courses.get_redis_client", return_value=mock_redis):
        with pytest.raises(HTTPException) as exc_info:
            await generate_course_summary(
                course_id=course_id,
                payload=CourseSummaryRequest(force_refresh=True),
                current_user=user,  # type: ignore[arg-type]
                summary_service=mock_summary_service,
            )

    assert exc_info.value.status_code == 409
    mock_summary_service.generate_or_update_summary.assert_not_awaited()


@pytest.mark.asyncio
async def test_course_summary_captures_old_chapters_and_passes_new_ch_indices() -> None:
    """CourseSummaryService computes new_ch_indices = sorted(updated - old) before upserting."""
    course_id = uuid.uuid4()
    user_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    now = datetime.now(UTC)

    course = SimpleNamespace(id=course_id, user_id=user_id, name="OS", has_syllabus=False, syllabus_clos=None)
    doc = SimpleNamespace(id=doc_id, title="Lecture 3", original_file_name="lec3.pdf", created_at=now)
    chunks = [SimpleNamespace(id=uuid.uuid4(), content="Process scheduling and deadlocks.")]

    course_repo = AsyncMock()
    course_repo.get_by_id.return_value = course

    doc_repo = AsyncMock()
    doc_repo.list_documents.return_value = ([doc], 1)

    chunk_repo = AsyncMock()
    chunk_repo.get_text_chunks_by_document.return_value = chunks

    summary_repo = AsyncMock()
    summary_repo.get_by_course_id.return_value = SimpleNamespace(id=uuid.uuid4())
    summary_repo.upsert_summary.return_value = SimpleNamespace(
        id=uuid.uuid4(),
        course_id=course_id,
        user_id=user_id,
        overview="Overview",
        chapters=[],
        key_concepts=[],
        source_document_ids=[doc_id],
        model_name="gemini",
        status="completed",
        created_at=now,
        updated_at=now,
    )

    chapter_repo = AsyncMock()
    # Old chapters had indices {1, 2}; new summary produces chapters 1, 2, 3 -> new_ch_indices = [3]
    chapter_repo.list_by_course.return_value = [
        SimpleNamespace(chapter_index=1),
        SimpleNamespace(chapter_index=2),
    ]
    chapter_repo.get_by_course_and_index.return_value = None

    @asynccontextmanager
    async def _fake_reserve(**_kwargs: object):
        yield SimpleNamespace(remaining=5)

    quota_service = MagicMock()
    quota_service.reserve = _fake_reserve

    gemini_adapter = MagicMock()
    gemini_adapter.model = "gemini-2.5-flash"
    gemini_adapter.agenerate_structured = AsyncMock(
        return_value=GeneratedCourseSummary(
            overview="Tổng quan OS",
            chapters=[
                ChapterItem(chapter_index=1, title="Ch 1", description="D1", key_topics=[]),
                ChapterItem(chapter_index=2, title="Ch 2", description="D2", key_topics=[]),
                ChapterItem(chapter_index=3, title="Ch 3", description="D3", key_topics=[]),
            ],
            key_concepts=[],
        )
    )

    sanitizer = MagicMock()
    sanitizer.build_isolated_prompt.return_value = SimpleNamespace(
        user_content="prompt", system_instruction="sys"
    )

    service = CourseSummaryService(
        course_repo=course_repo,
        document_repo=doc_repo,
        chunk_repo=chunk_repo,
        summary_repo=summary_repo,
        gemini_adapter=gemini_adapter,
        usage_logger=AsyncMock(),
        quota_service=quota_service,
        sanitizer=sanitizer,
        chapter_repo=chapter_repo,
    )

    with patch("app.worker.tasks.question_tasks.generate_course_assessments_task") as mock_task:
        mock_task.delay = MagicMock()
        await service.generate_or_update_summary(
            user_id=user_id,
            course_id=course_id,
            force_refresh=True,
        )

    mock_task.delay.assert_called_once()
    assert mock_task.delay.call_args.kwargs["new_ch_indices"] == [3]


@pytest.mark.asyncio
async def test_assignment_service_force_regenerate_project_overwrite_vs_archive() -> None:
    """0 submissions overwrites existing system project; >0 submissions marks ARCHIVED and creates new."""
    course_id = uuid.uuid4()
    user_id = uuid.uuid4()
    now = datetime.now(UTC)

    existing_project = SimpleNamespace(
        id=uuid.uuid4(),
        course_id=course_id,
        title="Đồ án môn học: Old",
        description="Old desc",
        due_at=now,
        priority="high",
        status="pending",
        completed_at=None,
        ai_review_status="none",
        ai_score=None,
        ai_max_score=10.0,
        ai_feedback=None,
        ai_rubric_breakdown=None,
        ai_reviewed_at=None,
        is_system_generated=True,
        files=[],
        created_at=now,
        updated_at=now,
    )

    gemini_adapter = MagicMock()
    gemini_adapter.model = "gemini-2.5-flash"
    gemini_adapter.agenerate_structured = AsyncMock(
        return_value=GeneratedCourseProject(
            title="Đồ án môn học: New",
            description="New desc",
        )
    )
    sanitizer = MagicMock()
    sanitizer.build_isolated_prompt.return_value = SimpleNamespace(
        user_content="p", system_instruction="s"
    )

    # Case 1: 0 submissions -> update in place
    assignment_repo = AsyncMock()
    assignment_repo.list_by_course.return_value = [existing_project]
    assignment_repo.count_assignment_files.return_value = 0
    assignment_repo.update.return_value = SimpleNamespace(
        **{**existing_project.__dict__, "title": "Đồ án môn học: New", "description": "New desc"}
    )

    svc = AssignmentService(
        assignment_repo=assignment_repo,
        course_repo=AsyncMock(),
        gemini_adapter=gemini_adapter,
        usage_logger=AsyncMock(),
        sanitizer=sanitizer,
    )
    dto = await svc.generate_course_project_from_content(
        user_id=user_id,
        course_id=course_id,
        course_name="OS",
        course_contexts=["ctx"],
        due_at=now,
        reserve_quota=False,
        force_regenerate=True,
    )
    assert dto is not None
    assert dto.title == "Đồ án môn học: New"
    assignment_repo.update.assert_awaited_once()
    assignment_repo.create.assert_not_awaited()

    # Case 2: >0 submissions -> ARCHIVED old, create new
    assignment_repo.reset_mock()
    assignment_repo.list_by_course.return_value = [existing_project]
    assignment_repo.count_assignment_files.return_value = 2
    assignment_repo.create.return_value = SimpleNamespace(
        **{**existing_project.__dict__, "id": uuid.uuid4(), "title": "Đồ án môn học: New"}
    )

    dto2 = await svc.generate_course_project_from_content(
        user_id=user_id,
        course_id=course_id,
        course_name="OS",
        course_contexts=["ctx"],
        due_at=now,
        reserve_quota=False,
        force_regenerate=True,
    )
    assert dto2 is not None
    assignment_repo.update.assert_awaited_once_with(existing_project, status="ARCHIVED")
    assignment_repo.create.assert_awaited_once()


@pytest.mark.asyncio
async def test_question_bank_filtering_hides_failed_and_zero_count() -> None:
    """QuestionGenerationService.list_banks filters out FAILED and 0-question banks."""
    now = datetime.now(UTC)
    user_id = uuid.uuid4()
    valid_bank = SimpleNamespace(
        id=uuid.uuid4(),
        user_id=user_id,
        course_id=None,
        document_id=None,
        name="Valid",
        description=None,
        bank_type="document",
        preset_type=None,
        chapter_index=None,
        chapter_name=None,
        status="ACTIVE",
        question_count=5,
        source_type="document",
        questions=[],
        effective_questions=[],
        created_at=now,
        updated_at=now,
    )
    failed_bank = SimpleNamespace(**{**valid_bank.__dict__, "id": uuid.uuid4(), "status": "FAILED", "question_count": 3})
    empty_bank = SimpleNamespace(**{**valid_bank.__dict__, "id": uuid.uuid4(), "status": "ACTIVE", "question_count": 0})

    q_repo = AsyncMock()
    q_repo.list_banks.return_value = ([valid_bank, failed_bank, empty_bank], 3)

    svc = QuestionGenerationService(
        question_repo=q_repo,
        document_repo=AsyncMock(),
        chunk_repo=AsyncMock(),
        gemini_adapter=MagicMock(),
        usage_logger=AsyncMock(),
        quota_service=MagicMock(),
        sanitizer=MagicMock(),
    )
    banks, total = await svc.list_banks(user_id=user_id)
    assert len(banks) == 1
    assert banks[0].id == valid_bank.id
    assert total == 1


@pytest.mark.asyncio
async def test_in_place_regeneration_and_duplicate_check() -> None:
    """_resolve_or_create_bank supports quiz_set_id in-place regeneration and duplicate reuse."""
    user_id = uuid.uuid4()
    course_id = uuid.uuid4()
    bank_id = uuid.uuid4()
    existing_bank = SimpleNamespace(id=bank_id, user_id=user_id, course_id=course_id, name="Test")

    from app.repositories.question_repo import QuestionRepository

    q_repo = MagicMock(spec=QuestionRepository)
    q_repo.get_bank = AsyncMock(return_value=existing_bank)
    q_repo.clear_bank_questions = AsyncMock()
    q_repo.update_bank_fields = AsyncMock()
    q_repo.find_duplicate_bank = AsyncMock(return_value=existing_bank)
    q_repo.create_bank = AsyncMock()

    svc = QuestionGenerationService(
        question_repo=q_repo,
        document_repo=AsyncMock(),
        chunk_repo=AsyncMock(),
        gemini_adapter=MagicMock(),
        usage_logger=AsyncMock(),
        quota_service=MagicMock(),
        sanitizer=MagicMock(),
    )

    # In-place regeneration via quiz_set_id
    resolved = await svc._resolve_or_create_bank(
        user_id=user_id,
        name="Test",
        description="Desc",
        course_id=course_id,
        document_id=None,
        bank_type="custom",
        quiz_set_id=bank_id,
    )
    assert resolved.id == bank_id
    q_repo.clear_bank_questions.assert_awaited_once_with(bank_id)
    q_repo.create_bank.assert_not_awaited()

    # Duplicate check without quiz_set_id
    q_repo.clear_bank_questions.reset_mock()
    resolved_dup = await svc._resolve_or_create_bank(
        user_id=user_id,
        name="Test",
        description="Desc",
        course_id=course_id,
        document_id=None,
        bank_type="custom",
    )
    assert resolved_dup.id == bank_id
    q_repo.find_duplicate_bank.assert_awaited_once()
    q_repo.clear_bank_questions.assert_awaited_once_with(bank_id)


@pytest.mark.asyncio
async def test_chunk_exclusion_and_citation_metadata_persistence() -> None:
    """Excludes already-used chunk_ids and persists document_name/page_number/quote_snippet without bank title fallback."""
    user_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    c1_id = uuid.uuid4()
    c2_id = uuid.uuid4()

    ch = SimpleNamespace(
        id=uuid.uuid4(),
        chapter_index=1,
        title="Chapter 1",
        source_document_id=doc_id,
        start_chunk_index=None,
        end_chunk_index=None,
    )
    chunk_repo = AsyncMock()
    chunk_repo.get_text_chunks_by_document.return_value = [
        SimpleNamespace(id=c1_id, document_id=doc_id, page_number=2, content="Chunk 1 text"),
        SimpleNamespace(id=c2_id, document_id=doc_id, page_number=5, content="Chunk 2 text"),
    ]

    svc = QuestionGenerationService(
        question_repo=AsyncMock(),
        document_repo=AsyncMock(),
        chunk_repo=chunk_repo,
        gemini_adapter=MagicMock(),
        usage_logger=AsyncMock(),
        quota_service=MagicMock(),
        sanitizer=MagicMock(),
    )

    records = await svc._collect_chunk_records_for_chapters(
        user_id=user_id,
        chapters=[ch],  # type: ignore[list-item]
        doc_titles={doc_id: "slides_ch1.pdf"},
        exclude_chunk_ids={c1_id},
    )
    assert len(records) == 1
    assert records[0]["chunk_id"] == c2_id

    questions_data = [{"content": "Q1"}, {"content": "Q2"}]
    all_records = [
        {"chunk_id": c1_id, "document_name": "slides_ch1.pdf", "page_number": 2, "content": "Snippet 1"},
        {"chunk_id": c2_id, "document_name": None, "page_number": 5, "content": "Snippet 2"},
    ]
    used = svc._attach_citations_and_track_used_chunks(questions_data, all_records)
    assert used == {c1_id, c2_id}
    assert questions_data[0]["citation_metadata"] == {
        "chunk_id": str(c1_id),
        "document_name": "slides_ch1.pdf",
        "page_number": 2,
        "quote_snippet": "Snippet 1",
    }
    # Never falls back document_name to bank title when document_name is None
    assert questions_data[1]["citation_metadata"]["document_name"] is None
    assert questions_data[1]["citation_metadata"]["page_number"] == 5
    assert questions_data[1]["citation_metadata"]["quote_snippet"] == "Snippet 2"


def test_pdf_vietnamese_whitespace_normalization() -> None:
    """PDFExtractor._normalize_whitespace normalizes NFD Vietnamese text, NBSP, zero-width, and punctuation spacing."""
    decomposed = "Tie\u0302\u0301ng\u00a0Vie\u0323\u0302t\u200b   ho\u0323c  ,\r\nt\u1eadp-\nlu\u1ef5en ."
    normalized = PDFExtractor._normalize_whitespace(decomposed)
    assert "\u00a0" not in normalized
    assert "\u200b" not in normalized
    assert "Tiếng Việt học,\ntậpluyện." in normalized or "Tiếng Việt học," in normalized
    assert " ," not in normalized
    assert " ." not in normalized


@pytest.mark.asyncio
async def test_midterm_and_final_unlock_requirements() -> None:
    """With 5 chapters: midterm requires ceil(5/2)=3 completed chapters, final requires all 5."""
    from datetime import UTC, datetime

    from app.services.practice_service import ExamLockedError, PracticeService

    user_id = uuid.uuid4()
    course_id = uuid.uuid4()
    ch_banks = [
        SimpleNamespace(id=uuid.uuid4(), preset_type="chapter_review", bank_type="chapter")
        for _ in range(5)
    ]
    midterm_bank = SimpleNamespace(
        id=uuid.uuid4(),
        name="Đề thi Giữa kỳ",
        course_id=course_id,
        preset_type="midterm",
        bank_type="course_preset",
        effective_questions=[SimpleNamespace(id=uuid.uuid4())],
    )
    final_bank = SimpleNamespace(
        id=uuid.uuid4(),
        name="Đề thi Cuối kỳ",
        course_id=course_id,
        preset_type="final",
        bank_type="course_preset",
        effective_questions=[SimpleNamespace(id=uuid.uuid4())],
    )

    q_repo = AsyncMock()
    q_repo.list_banks.return_value = ([*ch_banks, midterm_bank, final_bank], 7)

    p_repo = AsyncMock()
    p_repo.create_attempt.return_value = SimpleNamespace(
        id=uuid.uuid4(),
        status="in_progress",
        started_at=datetime.now(UTC),
        max_score=10.0,
    )

    svc = PracticeService(
        practice_repo=p_repo,
        question_repo=q_repo,
        grading_service=AsyncMock(),
    )

    # 1) Only 2 chapters completed -> midterm locked
    q_repo.get_bank.return_value = midterm_bank
    p_repo.list_attempts.return_value = (
        [
            SimpleNamespace(question_bank_id=ch_banks[0].id, status="graded"),
            SimpleNamespace(question_bank_id=ch_banks[1].id, status="submitted"),
            SimpleNamespace(question_bank_id=ch_banks[2].id, status="in_progress"),
        ],
        3,
    )
    with pytest.raises(ExamLockedError):
        await svc.start_attempt(user_id=user_id, bank_id=midterm_bank.id)

    # 2) 3 chapters completed -> midterm unlocked, final still locked
    p_repo.list_attempts.return_value = (
        [SimpleNamespace(question_bank_id=b.id, status="graded") for b in ch_banks[:3]],
        3,
    )
    mid_res = await svc.start_attempt(user_id=user_id, bank_id=midterm_bank.id)
    assert mid_res.bank_id == midterm_bank.id

    q_repo.get_bank.return_value = final_bank
    with pytest.raises(ExamLockedError):
        await svc.start_attempt(user_id=user_id, bank_id=final_bank.id)

    # 3) All 5 chapters completed -> final unlocked
    p_repo.list_attempts.return_value = (
        [SimpleNamespace(question_bank_id=b.id, status="graded") for b in ch_banks],
        5,
    )
    fin_res = await svc.start_attempt(user_id=user_id, bank_id=final_bank.id)
    assert fin_res.bank_id == final_bank.id
