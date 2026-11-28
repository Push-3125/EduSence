"""Document Summarization Service (YC 1, YC 4, YC 5).

Adheres strictly to EduSense Invariants:
- Invariant 2: Service coordinates domain logic between repositories and providers.
- Invariant 4: Calls LLM only through GeminiAdapter.
- Invariant 6: Strict tenant isolation (retrieval and summaries strictly scoped by user_id).
- Invariant 7: Atomic quota reservation and fail-closed manager before LLM calls.
- Invariant 8 & 9: Long AI tasks track status in PostgreSQL background_jobs table.
- Invariant 13: Untrusted context isolated within boundary fences via PromptSanitizer.

YC 4 Rules:
- Full-document one-shot summarization is removed.
- Fixed output format: Detailed + Exam/Test Review Focus (no length/style selectors).
- Exactly 3 scope modes: `chapter_current`, `chapter_cluster`, `document_outline`.
"""

from __future__ import annotations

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
from app.providers.ai_gateway import ai_routing_scope
from app.providers.gemini_adapter import GeminiAdapter, get_gemini_adapter
from app.providers.usage_logger import AIUsageLogger, get_ai_usage_logger
from app.repositories.chapter_repo import ChapterRepository, CourseChapter, get_chapter_repo
from app.repositories.chunk_repo import DocumentChunkRepository, get_chunk_repo
from app.repositories.clo_repo import CLORepository, CourseCLO, get_clo_repo
from app.repositories.document_repo import DocumentRepository, get_document_repo
from app.repositories.job_repo import BackgroundJob, JobRepository, get_job_repo
from app.repositories.summary_repo import (
    DocumentSummary,
    SummaryRepository,
    get_summary_repo,
)
from app.services.clo_service import (
    NO_CLO_PROMPT_GUARD,
    format_chapter_clo_prompt_block,
    sanitize_summary_clo_tags,
)
from app.services.quota_service import (
    AIQuotaService,
    QuotaExceededError,
    QuotaServiceUnavailableError,
    get_quota_service,
)
from app.services.sanitizer import PromptSanitizer, get_prompt_sanitizer
from app.services.token_budget_service import (
    TokenBudgetService,
    TokenBudgetUnavailableError,
    count_tokens,
    get_token_budget_service,
)

logger = logging.getLogger("edusense.services.summaries")

__all__ = [
    "FIXED_EXAM_REVIEW_SYSTEM_INSTRUCTION",
    "VALID_SUMMARY_SCOPE_MODES",
    "VALID_SUMMARY_TYPES",
    "DocumentNotFoundError",
    "EmptyDocumentError",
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
    "SummaryValidationError",
    "get_summary_service",
]

VALID_SUMMARY_SCOPE_MODES: set[str] = {
    "chapter_current",
    "chapter_cluster",
    "document_outline",
}
# Kept for schema compatibility; all new generations use fixed 'detailed' exam-review format.
VALID_SUMMARY_TYPES: set[str] = {"detailed"}

_OUTLINE_HEADING_RE = re.compile(
    r"^(?:#{1,4}\s+|chương\s+\d+|chapter\s+\d+|phần\s+\d+|part\s+\d+|mục\s+lục|table\s+of\s+contents|\d+\.\s+\S)",
    re.IGNORECASE | re.MULTILINE,
)

FIXED_EXAM_REVIEW_SYSTEM_INSTRUCTION: str = (
    "Bạn là chuyên gia sư phạm của hệ thống EduSense. "
    "Đầu ra PHẢI tuân theo định dạng cố định duy nhất: **Chi tiết + Trọng tâm ôn tập (thi, kiểm tra)**.\n"
    "Cấu trúc bắt buộc bằng Markdown chuẩn học thuật:\n"
    "1. **Khái niệm & Định nghĩa cốt lõi**: Giải thích đầy đủ, chính xác các thuật ngữ, định lý, nguyên lý trọng tâm.\n"
    "2. **Cơ chế, Quy trình & Công thức / Ví dụ minh họa**: Phân tích sâu bản chất, cách vận dụng và ví dụ điển hình.\n"
    "3. **Trọng tâm ôn thi & Điểm dễ nhầm lẫn**: Chỉ rõ các bẫy thường gặp, so sánh phân biệt khái niệm dễ lẫn và dạng câu hỏi kiểm tra hay xuất hiện.\n"
    "4. **Tóm lược ghi nhớ nhanh**: Danh sách ý chốt ngắn gọn để ôn lại trước giờ thi.\n"
    "TUYỆT ĐỐI KHÔNG nhắc lại thông tin hành chính (mã môn, tín chỉ, nhà xuất bản, tỷ lệ điểm chuyên cần).\n\n"
    f"{AI_OUTPUT_FORMAT_INSTRUCTIONS}"
)

SCOPE_PROMPTS: dict[str, str] = {
    "chapter_current": (
        "Phạm vi: Tóm tắt **chương hiện tại** dựa hoàn toàn vào các đoạn nội dung của chương này. "
        "Trình bày đầy đủ chiều sâu kiến thức để học viên ôn thi hiệu quả."
    ),
    "chapter_cluster": (
        "Phạm vi: **Tổng hợp cụm chương đã học** từ các bản tóm tắt chương sẵn có (ưu tiên nội dung học viên đã chỉnh sửa tay). "
        "Liên kết mạch kiến thức xuyên suốt giữa các chương, hệ thống hóa so sánh và trọng tâm thi tổng hợp."
    ),
    "document_outline": (
        "Phạm vi: **Tổng quan khung tài liệu** dựa trên mục lục, tiêu đề và đoạn mở đầu. "
        "Dựng bản đồ kiến thức tổng thể, lộ trình các chương và trọng tâm cần nắm của học phần."
    ),
}


# ---------------------------------------------------------------------------
# Domain Exceptions
# ---------------------------------------------------------------------------


class SummaryServiceError(Exception):
    """Base exception for summarization service errors."""


class DocumentNotFoundError(SummaryServiceError):
    """Raised when target document does not exist or user lacks ownership."""


class InvalidSummaryScopeError(SummaryServiceError):
    """Raised when provided summary_scope_mode is not supported (e.g. full_document)."""


class InvalidSummaryTypeError(InvalidSummaryScopeError):
    """Alias preserved for backward compatibility."""


class EmptyDocumentError(SummaryServiceError):
    """Raised when target scope has no text content available."""


class SummaryNotFoundError(SummaryServiceError):
    """Raised when requested summary does not exist or user lacks ownership."""


class SummaryValidationError(SummaryServiceError):
    """Raised when summary update content is empty or invalid."""


class JobNotFoundError(SummaryServiceError):
    """Raised when requested background job does not exist or user lacks ownership."""


# ---------------------------------------------------------------------------
# Domain Data Transfer Objects (DTOs)
# ---------------------------------------------------------------------------


class SummaryDTO(BaseModel):
    """Data Transfer Object representing a document summary."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_id: uuid.UUID
    user_id: uuid.UUID
    summary_type: str = "detailed"
    summary_scope_mode: str = "document_outline"
    content: str
    is_edited: bool = False
    clo_ids: list[str] = Field(default_factory=list)
    clo_codes: list[str] = Field(default_factory=list)
    model_name: str | None = None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_orm(
        cls,
        summary: DocumentSummary,
        *,
        clo_codes: list[str] | None = None,
    ) -> SummaryDTO:
        """Create SummaryDTO from SQLAlchemy DocumentSummary model."""
        raw_clo_ids = getattr(summary, "clo_ids", None)
        resolved_clo_ids = [str(cid) for cid in raw_clo_ids] if isinstance(raw_clo_ids, list) else []
        raw_scope = getattr(summary, "summary_scope_mode", None)
        resolved_scope = (
            raw_scope
            if isinstance(raw_scope, str) and raw_scope in VALID_SUMMARY_SCOPE_MODES
            else "document_outline"
        )
        return cls(
            id=summary.id,
            document_id=summary.document_id,
            user_id=summary.user_id,
            summary_type=summary.summary_type,
            summary_scope_mode=resolved_scope,
            content=summary.content,
            is_edited=bool(getattr(summary, "is_edited", False) or False),
            clo_ids=resolved_clo_ids,
            clo_codes=list(clo_codes) if clo_codes is not None else [],
            model_name=summary.model_name,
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
    completed_batches: int = 0
    total_batches: int = 0
    current_stage: str = "queued"
    result_payload: dict[str, Any] | None = None
    error_code: str | None = None
    error_message: str | None = None
    queued_at: datetime | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None

    @classmethod
    def from_orm(cls, job: BackgroundJob) -> JobDTO:
        """Create JobDTO from SQLAlchemy BackgroundJob model."""
        payload = job.result_payload or {}
        completed_batches = int(payload.get("completed_batches", 0) or 0)
        total_batches = int(payload.get("total_batches", 0) or 0)
        default_stage = (
            "completed"
            if job.api_status == "completed"
            else "failed"
            if job.api_status == "failed"
            else "processing"
            if job.api_status == "running"
            else "queued"
        )
        current_stage = str(payload.get("current_stage") or default_stage)
        return cls(
            id=job.id,
            user_id=job.user_id,
            job_type=job.job_type,
            status=job.api_status,
            progress_percent=job.progress_percent,
            completed_batches=completed_batches,
            total_batches=total_batches,
            current_stage=current_stage,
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


def extract_outline_chunks(chunks: list[Any], max_chunks: int = 15) -> list[str]:
    """Select ONLY opening/TOC/heading chunks for `document_outline` mode (never full document)."""
    if not chunks:
        return []
    selected: list[str] = []
    seen_indices: set[int] = set()

    # 1. Opening chunks (TOC / introduction)
    for idx, ch in enumerate(chunks[:4]):
        text_val = (getattr(ch, "content", None) or "").strip()
        if text_val:
            selected.append(text_val[:1000])
            seen_indices.add(idx)

    # 2. Heading / chapter-boundary chunks from the remainder
    for idx, ch in enumerate(chunks[4:], start=4):
        if len(selected) >= max_chunks:
            break
        text_val = (getattr(ch, "content", None) or "").strip()
        if not text_val or idx in seen_indices:
            continue
        if _OUTLINE_HEADING_RE.search(text_val):
            selected.append(text_val[:600])
            seen_indices.add(idx)

    return selected


class SummaryService:
    """Service orchestrating progress-scoped summarization and inline editing."""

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
        clo_repo: CLORepository | None = None,
        token_budget_service: TokenBudgetService | None = None,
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
        self.clo_repo = clo_repo
        self.token_budget_service = token_budget_service

    @staticmethod
    def _validate_scope_mode(summary_scope_mode: str) -> str:
        clean_mode = (summary_scope_mode or "").strip().lower()
        if clean_mode not in VALID_SUMMARY_SCOPE_MODES:
            raise InvalidSummaryScopeError(
                f"Chế độ tóm tắt '{summary_scope_mode}' không hợp lệ. "
                f"Hệ thống đã bỏ tóm tắt toàn bộ tài liệu; chỉ hỗ trợ: {', '.join(sorted(VALID_SUMMARY_SCOPE_MODES))}."
            )
        return clean_mode

    async def _resolve_clo_codes(
        self,
        user_id: uuid.UUID,
        clo_ids: list[str] | None,
    ) -> list[str]:
        if not clo_ids or self.clo_repo is None:
            return []
        parsed_ids: list[uuid.UUID] = []
        for raw in clo_ids:
            try:
                parsed_ids.append(uuid.UUID(str(raw)))
            except ValueError:
                continue
        if not parsed_ids:
            return []
        clos = await self.clo_repo.list_by_ids(clo_ids=parsed_ids, user_id=user_id)
        return [c.code for c in clos]

    async def _get_doc_chunks(self, document_id: uuid.UUID) -> list[Any]:
        if isinstance(self.chunk_repo, DocumentChunkRepository):
            return await self.chunk_repo.get_text_chunks_by_document(document_id)
        return await self.chunk_repo.get_chunks_by_document(document_id)

    async def _collect_scope_contexts_and_clos(
        self,
        *,
        user_id: uuid.UUID,
        document: Any,
        scope_mode: str,
        chapter_id: uuid.UUID | None = None,
        chapter_ids: list[uuid.UUID] | None = None,
    ) -> tuple[list[str], list[CourseCLO]]:
        """Collect context strictly for the requested progress scope and ONLY mapped chapter CLOs."""
        scoped_clos: list[CourseCLO] = []

        if scope_mode == "document_outline":
            chunks = await self._get_doc_chunks(document.id)
            contexts = extract_outline_chunks(chunks)
            return contexts, scoped_clos

        if scope_mode == "chapter_current":
            target_chapter: CourseChapter | None = None
            if self.chapter_repo is not None:
                if chapter_id is not None:
                    target_chapter = await self.chapter_repo.get_by_id(
                        chapter_id=chapter_id,
                        user_id=user_id,
                    )
                else:
                    doc_chapters = await self.chapter_repo.list_by_source_document(
                        source_document_id=document.id,
                        user_id=user_id,
                    )
                    target_chapter = doc_chapters[0] if doc_chapters else None

            if target_chapter is not None:
                if self.clo_repo is not None:
                    scoped_clos = await self.clo_repo.list_clos_for_chapter(
                        chapter_id=target_chapter.id,
                        user_id=user_id,
                    )
                ch_chunks: list[Any] = []
                if hasattr(self.chunk_repo, "get_text_chunks_by_chapter"):
                    ch_chunks = await self.chunk_repo.get_text_chunks_by_chapter(
                        user_id=user_id,
                        chapter_id=target_chapter.id,
                    )
                if not ch_chunks:
                    doc_chunks = await self._get_doc_chunks(document.id)
                    lo = target_chapter.start_chunk_index
                    hi = target_chapter.end_chunk_index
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
                contexts = [
                    c.content.strip()
                    for c in ch_chunks
                    if getattr(c, "content", None) and c.content.strip()
                ]
                return contexts, scoped_clos

            # Fallback when document has not been split into CourseChapter yet (single lecture doc)
            chunks = await self._get_doc_chunks(document.id)
            contexts = [
                c.content.strip()
                for c in chunks
                if getattr(c, "content", None) and c.content.strip()
            ]
            return contexts, scoped_clos

        # scope_mode == "chapter_cluster": reuse existing chapter summaries ONLY (no raw PDF reads)
        target_chapters: list[CourseChapter] = []
        if self.chapter_repo is not None:
            if chapter_ids:
                for cid in chapter_ids:
                    ch = await self.chapter_repo.get_by_id(chapter_id=cid, user_id=user_id)
                    if ch is not None:
                        target_chapters.append(ch)
            elif getattr(document, "course_id", None) is not None:
                all_ch = await self.chapter_repo.list_by_course(
                    course_id=document.course_id,
                    user_id=user_id,
                )
                target_chapters = [ch for ch in all_ch if (ch.detailed_summary or "").strip()]
            else:
                doc_ch = await self.chapter_repo.list_by_source_document(
                    source_document_id=document.id,
                    user_id=user_id,
                )
                target_chapters = [ch for ch in doc_ch if (ch.detailed_summary or "").strip()]

        if not target_chapters:
            raise EmptyDocumentError(
                "Chưa có bản tóm tắt chương nào sẵn có để tổng hợp cụm chương."
            )

        # Prioritize edited summaries and build cluster contexts without touching raw PDF chunks
        ordered_chapters = sorted(
            target_chapters,
            key=lambda ch: (not bool(getattr(ch, "is_edited", False)), ch.chapter_index),
        )
        contexts = []
        for ch in ordered_chapters:
            summary_body = (ch.detailed_summary or ch.short_description or "").strip()
            if not summary_body:
                continue
            edited_tag = " [Bản đã chỉnh sửa tay - Ưu tiên]" if getattr(ch, "is_edited", False) else ""
            contexts.append(f"### Chương {ch.chapter_index}: {ch.title}{edited_tag}\n{summary_body}")

        if self.clo_repo is not None:
            grouped = await self.clo_repo.list_clos_for_chapters(
                chapter_ids=[ch.id for ch in ordered_chapters],
                user_id=user_id,
            )
            seen_clo: set[uuid.UUID] = set()
            for ch in ordered_chapters:
                for clo in grouped.get(ch.id, []):
                    if clo.id not in seen_clo:
                        seen_clo.add(clo.id)
                        scoped_clos.append(clo)

        return contexts, scoped_clos

    async def generate_summary(
        self,
        user_id: uuid.UUID,
        document_id: uuid.UUID,
        summary_scope_mode: str = "chapter_current",
        chapter_id: uuid.UUID | None = None,
        chapter_ids: list[uuid.UUID] | None = None,
        plan_code: str = "free",
    ) -> SummaryDTO:
        """Generate a progress-scoped exam-focused summary synchronously with quota reservation."""
        clean_scope = self._validate_scope_mode(summary_scope_mode)

        # 1. Enforce strict document ownership
        doc = await self.document_repo.get_by_id_and_user(document_id, user_id)
        if not doc:
            raise DocumentNotFoundError(
                f"Document {document_id} not found or access denied for user {user_id}."
            )

        # 2. Collect contexts strictly for chosen scope & chapter-scoped CLOs
        valid_contexts, scoped_clos = await self._collect_scope_contexts_and_clos(
            user_id=user_id,
            document=doc,
            scope_mode=clean_scope,
            chapter_id=chapter_id,
            chapter_ids=chapter_ids,
        )
        if not valid_contexts:
            raise EmptyDocumentError(
                f"Document {document_id} has no text content available for scope '{clean_scope}'."
            )

        # 3. Build isolated prompt with boundary fences (Invariant 13)
        clo_block = format_chapter_clo_prompt_block(scoped_clos)
        system_base = (
            f"{FIXED_EXAM_REVIEW_SYSTEM_INSTRUCTION}\n\n"
            f"{SCOPE_PROMPTS[clean_scope]}\n\n"
            + (clo_block if clo_block else NO_CLO_PROMPT_GUARD)
        )
        isolated_prompt = self.sanitizer.build_isolated_prompt(
            system_base=system_base,
            user_query=(
                f"Hãy tóm tắt theo chế độ '{clean_scope}' với định dạng cố định "
                f"Chi tiết + Trọng tâm ôn tập (thi, kiểm tra)."
            ),
            retrieved_contexts=valid_contexts,
        )

        # 4. Atomic quota reservation with auto-refund on failure (Invariant 7) + YC 3 budget routing
        route_to_ollama = False
        budget_reason: str = "none"
        if (
            self.token_budget_service is not None
            and getattr(self.token_budget_service, "_redis", None) is not None
        ):
            est_tokens = max(
                200,
                count_tokens(isolated_prompt.system_instruction)
                + count_tokens(isolated_prompt.user_content),
            )
            try:
                decision = await self.token_budget_service.check_and_reserve_daily_tokens(
                    user_id=user_id,
                    estimated_tokens=est_tokens,
                    plan_code=plan_code,
                )
                if decision.route_to_ollama:
                    route_to_ollama = True
                    budget_reason = "budget_exceeded"
            except TokenBudgetUnavailableError:
                pass

        start_time = time.monotonic()
        async with self.quota_service.reserve(user_id=user_id, plan_code=plan_code):
            with ai_routing_scope(
                route_to_ollama=route_to_ollama,
                fallback_reason="budget_exceeded" if budget_reason == "budget_exceeded" else "none",
            ):
                response = await self.gemini_adapter.agenerate_text(
                    prompt=isolated_prompt.user_content,
                    system_instruction=isolated_prompt.system_instruction,
                )

        latency_ms = int((time.monotonic() - start_time) * 1000)

        clo_id_strings = [str(c.id) for c in scoped_clos]
        clo_code_strings = [c.code for c in scoped_clos]

        # 5. Persist to document_summaries (fixed 'detailed' mode + scope + clo_ids)
        clean_summary_text = sanitize_summary_clo_tags(response.text, allowed_clos=scoped_clos)
        create_kwargs: dict[str, Any] = {
            "document_id": document_id,
            "user_id": user_id,
            "summary_type": "detailed",
            "content": clean_summary_text,
            "model_name": response.model,
            "is_edited": False,
            "clo_ids": clo_id_strings,
            "summary_scope_mode": clean_scope,
        }
        try:
            sig = inspect.signature(self.summary_repo.create_summary)
            if not any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()):
                create_kwargs = {k: v for k, v in create_kwargs.items() if k in sig.parameters}
        except (TypeError, ValueError):
            pass

        summary = await self.summary_repo.create_summary(**create_kwargs)

        # 6. Record telemetry (Invariant 4 & 7: no prompts logged)
        try:
            await self.usage_logger.log_ai_call(
                user_id=user_id,
                feature="summary",
                model_name=response.model,
                prompt_tokens=response.prompt_tokens,
                completion_tokens=response.completion_tokens,
                total_tokens=response.total_tokens,
                latency_ms=latency_ms,
                request_status="success",
                provider_used=getattr(response, "provider_used", None),
                fallback_reason=getattr(response, "fallback_reason", None),
            )
        except TypeError:
            await self.usage_logger.log_ai_call(
                user_id=user_id,
                feature="summary",
                model_name=response.model,
                prompt_tokens=response.prompt_tokens,
                completion_tokens=response.completion_tokens,
                total_tokens=response.total_tokens,
                latency_ms=latency_ms,
                request_status="success",
            )

        return SummaryDTO.from_orm(summary, clo_codes=clo_code_strings)

    async def create_async_summary_job(
        self,
        user_id: uuid.UUID,
        document_id: uuid.UUID,
        summary_scope_mode: str = "chapter_current",
        chapter_id: uuid.UUID | None = None,
        chapter_ids: list[uuid.UUID] | None = None,
        plan_code: str = "free",
    ) -> JobDTO:
        """Create a background job and dispatch Celery worker task for async summarization."""
        clean_scope = self._validate_scope_mode(summary_scope_mode)

        doc = await self.document_repo.get_by_id_and_user(document_id, user_id)
        if not doc:
            raise DocumentNotFoundError(
                f"Document {document_id} not found or access denied for user {user_id}."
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
                clean_scope,
                plan_code,
                str(chapter_id) if chapter_id else None,
                [str(cid) for cid in chapter_ids] if chapter_ids else None,
            )
        except Exception as exc:
            logger.warning("Celery dispatch exception (e.g. running in eager/test mode): %s", exc)

        return JobDTO.from_orm(job)

    async def update_summary_content(
        self,
        user_id: uuid.UUID,
        summary_id: uuid.UUID,
        content: str,
    ) -> SummaryDTO:
        """Overwrite a document summary directly and set is_edited=True (YC 1)."""
        cleaned = (content or "").strip()
        if not cleaned:
            raise SummaryValidationError("Nội dung tóm tắt không được để trống.")

        updated = await self.summary_repo.update_summary_content(
            user_id=user_id,
            summary_id=summary_id,
            content=content,
        )
        if not updated:
            raise SummaryNotFoundError(f"Summary {summary_id} not found.")

        clo_codes = await self._resolve_clo_codes(
            user_id=user_id,
            clo_ids=getattr(updated, "clo_ids", None),
        )
        return SummaryDTO.from_orm(updated, clo_codes=clo_codes)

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
        result: list[SummaryDTO] = []
        for s in summaries:
            codes = await self._resolve_clo_codes(
                user_id=user_id,
                clo_ids=getattr(s, "clo_ids", None),
            )
            result.append(SummaryDTO.from_orm(s, clo_codes=codes))
        return result

    async def get_summary(
        self,
        user_id: uuid.UUID,
        summary_id: uuid.UUID,
    ) -> SummaryDTO:
        """Fetch a specific summary by ID ensuring tenant ownership."""
        summary = await self.summary_repo.get_summary(user_id=user_id, summary_id=summary_id)
        if not summary:
            raise SummaryNotFoundError(f"Summary {summary_id} not found.")
        codes = await self._resolve_clo_codes(
            user_id=user_id,
            clo_ids=getattr(summary, "clo_ids", None),
        )
        return SummaryDTO.from_orm(summary, clo_codes=codes)

    async def delete_summary(
        self,
        user_id: uuid.UUID,
        summary_id: uuid.UUID,
    ) -> None:
        """Delete a summary ensuring tenant ownership."""
        deleted = await self.summary_repo.delete_summary(user_id=user_id, summary_id=summary_id)
        if not deleted:
            raise SummaryNotFoundError(f"Summary {summary_id} not found.")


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
    chapter_repo: Annotated[ChapterRepository, Depends(get_chapter_repo)],
    clo_repo: Annotated[CLORepository, Depends(get_clo_repo)],
    token_budget_service: Annotated[TokenBudgetService, Depends(get_token_budget_service)],
) -> SummaryService:
    """FastAPI dependency provider for SummaryService."""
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
        clo_repo=clo_repo,
        token_budget_service=token_budget_service,
    )
