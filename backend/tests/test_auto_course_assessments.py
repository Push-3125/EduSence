"""Unit tests for automatic post-summary chapter quizzes, midterm, final, and exam scheduling."""

from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.worker.tasks.question_tasks import _run_course_assessments


def _make_chapter(course_id: uuid.UUID, idx: int) -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid.uuid4(),
        course_id=course_id,
        chapter_index=idx,
        title=f"Chương {idx}: Chủ đề {idx}",
    )


@pytest.mark.asyncio
async def test_run_course_assessments_generates_chapters_midterm_final_and_exams() -> None:
    """With 4 chapters: creates 4 chapter_review, midterm at ch 2, final at ch 4, and 2 Exam schedules."""
    course_id = uuid.uuid4()
    user_id = uuid.uuid4()
    course = SimpleNamespace(id=course_id, user_id=user_id, name="Software Quality")
    chapters = [_make_chapter(course_id, i) for i in range(1, 5)]

    mock_session = AsyncMock()
    mock_session_cm = AsyncMock()
    mock_session_cm.__aenter__.return_value = mock_session
    mock_session_cm.__aexit__.return_value = False

    mock_course_repo = AsyncMock()
    mock_course_repo.get_by_id.return_value = course

    mock_chapter_repo = AsyncMock()
    mock_chapter_repo.list_by_course.return_value = chapters

    mock_question_repo = AsyncMock()
    mock_question_repo.list_banks.return_value = ([], 0)

    mock_exam_repo = AsyncMock()
    mock_exam_repo.list_by_user.return_value = ([], 0)

    mock_notif_repo = AsyncMock()

    generated_calls: list[dict[str, object]] = []

    async def _fake_generate_questions_for_course(**kwargs: object) -> SimpleNamespace:
        generated_calls.append(kwargs)
        return SimpleNamespace(id=uuid.uuid4())

    mock_question_service = MagicMock()
    mock_question_service.generate_questions_for_course = AsyncMock(
        side_effect=_fake_generate_questions_for_course
    )

    @asynccontextmanager
    async def _fake_reserve(**_kwargs: object):
        yield SimpleNamespace(remaining=10)

    mock_quota_service = MagicMock()
    mock_quota_service.reserve = _fake_reserve

    with (
        patch("app.worker.tasks.question_tasks.async_session_factory", return_value=mock_session_cm),
        patch("app.worker.tasks.question_tasks.CourseRepository", return_value=mock_course_repo),
        patch("app.repositories.chapter_repo.ChapterRepository", return_value=mock_chapter_repo),
        patch("app.worker.tasks.question_tasks.QuestionRepository", return_value=mock_question_repo),
        patch("app.repositories.document_repo.DocumentRepository", return_value=AsyncMock()),
        patch("app.repositories.chunk_repo.DocumentChunkRepository", return_value=AsyncMock()),
        patch("app.repositories.exam_repo.ExamRepository", return_value=mock_exam_repo),
        patch("app.worker.tasks.question_tasks.NotificationRepository", return_value=mock_notif_repo),
        patch("app.repositories.ai_usage_repo.AIUsageRepository", return_value=AsyncMock()),
        patch("app.providers.gemini_adapter.get_gemini_adapter", return_value=MagicMock()),
        patch("app.worker.tasks.question_tasks.get_embedding_adapter", return_value=MagicMock()),
        patch("app.services.quota_service.get_quota_service", return_value=mock_quota_service),
        patch("app.services.sanitizer.get_prompt_sanitizer", return_value=MagicMock()),
        patch(
            "app.services.question_generation_service.QuestionGenerationService",
            return_value=mock_question_service,
        ),
    ):
        result = await _run_course_assessments(str(course_id), str(user_id), "free")

    assert result["status"] == "success"
    assert result["total_chapters"] == 4
    assert result["created_chapters"] == 4
    assert result["created_exams"] == 2
    assert result["created_schedules"] == 2

    # Order: ch1, ch2, midterm (at n/2 = 2), ch3, ch4, final (at n = 4)
    presets = [c["preset"] for c in generated_calls]
    assert presets == [
        "chapter_review",
        "chapter_review",
        "midterm",
        "chapter_review",
        "chapter_review",
        "final",
    ]
    assert all(c["reserve_quota"] is False for c in generated_calls)

    # Exam schedule records created for midterm and final
    assert mock_exam_repo.create.await_count == 2
    exam_titles = [call.kwargs["title"] for call in mock_exam_repo.create.await_args_list]
    assert exam_titles == [
        "Thi Giữa kỳ: Software Quality",
        "Thi Cuối kỳ: Software Quality",
    ]
    durations = [call.kwargs["duration_minutes"] for call in mock_exam_repo.create.await_args_list]
    assert durations == [60, 90]

    # Notification created
    mock_notif_repo.create.assert_awaited_once()


@pytest.mark.asyncio
async def test_run_course_assessments_skips_existing_banks_and_exams() -> None:
    """Existing chapter_review, midterm, final banks and exam schedules are not duplicated."""
    course_id = uuid.uuid4()
    user_id = uuid.uuid4()
    course = SimpleNamespace(id=course_id, user_id=user_id, name="Databases")
    chapters = [_make_chapter(course_id, i) for i in range(1, 3)]

    existing_banks = [
        SimpleNamespace(preset_type="chapter_review", chapter_id=chapters[0].id, chapter_index=1),
        SimpleNamespace(preset_type="chapter_review", chapter_id=chapters[1].id, chapter_index=2),
        SimpleNamespace(preset_type="midterm", chapter_id=None, chapter_index=None),
        SimpleNamespace(preset_type="final", chapter_id=None, chapter_index=None),
    ]
    existing_exams = [
        SimpleNamespace(title="Thi Giữa kỳ: Databases"),
        SimpleNamespace(title="Thi Cuối kỳ: Databases"),
    ]

    mock_session = AsyncMock()
    mock_session_cm = AsyncMock()
    mock_session_cm.__aenter__.return_value = mock_session
    mock_session_cm.__aexit__.return_value = False

    mock_course_repo = AsyncMock()
    mock_course_repo.get_by_id.return_value = course

    mock_chapter_repo = AsyncMock()
    mock_chapter_repo.list_by_course.return_value = chapters

    mock_question_repo = AsyncMock()
    mock_question_repo.list_banks.return_value = (existing_banks, len(existing_banks))

    mock_exam_repo = AsyncMock()
    mock_exam_repo.list_by_user.return_value = (existing_exams, len(existing_exams))

    mock_notif_repo = AsyncMock()
    mock_question_service = MagicMock()
    mock_question_service.generate_questions_for_course = AsyncMock()

    @asynccontextmanager
    async def _fake_reserve(**_kwargs: object):
        yield SimpleNamespace(remaining=10)

    mock_quota_service = MagicMock()
    mock_quota_service.reserve = _fake_reserve

    with (
        patch("app.worker.tasks.question_tasks.async_session_factory", return_value=mock_session_cm),
        patch("app.worker.tasks.question_tasks.CourseRepository", return_value=mock_course_repo),
        patch("app.repositories.chapter_repo.ChapterRepository", return_value=mock_chapter_repo),
        patch("app.worker.tasks.question_tasks.QuestionRepository", return_value=mock_question_repo),
        patch("app.repositories.document_repo.DocumentRepository", return_value=AsyncMock()),
        patch("app.repositories.chunk_repo.DocumentChunkRepository", return_value=AsyncMock()),
        patch("app.repositories.exam_repo.ExamRepository", return_value=mock_exam_repo),
        patch("app.worker.tasks.question_tasks.NotificationRepository", return_value=mock_notif_repo),
        patch("app.repositories.ai_usage_repo.AIUsageRepository", return_value=AsyncMock()),
        patch("app.providers.gemini_adapter.get_gemini_adapter", return_value=MagicMock()),
        patch("app.worker.tasks.question_tasks.get_embedding_adapter", return_value=MagicMock()),
        patch("app.services.quota_service.get_quota_service", return_value=mock_quota_service),
        patch("app.services.sanitizer.get_prompt_sanitizer", return_value=MagicMock()),
        patch(
            "app.services.question_generation_service.QuestionGenerationService",
            return_value=mock_question_service,
        ),
    ):
        result = await _run_course_assessments(str(course_id), str(user_id), "free")

    assert result["status"] == "success"
    assert result["created_chapters"] == 0
    assert result["created_exams"] == 0
    assert result["created_schedules"] == 0
    mock_question_service.generate_questions_for_course.assert_not_awaited()
    mock_exam_repo.create.assert_not_awaited()
    mock_notif_repo.create.assert_not_awaited()


@pytest.mark.asyncio
async def test_run_course_assessments_skips_when_redis_lock_held() -> None:
    """When assessment_lock:{course_id} is already held in Redis, worker skips immediately."""
    course_id = uuid.uuid4()
    user_id = uuid.uuid4()

    mock_redis = AsyncMock()
    mock_redis.set = AsyncMock(return_value=False)

    with patch("app.clients.redis_client.get_redis_client", return_value=mock_redis):
        result = await _run_course_assessments(str(course_id), str(user_id), "free")

    assert result["status"] == "skipped"
    assert "already in progress" in result["reason"]
    mock_redis.set.assert_awaited_once()
    mock_redis.delete.assert_not_awaited()


@pytest.mark.asyncio
async def test_run_course_assessments_incremental_new_chapters_midterm_final_and_swap() -> None:
    """Incremental new_ch_indices triggers Generate-then-Swap, protects consolidated, and respects n/2."""
    course_id = uuid.uuid4()
    user_id = uuid.uuid4()
    course = SimpleNamespace(id=course_id, user_id=user_id, name="Algorithms")
    chapters = [_make_chapter(course_id, i) for i in range(1, 5)]  # n = 4, n/2 = 2.0

    old_mt_id = uuid.uuid4()
    old_fn_id = uuid.uuid4()
    consolidated_id = uuid.uuid4()

    existing_banks = [
        SimpleNamespace(
            id=uuid.uuid4(),
            preset_type="chapter_review",
            bank_type="chapter",
            chapter_id=chapters[0].id,
            chapter_index=1,
            status="ACTIVE",
            question_count=12,
        ),
        SimpleNamespace(
            id=uuid.uuid4(),
            preset_type="chapter_review",
            bank_type="chapter",
            chapter_id=chapters[2].id,
            chapter_index=3,
            status="ACTIVE",
            question_count=12,
        ),
        SimpleNamespace(
            id=uuid.uuid4(),
            preset_type="chapter_review",
            bank_type="chapter",
            chapter_id=chapters[3].id,
            chapter_index=4,
            status="ACTIVE",
            question_count=12,
        ),
        SimpleNamespace(
            id=old_mt_id,
            preset_type="midterm",
            bank_type="course_preset",
            chapter_id=None,
            chapter_index=None,
            status="ACTIVE",
            question_count=25,
        ),
        SimpleNamespace(
            id=old_fn_id,
            preset_type="final",
            bank_type="course_preset",
            chapter_id=None,
            chapter_index=None,
            status="ACTIVE",
            question_count=27,
        ),
        SimpleNamespace(
            id=consolidated_id,
            preset_type="final",
            bank_type="consolidated",
            chapter_id=None,
            chapter_index=None,
            status="ACTIVE",
            question_count=50,
        ),
    ]
    existing_exams = [
        SimpleNamespace(id=uuid.uuid4(), title="Thi Giữa kỳ: Algorithms"),
        SimpleNamespace(id=uuid.uuid4(), title="Thi Cuối kỳ: Algorithms"),
    ]

    mock_session = AsyncMock()
    mock_session_cm = AsyncMock()
    mock_session_cm.__aenter__.return_value = mock_session
    mock_session_cm.__aexit__.return_value = False

    mock_course_repo = AsyncMock()
    mock_course_repo.get_by_id.return_value = course

    mock_chapter_repo = AsyncMock()
    mock_chapter_repo.list_by_course.return_value = chapters

    mock_question_repo = AsyncMock()
    mock_question_repo.list_banks.return_value = (existing_banks, len(existing_banks))
    # New midterm has 21 questions (quota fallback trimmed essays); new final has 27
    new_mt_id = uuid.uuid4()
    new_fn_id = uuid.uuid4()

    async def _fake_count_bank_questions(bank_id: uuid.UUID) -> int:
        if bank_id == new_mt_id:
            return 21
        if bank_id == new_fn_id:
            return 27
        return 12

    async def _fake_count_bank_attempts(bank_id: uuid.UUID) -> int:
        # old_mt has 0 attempts -> delete; old_fn has 2 attempts -> ARCHIVED
        return 0 if bank_id == old_mt_id else 2

    mock_question_repo.count_bank_questions = AsyncMock(side_effect=_fake_count_bank_questions)
    mock_question_repo.count_bank_attempts = AsyncMock(side_effect=_fake_count_bank_attempts)

    mock_exam_repo = AsyncMock()
    mock_exam_repo.list_by_user.return_value = (existing_exams, len(existing_exams))
    mock_exam_repo.update = AsyncMock()

    mock_assignment_service = MagicMock()
    mock_assignment_service.generate_course_project_from_content = AsyncMock(return_value=None)

    generated_calls: list[dict[str, object]] = []

    async def _fake_generate(**kwargs: object) -> SimpleNamespace:
        generated_calls.append(kwargs)
        if kwargs["preset"] == "midterm":
            return SimpleNamespace(id=new_mt_id)
        if kwargs["preset"] == "final":
            return SimpleNamespace(id=new_fn_id)
        return SimpleNamespace(id=uuid.uuid4())

    mock_question_service = MagicMock()
    mock_question_service.generate_questions_for_course = AsyncMock(side_effect=_fake_generate)

    @asynccontextmanager
    async def _fake_reserve(**_kwargs: object):
        yield SimpleNamespace(remaining=10)

    mock_quota_service = MagicMock()
    mock_quota_service.reserve = _fake_reserve

    mock_redis = AsyncMock()
    mock_redis.set = AsyncMock(return_value=True)
    mock_redis.delete = AsyncMock(return_value=1)

    with (
        patch("app.clients.redis_client.get_redis_client", return_value=mock_redis),
        patch("app.worker.tasks.question_tasks.async_session_factory", return_value=mock_session_cm),
        patch("app.worker.tasks.question_tasks.CourseRepository", return_value=mock_course_repo),
        patch("app.repositories.chapter_repo.ChapterRepository", return_value=mock_chapter_repo),
        patch("app.worker.tasks.question_tasks.QuestionRepository", return_value=mock_question_repo),
        patch("app.repositories.document_repo.DocumentRepository", return_value=AsyncMock()),
        patch("app.repositories.chunk_repo.DocumentChunkRepository", return_value=AsyncMock()),
        patch("app.repositories.exam_repo.ExamRepository", return_value=mock_exam_repo),
        patch("app.repositories.assignment_repo.AssignmentRepository", return_value=AsyncMock()),
        patch("app.repositories.course_summary_repo.CourseSummaryRepository", return_value=AsyncMock()),
        patch("app.worker.tasks.question_tasks.NotificationRepository", return_value=AsyncMock()),
        patch("app.repositories.ai_usage_repo.AIUsageRepository", return_value=AsyncMock()),
        patch("app.providers.gemini_adapter.get_gemini_adapter", return_value=MagicMock()),
        patch("app.worker.tasks.question_tasks.get_embedding_adapter", return_value=MagicMock()),
        patch("app.services.quota_service.get_quota_service", return_value=mock_quota_service),
        patch("app.services.sanitizer.get_prompt_sanitizer", return_value=MagicMock()),
        patch(
            "app.services.question_generation_service.QuestionGenerationService",
            return_value=mock_question_service,
        ),
        patch(
            "app.services.assignment_service.AssignmentService",
            return_value=mock_assignment_service,
        ),
    ):
        # Chapter 2 is new (2 <= 4/2), so ch2, midterm, final, and project should run
        result = await _run_course_assessments(
            str(course_id), str(user_id), "free", new_ch_indices=[2]
        )

    assert result["status"] == "success"
    assert result["created_chapters"] == 1
    assert result["created_exams"] == 2
    assert [c["preset"] for c in generated_calls] == ["chapter_review", "midterm", "final"]

    # Old midterm had 0 attempts -> deleted; old final had 2 attempts -> ARCHIVED; consolidated untouched
    mock_question_repo.delete_bank.assert_awaited_once_with(user_id=user_id, bank_id=old_mt_id)
    mock_question_repo.update_bank_fields.assert_any_await(old_fn_id, status="ARCHIVED")
    archived_ids = [
        call.args[0]
        for call in mock_question_repo.update_bank_fields.await_args_list
        if call.kwargs.get("status") == "ARCHIVED"
    ]
    assert consolidated_id not in archived_ids

    # Actual question count synced & reflected in exam schedule notes
    mock_question_repo.update_bank_fields.assert_any_await(
        new_mt_id, question_count=21, status="ACTIVE"
    )
    mt_update_call = mock_exam_repo.update.await_args_list[0]
    assert "21 câu" in mt_update_call.kwargs["notes"]

    # Assignment service called with force_regenerate=True
    mock_assignment_service.generate_course_project_from_content.assert_awaited_once()
    assert (
        mock_assignment_service.generate_course_project_from_content.await_args.kwargs[
            "force_regenerate"
        ]
        is True
    )
    mock_redis.delete.assert_awaited_once()
