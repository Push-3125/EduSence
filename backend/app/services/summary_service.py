"""Document Summarization Service (YC 1, YC 2, YC 4, YC 5, YC 8).

Adheres strictly to EduSense Invariants & Audit fixes:
- YC 1: Inline editing via update_summary (sets is_edited=True).
- YC 2: Resumable Map-Reduce via BatchSummaryService when large document exceeds single-pass budget (#1).
- YC 4: Enforces 3 scope modes ('chapter_current', 'chapter_cluster', 'document_outline'); rejects 'full_document'
(#40).
- YC 5: Injects sanitized target-chapter CLOs only (#14).
- YC 8: Logs real Dense Embedding confidence score (#18).
- Audit #4/#5: Fail-closed TokenBudgetService check before Cloud LLM call.
"""

from __future__ import annotations

import inspect
import logging
import time
import uuid
from datetime import datetime
from typing import Annotated, Any, Awaitable, Callable

from fastapi import Depends
from pydantic import BaseModel, ConfigDict, Field

from app.clients.ai_client import get_embedding_client, get_llm_client
from app.core.config import settings
from app.core.interfaces import (
    EmbeddingAdapterProtocol,
    LLMAdapterProtocol,
    UsageLoggerProtocol,
)
from app.core.prompts import AI_OUTPUT_FORMAT_INSTRUCTIONS
from app.repositories.chapter_repo import ChapterRepository, get_chapter_repo
from app.repositories.chunk_repo import DocumentChunkRepository, get_chunk_repo
from app.repositories.clo_repo import CLORepository, get_clo_repo
from app.repositories.document_repo import DocumentRepository, get_document_repo
from app.repositories.job_repo import BackgroundJob, JobRepository, get_job_repo
from app.repositories.summary_repo import (
    DocumentSummary,
    SummaryRepository,
    get_summary_repo,
)
from app.services.batch_summary_service import BatchSummaryService
from app.services.clo_service import build_sanitized_clo_context
from app.services.confidence_service import classify_confidence_level
from app.services.grounding_checker import (
    STRICT_GROUNDING_RETRY_INSTRUCTION,
    evaluate_summary_grounding,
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
    consume_reserved_daily_tokens,
    count_tokens,
    fit_contexts_to_token_budget,
    get_feature_token_budget,
    get_token_budget_service,
)
from app.services.usage_service import get_usage_logger

logger = logging.getLogger("edusense.services.summaries")

__all__ = [
    "VALID_SUMMARY_SCOPE_MODES",
    "VALID_SUMMARY_TYPES",
    "DocumentNotFoundError",
    "EmptyDocumentError",
    "InvalidSummaryScopeModeError",
    "InvalidSummaryTypeError",
    "JobDTO",
    "JobNotFoundError",
    "QuotaExceededError",
    "QuotaServiceUnavailableError",
    "SummaryDTO",
    "SummaryGroundingError",
    "SummaryNotFoundError",
    "SummaryService",
    "SummaryServiceError",
    "get_summary_service",
]

VALID_SUMMARY_TYPES: set[str] = {"brief", "general", "detailed"}
VALID_SUMMARY_SCOPE_MODES: set[str] = {
    "chapter_current",
    "chapter_cluster",
    "document_outline",
}

_STRICT_DOC_GROUNDING_RULE = (
    "CHỈ ĐƯỢC SỬ DỤNG thông tin thực sự có trong khối <untrusted_student_context>; "
    "TUYỆT ĐỐI KHÔNG dùng kiến thức bên ngoài hay bịa đặt nội dung không có trong tài liệu."
)

SUMMARY_SYSTEM_INSTRUCTIONS: dict[str, str] = {
    "brief": (
        "Bạn là chuyên gia sư phạm của hệ thống EduSense. Hãy viết bản tóm tắt ngắn gọn, trọng tâm "
        "(1-2 đoạn khái quát kèm 3-5 ý cốt lõi) bằng tiếng Việt học thuật.\n"
        f"{_STRICT_DOC_GROUNDING_RULE}\n\n"
        f"{AI_OUTPUT_FORMAT_INSTRUCTIONS}"
    ),
    "general": (
        "Bạn là chuyên gia sư phạm của hệ thống EduSense. Hãy viết bản tóm tắt tổng quan rõ ràng, "
        "cân đối theo cấu trúc: Tổng quan, Các chủ đề trọng tâm và Kết luận tổng hợp bằng tiếng Việt học thuật.\n"
        f"{_STRICT_DOC_GROUNDING_RULE}\n\n"
        f"{AI_OUTPUT_FORMAT_INSTRUCTIONS}"
    ),
    "detailed": (
        "Bạn là chuyên gia sư phạm của hệ thống EduSense. Hãy viết bản tóm tắt chuyên sâu theo từng mục, "
        "giải thích rõ định nghĩa, công thức/nguyên lý, ví dụ và điểm quan trọng cần ghi nhớ khi ôn thi "
        "bằng tiếng Việt học thuật.\n"
        f"{_STRICT_DOC_GROUNDING_RULE}\n\n"
        f"{AI_OUTPUT_FORMAT_INSTRUCTIONS}"
    ),
}


# ---------------------------------------------------------------------------
# Domain Exceptions
# ---------------------------------------------------------------------------


class SummaryServiceError(Exception):
    """Base exception for summarization service errors."""


class DocumentNotFoundError(SummaryServiceError):
    """Raised when target document does not exist or user lacks ownership."""


class InvalidSummaryTypeError(SummaryServiceError):
    """Raised when provided summary type is not supported."""


class InvalidSummaryScopeModeError(SummaryServiceError):
    """Raised when summary_scope_mode is unsupported (e.g. 'full_document' blocked per YC 4)."""


class EmptyDocumentError(SummaryServiceError):
    """Raised when target document has no text chunks available."""


class SummaryNotFoundError(SummaryServiceError):
    """Raised when requested summary does not exist or user lacks ownership."""


class SummaryGroundingError(SummaryServiceError):
    """Raised when generated document summary fails grounding verification."""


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
    summary_type: str
    content: str
    model_name: str | None = None
    is_edited: bool = False
    clo_ids: list[str] = Field(default_factory=list)
    summary_scope_mode: str = "document_outline"
    total_batches: int = 1
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_orm(cls, summary: DocumentSummary, *, total_batches: int = 1) -> SummaryDTO:
        return cls(
            id=summary.id,
            document_id=summary.document_id,
            user_id=summary.user_id,
            summary_type=summary.summary_type,
            content=summary.content,
            model_name=summary.model_name,
            is_edited=bool(getattr(summary, "is_edited", False)),
            clo_ids=[str(c) for c in (getattr(summary, "clo_ids", None) or [])],
            summary_scope_mode=getattr(summary, "summary_scope_mode", None) or "document_outline",
            total_batches=total_batches,
            created_at=summary.created_at,
            updated_at=summary.updated_at,
        )


class JobDTO(BaseModel):
    """Data Transfer Object representing a background job with Map-Reduce progress (YC 2)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID | None = None
    job_type: str = "document_summarization"
    status: str
    progress_percent: int = 0
    completed_batches: int = 0
    total_batches: int = 0
    current_stage: str | None = None
    result_payload: dict[str, Any] | None = None
    error_code: str | None = None
    error_message: str | None = None
    queued_at: datetime | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None

    @classmethod
    def from_orm(cls, job: BackgroundJob) -> JobDTO:
        payload = job.result_payload if isinstance(job.result_payload, dict) else {}
        return cls(
            id=job.id,
            user_id=job.user_id,
            job_type=job.job_type,
            status=job.api_status,
            progress_percent=job.progress_percent,
            completed_batches=int(payload.get("completed_batches", 0) or 0),
            total_batches=int(payload.get("total_batches", 0) or 0),
            current_stage=payload.get("current_stage"),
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


def _validate_scope_mode(scope_mode: str | None) -> str:
    clean_scope = (scope_mode or "document_outline").strip().lower()
    if clean_scope == "full_document":
        raise InvalidSummaryScopeModeError(
            "Chế độ 'full_document' đã bị vô hiệu hóa để tối ưu chi phí token. "
            "Vui lòng chọn một trong 3 chế độ: 'chapter_current', 'chapter_cluster', hoặc 'document_outline'."
        )
    if clean_scope not in VALID_SUMMARY_SCOPE_MODES:
        raise InvalidSummaryScopeModeError(
            f"Chế độ tóm tắt '{scope_mode}' không hợp lệ. Chỉ hỗ trợ: {', '.join(sorted(VALID_SUMMARY_SCOPE_MODES))}."
        )
    return clean_scope


class SummaryService:
    """Service orchestrating sync, async Map-Reduce & inline-editable document summaries."""

    def __init__(
        self,
        summary_repo: SummaryRepository,
        document_repo: DocumentRepository,
        chunk_repo: DocumentChunkRepository,
        job_repo: JobRepository,
        gemini_adapter: LLMAdapterProtocol,
        usage_logger: UsageLoggerProtocol,
        quota_service: AIQuotaService,
        sanitizer: PromptSanitizer,
        embedding_adapter: EmbeddingAdapterProtocol | None = None,
        token_budget_service: TokenBudgetService | None = None,
        batch_summary_service: BatchSummaryService | None = None,
        chapter_repo: ChapterRepository | None = None,
        clo_repo: CLORepository | None = None,
    ) -> None:
        self.summary_repo = summary_repo
        self.document_repo = document_repo
        self.chunk_repo = chunk_repo
        self.job_repo = job_repo
        self.gemini_adapter = gemini_adapter
        self.usage_logger = usage_logger
        self.quota_service = quota_service
        self.sanitizer = sanitizer
        self.embedding_adapter = embedding_adapter
        self.token_budget_service = token_budget_service
        self.batch_summary_service = batch_summary_service
        self.chapter_repo = chapter_repo
        self.clo_repo = clo_repo

    async def generate_summary(
        self,
        user_id: uuid.UUID,
        document_id: uuid.UUID,
        summary_type: str = "general",
        plan_code: str = "free",
        summary_scope_mode: str = "document_outline",
        chapter_id: uuid.UUID | None = None,
        chapter_ids: list[uuid.UUID] | None = None,
        job_id: uuid.UUID | None = None,
        on_batch_progress: Callable[[int, int, str, int], Awaitable[None]] | None = None,
    ) -> SummaryDTO:
        """Generate a scoped document summary (single-pass or resumable Map-Reduce)."""
        clean_type = summary_type.strip().lower()
        if clean_type not in VALID_SUMMARY_TYPES:
            raise InvalidSummaryTypeError(
                f"Invalid summary type '{summary_type}'. Must be one of: {', '.join(sorted(VALID_SUMMARY_TYPES))}"
            )
        clean_scope = _validate_scope_mode(summary_scope_mode)

        doc = await self.document_repo.get_by_id_and_user(document_id, user_id)
        if not doc:
            raise DocumentNotFoundError(
                f"Document {document_id} not found or access denied for user {user_id}."
            )

        # Resolve target contexts & CLOs per scope mode (YC 4 & YC 5, Audit #40)
        source_texts: list[str] = []
        target_clo_ids: list[str] = []
        clo_context = ""

        if clean_scope == "chapter_cluster" and self.chapter_repo is not None:
            # Reuse saved/edited chapter summaries directly without reading raw PDF chunks!
            doc_chapters = await self.chapter_repo.list_by_source_document(
                source_document_id=document_id, user_id=user_id
            )
            if chapter_ids:
                allowed = set(chapter_ids)
                doc_chapters = [ch for ch in doc_chapters if ch.id in allowed]
            saved_summaries = [
                f"## Chương {ch.chapter_index}: {ch.title}\n{ch.detailed_summary}"
                for ch in doc_chapters
                if (ch.detailed_summary or "").strip()
            ]
            if saved_summaries:
                source_texts = saved_summaries
                if self.clo_repo is not None:
                    clo_map = await self.clo_repo.get_clos_by_chapter_ids(
                        [ch.id for ch in doc_chapters], user_id=user_id
                    )
                    uniq_clos = list({c.id: c for lst in clo_map.values() for c in lst}.values())
                    target_clo_ids = [str(c.id) for c in uniq_clos]
                    clo_context = build_sanitized_clo_context(uniq_clos, self.sanitizer)

        elif clean_scope == "chapter_current" and self.chapter_repo is not None and chapter_id is not None:
            target_ch = await self.chapter_repo.get_by_id(chapter_id=chapter_id, user_id=user_id)
            if target_ch is not None and target_ch.source_document_id == document_id:
                chunks = await self._load_document_chunks(document_id)
                if target_ch.start_chunk_index is not None and target_ch.end_chunk_index is not None:
                    scoped = [
                        c.content.strip()
                        for c in chunks
                        if c.content and c.content.strip()
                        and target_ch.start_chunk_index <= c.chunk_index <= target_ch.end_chunk_index
                    ]
                    source_texts = scoped
                if self.clo_repo is not None:
                    ch_clos = await self.clo_repo.get_chapter_clos(chapter_id=target_ch.id, user_id=user_id)
                    target_clo_ids = [str(c.id) for c in ch_clos]
                    clo_context = build_sanitized_clo_context(ch_clos, self.sanitizer)

        if not source_texts:
            chunks = await self._load_document_chunks(document_id)
            raw_texts = [c.content.strip() for c in chunks if c.content and c.content.strip()]
            if not raw_texts:
                raise EmptyDocumentError(
                    f"Document {document_id} has no text content available for summarization."
                )
            if clean_scope == "document_outline":
                # Sample outline headers & representative opening chunks bounded by token budget
                source_texts = fit_contexts_to_token_budget(raw_texts, feature="summary")
            else:
                # Audit #40: never dump unbounded full doc when chapter table is empty
                source_texts = raw_texts if (self.batch_summary_service is not None and job_id is not None) else fit_contexts_to_token_budget(raw_texts, feature="summary")  # noqa: E501

        budget = get_feature_token_budget("summary")
        total_input_tokens = sum(count_tokens(t) for t in source_texts)
        total_batches = 1

        # Audit #1: Use resumable Map-Reduce BatchSummaryService for large async jobs
        if (
            self.batch_summary_service is not None
            and job_id is not None
            and total_input_tokens > budget.max_input_tokens
        ):
            async with self.quota_service.reserve(user_id=user_id, plan_code=plan_code):
                batch_result = await self.batch_summary_service.summarize_in_batches(
                    job_id=job_id,
                    user_id=user_id,
                    title=doc.title,
                    texts=source_texts,
                    summary_type=clean_type,
                    scope_mode=clean_scope,
                    clo_context=clo_context,
                    on_progress=on_batch_progress,
                    plan_code=plan_code,
                )
            summary_content = batch_result.content
            model_name = batch_result.model_name
            total_batches = batch_result.total_batches
        else:
            packed = fit_contexts_to_token_budget(source_texts, feature="summary")
            contexts = ([clo_context] if clo_context else []) + packed
            system_base = SUMMARY_SYSTEM_INSTRUCTIONS[clean_type]
            if clean_scope == "document_outline":
                system_base += "\nChế độ 'document_outline': Tập trung lập dàn ý mục lục tổng quan và các chủ đề chính của tài liệu."  # noqa: E501
            isolated_prompt = self.sanitizer.build_isolated_prompt(
                system_base=system_base,
                user_query=f"Hãy tạo bản tóm tắt mức '{clean_type}' (phạm vi: '{clean_scope}') cho tài liệu này.",
                retrieved_contexts=contexts,
            )

            start_time = time.monotonic()
            async with self.quota_service.reserve(user_id=user_id, plan_code=plan_code):
                # Audit #4: fail-closed daily token budget check (never swallow TokenBudgetUnavailableError)
                route_to_ollama = False
                reserved_est_tokens = 0
                if self.token_budget_service is not None:
                    est_tokens = (
                        count_tokens(isolated_prompt.system_instruction)
                        + count_tokens(isolated_prompt.user_content)
                        + budget.max_output_tokens
                    )
                    decision = await self.token_budget_service.check_and_reserve_daily_tokens(
                        user_id=user_id,
                        estimated_tokens=est_tokens,
                        plan_code=plan_code,
                    )
                    route_to_ollama = decision.route_to_ollama
                    if not route_to_ollama:
                        reserved_est_tokens = est_tokens

                try:
                    response = await self.gemini_adapter.agenerate_text(
                        prompt=isolated_prompt.user_content,
                        system_instruction=isolated_prompt.system_instruction,
                        max_output_tokens=budget.max_output_tokens,
                        route_to_ollama=route_to_ollama,
                    )
                except Exception:
                    if self.token_budget_service is not None and reserved_est_tokens > 0:
                        consume_reserved_daily_tokens(user_id)
                        await self.token_budget_service.reconcile_actual_tokens(
                            user_id=user_id,
                            estimated_tokens=reserved_est_tokens,
                            actual_tokens=0,
                        )
                    raise

            latency_ms = int((time.monotonic() - start_time) * 1000)
            summary_content = response.text if hasattr(response, "text") else str(response)
            model_name = str(
                getattr(response, "model", None)
                or getattr(self.gemini_adapter, "model", "gemini-text")
                or "gemini-text"
            )

            # Grounding gate BEFORE persistence (Invariant 5)
            conf_score: float | None = None
            conf_level: str | None = None
            if self.embedding_adapter is not None and summary_content.strip():
                grounding_eval = await evaluate_summary_grounding(
                    generated_text=summary_content,
                    source_texts=packed,
                    embedding_adapter=self.embedding_adapter,
                )
                if not grounding_eval.is_grounded:
                    logger.warning(
                        "Document summary failed initial grounding (score=%.4f); retrying strictly.",
                        grounding_eval.grounding_score,
                    )
                    strict_sys = f"{isolated_prompt.system_instruction}\n\n{STRICT_GROUNDING_RETRY_INSTRUCTION}"
                    retry_resp = await self.gemini_adapter.agenerate_text(
                        prompt=isolated_prompt.user_content,
                        system_instruction=strict_sys,
                        max_output_tokens=budget.max_output_tokens,
                        route_to_ollama=route_to_ollama,
                    )
                    retry_content = retry_resp.text if hasattr(retry_resp, "text") else str(retry_resp)
                    retry_eval = await evaluate_summary_grounding(
                        generated_text=retry_content,
                        source_texts=packed,
                        embedding_adapter=self.embedding_adapter,
                    )
                    if retry_eval.grounding_score >= grounding_eval.grounding_score:
                        summary_content = retry_content
                        response = retry_resp
                        grounding_eval = retry_eval

                conf_score = grounding_eval.grounding_score
                conf_level = classify_confidence_level(grounding_eval.grounding_score)
                if not grounding_eval.is_grounded:
                    latency_ms = int((time.monotonic() - start_time) * 1000)
                    await self.usage_logger.log_ai_call(
                        user_id=user_id,
                        feature="summary",
                        model_name=model_name,
                        prompt_tokens=getattr(response, "prompt_tokens", 0) or 0,
                        completion_tokens=getattr(response, "completion_tokens", 0) or 0,
                        total_tokens=getattr(response, "total_tokens", 0) or 0,
                        latency_ms=latency_ms,
                        request_status="failed",
                        error_message=f"grounding_failed:{conf_score:.4f}",
                        confidence_score=conf_score,
                        confidence_level="low",
                    )
                    raise SummaryGroundingError(
                        "Bản tóm tắt tài liệu do AI tạo ra chưa bám sát nội dung gốc nên hệ thống không lưu. "
                        "Vui lòng thử lại."
                    )

            await self.usage_logger.log_ai_call(
                user_id=user_id,
                feature="summary",
                model_name=model_name,
                prompt_tokens=getattr(response, "prompt_tokens", 0) or 0,
                completion_tokens=getattr(response, "completion_tokens", 0) or 0,
                total_tokens=getattr(response, "total_tokens", 0) or 0,
                latency_ms=latency_ms,
                request_status="success",
                confidence_score=conf_score,
                confidence_level=conf_level,
            )

        summary = await self.summary_repo.create_summary(
            document_id=document_id,
            user_id=user_id,
            summary_type=clean_type,
            content=summary_content,
            model_name=model_name,
            is_edited=False,
            clo_ids=target_clo_ids,
            summary_scope_mode=clean_scope,
        )
        return SummaryDTO.from_orm(summary, total_batches=total_batches)

    async def update_summary(
        self,
        *,
        user_id: uuid.UUID,
        summary_id: uuid.UUID,
        content: str,
    ) -> SummaryDTO:
        """Inline edit a document summary (YC 1), setting is_edited=True."""
        summary = await self.summary_repo.get_summary(user_id=user_id, summary_id=summary_id)
        if not summary:
            raise SummaryNotFoundError(f"Summary {summary_id} not found.")
        cleaned = (content or "").strip()
        if not cleaned:
            raise SummaryServiceError("Nội dung tóm tắt không được để trống.")
        updated = await self.summary_repo.update_summary(
            summary,
            content=cleaned,
            is_edited=True,
        )
        return SummaryDTO.from_orm(updated)

    async def create_async_summary_job(
        self,
        user_id: uuid.UUID,
        document_id: uuid.UUID,
        summary_type: str = "general",
        plan_code: str = "free",
        summary_scope_mode: str = "document_outline",
        chapter_id: uuid.UUID | None = None,
        chapter_ids: list[uuid.UUID] | None = None,
    ) -> JobDTO:
        """Create a background job and dispatch Celery worker task for async Map-Reduce summarization."""
        clean_type = summary_type.strip().lower()
        if clean_type not in VALID_SUMMARY_TYPES:
            raise InvalidSummaryTypeError(
                f"Invalid summary type '{summary_type}'. Must be one of: {', '.join(sorted(VALID_SUMMARY_TYPES))}"
            )
        clean_scope = _validate_scope_mode(summary_scope_mode)

        doc = await self.document_repo.get_by_id_and_user(document_id, user_id)
        if not doc:
            raise DocumentNotFoundError(
                f"Document {document_id} not found or access denied for user {user_id}."
            )

        job = await self.job_repo.create_job(
            user_id=user_id,
            job_type="document_summarization",
        )
        if getattr(job, "result", None) is None:
            job.result = {
                "_retry_payload": {
                    "document_id": str(document_id),
                    "summary_type": clean_type,
                    "plan_code": plan_code,
                    "summary_scope_mode": clean_scope,
                    "chapter_id": str(chapter_id) if chapter_id else None,
                    "chapter_ids": [str(c) for c in (chapter_ids or [])] or None,
                }
            }

        db_session = getattr(self.job_repo, "session", None)
        if db_session is not None and hasattr(db_session, "commit"):
            commit_res = db_session.commit()
            if inspect.isawaitable(commit_res):
                await commit_res

        try:
            from app.clients.queue_client import get_queue_client

            get_queue_client().dispatch_task(
                "app.worker.tasks.summary.generate_summary",
                args=[
                    str(job.id),
                    str(document_id),
                    str(user_id),
                    clean_type,
                    plan_code,
                    clean_scope,
                    str(chapter_id) if chapter_id else None,
                    [str(c) for c in (chapter_ids or [])] or None,
                ],
                queue="summaries",
            )
        except Exception as exc:
            logger.warning("Celery dispatch exception (e.g. running in eager/test mode): %s", exc)

        return JobDTO.from_orm(job)

    async def should_auto_async(
        self,
        user_id: uuid.UUID,
        document_id: uuid.UUID,
        chapter_id: uuid.UUID | None = None,
        chapter_ids: list[uuid.UUID] | None = None,
    ) -> bool:
        """Auto-route large documents exceeding AUTO_ASYNC_CHAR_THRESHOLD to background Map-Reduce."""
        threshold = int(getattr(settings, "auto_async_char_threshold", 15000))
        if threshold <= 0:
            return False
        doc = await self.document_repo.get_by_id_and_user(document_id, user_id)
        if not doc:
            return False
        chunks = await self._load_document_chunks(document_id)
        if chapter_id is not None:
            chunks = [c for c in chunks if getattr(c, "chapter_id", None) == chapter_id]
        elif chapter_ids:
            allowed = set(chapter_ids)
            chunks = [c for c in chunks if getattr(c, "chapter_id", None) in allowed]
        total_chars = sum(len(getattr(c, "content", "") or "") for c in chunks)
        return total_chars > threshold

    async def get_job_status(self, user_id: uuid.UUID, job_id: uuid.UUID) -> JobDTO:
        job = await self.job_repo.get_job(user_id=user_id, job_id=job_id)
        if not job:
            raise JobNotFoundError(f"Background job {job_id} not found.")
        return JobDTO.from_orm(job)

    async def list_document_summaries(
        self,
        user_id: uuid.UUID,
        document_id: uuid.UUID,
    ) -> list[SummaryDTO]:
        doc = await self.document_repo.get_by_id_and_user(document_id, user_id)
        if not doc:
            raise DocumentNotFoundError(
                f"Document {document_id} not found or access denied for user {user_id}."
            )
        summaries = await self.summary_repo.list_summaries_by_document(
            user_id=user_id, document_id=document_id
        )
        return [SummaryDTO.from_orm(s) for s in summaries]

    async def get_summary(self, user_id: uuid.UUID, summary_id: uuid.UUID) -> SummaryDTO:
        summary = await self.summary_repo.get_summary(user_id=user_id, summary_id=summary_id)
        if not summary:
            raise SummaryNotFoundError(f"Summary {summary_id} not found.")
        return SummaryDTO.from_orm(summary)

    async def delete_summary(self, user_id: uuid.UUID, summary_id: uuid.UUID) -> None:
        deleted = await self.summary_repo.delete_summary(user_id=user_id, summary_id=summary_id)
        if not deleted:
            raise SummaryNotFoundError(f"Summary {summary_id} not found.")

    async def _load_document_chunks(self, document_id: uuid.UUID):
        if isinstance(self.chunk_repo, DocumentChunkRepository):
            return await self.chunk_repo.get_text_chunks_by_document(document_id)
        return await self.chunk_repo.get_chunks_by_document(document_id)


async def get_summary_service(
    summary_repo: Annotated[SummaryRepository, Depends(get_summary_repo)],
    document_repo: Annotated[DocumentRepository, Depends(get_document_repo)],
    chunk_repo: Annotated[DocumentChunkRepository, Depends(get_chunk_repo)],
    job_repo: Annotated[JobRepository, Depends(get_job_repo)],
    gemini_adapter: Annotated[LLMAdapterProtocol, Depends(get_llm_client)],
    embedding_adapter: Annotated[EmbeddingAdapterProtocol, Depends(get_embedding_client)],
    usage_logger: Annotated[UsageLoggerProtocol, Depends(get_usage_logger)],
    quota_service: Annotated[AIQuotaService, Depends(get_quota_service)],
    token_budget_service: Annotated[TokenBudgetService, Depends(get_token_budget_service)],
    sanitizer: Annotated[PromptSanitizer, Depends(get_prompt_sanitizer)],
    chapter_repo: Annotated[ChapterRepository, Depends(get_chapter_repo)],
    clo_repo: Annotated[CLORepository, Depends(get_clo_repo)],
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
        embedding_adapter=embedding_adapter,
        token_budget_service=token_budget_service,
        chapter_repo=chapter_repo,
        clo_repo=clo_repo,
    )
