"""Chapter Service for automatic chapter splitting, zero-token caching, and 0-token reads."""

from __future__ import annotations

import asyncio
import inspect
import logging
import re
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Annotated, Any

from fastapi import Depends
from pydantic import BaseModel, Field

from app.clients.ai_client import (
    get_embedding_client,
    get_llm_client,
)
from app.core.errors import (
    ChapterLockTimeoutError,
    GeminiAdapterError,
    TokenBudgetUnavailableError,
)
from app.core.interfaces import (
    EmbeddingAdapterProtocol,
    LLMAdapterProtocol,
    UsageLoggerProtocol,
)
from app.core.prompts import AI_JSON_FORMAT_INSTRUCTIONS
from app.repositories.chapter_repo import (
    ChapterRepository,
    CourseChapter,
    effective_origin_mode,
    get_chapter_repo,
)
from app.repositories.chunk_repo import (
    DocumentChunk,
    DocumentChunkRepository,
    get_chunk_repo,
)
from app.repositories.clo_repo import CLORepository, get_clo_repo
from app.repositories.course_repo import Course, CourseRepository, get_course_repo
from app.repositories.course_summary_repo import (
    CourseSummaryRepository,
    get_course_summary_repo,
)
from app.repositories.document_repo import Document
from app.services.clo_service import (
    build_sanitized_clo_context,
    sanitize_clo_text,
)
from app.services.grounded_generation import run_grounded_generation
from app.services.quota_service import AIQuotaService, QuotaError, get_quota_service
from app.services.sanitizer import PromptSanitizer, get_prompt_sanitizer
from app.services.token_budget_service import (
    TokenBudgetService,
    consume_reserved_daily_tokens,
    count_tokens,
    fit_prompt_to_budget,
    get_feature_token_budget,
    get_token_budget_service,
    truncate_text_to_tokens,
)
from app.services.usage_service import get_usage_logger

logger = logging.getLogger("edusense.services.chapters")

CONTENT_DRIVEN_STATUS_MESSAGE = (
    "Môn học chưa có Đề cương — nội dung AI đang được tổng hợp trực tiếp từ tài liệu bài giảng"
)

_HEADING_FALLBACK_RE = re.compile(
    r"^(?:chương|chapter|phần|part|module|unit)\s+(?:\d+|[ivxlcdm]+)\b[:.\-\s]*(.*)$",
    re.IGNORECASE | re.MULTILINE,
)


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class ChapterServiceError(Exception):
    """Base exception for chapter service domain errors."""


class ChapterCourseNotFoundError(ChapterServiceError):
    """Raised when the target course does not exist or is not owned by the user."""


class ChapterNotFoundError(ChapterServiceError):
    """Raised when the target chapter does not exist or is not owned by the user."""


class ChapterEditedConflictError(ChapterServiceError):
    """Raised when re-summarizing a manually edited chapter without confirm_overwrite=True (YC 1/4)."""


class ChapterGroundingError(ChapterServiceError):
    """Raised when generated chapter summary fails document grounding verification."""


CHAPTER_GENERATING_STALE_SECONDS: int = 300
DEFAULT_WORKER_LOCK_TIMEOUT_MS: int = 45_000


class ChapterAlreadyGeneratingError(ChapterServiceError):
    """Raised when a chapter is already actively generating a summary."""


class ChapterEmptySourceError(ChapterServiceError):
    """Raised when a chapter has no readable chunks for summarization."""


def _normalize_source_bucket(role: str | None) -> str:
    norm = (role or "lecture").strip().lower()
    if norm == "textbook":
        return "textbook"
    if norm == "other":
        return "other"
    return "lecture"


def pack_chapter_chunks_by_source_budget(
    chunks_with_roles: list[tuple[str, str]],
    *,
    max_tokens: int,
) -> list[str]:
    """Allocate chapter context budget across textbook (70%), lecture (30%), and other (15%) with spillover."""
    if max_tokens <= 0:
        return []

    buckets: dict[str, list[tuple[int, str, int]]] = {"textbook": [], "lecture": [], "other": []}
    for orig_pos, (raw_text, role) in enumerate(chunks_with_roles):
        clean = (raw_text or "").strip()
        if not clean:
            continue
        tok = max(1, count_tokens(clean))
        buckets[_normalize_source_bucket(role)].append((orig_pos, clean, tok))

    active = [name for name in ("textbook", "lecture", "other") if buckets[name]]
    if not active:
        return []

    target_budgets: dict[str, int] = {"textbook": 0, "lecture": 0, "other": 0}
    if len(active) == 1:
        target_budgets[active[0]] = max_tokens
    elif "textbook" in active and "lecture" in active and "other" not in active:
        tb_b = int(max_tokens * 0.70)
        target_budgets["textbook"] = tb_b
        target_budgets["lecture"] = max_tokens - tb_b
    elif "textbook" in active and "lecture" in active and "other" in active:
        other_b = int(max_tokens * 0.15)
        lec_b = int(max_tokens * 0.30)
        target_budgets["other"] = other_b
        target_budgets["lecture"] = lec_b
        target_budgets["textbook"] = max_tokens - other_b - lec_b
    else:
        primary = "textbook" if "textbook" in active else "lecture"
        other_b = int(max_tokens * 0.15)
        target_budgets["other"] = other_b
        target_budgets[primary] = max_tokens - other_b

    selected: list[tuple[int, str]] = []
    remaining_items: dict[str, list[tuple[int, str, int]]] = {}
    used_tokens = 0

    for name in active:
        quota = target_budgets[name]
        bucket_used = 0
        leftover: list[tuple[int, str, int]] = []
        blocked = False
        for item in buckets[name]:
            pos, txt, tok = item
            if not blocked and bucket_used + tok <= quota:
                selected.append((pos, txt))
                bucket_used += tok
                used_tokens += tok
            else:
                blocked = True
                leftover.append(item)
        if leftover:
            remaining_items[name] = leftover

    # Spillover pool: redistribute unused quota from smaller buckets to larger ones
    spillover = max(0, max_tokens - used_tokens)
    while spillover > 0 and remaining_items:
        progressed = False
        for name in ("textbook", "lecture", "other"):
            items = remaining_items.get(name)
            if not items:
                remaining_items.pop(name, None)
                continue
            pos, txt, tok = items[0]
            if tok <= spillover:
                selected.append((pos, txt))
                spillover -= tok
                items.pop(0)
                if not items:
                    remaining_items.pop(name, None)
                progressed = True
        if not progressed:
            break

    if spillover >= 120 and remaining_items:
        for name in ("textbook", "lecture", "other"):
            items = remaining_items.get(name)
            if items:
                pos, txt, _tok = items[0]
                truncated = truncate_text_to_tokens(txt, spillover).strip()
                if truncated:
                    selected.append((pos, truncated))
                break

    selected.sort(key=lambda pair: pair[0])
    return [txt for _pos, txt in selected]


# ---------------------------------------------------------------------------
# Domain DTOs
# ---------------------------------------------------------------------------


def _chapter_has_summary(ch: CourseChapter) -> bool:
    return bool(ch.status == "ready" and (ch.detailed_summary or "").strip())


def _supports_kwarg(fn: Any, kwarg: str) -> bool:
    try:
        params = inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return False
    return kwarg in params or any(
        p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()
    )


@dataclass
class CourseSyllabusMetadataDTO:
    """Course syllabus availability and reference mode metadata."""

    course_id: uuid.UUID
    has_syllabus: bool
    reference_mode: str
    syllabus_clos: list[Any] = field(default_factory=list)
    syllabus_status_message: str | None = None


@dataclass
class ChapterSummaryDTO:
    """Lightweight chapter DTO for 0-token course chapter list responses."""

    id: uuid.UUID
    course_id: uuid.UUID
    chapter_index: int
    title: str
    short_description: str
    source_document_id: uuid.UUID | None
    start_page: int | None
    end_page: int | None
    source_mode: str
    status: str
    updated_at: datetime
    is_edited: bool = False
    has_summary: bool = False
    clo_ids: list[str] = field(default_factory=list)
    summary_scope_mode: str = "chapter_current"


@dataclass
class ChapterDetailDTO:
    """Full chapter DTO for 0-token chapter detail reading view."""

    id: uuid.UUID
    course_id: uuid.UUID
    course_title: str
    chapter_index: int
    title: str
    short_description: str
    detailed_summary: str
    key_topics: list[str]
    key_concepts: list[dict[str, Any]]
    source_document_id: uuid.UUID | None
    start_page: int | None
    end_page: int | None
    start_chunk_index: int | None
    end_chunk_index: int | None
    source_mode: str
    status: str
    created_at: datetime
    updated_at: datetime
    is_edited: bool = False
    has_summary: bool = False
    clo_ids: list[str] = field(default_factory=list)
    summary_scope_mode: str = "chapter_current"


# ---------------------------------------------------------------------------
# Structured LLM Output Schemas
# ---------------------------------------------------------------------------


class ExtractedCLOItem(BaseModel):
    code: str = Field(..., description="CLO identifier (e.g. CLO1, G1)")
    description: str = Field(..., description="Learning outcome statement")
    topics: list[str] = Field(default_factory=list, description="Associated syllabus topics")


class ExtractedSyllabusCLOs(BaseModel):
    clos: list[ExtractedCLOItem] = Field(default_factory=list)


class TextbookTOCEntry(BaseModel):
    title: str = Field(..., description="Chapter title extracted from textbook TOC or headings")
    start_chunk_index: int = Field(..., ge=0, description="Inclusive start chunk index")
    end_chunk_index: int = Field(..., ge=0, description="Inclusive end chunk index")
    start_page: int | None = Field(default=None, description="Optional start page")
    end_page: int | None = Field(default=None, description="Optional end page")


class ExtractedTextbookTOC(BaseModel):
    chapters: list[TextbookTOCEntry] = Field(default_factory=list)


class ChapterConceptItem(BaseModel):
    concept: str = Field(..., description="Key concept or term")
    definition: str = Field(..., description="Clear academic definition and significance")


class GeneratedChapterContent(BaseModel):
    title: str = Field(..., description="Clean chapter title")
    short_description: str = Field(
        ...,
        description="Concise 2-3 sentence introduction summarizing the chapter focus",
    )
    detailed_summary: str = Field(
        ...,
        description="Comprehensive Markdown summary covering all core knowledge of the chapter",
    )
    key_topics: list[str] = Field(default_factory=list, description="Main subtopics covered")
    key_concepts: list[ChapterConceptItem] = Field(
        default_factory=list,
        description="Core concepts and definitions acting as implicit knowledge framework",
    )


# ---------------------------------------------------------------------------
# Service Implementation
# ---------------------------------------------------------------------------


class ChapterService:
    """Orchestrates automatic chapter splitting, zero-token caching, and 0-token reads."""

    def __init__(
        self,
        course_repo: CourseRepository,
        chapter_repo: ChapterRepository,
        chunk_repo: DocumentChunkRepository | None = None,
        summary_repo: CourseSummaryRepository | None = None,
        gemini_adapter: LLMAdapterProtocol | None = None,
        usage_logger: UsageLoggerProtocol | None = None,
        sanitizer: PromptSanitizer | None = None,
        clo_repo: CLORepository | None = None,
        embedding_adapter: EmbeddingAdapterProtocol | None = None,
        quota_service: AIQuotaService | None = None,
        token_budget_service: TokenBudgetService | None = None,
    ) -> None:
        self.course_repo = course_repo
        self.chapter_repo = chapter_repo
        self.chunk_repo = chunk_repo
        self.summary_repo = summary_repo
        self.gemini_adapter = gemini_adapter
        self.usage_logger = usage_logger
        self.sanitizer = sanitizer
        self.clo_repo = clo_repo
        self.embedding_adapter = embedding_adapter
        self.quota_service = quota_service
        self.token_budget_service = token_budget_service

    @staticmethod
    def build_syllabus_metadata(course: Course) -> CourseSyllabusMetadataDTO:
        """Compute syllabus availability flags and status message for a Course ORM."""
        has_syllabus = bool(getattr(course, "has_syllabus", False) or False)
        raw_mode = getattr(course, "reference_mode", None)
        reference_mode = (
            raw_mode
            if raw_mode in ("syllabus", "content_driven")
            else ("syllabus" if has_syllabus else "content_driven")
        )
        raw_clos = getattr(course, "syllabus_clos", None)
        syllabus_clos = list(raw_clos) if isinstance(raw_clos, list) else []
        status_message = None if has_syllabus else CONTENT_DRIVEN_STATUS_MESSAGE
        return CourseSyllabusMetadataDTO(
            course_id=course.id,
            has_syllabus=has_syllabus,
            reference_mode=reference_mode,
            syllabus_clos=syllabus_clos,
            syllabus_status_message=status_message,
        )

    async def get_course_syllabus_metadata(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
    ) -> CourseSyllabusMetadataDTO:
        """Fetch course syllabus metadata enforcing strict tenant isolation (0 AI tokens)."""
        course = await self.course_repo.get_by_id_and_user(course_id=course_id, user_id=user_id)
        if not course:
            raise ChapterCourseNotFoundError(f"Course {course_id} not found.")
        return self.build_syllabus_metadata(course)

    async def list_chapters(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
    ) -> tuple[list[ChapterSummaryDTO], CourseSyllabusMetadataDTO]:
        """List all chapters of a course ordered by chapter_index ASC (0 AI tokens)."""
        course = await self.course_repo.get_by_id_and_user(course_id=course_id, user_id=user_id)
        if not course:
            raise ChapterCourseNotFoundError(f"Course {course_id} not found.")

        chapters = await self.chapter_repo.list_by_course(course_id=course_id, user_id=user_id)
        metadata = self.build_syllabus_metadata(course)
        items = [
            ChapterSummaryDTO(
                id=ch.id,
                course_id=ch.course_id,
                chapter_index=ch.chapter_index,
                title=ch.title,
                short_description=ch.short_description,
                source_document_id=ch.source_document_id,
                start_page=ch.start_page,
                end_page=ch.end_page,
                source_mode=ch.source_mode,
                status=ch.status,
                updated_at=ch.updated_at,
                is_edited=bool(getattr(ch, "is_edited", False)),
                has_summary=_chapter_has_summary(ch),
                clo_ids=[str(c) for c in (getattr(ch, "clo_ids", None) or [])],
                summary_scope_mode=getattr(ch, "summary_scope_mode", None) or "chapter_current",
            )
            for ch in chapters
        ]
        return items, metadata

    async def get_chapter_detail(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        chapter_identifier: str | uuid.UUID,
    ) -> ChapterDetailDTO:
        """Fetch full cached chapter detail by UUID or integer chapter_index (0 AI tokens)."""
        course = await self.course_repo.get_by_id_and_user(course_id=course_id, user_id=user_id)
        if not course:
            raise ChapterCourseNotFoundError(f"Course {course_id} not found.")

        chapter: CourseChapter | None = None
        if isinstance(chapter_identifier, uuid.UUID):
            chapter = await self.chapter_repo.get_by_course_and_id(
                course_id=course_id,
                chapter_id=chapter_identifier,
                user_id=user_id,
            )
        else:
            raw_id = str(chapter_identifier).strip()
            try:
                parsed_uuid = uuid.UUID(raw_id)
            except ValueError:
                if raw_id.isdigit():
                    chapter = await self.chapter_repo.get_by_course_and_index(
                        course_id=course_id,
                        chapter_index=int(raw_id),
                        user_id=user_id,
                    )
            else:
                chapter = await self.chapter_repo.get_by_course_and_id(
                    course_id=course_id,
                    chapter_id=parsed_uuid,
                    user_id=user_id,
                )

        if not chapter:
            raise ChapterNotFoundError(
                f"Chapter '{chapter_identifier}' not found in course '{course_id}'."
            )

        return self._to_detail_dto(course, chapter)

    @staticmethod
    def _to_detail_dto(course: Any, chapter: Any) -> ChapterDetailDTO:
        return ChapterDetailDTO(
            id=chapter.id,
            course_id=chapter.course_id,
            course_title=course.name,
            chapter_index=chapter.chapter_index,
            title=chapter.title,
            short_description=chapter.short_description,
            detailed_summary=chapter.detailed_summary,
            key_topics=list(chapter.key_topics or []),
            key_concepts=list(chapter.key_concepts or []),
            source_document_id=chapter.source_document_id,
            start_page=chapter.start_page,
            end_page=chapter.end_page,
            start_chunk_index=chapter.start_chunk_index,
            end_chunk_index=chapter.end_chunk_index,
            source_mode=chapter.source_mode,
            status=chapter.status,
            created_at=chapter.created_at,
            updated_at=chapter.updated_at,
            is_edited=bool(getattr(chapter, "is_edited", False)),
            has_summary=_chapter_has_summary(chapter),
            clo_ids=[str(c) for c in (getattr(chapter, "clo_ids", None) or [])],
            summary_scope_mode=getattr(chapter, "summary_scope_mode", None) or "chapter_current",
        )

    async def _acquire_course_lock(
        self,
        course_id: uuid.UUID,
        *,
        lock_timeout_ms: int | None = None,
    ) -> None:
        lock_fn = getattr(self.chapter_repo, "acquire_course_lock", None)
        if callable(lock_fn):
            await lock_fn(course_id, lock_timeout_ms=lock_timeout_ms)

    async def _commit_if_session(self) -> None:
        db_session = getattr(self.chapter_repo, "session", None)
        if db_session is not None and hasattr(db_session, "commit"):
            commit_res = db_session.commit()
            if inspect.isawaitable(commit_res):
                await commit_res

    async def _restore_chapter_status_on_abort(
        self,
        *,
        course_id: uuid.UUID,
        chapter_id: uuid.UUID,
        user_id: uuid.UUID,
        previous_status: str,
    ) -> None:
        """Best-effort revert of 'generating' status via repository fresh-session helper."""
        try:
            restore_fn = getattr(self.chapter_repo, "restore_status_on_abort", None)
            db_session = getattr(self.chapter_repo, "session", None)
            if callable(restore_fn) and hasattr(db_session, "get_bind"):
                await restore_fn(
                    course_id=course_id,
                    chapter_id=chapter_id,
                    user_id=user_id,
                    previous_status=previous_status,
                )
                return

            await self._acquire_course_lock(course_id, lock_timeout_ms=3000)
            revert_chapter = await self.chapter_repo.get_by_course_and_id(
                course_id=course_id, chapter_id=chapter_id, user_id=user_id
            )
            if revert_chapter is not None and getattr(revert_chapter, "status", None) == "generating":
                await self.chapter_repo.update(
                    revert_chapter,
                    status=previous_status,
                    generating_started_at=None,
                )
                await self._commit_if_session()
        except Exception:
            logger.exception(
                "Failed to revert 'generating' status for chapter '%s' in course '%s'.",
                chapter_id,
                course_id,
            )

    async def edit_chapter_summary(
        self,
        *,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        chapter_id: uuid.UUID,
        title: str | None = None,
        short_description: str | None = None,
        detailed_summary: str | None = None,
        key_topics: list[str] | None = None,
        key_concepts: list[dict[str, Any]] | None = None,
    ) -> ChapterDetailDTO:
        """Inline edit a chapter summary (YC 1), setting is_edited=True."""
        course = await self.course_repo.get_by_id_and_user(course_id=course_id, user_id=user_id)
        if not course:
            raise ChapterCourseNotFoundError(f"Course {course_id} not found.")
        await self._acquire_course_lock(course_id, lock_timeout_ms=3000)
        # Re-fetch course and chapter after acquire_course_lock()'s expire_all()
        course = await self.course_repo.get_by_id_and_user(course_id=course_id, user_id=user_id)
        if not course:
            raise ChapterCourseNotFoundError(f"Course {course_id} not found.")
        chapter = await self.chapter_repo.get_by_course_and_id(
            course_id=course_id, chapter_id=chapter_id, user_id=user_id
        )
        if not chapter:
            raise ChapterNotFoundError(f"Chapter '{chapter_id}' not found in course '{course_id}'.")

        updates: dict[str, Any] = {"is_edited": True}
        if title is not None and title.strip():
            updates["title"] = title.strip()[:500]
        if short_description is not None:
            updates["short_description"] = short_description.strip()
        if detailed_summary is not None:
            updates["detailed_summary"] = detailed_summary.strip()
            if detailed_summary.strip():
                updates["status"] = "ready"
        if key_topics is not None:
            updates["key_topics"] = [str(t).strip() for t in key_topics if str(t).strip()]
        if key_concepts is not None:
            updates["key_concepts"] = key_concepts

        updated = await self.chapter_repo.update(chapter, **updates)
        await self._sync_course_summary_chapters(
            course=course, user_id=user_id, source_document_id=updated.source_document_id
        )
        return self._to_detail_dto(course, updated)

    async def summarize_chapter(
        self,
        *,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        chapter_id: uuid.UUID,
        plan_code: str = "free",
        confirm_overwrite: bool = False,
    ) -> ChapterDetailDTO:
        """On-demand chapter_current summarization (QĐ #8 Phương án A, YC 4, YC 5, Audit #14/#18)."""
        course = await self.course_repo.get_by_id_and_user(course_id=course_id, user_id=user_id)
        if not course:
            raise ChapterCourseNotFoundError(f"Course {course_id} not found.")
        chapter = await self.chapter_repo.get_by_course_and_id(
            course_id=course_id, chapter_id=chapter_id, user_id=user_id
        )
        if not chapter:
            raise ChapterNotFoundError(f"Chapter '{chapter_id}' not found in course '{course_id}'.")

        if bool(getattr(chapter, "is_edited", False)) and not confirm_overwrite:
            raise ChapterEditedConflictError(
                "Chương này đã được chỉnh sửa thủ công. Vui lòng xác nhận ghi đè (confirm_overwrite=true) nếu "
                "muốn AI tóm tắt lại."
            )

        if self.chunk_repo is None:
            raise ChapterServiceError("DocumentChunkRepository is required to summarize a chapter.")

        chunks_with_roles: list[tuple[Any, str]] = []
        primary_with_role_fn = getattr(self.chunk_repo, "get_text_chunks_with_role_by_chapter", None)
        primary_plain_fn = getattr(self.chunk_repo, "get_text_chunks_by_chapter", None)
        if inspect.iscoroutinefunction(primary_with_role_fn):
            chunks_with_roles = list(
                await primary_with_role_fn(user_id=user_id, chapter_id=chapter.id)
            )
        elif inspect.iscoroutinefunction(primary_plain_fn):
            plain_chunks = await primary_plain_fn(user_id=user_id, chapter_id=chapter.id)
            chunks_with_roles = [(c, "lecture") for c in plain_chunks]

        # Legacy range fallback (pre-backfill chapters before Contract migration)
        if not chunks_with_roles and chapter.source_document_id is not None:
            doc_chunks = await self.chunk_repo.get_text_chunks_by_document(chapter.source_document_id)
            legacy_chunks: list[DocumentChunk] = []
            if chapter.start_chunk_index is not None and chapter.end_chunk_index is not None:
                start_idx = chapter.start_chunk_index
                end_idx = chapter.end_chunk_index
                legacy_chunks = [
                    c for c in doc_chunks
                    if start_idx <= c.chunk_index <= end_idx
                ]
            if not legacy_chunks:
                # Never fall back to whole document when sibling chapters share the same source file
                sibling_count = 1
                list_by_doc = getattr(self.chapter_repo, "list_by_source_document", None)
                if callable(list_by_doc):
                    siblings = await list_by_doc(
                        source_document_id=chapter.source_document_id,
                        user_id=user_id,
                    )
                    if isinstance(siblings, list):
                        sibling_count = len(siblings)
                if sibling_count > 1:
                    raise ChapterServiceError(
                        "Chương này chưa được gắn phạm vi đoạn văn bản hợp lệ trong tài liệu nguồn. "
                        "Vui lòng kiểm tra lại cấu trúc chương hoặc tài liệu gốc."
                    )
                legacy_chunks = doc_chunks
            chunks_with_roles = [(c, "lecture") for c in legacy_chunks]

        if not chunks_with_roles:
            raise ChapterEmptySourceError("Chưa có dữ liệu văn bản cho chương này để tóm tắt.")

        # Fetch only target chapter's mapped CLOs (YC 5)
        target_clos: list[Any] = []
        if self.clo_repo is not None:
            target_clos = await self.clo_repo.get_chapter_clos(chapter_id=chapter.id, user_id=user_id)
            if not target_clos:
                target_clos = await self.clo_repo.list_by_course(course_id=course_id, user_id=user_id)
        clo_ids_out = [str(c.id) for c in target_clos]

        previous_status = chapter.status if chapter.status != "generating" else (
            "ready" if (chapter.detailed_summary or "").strip() else "pending"
        )
        default_title = chapter.title
        chapter_index = chapter.chapter_index
        chapter_source_doc_id = chapter.source_document_id
        chapter_start_page = chapter.start_page
        chapter_end_page = chapter.end_page
        chapter_start_chunk = chapter.start_chunk_index
        chapter_end_chunk = chapter.end_chunk_index
        chapter_source_mode = chapter.source_mode
        chapter_created_at = getattr(chapter, "created_at", None) or datetime.now(UTC)
        course_snapshot = SimpleNamespace(
            id=course.id,
            user_id=course.user_id,
            name=course.name,
            has_syllabus=bool(getattr(course, "has_syllabus", False)),
            syllabus_clos=list(getattr(course, "syllabus_clos", None) or []),
        )
        chunk_snapshots: list[Any] = [
            SimpleNamespace(
                id=getattr(c, "id", None),
                chunk_index=c.chunk_index,
                page_number=getattr(c, "page_number", None),
                content=c.content,
                document_role=role,
            )
            for c, role in chunks_with_roles
        ]
        clo_snapshots: list[Any] = [
            SimpleNamespace(
                id=c.id,
                code=getattr(c, "code", ""),
                description=getattr(c, "description", ""),
            )
            for c in target_clos
        ]

        await self._acquire_course_lock(course_id, lock_timeout_ms=3000)
        locked_chapter = await self.chapter_repo.get_by_course_and_id(
            course_id=course_id, chapter_id=chapter_id, user_id=user_id
        )
        if not locked_chapter:
            raise ChapterNotFoundError(f"Chapter '{chapter_id}' not found in course '{course_id}'.")
        if getattr(locked_chapter, "status", None) == "generating":
            started_at = getattr(locked_chapter, "generating_started_at", None) or getattr(
                locked_chapter, "updated_at", None
            )
            if started_at is not None:
                if started_at.tzinfo is None:
                    started_at = started_at.replace(tzinfo=UTC)
                if (datetime.now(UTC) - started_at).total_seconds() < CHAPTER_GENERATING_STALE_SECONDS:
                    raise ChapterAlreadyGeneratingError(
                        "Chương này đang được AI tóm tắt. Vui lòng chờ giây lát và thử lại."
                    )
            logger.warning(
                "Recovering stale 'generating' chapter '%s' in course '%s' (started_at=%s).",
                chapter_id,
                course_id,
                started_at,
            )

        now_started = datetime.now(UTC)
        generating_updates: dict[str, Any] = {"status": "generating"}
        if _supports_kwarg(self.chapter_repo.update, "generating_started_at") or hasattr(
            locked_chapter, "generating_started_at"
        ):
            generating_updates["generating_started_at"] = now_started
        await self.chapter_repo.update(locked_chapter, **generating_updates)
        await self._commit_if_session()

        try:
            generated, status_val, _conf_score, _conf_level = await self._generate_chapter_summary(
                course=course_snapshot,
                default_title=default_title,
                chunks=chunk_snapshots,
                user_id=user_id,
                plan_code=plan_code,
                target_clos=clo_snapshots,
            )
        except BaseException:
            await asyncio.shield(
                self._restore_chapter_status_on_abort(
                    course_id=course_id,
                    chapter_id=chapter_id,
                    user_id=user_id,
                    previous_status=previous_status,
                )
            )
            raise

        # Acquire lock and re-fetch fresh course & chapter AFTER LLM completes
        await self._acquire_course_lock(course_id, lock_timeout_ms=3000)
        fresh_course = await self.course_repo.get_by_id_and_user(course_id=course_id, user_id=user_id)
        fresh_chapter = await self.chapter_repo.get_by_course_and_id(
            course_id=course_id, chapter_id=chapter_id, user_id=user_id
        )
        if not fresh_course or not fresh_chapter:
            logger.info(
                "Skipping chapter summary persistence for '%s' in course '%s' because chapter/course was deleted or merged during LLM call.",  # noqa: E501
                chapter_id,
                course_id,
            )
            now_done = datetime.now(UTC)
            resolved_snapshot_title = (
                default_title
                if (default_title or "").strip()
                else (generated.title or f"Chương {chapter_index}")
            )
            snapshot_chapter = SimpleNamespace(
                id=chapter_id,
                course_id=course_id,
                chapter_index=chapter_index,
                title=resolved_snapshot_title,
                short_description=generated.short_description,
                detailed_summary=generated.detailed_summary,
                key_topics=list(generated.key_topics or []),
                key_concepts=[c.model_dump() for c in (generated.key_concepts or [])],
                source_document_id=chapter_source_doc_id,
                start_page=chapter_start_page,
                end_page=chapter_end_page,
                start_chunk_index=chapter_start_chunk,
                end_chunk_index=chapter_end_chunk,
                source_mode=chapter_source_mode,
                status=status_val,
                created_at=chapter_created_at,
                updated_at=now_done,
                is_edited=False,
                clo_ids=clo_ids_out,
                summary_scope_mode="chapter_current",
            )
            return self._to_detail_dto(course_snapshot, snapshot_chapter)

        # Preserve real chapter title from uploaded file/TOC instead of letting AI rename it
        resolved_title = (
            fresh_chapter.title
            if (fresh_chapter.title or "").strip()
            else (generated.title or f"Chương {chapter_index}")
        )
        updated = await self.chapter_repo.update(
            fresh_chapter,
            title=resolved_title,
            short_description=generated.short_description,
            detailed_summary=generated.detailed_summary,
            key_topics=list(generated.key_topics or []),
            key_concepts=[c.model_dump() for c in (generated.key_concepts or [])],
            status=status_val,
            generating_started_at=None,
            is_edited=False,
            clo_ids=clo_ids_out,
            summary_scope_mode="chapter_current",
        )
        await self._sync_course_summary_chapters(
            course=fresh_course, user_id=user_id, source_document_id=updated.source_document_id
        )
        return self._to_detail_dto(fresh_course, updated)

    # -----------------------------------------------------------------------
    # Background Ingestion Pipeline: Syllabus Extraction & Chapter Splitting
    # -----------------------------------------------------------------------

    async def process_document_post_ingestion(
        self,
        document: Document,
    ) -> list[CourseChapter]:
        """Run syllabus CLO extraction or chapter splitting after document reaches 'embedded'."""
        if document.course_id is None or document.status != "embedded":
            return []

        course = await self.course_repo.get_by_id_and_user(
            course_id=document.course_id,
            user_id=document.user_id,
        )
        if course is None:
            logger.warning(
                "Skipping post-ingestion chapter processing: course %s not found for user %s",
                document.course_id,
                document.user_id,
            )
            return []

        if self.chunk_repo is None:
            raise ChapterServiceError("DocumentChunkRepository is required for chapter processing.")

        chunks = await self.chunk_repo.get_text_chunks_by_document(document.id)
        if not chunks:
            return []

        doc_role = getattr(document, "document_role", None) or "lecture"

        if doc_role == "syllabus":
            await self._process_syllabus_document(course=course, document=document, chunks=chunks)
            return []

        if doc_role == "other":
            return []

        if doc_role == "textbook":
            created_chapters = await self._process_textbook_document(
                course=course,
                document=document,
                chunks=chunks,
            )
        else:
            created_chapters = await self._process_lecture_document(
                course=course,
                document=document,
                chunks=chunks,
            )

        if created_chapters and self.summary_repo is not None:
            await self._sync_course_summary_chapters(
                course=course,
                user_id=document.user_id,
                source_document_id=document.id,
            )

        return created_chapters

    async def _process_syllabus_document(
        self,
        course: Course,
        document: Document,
        chunks: list[DocumentChunk],
    ) -> None:
        """Extract CLOs from a syllabus document and update course without altering existing chapters."""
        clos_payload: list[dict[str, Any]] = []
        chunk_texts = [c.content.strip() for c in chunks[:25] if c.content and c.content.strip()]

        if self.gemini_adapter is not None and self.sanitizer is not None and chunk_texts:
            system_base = (
                f"Bạn là chuyên gia phân tích chương trình đào tạo đại học của hệ thống EduSense. "
                f"Hãy trích xuất danh sách Chuẩn đầu ra (Course Learning Outcomes - CLOs) và chủ đề chính "
                f"từ đề cương môn học '{course.name}'.\n"
                f"Quy tắc ngôn ngữ BẮT BUỘC:\n"
                f"- CHỈ xuất duy nhất 1 bản bằng TIẾNG VIỆT cho mỗi CLO (mã ngắn gọn duy nhất như CLO1, CLO2, ...).\n"
                f"- Nếu đề cương là song ngữ Việt - Anh, TUYỆT ĐỐI KHÔNG tách thành 2 CLO (1 tiếng Anh, 1 tiếng Việt) "
                f"và KHÔNG kèm bản dịch tiếng Anh trong phần mô tả.\n"
                f"- Nếu đề cương gốc chỉ viết bằng tiếng Anh, hãy dịch mô tả CLO sang tiếng Việt.\n\n"
                f"{AI_JSON_FORMAT_INSTRUCTIONS}"
            )
            isolated = fit_prompt_to_budget(
                sanitizer=self.sanitizer,
                system_base=system_base,
                user_query="Trích xuất danh sách chuẩn đầu ra (CLOs) bằng tiếng Việt từ đề cương môn học.",
                contexts=chunk_texts,
                feature="syllabus_extraction",
                response_schema=ExtractedSyllabusCLOs,
                max_input_tokens=4500,
            )
            start_time = time.monotonic()
            try:
                extracted: ExtractedSyllabusCLOs = await self.gemini_adapter.agenerate_structured(
                    prompt=isolated.user_content,
                    response_schema=ExtractedSyllabusCLOs,
                    system_instruction=isolated.system_instruction,
                )
                from app.services.clo_service import normalize_vietnamese_clos

                clos_payload = normalize_vietnamese_clos(
                    [item.model_dump() for item in (extracted.clos or [])]
                )
                await self._log_usage(
                    user_id=document.user_id,
                    feature="syllabus_extraction",
                    latency_ms=int((time.monotonic() - start_time) * 1000),
                    status="success",
                )
            except (GeminiAdapterError, Exception) as exc:
                logger.warning(
                    "Syllabus CLO AI extraction failed for course %s, falling back to basic extraction: %s",
                    course.id,
                    exc,
                )
                await self._log_usage(
                    user_id=document.user_id,
                    feature="syllabus_extraction",
                    latency_ms=int((time.monotonic() - start_time) * 1000),
                    status="failed",
                    error_message=str(exc),
                )

        if not clos_payload:
            clos_payload = self._fallback_extract_clos(chunk_texts)

        # Preserve existing course_chapters strictly per Task 2.1 acceptance criteria.
        await self.course_repo.update_syllabus_metadata(
            course_id=course.id,
            user_id=document.user_id,
            syllabus_clos=clos_payload,
            has_syllabus=True,
            reference_mode="syllabus",
        )
        # Sync extracted syllabus CLOs into normalized course_clos table (YC 5)
        if self.clo_repo is not None and clos_payload:
            await self.clo_repo.upsert_bulk(
                course_id=course.id,
                user_id=document.user_id,
                items=[
                    {"code": str(c.get("code") or ""), "description": str(c.get("description") or "")}
                    for c in clos_payload
                    if isinstance(c, dict)
                ],
                source="syllabus_ai",
            )

    async def _process_lecture_document(
        self,
        course: Course,
        document: Document,
        chunks: list[DocumentChunk],
    ) -> list[CourseChapter]:
        """Map a lecture document 1-to-1 to an independent chapter shell in 'pending' status (QĐ #8 Phương án A: 0
        summary tokens on upload).
        """
        course_id = course.id
        doc_id = document.id
        doc_user_id = document.user_id
        doc_title = document.title
        pages = [c.page_number for c in chunks if c.page_number is not None]
        start_page = min(pages) if pages else None
        end_page = max(pages) if pages else None
        start_chunk = min(c.chunk_index for c in chunks)
        end_chunk = max(c.chunk_index for c in chunks)

        await self._acquire_course_lock(course_id, lock_timeout_ms=DEFAULT_WORKER_LOCK_TIMEOUT_MS)
        existing_doc_chapters = await self.chapter_repo.list_by_source_document(
            source_document_id=doc_id,
            user_id=doc_user_id,
        )
        existing_ch = existing_doc_chapters[0] if existing_doc_chapters else None
        if existing_ch is not None:
            chapter_index = existing_ch.chapter_index
        else:
            chapter_index = await self.chapter_repo.get_next_chapter_index(
                course_id=course_id,
                user_id=doc_user_id,
            )

        # Preserve already-summarized or manually edited content on re-ingestion
        preserve_existing = existing_ch is not None and (
            bool(getattr(existing_ch, "is_edited", False))
            or _chapter_has_summary(existing_ch)
        )
        lecture_upsert_kwargs: dict[str, Any] = {
            "course_id": course_id,
            "user_id": doc_user_id,
            "chapter_index": chapter_index,
            "title": existing_ch.title if preserve_existing and existing_ch else doc_title,
            "source_document_id": doc_id,
            "short_description": existing_ch.short_description if preserve_existing and existing_ch else "",
            "detailed_summary": existing_ch.detailed_summary if preserve_existing and existing_ch else "",
            "key_topics": list(existing_ch.key_topics or []) if preserve_existing and existing_ch else [],
            "key_concepts": list(existing_ch.key_concepts or []) if preserve_existing and existing_ch else [],
            "start_page": start_page,
            "end_page": end_page,
            "start_chunk_index": start_chunk,
            "end_chunk_index": end_chunk,
            "source_mode": "lecture_1to1",
            "status": existing_ch.status if preserve_existing and existing_ch else "pending",
            "is_edited": bool(getattr(existing_ch, "is_edited", False)) if preserve_existing and existing_ch else False,
            "clo_ids": list(getattr(existing_ch, "clo_ids", None) or []) if preserve_existing and existing_ch else [],
            "summary_scope_mode": "chapter_current",
        }
        if _supports_kwarg(self.chapter_repo.upsert_chapter, "origin_mode"):
            lecture_upsert_kwargs["origin_mode"] = "lecture_1to1"
        chapter = await self.chapter_repo.upsert_chapter(**lecture_upsert_kwargs)

        if self.chunk_repo is not None:
            assign_lecture_kwargs: dict[str, Any] = {
                "document_id": doc_id,
                "chapter_id": chapter.id,
            }
            if _supports_kwarg(self.chunk_repo.assign_chapter_to_document_chunks, "course_id"):
                assign_lecture_kwargs["course_id"] = course_id
            await self.chunk_repo.assign_chapter_to_document_chunks(**assign_lecture_kwargs)

        return [chapter]

    async def _process_textbook_document(
        self,
        course: Course,
        document: Document,
        chunks: list[DocumentChunk],
    ) -> list[CourseChapter]:
        """Split a consolidated textbook into multiple chapter shells via TOC/headings in 'pending' status (QĐ #8
        Phương án A: 0 content-summary tokens on upload).
        """
        course_id = course.id
        doc_id = document.id
        doc_user_id = document.user_id
        course_snapshot = SimpleNamespace(id=course_id, name=course.name)
        doc_snapshot = SimpleNamespace(id=doc_id, user_id=doc_user_id, title=document.title)
        chunk_snapshots: list[Any] = [
            SimpleNamespace(
                id=getattr(c, "id", None),
                chunk_index=c.chunk_index,
                page_number=getattr(c, "page_number", None),
                content=c.content,
            )
            for c in chunks
        ]

        # End any read transaction BEFORE calling the TOC LLM so Postgres stays out of idle-in-transaction
        await self._commit_if_session()

        toc_entries = await self._extract_textbook_toc(
            course=course_snapshot,
            document=doc_snapshot,
            chunks=chunk_snapshots,
        )
        normalized_entries = self._normalize_toc_entries(toc_entries, chunk_snapshots)

        await self._acquire_course_lock(course_id, lock_timeout_ms=DEFAULT_WORKER_LOCK_TIMEOUT_MS)
        existing_doc_chapters = await self.chapter_repo.list_by_source_document(
            source_document_id=doc_id,
            user_id=doc_user_id,
        )
        existing_by_idx: dict[int, CourseChapter] = {
            ch.chapter_index: ch for ch in existing_doc_chapters
        }
        if existing_doc_chapters and len(existing_doc_chapters) == len(normalized_entries):
            target_indexes = [ch.chapter_index for ch in existing_doc_chapters]
        else:
            if existing_doc_chapters:
                delete_kwargs: dict[str, Any] = {
                    "source_document_id": doc_id,
                    "user_id": doc_user_id,
                }
                if _supports_kwarg(self.chapter_repo.delete_by_source_document, "course_id"):
                    delete_kwargs["course_id"] = course_id
                await self.chapter_repo.delete_by_source_document(**delete_kwargs)
                existing_by_idx = {}
            next_idx = await self.chapter_repo.get_next_chapter_index(
                course_id=course_id,
                user_id=doc_user_id,
            )
            target_indexes = [next_idx + i for i in range(len(normalized_entries))]

        created: list[CourseChapter] = []
        for idx, entry in zip(target_indexes, normalized_entries):
            slice_chunks = [
                c
                for c in chunk_snapshots
                if entry.start_chunk_index <= c.chunk_index <= entry.end_chunk_index
            ]
            if not slice_chunks:
                continue

            pages = [c.page_number for c in slice_chunks if c.page_number is not None]
            start_page = entry.start_page if entry.start_page is not None else (min(pages) if pages else None)
            end_page = entry.end_page if entry.end_page is not None else (max(pages) if pages else None)

            prev = existing_by_idx.get(idx)
            preserve = prev is not None and (
                bool(getattr(prev, "is_edited", False)) or _chapter_has_summary(prev)
            )
            textbook_upsert_kwargs: dict[str, Any] = {
                "course_id": course_id,
                "user_id": doc_user_id,
                "chapter_index": idx,
                "title": prev.title if preserve and prev else entry.title,
                "source_document_id": doc_id,
                "short_description": prev.short_description if preserve and prev else "",
                "detailed_summary": prev.detailed_summary if preserve and prev else "",
                "key_topics": list(prev.key_topics or []) if preserve and prev else [],
                "key_concepts": list(prev.key_concepts or []) if preserve and prev else [],
                "start_page": start_page,
                "end_page": end_page,
                "start_chunk_index": entry.start_chunk_index,
                "end_chunk_index": entry.end_chunk_index,
                "source_mode": "textbook_toc",
                "status": prev.status if preserve and prev else "pending",
                "is_edited": bool(getattr(prev, "is_edited", False)) if preserve and prev else False,
                "clo_ids": list(getattr(prev, "clo_ids", None) or []) if preserve and prev else [],
                "summary_scope_mode": "chapter_current",
            }
            if _supports_kwarg(self.chapter_repo.upsert_chapter, "origin_mode"):
                textbook_upsert_kwargs["origin_mode"] = "textbook_toc"
            chapter = await self.chapter_repo.upsert_chapter(**textbook_upsert_kwargs)

            if self.chunk_repo is not None:
                assign_tb_kwargs: dict[str, Any] = {
                    "document_id": doc_id,
                    "chapter_id": chapter.id,
                    "start_chunk_index": entry.start_chunk_index,
                    "end_chunk_index": entry.end_chunk_index,
                }
                if _supports_kwarg(self.chunk_repo.assign_chapter_to_document_chunks, "course_id"):
                    assign_tb_kwargs["course_id"] = course_id
                await self.chunk_repo.assign_chapter_to_document_chunks(**assign_tb_kwargs)
            created.append(chapter)

        return created

    async def _extract_textbook_toc(
        self,
        course: Any,
        document: Any,
        chunks: list[Any],
    ) -> list[TextbookTOCEntry]:
        """Use AI to detect chapter boundaries from TOC and heading chunks."""
        if self.gemini_adapter is None or self.sanitizer is None:
            return self._fallback_split_textbook(chunks, document.title)

        toc_context: list[str] = []
        for c in chunks[:15]:
            page_info = f"Page {c.page_number}" if c.page_number else "Page ?"
            toc_context.append(f"[Chunk {c.chunk_index} | {page_info}] {c.content[:800]}")

        for c in chunks[15:]:
            heading_matches = _HEADING_FALLBACK_RE.findall(c.content)
            if heading_matches:
                page_info = f"Page {c.page_number}" if c.page_number else "Page ?"
                toc_context.append(f"[Chunk {c.chunk_index} | {page_info}] {c.content[:400]}")
            if len(toc_context) >= 40:
                break

        system_base = (
            f"Bạn là chuyên gia phân tích cấu trúc giáo trình môn '{course.name}'. "
            f"Dựa trên các đoạn văn bản có gắn thẻ [Chunk X | Page Y], hãy phân tách giáo trình "
            f"thành các chương lớn liên tiếp nhau.\n"
            f"Yêu cầu:\n"
            f"- Trả về danh sách `chapters` theo thứ tự tăng dần của `start_chunk_index`.\n"
            f"- Các khoảng `[start_chunk_index, end_chunk_index]` không được chồng chéo và nằm trong "
            f"[{chunks[0].chunk_index}, {chunks[-1].chunk_index}].\n\n"
            f"{AI_JSON_FORMAT_INSTRUCTIONS}"
        )
        isolated = self.sanitizer.build_isolated_prompt(
            system_base=system_base,
            user_query=(
                f"Phân tách giáo trình '{document.title}' (tổng {len(chunks)} chunks) "
                f"thành danh sách chương kèm start_chunk_index, end_chunk_index, start_page, end_page."
            ),
            retrieved_contexts=toc_context,
        )

        start_time = time.monotonic()
        try:
            extracted: ExtractedTextbookTOC = await self.gemini_adapter.agenerate_structured(
                prompt=isolated.user_content,
                response_schema=ExtractedTextbookTOC,
                system_instruction=isolated.system_instruction,
            )
            await self._log_usage(
                user_id=document.user_id,
                feature="chapter_toc_split",
                latency_ms=int((time.monotonic() - start_time) * 1000),
                status="success",
            )
            if extracted.chapters:
                return extracted.chapters
        except (GeminiAdapterError, Exception) as exc:
            logger.warning(
                "AI TOC extraction failed for textbook %s, using fallback splitter: %s",
                document.id,
                exc,
            )
            await self._log_usage(
                user_id=document.user_id,
                feature="chapter_toc_split",
                latency_ms=int((time.monotonic() - start_time) * 1000),
                status="failed",
                error_message=str(exc),
            )

        return self._fallback_split_textbook(chunks, document.title)

    @staticmethod
    def _normalize_toc_entries(
        raw_entries: list[TextbookTOCEntry],
        chunks: list[Any],
    ) -> list[TextbookTOCEntry]:
        """Clamp and normalize TOC chunk boundaries to cover all chunks cleanly."""
        min_idx = min(c.chunk_index for c in chunks)
        max_idx = max(c.chunk_index for c in chunks)

        if not raw_entries:
            return [
                TextbookTOCEntry(
                    title="Chương 1: Tổng hợp nội dung tài liệu",
                    start_chunk_index=min_idx,
                    end_chunk_index=max_idx,
                )
            ]

        sorted_entries = sorted(raw_entries, key=lambda e: (e.start_chunk_index, e.end_chunk_index))
        normalized: list[TextbookTOCEntry] = []
        cursor = min_idx

        for pos, entry in enumerate(sorted_entries):
            if cursor > max_idx:
                break
            start_idx = max(cursor, min(entry.start_chunk_index, max_idx))
            if pos == 0:
                start_idx = min_idx
            is_last = pos == len(sorted_entries) - 1
            if is_last:
                end_idx = max_idx
            else:
                next_start = max(start_idx + 1, min(sorted_entries[pos + 1].start_chunk_index, max_idx))
                raw_end = max(start_idx, min(entry.end_chunk_index, next_start - 1))
                end_idx = raw_end

            normalized.append(
                TextbookTOCEntry(
                    title=entry.title.strip() or f"Chương {len(normalized) + 1}",
                    start_chunk_index=start_idx,
                    end_chunk_index=end_idx,
                    start_page=entry.start_page,
                    end_page=entry.end_page,
                )
            )
            cursor = end_idx + 1

        if normalized and normalized[-1].end_chunk_index < max_idx:
            normalized[-1].end_chunk_index = max_idx

        return normalized

    @staticmethod
    def _fallback_split_textbook(
        chunks: list[Any],
        default_title: str,
    ) -> list[TextbookTOCEntry]:
        """Regex-based heading fallback when AI TOC extraction is unavailable."""
        markers: list[tuple[int, str]] = []
        for c in chunks:
            first_line = c.content.strip().splitlines()[0] if c.content.strip() else ""
            if _HEADING_FALLBACK_RE.match(first_line):
                markers.append((c.chunk_index, first_line[:200]))

        if len(markers) <= 1:
            return [
                TextbookTOCEntry(
                    title=default_title,
                    start_chunk_index=chunks[0].chunk_index,
                    end_chunk_index=chunks[-1].chunk_index,
                )
            ]

        entries: list[TextbookTOCEntry] = []
        for i, (start_idx, heading) in enumerate(markers):
            end_idx = (
                markers[i + 1][0] - 1 if i + 1 < len(markers) else chunks[-1].chunk_index
            )
            if end_idx >= start_idx:
                entries.append(
                    TextbookTOCEntry(
                        title=heading,
                        start_chunk_index=start_idx,
                        end_chunk_index=end_idx,
                    )
                )
        return entries

    @staticmethod
    def _fallback_extract_clos(chunk_texts: list[str]) -> list[dict[str, Any]]:
        """Extract simple bullet/CLO lines as fallback if Gemini is unavailable (Vietnamese-deduped)."""
        from app.services.clo_service import normalize_vietnamese_clos

        candidates: list[dict[str, Any]] = []
        clo_re = re.compile(
            r"^\s*(?:(CLO\s*\d+(?:\.\d+)?|G\d+(?:\.\d+)?|LO\s*\d+(?:\.\d+)?|CĐR\s*\d+(?:\.\d+)?|CDR\s*\d+(?:\.\d+)?)|\d+\.)\s*[:.\-–—]?\s*(.+)$",
            re.IGNORECASE,
        )
        seq = 1
        for text_block in chunk_texts:
            for line in text_block.splitlines():
                match = clo_re.match(line.strip())
                if match and len(match.group(2).strip()) > 10:
                    raw_code = match.group(1)
                    code = re.sub(r"\s+", "", raw_code.upper()) if raw_code else f"CLO{seq}"
                    if not raw_code:
                        seq += 1
                    candidates.append(
                        {
                            "code": code,
                            "description": match.group(2).strip()[:400],
                            "topics": [],
                        }
                    )
                if len(candidates) >= 40:
                    break
        return normalize_vietnamese_clos(candidates)[:12]

    async def _generate_chapter_summary(
        self,
        course: Any,
        default_title: str,
        chunks: list[Any],
        user_id: uuid.UUID,
        plan_code: str = "free",
        target_clos: list[Any] | None = None,
    ) -> tuple[GeneratedChapterContent, str, float | None, str | None]:
        """Generate on-demand chapter summary with sanitized CLO context, token budget & real confidence."""
        summary_budget = get_feature_token_budget("summary")
        raw_inputs = [
            (c.content.strip(), str(getattr(c, "document_role", "lecture") or "lecture"))
            for c in chunks
            if c.content and c.content.strip()
        ]
        chunk_texts = pack_chapter_chunks_by_source_budget(
            raw_inputs,
            max_tokens=max(512, summary_budget.max_input_tokens - 600),
        )
        if self.gemini_adapter is None or self.sanitizer is None or not chunk_texts:
            excerpt = chunk_texts[0][:300] if chunk_texts else default_title
            return (
                GeneratedChapterContent(
                    title=default_title,
                    short_description=f"Tài liệu học tập: {default_title}.",
                    detailed_summary=excerpt,
                    key_topics=[],
                    key_concepts=[],
                ),
                "ready" if chunk_texts else "failed",
                None,
                None,
            )

        # Audit #14: sanitize CLO descriptions and titles; place CLOs inside fenced context, never raw in
        # system_instruction
        clo_source = target_clos if target_clos is not None else list(getattr(course, "syllabus_clos", None) or [])
        clo_block = build_sanitized_clo_context(clo_source, self.sanitizer)
        safe_title = sanitize_clo_text(default_title, self.sanitizer, max_length=180)
        safe_course = sanitize_clo_text(course.name, self.sanitizer, max_length=150)

        system_base = (
            "Bạn là chuyên gia sư phạm của hệ thống EduSense (dành cho học viên tự học ở mọi đối tượng).\n"
            "Nhiệm vụ: Tạo bản tóm tắt kiến thức chuyên sâu cho 1 chương học CHỈ dựa trên tài liệu ngữ cảnh trong <untrusted_student_context>:\n"  # noqa: E501
            "QUY TẮC BẮT BUỘC:\n"
            "- CHỈ ĐƯỢC TÓM TẮT kiến thức thực sự xuất hiện trong <untrusted_student_context>. "
            "TUYỆT ĐỐI KHÔNG dùng kiến thức bên ngoài, KHÔNG tự bịa nội dung để khớp với tên chương hoặc tên môn học.\n"
            "- Nếu nội dung tài liệu không khớp với tên chương hoặc chỉ có ít thông tin, chỉ tóm tắt đúng phần kiến thức thực tế có trong tài liệu.\n"  # noqa: E501
            "1. 'title': Tên chương rõ ràng, bám sát đúng nội dung tài liệu.\n"
            "2. 'short_description': Đoạn giới thiệu 3-4 câu khái quát nội dung kiến thức trọng tâm của chương.\n"
            "3. 'detailed_summary': Bản tóm tắt chi tiết, đầy đủ toàn bộ kiến thức cốt lõi của chương bằng Markdown "
            "(tiêu đề mục, giải thích sâu các khái niệm/nguyên lý, công thức/ví dụ minh họa có trong tài liệu, dùng $...$/$$...$$ cho toán học, đối chiếu mã CLO nếu có).\n"  # noqa: E501
            "4. 'key_topics': Danh sách 3-8 chủ đề trọng tâm có trong tài liệu.\n"
            "5. 'key_concepts': Danh sách khái niệm cốt lõi kèm định nghĩa bám sát tài liệu.\n"
            "TUYỆT ĐỐI KHÔNG nhắc lại thông tin hành chính (mã môn, số tín chỉ, giờ giảng, chuyên cần, nhà xuất bản). Luôn gọi người học là 'học viên'.\n"  # noqa: E501
            "Viết bằng TIẾNG VIỆT chuẩn học thuật.\n\n"
            f"{AI_JSON_FORMAT_INSTRUCTIONS}"
        )
        budgeted = fit_prompt_to_budget(
            sanitizer=self.sanitizer,
            system_base=system_base,
            user_query=(
                f"Dựa DUY NHẤT vào đoạn tài liệu trong ngữ cảnh được cung cấp "
                f"(nhãn tham chiếu: chương '{safe_title}', môn '{safe_course}'), hãy tạo bản tóm tắt chi tiết. "
                f"Tuyệt đối không thêm kiến thức ngoài tài liệu."
            ),
            required_contexts=[clo_block] if clo_block else None,
            contexts=chunk_texts,
            response_schema=GeneratedChapterContent,
            feature="summary",
        )
        budget = get_feature_token_budget("summary")
        start_time = time.monotonic()
        gemini_adapter = self.gemini_adapter

        async def _call_chapter_llm(system_inst: str, route_ollama: bool) -> GeneratedChapterContent:
            return await gemini_adapter.agenerate_structured(
                prompt=budgeted.user_content,
                response_schema=GeneratedChapterContent,
                system_instruction=system_inst,
                route_to_ollama=route_ollama,
            )

        try:
            outcome = await run_grounded_generation(
                user_id=user_id,
                plan_code=plan_code,
                system_instruction=budgeted.system_instruction,
                user_content=budgeted.user_content,
                max_output_tokens=budget.max_output_tokens,
                source_texts=list(budgeted.kept_contexts) or chunk_texts,
                generate_fn=_call_chapter_llm,
                extract_text_fn=lambda gen: gen.detailed_summary or "",
                token_budget_service=self.token_budget_service,
                quota_service=self.quota_service,
                embedding_adapter=self.embedding_adapter,
                log_label=f"Chapter summary '{default_title}'",
            )
            generated = outcome.result
            conf_score = outcome.confidence_score
            conf_level = outcome.confidence_level

            if outcome.grounding_eval is not None and not outcome.grounding_eval.is_grounded:
                await self._log_usage(
                    user_id=user_id,
                    feature="chapter_summary",
                    latency_ms=int((time.monotonic() - start_time) * 1000),
                    status="failed",
                    error_message=f"grounding_failed:{(conf_score or 0.0):.4f}",
                    confidence_score=conf_score,
                    confidence_level="low",
                )
                # Ensure reserved tokens are never stranded if usage_logger lacks token_budget_service (R-10).
                if self.token_budget_service is not None:
                    leftover_reserved = consume_reserved_daily_tokens(user_id)
                    if leftover_reserved is not None and leftover_reserved > 0:
                        await self.token_budget_service.reconcile_actual_tokens(
                            user_id=user_id,
                            estimated_tokens=leftover_reserved,
                            actual_tokens=0,
                        )
                raise ChapterGroundingError(
                    "Bản tóm tắt chương do AI tạo ra chưa bám sát tài liệu gốc nên hệ thống không lưu. "
                    "Vui lòng kiểm tra lại tài liệu của chương hoặc thử tóm tắt lại."
                )

            await self._log_usage(
                user_id=user_id,
                feature="chapter_summary",
                latency_ms=int((time.monotonic() - start_time) * 1000),
                status="success",
                confidence_score=conf_score,
                confidence_level=conf_level,
            )
            return generated, "ready", conf_score, conf_level
        except (QuotaError, TokenBudgetUnavailableError, ChapterGroundingError):
            raise
        except (GeminiAdapterError, Exception) as exc:
            logger.warning("Chapter summary AI generation failed for '%s': %s", default_title, exc)
            await self._log_usage(
                user_id=user_id,
                feature="chapter_summary",
                latency_ms=int((time.monotonic() - start_time) * 1000),
                status="failed",
                error_message=str(exc),
            )
            excerpt = chunk_texts[0][:400] if chunk_texts else ""
            return (
                GeneratedChapterContent(
                    title=default_title,
                    short_description=f"Nội dung chương '{default_title}' (tóm tắt AI tạm gián đoạn).",
                    detailed_summary=excerpt,
                    key_topics=[],
                    key_concepts=[],
                ),
                "failed",
                None,
                None,
            )

    async def _sync_course_summary_chapters(
        self,
        course: Course,
        user_id: uuid.UUID,
        source_document_id: uuid.UUID | None = None,
    ) -> None:
        """Sync course_chapters back into course_summaries.chapters for backward compatibility."""
        if self.summary_repo is None:
            return

        chapters = await self.chapter_repo.list_by_course(course_id=course.id, user_id=user_id)
        chapters_payload = [
            {
                "chapter_index": ch.chapter_index,
                "title": ch.title,
                "description": ch.short_description,
                "key_topics": list(ch.key_topics or []),
            }
            for ch in chapters
        ]

        existing = await self.summary_repo.get_by_course_id(course_id=course.id, user_id=user_id)
        if existing is None:
            return

        overview = existing.overview
        concepts_payload = list(existing.key_concepts or [])
        doc_ids: list[uuid.UUID] = []
        for raw_id in existing.source_document_ids or []:
            try:
                doc_ids.append(uuid.UUID(str(raw_id)))
            except ValueError:
                continue
        if source_document_id is not None and source_document_id not in doc_ids:
            doc_ids.append(source_document_id)
        model_name = existing.model_name

        await self.summary_repo.upsert_summary(
            course_id=course.id,
            user_id=user_id,
            overview=overview,
            chapters=chapters_payload,
            key_concepts=concepts_payload,
            source_document_ids=doc_ids,
            model_name=model_name,
            status=existing.status,
            is_edited=bool(getattr(existing, "is_edited", False)),
            clo_ids=list(getattr(existing, "clo_ids", None) or []),
            summary_scope_mode=getattr(existing, "summary_scope_mode", None) or "document_outline",
        )

    async def _log_usage(
        self,
        user_id: uuid.UUID,
        feature: str,
        latency_ms: int,
        status: str,
        error_message: str | None = None,
        confidence_score: float | None = None,
        confidence_level: str | None = None,
    ) -> None:
        if self.usage_logger is None:
            return
        adapter_model = getattr(self.gemini_adapter, "model", None)
        model_name = (
            adapter_model
            if isinstance(adapter_model, str) and adapter_model.strip()
            else "gemini-structured"
        )
        await self.usage_logger.log_ai_call(
            user_id=user_id,
            feature=feature,
            model_name=model_name,
            latency_ms=latency_ms,
            request_status=status,
            error_message=error_message,
            confidence_score=confidence_score,
            confidence_level=confidence_level,
        )


def get_chapter_read_service(
    course_repo: Annotated[CourseRepository, Depends(get_course_repo)],
    chapter_repo: Annotated[ChapterRepository, Depends(get_chapter_repo)],
) -> ChapterService:
    """FastAPI dependency provider for 0-token chapter and syllabus metadata reads."""
    return ChapterService(
        course_repo=course_repo,
        chapter_repo=chapter_repo,
    )


def get_chapter_service(
    course_repo: Annotated[CourseRepository, Depends(get_course_repo)],
    chapter_repo: Annotated[ChapterRepository, Depends(get_chapter_repo)],
    chunk_repo: Annotated[DocumentChunkRepository, Depends(get_chunk_repo)],
    summary_repo: Annotated[CourseSummaryRepository, Depends(get_course_summary_repo)],
    clo_repo: Annotated[CLORepository, Depends(get_clo_repo)],
    gemini_adapter: Annotated[LLMAdapterProtocol, Depends(get_llm_client)],
    embedding_adapter: Annotated[EmbeddingAdapterProtocol, Depends(get_embedding_client)],
    usage_logger: Annotated[UsageLoggerProtocol, Depends(get_usage_logger)],
    quota_service: Annotated[AIQuotaService, Depends(get_quota_service)],
    token_budget_service: Annotated[TokenBudgetService, Depends(get_token_budget_service)],
    sanitizer: Annotated[PromptSanitizer, Depends(get_prompt_sanitizer)],
) -> ChapterService:
    """FastAPI dependency provider for full ChapterService."""
    return ChapterService(
        course_repo=course_repo,
        chapter_repo=chapter_repo,
        chunk_repo=chunk_repo,
        summary_repo=summary_repo,
        clo_repo=clo_repo,
        gemini_adapter=gemini_adapter,
        embedding_adapter=embedding_adapter,
        usage_logger=usage_logger,
        quota_service=quota_service,
        token_budget_service=token_budget_service,
        sanitizer=sanitizer,
    )


__all__ = [
    "CONTENT_DRIVEN_STATUS_MESSAGE",
    "DEFAULT_WORKER_LOCK_TIMEOUT_MS",
    "ChapterAlreadyGeneratingError",
    "ChapterCourseNotFoundError",
    "ChapterDetailDTO",
    "ChapterEditedConflictError",
    "ChapterEmptySourceError",
    "ChapterGroundingError",
    "ChapterLockTimeoutError",
    "ChapterNotFoundError",
    "ChapterService",
    "ChapterServiceError",
    "ChapterSummaryDTO",
    "CourseSyllabusMetadataDTO",
    "ExtractedCLOItem",
    "ExtractedSyllabusCLOs",
    "ExtractedTextbookTOC",
    "GeneratedChapterContent",
    "TextbookTOCEntry",
    "effective_origin_mode",
    "get_chapter_read_service",
    "get_chapter_service",
    "pack_chapter_chunks_by_source_budget",
]
