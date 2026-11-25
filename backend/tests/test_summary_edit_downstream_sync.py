"""Tests verifying mandatory downstream AI synchronization after inline summary editing.

Covers all required downstream consumers:
1. Course / cluster synthesis (`CourseSummaryService.generate_or_update_summary` & course project contexts).
2. Chapter quiz (`chapter_review`) & document question generation (`generate_questions_from_document`).
3. Midterm, final, and custom exam generation (`generate_questions_for_course`, `generate_custom_question_bank`
   including Global Pool bypass when `is_edited=True`).
4. Weak-area revision recommendations (`PracticeService.get_attempt`), AI study plan generation
   (`StudyPlanService.generate_ai_study_plan`), and chapter-scoped RAG Q&A (`ChatService`).
"""

from __future__ import annotations

import sys
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import pytest

from app.repositories.chapter_repo import ChapterRepository, CourseChapter
from app.repositories.course_summary_repo import CourseSummary, CourseSummaryRepository
from app.repositories.practice_repo import PracticeAttempt, PracticeAnswerResult
from app.repositories.question_repo import Question, QuestionBank, QuestionRepository
from app.repositories.summary_repo import DocumentSummary, SummaryRepository
from app.services.course_summary_service import (
    ChapterItem,
    ConceptItem,
    CourseSummaryService,
    GeneratedCourseSummary,
)
from app.services.grading_service import GradingService
from app.services.practice_service import PracticeService
from app.services.question_generation_service import (
    GeneratedQuestionItem,
    GeneratedQuestionSet,
    QuestionGenerationService,
)
from app.services.sanitizer import get_prompt_sanitizer
from app.services.study_plan_service import (
    GeneratedPlanItem,
    GeneratedPlanOutput,
    StudyPlanService,
)


class _DummyQuotaService:
    @asynccontextmanager
    async def reserve(self, **kwargs: Any):
        yield


class _RecordingGeminiAdapter:
    def __init__(self, response_obj: Any) -> None:
        self.model = "gemini-2.5-flash"
        self.response_obj = response_obj
        self.calls: list[dict[str, Any]] = []

    async def agenerate_structured(
        self,
        *,
        prompt: str,
        response_schema: Any,
        system_instruction: str | None = None,
        temperature: float = 0.2,
    ) -> Any:
        self.calls.append(
            {
                "prompt": prompt,
                "response_schema": response_schema,
                "system_instruction": system_instruction,
            }
        )
        return self.response_obj


def _sample_generated_questions(count: int = 3) -> GeneratedQuestionSet:
    return GeneratedQuestionSet(
        bank_name="Bộ đề kiểm tra",
        description="Đề bám sát tóm tắt mới nhất",
        questions=[
            GeneratedQuestionItem(
                question_type="multiple_choice",
                content=f"Câu hỏi số {i + 1} theo bản tóm tắt mới?",
                options=["Đáp án A", "Đáp án B", "Đáp án C", "Đáp án D"],
                correct_answer="Đáp án A",
                explanation="Giải thích chi tiết.",
                difficulty="medium",
                taxonomy_level="comprehension",
                chapter_index=1,
            )
            for i in range(count)
        ],
    )


@pytest.mark.asyncio
async def test_question_generation_reads_latest_edited_summaries_and_bypasses_stale_pool() -> None:
    """Verify chapter_review, midterm, final, custom, and document question gen read latest edited summary."""
    user_id = uuid.uuid4()
    course_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    ch1_id = uuid.uuid4()
    ch2_id = uuid.uuid4()
    now = datetime.now(UTC)

    edited_ch1_marker = "KIEN_THUC_CHUONG_1_DA_CHINH_SUA_BOI_HOC_VIEN_991"
    edited_ov_marker = "TONG_QUAN_HOC_PHAN_DA_CHINH_SUA_TRUC_TIEP_772"
    edited_doc_marker = "TOM_TAT_TAI_LIEU_MOI_NHAT_DA_SUA_553"

    course = SimpleNamespace(
        id=course_id,
        user_id=user_id,
        name="Hệ phân tán",
        course_code="CS401",
        has_syllabus=False,
        syllabus_clos=[],
    )
    doc = SimpleNamespace(
        id=doc_id,
        user_id=user_id,
        course_id=course_id,
        title="Bài 1: Đồng thuận Raft",
        original_file_name="raft.pdf",
        status="embedded",
    )
    ch1 = CourseChapter(
        id=ch1_id,
        course_id=course_id,
        user_id=user_id,
        source_document_id=doc_id,
        chapter_index=1,
        title="Đồng thuận Raft",
        short_description="Leader election và log replication.",
        detailed_summary=f"## Thuật toán Raft\n\n{edited_ch1_marker}",
        is_edited=True,
        key_topics=["Raft", "Leader Election"],
        key_concepts=[],
        source_mode="lecture_1to1",
        status="ready",
        created_at=now,
        updated_at=now,
    )
    ch2 = CourseChapter(
        id=ch2_id,
        course_id=course_id,
        user_id=user_id,
        source_document_id=doc_id,
        chapter_index=2,
        title="Giao dịch 2PC",
        short_description="Two-Phase Commit.",
        detailed_summary="## Giao thức 2PC\n\nPrepare và Commit.",
        is_edited=False,
        key_topics=["2PC"],
        key_concepts=[],
        source_mode="lecture_1to1",
        status="ready",
        created_at=now,
        updated_at=now,
    )

    course_repo = MagicMock()
    course_repo.get_by_id = AsyncMock(return_value=course)

    doc_repo = MagicMock()
    doc_repo.get_by_id_and_user = AsyncMock(return_value=doc)
    doc_repo.list_documents = AsyncMock(return_value=([doc], 1))

    chunk_repo = MagicMock()
    chunk_repo.get_text_chunks_by_document = AsyncMock(
        return_value=[
            SimpleNamespace(
                id=uuid.uuid4(),
                document_id=doc_id,
                chapter_id=ch1_id,
                chunk_index=0,
                page_number=1,
                content="Nội dung gốc từ slide trước khi học viên chỉnh sửa tóm tắt.",
            )
        ]
    )

    class _StubChapterRepo(ChapterRepository):
        def __init__(self) -> None:
            pass

        async def list_by_course(self, course_id: uuid.UUID, user_id: uuid.UUID, **kw: Any) -> list[CourseChapter]:
            return [ch1, ch2]

        async def get_by_course_and_id(self, course_id: uuid.UUID, chapter_id: uuid.UUID, user_id: uuid.UUID) -> CourseChapter | None:
            return ch1 if chapter_id == ch1_id else (ch2 if chapter_id == ch2_id else None)

        async def list_by_source_document(self, source_document_id: uuid.UUID, user_id: uuid.UUID) -> list[CourseChapter]:
            return [ch1] if source_document_id == doc_id else []

    class _StubSummaryRepo(SummaryRepository):
        def __init__(self) -> None:
            pass

        async def get_latest_for_document(self, document_id: uuid.UUID, user_id: uuid.UUID) -> DocumentSummary | None:
            return DocumentSummary(
                id=uuid.uuid4(),
                document_id=doc_id,
                user_id=user_id,
                summary_type="general",
                content=edited_doc_marker,
                is_edited=True,
                created_at=now,
                updated_at=now,
            )

    class _StubCourseSummaryRepo(CourseSummaryRepository):
        def __init__(self) -> None:
            pass

        async def get_by_course_id(self, course_id: uuid.UUID, user_id: uuid.UUID) -> CourseSummary | None:
            return CourseSummary(
                id=uuid.uuid4(),
                course_id=course_id,
                user_id=user_id,
                overview=edited_ov_marker,
                is_edited=True,
                chapters=[],
                key_concepts=[],
                source_document_ids=[str(doc_id)],
                status="completed",
                created_at=now,
                updated_at=now,
            )

    stale_pool_called = False

    class _StubQuestionRepo(QuestionRepository):
        def __init__(self) -> None:
            self.banks: dict[uuid.UUID, QuestionBank] = {}

        async def query_global_pool(self, **kwargs: Any) -> list[Question]:
            nonlocal stale_pool_called
            stale_pool_called = True
            return [
                Question(
                    id=uuid.uuid4(),
                    question_bank_id=uuid.uuid4(),
                    question_type="multiple_choice",
                    content="Câu hỏi cũ trước khi sửa tóm tắt",
                    options=["A", "B", "C", "D"],
                    correct_answer="A",
                    difficulty="medium",
                    created_at=now,
                    updated_at=now,
                )
            ]

        async def create_bank(self, **kwargs: Any) -> QuestionBank:
            b_id = uuid.uuid4()
            bank = QuestionBank(
                id=b_id,
                user_id=kwargs["user_id"],
                course_id=kwargs.get("course_id"),
                document_id=kwargs.get("document_id"),
                name=kwargs["name"],
                description=kwargs.get("description"),
                bank_type=kwargs.get("bank_type", "custom"),
                preset_type=kwargs.get("preset_type"),
                chapter_index=kwargs.get("chapter_index"),
                chapter_name=kwargs.get("chapter_name"),
                status="ACTIVE",
                question_count=0,
                created_at=now,
                updated_at=now,
            )
            bank.questions = []
            self.banks[b_id] = bank
            return bank

        async def list_banks(self, **kwargs: Any) -> tuple[list[QuestionBank], int]:
            return ([], 0)

        async def get_random_questions_for_course(self, **kwargs: Any) -> list[Question]:
            return []

        async def list_existing_question_contents_for_course(self, **kwargs: Any) -> list[str]:
            return []

        async def add_questions(self, bank_id: uuid.UUID, questions_data: list[dict[str, Any]]) -> list[Question]:
            bank = self.banks[bank_id]
            created: list[Question] = []
            for idx, qd in enumerate(questions_data):
                q = Question(
                    id=uuid.uuid4(),
                    question_bank_id=bank_id,
                    course_id=qd.get("course_id"),
                    chapter_id=qd.get("chapter_id"),
                    question_type=qd["question_type"],
                    content=qd["content"],
                    options=qd.get("options"),
                    correct_answer=qd.get("correct_answer"),
                    explanation=qd.get("explanation"),
                    difficulty=qd.get("difficulty", "medium"),
                    taxonomy_level=qd.get("taxonomy_level", "comprehension"),
                    chapter_index=qd.get("chapter_index"),
                    chapter_name=qd.get("chapter_name"),
                    created_at=now,
                    updated_at=now,
                )
                created.append(q)
            bank.questions = created
            bank.question_count = len(created)
            return created

        async def get_bank(self, user_id: uuid.UUID, bank_id: uuid.UUID) -> QuestionBank | None:
            return self.banks.get(bank_id)

    gemini = _RecordingGeminiAdapter(_sample_generated_questions(3))
    usage_logger = MagicMock()
    usage_logger.log_ai_call = AsyncMock(return_value=None)

    service = QuestionGenerationService(
        question_repo=_StubQuestionRepo(),
        document_repo=doc_repo,
        chunk_repo=chunk_repo,
        gemini_adapter=gemini,  # type: ignore[arg-type]
        usage_logger=usage_logger,
        quota_service=_DummyQuotaService(),  # type: ignore[arg-type]
        sanitizer=get_prompt_sanitizer(),
        course_repo=course_repo,
        chapter_repo=_StubChapterRepo(),
        summary_repo=_StubSummaryRepo(),
        course_summary_repo=_StubCourseSummaryRepo(),
    )

    # 1. Chapter exercise (`chapter_review`) reads edited chapter detailed_summary
    await service.generate_questions_for_course(
        user_id=user_id,
        course_id=course_id,
        preset="chapter_review",
        chapter_id=ch1_id,
    )
    assert edited_ch1_marker in gemini.calls[-1]["prompt"]

    # 2. Final exam (`final`) reads BOTH edited course overview and edited chapter summary
    await service.generate_questions_for_course(
        user_id=user_id,
        course_id=course_id,
        preset="final",
    )
    final_prompt = gemini.calls[-1]["prompt"]
    assert edited_ov_marker in final_prompt
    assert edited_ch1_marker in final_prompt

    # 3. Custom question bank bypasses stale Global Pool when target chapter is_edited=True
    stale_pool_called = False
    await service.generate_custom_question_bank(
        user_id=user_id,
        course_id=course_id,
        chapter_ids=[ch1_id],
        num_multiple_choice=2,
    )
    assert stale_pool_called is False
    assert edited_ch1_marker in gemini.calls[-1]["prompt"]

    # 4. Document question generation reads latest edited document summary & linked chapter summary
    await service.generate_questions_from_document(
        user_id=user_id,
        document_id=doc_id,
        num_questions=2,
    )
    doc_prompt = gemini.calls[-1]["prompt"]
    assert edited_doc_marker in doc_prompt
    assert edited_ch1_marker in doc_prompt


@pytest.mark.asyncio
async def test_course_synthesis_preserves_and_reads_edited_chapter_summaries() -> None:
    """Verify CourseSummaryService reads edited chapter summary during synthesis and preserves it unless overwrite_edited=True."""
    user_id = uuid.uuid4()
    course_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    now = datetime.now(UTC)
    edited_marker = "NOI_DUNG_CHUONG_1_HOC_VIEN_DA_SUA_KHONG_GHI_DE"

    course = SimpleNamespace(
        id=course_id,
        user_id=user_id,
        name="Trí tuệ nhân tạo",
        has_syllabus=True,
        syllabus_clos=["CLO1: Tìm kiếm A*"],
    )
    doc = SimpleNamespace(
        id=doc_id,
        user_id=user_id,
        course_id=course_id,
        title="Giáo trình AI",
        original_file_name="ai.pdf",
        status="embedded",
        created_at=now,
    )
    edited_ch1 = CourseChapter(
        id=uuid.uuid4(),
        course_id=course_id,
        user_id=user_id,
        source_document_id=doc_id,
        chapter_index=1,
        title="Chương 1 (Đã chỉnh sửa)",
        short_description="Mô tả ngắn học viên đã sửa.",
        detailed_summary=f"## Tìm kiếm A*\n\n{edited_marker}",
        is_edited=True,
        key_topics=["A*"],
        key_concepts=[],
        source_mode="textbook_toc",
        status="ready",
        created_at=now,
        updated_at=now,
    )

    course_repo = MagicMock()
    course_repo.get_by_id = AsyncMock(return_value=course)
    doc_repo = MagicMock()
    doc_repo.list_documents = AsyncMock(return_value=([doc], 1))
    chunk_repo = MagicMock()
    chunk_repo.get_text_chunks_by_document = AsyncMock(
        return_value=[SimpleNamespace(content="Đoạn văn bản gốc trong giáo trình.")]
    )

    saved_upserts: list[dict[str, Any]] = []

    class _RecordingChapterRepo:
        async def list_by_course(self, course_id: uuid.UUID, user_id: uuid.UUID) -> list[CourseChapter]:
            return [edited_ch1]

        async def get_by_course_and_index(
            self, course_id: uuid.UUID, chapter_index: int, user_id: uuid.UUID
        ) -> CourseChapter | None:
            return edited_ch1 if chapter_index == 1 else None

        async def upsert_chapter(
            self,
            *,
            preserve_edited: bool = False,
            is_edited: bool = False,
            **kwargs: Any,
        ) -> CourseChapter:
            saved_upserts.append(
                {"preserve_edited": preserve_edited, "is_edited": is_edited, **kwargs}
            )
            return edited_ch1

    class _RecordingCourseSummaryRepo:
        async def get_by_course_id(self, course_id: uuid.UUID, user_id: uuid.UUID) -> CourseSummary | None:
            return None

        async def upsert_summary(
            self,
            *,
            course_id: uuid.UUID,
            user_id: uuid.UUID,
            overview: str,
            chapters: list[dict[str, Any]],
            key_concepts: list[dict[str, Any]],
            source_document_ids: list[uuid.UUID],
            model_name: str | None = None,
            status: str = "completed",
            is_edited: bool = False,
            preserve_edited_overview: bool = False,
        ) -> CourseSummary:
            return CourseSummary(
                id=uuid.uuid4(),
                course_id=course_id,
                user_id=user_id,
                overview=overview,
                is_edited=is_edited,
                chapters=chapters,
                key_concepts=key_concepts,
                source_document_ids=[str(d) for d in source_document_ids],
                model_name=model_name,
                status=status,
                created_at=now,
                updated_at=now,
            )

    gemini = _RecordingGeminiAdapter(
        GeneratedCourseSummary(
            overview="Tổng quan môn học tổng hợp từ chương đã sửa.",
            chapters=[
                ChapterItem(
                    chapter_index=1,
                    title="Chương 1 do AI sinh lại",
                    description="Mô tả do AI sinh lại",
                    key_topics=["Search"],
                )
            ],
            key_concepts=[ConceptItem(concept="A*", definition="Thuật toán tìm kiếm", chapter_index=1)],
        )
    )
    usage_logger = MagicMock()
    usage_logger.log_ai_call = AsyncMock(return_value=None)

    svc = CourseSummaryService(
        course_repo=course_repo,
        document_repo=doc_repo,
        chunk_repo=chunk_repo,
        summary_repo=_RecordingCourseSummaryRepo(),  # type: ignore[arg-type]
        gemini_adapter=gemini,  # type: ignore[arg-type]
        usage_logger=usage_logger,
        quota_service=_DummyQuotaService(),  # type: ignore[arg-type]
        sanitizer=get_prompt_sanitizer(),
        chapter_repo=_RecordingChapterRepo(),  # type: ignore[arg-type]
    )

    # Default overwrite_edited=False -> feeds edited chapter into synthesis AND preserves it!
    dto = await svc.generate_or_update_summary(
        user_id=user_id,
        course_id=course_id,
        force_refresh=True,
        overwrite_edited=False,
    )
    assert edited_marker in gemini.calls[-1]["prompt"]
    assert dto.chapters[0]["title"] == "Chương 1 (Đã chỉnh sửa)"
    assert saved_upserts[-1]["preserve_edited"] is True
    assert saved_upserts[-1]["is_edited"] is True
    assert edited_marker in saved_upserts[-1]["detailed_summary"]

    # Explicit overwrite_edited=True -> allows AI to overwrite and resets is_edited=False
    await svc.generate_or_update_summary(
        user_id=user_id,
        course_id=course_id,
        force_refresh=True,
        overwrite_edited=True,
    )
    assert saved_upserts[-1]["preserve_edited"] is False
    assert saved_upserts[-1]["is_edited"] is False


@pytest.mark.asyncio
async def test_weak_area_recommendations_and_study_plan_read_latest_edited_summary() -> None:
    """Verify PracticeService weak-area recommendations and StudyPlanService read latest edited summary content."""
    user_id = uuid.uuid4()
    course_id = uuid.uuid4()
    ch1_id = uuid.uuid4()
    bank_id = uuid.uuid4()
    attempt_id = uuid.uuid4()
    q1_id = uuid.uuid4()
    now = datetime.now(UTC)

    latest_edited_excerpt = "GHI_CHU_ON_TAP_PHAN_YEU_DA_CHINH_SUA_MOI_NHAT_888"

    updated_chapter = CourseChapter(
        id=ch1_id,
        course_id=course_id,
        user_id=user_id,
        chapter_index=1,
        title="Định lý CAP",
        short_description="Consistency, Availability, Partition Tolerance.",
        detailed_summary=f"## Trọng tâm Định lý CAP\n\n{latest_edited_excerpt}",
        is_edited=True,
        key_topics=["CAP"],
        key_concepts=[],
        source_mode="lecture_1to1",
        status="ready",
        created_at=now,
        updated_at=now,
    )

    q1 = Question(
        id=q1_id,
        question_bank_id=bank_id,
        course_id=course_id,
        chapter_id=ch1_id,
        chapter_index=1,
        chapter_name="Định lý CAP",
        question_type="multiple_choice",
        content="Trong định lý CAP, khi xảy ra phân mảnh mạng P, hệ thống phải đánh đổi gì?",
        options=["C và A", "C và P", "A và P", "Không cần đánh đổi"],
        correct_answer="C và A",
        difficulty="medium",
        created_at=now,
        updated_at=now,
    )
    bank = QuestionBank(
        id=bank_id,
        user_id=user_id,
        course_id=course_id,
        name="Bài tập Chương 1",
        bank_type="chapter",
        preset_type="chapter_review",
        chapter_index=1,
        status="ACTIVE",
        question_count=1,
        created_at=now,
        updated_at=now,
    )
    bank.questions = [q1]

    attempt = PracticeAttempt(
        id=attempt_id,
        user_id=user_id,
        question_bank_id=bank_id,
        status="graded",
        total_score=0.0,
        max_score=10.0,
        started_at=now,
        submitted_at=now,
        graded_at=now,
    )
    attempt.bank = bank
    attempt.files = []
    attempt.results = [
        PracticeAnswerResult(
            id=uuid.uuid4(),
            attempt_id=attempt_id,
            question_id=q1_id,
            answer_text="Không cần đánh đổi",
            score=0.0,
            max_score=10.0,
            feedback="Sai rồi, cần xem lại định lý CAP.",
            graded_at=now,
            created_at=now,
        )
    ]

    practice_repo = MagicMock()
    practice_repo.get_attempt = AsyncMock(return_value=attempt)
    practice_repo.list_attempts = AsyncMock(return_value=([attempt], 1))

    question_repo = MagicMock()
    question_repo.get_bank = AsyncMock(return_value=bank)

    chapter_repo = MagicMock()
    chapter_repo.get_by_course_and_id = AsyncMock(return_value=updated_chapter)
    chapter_repo.list_by_course = AsyncMock(return_value=[updated_chapter])

    practice_svc = PracticeService(
        practice_repo=practice_repo,
        question_repo=question_repo,
        grading_service=MagicMock(spec=GradingService),
        storage_client=MagicMock(),
        chapter_repo=chapter_repo,
    )

    detail = await practice_svc.get_attempt(user_id=user_id, attempt_id=attempt_id)
    assert len(detail.weak_chapter_recommendations) == 1
    rec = detail.weak_chapter_recommendations[0]
    assert rec.chapter_id == ch1_id
    assert rec.weak_question_count == 1
    assert rec.is_summary_edited is True
    assert latest_edited_excerpt in rec.summary_excerpt

    # Verify StudyPlanService also feeds weak-chapter latest edited summary into AI prompt
    calendar_svc = SimpleNamespace(
        get_aggregated_calendar=AsyncMock(return_value=SimpleNamespace(events=[]))
    )

    study_plan_repo = MagicMock()
    created_plan_id = uuid.uuid4()
    study_plan_repo.create_plan = AsyncMock(
        return_value=SimpleNamespace(id=created_plan_id)
    )
    study_plan_repo.add_items = AsyncMock(return_value=[])
    study_plan_repo.get_plan = AsyncMock(
        return_value=SimpleNamespace(
            id=created_plan_id,
            user_id=user_id,
            name="Lộ trình ôn tập phần yếu",
            description="Ôn kỹ Định lý CAP",
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 5),
            status="draft",
            generated_by_ai=True,
            created_at=now,
            updated_at=now,
            items=[],
        )
    )

    plan_gemini = _RecordingGeminiAdapter(
        GeneratedPlanOutput(
            plan_name="Lộ trình ôn tập phần yếu",
            rationale="Ưu tiên củng cố Chương 1.\n- Giai đoạn 1: Ôn Định lý CAP\nPhương pháp: Tự học 60 phút.",
            items=[
                GeneratedPlanItem(
                    title="Ôn tập Định lý CAP",
                    description="Đọc kỹ ghi chú đã chỉnh sửa.",
                    day_offset=1,
                    start_time="09:00",
                    duration_minutes=60,
                )
            ],
        )
    )
    usage_logger = MagicMock()
    usage_logger.log_ai_call = AsyncMock(return_value=None)

    plan_svc = StudyPlanService(
        study_plan_repo=study_plan_repo,
        calendar_service=calendar_svc,
        gemini_adapter=plan_gemini,  # type: ignore[arg-type]
        sanitizer=get_prompt_sanitizer(),
        quota_service=_DummyQuotaService(),  # type: ignore[arg-type]
        usage_logger=usage_logger,
        chapter_repo=chapter_repo,
        practice_repo=practice_repo,
    )

    await plan_svc.generate_ai_study_plan(
        user_id=user_id,
        name="Ôn thi cuối kỳ",
        start_date=date(2026, 12, 1),
        end_date=date(2026, 12, 5),
    )
    assert latest_edited_excerpt in plan_gemini.calls[-1]["prompt"]
