"""Chapter Service for automatic chapter splitting, zero-token caching, and 0-token reads."""

from __future__ import annotations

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
from app.repositories.clo_repo import CLORepository, CourseCLO, get_clo_repo
from app.repositories.course_repo import Course, CourseRepository, get_course_repo
from app.repositories.course_summary_repo import (
    CourseSummaryRepository,
    get_course_summary_repo,
)
from app.repositories.document_repo import Document, DocumentRepository, get_document_repo
from app.services.clo_service import (
    NO_CLO_PROMPT_GUARD,
    CLOService,
    format_chapter_clo_prompt_block,
    sanitize_summary_clo_tags,
)
from app.services.sanitizer import PromptSanitizer, get_prompt_sanitizer

logger = logging.getLogger("edusense.services.chapters")

CONTENT_DRIVEN_STATUS_MESSAGE = (
    "Môn học chưa có Đề cương — nội dung AI đang được tổng hợp trực tiếp từ tài liệu bài giảng"
)

_HEADING_FALLBACK_RE = re.compile(
    r"^\s*(?:#{1,4}\s*)?(?P<kind>chương|chapter|bài|tuần|week|phần|part|module|unit|lesson|section)"
    r"\s+(?P<num>\d+|[ivxlcdm]+)\b[:.\-–\s]*(?P<rest>.*)$",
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
    """Raised when chapter update payload is invalid."""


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
    has_summary: bool = True
    clo_ids: list[str] = field(default_factory=list)
    clo_codes: list[str] = field(default_factory=list)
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
    has_summary: bool = True
    clo_ids: list[str] = field(default_factory=list)
    clo_codes: list[str] = field(default_factory=list)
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
        gemini_adapter: GeminiAdapter | None = None,
        usage_logger: AIUsageLogger | None = None,
        sanitizer: PromptSanitizer | None = None,
        clo_repo: CLORepository | None = None,
        document_repo: DocumentRepository | None = None,
    ) -> None:
        self.course_repo = course_repo
        self.chapter_repo = chapter_repo
        self.chunk_repo = chunk_repo
        self.summary_repo = summary_repo
        self.gemini_adapter = gemini_adapter
        self.usage_logger = usage_logger
        self.sanitizer = sanitizer
        self.clo_repo = clo_repo
        self.document_repo = document_repo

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

        await self.ensure_unlinked_study_documents_have_chapters(
            user_id=user_id,
            course_id=course_id,
        )

        chapters = await self.chapter_repo.list_by_course(course_id=course_id, user_id=user_id)
        metadata = self.build_syllabus_metadata(course)
        clos_by_chapter: dict[uuid.UUID, list[CourseCLO]] = {}
        if self.clo_repo is not None and chapters:
            clos_by_chapter = await self.clo_repo.list_clos_for_chapters(
                chapter_ids=[ch.id for ch in chapters],
                user_id=user_id,
            )

        items: list[ChapterSummaryDTO] = []
        for ch in chapters:
            mapped_clos = clos_by_chapter.get(ch.id, [])
            ch_clo_ids = (
                [str(c.id) for c in mapped_clos]
                if mapped_clos
                else [str(cid) for cid in (getattr(ch, "clo_ids", None) or [])]
            )
            ch_clo_codes = [c.code for c in mapped_clos]
            items.append(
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
                    is_edited=bool(getattr(ch, "is_edited", False) or False),
                    has_summary=bool((getattr(ch, "detailed_summary", None) or "").strip()),
                    clo_ids=ch_clo_ids,
                    clo_codes=ch_clo_codes,
                    summary_scope_mode=str(
                        getattr(ch, "summary_scope_mode", None) or "chapter_current"
                    ),
                )
            )
        return items, metadata

    async def _resolve_chapter(
        self,
        *,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        chapter_identifier: str | uuid.UUID,
    ) -> CourseChapter | None:
        """Resolve a chapter by UUID or integer chapter_index within a course."""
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

    async def _build_chapter_detail_dto(
        self,
        *,
        chapter: CourseChapter,
        course: Course,
        user_id: uuid.UUID,
    ) -> ChapterDetailDTO:
        mapped_clos: list[CourseCLO] = []
        if self.clo_repo is not None:
            mapped_clos = await self.clo_repo.list_clos_for_chapter(
                chapter_id=chapter.id,
                user_id=user_id,
            )
        ch_clo_ids = (
            [str(c.id) for c in mapped_clos]
            if mapped_clos
            else [str(cid) for cid in (getattr(chapter, "clo_ids", None) or [])]
        )
        ch_clo_codes = [c.code for c in mapped_clos]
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
            is_edited=bool(getattr(chapter, "is_edited", False) or False),
            has_summary=bool((getattr(chapter, "detailed_summary", None) or "").strip()),
            clo_ids=ch_clo_ids,
            clo_codes=ch_clo_codes,
            summary_scope_mode=str(
                getattr(chapter, "summary_scope_mode", None) or "chapter_current"
            ),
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

        chapter = await self._resolve_chapter(
            user_id=user_id,
            course_id=course_id,
            chapter_identifier=chapter_identifier,
        )
        if not chapter:
            raise ChapterNotFoundError(
                f"Chapter '{chapter_identifier}' not found in course '{course_id}'."
            )

        return await self._build_chapter_detail_dto(
            chapter=chapter,
            course=course,
            user_id=user_id,
        )

    async def update_chapter_summary(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        chapter_identifier: str | uuid.UUID,
        content: str,
    ) -> ChapterDetailDTO:
        """Directly overwrite chapter detailed_summary, mark is_edited=True, and update timestamp (YC 1)."""
        if not (content or "").strip():
            raise ChapterValidationError("Nội dung tóm tắt chương không được để trống.")

        course = await self.course_repo.get_by_id_and_user(course_id=course_id, user_id=user_id)
        if not course:
            raise ChapterCourseNotFoundError(f"Course {course_id} not found.")

        chapter = await self._resolve_chapter(
            user_id=user_id,
            course_id=course_id,
            chapter_identifier=chapter_identifier,
        )
        if not chapter:
            raise ChapterNotFoundError(
                f"Chapter '{chapter_identifier}' not found in course '{course_id}'."
            )

        if hasattr(self.chapter_repo, "update_summary_content"):
            updated = await self.chapter_repo.update_summary_content(chapter, content)
        else:
            updated = await self.chapter_repo.update(
                chapter,
                detailed_summary=content,
                is_edited=True,
            )

        return await self._build_chapter_detail_dto(
            chapter=updated,
            course=course,
            user_id=user_id,
        )

    # -----------------------------------------------------------------------
    # Background Ingestion Pipeline: Syllabus Extraction & Chapter Splitting
    # -----------------------------------------------------------------------

    @staticmethod
    def _clean_document_chapter_title(raw_title: str) -> str:
        """Strip common document file extensions to form a clean chapter title."""
        cleaned = re.sub(
            r"\.(?:pdf|pptx|ppt|docx|doc|txt|md)$",
            "",
            (raw_title or "").strip(),
            flags=re.IGNORECASE,
        ).strip()
        return cleaned or (raw_title or "Tài liệu học tập").strip()

    async def register_document_chapter_skeletons(
        self,
        document: Document,
    ) -> list[CourseChapter]:
        """Register 0-token chapter skeleton(s) for an embedded lecture/textbook document.

        Idempotent: if the document already has linked chapter(s) in `course_chapters`,
        returns them untouched without overwriting summaries or `is_edited` flags.
        """
        if document.course_id is None or document.status != "embedded":
            return []

        doc_role = getattr(document, "document_role", None) or "lecture"
        if doc_role not in ("lecture", "textbook"):
            return []

        if self.chunk_repo is None:
            return []

        existing_doc_chapters = await self.chapter_repo.list_by_source_document(
            source_document_id=document.id,
            user_id=document.user_id,
        )
        if existing_doc_chapters:
            return existing_doc_chapters

        chunks = await self.chunk_repo.get_text_chunks_by_document(document.id)
        if not chunks:
            return []

        clean_title = self._clean_document_chapter_title(document.title)

        # Phương án 1 (0 AI tokens): detect multi-chapter headings for BOTH lecture and textbook
        raw_entries = self._fallback_split_textbook(chunks, clean_title)
        if doc_role == "textbook" or len(raw_entries) >= 2:
            normalized_entries = self._normalize_toc_entries(raw_entries, chunks)
            next_idx = await self.chapter_repo.get_next_chapter_index(
                course_id=document.course_id,
                user_id=document.user_id,
            )
            created: list[CourseChapter] = []
            for offset, entry in enumerate(normalized_entries):
                slice_chunks = [
                    c
                    for c in chunks
                    if entry.start_chunk_index <= c.chunk_index <= entry.end_chunk_index
                ]
                if not slice_chunks:
                    continue
                pages = [c.page_number for c in slice_chunks if c.page_number is not None]
                start_page = (
                    entry.start_page
                    if entry.start_page is not None
                    else (min(pages) if pages else None)
                )
                end_page = (
                    entry.end_page
                    if entry.end_page is not None
                    else (max(pages) if pages else None)
                )
                chapter = await self.chapter_repo.upsert_chapter(
                    course_id=document.course_id,
                    user_id=document.user_id,
                    chapter_index=next_idx + offset,
                    title=entry.title or clean_title,
                    source_document_id=document.id,
                    short_description="",
                    detailed_summary="",
                    key_topics=[],
                    key_concepts=[],
                    start_page=start_page,
                    end_page=end_page,
                    start_chunk_index=entry.start_chunk_index,
                    end_chunk_index=entry.end_chunk_index,
                    source_mode="textbook_toc",
                    status="ready",
                    is_edited=False,
                    summary_scope_mode="chapter_current",
                )
                if hasattr(self.chunk_repo, "assign_chapter_to_document_chunks"):
                    await self.chunk_repo.assign_chapter_to_document_chunks(
                        document_id=document.id,
                        chapter_id=chapter.id,
                        start_chunk_index=entry.start_chunk_index,
                        end_chunk_index=entry.end_chunk_index,
                    )
                created.append(chapter)
            await self._auto_map_existing_course_clos_to_new_chapters(
                user_id=document.user_id,
                course_id=document.course_id,
                new_chapters=created,
            )
            return created

        # Default: lecture 1-to-1 skeleton (0 AI tokens)
        chapter_index = await self.chapter_repo.get_next_chapter_index(
            course_id=document.course_id,
            user_id=document.user_id,
        )
        pages = [c.page_number for c in chunks if c.page_number is not None]
        start_page = min(pages) if pages else None
        end_page = max(pages) if pages else None
        start_chunk = min(c.chunk_index for c in chunks)
        end_chunk = max(c.chunk_index for c in chunks)

        chapter = await self.chapter_repo.upsert_chapter(
            course_id=document.course_id,
            user_id=document.user_id,
            chapter_index=chapter_index,
            title=clean_title,
            source_document_id=document.id,
            short_description="",
            detailed_summary="",
            key_topics=[],
            key_concepts=[],
            start_page=start_page,
            end_page=end_page,
            start_chunk_index=start_chunk,
            end_chunk_index=end_chunk,
            source_mode="lecture_1to1",
            status="ready",
            is_edited=False,
            summary_scope_mode="chapter_current",
        )
        if hasattr(self.chunk_repo, "assign_chapter_to_document_chunks"):
            await self.chunk_repo.assign_chapter_to_document_chunks(
                document_id=document.id,
                chapter_id=chapter.id,
            )
        await self._auto_map_existing_course_clos_to_new_chapters(
            user_id=document.user_id,
            course_id=document.course_id,
            new_chapters=[chapter],
        )
        return [chapter]

    async def _auto_map_existing_course_clos_to_new_chapters(
        self,
        *,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        new_chapters: list[CourseChapter],
    ) -> None:
        """If the course already has CLOs, auto-map them to newly created chapter skeletons."""
        if self.clo_repo is None or not new_chapters:
            return
        course_clos = await self.clo_repo.list_by_course(
            course_id=course_id,
            user_id=user_id,
        )
        if not course_clos:
            return
        clo_svc = CLOService(
            clo_repo=self.clo_repo,
            course_repo=self.course_repo,
            chapter_repo=self.chapter_repo,
            chunk_repo=self.chunk_repo,
            gemini_adapter=self.gemini_adapter,
            sanitizer=self.sanitizer,
        )
        await clo_svc.auto_map_clos_to_chapters(
            user_id=user_id,
            course_id=course_id,
            clos=course_clos,
            chapters=new_chapters,
            read_chunks=True,
        )

    async def ensure_unlinked_study_documents_have_chapters(
        self,
        *,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
    ) -> list[CourseChapter]:
        """Backfill 0-token chapter skeletons for any embedded study docs lacking chapters."""
        if self.document_repo is None or self.chunk_repo is None:
            return []
        if not callable(getattr(self.chapter_repo, "list_by_source_document", None)):
            return []
        if not callable(getattr(self.chapter_repo, "get_next_chapter_index", None)):
            return []

        docs, _ = await self.document_repo.list_documents(
            user_id=user_id,
            course_id=course_id,
            status="embedded",
            limit=100,
        )
        study_docs = [
            d
            for d in docs
            if (getattr(d, "document_role", None) or "lecture") in ("lecture", "textbook")
        ]
        if not study_docs:
            return []

        study_docs.sort(key=lambda d: (d.created_at, (d.original_file_name or d.title or "").lower()))
        existing_chapters = await self.chapter_repo.list_by_course(
            course_id=course_id,
            user_id=user_id,
        )
        linked_doc_ids = {
            ch.source_document_id
            for ch in existing_chapters
            if ch.source_document_id is not None
        }

        created_all: list[CourseChapter] = []
        for doc in study_docs:
            if doc.id in linked_doc_ids:
                continue
            created = await self.register_document_chapter_skeletons(doc)
            if created:
                created_all.extend(created)
                linked_doc_ids.add(doc.id)

        if created_all:
            sess = getattr(self.chapter_repo, "session", None)
            if sess is not None and hasattr(sess, "commit"):
                await sess.commit()
        return created_all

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

        # Preserve existing course_chapters strictly per Task 2.1 acceptance criteria.
        await self.course_repo.update_syllabus_metadata(
            course_id=course.id,
            user_id=document.user_id,
            syllabus_clos=clos_payload,
            has_syllabus=True,
            reference_mode="syllabus",
        )
        # YC 5: Persist extracted CLOs into normalized course_clos & auto-map to existing chapters
        if self.clo_repo is not None and clos_payload:
            clo_svc = CLOService(
                clo_repo=self.clo_repo,
                course_repo=self.course_repo,
                chapter_repo=self.chapter_repo,
                chunk_repo=self.chunk_repo,
                gemini_adapter=self.gemini_adapter,
                sanitizer=self.sanitizer,
            )
            await clo_svc.persist_extracted_clos_and_map(
                user_id=document.user_id,
                course_id=course.id,
                clos_payload=clos_payload,
            )

    async def _process_lecture_document(
        self,
        course: Course,
        document: Document,
        chunks: list[DocumentChunk],
    ) -> list[CourseChapter]:
        """Map a lecture document 1-to-1 to an independent chapter with cached AI summary."""
        existing_doc_chapters = await self.chapter_repo.list_by_source_document(
            source_document_id=document.id,
            user_id=document.user_id,
        )
        if existing_doc_chapters:
            chapter_index = existing_doc_chapters[0].chapter_index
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

        generated, status = await self._generate_chapter_summary(
            course=course,
            default_title=document.title,
            chunks=chunks,
            user_id=document.user_id,
        )

        chapter = await self.chapter_repo.upsert_chapter(
            course_id=course.id,
            user_id=document.user_id,
            chapter_index=chapter_index,
            title=generated.title or document.title,
            source_document_id=document.id,
            short_description=generated.short_description,
            detailed_summary=generated.detailed_summary,
            key_topics=generated.key_topics,
            key_concepts=[c.model_dump() for c in generated.key_concepts],
            start_page=start_page,
            end_page=end_page,
            start_chunk_index=start_chunk,
            end_chunk_index=end_chunk,
            source_mode="lecture_1to1",
            status=status,
        )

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
        """Split a consolidated textbook into multiple chapters via TOC/headings and cache each."""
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
        if existing_doc_chapters and len(existing_doc_chapters) == len(normalized_entries):
            target_indexes = [ch.chapter_index for ch in existing_doc_chapters]
        else:
            if existing_doc_chapters:
                await self.chapter_repo.delete_by_source_document(
                    source_document_id=document.id,
                    user_id=document.user_id,
                )
            next_idx = await self.chapter_repo.get_next_chapter_index(
                course_id=course.id,
                user_id=document.user_id,
            )
            target_indexes = [next_idx + i for i in range(len(normalized_entries))]

        created: list[CourseChapter] = []
        for idx, entry in zip(target_indexes, normalized_entries):
            slice_chunks = [
                c
                for c in chunks
                if entry.start_chunk_index <= c.chunk_index <= entry.end_chunk_index
            ]
            if not slice_chunks:
                continue

            pages = [c.page_number for c in slice_chunks if c.page_number is not None]
            start_page = entry.start_page if entry.start_page is not None else (min(pages) if pages else None)
            end_page = entry.end_page if entry.end_page is not None else (max(pages) if pages else None)

            generated, status = await self._generate_chapter_summary(
                course=course,
                default_title=entry.title,
                chunks=slice_chunks,
                user_id=document.user_id,
            )

            chapter = await self.chapter_repo.upsert_chapter(
                course_id=course.id,
                user_id=document.user_id,
                chapter_index=idx,
                title=generated.title or entry.title,
                source_document_id=document.id,
                short_description=generated.short_description,
                detailed_summary=generated.detailed_summary,
                key_topics=generated.key_topics,
                key_concepts=[c.model_dump() for c in generated.key_concepts],
                start_page=start_page,
                end_page=end_page,
                start_chunk_index=entry.start_chunk_index,
                end_chunk_index=entry.end_chunk_index,
                source_mode="textbook_toc",
                status=status,
            )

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
        chunks: list[DocumentChunk],
        default_title: str,
    ) -> list[TextbookTOCEntry]:
        """Zero-token heading boundary splitter supporting multi-chapter lectures & textbooks.

        Detects Vietnamese/English chapter headings (Chương, Chapter, Bài, Tuần, Week,
        Phần, Part, Module, Unit, Lesson, Section), ignores dense Table-of-Contents
        chunks (>=3 headings stacked in one chunk), and deduplicates repeated slide headers.
        """
        ordered_chunks = sorted(chunks, key=lambda c: c.chunk_index)
        markers: list[tuple[int, str]] = []
        seen_heading_keys: set[tuple[str, str]] = set()

        for c in ordered_chunks:
            lines = [ln.strip() for ln in (c.content or "").splitlines() if ln.strip()]
            if not lines:
                continue

            # Skip Table-of-Contents / index chunks listing 3+ chapters together
            heading_hits_in_chunk = sum(
                1 for ln in lines if _HEADING_FALLBACK_RE.match(ln)
            )
            if heading_hits_in_chunk >= 3:
                continue

            # Inspect the first 3 non-empty lines (handles slide numbers/headers before title)
            for candidate in lines[:3]:
                match = _HEADING_FALLBACK_RE.match(candidate)
                if not match:
                    continue
                kind_key = (match.group("kind") or "").lower()
                num_key = (match.group("num") or "").lower()
                heading_key = (kind_key, num_key)
                if heading_key in seen_heading_keys:
                    break
                seen_heading_keys.add(heading_key)
                clean_heading = re.sub(r"^#{1,4}\s*", "", candidate).strip()[:200]
                markers.append((c.chunk_index, clean_heading))
                break

        if len(markers) <= 1:
            return [
                TextbookTOCEntry(
                    title=default_title,
                    start_chunk_index=ordered_chunks[0].chunk_index,
                    end_chunk_index=ordered_chunks[-1].chunk_index,
                )
            ]

        entries: list[TextbookTOCEntry] = []
        for i, (start_idx, heading) in enumerate(markers):
            end_idx = (
                markers[i + 1][0] - 1
                if i + 1 < len(markers)
                else ordered_chunks[-1].chunk_index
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
        chapter_clos: list[CourseCLO] | None = None,
    ) -> tuple[GeneratedChapterContent, str]:
        """Generate and return cached chapter summary content via Gemini once."""
        chunk_texts = [
            c.content.strip()
            for c in chunks[:40]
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

        if chapter_clos:
            syllabus_guidance = format_chapter_clo_prompt_block(chapter_clos)
            clo_detail_hint = "tiêu đề mục gắn đúng mã CLO từ danh sách trên, "
        else:
            has_syllabus = bool(getattr(course, "has_syllabus", False) or False)
            clos = list(getattr(course, "syllabus_clos", None) or [])
            if has_syllabus and clos and self.clo_repo is None:
                syllabus_guidance = (
                    f"Môn học đã có Chuẩn đầu ra (CLOs): {clos[:10]}. Hãy đối chiếu nội dung chương với các CLOs liên quan."
                )
                clo_detail_hint = ""
            else:
                syllabus_guidance = NO_CLO_PROMPT_GUARD
                clo_detail_hint = ""

        system_base = (
            f"Bạn là chuyên gia sư phạm của hệ thống EduSense cho môn học '{course.name}' (dành cho học viên tự học ở mọi đối tượng). "
            f"Định dạng đầu ra CỐ ĐỊNH: **Chi tiết + Trọng tâm ôn tập (thi, kiểm tra)**.\n"
            f"{syllabus_guidance}\n"
            f"Nhiệm vụ: Tạo bản tóm tắt kiến thức chuyên sâu cho 1 chương học để lưu cache:\n"
            f"1. 'title': Tên chương rõ ràng, chuẩn học thuật (dựa theo '{default_title}').\n"
            f"2. 'short_description': Đoạn giới thiệu 3-4 câu khái quát nội dung kiến thức trọng tâm của chương.\n"
            f"3. 'detailed_summary': Bản tóm tắt chi tiết, đầy đủ toàn bộ kiến thức cốt lõi của chương theo cấu trúc trọng tâm ôn thi/kiểm tra bằng Markdown ({clo_detail_hint}giải thích sâu các khái niệm/nguyên lý, công thức/ví dụ minh họa, điểm dễ nhầm và câu hỏi thường gặp).\n"
            f"4. 'key_topics': Danh sách 3-8 chủ đề trọng tâm.\n"
            f"5. 'key_concepts': Danh sách khái niệm cốt lõi kèm định nghĩa đầy đủ.\n"
            f"TUYỆT ĐỐI KHÔNG nhắc lại thông tin hành chính (mã môn, số tín chỉ, giờ giảng, chuyên cần, nhà xuất bản). Luôn gọi người học là 'học viên'.\n"
            f"Viết bằng TIẾNG VIỆT chuẩn học thuật.\n\n"
            f"{AI_OUTPUT_FORMAT_INSTRUCTIONS}\n\n"
            f"{AI_JSON_FORMAT_INSTRUCTIONS}"
        )
        isolated = self.sanitizer.build_isolated_prompt(
            system_base=system_base,
            user_query=f"Tạo tóm tắt chi tiết và khung khái niệm cốt lõi cho chương '{default_title}'.",
            retrieved_contexts=chunk_texts,
        )

        start_time = time.monotonic()
        try:
            generated: GeneratedChapterContent = await self.gemini_adapter.agenerate_structured(
                prompt=isolated.user_content,
                response_schema=GeneratedChapterContent,
                system_instruction=isolated.system_instruction,
            )
            await self._log_usage(
                user_id=user_id,
                feature="chapter_summary_cache",
                latency_ms=int((time.monotonic() - start_time) * 1000),
                status="success",
            )
            generated = generated.model_copy(
                update={
                    "short_description": sanitize_summary_clo_tags(
                        generated.short_description,
                        allowed_clos=chapter_clos,
                    ),
                    "detailed_summary": sanitize_summary_clo_tags(
                        generated.detailed_summary,
                        allowed_clos=chapter_clos,
                    ),
                }
            )
            return generated, "ready"
        except (GeminiAdapterError, Exception) as exc:
            logger.warning("Chapter summary AI generation failed for '%s': %s", default_title, exc)
            await self._log_usage(
                user_id=user_id,
                feature="chapter_summary_cache",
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

        await self.summary_repo.upsert_summary(
            course_id=course.id,
            user_id=user_id,
            overview=overview,
            chapters=chapters_payload,
            key_concepts=concepts_payload,
            source_document_ids=doc_ids,
            model_name=model_name,
            status=existing.status,
        )

    async def _log_usage(
        self,
        user_id: uuid.UUID,
        feature: str,
        latency_ms: int,
        status: str,
        error_message: str | None = None,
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
            prompt_tokens=0,
            completion_tokens=0,
            total_tokens=0,
            latency_ms=latency_ms,
            request_status=status,
            error_message=error_message,
        )


def get_chapter_read_service(
    course_repo: Annotated[CourseRepository, Depends(get_course_repo)],
    chapter_repo: Annotated[ChapterRepository, Depends(get_chapter_repo)],
    clo_repo: Annotated[CLORepository, Depends(get_clo_repo)],
    document_repo: Annotated[DocumentRepository, Depends(get_document_repo)],
    chunk_repo: Annotated[DocumentChunkRepository, Depends(get_chunk_repo)],
) -> ChapterService:
    """FastAPI dependency provider for 0-token chapter and syllabus metadata reads."""
    # Avoid leaking real DB repos when unit tests override course_repo/chapter_repo with in-memory fakes
    use_aux = (
        getattr(course_repo, "session", None) is not None
        and getattr(chapter_repo, "session", None) is not None
    )
    return ChapterService(
        course_repo=course_repo,
        chapter_repo=chapter_repo,
        clo_repo=clo_repo if use_aux or getattr(clo_repo, "session", None) is None else None,
        document_repo=document_repo if use_aux else None,
        chunk_repo=chunk_repo if use_aux else None,
    )


def get_chapter_service(
    course_repo: Annotated[CourseRepository, Depends(get_course_repo)],
    chapter_repo: Annotated[ChapterRepository, Depends(get_chapter_repo)],
    chunk_repo: Annotated[DocumentChunkRepository, Depends(get_chunk_repo)],
    summary_repo: Annotated[CourseSummaryRepository, Depends(get_course_summary_repo)],
    gemini_adapter: Annotated[GeminiAdapter, Depends(get_gemini_adapter)],
    usage_logger: Annotated[AIUsageLogger, Depends(get_ai_usage_logger)],
    sanitizer: Annotated[PromptSanitizer, Depends(get_prompt_sanitizer)],
    clo_repo: Annotated[CLORepository, Depends(get_clo_repo)],
    document_repo: Annotated[DocumentRepository, Depends(get_document_repo)],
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
        clo_repo=clo_repo,
        document_repo=document_repo,
    )


__all__ = [
    "CONTENT_DRIVEN_STATUS_MESSAGE",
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
    "get_chapter_read_service",
    "get_chapter_service",
]
