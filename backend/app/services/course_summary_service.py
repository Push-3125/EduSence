"""Course Summary Service for progress-based course synthesis (3 scope modes, 0 bulk full-doc reads)."""

from __future__ import annotations

import inspect
import logging
import uuid
from typing import Annotated, Any

from fastapi import Depends
from pydantic import BaseModel, Field

from app.providers.gemini_adapter import (
    GeminiAdapter,
    get_gemini_adapter,
)
from app.providers.usage_logger import AIUsageLogger, get_ai_usage_logger
from app.repositories.chapter_repo import ChapterRepository, get_chapter_repo
from app.repositories.chunk_repo import DocumentChunkRepository, get_chunk_repo
from app.repositories.course_repo import CourseRepository, get_course_repo
from app.repositories.course_summary_repo import (
    CourseSummaryDTO,
    CourseSummaryRepository,
    get_course_summary_repo,
)
from app.repositories.document_repo import DocumentRepository, get_document_repo
from app.repositories.job_repo import JobRepository
from app.repositories.summary_repo import SummaryRepository
from app.services.chapter_service import (
    CONTENT_DRIVEN_STATUS_MESSAGE,
    ChapterNotFoundError,
    ChapterService,
)
from app.services.quota_service import (
    AIQuotaService,
    get_quota_service,
)
from app.services.sanitizer import PromptSanitizer, get_prompt_sanitizer
from app.services.summary_service import (
    DEFAULT_SCOPE_MODE,
    VALID_SCOPE_MODES,
    EditedSummaryOverwriteConfirmationError,
    EmptyDocumentError,
    InvalidSummaryContentError,
    InvalidSummaryScopeError,
    SummaryDTO,
    SummaryService,
    normalize_summary_markdown,
)

logger = logging.getLogger(__name__)


class CourseSummaryError(Exception):
    """Base exception for course summary domain errors."""


class CourseNotFoundError(CourseSummaryError):
    """Raised when course does not exist or access is denied."""


class CourseSummaryNotFoundError(CourseSummaryError):
    """Raised when no course summary exists yet for the requested course."""


class CourseSummaryValidationError(CourseSummaryError):
    """Raised when inline-edited course summary content or scope payload is invalid."""


class NoEmbeddedDocumentsError(CourseSummaryError):
    """Raised when course has no documents processed and ready for synthesis."""


# ---------------------------------------------------------------------------
# Retained Structured LLM Schemas (for type compatibility)
# ---------------------------------------------------------------------------


class ChapterItem(BaseModel):
    chapter_index: int = Field(..., description="Index of chapter (1, 2, 3...)")
    title: str = Field(..., description="Title of the chapter")
    description: str = Field(..., description="Short description of topics in this chapter")
    key_topics: list[str] = Field(default_factory=list, description="Subtopics/themes covered")


class ConceptItem(BaseModel):
    concept: str = Field(..., description="Core concept or terminology")
    definition: str = Field(..., description="Pedagogical definition and significance")
    chapter_index: int = Field(1, description="Associated chapter index")


class GeneratedCourseSummary(BaseModel):
    overview: str = Field(..., description="Overview of the course, goals, and core outcomes")
    chapters: list[ChapterItem] = Field(default_factory=list, description="Extracted chapters of the course")
    key_concepts: list[ConceptItem] = Field(default_factory=list, description="Essential concepts")


# ---------------------------------------------------------------------------
# Service Implementation
# ---------------------------------------------------------------------------


class CourseSummaryService:
    """Service orchestrating progress-scoped course summarization (never bulk-summarizes all chapters)."""

    def __init__(
        self,
        course_repo: CourseRepository,
        document_repo: DocumentRepository,
        chunk_repo: DocumentChunkRepository,
        summary_repo: CourseSummaryRepository,
        gemini_adapter: GeminiAdapter,
        usage_logger: AIUsageLogger,
        quota_service: AIQuotaService,
        sanitizer: PromptSanitizer,
        chapter_repo: ChapterRepository | None = None,
        doc_summary_repo: SummaryRepository | None = None,
    ) -> None:
        self.course_repo = course_repo
        self.document_repo = document_repo
        self.chunk_repo = chunk_repo
        self.summary_repo = summary_repo
        self.gemini_adapter = gemini_adapter
        self.usage_logger = usage_logger
        self.quota_service = quota_service
        self.sanitizer = sanitizer
        self.chapter_repo = chapter_repo
        self.doc_summary_repo = doc_summary_repo
        self._last_scoped_summary: SummaryDTO | None = None

    @property
    def last_scoped_summary(self) -> SummaryDTO | None:
        return self._last_scoped_summary

    async def get_summary(
        self, user_id: uuid.UUID, course_id: uuid.UUID
    ) -> CourseSummaryDTO | None:
        """Fetch existing course summary strictly scoped to user and course."""
        summary = await self.summary_repo.get_by_course_id(course_id=course_id, user_id=user_id)
        if not summary:
            return None
        return CourseSummaryDTO.from_orm(summary)

    async def get_summary_with_syllabus_status(
        self, user_id: uuid.UUID, course_id: uuid.UUID
    ) -> tuple[CourseSummaryDTO | None, dict[str, Any]]:
        """Fetch course summary along with syllabus/content-driven status metadata."""
        course = await self.course_repo.get_by_id(course_id=course_id, user_id=user_id)
        if not course:
            raise CourseNotFoundError(f"Course {course_id} not found or access denied.")

        has_syllabus = bool(getattr(course, "has_syllabus", False) or False)
        raw_mode = getattr(course, "reference_mode", None)
        reference_mode = (
            raw_mode
            if raw_mode in ("syllabus", "content_driven")
            else ("syllabus" if has_syllabus else "content_driven")
        )
        syllabus_status_message = None if has_syllabus else CONTENT_DRIVEN_STATUS_MESSAGE

        summary = await self.summary_repo.get_by_course_id(course_id=course_id, user_id=user_id)
        dto = CourseSummaryDTO.from_orm(summary) if summary else None
        return dto, {
            "has_syllabus": has_syllabus,
            "reference_mode": reference_mode,
            "syllabus_status_message": syllabus_status_message,
        }

    async def update_overview(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        content: str,
    ) -> CourseSummaryDTO:
        """Overwrite course-level overview Markdown in place and mark is_edited=True (0 AI tokens)."""
        try:
            clean_content = normalize_summary_markdown(content)
        except InvalidSummaryContentError as exc:
            raise CourseSummaryValidationError(str(exc)) from exc

        course = await self.course_repo.get_by_id(course_id=course_id, user_id=user_id)
        if not course:
            raise CourseNotFoundError(f"Course {course_id} not found or access denied.")

        if hasattr(self.summary_repo, "update_overview_content"):
            updated = await self.summary_repo.update_overview_content(
                course_id=course_id,
                user_id=user_id,
                content=clean_content,
            )
        else:
            existing = await self.summary_repo.get_by_course_id(
                course_id=course_id,
                user_id=user_id,
            )
            if existing is not None:
                existing.overview = clean_content
                existing.is_edited = True
            updated = existing

        if not updated:
            raise CourseSummaryNotFoundError(
                f"No summary exists yet for course {course_id}."
            )
        return CourseSummaryDTO.from_orm(updated)

    def _build_progress_summary_delegate(self) -> SummaryService:
        db_session = getattr(self.summary_repo, "session", None)
        doc_sum_repo = self.doc_summary_repo or (
            SummaryRepository(db_session) if db_session is not None else None
        )
        job_repo = JobRepository(db_session) if db_session is not None else None
        return SummaryService(
            summary_repo=doc_sum_repo,  # type: ignore[arg-type]
            document_repo=self.document_repo,
            chunk_repo=self.chunk_repo,
            job_repo=job_repo,  # type: ignore[arg-type]
            gemini_adapter=self.gemini_adapter,
            usage_logger=self.usage_logger,
            quota_service=self.quota_service,
            sanitizer=self.sanitizer,
            chapter_repo=self.chapter_repo,
            course_repo=self.course_repo,
        )

    async def generate_or_update_summary(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        plan_code: str = "free",
        force_refresh: bool = True,
        overwrite_edited: bool = False,
        scope_mode: str = DEFAULT_SCOPE_MODE,
        chapter_id: uuid.UUID | None = None,
        chapter_ids: list[uuid.UUID] | None = None,
        document_id: uuid.UUID | None = None,
    ) -> CourseSummaryDTO:
        """Execute progress-based summarization for a course in 1 of 3 scope modes.

        Discontinues whole-course bulk chapter summarization:
        - 'chapter_current' (default): summarizes ONLY the target chapter.
        - 'chapter_cluster': synthesizes >= 2 ready chapters (0 raw PDF reads).
        - 'document_outline': builds an outline from TOC/headings/opening paragraphs only.
        """
        self._last_scoped_summary = None
        clean_mode = (scope_mode or DEFAULT_SCOPE_MODE).strip().lower()
        if clean_mode not in VALID_SCOPE_MODES:
            raise InvalidSummaryScopeError(
                f"Chế độ phạm vi '{scope_mode}' không hợp lệ. Chỉ hỗ trợ: "
                f"{', '.join(sorted(VALID_SCOPE_MODES))}."
            )

        course = await self.course_repo.get_by_id(course_id=course_id, user_id=user_id)
        if not course:
            raise CourseNotFoundError(f"Course {course_id} not found or access denied.")

        existing = await self.summary_repo.get_by_course_id(course_id=course_id, user_id=user_id)
        if existing and not force_refresh and chapter_id is None and not chapter_ids and document_id is None:
            return CourseSummaryDTO.from_orm(existing)

        docs, _ = await self.document_repo.list_documents(
            user_id=user_id,
            course_id=course_id,
            status="embedded",
            limit=100,
        )
        if not docs and clean_mode != "chapter_cluster":
            raise NoEmbeddedDocumentsError(
                "Môn học chưa có tài liệu nào đã được phân tích (trạng thái 'embedded'). "
                "Vui lòng tải tài liệu lên trước khi tóm tắt."
            )
        source_doc_ids = [d.id for d in docs]

        chapter_svc = ChapterService(
            course_repo=self.course_repo,
            chapter_repo=self.chapter_repo,  # type: ignore[arg-type]
            chunk_repo=self.chunk_repo,
            summary_repo=self.summary_repo,
            gemini_adapter=self.gemini_adapter,
            usage_logger=self.usage_logger,
            sanitizer=self.sanitizer,
            quota_service=self.quota_service,
        )

        chapters_list: list[Any] = []
        if self.chapter_repo is not None:
            chapters_list = await chapter_svc.ensure_course_chapter_skeletons(
                user_id=user_id,
                course_id=course_id,
                documents=docs,
            )

        overview_text: str = existing.overview if existing is not None else ""
        preserve_edited_overview = not overwrite_edited
        summarized_chapter_indices: list[int] = []

        if clean_mode == "chapter_current":
            if self.chapter_repo is None:
                raise CourseSummaryValidationError(
                    "Không thể truy xuất danh sách chương của môn học."
                )
            target_identifier: str | uuid.UUID | None = chapter_id
            if target_identifier is None and document_id is not None:
                doc_chapters = await self.chapter_repo.list_by_source_document(
                    source_document_id=document_id,
                    user_id=user_id,
                )
                if doc_chapters:
                    pending_ch = next(
                        (ch for ch in doc_chapters if getattr(ch, "status", "") == "pending"),
                        None,
                    )
                    target_identifier = (pending_ch or doc_chapters[0]).id
            if target_identifier is None and chapters_list:
                pending_ch = next(
                    (ch for ch in chapters_list if getattr(ch, "status", "") == "pending"),
                    None,
                )
                target_identifier = (pending_ch or chapters_list[0]).id
            if target_identifier is None:
                raise NoEmbeddedDocumentsError(
                    "Môn học chưa có chương nào khả dụng để tóm tắt."
                )

            try:
                detail_dto = await chapter_svc.summarize_single_chapter(
                    user_id=user_id,
                    course_id=course_id,
                    chapter_identifier=target_identifier,
                    plan_code=plan_code,
                    overwrite_edited=overwrite_edited,
                )
            except ChapterNotFoundError as exc:
                raise InvalidSummaryScopeError(str(exc)) from exc
            except EmptyDocumentError as exc:
                raise NoEmbeddedDocumentsError(str(exc)) from exc

            summarized_chapter_indices = [detail_dto.chapter_index]
            chapters_list = await self.chapter_repo.list_by_course(
                course_id=course_id,
                user_id=user_id,
            )
            if not overview_text:
                ready_count = sum(1 for ch in chapters_list if getattr(ch, "status", "") == "ready")
                overview_text = (
                    f"Môn học {course.name} đang được tóm tắt theo tiến độ học tập "
                    f"({ready_count}/{len(chapters_list)} chương đã có bản tóm tắt trọng tâm ôn tập)."
                )

        elif clean_mode == "chapter_cluster":
            delegate = self._build_progress_summary_delegate()
            cluster_dto = await delegate.generate_cluster_summary(
                user_id=user_id,
                chapter_ids=chapter_ids or [],
                course_id=course_id,
                document_id=document_id,
                overwrite_edited=overwrite_edited,
                plan_code=plan_code,
            )
            self._last_scoped_summary = cluster_dto
            overview_text = cluster_dto.content

        else:  # document_outline
            if (
                document_id is None
                and existing is not None
                and bool(getattr(existing, "is_edited", False))
                and not overwrite_edited
            ):
                raise EditedSummaryOverwriteConfirmationError(
                    "Bản tổng quan môn học này đã được chỉnh sửa thủ công. "
                    "Vui lòng xác nhận ghi đè trước khi dựng lại khung tổng quan."
                )
            delegate = self._build_progress_summary_delegate()
            try:
                outline_dto = await delegate.generate_document_outline(
                    user_id=user_id,
                    document_id=document_id,
                    course_id=course_id,
                    overwrite_edited=overwrite_edited,
                    plan_code=plan_code,
                )
            except EmptyDocumentError as exc:
                raise NoEmbeddedDocumentsError(str(exc)) from exc
            self._last_scoped_summary = outline_dto
            overview_text = outline_dto.content
            if document_id is None and overwrite_edited:
                preserve_edited_overview = False

        chapters_payload: list[dict[str, Any]] = []
        concepts_payload: list[dict[str, Any]] = []
        for ch in chapters_list:
            chapters_payload.append(
                {
                    "chapter_index": ch.chapter_index,
                    "title": ch.title,
                    "description": ch.short_description,
                    "key_topics": list(ch.key_topics or []),
                }
            )
            for kc in list(ch.key_concepts or []):
                if isinstance(kc, dict):
                    kc_copy = dict(kc)
                    kc_copy.setdefault("chapter_index", ch.chapter_index)
                    concepts_payload.append(kc_copy)

        adapter_model = getattr(self.gemini_adapter, "model", None)
        resolved_model = (
            adapter_model
            if isinstance(adapter_model, str) and adapter_model.strip()
            else "gemini-structured"
        )

        upsert_sum_kwargs: dict[str, Any] = {
            "course_id": course_id,
            "user_id": user_id,
            "overview": overview_text or f"Khung học tập theo tiến độ môn {course.name}",
            "chapters": chapters_payload,
            "key_concepts": concepts_payload,
            "source_document_ids": source_doc_ids,
            "model_name": resolved_model,
            "status": "completed",
        }
        upsert_sum_sig = inspect.signature(self.summary_repo.upsert_summary)
        if "preserve_edited_overview" in upsert_sum_sig.parameters:
            upsert_sum_kwargs["preserve_edited_overview"] = preserve_edited_overview
        if "is_edited" in upsert_sum_sig.parameters:
            upsert_sum_kwargs["is_edited"] = False
        summary = await self.summary_repo.upsert_summary(**upsert_sum_kwargs)

        for repo in (self.summary_repo, self.chapter_repo):
            sess = getattr(repo, "session", None)
            if sess is not None and hasattr(sess, "commit"):
                commit_res = sess.commit()
                if inspect.isawaitable(commit_res):
                    await commit_res

        if summarized_chapter_indices:
            try:
                from app.worker.tasks.question_tasks import generate_course_assessments_task

                generate_course_assessments_task.delay(
                    str(course_id),
                    str(user_id),
                    plan_code=plan_code,
                    run_key=f"{course_id}:{uuid.uuid4().hex}",
                    new_ch_indices=summarized_chapter_indices,
                )
            except Exception as exc:
                logger.warning("Failed to dispatch generate_course_assessments_task: %s", exc)

        return CourseSummaryDTO.from_orm(summary)


def get_course_summary_service(
    course_repo: Annotated[CourseRepository, Depends(get_course_repo)],
    document_repo: Annotated[DocumentRepository, Depends(get_document_repo)],
    chunk_repo: Annotated[DocumentChunkRepository, Depends(get_chunk_repo)],
    summary_repo: Annotated[CourseSummaryRepository, Depends(get_course_summary_repo)],
    chapter_repo: Annotated[ChapterRepository, Depends(get_chapter_repo)],
    gemini_adapter: Annotated[GeminiAdapter, Depends(get_gemini_adapter)],
    usage_logger: Annotated[AIUsageLogger, Depends(get_ai_usage_logger)],
    quota_service: Annotated[AIQuotaService, Depends(get_quota_service)],
    sanitizer: Annotated[PromptSanitizer, Depends(get_prompt_sanitizer)],
) -> CourseSummaryService:
    """FastAPI dependency provider for CourseSummaryService (derives SummaryRepository from session)."""
    db_session = getattr(summary_repo, "session", None)
    doc_summary_repo = SummaryRepository(db_session) if db_session is not None else None
    return CourseSummaryService(
        course_repo=course_repo,
        document_repo=document_repo,
        chunk_repo=chunk_repo,
        summary_repo=summary_repo,
        gemini_adapter=gemini_adapter,
        usage_logger=usage_logger,
        quota_service=quota_service,
        sanitizer=sanitizer,
        chapter_repo=chapter_repo,
        doc_summary_repo=doc_summary_repo,
    )


__all__ = [
    "ChapterItem",
    "ConceptItem",
    "CourseNotFoundError",
    "CourseSummaryError",
    "CourseSummaryNotFoundError",
    "CourseSummaryService",
    "CourseSummaryValidationError",
    "GeneratedCourseSummary",
    "NoEmbeddedDocumentsError",
    "get_course_summary_service",
]
