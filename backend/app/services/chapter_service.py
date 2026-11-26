"""Chapter Service for 0-token chapter skeletons, progress-scoped chapter summaries, and 0-token reads."""

from __future__ import annotations

import inspect
import logging
import re
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Annotated, Any

from fastapi import Depends
from pydantic import BaseModel, Field

from app.core.prompts import AI_JSON_FORMAT_INSTRUCTIONS, AI_OUTPUT_FORMAT_INSTRUCTIONS
from app.providers.embedding_adapter import get_embedding_adapter
from app.providers.gemini_adapter import (
    GeminiAdapter,
    GeminiAdapterError,
    get_gemini_adapter,
)
from app.providers.usage_logger import AIUsageLogger, get_ai_usage_logger
from app.repositories.chapter_repo import (
    ChapterRepository,
    CourseChapter,
    get_chapter_repo,
)
from app.repositories.chunk_repo import (
    DocumentChunk,
    DocumentChunkRepository,
    get_chunk_repo,
)
from app.repositories.course_repo import Course, CourseRepository, get_course_repo
from app.repositories.course_summary_repo import (
    CourseSummaryRepository,
    get_course_summary_repo,
)
from app.repositories.document_repo import Document, DocumentRepository
from app.services.confidence_service import (
    ConfidenceEvaluation,
    ConfidenceLevel,
    ConfidenceService,
    classify_confidence_level,
    get_confidence_service,
)
from app.services.quota_service import AIQuotaService, QuotaError, get_quota_service
from app.services.sanitizer import PromptSanitizer, get_prompt_sanitizer
from app.services.summary_service import (
    EXAM_FOCUSED_SUMMARY_INSTRUCTIONS,
    EditedSummaryOverwriteConfirmationError,
    EmptyDocumentError,
    InvalidSummaryContentError,
    normalize_summary_markdown,
)

logger = logging.getLogger("edusense.services.chapters")

CONTENT_DRIVEN_STATUS_MESSAGE = (
    "Môn học chưa có Đề cương — nội dung AI đang được tổng hợp trực tiếp từ tài liệu bài giảng"
)

PENDING_CHAPTER_DESCRIPTION = (
    "Chưa có bản tóm tắt — hãy chọn chương này ở chế độ 'Tóm tắt chương hiện tại' khi học tới."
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


class ChapterValidationError(ChapterServiceError):
    """Raised when chapter summary update payload is empty or invalid."""


# ---------------------------------------------------------------------------
# Domain DTOs
# ---------------------------------------------------------------------------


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
    confidence_score: float | None = None
    confidence_level: ConfidenceLevel | None = None
    confidence_breakdown: dict[str, Any] | None = None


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
    confidence_score: float | None = None
    confidence_level: ConfidenceLevel | None = None
    confidence_breakdown: dict[str, Any] | None = None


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
        description="Exam-focused detailed Markdown summary covering objectives, deep breakdown, and exam focus",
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
    """Orchestrates 0-token chapter skeletons, single-chapter progress summarization, and 0-token reads."""

    def __init__(
        self,
        course_repo: CourseRepository,
        chapter_repo: ChapterRepository,
        chunk_repo: DocumentChunkRepository | None = None,
        summary_repo: CourseSummaryRepository | None = None,
        gemini_adapter: GeminiAdapter | None = None,
        usage_logger: AIUsageLogger | None = None,
        sanitizer: PromptSanitizer | None = None,
        quota_service: AIQuotaService | None = None,
        confidence_service: ConfidenceService | None = None,
    ) -> None:
        self.course_repo = course_repo
        self.chapter_repo = chapter_repo
        self.chunk_repo = chunk_repo
        self.summary_repo = summary_repo
        self.gemini_adapter = gemini_adapter
        self.usage_logger = usage_logger
        self.sanitizer = sanitizer
        self.quota_service = quota_service
        if confidence_service is not None:
            self.confidence_service: ConfidenceService | None = confidence_service
        elif gemini_adapter is not None:
            self.confidence_service = ConfidenceService(embedding_adapter=get_embedding_adapter())
        else:
            self.confidence_service = None

    async def _fetch_owned_course(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> Course | None:
        if hasattr(self.course_repo, "get_by_id_and_user"):
            candidate = self.course_repo.get_by_id_and_user(
                course_id=course_id,
                user_id=user_id,
            )
            if inspect.isawaitable(candidate):
                return await candidate
        if hasattr(self.course_repo, "get_by_id"):
            fallback = self.course_repo.get_by_id(
                course_id=course_id,
                user_id=user_id,
            )
            if inspect.isawaitable(fallback):
                return await fallback
        return None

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

    async def ensure_course_chapter_skeletons(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        documents: list[Any] | None = None,
    ) -> list[CourseChapter]:
        """Initialize 0-token 'pending' chapter skeletons for embedded course documents missing chapters."""
        existing = await self.chapter_repo.list_by_course(course_id=course_id, user_id=user_id)
        mapped_doc_ids = {
            ch.source_document_id for ch in existing if ch.source_document_id is not None
        }
        # If legacy chapters exist without source_document_id, keep them untouched unless empty
        if existing and not mapped_doc_ids:
            return existing

        db_session = getattr(self.chapter_repo, "session", None)
        resolved_docs = documents
        if resolved_docs is None and db_session is not None:
            doc_repo = DocumentRepository(db_session)
            resolved_docs, _ = await doc_repo.list_documents(
                user_id=user_id,
                course_id=course_id,
                status="embedded",
                limit=100,
            )
        if not resolved_docs:
            return existing

        chunk_repo = self.chunk_repo or (
            DocumentChunkRepository(db_session) if db_session is not None else None
        )
        if chunk_repo is None:
            return existing

        sorted_docs = sorted(
            resolved_docs,
            key=lambda d: ((getattr(d, "original_file_name", None) or getattr(d, "title", "") or "").lower(), getattr(d, "created_at", datetime.min)),
        )

        created_any = False
        for doc in sorted_docs:
            if doc.id in mapped_doc_ids:
                continue
            doc_role = getattr(doc, "document_role", None) or "lecture"
            if doc_role in ("syllabus", "other"):
                continue
            chunks = await chunk_repo.get_text_chunks_by_document(doc.id)
            if not chunks:
                continue

            if doc_role == "textbook":
                toc_entries = self._normalize_toc_entries(
                    self._fallback_split_textbook(chunks, doc.title),
                    chunks,
                )
                next_idx = await self.chapter_repo.get_next_chapter_index(
                    course_id=course_id,
                    user_id=user_id,
                )
                for offset, entry in enumerate(toc_entries):
                    slice_chunks = [
                        c
                        for c in chunks
                        if entry.start_chunk_index <= c.chunk_index <= entry.end_chunk_index
                    ]
                    if not slice_chunks:
                        continue
                    pages = [c.page_number for c in slice_chunks if c.page_number is not None]
                    chapter = await self.chapter_repo.upsert_chapter(
                        course_id=course_id,
                        user_id=user_id,
                        chapter_index=next_idx + offset,
                        title=entry.title or f"Chương {next_idx + offset}",
                        source_document_id=doc.id,
                        short_description=PENDING_CHAPTER_DESCRIPTION,
                        detailed_summary="",
                        key_topics=[],
                        key_concepts=[],
                        start_page=min(pages) if pages else None,
                        end_page=max(pages) if pages else None,
                        start_chunk_index=entry.start_chunk_index,
                        end_chunk_index=entry.end_chunk_index,
                        source_mode="textbook_toc",
                        status="pending",
                        is_edited=False,
                        preserve_edited=True,
                    )
                    await chunk_repo.assign_chapter_to_document_chunks(
                        document_id=doc.id,
                        chapter_id=chapter.id,
                        start_chunk_index=entry.start_chunk_index,
                        end_chunk_index=entry.end_chunk_index,
                    )
                    created_any = True
            else:
                next_idx = await self.chapter_repo.get_next_chapter_index(
                    course_id=course_id,
                    user_id=user_id,
                )
                pages = [c.page_number for c in chunks if c.page_number is not None]
                chapter = await self.chapter_repo.upsert_chapter(
                    course_id=course_id,
                    user_id=user_id,
                    chapter_index=next_idx,
                    title=doc.title or f"Chương {next_idx}",
                    source_document_id=doc.id,
                    short_description=PENDING_CHAPTER_DESCRIPTION,
                    detailed_summary="",
                    key_topics=[],
                    key_concepts=[],
                    start_page=min(pages) if pages else None,
                    end_page=max(pages) if pages else None,
                    start_chunk_index=min(c.chunk_index for c in chunks),
                    end_chunk_index=max(c.chunk_index for c in chunks),
                    source_mode="lecture_1to1",
                    status="pending",
                    is_edited=False,
                    preserve_edited=True,
                )
                await chunk_repo.assign_chapter_to_document_chunks(
                    document_id=doc.id,
                    chapter_id=chapter.id,
                )
                created_any = True

        if created_any:
            if db_session is not None and hasattr(db_session, "commit"):
                commit_res = db_session.commit()
                if inspect.isawaitable(commit_res):
                    await commit_res
            return await self.chapter_repo.list_by_course(course_id=course_id, user_id=user_id)

        return existing

    async def list_chapters(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
    ) -> tuple[list[ChapterSummaryDTO], CourseSyllabusMetadataDTO]:
        """List all chapters of a course ordered by chapter_index ASC (0 AI tokens)."""
        course = await self.course_repo.get_by_id_and_user(course_id=course_id, user_id=user_id)
        if not course:
            raise ChapterCourseNotFoundError(f"Course {course_id} not found.")

        chapters = await self.ensure_course_chapter_skeletons(
            user_id=user_id,
            course_id=course_id,
        )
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
                confidence_score=getattr(ch, "confidence_score", None),
                confidence_level=getattr(ch, "confidence_level", None),
                confidence_breakdown=getattr(ch, "confidence_breakdown", None),
            )
            for ch in chapters
        ]
        return items, metadata

    async def _resolve_chapter_by_identifier(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        chapter_identifier: str | uuid.UUID,
    ) -> CourseChapter | None:
        """Resolve a chapter within a course by either UUID or 1-based chapter_index."""
        if isinstance(chapter_identifier, uuid.UUID):
            return await self.chapter_repo.get_by_course_and_id(
                course_id=course_id,
                chapter_id=chapter_identifier,
                user_id=user_id,
            )

        raw_id = str(chapter_identifier).strip()
        try:
            parsed_uuid = uuid.UUID(raw_id)
        except ValueError:
            if raw_id.isdigit():
                return await self.chapter_repo.get_by_course_and_index(
                    course_id=course_id,
                    chapter_index=int(raw_id),
                    user_id=user_id,
                )
            return None
        return await self.chapter_repo.get_by_course_and_id(
            course_id=course_id,
            chapter_id=parsed_uuid,
            user_id=user_id,
        )

    @staticmethod
    def _extract_short_description_from_markdown(
        markdown_text: str,
        max_chars: int = 320,
    ) -> str:
        """Extract a clean plain-text preview from Markdown summary text for chapter cards."""
        lines: list[str] = []
        in_code_block = False
        for raw_line in (markdown_text or "").splitlines():
            stripped = raw_line.strip()
            if stripped.startswith("```"):
                in_code_block = not in_code_block
                continue
            if in_code_block or not stripped:
                continue
            if stripped.startswith("#") or stripped.startswith("|") or stripped.startswith("---"):
                continue
            cleaned_line = re.sub(r"^[-*+]\s+|\d+\.\s+|^>\s*", "", stripped)
            cleaned_line = re.sub(
                r"\*\*(.+?)\*\*|__(.+?)__",
                lambda m: m.group(1) or m.group(2) or "",
                cleaned_line,
            )
            cleaned_line = re.sub(
                r"\*(.+?)\*|_(.+?)_",
                lambda m: m.group(1) or m.group(2) or "",
                cleaned_line,
            )
            cleaned_line = re.sub(r"`([^`]+)`", r"\1", cleaned_line)
            cleaned_line = re.sub(r"\s+", " ", cleaned_line).strip()
            if cleaned_line:
                lines.append(cleaned_line)
            if sum(len(x) for x in lines) >= max_chars:
                break

        combined = " ".join(lines).strip()
        if not combined:
            fallback = re.sub(r"[#*`_>|~-]+", " ", markdown_text or "")
            combined = re.sub(r"\s+", " ", fallback).strip()
        if len(combined) <= max_chars:
            return combined
        truncated = combined[:max_chars].rsplit(" ", 1)[0].strip()
        return f"{truncated}..." if truncated else f"{combined[:max_chars]}..."

    def _to_detail_dto(self, chapter: CourseChapter, course_title: str) -> ChapterDetailDTO:
        raw_conf = getattr(chapter, "confidence_score", None)
        conf_score = float(raw_conf) if raw_conf is not None else None
        raw_lvl = getattr(chapter, "confidence_level", None)
        conf_level: ConfidenceLevel | None = (
            raw_lvl
            if raw_lvl in ("high", "medium", "low")
            else (classify_confidence_level(conf_score) if conf_score is not None else None)
        )
        return ChapterDetailDTO(
            id=chapter.id,
            course_id=chapter.course_id,
            course_title=course_title,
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
            confidence_score=conf_score,
            confidence_level=conf_level,
            confidence_breakdown=getattr(chapter, "confidence_breakdown", None),
        )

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

        chapter = await self._resolve_chapter_by_identifier(
            user_id=user_id,
            course_id=course_id,
            chapter_identifier=chapter_identifier,
        )
        if not chapter:
            raise ChapterNotFoundError(
                f"Chapter '{chapter_identifier}' not found in course '{course_id}'."
            )

        return self._to_detail_dto(chapter, course.name)

    async def summarize_single_chapter(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        chapter_identifier: str | uuid.UUID,
        plan_code: str = "free",
        overwrite_edited: bool = False,
    ) -> ChapterDetailDTO:
        """Generate or regenerate the single active exam-focused summary for ONE selected chapter.

        Reads ONLY chunks belonging to the selected chapter ('chapter_current') and enforces
        the mandatory overwrite_edited guard when chapter.is_edited is True.
        """
        course = await self._fetch_owned_course(course_id=course_id, user_id=user_id)
        if not course:
            raise ChapterCourseNotFoundError(f"Course {course_id} not found.")

        chapter = await self._resolve_chapter_by_identifier(
            user_id=user_id,
            course_id=course_id,
            chapter_identifier=chapter_identifier,
        )
        if not chapter:
            raise ChapterNotFoundError(
                f"Chapter '{chapter_identifier}' not found in course '{course_id}'."
            )

        if bool(getattr(chapter, "is_edited", False)) and not overwrite_edited:
            raise EditedSummaryOverwriteConfirmationError(
                "Chương này đang có bản tóm tắt đã chỉnh sửa thủ công. "
                "Vui lòng xác nhận ghi đè trước khi tóm tắt lại."
            )

        if self.chunk_repo is None:
            raise ChapterServiceError("DocumentChunkRepository is required to summarize chapter.")

        chapter_chunks: list[DocumentChunk] = []
        if hasattr(self.chunk_repo, "get_text_chunks_by_chapter"):
            chapter_chunks = await self.chunk_repo.get_text_chunks_by_chapter(
                user_id=user_id,
                chapter_id=chapter.id,
            )

        if not chapter_chunks and chapter.source_document_id is not None:
            doc_chunks = await self.chunk_repo.get_text_chunks_by_document(
                chapter.source_document_id
            )
            if chapter.start_chunk_index is not None and chapter.end_chunk_index is not None:
                chapter_chunks = [
                    c
                    for c in doc_chunks
                    if chapter.start_chunk_index <= c.chunk_index <= chapter.end_chunk_index
                ]
            else:
                chapter_chunks = doc_chunks

            if chapter_chunks and hasattr(self.chunk_repo, "assign_chapter_to_document_chunks"):
                await self.chunk_repo.assign_chapter_to_document_chunks(
                    document_id=chapter.source_document_id,
                    chapter_id=chapter.id,
                    start_chunk_index=chapter.start_chunk_index,
                    end_chunk_index=chapter.end_chunk_index,
                )

        valid_chunks = [c for c in chapter_chunks if c.content and c.content.strip()]
        if not valid_chunks:
            raise EmptyDocumentError(
                f"Chương '{chapter.title}' chưa có nội dung văn bản để tóm tắt."
            )

        if self.quota_service is not None:
            async with self.quota_service.reserve(user_id=user_id, plan_code=plan_code):
                generated, status_str = await self._generate_chapter_summary(
                    course=course,
                    default_title=chapter.title,
                    chunks=valid_chunks,
                    user_id=user_id,
                    raise_on_error=True,
                )
        else:
            generated, status_str = await self._generate_chapter_summary(
                course=course,
                default_title=chapter.title,
                chunks=valid_chunks,
                user_id=user_id,
                raise_on_error=True,
            )

        clean_md = normalize_summary_markdown(generated.detailed_summary)
        short_desc = (
            generated.short_description.strip()
            or self._extract_short_description_from_markdown(clean_md)
        )

        conf_eval: ConfidenceEvaluation | None = getattr(self, "_last_chapter_conf_eval", None)
        update_kwargs: dict[str, Any] = {
            "title": generated.title.strip() or chapter.title,
            "short_description": short_desc,
            "detailed_summary": clean_md,
            "key_topics": list(generated.key_topics or []),
            "key_concepts": [c.model_dump() for c in (generated.key_concepts or [])],
            "is_edited": False,
            "status": status_str,
        }
        if conf_eval is not None:
            update_kwargs["confidence_score"] = conf_eval.confidence_score
            update_kwargs["confidence_level"] = conf_eval.confidence_level
            update_kwargs["confidence_breakdown"] = conf_eval.confidence_breakdown

        updated = await self.chapter_repo.update(chapter, **update_kwargs)

        if self.summary_repo is not None and hasattr(self.summary_repo, "sync_chapter_preview"):
            await self.summary_repo.sync_chapter_preview(
                course_id=course_id,
                user_id=user_id,
                chapter_index=updated.chapter_index,
                short_description=short_desc,
            )

        return self._to_detail_dto(updated, course.name)

    async def update_chapter_summary(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        chapter_identifier: str | uuid.UUID,
        content: str,
    ) -> ChapterDetailDTO:
        """Overwrite cached chapter summary Markdown in place and mark is_edited=True (0 AI tokens)."""
        try:
            clean_content = normalize_summary_markdown(content)
        except InvalidSummaryContentError as exc:
            raise ChapterValidationError(str(exc)) from exc

        course = await self.course_repo.get_by_id_and_user(course_id=course_id, user_id=user_id)
        if not course:
            raise ChapterCourseNotFoundError(f"Course {course_id} not found.")

        chapter = await self._resolve_chapter_by_identifier(
            user_id=user_id,
            course_id=course_id,
            chapter_identifier=chapter_identifier,
        )
        if not chapter:
            raise ChapterNotFoundError(
                f"Chapter '{chapter_identifier}' not found in course '{course_id}'."
            )

        new_short_desc = (
            self._extract_short_description_from_markdown(clean_content)
            or chapter.short_description
        )
        if hasattr(self.chapter_repo, "update_chapter_summary"):
            updated = await self.chapter_repo.update_chapter_summary(
                chapter=chapter,
                content=clean_content,
                short_description=new_short_desc,
            )
        else:
            updated = await self.chapter_repo.update(
                chapter,
                detailed_summary=clean_content,
                short_description=new_short_desc,
                is_edited=True,
                status="ready",
            )

        if self.summary_repo is not None and hasattr(self.summary_repo, "sync_chapter_preview"):
            await self.summary_repo.sync_chapter_preview(
                course_id=course_id,
                user_id=user_id,
                chapter_index=updated.chapter_index,
                short_description=new_short_desc,
            )

        return self._to_detail_dto(updated, course.name)

    # -----------------------------------------------------------------------
    # Background Ingestion Pipeline: Syllabus Extraction & 0-Token Skeletons
    # -----------------------------------------------------------------------

    async def process_document_post_ingestion(
        self,
        document: Document,
    ) -> list[CourseChapter]:
        """Run syllabus CLO extraction or 0-token chapter skeleton creation after document reaches 'embedded'.

        Never summarizes full documents or multiple chapters at once during upload!
        """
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
                f"{AI_OUTPUT_FORMAT_INSTRUCTIONS}\n\n"
                f"{AI_JSON_FORMAT_INSTRUCTIONS}"
            )
            isolated = self.sanitizer.build_isolated_prompt(
                system_base=system_base,
                user_query="Trích xuất danh sách chuẩn đầu ra (CLOs) từ đề cương môn học.",
                retrieved_contexts=chunk_texts,
            )
            start_time = time.monotonic()
            try:
                extracted: ExtractedSyllabusCLOs = await self.gemini_adapter.agenerate_structured(
                    prompt=isolated.user_content,
                    response_schema=ExtractedSyllabusCLOs,
                    system_instruction=isolated.system_instruction,
                )
                clos_payload = [item.model_dump() for item in (extracted.clos or [])]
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

        await self.course_repo.update_syllabus_metadata(
            course_id=course.id,
            user_id=document.user_id,
            syllabus_clos=clos_payload,
            has_syllabus=True,
            reference_mode="syllabus",
        )

    async def _process_lecture_document(
        self,
        course: Course,
        document: Document,
        chunks: list[DocumentChunk],
    ) -> list[CourseChapter]:
        """Map a lecture document 1-to-1 to a 0-token 'pending' chapter skeleton (no full-doc AI call)."""
        existing_doc_chapters = await self.chapter_repo.list_by_source_document(
            source_document_id=document.id,
            user_id=document.user_id,
        )
        existing_ch = existing_doc_chapters[0] if existing_doc_chapters else None
        if existing_ch is not None:
            chapter_index = existing_ch.chapter_index
        else:
            chapter_index = await self.chapter_repo.get_next_chapter_index(
                course_id=course.id,
                user_id=document.user_id,
            )

        pages = [c.page_number for c in chunks if c.page_number is not None]
        start_page = min(pages) if pages else None
        end_page = max(pages) if pages else None
        start_chunk = min(c.chunk_index for c in chunks)
        end_chunk = max(c.chunk_index for c in chunks)

        # Preserve existing ready/edited summary if re-ingested; otherwise initialize 0-token 'pending' skeleton
        has_existing_summary = (
            existing_ch is not None
            and bool((existing_ch.detailed_summary or "").strip())
            and existing_ch.status == "ready"
        )
        upsert_kwargs: dict[str, Any] = {
            "course_id": course.id,
            "user_id": document.user_id,
            "chapter_index": chapter_index,
            "title": (existing_ch.title if has_existing_summary and existing_ch else None) or document.title,
            "source_document_id": document.id,
            "short_description": (
                existing_ch.short_description
                if has_existing_summary and existing_ch
                else PENDING_CHAPTER_DESCRIPTION
            ),
            "detailed_summary": (
                existing_ch.detailed_summary if has_existing_summary and existing_ch else ""
            ),
            "key_topics": list(existing_ch.key_topics or []) if has_existing_summary and existing_ch else [],
            "key_concepts": list(existing_ch.key_concepts or []) if has_existing_summary and existing_ch else [],
            "start_page": start_page,
            "end_page": end_page,
            "start_chunk_index": start_chunk,
            "end_chunk_index": end_chunk,
            "source_mode": "lecture_1to1",
            "status": "ready" if has_existing_summary else "pending",
        }
        if "preserve_edited" in inspect.signature(self.chapter_repo.upsert_chapter).parameters:
            upsert_kwargs["preserve_edited"] = True
        chapter = await self.chapter_repo.upsert_chapter(**upsert_kwargs)

        if self.chunk_repo is not None:
            await self.chunk_repo.assign_chapter_to_document_chunks(
                document_id=document.id,
                chapter_id=chapter.id,
            )

        return [chapter]

    async def _process_textbook_document(
        self,
        course: Course,
        document: Document,
        chunks: list[DocumentChunk],
    ) -> list[CourseChapter]:
        """Split a textbook via TOC/headings into 'pending' chapter skeletons without summarizing all chapters."""
        toc_entries = await self._extract_textbook_toc(
            course=course,
            document=document,
            chunks=chunks,
        )
        normalized_entries = self._normalize_toc_entries(toc_entries, chunks)

        existing_doc_chapters = await self.chapter_repo.list_by_source_document(
            source_document_id=document.id,
            user_id=document.user_id,
        )
        existing_by_offset: dict[int, CourseChapter] = {
            i: ch for i, ch in enumerate(existing_doc_chapters)
        }
        if existing_doc_chapters and len(existing_doc_chapters) == len(normalized_entries):
            target_indexes = [ch.chapter_index for ch in existing_doc_chapters]
        else:
            has_edited = any(bool(getattr(ch, "is_edited", False)) for ch in existing_doc_chapters)
            if existing_doc_chapters and not has_edited:
                await self.chapter_repo.delete_by_source_document(
                    source_document_id=document.id,
                    user_id=document.user_id,
                )
                existing_by_offset = {}
            next_idx = await self.chapter_repo.get_next_chapter_index(
                course_id=course.id,
                user_id=document.user_id,
            )
            target_indexes = [next_idx + i for i in range(len(normalized_entries))]

        created: list[CourseChapter] = []
        supports_preserve_edited = (
            "preserve_edited" in inspect.signature(self.chapter_repo.upsert_chapter).parameters
        )
        for offset, (idx, entry) in enumerate(zip(target_indexes, normalized_entries)):
            slice_chunks = [
                c
                for c in chunks
                if entry.start_chunk_index <= c.chunk_index <= entry.end_chunk_index
            ]
            if not slice_chunks:
                continue

            pages = [c.page_number for c in slice_chunks if c.page_number is not None]
            start_page = (
                entry.start_page if entry.start_page is not None else (min(pages) if pages else None)
            )
            end_page = (
                entry.end_page if entry.end_page is not None else (max(pages) if pages else None)
            )
            prev = existing_by_offset.get(offset)
            has_existing_summary = (
                prev is not None
                and bool((prev.detailed_summary or "").strip())
                and prev.status == "ready"
            )

            tb_upsert_kwargs: dict[str, Any] = {
                "course_id": course.id,
                "user_id": document.user_id,
                "chapter_index": idx,
                "title": (prev.title if has_existing_summary and prev else None) or entry.title,
                "source_document_id": document.id,
                "short_description": (
                    prev.short_description
                    if has_existing_summary and prev
                    else PENDING_CHAPTER_DESCRIPTION
                ),
                "detailed_summary": prev.detailed_summary if has_existing_summary and prev else "",
                "key_topics": list(prev.key_topics or []) if has_existing_summary and prev else [],
                "key_concepts": list(prev.key_concepts or []) if has_existing_summary and prev else [],
                "start_page": start_page,
                "end_page": end_page,
                "start_chunk_index": entry.start_chunk_index,
                "end_chunk_index": entry.end_chunk_index,
                "source_mode": "textbook_toc",
                "status": "ready" if has_existing_summary else "pending",
            }
            if supports_preserve_edited:
                tb_upsert_kwargs["preserve_edited"] = True
            chapter = await self.chapter_repo.upsert_chapter(**tb_upsert_kwargs)

            if self.chunk_repo is not None:
                await self.chunk_repo.assign_chapter_to_document_chunks(
                    document_id=document.id,
                    chapter_id=chapter.id,
                    start_chunk_index=entry.start_chunk_index,
                    end_chunk_index=entry.end_chunk_index,
                )
            created.append(chapter)

        return created

    async def _extract_textbook_toc(
        self,
        course: Course,
        document: Document,
        chunks: list[DocumentChunk],
    ) -> list[TextbookTOCEntry]:
        """Use TOC/heading chunks only (never full textbook body) to detect chapter boundaries."""
        if self.gemini_adapter is None or self.sanitizer is None:
            return self._fallback_split_textbook(chunks, document.title)

        toc_context: list[str] = []
        for c in chunks[:5]:
            page_info = f"Page {c.page_number}" if c.page_number else "Page ?"
            toc_context.append(f"[Chunk {c.chunk_index} | {page_info}] {c.content[:800]}")

        for c in chunks[5:]:
            heading_matches = _HEADING_FALLBACK_RE.findall(c.content)
            if heading_matches:
                page_info = f"Page {c.page_number}" if c.page_number else "Page ?"
                toc_context.append(f"[Chunk {c.chunk_index} | {page_info}] {c.content[:350]}")
            if len(toc_context) >= 35:
                break

        system_base = (
            f"Bạn là chuyên gia phân tích cấu trúc giáo trình môn '{course.name}'. "
            f"Dựa trên mục lục và các dòng tiêu đề có gắn thẻ [Chunk X | Page Y], hãy phân tách giáo trình "
            f"thành các chương lớn liên tiếp nhau.\n"
            f"Yêu cầu:\n"
            f"- Trả về danh sách `chapters` theo thứ tự tăng dần của `start_chunk_index`.\n"
            f"- Các khoảng `[start_chunk_index, end_chunk_index]` không được chồng chéo và nằm trong "
            f"[{chunks[0].chunk_index}, {chunks[-1].chunk_index}].\n"
            f"{AI_OUTPUT_FORMAT_INSTRUCTIONS}\n\n"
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
        chunks: list[DocumentChunk],
    ) -> list[TextbookTOCEntry]:
        """Clamp and normalize TOC chunk boundaries to cover all chunks cleanly."""
        min_idx = min(c.chunk_index for c in chunks)
        max_idx = max(c.chunk_index for c in chunks)

        if not raw_entries:
            return [
                TextbookTOCEntry(
                    title="Chương 1: Nội dung trọng tâm",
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
                next_start = max(
                    start_idx + 1, min(sorted_entries[pos + 1].start_chunk_index, max_idx)
                )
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
        chunks: list[DocumentChunk],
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
        """Extract simple bullet/CLO lines as fallback if Gemini is unavailable."""
        clos: list[dict[str, Any]] = []
        clo_re = re.compile(r"^\s*(?:CLO\s*\d+|G\d+|\d+\.)\s*[:.\-]?\s*(.+)$", re.IGNORECASE)
        for text_block in chunk_texts:
            for line in text_block.splitlines():
                match = clo_re.match(line.strip())
                if match and len(match.group(1).strip()) > 10:
                    clos.append(
                        {
                            "code": f"CLO{len(clos) + 1}",
                            "description": match.group(1).strip()[:400],
                            "topics": [],
                        }
                    )
                if len(clos) >= 12:
                    return clos
        return clos

    async def _generate_chapter_summary(
        self,
        course: Course,
        default_title: str,
        chunks: list[DocumentChunk],
        user_id: uuid.UUID,
        raise_on_error: bool = False,
    ) -> tuple[GeneratedChapterContent, str]:
        """Generate exam-focused detailed chapter summary via Gemini for a single chapter."""
        chunk_texts = [
            c.content.strip()
            for c in chunks[:45]
            if c.content and c.content.strip()
        ]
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
            )

        has_syllabus = bool(getattr(course, "has_syllabus", False) or False)
        clos = list(getattr(course, "syllabus_clos", None) or [])
        syllabus_guidance = (
            f"Môn học đã có Chuẩn đầu ra (CLOs): {clos[:10]}. Hãy đối chiếu nội dung chương với các CLOs liên quan."
            if has_syllabus and clos
            else "Môn học chưa có Đề cương riêng — hãy bám sát nội dung gốc của chương và trích xuất đầy đủ khái niệm cốt lõi."
        )

        system_base = (
            f"Môn học: '{course.name}'. {syllabus_guidance}\n"
            f"{EXAM_FOCUSED_SUMMARY_INSTRUCTIONS}\n\n"
            f"Hãy trả về JSON cho chương '{default_title}' trong đó trường `detailed_summary` tuân thủ nghiêm ngặt "
            f"3 phần cố định: (1) Mục tiêu & Khung kiến thức cốt lõi, (2) Phân tích kiến thức chi tiết, "
            f"(3) Trọng tâm ôn tập Thi & Kiểm tra.\n\n"
            f"{AI_JSON_FORMAT_INSTRUCTIONS}"
        )
        isolated = self.sanitizer.build_isolated_prompt(
            system_base=system_base,
            user_query=(
                f"Tạo bản tóm tắt chi tiết định dạng trọng tâm ôn tập (thi, kiểm tra) "
                f"cho riêng chương '{default_title}'."
            ),
            retrieved_contexts=chunk_texts,
        )

        start_time = time.monotonic()
        self._last_chapter_conf_eval: ConfidenceEvaluation | None = None
        try:
            generated: GeneratedChapterContent = await self.gemini_adapter.agenerate_structured(
                prompt=isolated.user_content,
                response_schema=GeneratedChapterContent,
                system_instruction=isolated.system_instruction,
            )
            conf_eval: ConfidenceEvaluation | None = None
            if self.confidence_service is not None:
                conf_eval = await self.confidence_service.evaluate_flow_output(
                    flow="chapter_summary",
                    output_statements=generated.detailed_summary,
                    source_chunks=chunks[:20],
                    query_text=f"{course.name} - {default_title}",
                    extra_metadata={"scope_mode": "chapter_current"},
                )
                self._last_chapter_conf_eval = conf_eval
            await self._log_usage(
                user_id=user_id,
                feature="chapter_summary_cache",
                latency_ms=int((time.monotonic() - start_time) * 1000),
                status="success",
                confidence_eval=conf_eval,
            )
            return generated, "ready"
        except (QuotaError, GeminiAdapterError) as exc:
            await self._log_usage(
                user_id=user_id,
                feature="chapter_summary_cache",
                latency_ms=int((time.monotonic() - start_time) * 1000),
                status="failed",
                error_message=str(exc),
            )
            if raise_on_error:
                raise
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
            )
        except Exception as exc:
            logger.warning("Chapter summary AI generation failed for '%s': %s", default_title, exc)
            await self._log_usage(
                user_id=user_id,
                feature="chapter_summary_cache",
                latency_ms=int((time.monotonic() - start_time) * 1000),
                status="failed",
                error_message=str(exc),
            )
            if raise_on_error:
                raise ChapterServiceError(f"Không thể tạo tóm tắt chương qua AI: {exc}") from exc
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
            )

    async def _sync_course_summary_chapters(
        self,
        course: Course,
        user_id: uuid.UUID,
        source_document_id: uuid.UUID,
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
        if source_document_id not in doc_ids:
            doc_ids.append(source_document_id)
        model_name = existing.model_name

        sync_kwargs: dict[str, Any] = {
            "course_id": course.id,
            "user_id": user_id,
            "overview": overview,
            "chapters": chapters_payload,
            "key_concepts": concepts_payload,
            "source_document_ids": doc_ids,
            "model_name": model_name,
            "status": existing.status,
        }
        if "preserve_edited_overview" in inspect.signature(self.summary_repo.upsert_summary).parameters:
            sync_kwargs["preserve_edited_overview"] = True
        await self.summary_repo.upsert_summary(**sync_kwargs)

    async def _log_usage(
        self,
        user_id: uuid.UUID,
        feature: str,
        latency_ms: int,
        status: str,
        error_message: str | None = None,
        confidence_eval: ConfidenceEvaluation | None = None,
    ) -> None:
        if self.usage_logger is None:
            return
        adapter_model = getattr(self.gemini_adapter, "model", None)
        model_name = (
            adapter_model
            if isinstance(adapter_model, str) and adapter_model.strip()
            else "gemini-structured"
        )
        log_kwargs: dict[str, Any] = {
            "user_id": user_id,
            "feature": feature,
            "model_name": model_name,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
            "latency_ms": latency_ms,
            "request_status": status,
            "error_message": error_message,
        }
        if confidence_eval is not None:
            try:
                sig = inspect.signature(self.usage_logger.log_ai_call)
                has_var_kw = any(
                    p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
                )
                if has_var_kw or "confidence_score" in sig.parameters:
                    log_kwargs["confidence_score"] = confidence_eval.confidence_score
                    log_kwargs["confidence_level"] = confidence_eval.confidence_level
                    log_kwargs["confidence_breakdown"] = confidence_eval.confidence_breakdown
            except (TypeError, ValueError):
                pass
        await self.usage_logger.log_ai_call(**log_kwargs)


def get_chapter_read_service(
    course_repo: Annotated[CourseRepository, Depends(get_course_repo)],
    chapter_repo: Annotated[ChapterRepository, Depends(get_chapter_repo)],
) -> ChapterService:
    """FastAPI dependency provider for 0-token chapter and syllabus metadata reads."""
    return ChapterService(
        course_repo=course_repo,
        chapter_repo=chapter_repo,
    )


def get_chapter_edit_service(
    course_repo: Annotated[CourseRepository, Depends(get_course_repo)],
    chapter_repo: Annotated[ChapterRepository, Depends(get_chapter_repo)],
    summary_repo: Annotated[CourseSummaryRepository, Depends(get_course_summary_repo)],
) -> ChapterService:
    """FastAPI dependency provider for 0-token inline chapter summary editing."""
    return ChapterService(
        course_repo=course_repo,
        chapter_repo=chapter_repo,
        summary_repo=summary_repo,
    )


def get_chapter_service(
    course_repo: Annotated[CourseRepository, Depends(get_course_repo)],
    chapter_repo: Annotated[ChapterRepository, Depends(get_chapter_repo)],
    chunk_repo: Annotated[DocumentChunkRepository, Depends(get_chunk_repo)],
    summary_repo: Annotated[CourseSummaryRepository, Depends(get_course_summary_repo)],
    gemini_adapter: Annotated[GeminiAdapter, Depends(get_gemini_adapter)],
    usage_logger: Annotated[AIUsageLogger, Depends(get_ai_usage_logger)],
    sanitizer: Annotated[PromptSanitizer, Depends(get_prompt_sanitizer)],
    quota_service: Annotated[AIQuotaService, Depends(get_quota_service)],
    confidence_service: Annotated[ConfidenceService, Depends(get_confidence_service)],
) -> ChapterService:
    """FastAPI dependency provider for full ChapterService."""
    return ChapterService(
        course_repo=course_repo,
        chapter_repo=chapter_repo,
        chunk_repo=chunk_repo,
        summary_repo=summary_repo,
        gemini_adapter=gemini_adapter,
        usage_logger=usage_logger,
        sanitizer=sanitizer,
        quota_service=quota_service,
        confidence_service=confidence_service,
    )


__all__ = [
    "CONTENT_DRIVEN_STATUS_MESSAGE",
    "PENDING_CHAPTER_DESCRIPTION",
    "ChapterCourseNotFoundError",
    "ChapterDetailDTO",
    "ChapterNotFoundError",
    "ChapterService",
    "ChapterServiceError",
    "ChapterSummaryDTO",
    "ChapterValidationError",
    "CourseSyllabusMetadataDTO",
    "ExtractedCLOItem",
    "ExtractedSyllabusCLOs",
    "ExtractedTextbookTOC",
    "GeneratedChapterContent",
    "TextbookTOCEntry",
    "get_chapter_edit_service",
    "get_chapter_read_service",
    "get_chapter_service",
]
