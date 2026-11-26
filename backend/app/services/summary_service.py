"""Progress-Based Summarization Service (US 2.14 / US 2.15 — Progress Summary Upgrade).

Adheres strictly to EduSense Invariants:
- Invariant 2: Service coordinates domain logic between repositories and providers.
- Invariant 4: Calls Gemini only through GeminiAdapter.
- Invariant 6: Strict tenant isolation (retrieval and summaries strictly scoped by user_id).
- Invariant 7: Atomic quota reservation and fail-closed manager before LLM calls.
- Invariant 8 & 9: Long AI tasks track status in PostgreSQL background_jobs table.
- Invariant 13: Untrusted context isolated within boundary fences via PromptSanitizer.

Progress-Based Rules:
- Full-document one-shot summarization and length/style toggles ('brief', 'general') are discontinued.
- Output format is strictly fixed to Detailed + Exam/Test Revision Focus.
- Exactly 3 scope modes:
  1. 'chapter_current' (default): reads ONLY chunks belonging to the selected chapter.
  2. 'chapter_cluster': synthesizes >= 2 existing chapter summaries (prioritizing is_edited=True), 0 raw PDF reads.
  3. 'document_outline': reads ONLY TOC / headings / opening paragraphs.
- Single active summary per chapter/scope_key; regenerating an edited summary requires overwrite_edited=True (409 otherwise).
"""

from __future__ import annotations

import hashlib
import inspect
import logging
import re
import time
import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import Depends
from pydantic import BaseModel, ConfigDict, Field

from app.core.prompts import AI_OUTPUT_FORMAT_INSTRUCTIONS
from app.providers.embedding_adapter import get_embedding_adapter
from app.providers.gemini_adapter import GeminiAdapter, get_gemini_adapter
from app.providers.usage_logger import AIUsageLogger, get_ai_usage_logger
from app.repositories.chapter_repo import ChapterRepository, CourseChapter
from app.repositories.chunk_repo import DocumentChunkRepository, get_chunk_repo
from app.repositories.course_repo import CourseRepository
from app.repositories.document_repo import DocumentRepository, get_document_repo
from app.repositories.job_repo import BackgroundJob, JobRepository, get_job_repo
from app.repositories.summary_repo import (
    DocumentSummary,
    SummaryRepository,
    get_summary_repo,
)
from app.services.confidence_service import (
    ConfidenceEvaluation,
    ConfidenceLevel,
    ConfidenceService,
    classify_confidence_level,
    get_confidence_service,
)
from app.services.quota_service import (
    AIQuotaService,
    QuotaExceededError,
    QuotaServiceUnavailableError,
    get_quota_service,
)
from app.services.sanitizer import PromptSanitizer, get_prompt_sanitizer

logger = logging.getLogger("edusense.services.summaries")

__all__ = [
    "DEFAULT_SCOPE_MODE",
    "EXAM_FOCUSED_CLUSTER_INSTRUCTIONS",
    "EXAM_FOCUSED_OUTLINE_INSTRUCTIONS",
    "EXAM_FOCUSED_SUMMARY_INSTRUCTIONS",
    "MAX_OUTLINE_CONTEXT_CHARS",
    "MAX_SUMMARY_CONTENT_CHARS",
    "VALID_SCOPE_MODES",
    "VALID_SUMMARY_TYPES",
    "DocumentNotFoundError",
    "EditedSummaryOverwriteConfirmationError",
    "EmptyDocumentError",
    "InvalidSummaryContentError",
    "InvalidSummaryScopeError",
    "InvalidSummaryTypeError",
    "JobDTO",
    "JobNotFoundError",
    "QuotaExceededError",
    "QuotaServiceUnavailableError",
    "SummaryDTO",
    "SummaryNotFoundError",
    "SummaryService",
    "SummaryServiceError",
    "build_cluster_scope_key",
    "extract_outline_context_chunks",
    "get_summary_service",
    "normalize_summary_markdown",
    "split_standalone_document_sections",
]

MAX_SUMMARY_CONTENT_CHARS: int = 100_000
MAX_OUTLINE_CONTEXT_CHARS: int = 10_000
DEFAULT_SCOPE_MODE: str = "chapter_current"
VALID_SCOPE_MODES: set[str] = {"chapter_current", "chapter_cluster", "document_outline"}
# Legacy depth options ('brief', 'general') are intentionally disallowed; only 'detailed' remains valid internally.
VALID_SUMMARY_TYPES: set[str] = {"detailed"}

_HEADING_LINE_RE = re.compile(
    r"^\s*(?:#{1,4}\s+.+|(?:chương|chapter|phần|part|bài|mục|module|unit)\s+(?:\d+|[ivxlcdm]+)\b.*|\d+(?:\.\d+){0,2}[.)]\s+\S.+)$",
    re.IGNORECASE,
)

EXAM_FOCUSED_SUMMARY_INSTRUCTIONS: str = (
    "Bạn là chuyên gia sư phạm đại học của hệ thống EduSense. "
    "Định dạng đầu ra BẮT BUỘC cố định ở chế độ **Chi tiết + Trọng tâm ôn tập (Thi, Kiểm tra)** bằng tiếng Việt chuẩn học thuật:\n"
    "1. `## 1. Mục tiêu & Khung kiến thức cốt lõi`: Tóm lược mạch logic và phạm vi kiến thức trọng tâm của phần đang học.\n"
    "2. `## 2. Phân tích kiến thức chi tiết`: Trình bày đầy đủ, sâu sắc các định nghĩa chính xác, nguyên lý/cơ chế hoạt động, công thức/thuật toán và ví dụ minh họa chuẩn từ tài liệu.\n"
    "3. `## 3. Trọng tâm ôn tập Thi & Kiểm tra`: Liệt kê các đơn vị kiến thức hay ra thi nhất, dạng câu hỏi trắc nghiệm/tự luận thường gặp và các điểm dễ nhầm lẫn (bẫy đề thi) cần đặc biệt lưu ý.\n"
    "QUY TẮC BẮT BUỘC:\n"
    "- TUYỆT ĐỐI KHÔNG tóm tắt thông tin hành chính (mã môn, số tín chỉ, tỷ lệ điểm chuyên cần, nhà xuất bản).\n"
    "- Luôn xưng hô là 'hệ thống' và gọi người học là 'học viên'.\n\n"
    f"{AI_OUTPUT_FORMAT_INSTRUCTIONS}"
)

EXAM_FOCUSED_CLUSTER_INSTRUCTIONS: str = (
    "Bạn là chuyên gia sư phạm đại học của hệ thống EduSense. "
    "Nhiệm vụ: Tổng hợp liên kết kiến thức từ CÁC BẢN TÓM TẮT CHƯƠNG ĐÃ HỌC (không đọc lại tài liệu PDF gốc) "
    "theo định dạng cố định **Chi tiết + Trọng tâm ôn tập (Thi, Kiểm tra)** bằng tiếng Việt chuẩn học thuật:\n"
    "1. `## 1. Mạch liên kết kiến thức giữa các chương`: Chỉ rõ mối quan hệ nhân quả, kế thừa và so sánh giữa các chương trong cụm đã chọn.\n"
    "2. `## 2. Hệ thống hóa khái niệm & Nguyên lý xuyên chương`: Tổng hợp chi tiết các định nghĩa, công thức, cơ chế giao thoa giữa các chương.\n"
    "3. `## 3. Trọng tâm ôn tập Thi & Kiểm tra liên chương`: Các dạng câu hỏi tổng hợp/so sánh hay xuất hiện trong bài kiểm tra giữa kỳ, cuối kỳ và các điểm dễ nhầm lẫn giữa các chương.\n"
    "QUY TẮC ƯU TIÊN TUYỆT ĐỐI:\n"
    "- Với mọi chương có gắn nhãn `[BẢN TÓM TẮT ĐÃ CHỈNH SỬA THỦ CÔNG — ƯU TIÊN TUYỆT ĐỐI]`, BẮT BUỘC lấy nội dung bản chỉnh sửa đó làm chuẩn xác nhất.\n"
    "- Luôn gọi người học là 'học viên'.\n\n"
    f"{AI_OUTPUT_FORMAT_INSTRUCTIONS}"
)

EXAM_FOCUSED_OUTLINE_INSTRUCTIONS: str = (
    "Bạn là chuyên gia sư phạm đại học của hệ thống EduSense. "
    "Dựa CHỈ trên mục lục, hệ thống tiêu đề chương/mục và các đoạn mở đầu được trích lọc, hãy dựng "
    "**Khung tổng quan tài liệu** theo định dạng cố định **Chi tiết + Trọng tâm ôn tập (Thi, Kiểm tra)** bằng tiếng Việt:\n"
    "1. `## 1. Bức tranh tổng thể & Lộ trình học tập`: Khái quát mục tiêu học thuật và cấu trúc tổng thể của tài liệu/môn học.\n"
    "2. `## 2. Sơ đồ khung kiến thức theo từng chương/phần`: Trình bày rõ từng chương/phần lớn, các chủ đề con và vai trò của phần đó trong toàn môn.\n"
    "3. `## 3. Định hướng trọng tâm ôn tập Thi & Kiểm tra`: Xác định các mảng kiến thức nền tảng cần nắm trước, thứ tự ưu tiên học tập và trọng tâm ôn thi.\n"
    "- TUYỆT ĐỐI KHÔNG bịa thêm chương mục không xuất hiện trong mục lục/tiêu đề được cung cấp.\n"
    "- Luôn gọi người học là 'học viên'.\n\n"
    f"{AI_OUTPUT_FORMAT_INSTRUCTIONS}"
)


# ---------------------------------------------------------------------------
# Domain Exceptions
# ---------------------------------------------------------------------------


class SummaryServiceError(Exception):
    """Base exception for summarization service errors."""


class DocumentNotFoundError(SummaryServiceError):
    """Raised when target document does not exist or user lacks ownership."""


class InvalidSummaryTypeError(SummaryServiceError):
    """Raised when provided summary type or scope mode is not supported."""


class InvalidSummaryScopeError(InvalidSummaryTypeError):
    """Raised when progress-based scope_mode parameters violate domain rules."""


class EditedSummaryOverwriteConfirmationError(SummaryServiceError):
    """Raised when regenerating over a manually edited summary (is_edited=True) without overwrite_edited=True."""


class InvalidSummaryContentError(SummaryServiceError):
    """Raised when inline-edited summary content is empty or exceeds size bounds."""


class EmptyDocumentError(SummaryServiceError):
    """Raised when target scope has no text chunks available."""


class SummaryNotFoundError(SummaryServiceError):
    """Raised when requested summary does not exist or user lacks ownership."""


class JobNotFoundError(SummaryServiceError):
    """Raised when requested background job does not exist or user lacks ownership."""


# ---------------------------------------------------------------------------
# Pure Helpers
# ---------------------------------------------------------------------------


def normalize_summary_markdown(raw_content: str) -> str:
    """Sanitize control characters, normalize newlines, and validate summary length."""
    cleaned = (raw_content or "").replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not cleaned:
        raise InvalidSummaryContentError("Nội dung tóm tắt không được để trống.")
    if len(cleaned) > MAX_SUMMARY_CONTENT_CHARS:
        raise InvalidSummaryContentError(
            f"Nội dung tóm tắt vượt quá giới hạn {MAX_SUMMARY_CONTENT_CHARS} ký tự."
        )
    return cleaned


def build_cluster_scope_key(
    chapter_ids: list[uuid.UUID],
    course_id: uuid.UUID | None = None,
    document_id: uuid.UUID | None = None,
) -> str:
    """Build a deterministic, fixed-length unique scope_key for a sorted set of chapter UUIDs."""
    sorted_ids = sorted({str(cid) for cid in chapter_ids})
    digest = hashlib.sha256(",".join(sorted_ids).encode("utf-8")).hexdigest()[:36]
    if course_id is not None:
        return f"cluster:course:{course_id}:{digest}"
    if document_id is not None:
        return f"cluster:doc:{document_id}:{digest}"
    return f"cluster:{digest}"


def extract_outline_context_chunks(
    chunks: list[Any],
    intro_chunk_count: int = 2,
    max_total_chars: int = MAX_OUTLINE_CONTEXT_CHARS,
) -> list[str]:
    """Extract ONLY table-of-contents, headings, and opening sentences for 'document_outline'.

    Prevents loading full document body text into LLM prompts to save tokens.
    """
    if not chunks:
        return []

    ordered_chunks = sorted(
        chunks,
        key=lambda c: int(getattr(c, "chunk_index", 0) or 0),
    )
    extracted: list[str] = []
    total_chars = 0

    # 1. Include compact opening chunks (cover / TOC / introduction)
    for intro_chunk in ordered_chunks[:intro_chunk_count]:
        raw = (getattr(intro_chunk, "content", "") or "").strip()
        if not raw:
            continue
        page = getattr(intro_chunk, "page_number", None)
        prefix = f"[Mở đầu/Mục lục - Trang {page}] " if page else "[Mở đầu/Mục lục] "
        snippet = f"{prefix}{raw[:1400]}"
        extracted.append(snippet)
        total_chars += len(snippet)
        if total_chars >= max_total_chars:
            return extracted

    # 2. From subsequent chunks, keep ONLY heading lines + 1 opening sentence (never full body)
    for body_chunk in ordered_chunks[intro_chunk_count:]:
        raw = (getattr(body_chunk, "content", "") or "").strip()
        if not raw:
            continue
        lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
        if not lines:
            continue

        matched_snippets: list[str] = []
        for idx, line in enumerate(lines):
            if _HEADING_LINE_RE.match(line) and len(line) <= 180:
                opening = ""
                if idx + 1 < len(lines) and not _HEADING_LINE_RE.match(lines[idx + 1]):
                    first_sentence = re.split(r"(?<=[.!?])\s+", lines[idx + 1], maxsplit=1)[0]
                    opening = f" — {first_sentence[:180]}"
                matched_snippets.append(f"{line}{opening}")
                if len(matched_snippets) >= 4:
                    break

        if matched_snippets:
            page = getattr(body_chunk, "page_number", None)
            tag = f"[Tiêu đề mục - Trang {page}] " if page else "[Tiêu đề mục] "
            block = tag + " | ".join(matched_snippets)
            if total_chars + len(block) > max_total_chars:
                break
            extracted.append(block)
            total_chars += len(block)

    # Fallback if a short document had zero intro chunks or headings
    if not extracted:
        first_raw = (getattr(ordered_chunks[0], "content", "") or "").strip()
        if first_raw:
            extracted.append(f"[Đoạn mở đầu] {first_raw[:1200]}")

    return extracted


def split_standalone_document_sections(chunks: list[Any]) -> list[tuple[int, int]]:
    """Split a standalone document's chunks into 1-based chapter/section index ranges."""
    if not chunks:
        return []
    ordered = sorted(chunks, key=lambda c: int(getattr(c, "chunk_index", 0) or 0))
    min_idx = int(getattr(ordered[0], "chunk_index", 0) or 0)
    max_idx = int(getattr(ordered[-1], "chunk_index", 0) or 0)

    chapter_markers: list[int] = []
    chapter_re = re.compile(
        r"^\s*(?:#{1,2}\s+.+|(?:chương|chapter|phần|part|bài|module|unit)\s+(?:\d+|[ivxlcdm]+)\b.*)$",
        re.IGNORECASE,
    )
    for c in ordered:
        raw = (getattr(c, "content", "") or "").strip()
        first_line = raw.splitlines()[0].strip() if raw else ""
        if first_line and chapter_re.match(first_line):
            chapter_markers.append(int(getattr(c, "chunk_index", 0) or 0))

    if len(chapter_markers) >= 2:
        ranges: list[tuple[int, int]] = []
        for pos, start_i in enumerate(chapter_markers):
            actual_start = min_idx if pos == 0 else start_i
            end_i = (
                chapter_markers[pos + 1] - 1
                if pos + 1 < len(chapter_markers)
                else max_idx
            )
            if end_i >= actual_start:
                ranges.append((actual_start, end_i))
        if ranges:
            return ranges

    # If no explicit headings and document is large (> 12 chunks), cap single-section window to 12 chunks
    if len(ordered) > 12:
        ranges = []
        for offset in range(0, len(ordered), 12):
            window = ordered[offset : offset + 12]
            ranges.append(
                (
                    int(getattr(window[0], "chunk_index", 0) or 0),
                    int(getattr(window[-1], "chunk_index", 0) or 0),
                )
            )
        return ranges

    return [(min_idx, max_idx)]


# ---------------------------------------------------------------------------
# Domain Data Transfer Objects (DTOs)
# ---------------------------------------------------------------------------


class SummaryDTO(BaseModel):
    """Data Transfer Object representing a progress-scoped summary."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_id: uuid.UUID | None = None
    course_id: uuid.UUID | None = None
    user_id: uuid.UUID
    summary_type: str = "detailed"
    scope_mode: str = DEFAULT_SCOPE_MODE
    chapter_id: uuid.UUID | None = None
    chapter_ids: list[uuid.UUID] = Field(default_factory=list)
    scope_key: str = "outline"
    content: str
    is_edited: bool = False
    model_name: str | None = None
    confidence_score: float | None = None
    confidence_level: ConfidenceLevel | None = None
    confidence_breakdown: dict[str, Any] | None = None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_orm(cls, summary: DocumentSummary) -> SummaryDTO:
        """Create SummaryDTO from SQLAlchemy DocumentSummary model."""
        raw_ch_ids = getattr(summary, "chapter_ids", None) or []
        parsed_ch_ids: list[uuid.UUID] = []
        if isinstance(raw_ch_ids, list):
            for raw_id in raw_ch_ids:
                try:
                    parsed_ch_ids.append(
                        raw_id if isinstance(raw_id, uuid.UUID) else uuid.UUID(str(raw_id))
                    )
                except ValueError:
                    continue

        raw_conf = getattr(summary, "confidence_score", None)
        conf_score = float(raw_conf) if raw_conf is not None else None
        raw_lvl = getattr(summary, "confidence_level", None)
        conf_level: ConfidenceLevel | None = (
            raw_lvl
            if raw_lvl in ("high", "medium", "low")
            else (classify_confidence_level(conf_score) if conf_score is not None else None)
        )

        return cls(
            id=summary.id,
            document_id=getattr(summary, "document_id", None),
            course_id=getattr(summary, "course_id", None),
            user_id=summary.user_id,
            summary_type=getattr(summary, "summary_type", None) or "detailed",
            scope_mode=getattr(summary, "scope_mode", None) or "document_outline",
            chapter_id=getattr(summary, "chapter_id", None),
            chapter_ids=parsed_ch_ids,
            scope_key=getattr(summary, "scope_key", None) or f"legacy:{summary.id}",
            content=summary.content,
            is_edited=bool(getattr(summary, "is_edited", False)),
            model_name=summary.model_name,
            confidence_score=conf_score,
            confidence_level=conf_level,
            confidence_breakdown=getattr(summary, "confidence_breakdown", None),
            created_at=summary.created_at,
            updated_at=summary.updated_at,
        )


class JobDTO(BaseModel):
    """Data Transfer Object representing a background job."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID | None = None
    job_type: str = "document_summarization"
    status: str
    progress_percent: int = 0
    result_payload: dict[str, Any] | None = None
    error_code: str | None = None
    error_message: str | None = None
    queued_at: datetime | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None

    @classmethod
    def from_orm(cls, job: BackgroundJob) -> JobDTO:
        """Create JobDTO from SQLAlchemy BackgroundJob model."""
        return cls(
            id=job.id,
            user_id=job.user_id,
            job_type=job.job_type,
            status=job.api_status,
            progress_percent=job.progress_percent,
            result_payload=job.result_payload,
            error_code=job.error_code,
            error_message=job.error_message,
            queued_at=job.queued_at,
            started_at=job.started_at,
            completed_at=job.completed_at,
        )


# ---------------------------------------------------------------------------
# Summary Service Implementation
# ---------------------------------------------------------------------------


class SummaryService:
    """Service orchestrating 3-mode progress-based summarization."""

    def __init__(
        self,
        summary_repo: SummaryRepository,
        document_repo: DocumentRepository,
        chunk_repo: DocumentChunkRepository,
        job_repo: JobRepository,
        gemini_adapter: GeminiAdapter,
        usage_logger: AIUsageLogger,
        quota_service: AIQuotaService,
        sanitizer: PromptSanitizer,
        chapter_repo: ChapterRepository | None = None,
        course_repo: CourseRepository | None = None,
        confidence_service: ConfidenceService | None = None,
    ) -> None:
        self.summary_repo = summary_repo
        self.document_repo = document_repo
        self.chunk_repo = chunk_repo
        self.job_repo = job_repo
        self.gemini_adapter = gemini_adapter
        self.usage_logger = usage_logger
        self.quota_service = quota_service
        self.sanitizer = sanitizer
        self.chapter_repo = chapter_repo
        self.course_repo = course_repo
        self.confidence_service = confidence_service or ConfidenceService(
            embedding_adapter=get_embedding_adapter()
        )

    async def _log_ai_call_compat(self, **kwargs: Any) -> Any:
        try:
            sig = inspect.signature(self.usage_logger.log_ai_call)
            has_var_kw = any(
                p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
            )
            if not has_var_kw:
                kwargs = {k: v for k, v in kwargs.items() if k in sig.parameters}
        except (TypeError, ValueError):
            pass
        return await self.usage_logger.log_ai_call(**kwargs)

    @staticmethod
    def _validate_scope_and_reject_legacy(
        scope_mode: str | None,
        summary_type: str | None = None,
    ) -> str:
        """Validate scope_mode and strictly reject discontinued length/full-doc options."""
        if summary_type is not None:
            cleaned_legacy = summary_type.strip().lower()
            if cleaned_legacy in ("brief", "general", "full", "all"):
                raise InvalidSummaryScopeError(
                    f"Tùy chọn độ dài/phạm vi cũ '{summary_type}' đã được gỡ bỏ. "
                    "Hệ thống cố định định dạng 'Chi tiết + Trọng tâm ôn tập' với 3 chế độ phạm vi: "
                    "'chapter_current', 'chapter_cluster', 'document_outline'."
                )
            if cleaned_legacy and cleaned_legacy != "detailed":
                raise InvalidSummaryTypeError(
                    f"Invalid summary option '{summary_type}'. Only progress scope modes are supported."
                )

        resolved_mode = (scope_mode or DEFAULT_SCOPE_MODE).strip().lower()
        if resolved_mode not in VALID_SCOPE_MODES:
            raise InvalidSummaryScopeError(
                f"Chế độ phạm vi '{scope_mode}' không hợp lệ. Chỉ chấp nhận: "
                f"{', '.join(sorted(VALID_SCOPE_MODES))}."
            )
        return resolved_mode

    async def _persist_scoped_summary(
        self,
        *,
        user_id: uuid.UUID,
        scope_mode: str,
        scope_key: str,
        content: str,
        model_name: str | None,
        document_id: uuid.UUID | None = None,
        course_id: uuid.UUID | None = None,
        chapter_id: uuid.UUID | None = None,
        chapter_ids: list[uuid.UUID] | None = None,
        confidence_eval: ConfidenceEvaluation | None = None,
    ) -> DocumentSummary:
        """Upsert scoped summary or fallback to create_summary for minimal test doubles."""
        conf_score = confidence_eval.confidence_score if confidence_eval else None
        conf_level = confidence_eval.confidence_level if confidence_eval else None
        conf_bd = confidence_eval.confidence_breakdown if confidence_eval else None

        if hasattr(self.summary_repo, "upsert_scoped_summary"):
            upsert_sig = inspect.signature(self.summary_repo.upsert_scoped_summary)
            upsert_kwargs: dict[str, Any] = {
                "user_id": user_id,
                "scope_mode": scope_mode,
                "scope_key": scope_key,
                "content": content,
                "model_name": model_name,
                "document_id": document_id,
                "course_id": course_id,
                "chapter_id": chapter_id,
                "chapter_ids": chapter_ids,
                "is_edited": False,
            }
            if "confidence_score" in upsert_sig.parameters:
                upsert_kwargs["confidence_score"] = conf_score
                upsert_kwargs["confidence_level"] = conf_level
                upsert_kwargs["confidence_breakdown"] = conf_bd
            saved_row = await self.summary_repo.upsert_scoped_summary(**upsert_kwargs)
            if conf_score is not None and getattr(saved_row, "confidence_score", None) is None:
                try:
                    saved_row.confidence_score = conf_score
                    saved_row.confidence_level = conf_level
                    saved_row.confidence_breakdown = conf_bd
                except Exception:
                    pass
            return saved_row

        create_sig = inspect.signature(self.summary_repo.create_summary)
        kwargs: dict[str, Any] = {
            "document_id": document_id,
            "user_id": user_id,
            "summary_type": "detailed",
            "content": content,
            "model_name": model_name,
        }
        if "course_id" in create_sig.parameters:
            kwargs["course_id"] = course_id
        if "scope_mode" in create_sig.parameters:
            kwargs["scope_mode"] = scope_mode
        if "chapter_id" in create_sig.parameters:
            kwargs["chapter_id"] = chapter_id
        if "chapter_ids" in create_sig.parameters:
            kwargs["chapter_ids"] = chapter_ids
        if "scope_key" in create_sig.parameters:
            kwargs["scope_key"] = scope_key
        if "confidence_score" in create_sig.parameters:
            kwargs["confidence_score"] = conf_score
            kwargs["confidence_level"] = conf_level
            kwargs["confidence_breakdown"] = conf_bd
        created_row = await self.summary_repo.create_summary(**kwargs)
        if conf_score is not None and getattr(created_row, "confidence_score", None) is None:
            try:
                created_row.confidence_score = conf_score
                created_row.confidence_level = conf_level
                created_row.confidence_breakdown = conf_bd
            except Exception:
                pass
        return created_row

    async def _get_existing_by_scope_key(
        self,
        user_id: uuid.UUID,
        scope_key: str,
    ) -> DocumentSummary | None:
        if hasattr(self.summary_repo, "get_by_scope_key"):
            return await self.summary_repo.get_by_scope_key(
                user_id=user_id,
                scope_key=scope_key,
            )
        return None

    async def generate_summary(
        self,
        user_id: uuid.UUID,
        document_id: uuid.UUID,
        summary_type: str | None = None,
        plan_code: str = "free",
        scope_mode: str = DEFAULT_SCOPE_MODE,
        chapter_id: uuid.UUID | None = None,
        chapter_ids: list[uuid.UUID] | None = None,
        overwrite_edited: bool = False,
    ) -> SummaryDTO:
        """Generate a progress-scoped summary from a study document.

        Strictly enforces the 3 progress scope modes and never summarizes all full-document chunks at once.
        """
        resolved_mode = self._validate_scope_and_reject_legacy(
            scope_mode=scope_mode,
            summary_type=summary_type,
        )

        doc = await self.document_repo.get_by_id_and_user(document_id, user_id)
        if not doc:
            raise DocumentNotFoundError(
                f"Document {document_id} not found or access denied for user {user_id}."
            )

        doc_course_id: uuid.UUID | None = getattr(doc, "course_id", None)

        if resolved_mode == "chapter_cluster":
            return await self.generate_cluster_summary(
                user_id=user_id,
                chapter_ids=chapter_ids or [],
                course_id=doc_course_id,
                document_id=document_id,
                overwrite_edited=overwrite_edited,
                plan_code=plan_code,
            )

        if resolved_mode == "document_outline":
            return await self.generate_document_outline(
                user_id=user_id,
                document_id=document_id,
                course_id=doc_course_id,
                overwrite_edited=overwrite_edited,
                plan_code=plan_code,
            )

        # Mode 1 (default): chapter_current
        return await self._generate_document_chapter_current(
            user_id=user_id,
            doc=doc,
            chapter_id=chapter_id,
            overwrite_edited=overwrite_edited,
            plan_code=plan_code,
        )

    async def _generate_document_chapter_current(
        self,
        *,
        user_id: uuid.UUID,
        doc: Any,
        chapter_id: uuid.UUID | None,
        overwrite_edited: bool,
        plan_code: str,
    ) -> SummaryDTO:
        """Summarize ONLY the selected chapter's chunks ('chapter_current')."""
        document_id: uuid.UUID = doc.id
        doc_course_id: uuid.UUID | None = getattr(doc, "course_id", None)
        target_chapter: CourseChapter | None = None

        if self.chapter_repo is not None:
            if chapter_id is not None:
                target_chapter = await self.chapter_repo.get_by_id(
                    chapter_id=chapter_id,
                    user_id=user_id,
                )
                if target_chapter is None or (
                    doc_course_id is not None and target_chapter.course_id != doc_course_id
                ):
                    raise InvalidSummaryScopeError(
                        "Không tìm thấy chương được chọn thuộc tài liệu/môn học này."
                    )
            elif hasattr(self.chapter_repo, "list_by_source_document"):
                linked = await self.chapter_repo.list_by_source_document(
                    source_document_id=document_id,
                    user_id=user_id,
                )
                if linked:
                    pending_first = next(
                        (ch for ch in linked if getattr(ch, "status", "") == "pending"),
                        None,
                    )
                    target_chapter = pending_first or linked[0]

        if target_chapter is not None:
            scope_key = f"chapter:{target_chapter.id}"
            existing_sum = await self._get_existing_by_scope_key(user_id=user_id, scope_key=scope_key)
            chapter_edited = bool(getattr(target_chapter, "is_edited", False))
            sum_edited = bool(getattr(existing_sum, "is_edited", False)) if existing_sum else False
            if (chapter_edited or sum_edited) and not overwrite_edited:
                raise EditedSummaryOverwriteConfirmationError(
                    "Chương này đang có bản tóm tắt đã chỉnh sửa thủ công. "
                    "Vui lòng xác nhận ghi đè trước khi tóm tắt lại."
                )

            chapter_chunks = await self._load_chunks_for_chapter(
                user_id=user_id,
                chapter=target_chapter,
                fallback_document_id=document_id,
            )
            valid_chunks = [c.content.strip() for c in chapter_chunks if c.content and c.content.strip()]
            if not valid_chunks:
                raise EmptyDocumentError(
                    f"Chương '{target_chapter.title}' chưa có dữ liệu văn bản để tóm tắt."
                )

            isolated_prompt = self.sanitizer.build_isolated_prompt(
                system_base=EXAM_FOCUSED_SUMMARY_INSTRUCTIONS,
                user_query=(
                    f"Hãy tạo bản tóm tắt chi tiết định dạng trọng tâm ôn tập (thi, kiểm tra) "
                    f"cho riêng chương '{target_chapter.title}'."
                ),
                retrieved_contexts=valid_chunks[:45],
            )

            start_time = time.monotonic()
            async with self.quota_service.reserve(user_id=user_id, plan_code=plan_code):
                response = await self.gemini_adapter.agenerate_text(
                    prompt=isolated_prompt.user_content,
                    system_instruction=isolated_prompt.system_instruction,
                )
            latency_ms = int((time.monotonic() - start_time) * 1000)

            clean_md = normalize_summary_markdown(response.text)
            conf_eval = await self.confidence_service.evaluate_flow_output(
                flow="chapter_summary",
                output_statements=clean_md,
                source_chunks=chapter_chunks[:20],
                query_text=target_chapter.title,
                extra_metadata={"scope_mode": "chapter_current", "chapter_id": str(target_chapter.id)},
            )
            if self.chapter_repo is not None:
                preview = self._build_plain_preview(clean_md)
                await self.chapter_repo.update(
                    target_chapter,
                    detailed_summary=clean_md,
                    short_description=preview or target_chapter.short_description,
                    is_edited=False,
                    status="ready",
                    confidence_score=conf_eval.confidence_score,
                    confidence_level=conf_eval.confidence_level,
                    confidence_breakdown=conf_eval.confidence_breakdown,
                )

            saved = await self._persist_scoped_summary(
                user_id=user_id,
                scope_mode="chapter_current",
                scope_key=scope_key,
                content=clean_md,
                model_name=response.model,
                document_id=document_id,
                course_id=target_chapter.course_id,
                chapter_id=target_chapter.id,
                chapter_ids=[target_chapter.id],
                confidence_eval=conf_eval,
            )

            await self._log_ai_call_compat(
                user_id=user_id,
                feature="summary",
                model_name=response.model,
                prompt_tokens=response.prompt_tokens,
                completion_tokens=response.completion_tokens,
                total_tokens=response.total_tokens,
                latency_ms=latency_ms,
                request_status="success",
                confidence_score=conf_eval.confidence_score,
                confidence_level=conf_eval.confidence_level,
                confidence_breakdown=conf_eval.confidence_breakdown,
            )
            return SummaryDTO.from_orm(saved)

        # Standalone document without course_chapters row: slice ONLY section 1 (current chapter/section)
        if chapter_id is not None:
            raise InvalidSummaryScopeError(
                "Không tìm thấy chương được chỉ định cho tài liệu này."
            )

        scope_key = f"chapter:doc:{document_id}:1"
        existing_sum = await self._get_existing_by_scope_key(user_id=user_id, scope_key=scope_key)
        if existing_sum is not None and bool(getattr(existing_sum, "is_edited", False)) and not overwrite_edited:
            raise EditedSummaryOverwriteConfirmationError(
                "Bản tóm tắt phần hiện tại đã được chỉnh sửa thủ công. "
                "Vui lòng xác nhận ghi đè trước khi tóm tắt lại."
            )

        all_doc_chunks = await self._fetch_document_chunks(document_id)
        valid_doc_chunks = [c for c in all_doc_chunks if getattr(c, "content", None) and c.content.strip()]
        if not valid_doc_chunks:
            raise EmptyDocumentError(
                f"Document {document_id} has no text content available for summarization."
            )

        sections = split_standalone_document_sections(valid_doc_chunks)
        start_idx, end_idx = sections[0]
        section_texts = [
            c.content.strip()
            for c in valid_doc_chunks
            if start_idx <= int(getattr(c, "chunk_index", 0) or 0) <= end_idx
        ]

        isolated_prompt = self.sanitizer.build_isolated_prompt(
            system_base=EXAM_FOCUSED_SUMMARY_INSTRUCTIONS,
            user_query=(
                f"Hãy tạo bản tóm tắt chi tiết định dạng trọng tâm ôn tập (thi, kiểm tra) "
                f"cho phần/chương hiện tại của tài liệu '{getattr(doc, 'title', 'Tài liệu học tập')}'."
            ),
            retrieved_contexts=section_texts[:40],
        )

        start_time = time.monotonic()
        async with self.quota_service.reserve(user_id=user_id, plan_code=plan_code):
            response = await self.gemini_adapter.agenerate_text(
                prompt=isolated_prompt.user_content,
                system_instruction=isolated_prompt.system_instruction,
            )
        latency_ms = int((time.monotonic() - start_time) * 1000)

        clean_md = normalize_summary_markdown(response.text)
        conf_eval = await self.confidence_service.evaluate_flow_output(
            flow="chapter_summary",
            output_statements=clean_md,
            source_texts=section_texts[:20],
            query_text=str(getattr(doc, "title", "Tài liệu học tập")),
            extra_metadata={"scope_mode": "chapter_current"},
        )
        saved = await self._persist_scoped_summary(
            user_id=user_id,
            scope_mode="chapter_current",
            scope_key=scope_key,
            content=clean_md,
            model_name=response.model,
            document_id=document_id,
            course_id=doc_course_id,
            chapter_id=None,
            chapter_ids=[],
            confidence_eval=conf_eval,
        )

        await self._log_ai_call_compat(
            user_id=user_id,
            feature="summary",
            model_name=response.model,
            prompt_tokens=response.prompt_tokens,
            completion_tokens=response.completion_tokens,
            total_tokens=response.total_tokens,
            latency_ms=latency_ms,
            request_status="success",
            confidence_score=conf_eval.confidence_score,
            confidence_level=conf_eval.confidence_level,
            confidence_breakdown=conf_eval.confidence_breakdown,
        )
        return SummaryDTO.from_orm(saved)

    async def generate_cluster_summary(
        self,
        *,
        user_id: uuid.UUID,
        chapter_ids: list[uuid.UUID],
        course_id: uuid.UUID | None = None,
        document_id: uuid.UUID | None = None,
        overwrite_edited: bool = False,
        plan_code: str = "free",
    ) -> SummaryDTO:
        """Synthesize >= 2 existing chapter summaries directly without reading any raw PDF chunks."""
        deduped_ids: list[uuid.UUID] = []
        seen: set[uuid.UUID] = set()
        for cid in chapter_ids:
            if cid not in seen:
                seen.add(cid)
                deduped_ids.append(cid)

        if len(deduped_ids) < 2:
            raise InvalidSummaryScopeError(
                "Chế độ 'Tổng hợp cụm chương đã học' yêu cầu chọn tối thiểu 2 chương đã có bản tóm tắt."
            )

        if self.chapter_repo is None:
            raise InvalidSummaryScopeError(
                "Không thể truy xuất danh sách chương để tổng hợp cụm chương."
            )

        chapters = await self.chapter_repo.list_by_ids(
            chapter_ids=deduped_ids,
            user_id=user_id,
            course_id=course_id,
        )
        if len(chapters) != len(deduped_ids):
            raise InvalidSummaryScopeError(
                "Một hoặc nhiều chương được chọn không tồn tại hoặc không thuộc quyền truy cập của học viên."
            )

        resolved_course_id = course_id or chapters[0].course_id
        if any(ch.course_id != resolved_course_id for ch in chapters):
            raise InvalidSummaryScopeError(
                "Các chương trong cùng một cụm tổng hợp phải thuộc cùng một môn học."
            )

        unready_titles = [
            f"Chương {ch.chapter_index}: {ch.title}"
            for ch in chapters
            if getattr(ch, "status", "ready") == "pending"
            or not (getattr(ch, "detailed_summary", "") or "").strip()
        ]
        if unready_titles:
            raise InvalidSummaryScopeError(
                "Không thể tổng hợp cụm chương vì các chương sau chưa có bản tóm tắt: "
                + ", ".join(unready_titles)
                + ". Vui lòng tóm tắt từng chương trước."
            )

        scope_key = build_cluster_scope_key(
            deduped_ids,
            course_id=resolved_course_id,
            document_id=document_id,
        )
        existing_cluster = await self._get_existing_by_scope_key(
            user_id=user_id,
            scope_key=scope_key,
        )
        if (
            existing_cluster is not None
            and bool(getattr(existing_cluster, "is_edited", False))
            and not overwrite_edited
        ):
            raise EditedSummaryOverwriteConfirmationError(
                "Bản tổng hợp cụm chương này đã được chỉnh sửa thủ công. "
                "Vui lòng xác nhận ghi đè trước khi tổng hợp lại."
            )

        # CRITICAL: Build context ONLY from stored chapter summaries (0 chunk_repo calls!)
        chapter_contexts: list[str] = []
        ordered_ids: list[uuid.UUID] = []
        for ch in sorted(chapters, key=lambda item: item.chapter_index):
            ordered_ids.append(ch.id)
            tag = (
                "[BẢN TÓM TẮT ĐÃ CHỈNH SỬA THỦ CÔNG — ƯU TIÊN TUYỆT ĐỐI]"
                if bool(getattr(ch, "is_edited", False))
                else "[BẢN TÓM TẮT CHƯƠNG HIỆN HÀNH]"
            )
            chapter_contexts.append(
                f"{tag}\nChương {ch.chapter_index}: {ch.title}\n{(ch.detailed_summary or '').strip()}"
            )

        chapter_labels = ", ".join(f"Chương {ch.chapter_index}" for ch in chapters)
        isolated_prompt = self.sanitizer.build_isolated_prompt(
            system_base=EXAM_FOCUSED_CLUSTER_INSTRUCTIONS,
            user_query=(
                f"Hãy tổng hợp liên kết kiến thức và trọng tâm ôn tập (thi, kiểm tra) cho cụm chương đã học: "
                f"{chapter_labels}."
            ),
            retrieved_contexts=chapter_contexts,
        )

        start_time = time.monotonic()
        async with self.quota_service.reserve(user_id=user_id, plan_code=plan_code):
            response = await self.gemini_adapter.agenerate_text(
                prompt=isolated_prompt.user_content,
                system_instruction=isolated_prompt.system_instruction,
            )
        latency_ms = int((time.monotonic() - start_time) * 1000)

        clean_md = normalize_summary_markdown(response.text)
        conf_eval = await self.confidence_service.evaluate_flow_output(
            flow="chapter_summary",
            output_statements=clean_md,
            source_texts=chapter_contexts,
            query_text=chapter_labels,
            extra_metadata={"scope_mode": "chapter_cluster", "chapter_count": len(ordered_ids)},
        )
        saved = await self._persist_scoped_summary(
            user_id=user_id,
            scope_mode="chapter_cluster",
            scope_key=scope_key,
            content=clean_md,
            model_name=response.model,
            document_id=document_id,
            course_id=resolved_course_id,
            chapter_id=None,
            chapter_ids=ordered_ids,
            confidence_eval=conf_eval,
        )

        await self._log_ai_call_compat(
            user_id=user_id,
            feature="summary_cluster",
            model_name=response.model,
            prompt_tokens=response.prompt_tokens,
            completion_tokens=response.completion_tokens,
            total_tokens=response.total_tokens,
            latency_ms=latency_ms,
            request_status="success",
            confidence_score=conf_eval.confidence_score,
            confidence_level=conf_eval.confidence_level,
            confidence_breakdown=conf_eval.confidence_breakdown,
        )
        return SummaryDTO.from_orm(saved)

    async def generate_document_outline(
        self,
        *,
        user_id: uuid.UUID,
        document_id: uuid.UUID | None = None,
        course_id: uuid.UUID | None = None,
        overwrite_edited: bool = False,
        plan_code: str = "free",
    ) -> SummaryDTO:
        """Generate an exam-focused outline reading ONLY TOC, headings, and opening paragraphs."""
        if document_id is None and course_id is None:
            raise InvalidSummaryScopeError(
                "Cần cung cấp tài liệu hoặc môn học để dựng khung kiến thức tổng quan."
            )

        outline_contexts: list[str] = []
        target_label = "Tài liệu học tập"
        resolved_course_id = course_id

        if document_id is not None:
            doc = await self.document_repo.get_by_id_and_user(document_id, user_id)
            if not doc:
                raise DocumentNotFoundError(
                    f"Document {document_id} not found or access denied for user {user_id}."
                )
            resolved_course_id = resolved_course_id or getattr(doc, "course_id", None)
            target_label = getattr(doc, "title", None) or "Tài liệu học tập"
            scope_key = f"outline:doc:{document_id}"

            existing = await self._get_existing_by_scope_key(user_id=user_id, scope_key=scope_key)
            if existing is not None and bool(getattr(existing, "is_edited", False)) and not overwrite_edited:
                raise EditedSummaryOverwriteConfirmationError(
                    "Bản tổng quan khung tài liệu này đã được chỉnh sửa thủ công. "
                    "Vui lòng xác nhận ghi đè trước khi tạo lại."
                )

            seed_chunks = await self._fetch_outline_seed_chunks(document_id)
            outline_contexts = extract_outline_context_chunks(seed_chunks)
        else:
            assert course_id is not None
            scope_key = f"outline:course:{course_id}"
            existing = await self._get_existing_by_scope_key(user_id=user_id, scope_key=scope_key)
            if existing is not None and bool(getattr(existing, "is_edited", False)) and not overwrite_edited:
                raise EditedSummaryOverwriteConfirmationError(
                    "Bản tổng quan khung môn học này đã được chỉnh sửa thủ công. "
                    "Vui lòng xác nhận ghi đè trước khi tạo lại."
                )

            docs, _ = await self.document_repo.list_documents(
                user_id=user_id,
                course_id=course_id,
                status="embedded",
                limit=50,
            )
            if not docs:
                raise EmptyDocumentError(
                    "Môn học chưa có tài liệu nào ở trạng thái sẵn sàng để dựng khung tổng quan."
                )
            target_label = f"Môn học ({len(docs)} tài liệu)"
            per_doc_budget = max(1800, MAX_OUTLINE_CONTEXT_CHARS // max(1, len(docs)))
            for d in docs:
                seed_chunks = await self._fetch_outline_seed_chunks(d.id)
                doc_outline = extract_outline_context_chunks(
                    seed_chunks,
                    intro_chunk_count=1,
                    max_total_chars=per_doc_budget,
                )
                for snippet in doc_outline:
                    outline_contexts.append(f"[Tài liệu: {d.title}] {snippet}")

        if not outline_contexts:
            raise EmptyDocumentError(
                "Không tìm thấy mục lục hoặc đoạn mở đầu hợp lệ để dựng khung tổng quan."
            )

        isolated_prompt = self.sanitizer.build_isolated_prompt(
            system_base=EXAM_FOCUSED_OUTLINE_INSTRUCTIONS,
            user_query=(
                f"Hãy dựng khung kiến thức tổng quan và định hướng trọng tâm ôn tập (thi, kiểm tra) "
                f"cho '{target_label}'."
            ),
            retrieved_contexts=outline_contexts,
        )

        start_time = time.monotonic()
        async with self.quota_service.reserve(user_id=user_id, plan_code=plan_code):
            response = await self.gemini_adapter.agenerate_text(
                prompt=isolated_prompt.user_content,
                system_instruction=isolated_prompt.system_instruction,
            )
        latency_ms = int((time.monotonic() - start_time) * 1000)

        clean_md = normalize_summary_markdown(response.text)
        conf_eval = await self.confidence_service.evaluate_flow_output(
            flow="chapter_summary",
            output_statements=clean_md,
            source_texts=outline_contexts[:16],
            query_text=target_label,
            extra_metadata={"scope_mode": "document_outline"},
        )
        saved = await self._persist_scoped_summary(
            user_id=user_id,
            scope_mode="document_outline",
            scope_key=scope_key,
            content=clean_md,
            model_name=response.model,
            document_id=document_id,
            course_id=resolved_course_id,
            chapter_id=None,
            chapter_ids=[],
            confidence_eval=conf_eval,
        )

        await self._log_ai_call_compat(
            user_id=user_id,
            feature="summary_outline",
            model_name=response.model,
            prompt_tokens=response.prompt_tokens,
            completion_tokens=response.completion_tokens,
            total_tokens=response.total_tokens,
            latency_ms=latency_ms,
            request_status="success",
            confidence_score=conf_eval.confidence_score,
            confidence_level=conf_eval.confidence_level,
            confidence_breakdown=conf_eval.confidence_breakdown,
        )
        return SummaryDTO.from_orm(saved)

    async def _fetch_document_chunks(self, document_id: uuid.UUID) -> list[Any]:
        if isinstance(self.chunk_repo, DocumentChunkRepository):
            return await self.chunk_repo.get_text_chunks_by_document(document_id)
        if hasattr(self.chunk_repo, "get_text_chunks_by_document"):
            return await self.chunk_repo.get_text_chunks_by_document(document_id)
        return await self.chunk_repo.get_chunks_by_document(document_id)

    async def _fetch_outline_seed_chunks(self, document_id: uuid.UUID) -> list[Any]:
        if hasattr(self.chunk_repo, "get_outline_chunks_by_document"):
            seed = await self.chunk_repo.get_outline_chunks_by_document(document_id)
            if seed:
                return seed
        return await self._fetch_document_chunks(document_id)

    async def _load_chunks_for_chapter(
        self,
        *,
        user_id: uuid.UUID,
        chapter: CourseChapter,
        fallback_document_id: uuid.UUID | None = None,
    ) -> list[Any]:
        if hasattr(self.chunk_repo, "get_text_chunks_by_chapter"):
            direct = await self.chunk_repo.get_text_chunks_by_chapter(
                user_id=user_id,
                chapter_id=chapter.id,
            )
            if direct:
                return direct

        src_doc_id = chapter.source_document_id or fallback_document_id
        if src_doc_id is None:
            return []

        doc_chunks = await self._fetch_document_chunks(src_doc_id)
        if chapter.start_chunk_index is not None and chapter.end_chunk_index is not None:
            return [
                c
                for c in doc_chunks
                if chapter.start_chunk_index
                <= int(getattr(c, "chunk_index", 0) or 0)
                <= chapter.end_chunk_index
            ]
        return doc_chunks

    @staticmethod
    def _build_plain_preview(markdown_text: str, max_chars: int = 280) -> str:
        plain = re.sub(r"[#*`_>|~-]+", " ", markdown_text or "")
        plain = re.sub(r"\s+", " ", plain).strip()
        if len(plain) <= max_chars:
            return plain
        return f"{plain[:max_chars].rsplit(' ', 1)[0]}..."

    async def create_async_summary_job(
        self,
        user_id: uuid.UUID,
        document_id: uuid.UUID,
        summary_type: str | None = None,
        plan_code: str = "free",
        scope_mode: str = DEFAULT_SCOPE_MODE,
        chapter_id: uuid.UUID | None = None,
        chapter_ids: list[uuid.UUID] | None = None,
        overwrite_edited: bool = False,
    ) -> JobDTO:
        """Create a background job and dispatch Celery worker task for progress summarization."""
        resolved_mode = self._validate_scope_and_reject_legacy(
            scope_mode=scope_mode,
            summary_type=summary_type,
        )

        doc = await self.document_repo.get_by_id_and_user(document_id, user_id)
        if not doc:
            raise DocumentNotFoundError(
                f"Document {document_id} not found or access denied for user {user_id}."
            )

        if resolved_mode == "chapter_cluster" and len({cid for cid in (chapter_ids or [])}) < 2:
            raise InvalidSummaryScopeError(
                "Chế độ 'Tổng hợp cụm chương đã học' yêu cầu chọn tối thiểu 2 chương đã có bản tóm tắt."
            )

        job = await self.job_repo.create_job(
            user_id=user_id,
            job_type="document_summarization",
        )

        db_session = getattr(self.job_repo, "session", None)
        if db_session is not None and hasattr(db_session, "commit"):
            commit_res = db_session.commit()
            if inspect.isawaitable(commit_res):
                await commit_res

        try:
            from app.worker.tasks.summary_tasks import generate_summary_task

            generate_summary_task.delay(
                str(job.id),
                str(document_id),
                str(user_id),
                resolved_mode,
                plan_code,
                str(chapter_id) if chapter_id else None,
                [str(cid) for cid in (chapter_ids or [])],
                overwrite_edited,
            )
        except Exception as exc:
            logger.warning("Celery dispatch exception (e.g. running in eager/test mode): %s", exc)

        return JobDTO.from_orm(job)

    async def get_job_status(
        self,
        user_id: uuid.UUID,
        job_id: uuid.UUID,
    ) -> JobDTO:
        """Fetch background job status enforcing strict tenant isolation."""
        job = await self.job_repo.get_job(user_id=user_id, job_id=job_id)
        if not job:
            raise JobNotFoundError(f"Background job {job_id} not found.")
        return JobDTO.from_orm(job)

    async def list_document_summaries(
        self,
        user_id: uuid.UUID,
        document_id: uuid.UUID,
    ) -> list[SummaryDTO]:
        """List all summaries for a document scoped to authenticated student."""
        doc = await self.document_repo.get_by_id_and_user(document_id, user_id)
        if not doc:
            raise DocumentNotFoundError(
                f"Document {document_id} not found or access denied for user {user_id}."
            )

        summaries = await self.summary_repo.list_summaries_by_document(
            user_id=user_id,
            document_id=document_id,
        )
        return [SummaryDTO.from_orm(s) for s in summaries]

    async def list_course_summaries(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        scope_mode: str | None = None,
    ) -> list[SummaryDTO]:
        """List saved scoped summaries ('chapter_cluster', 'document_outline', etc.) for a course."""
        if self.course_repo is not None:
            course = await self.course_repo.get_by_id_and_user(
                course_id=course_id,
                user_id=user_id,
            )
            if not course:
                raise SummaryNotFoundError(f"Course {course_id} not found.")
        if not hasattr(self.summary_repo, "list_summaries_by_course"):
            return []
        summaries = await self.summary_repo.list_summaries_by_course(
            user_id=user_id,
            course_id=course_id,
            scope_mode=scope_mode,
        )
        return [SummaryDTO.from_orm(s) for s in summaries]

    async def get_summary(
        self,
        user_id: uuid.UUID,
        summary_id: uuid.UUID,
    ) -> SummaryDTO:
        """Fetch a specific summary by ID ensuring tenant ownership."""
        summary = await self.summary_repo.get_summary(user_id=user_id, summary_id=summary_id)
        if not summary:
            raise SummaryNotFoundError(f"Summary {summary_id} not found.")
        return SummaryDTO.from_orm(summary)

    async def delete_summary(
        self,
        user_id: uuid.UUID,
        summary_id: uuid.UUID,
    ) -> None:
        """Delete a summary ensuring tenant ownership."""
        deleted = await self.summary_repo.delete_summary(user_id=user_id, summary_id=summary_id)
        if not deleted:
            raise SummaryNotFoundError(f"Summary {summary_id} not found.")

    async def update_summary(
        self,
        user_id: uuid.UUID,
        summary_id: uuid.UUID,
        content: str,
    ) -> SummaryDTO:
        """Overwrite a summary's Markdown content in place (0 AI tokens).

        Marks is_edited=True and updates updated_at=NOW() while enforcing strict
        tenant ownership by user_id. Also syncs linked chapter if scope_mode=='chapter_current'.
        """
        clean_content = normalize_summary_markdown(content)
        if hasattr(self.summary_repo, "update_summary_content"):
            updated = await self.summary_repo.update_summary_content(
                user_id=user_id,
                summary_id=summary_id,
                content=clean_content,
            )
        else:
            existing = await self.summary_repo.get_summary(user_id=user_id, summary_id=summary_id)
            if existing is not None:
                existing.content = clean_content
                existing.is_edited = True
            updated = existing

        if not updated:
            raise SummaryNotFoundError(f"Summary {summary_id} not found.")

        linked_chapter_id = getattr(updated, "chapter_id", None)
        if (
            linked_chapter_id is not None
            and self.chapter_repo is not None
            and getattr(updated, "scope_mode", None) == "chapter_current"
        ):
            chapter = await self.chapter_repo.get_by_id(
                chapter_id=linked_chapter_id,
                user_id=user_id,
            )
            if chapter is not None:
                await self.chapter_repo.update_chapter_summary(
                    chapter=chapter,
                    content=clean_content,
                    short_description=self._build_plain_preview(clean_content)
                    or chapter.short_description,
                )

        return SummaryDTO.from_orm(updated)


# ---------------------------------------------------------------------------
# Dependency Provider
# ---------------------------------------------------------------------------


async def get_summary_service(
    summary_repo: Annotated[SummaryRepository, Depends(get_summary_repo)],
    document_repo: Annotated[DocumentRepository, Depends(get_document_repo)],
    chunk_repo: Annotated[DocumentChunkRepository, Depends(get_chunk_repo)],
    job_repo: Annotated[JobRepository, Depends(get_job_repo)],
    gemini_adapter: Annotated[GeminiAdapter, Depends(get_gemini_adapter)],
    usage_logger: Annotated[AIUsageLogger, Depends(get_ai_usage_logger)],
    quota_service: Annotated[AIQuotaService, Depends(get_quota_service)],
    sanitizer: Annotated[PromptSanitizer, Depends(get_prompt_sanitizer)],
    confidence_service: Annotated[ConfidenceService, Depends(get_confidence_service)],
) -> SummaryService:
    """FastAPI dependency provider for SummaryService (derives secondary repos from existing session)."""
    db_session = getattr(summary_repo, "session", None)
    chapter_repo = ChapterRepository(db_session) if db_session is not None else None
    course_repo = CourseRepository(db_session) if db_session is not None else None
    return SummaryService(
        summary_repo=summary_repo,
        document_repo=document_repo,
        chunk_repo=chunk_repo,
        job_repo=job_repo,
        gemini_adapter=gemini_adapter,
        usage_logger=usage_logger,
        quota_service=quota_service,
        sanitizer=sanitizer,
        chapter_repo=chapter_repo,
        course_repo=course_repo,
        confidence_service=confidence_service,
    )
