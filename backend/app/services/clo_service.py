"""Course Learning Outcomes (CLO) Service for YC 5.

Supports:
- Manual CRUD for course-level CLOs (`course_clos`).
- AI extraction of CLOs from uploaded Syllabus documents (via GeminiAdapter + PromptSanitizer).
- Chapter-to-CLO mapping (`chapter_clo_mappings`) so summaries and question generation
  for chapter X inject ONLY CLOs belonging to chapter X.
- Graceful fallback banner metadata when a course has no CLOs yet.
"""

from __future__ import annotations

import logging
import re
import time
import unicodedata
import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import Depends
from pydantic import BaseModel, ConfigDict, Field

from app.core.prompts import AI_JSON_FORMAT_INSTRUCTIONS, AI_OUTPUT_FORMAT_INSTRUCTIONS
from app.providers.gemini_adapter import (
    GeminiAdapter,
    GeminiAdapterError,
    get_gemini_adapter,
)
from app.providers.usage_logger import AIUsageLogger, get_ai_usage_logger
from app.repositories.chapter_repo import ChapterRepository, CourseChapter, get_chapter_repo
from app.repositories.chunk_repo import DocumentChunkRepository, get_chunk_repo
from app.repositories.clo_repo import CLORepository, CourseCLO, get_clo_repo
from app.repositories.course_repo import CourseRepository, get_course_repo
from app.repositories.document_repo import DocumentRepository, get_document_repo
from app.services.quota_service import AIQuotaService, get_quota_service
from app.services.sanitizer import PromptSanitizer, get_prompt_sanitizer

logger = logging.getLogger("edusense.services.clos")

MISSING_CLO_BANNER_MESSAGE = (
    "Môn học chưa có Chuẩn đầu ra (CLO). Hệ thống đang chạy ở chế độ tiêu chuẩn — "
    "hãy tải lên Đề cương (Syllabus) hoặc thêm CLO thủ công để tóm tắt và câu hỏi bám sát mục tiêu học phần."
)

_TOKEN_SPLIT_RE = re.compile(r"[^\w]+", re.UNICODE)


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class CLOServiceError(Exception):
    """Base exception for CLO domain errors."""


class CLOCourseNotFoundError(CLOServiceError):
    """Raised when the target course does not exist or is not owned by the user."""


class CLOChapterNotFoundError(CLOServiceError):
    """Raised when the target chapter does not exist or does not belong to the course."""


class CLONotFoundError(CLOServiceError):
    """Raised when the target CLO does not exist or is not owned by the user."""


class CLOConflictError(CLOServiceError):
    """Raised when a CLO code already exists in the same course."""


class CLOValidationError(CLOServiceError):
    """Raised when CLO input fields or mappings are invalid."""


class SyllabusDocumentNotFoundError(CLOServiceError):
    """Raised when no syllabus document is available for AI extraction."""


# ---------------------------------------------------------------------------
# DTOs & Structured LLM Schemas
# ---------------------------------------------------------------------------


class CLOBadgeDTO(BaseModel):
    """Compact CLO badge payload attached to summaries and questions."""

    id: uuid.UUID
    code: str
    description: str


class CourseCLODTO(BaseModel):
    """Domain DTO representing a Course Learning Outcome with mapped chapters."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    course_id: uuid.UUID
    code: str
    description: str
    source: str = "manual"
    chapter_ids: list[uuid.UUID] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_orm(
        cls,
        clo: CourseCLO,
        chapter_ids: list[uuid.UUID] | None = None,
    ) -> CourseCLODTO:
        return cls(
            id=clo.id,
            course_id=clo.course_id,
            code=clo.code,
            description=clo.description,
            source=clo.source,
            chapter_ids=list(chapter_ids or []),
            created_at=clo.created_at,
            updated_at=clo.updated_at,
        )


class CourseCLOListDTO(BaseModel):
    """List of course CLOs with fallback banner guidance when none are configured."""

    course_id: uuid.UUID
    items: list[CourseCLODTO] = Field(default_factory=list)
    total: int = 0
    has_clos: bool = False
    fallback_banner_message: str | None = None


class ExtractedCLOItem(BaseModel):
    code: str = Field(..., description="CLO identifier (e.g. CLO1, CLO2, G1)")
    description: str = Field(..., description="Clear learning outcome description")
    topics: list[str] = Field(
        default_factory=list,
        description="Key chapter titles or syllabus topics associated with this CLO",
    )


class ExtractedCLOBatch(BaseModel):
    clos: list[ExtractedCLOItem] = Field(default_factory=list)


class ChapterCLOMappingItem(BaseModel):
    chapter_index: int = Field(..., description="Chapter index (1, 2, 3...)")
    clo_codes: list[str] = Field(
        default_factory=list,
        description="Exact CLO codes from the provided list that semantically belong to this chapter",
    )


class ChapterCLOMappingBatch(BaseModel):
    mappings: list[ChapterCLOMappingItem] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def normalize_clo_code_key(code: str) -> str:
    """Normalize CLO code variants (e.g. 'CLO.1', 'CLO-1', '[CLO 1]') -> 'CLO1'."""
    return re.sub(r"[\s.\-]+", "", (code or "").strip().strip("[]")).upper()


def _normalize_tokens(text: str) -> set[str]:
    """Tokenize text into lowercase accent-folded keywords (>=3 chars) for matching."""
    folded = unicodedata.normalize("NFKD", text or "")
    stripped = "".join(ch for ch in folded if not unicodedata.combining(ch)).lower()
    return {tok for tok in _TOKEN_SPLIT_RE.split(stripped) if len(tok) >= 3}


NO_CLO_PROMPT_GUARD = (
    "Môn học / phạm vi này hiện KHÔNG có Chuẩn đầu ra (CLO) nào được cấu hình. "
    "Chạy ở chế độ tiêu chuẩn bám sát nội dung tài liệu — "
    "TUYỆT ĐỐI KHÔNG tự bịa, suy đoán hay gắn bất kỳ thẻ/nhãn mã chuẩn đầu ra nào vào nội dung đầu ra."
)

_CLO_TAG_BRACKET_RE = re.compile(
    r"(?P<pre>[ \t]*)\[(?P<body>\s*CLO[\s.\-]*(?:\d+|x)\s*(?:[,;/]\s*CLO[\s.\-]*(?:\d+|x)\s*)*)\](?P<post>[ \t]*)",
    re.IGNORECASE,
)


def format_chapter_clo_prompt_block(clos: list[CourseCLO]) -> str:
    """Build a strict prompt instruction block containing ONLY the provided chapter CLOs."""
    if not clos:
        return ""
    lines = [f"- [{clo.code}]: {clo.description}" for clo in clos]
    return (
        "CHUẨN ĐẦU RA (CLO) ÁNH XẠ RIÊNG CHO PHẠM VI NÀY (BẮT BUỘC BÁM SÁT):\n"
        + "\n".join(lines)
        + "\nYêu cầu gắn nhãn CLO: Với mỗi mục tóm tắt / câu hỏi, hãy gắn đúng mã CLO tương ứng "
        "(chỉ dùng đúng các mã trong danh sách CLO ở trên, tuyệt đối không bịa thêm mã ngoài danh sách)."
    )


def sanitize_summary_clo_tags(text: str, allowed_clos: list[CourseCLO] | None = None) -> str:
    """Remove hallucinated or unmapped [CLO...] tags from AI-generated summary text."""
    if not text:
        return text
    allowed_map: dict[str, str] = {}
    for clo in allowed_clos or []:
        norm = normalize_clo_code_key(clo.code)
        if norm:
            allowed_map[norm] = clo.code.strip()

    def _replace(match: re.Match[str]) -> str:
        pre = match.group("pre")
        post = match.group("post")
        body = match.group("body")
        if allowed_map:
            kept: list[str] = []
            for part in re.split(r"[,;/]", body):
                norm = normalize_clo_code_key(part)
                if norm in allowed_map and allowed_map[norm] not in kept:
                    kept.append(allowed_map[norm])
            if kept:
                return f"{pre}[{', '.join(kept)}]{post}"
        return " " if (pre and post) else ""

    return _CLO_TAG_BRACKET_RE.sub(_replace, text)


# ---------------------------------------------------------------------------
# Service Implementation
# ---------------------------------------------------------------------------


class CLOService:
    """Service managing course CLOs, syllabus extraction, and chapter CLO mappings."""

    def __init__(
        self,
        clo_repo: CLORepository,
        course_repo: CourseRepository,
        chapter_repo: ChapterRepository,
        document_repo: DocumentRepository | None = None,
        chunk_repo: DocumentChunkRepository | None = None,
        gemini_adapter: GeminiAdapter | None = None,
        usage_logger: AIUsageLogger | None = None,
        quota_service: AIQuotaService | None = None,
        sanitizer: PromptSanitizer | None = None,
    ) -> None:
        self.clo_repo = clo_repo
        self.course_repo = course_repo
        self.chapter_repo = chapter_repo
        self.document_repo = document_repo
        self.chunk_repo = chunk_repo
        self.gemini_adapter = gemini_adapter
        self.usage_logger = usage_logger
        self.quota_service = quota_service
        self.sanitizer = sanitizer

    async def _require_course(self, user_id: uuid.UUID, course_id: uuid.UUID) -> Any:
        course = await self.course_repo.get_by_id_and_user(course_id=course_id, user_id=user_id)
        if not course:
            raise CLOCourseNotFoundError(f"Course {course_id} not found or access denied.")
        return course

    async def _sync_course_syllabus_json(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
    ) -> None:
        """Keep legacy Course.syllabus_clos / has_syllabus / reference_mode synchronized."""
        clos = await self.clo_repo.list_by_course(course_id=course_id, user_id=user_id)
        payload = [
            {
                "id": str(c.id),
                "code": c.code,
                "description": c.description,
                "source": c.source,
            }
            for c in clos
        ]
        has_clos = len(payload) > 0
        await self.course_repo.update_syllabus_metadata(
            course_id=course_id,
            user_id=user_id,
            syllabus_clos=payload,
            has_syllabus=has_clos,
            reference_mode="syllabus" if has_clos else "content_driven",
        )

    async def _sync_chapter_clo_ids_column(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        chapter_ids: list[uuid.UUID] | None = None,
    ) -> None:
        """Keep course_chapters.clo_ids JSONB synchronized with chapter_clo_mappings."""
        chapters = await self.chapter_repo.list_by_course(course_id=course_id, user_id=user_id)
        if chapter_ids is not None:
            target_set = set(chapter_ids)
            chapters = [ch for ch in chapters if ch.id in target_set]
        if not chapters:
            return
        grouped = await self.clo_repo.list_clos_for_chapters(
            chapter_ids=[ch.id for ch in chapters],
            user_id=user_id,
        )
        for ch in chapters:
            mapped_ids = [str(c.id) for c in grouped.get(ch.id, [])]
            if list(getattr(ch, "clo_ids", None) or []) != mapped_ids:
                await self.chapter_repo.update(ch, clo_ids=mapped_ids)

    async def list_course_clos(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
    ) -> CourseCLOListDTO:
        """List all CLOs in a course with their mapped chapter IDs."""
        await self._require_course(user_id=user_id, course_id=course_id)
        clos = await self.clo_repo.list_by_course(course_id=course_id, user_id=user_id)
        ch_map = await self.clo_repo.list_chapter_ids_by_clo_for_course(
            course_id=course_id,
            user_id=user_id,
        )
        items = [
            CourseCLODTO.from_orm(clo, chapter_ids=ch_map.get(clo.id, []))
            for clo in clos
        ]
        has_clos = len(items) > 0
        return CourseCLOListDTO(
            course_id=course_id,
            items=items,
            total=len(items),
            has_clos=has_clos,
            fallback_banner_message=None if has_clos else MISSING_CLO_BANNER_MESSAGE,
        )

    async def create_clo(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        code: str,
        description: str,
        chapter_ids: list[uuid.UUID] | None = None,
        source: str = "manual",
    ) -> CourseCLODTO:
        """Manually add a new CLO to a course and optionally map it to chapters."""
        await self._require_course(user_id=user_id, course_id=course_id)
        clean_code = code.strip().upper()
        clean_desc = description.strip()
        if not clean_code:
            raise CLOValidationError("Mã CLO không được để trống (ví dụ: CLO1).")
        if not clean_desc:
            raise CLOValidationError("Mô tả chuẩn đầu ra (CLO) không được để trống.")
        if source not in ("manual", "syllabus_ai"):
            raise CLOValidationError("Nguồn CLO không hợp lệ.")

        existing = await self.clo_repo.get_by_course_and_code(
            course_id=course_id,
            user_id=user_id,
            code=clean_code,
        )
        if existing is not None:
            raise CLOConflictError(f"Mã chuẩn đầu ra '{clean_code}' đã tồn tại trong môn học này.")

        valid_chapter_ids: list[uuid.UUID] = []
        if chapter_ids:
            course_chapters = await self.chapter_repo.list_by_course(
                course_id=course_id, user_id=user_id
            )
            owned_ch_ids = {ch.id for ch in course_chapters}
            for ch_id in chapter_ids:
                if ch_id not in owned_ch_ids:
                    raise CLOChapterNotFoundError(
                        f"Chapter {ch_id} not found in course {course_id}."
                    )
                if ch_id not in valid_chapter_ids:
                    valid_chapter_ids.append(ch_id)

        clo = await self.clo_repo.create_clo(
            course_id=course_id,
            user_id=user_id,
            code=clean_code,
            description=clean_desc,
            source=source,
        )
        if valid_chapter_ids:
            await self.clo_repo.set_clo_chapters(clo.id, valid_chapter_ids)
            await self._sync_chapter_clo_ids_column(
                user_id=user_id,
                course_id=course_id,
                chapter_ids=valid_chapter_ids,
            )

        await self._sync_course_syllabus_json(user_id=user_id, course_id=course_id)
        return CourseCLODTO.from_orm(clo, chapter_ids=valid_chapter_ids)

    async def update_clo(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        clo_id: uuid.UUID,
        *,
        code: str | None = None,
        description: str | None = None,
        chapter_ids: list[uuid.UUID] | None = None,
    ) -> CourseCLODTO:
        """Update an existing CLO's code, description, or mapped chapters."""
        await self._require_course(user_id=user_id, course_id=course_id)
        clo = await self.clo_repo.get_by_id(
            clo_id=clo_id,
            course_id=course_id,
            user_id=user_id,
        )
        if not clo:
            raise CLONotFoundError(f"CLO {clo_id} not found in course {course_id}.")

        clean_code: str | None = None
        if code is not None:
            clean_code = code.strip().upper()
            if not clean_code:
                raise CLOValidationError("Mã CLO không được để trống.")
            if clean_code != clo.code:
                dup = await self.clo_repo.get_by_course_and_code(
                    course_id=course_id,
                    user_id=user_id,
                    code=clean_code,
                )
                if dup is not None and dup.id != clo.id:
                    raise CLOConflictError(
                        f"Mã chuẩn đầu ra '{clean_code}' đã tồn tại trong môn học này."
                    )

        clean_desc: str | None = None
        if description is not None:
            clean_desc = description.strip()
            if not clean_desc:
                raise CLOValidationError("Mô tả chuẩn đầu ra (CLO) không được để trống.")

        await self.clo_repo.update_clo(
            clo,
            code=clean_code,
            description=clean_desc,
        )

        if chapter_ids is not None:
            course_chapters = await self.chapter_repo.list_by_course(
                course_id=course_id, user_id=user_id
            )
            owned_ch_ids = {ch.id for ch in course_chapters}
            valid_ch_ids: list[uuid.UUID] = []
            for ch_id in chapter_ids:
                if ch_id not in owned_ch_ids:
                    raise CLOChapterNotFoundError(
                        f"Chapter {ch_id} not found in course {course_id}."
                    )
                if ch_id not in valid_ch_ids:
                    valid_ch_ids.append(ch_id)
            await self.clo_repo.set_clo_chapters(clo.id, valid_ch_ids)
            await self._sync_chapter_clo_ids_column(user_id=user_id, course_id=course_id)
            mapped_ch_ids = valid_ch_ids
        else:
            ch_map = await self.clo_repo.list_chapter_ids_by_clo_for_course(
                course_id=course_id, user_id=user_id
            )
            mapped_ch_ids = ch_map.get(clo.id, [])

        await self._sync_course_syllabus_json(user_id=user_id, course_id=course_id)
        return CourseCLODTO.from_orm(clo, chapter_ids=mapped_ch_ids)

    async def delete_clo(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        clo_id: uuid.UUID,
    ) -> None:
        """Delete a CLO from a course and cascade-clean chapter mappings."""
        await self._require_course(user_id=user_id, course_id=course_id)
        clo = await self.clo_repo.get_by_id(
            clo_id=clo_id,
            course_id=course_id,
            user_id=user_id,
        )
        if not clo:
            raise CLONotFoundError(f"CLO {clo_id} not found in course {course_id}.")

        await self.clo_repo.delete_clo(clo)
        await self._sync_chapter_clo_ids_column(user_id=user_id, course_id=course_id)
        await self._sync_course_syllabus_json(user_id=user_id, course_id=course_id)

    async def list_chapter_clos(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        chapter_id: uuid.UUID,
    ) -> list[CourseCLODTO]:
        """Return ONLY CLOs mapped to the specified chapter."""
        await self._require_course(user_id=user_id, course_id=course_id)
        chapter = await self.chapter_repo.get_by_course_and_id(
            course_id=course_id,
            chapter_id=chapter_id,
            user_id=user_id,
        )
        if not chapter:
            raise CLOChapterNotFoundError(
                f"Chapter {chapter_id} not found in course {course_id}."
            )
        clos = await self.clo_repo.list_clos_for_chapter(
            chapter_id=chapter.id,
            user_id=user_id,
        )
        return [CourseCLODTO.from_orm(c, chapter_ids=[chapter.id]) for c in clos]

    async def set_chapter_clos(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        chapter_id: uuid.UUID,
        clo_ids: list[uuid.UUID],
    ) -> list[CourseCLODTO]:
        """Replace CLO mappings for a specific chapter (enforcing course & tenant ownership)."""
        await self._require_course(user_id=user_id, course_id=course_id)
        chapter = await self.chapter_repo.get_by_course_and_id(
            course_id=course_id,
            chapter_id=chapter_id,
            user_id=user_id,
        )
        if not chapter:
            raise CLOChapterNotFoundError(
                f"Chapter {chapter_id} not found in course {course_id}."
            )

        course_clos = await self.clo_repo.list_by_course(course_id=course_id, user_id=user_id)
        clo_by_id = {c.id: c for c in course_clos}
        valid_ids: list[uuid.UUID] = []
        for cid in clo_ids:
            if cid not in clo_by_id:
                raise CLONotFoundError(f"CLO {cid} not found in course {course_id}.")
            if cid not in valid_ids:
                valid_ids.append(cid)

        await self.clo_repo.set_chapter_clos(chapter_id=chapter.id, clo_ids=valid_ids)
        await self.chapter_repo.update(chapter, clo_ids=[str(cid) for cid in valid_ids])

        return [
            CourseCLODTO.from_orm(clo_by_id[cid], chapter_ids=[chapter.id])
            for cid in valid_ids
        ]

    async def extract_clos_from_syllabus(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        document_id: uuid.UUID | None = None,
        plan_code: str = "free",
    ) -> CourseCLOListDTO:
        """Extract CLOs via AI from an uploaded Syllabus document, persist to course_clos,
        and auto-map them to existing chapters in chapter_clo_mappings.
        """
        course = await self._require_course(user_id=user_id, course_id=course_id)
        if self.document_repo is None or self.chunk_repo is None:
            raise CLOServiceError("Document and chunk repositories are required for syllabus extraction.")

        target_doc: Any = None
        if document_id is not None:
            target_doc = await self.document_repo.get_by_id_and_user(
                document_id=document_id,
                user_id=user_id,
            )
            if target_doc is None or target_doc.course_id != course_id:
                raise SyllabusDocumentNotFoundError(
                    f"Syllabus document {document_id} not found in course {course_id}."
                )
        else:
            docs, _ = await self.document_repo.list_documents(
                user_id=user_id,
                course_id=course_id,
                status="embedded",
                limit=100,
            )
            syllabus_docs = [
                d for d in docs if (getattr(d, "document_role", None) or "") == "syllabus"
            ]
            if not syllabus_docs:
                raise SyllabusDocumentNotFoundError(
                    "Môn học chưa có tài liệu Đề cương (Syllabus) ở trạng thái sẵn sàng để trích xuất CLO."
                )
            target_doc = syllabus_docs[0]

        chunks = await self.chunk_repo.get_text_chunks_by_document(target_doc.id)
        chunk_texts = [c.content.strip() for c in chunks[:30] if c.content and c.content.strip()]
        if not chunk_texts:
            raise SyllabusDocumentNotFoundError(
                "Tài liệu Đề cương không có nội dung văn bản để trích xuất CLO."
            )

        extracted_items: list[dict[str, Any]] = []
        if self.gemini_adapter is not None and self.sanitizer is not None:
            system_base = (
                f"Bạn là chuyên gia phân tích chương trình đào tạo đại học của hệ thống EduSense. "
                f"Hãy trích xuất danh sách Chuẩn đầu ra học phần (CLOs) từ đề cương môn '{course.name}'.\n"
                f"Yêu cầu:\n"
                f"- 'code': Mã chuẩn đầu ra chuẩn hóa (CLO1, CLO2, CLO3...).\n"
                f"- 'description': Nội dung chuẩn đầu ra đầy đủ, rõ ràng.\n"
                f"- 'topics': Danh sách các chương/chủ đề liên quan trong đề cương.\n\n"
                f"{AI_OUTPUT_FORMAT_INSTRUCTIONS}\n\n"
                f"{AI_JSON_FORMAT_INSTRUCTIONS}"
            )
            isolated = self.sanitizer.build_isolated_prompt(
                system_base=system_base,
                user_query="Trích xuất danh sách chuẩn đầu ra (CLOs) và chủ đề tương ứng từ đề cương.",
                retrieved_contexts=chunk_texts,
            )
            start_time = time.monotonic()
            try:
                if self.quota_service is not None:
                    async with self.quota_service.reserve(
                        user_id=user_id,
                        plan_code=plan_code,
                        feature="clo_extract",
                    ):
                        batch: ExtractedCLOBatch = await self.gemini_adapter.agenerate_structured(
                            prompt=isolated.user_content,
                            response_schema=ExtractedCLOBatch,
                            system_instruction=isolated.system_instruction,
                        )
                else:
                    batch = await self.gemini_adapter.agenerate_structured(
                        prompt=isolated.user_content,
                        response_schema=ExtractedCLOBatch,
                        system_instruction=isolated.system_instruction,
                    )
                extracted_items = [item.model_dump() for item in (batch.clos or [])]
                if self.usage_logger is not None:
                    await self.usage_logger.log_ai_call(
                        user_id=user_id,
                        feature="clo_extract",
                        model_name=getattr(self.gemini_adapter, "model", "gemini-structured") or "gemini-structured",
                        prompt_tokens=0,
                        completion_tokens=0,
                        total_tokens=0,
                        latency_ms=int((time.monotonic() - start_time) * 1000),
                        request_status="success",
                    )
            except (GeminiAdapterError, Exception) as exc:
                logger.warning(
                    "AI syllabus CLO extraction failed for course %s, falling back to regex: %s",
                    course_id,
                    exc,
                )

        if not extracted_items:
            extracted_items = self._fallback_extract_clos(chunk_texts)

        topics_by_code: dict[str, list[str]] = {}
        persisted_clos: list[CourseCLO] = []
        for idx, item in enumerate(extracted_items, start=1):
            raw_code = str(item.get("code") or f"CLO{idx}").strip().upper()
            raw_desc = str(item.get("description") or "").strip()
            if not raw_desc:
                continue
            clo = await self.clo_repo.upsert_clo(
                course_id=course_id,
                user_id=user_id,
                code=raw_code,
                description=raw_desc,
                source="syllabus_ai",
            )
            persisted_clos.append(clo)
            topics_by_code[clo.code] = [str(t) for t in (item.get("topics") or []) if str(t).strip()]

        chapters = await self.chapter_repo.list_by_course(course_id=course_id, user_id=user_id)
        if persisted_clos and chapters:
            await self.auto_map_clos_to_chapters(
                user_id=user_id,
                course_id=course_id,
                clos=persisted_clos,
                chapters=chapters,
                topics_by_code=topics_by_code,
            )

        await self._sync_course_syllabus_json(user_id=user_id, course_id=course_id)
        return await self.list_course_clos(user_id=user_id, course_id=course_id)

    async def persist_extracted_clos_and_map(
        self,
        *,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        clos_payload: list[dict[str, Any]],
    ) -> list[CourseCLO]:
        """Persist syllabus-extracted CLO dicts into course_clos and auto-map to chapters."""
        topics_by_code: dict[str, list[str]] = {}
        persisted: list[CourseCLO] = []
        for idx, item in enumerate(clos_payload, start=1):
            raw_code = str(item.get("code") or f"CLO{idx}").strip().upper()
            raw_desc = str(item.get("description") or "").strip()
            if not raw_desc:
                continue
            clo = await self.clo_repo.upsert_clo(
                course_id=course_id,
                user_id=user_id,
                code=raw_code,
                description=raw_desc,
                source="syllabus_ai",
            )
            persisted.append(clo)
            topics_by_code[clo.code] = [str(t) for t in (item.get("topics") or []) if str(t).strip()]

        chapters = await self.chapter_repo.list_by_course(course_id=course_id, user_id=user_id)
        if persisted and chapters:
            await self.auto_map_clos_to_chapters(
                user_id=user_id,
                course_id=course_id,
                clos=persisted,
                chapters=chapters,
                topics_by_code=topics_by_code,
            )
        return persisted

    async def _build_chapter_semantic_snippet(
        self,
        *,
        user_id: uuid.UUID,
        chapter: CourseChapter,
        read_chunks: bool = True,
    ) -> str:
        """Assemble concise chapter text (title, summary, topics + optional opening chunks)."""
        parts: list[str] = [f"Chương {chapter.chapter_index}: {chapter.title}"]
        if (chapter.short_description or "").strip():
            parts.append(chapter.short_description.strip()[:400])
        if chapter.key_topics:
            topics_str = ", ".join(str(t).strip() for t in chapter.key_topics if str(t).strip())
            if topics_str:
                parts.append(f"Chủ đề: {topics_str[:300]}")
        if (chapter.detailed_summary or "").strip():
            parts.append(chapter.detailed_summary.strip()[:500])

        if read_chunks and self.chunk_repo is not None:
            ch_chunks: list[Any] = []
            if hasattr(self.chunk_repo, "get_text_chunks_by_chapter"):
                res = await self.chunk_repo.get_text_chunks_by_chapter(
                    user_id=user_id,
                    chapter_id=chapter.id,
                )
                if isinstance(res, list):
                    ch_chunks = res
            if not ch_chunks and chapter.source_document_id is not None:
                doc_chunks = await self.chunk_repo.get_text_chunks_by_document(
                    chapter.source_document_id
                )
                if isinstance(doc_chunks, list):
                    lo = chapter.start_chunk_index
                    hi = chapter.end_chunk_index
                    if lo is not None or hi is not None:
                        lo_idx = lo if lo is not None else 0
                        hi_idx = hi if hi is not None else len(doc_chunks)
                        ch_chunks = [
                            c
                            for c in doc_chunks
                            if lo_idx <= getattr(c, "chunk_index", 0) <= hi_idx
                        ]
                    else:
                        ch_chunks = doc_chunks
            chunk_preview = " ".join(
                (getattr(c, "content", None) or "").strip()[:300]
                for c in ch_chunks[:4]
                if (getattr(c, "content", None) or "").strip()
            )
            if chunk_preview:
                parts.append(f"Trích nội dung bài giảng: {chunk_preview[:900]}")

        return "\n".join(parts)

    async def auto_map_clos_to_chapters(
        self,
        *,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        clos: list[CourseCLO],
        chapters: list[CourseChapter],
        topics_by_code: dict[str, list[str]] | None = None,
        read_chunks: bool = True,
    ) -> dict[uuid.UUID, list[uuid.UUID]]:
        """Auto-map CLOs to chapters via cross-lingual semantic AI matching + chunk/keyword fallback.

        Always preserves chapters that already have explicit mappings.
        """
        if not clos or not chapters:
            return {}

        topics_lookup = topics_by_code or {}
        existing_map = await self.clo_repo.list_clos_for_chapters(
            chapter_ids=[ch.id for ch in chapters],
            user_id=user_id,
        )

        result_map: dict[uuid.UUID, list[uuid.UUID]] = {}
        unmapped_chapters: list[CourseChapter] = []
        for ch in chapters:
            if existing_map.get(ch.id):
                result_map[ch.id] = [c.id for c in existing_map[ch.id]]
            else:
                unmapped_chapters.append(ch)

        if not unmapped_chapters:
            return result_map

        snippets_by_ch_id: dict[uuid.UUID, str] = {}
        for ch in unmapped_chapters:
            snippets_by_ch_id[ch.id] = await self._build_chapter_semantic_snippet(
                user_id=user_id,
                chapter=ch,
                read_chunks=read_chunks,
            )

        clo_by_norm_key: dict[str, CourseCLO] = {
            normalize_clo_code_key(clo.code): clo for clo in clos
        }
        ai_mapped_by_index: dict[int, list[uuid.UUID]] = {}

        # Tier 1: Cross-lingual AI semantic mapping (handles EN CLOs <-> VI chapter titles & bare filenames)
        if self.gemini_adapter is not None and self.sanitizer is not None:
            clo_lines = "\n".join(f"- {clo.code}: {clo.description}" for clo in clos)
            chapter_contexts = [snippets_by_ch_id[ch.id] for ch in unmapped_chapters]
            system_base = (
                "Bạn là chuyên gia ánh xạ Chuẩn đầu ra (CLO) của hệ thống EduSense.\n"
                "Nhiệm vụ: Đọc hiểu NGỮ NGHĨA (hỗ trợ đa ngôn ngữ Anh ↔ Việt) giữa danh sách CLO và "
                "nội dung từng chương để gán ĐÚNG các CLO thuộc phạm vi của từng chương.\n"
                "Quy tắc nghiêm ngặt:\n"
                "- Chỉ gán các mã CLO thực sự liên quan trực tiếp đến nội dung chương đó (tối đa 3 CLO/chương).\n"
                "- TUYỆT ĐỐI KHÔNG gán bừa toàn bộ CLO vào mọi chương; nếu chương thực sự không liên quan CLO nào, trả về danh sách rỗng [].\n"
                "- Chỉ sử dụng đúng mã CLO trong danh sách cung cấp.\n\n"
                f"DANH SÁCH CLO CỦA MÔN HỌC:\n{clo_lines}\n\n"
                f"{AI_JSON_FORMAT_INSTRUCTIONS}"
            )
            isolated = self.sanitizer.build_isolated_prompt(
                system_base=system_base,
                user_query="Hãy ánh xạ đúng các mã CLO phù hợp cho từng chương dựa trên ngữ nghĩa nội dung.",
                retrieved_contexts=chapter_contexts,
            )
            try:
                batch_res = await self.gemini_adapter.agenerate_structured(
                    prompt=isolated.user_content,
                    response_schema=ChapterCLOMappingBatch,
                    system_instruction=isolated.system_instruction,
                )
                mappings = getattr(batch_res, "mappings", None)
                if isinstance(mappings, list):
                    for item in mappings:
                        ch_idx = getattr(item, "chapter_index", None)
                        raw_codes = getattr(item, "clo_codes", None) or []
                        if not isinstance(ch_idx, int):
                            continue
                        matched: list[uuid.UUID] = []
                        for code in raw_codes:
                            norm = normalize_clo_code_key(str(code))
                            clo_obj = clo_by_norm_key.get(norm)
                            if clo_obj is not None and clo_obj.id not in matched:
                                matched.append(clo_obj.id)
                        if matched:
                            ai_mapped_by_index[ch_idx] = matched[:3]
            except (GeminiAdapterError, Exception) as exc:
                logger.warning(
                    "Semantic AI chapter-CLO auto-mapping failed for course %s, falling back to token overlap: %s",
                    course_id,
                    exc,
                )

        # Tier 2: Enriched token/chunk overlap fallback for any remaining unmapped chapter
        clo_tokens: dict[uuid.UUID, set[str]] = {}
        for clo in clos:
            extra_topics = " ".join(topics_lookup.get(clo.code, []))
            clo_tokens[clo.id] = _normalize_tokens(f"{clo.code} {clo.description} {extra_topics}")

        for ch in unmapped_chapters:
            matched_ids = ai_mapped_by_index.get(ch.chapter_index, [])
            if not matched_ids:
                ch_tokens = _normalize_tokens(snippets_by_ch_id[ch.id])
                scored: list[tuple[int, CourseCLO]] = []
                for clo in clos:
                    overlap = len(ch_tokens & clo_tokens[clo.id])
                    if overlap >= 2:
                        scored.append((overlap, clo))
                if not scored:
                    # Secondary match on distinctive domain terms (>=4 chars) when overlap == 1
                    long_ch_tokens = {t for t in ch_tokens if len(t) >= 4}
                    for clo in clos:
                        long_clo_tokens = {t for t in clo_tokens[clo.id] if len(t) >= 4}
                        overlap = len(long_ch_tokens & long_clo_tokens)
                        if overlap >= 1:
                            scored.append((overlap, clo))
                scored.sort(key=lambda item: (-item[0], item[1].code))
                matched_ids = [clo.id for _, clo in scored[:3]]

            if matched_ids:
                await self.clo_repo.set_chapter_clos(chapter_id=ch.id, clo_ids=matched_ids)
                await self.chapter_repo.update(ch, clo_ids=[str(cid) for cid in matched_ids])
                result_map[ch.id] = matched_ids

        return result_map

    @staticmethod
    def _fallback_extract_clos(chunk_texts: list[str]) -> list[dict[str, Any]]:
        """Deterministic regex fallback for syllabus CLO extraction when AI is unavailable."""
        clos: list[dict[str, Any]] = []
        clo_re = re.compile(r"^\s*(CLO\s*\d+|G\d+|\d+\.)\s*[:.\-]?\s*(.+)$", re.IGNORECASE)
        seen_codes: set[str] = set()
        for block in chunk_texts:
            for line in block.splitlines():
                match = clo_re.match(line.strip())
                if not match:
                    continue
                desc = match.group(2).strip()
                if len(desc) <= 10:
                    continue
                raw_code = re.sub(r"\s+", "", match.group(1)).upper().rstrip(".")
                code = raw_code if raw_code.startswith(("CLO", "G")) else f"CLO{len(clos) + 1}"
                if code in seen_codes:
                    code = f"CLO{len(clos) + 1}"
                seen_codes.add(code)
                clos.append({"code": code, "description": desc[:400], "topics": []})
                if len(clos) >= 12:
                    return clos
        return clos


async def get_clo_service(
    clo_repo: Annotated[CLORepository, Depends(get_clo_repo)],
    course_repo: Annotated[CourseRepository, Depends(get_course_repo)],
    chapter_repo: Annotated[ChapterRepository, Depends(get_chapter_repo)],
    document_repo: Annotated[DocumentRepository, Depends(get_document_repo)],
    chunk_repo: Annotated[DocumentChunkRepository, Depends(get_chunk_repo)],
    gemini_adapter: Annotated[GeminiAdapter, Depends(get_gemini_adapter)],
    usage_logger: Annotated[AIUsageLogger, Depends(get_ai_usage_logger)],
    quota_service: Annotated[AIQuotaService, Depends(get_quota_service)],
    sanitizer: Annotated[PromptSanitizer, Depends(get_prompt_sanitizer)],
) -> CLOService:
    """FastAPI dependency provider for CLOService."""
    return CLOService(
        clo_repo=clo_repo,
        course_repo=course_repo,
        chapter_repo=chapter_repo,
        document_repo=document_repo,
        chunk_repo=chunk_repo,
        gemini_adapter=gemini_adapter,
        usage_logger=usage_logger,
        quota_service=quota_service,
        sanitizer=sanitizer,
    )


__all__ = [
    "MISSING_CLO_BANNER_MESSAGE",
    "NO_CLO_PROMPT_GUARD",
    "CLOBadgeDTO",
    "CLOChapterNotFoundError",
    "CLOConflictError",
    "CLOCourseNotFoundError",
    "CLONotFoundError",
    "CLOService",
    "CLOServiceError",
    "CLOValidationError",
    "ChapterCLOMappingBatch",
    "ChapterCLOMappingItem",
    "CourseCLODTO",
    "CourseCLOListDTO",
    "SyllabusDocumentNotFoundError",
    "format_chapter_clo_prompt_block",
    "get_clo_service",
    "normalize_clo_code_key",
    "sanitize_summary_clo_tags",
]
