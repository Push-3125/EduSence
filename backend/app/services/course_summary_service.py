"""Course Summary Service for course-level synthesis and chapter extraction (NotebookLM style)."""

from __future__ import annotations

import logging
import time
import uuid
from typing import Annotated

from fastapi import Depends
from pydantic import BaseModel, Field

from app.providers.gemini_adapter import (
    GeminiAdapter,
    GeminiAdapterError,
    get_gemini_adapter,
)
from app.providers.usage_logger import AIUsageLogger, get_ai_usage_logger
from app.repositories.chunk_repo import DocumentChunkRepository, get_chunk_repo
from app.repositories.course_repo import CourseRepository, get_course_repo
from app.repositories.course_summary_repo import (
    CourseSummaryDTO,
    CourseSummaryRepository,
    get_course_summary_repo,
)
from app.repositories.document_repo import DocumentRepository, get_document_repo
from app.services.quota_service import (
    AIQuotaService,
    QuotaError,
    get_quota_service,
)
from app.core.prompts import AI_JSON_FORMAT_INSTRUCTIONS, AI_OUTPUT_FORMAT_INSTRUCTIONS
from app.services.sanitizer import PromptSanitizer, get_prompt_sanitizer

logger = logging.getLogger(__name__)


class CourseSummaryError(Exception):
    """Base exception for course summary domain errors."""


class CourseNotFoundError(CourseSummaryError):
    """Raised when course does not exist or access is denied."""


class NoEmbeddedDocumentsError(CourseSummaryError):
    """Raised when course has no documents processed and ready for synthesis."""


# ---------------------------------------------------------------------------
# Structured LLM Schemas
# ---------------------------------------------------------------------------


class ChapterItem(BaseModel):
    chapter_index: int = Field(..., description="Index of chapter (1, 2, 3...)")
    title: str = Field(..., description="Title of the chapter (e.g. Chương 1: Giới thiệu...)")
    description: str = Field(..., description="Detailed description of topics in this chapter")
    key_topics: list[str] = Field(default_factory=list, description="Subtopics/themes covered")


class ConceptItem(BaseModel):
    concept: str = Field(..., description="Core concept or terminology")
    definition: str = Field(..., description="Pedagogical definition and significance")
    chapter_index: int = Field(1, description="Associated chapter index")


class GeneratedCourseSummary(BaseModel):
    overview: str = Field(..., description="Comprehensive overview of the course, goals, and core outcomes")
    chapters: list[ChapterItem] = Field(default_factory=list, description="Extracted chapters of the course")
    key_concepts: list[ConceptItem] = Field(default_factory=list, description="Essential concepts")


# ---------------------------------------------------------------------------
# Service Implementation
# ---------------------------------------------------------------------------


class CourseSummaryService:
    """Service orchestrating course-level knowledge synthesis (NotebookLM style)."""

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
    ) -> None:
        self.course_repo = course_repo
        self.document_repo = document_repo
        self.chunk_repo = chunk_repo
        self.summary_repo = summary_repo
        self.gemini_adapter = gemini_adapter
        self.usage_logger = usage_logger
        self.quota_service = quota_service
        self.sanitizer = sanitizer

    async def get_summary(
        self, user_id: uuid.UUID, course_id: uuid.UUID
    ) -> CourseSummaryDTO | None:
        """Fetch existing course summary strictly scoped to user and course."""
        summary = await self.summary_repo.get_by_course_id(course_id=course_id, user_id=user_id)
        if not summary:
            return None
        return CourseSummaryDTO.from_orm(summary)

    async def generate_or_update_summary(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        plan_code: str = "free",
        force_refresh: bool = False,
    ) -> CourseSummaryDTO:
        """Generate course summary once, or update when force_refresh is True."""
        # 1. Enforce course ownership (Invariant 6)
        course = await self.course_repo.get_by_id(course_id=course_id, user_id=user_id)
        if not course:
            raise CourseNotFoundError(f"Course {course_id} not found or access denied.")

        # 2. Check if summary already exists ("Tóm tắt 1 lần duy nhất")
        existing = await self.summary_repo.get_by_course_id(course_id=course_id, user_id=user_id)
        if existing and not force_refresh:
            return CourseSummaryDTO.from_orm(existing)

        # 3. Retrieve all embedded documents for this course
        docs, _ = await self.document_repo.list_documents(
            user_id=user_id,
            course_id=course_id,
            status="embedded",
            limit=100,
        )
        if not docs:
            raise NoEmbeddedDocumentsError(
                "Môn học chưa có tài liệu nào đã được phân tích (trạng thái 'embedded'). "
                "Vui lòng tải tài liệu lên trước khi tóm tắt."
            )

        source_doc_ids = [d.id for d in docs]

        # 4. Collect text chunks across all course documents
        all_chunks: list[str] = []
        for doc in docs:
            chunks = await self.chunk_repo.get_text_chunks_by_document(doc.id)
            for c in chunks:
                if c.content and c.content.strip():
                    all_chunks.append(f"[Tài liệu: {doc.title}] {c.content.strip()}")

        if not all_chunks:
            raise NoEmbeddedDocumentsError("Không tìm thấy nội dung văn bản trong các tài liệu của môn học.")

        # Limit total context to keep prompt compact and fast (top 50 representative chunks)
        sampled_chunks = all_chunks[:50]

        # 5. Build isolated prompt
        system_base = (
            f"Bạn là chuyên gia sư phạm và cố vấn học tập cao cấp của hệ thống EduSense. "
            f"Nhiệm vụ của bạn là tổng hợp toàn bộ các tài liệu học tập của môn học '{course.name}' thành một bản tổng quan toàn diện, "
            f"bóc tách cây chương mục học tập (Chapters) theo thứ tự logic sư phạm và liệt kê các khái niệm cốt lõi (Key Concepts). "
            f"Yêu cầu:\n"
            f"1. 'overview': Bản tóm tắt tổng quan súc tích nhưng đầy đủ về mục tiêu môn học, khối lượng kiến thức và các chủ đề trọng tâm.\n"
            f"2. 'chapters': Danh sách các chương học được bóc tách từ tài liệu (phải có chapter_index từ 1, title, description, key_topics).\n"
            f"3. 'key_concepts': Các thuật ngữ/khái niệm quan trọng nhất, định nghĩa rõ ràng kèm chapter_index tương ứng.\n"
            f"4. Viết bằng TIẾNG VIỆT chuẩn học thuật, dễ hiểu.\n\n"
            f"{AI_OUTPUT_FORMAT_INSTRUCTIONS}\n\n"
            f"{AI_JSON_FORMAT_INSTRUCTIONS}"
        )
        user_query = f"Hãy tổng hợp môn học '{course.name}' và bóc tách các chương học dựa trên các tài liệu được cung cấp."

        isolated_prompt = self.sanitizer.build_isolated_prompt(
            system_base=system_base,
            user_query=user_query,
            retrieved_contexts=sampled_chunks,
        )

        # 6. Atomic quota reservation & call Gemini
        start_time = time.monotonic()
        async with self.quota_service.reserve(user_id=user_id, plan_code=plan_code):
            try:
                generated: GeneratedCourseSummary = await self.gemini_adapter.agenerate_structured(
                    prompt=isolated_prompt.user_content,
                    response_schema=GeneratedCourseSummary,
                    system_instruction=isolated_prompt.system_instruction,
                )
            except (QuotaError, GeminiAdapterError):
                raise
            except Exception as exc:
                logger.error("Course summary generation failed via Gemini: %s", exc)
                raise CourseSummaryError(f"Không thể tạo tóm tắt môn học qua AI: {exc}") from exc

        latency_ms = int((time.monotonic() - start_time) * 1000)

        # 7. Normalize chapters & key_concepts into JSONB structures
        chapters_data = [c.model_dump() for c in (generated.chapters or [])]
        concepts_data = [k.model_dump() for k in (generated.key_concepts or [])]

        # Fallback if AI returned empty chapters
        if not chapters_data:
            chapters_data = [
                {
                    "chapter_index": 1,
                    "title": f"Chương 1: Kiến thức trọng tâm môn {course.name}",
                    "description": "Các nội dung cơ bản và ứng dụng thực tiễn của môn học.",
                    "key_topics": ["Khái niệm chung", "Ứng dụng"],
                }
            ]

        adapter_model = getattr(self.gemini_adapter, "model", None)
        resolved_model = (
            adapter_model
            if isinstance(adapter_model, str) and adapter_model.strip()
            else "gemini-structured"
        )

        # 8. Upsert in DB
        summary = await self.summary_repo.upsert_summary(
            course_id=course_id,
            user_id=user_id,
            overview=generated.overview or f"Tổng quan kiến thức môn học {course.name}",
            chapters=chapters_data,
            key_concepts=concepts_data,
            source_document_ids=source_doc_ids,
            model_name=resolved_model,
            status="completed",
        )

        # 9. Log AI telemetry
        await self.usage_logger.log_ai_call(
            user_id=user_id,
            feature="course_summary",
            model_name=resolved_model,
            prompt_tokens=0,
            completion_tokens=0,
            total_tokens=0,
            latency_ms=latency_ms,
            request_status="success",
        )

        return CourseSummaryDTO.from_orm(summary)


def get_course_summary_service(
    course_repo: Annotated[CourseRepository, Depends(get_course_repo)],
    document_repo: Annotated[DocumentRepository, Depends(get_document_repo)],
    chunk_repo: Annotated[DocumentChunkRepository, Depends(get_chunk_repo)],
    summary_repo: Annotated[CourseSummaryRepository, Depends(get_course_summary_repo)],
    gemini_adapter: Annotated[GeminiAdapter, Depends(get_gemini_adapter)],
    usage_logger: Annotated[AIUsageLogger, Depends(get_ai_usage_logger)],
    quota_service: Annotated[AIQuotaService, Depends(get_quota_service)],
    sanitizer: Annotated[PromptSanitizer, Depends(get_prompt_sanitizer)],
) -> CourseSummaryService:
    """FastAPI dependency provider for CourseSummaryService."""
    return CourseSummaryService(
        course_repo=course_repo,
        document_repo=document_repo,
        chunk_repo=chunk_repo,
        summary_repo=summary_repo,
        gemini_adapter=gemini_adapter,
        usage_logger=usage_logger,
        quota_service=quota_service,
        sanitizer=sanitizer,
    )


__all__ = [
    "ChapterItem",
    "ConceptItem",
    "CourseNotFoundError",
    "CourseSummaryError",
    "CourseSummaryService",
    "GeneratedCourseSummary",
    "NoEmbeddedDocumentsError",
    "get_course_summary_service",
]
