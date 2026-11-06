"""Tests for Course NotebookLM features: Course summaries, chapter extraction, preset exam generation, and deduplication."""

import uuid
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.repositories.course_repo import Course
from app.repositories.course_summary_repo import CourseSummary
from app.repositories.document_repo import Document
from app.repositories.question_repo import QuestionBank
from app.services.course_summary_service import CourseSummaryService
from app.services.question_generation_service import (
    GeneratedQuestionItem,
    GeneratedQuestionSet,
    QuestionGenerationService,
)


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
    mock_existing_summary.created_at = datetime.utcnow()
    mock_existing_summary.updated_at = datetime.utcnow()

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
    mock_created_bank.created_at = datetime.utcnow()
    mock_created_bank.updated_at = datetime.utcnow()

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
