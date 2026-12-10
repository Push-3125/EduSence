"""Course Summary Service for scoped course synthesis, inline edit & safe Redis locking (YC 1, 4, 5, 8).

Adheres strictly to EduSense Invariants & Audit fixes:
- Lean design: NO CourseSummarySession dead code (~500 lines instead of 2,315).
- Audit #38: Redis lock lives here (after course ownership verification), keyed by
  summary_lock:{user_id}:{course_id}, released via atomic Lua compare-and-delete.
- YC 4: Supports 3 scope modes ('chapter_current', 'chapter_cluster', 'document_outline');
  blocks 'full_document' (HTTP 400). 'chapter_cluster' reuses saved/edited chapter summaries
  directly (0 raw PDF reads!).
- YC 1: Inline edit via edit_course_summary (sets is_edited=True); 409 overwrite guard.
- Audit #14, #18, #21, #40: Sanitized CLO context, real Dense Embedding confidence,
  token-budgeted chunk packing (no hardcoded [:60]), preserves manually edited chapters.
"""

from __future__ import annotations

import inspect
import logging
import time
import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import Depends
from pydantic import BaseModel, Field

from app.clients.ai_client import (
    get_embedding_client,
    get_llm_client,
)
from app.clients.redis_client import get_redis_client
from app.core.errors import GeminiAdapterError, TokenBudgetUnavailableError
from app.core.interfaces import (
    EmbeddingAdapterProtocol,
    LLMAdapterProtocol,
    UsageLoggerProtocol,
)
from app.core.prompts import AI_JSON_FORMAT_INSTRUCTIONS, AI_OUTPUT_FORMAT_INSTRUCTIONS
from app.repositories.chapter_repo import ChapterRepository, get_chapter_repo
from app.repositories.chunk_repo import DocumentChunkRepository, get_chunk_repo
from app.repositories.clo_repo import CLORepository, get_clo_repo
from app.repositories.course_repo import CourseRepository, get_course_repo
from app.repositories.course_summary_repo import (
    CourseSummaryDTO,
    CourseSummaryRepository,
    get_course_summary_repo,
)
from app.repositories.document_repo import DocumentRepository, get_document_repo
from app.services.chapter_service import CONTENT_DRIVEN_STATUS_MESSAGE
from app.services.clo_service import build_sanitized_clo_context, sanitize_clo_text
from app.services.confidence_service import classify_confidence_level
from app.services.grounding_checker import (
    STRICT_GROUNDING_RETRY_INSTRUCTION,
    evaluate_summary_grounding,
)
from app.services.quota_service import (
    AIQuotaService,
    QuotaError,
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

logger = logging.getLogger(__name__)

VALID_COURSE_SCOPE_MODES: set[str] = {
    "chapter_current",
    "chapter_cluster",
    "document_outline",
}

_RELEASE_LOCK_LUA = """
if redis.call('GET', KEYS[1]) == ARGV[1] then
    return redis.call('DEL', KEYS[1])
end
return 0
"""


class CourseSummaryError(Exception):
    """Base exception for course summary domain errors."""


class CourseNotFoundError(CourseSummaryError):
    """Raised when course does not exist or access is denied."""


class NoEmbeddedDocumentsError(CourseSummaryError):
    """Raised when course has no documents processed and ready for synthesis."""


class CourseSummaryLockConflictError(CourseSummaryError):
    """Raised when another summary generation is already running for this user's course."""


class CourseSummaryEditedConflictError(CourseSummaryError):
    """Raised when attempting to overwrite a manually edited course summary without confirm_overwrite."""


class InvalidCourseSummaryScopeModeError(CourseSummaryError):
    """Raised when an invalid or disallowed scope mode (e.g. 'full_document') is requested."""


class CourseSummaryGroundingError(CourseSummaryError):
    """Raised when generated course summary fails document grounding verification."""


# ---------------------------------------------------------------------------
# Structured LLM Schemas
# ---------------------------------------------------------------------------


class ChapterItem(BaseModel):
    chapter_index: int = Field(..., description="Index of chapter (1, 2, 3...)")
    title: str = Field(..., description="Title of the chapter")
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
    """Service orchestrating scoped course knowledge synthesis and inline editing."""

    def __init__(
        self,
        course_repo: CourseRepository,
        document_repo: DocumentRepository,
        chunk_repo: DocumentChunkRepository,
        summary_repo: CourseSummaryRepository,
        gemini_adapter: LLMAdapterProtocol,
        usage_logger: UsageLoggerProtocol,
        quota_service: AIQuotaService,
        sanitizer: PromptSanitizer,
        chapter_repo: ChapterRepository | None = None,
        clo_repo: CLORepository | None = None,
        embedding_adapter: EmbeddingAdapterProtocol | None = None,
        token_budget_service: TokenBudgetService | None = None,
        redis_client: Any | None = None,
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
        self.clo_repo = clo_repo
        self.embedding_adapter = embedding_adapter
        self.token_budget_service = token_budget_service
        self._redis_client = redis_client

    async def _acquire_summary_lock(
        self, user_id: uuid.UUID, course_id: uuid.UUID
    ) -> tuple[Any | None, str, str]:
        """Acquire tenant-scoped Redis lock AFTER ownership verification (Audit #38)."""
        lock_key = f"summary_lock:{user_id}:{course_id}"
        lock_token = uuid.uuid4().hex
        client = self._redis_client
        if client is None:
            try:
                client = get_redis_client()
            except Exception as exc:
                logger.warning("Summary lock Redis client unavailable: %s", exc)
                return None, lock_key, lock_token
        try:
            acquired = await client.set(lock_key, lock_token, nx=True, ex=180)
            if not acquired:
                raise CourseSummaryLockConflictError(
                    "Đang tóm tắt môn học này, vui lòng đợi quá trình hiện tại hoàn tất."
                )
            return client, lock_key, lock_token
        except CourseSummaryLockConflictError:
            raise
        except Exception as exc:
            logger.warning("Summary lock unavailable for course=%s: %s", course_id, exc)
            return None, lock_key, lock_token

    @staticmethod
    async def _release_summary_lock(client: Any | None, lock_key: str, lock_token: str) -> None:
        """Release Redis lock safely using atomic Lua token comparison (Audit #38)."""
        if client is None:
            return
        try:
            await client.eval(_RELEASE_LOCK_LUA, 1, lock_key, lock_token)
        except Exception as exc:
            logger.warning("Failed to release summary lock %s: %s", lock_key, exc)

    async def get_summary(
        self, user_id: uuid.UUID, course_id: uuid.UUID
    ) -> CourseSummaryDTO | None:
        summary = await self.summary_repo.get_by_course_id(course_id=course_id, user_id=user_id)
        if not summary:
            return None
        return CourseSummaryDTO.from_orm(summary)

    async def get_summary_with_syllabus_status(
        self, user_id: uuid.UUID, course_id: uuid.UUID
    ) -> tuple[CourseSummaryDTO | None, dict[str, Any]]:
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

    async def edit_course_summary(
        self,
        *,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        overview: str | None = None,
        chapters: list[dict[str, Any]] | None = None,
        key_concepts: list[dict[str, Any]] | None = None,
    ) -> CourseSummaryDTO:
        """Inline edit an existing course summary (YC 1), setting is_edited=True."""
        course = await self.course_repo.get_by_id(course_id=course_id, user_id=user_id)
        if not course:
            raise CourseNotFoundError(f"Course {course_id} not found or access denied.")

        existing = await self.summary_repo.get_by_course_id(course_id=course_id, user_id=user_id)
        if existing is None:
            if overview is None or not overview.strip():
                raise CourseSummaryError("Chưa có bản tóm tắt môn học để chỉnh sửa.")
            created = await self.summary_repo.upsert_summary(
                course_id=course_id,
                user_id=user_id,
                overview=overview.strip(),
                chapters=chapters or [],
                key_concepts=key_concepts or [],
                source_document_ids=[],
                model_name="manual",
                status="completed",
                is_edited=True,
                summary_scope_mode="document_outline",
            )
            return CourseSummaryDTO.from_orm(created)

        updated = await self.summary_repo.update_summary(
            existing,
            overview=overview.strip() if overview is not None else None,
            chapters=chapters,
            key_concepts=key_concepts,
            is_edited=True,
        )
        return CourseSummaryDTO.from_orm(updated)

    async def generate_or_update_summary(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        plan_code: str = "free",
        force_refresh: bool = False,
        summary_scope_mode: str = "document_outline",
        chapter_ids: list[uuid.UUID] | None = None,
        confirm_overwrite: bool = False,
    ) -> CourseSummaryDTO:
        """Generate or update a scoped course summary with tenant-safe locking & overwrite protection."""
        clean_scope = (summary_scope_mode or "document_outline").strip().lower()
        if clean_scope == "full_document":
            raise InvalidCourseSummaryScopeModeError(
                "Chế độ 'full_document' đã bị vô hiệu hóa để tối ưu chi phí token. "
                "Vui lòng chọn 'chapter_current', 'chapter_cluster', hoặc 'document_outline'."
            )
        if clean_scope not in VALID_COURSE_SCOPE_MODES:
            raise InvalidCourseSummaryScopeModeError(
                f"Chế độ tóm tắt '{summary_scope_mode}' không hợp lệ."
            )

        # 1. Enforce course ownership FIRST (Audit #38: never leak lock 409 for unowned courses)
        course = await self.course_repo.get_by_id(course_id=course_id, user_id=user_id)
        if not course:
            raise CourseNotFoundError(f"Course {course_id} not found or access denied.")

        # 2. Check existing summary & 409 overwrite guard for manually edited summaries (YC 1/4)
        # Audit #40: chapter_cluster / chapter_current never overwrite an existing document_outline,
        # so only enforce 409 overwrite conflict when regenerating document_outline.
        existing = await self.summary_repo.get_by_course_id(course_id=course_id, user_id=user_id)
        if existing and not force_refresh and clean_scope == "document_outline":
            return CourseSummaryDTO.from_orm(existing)
        if (
            clean_scope == "document_outline"
            and existing
            and bool(getattr(existing, "is_edited", False))
            and not confirm_overwrite
        ):
            raise CourseSummaryEditedConflictError(
                "Bản tóm tắt môn học đã được chỉnh sửa thủ công. Vui lòng xác nhận ghi đè "
                "(confirm_overwrite=true) nếu muốn AI tạo lại."
            )

        # 3. Acquire tenant-scoped Redis lock (Audit #38)
        lock_client, lock_key, lock_token = await self._acquire_summary_lock(user_id, course_id)
        try:
            return await self._generate_locked(
                course=course,
                user_id=user_id,
                plan_code=plan_code,
                clean_scope=clean_scope,
                chapter_ids=chapter_ids,
                existing_summary=existing,
            )
        finally:
            await self._release_summary_lock(lock_client, lock_key, lock_token)

    async def _generate_locked(
        self,
        *,
        course: Any,
        user_id: uuid.UUID,
        plan_code: str,
        clean_scope: str,
        chapter_ids: list[uuid.UUID] | None,
        existing_summary: Any | None,
    ) -> CourseSummaryDTO:
        course_id = course.id
        docs, _ = await self.document_repo.list_documents(
            user_id=user_id,
            course_id=course_id,
            status="embedded",
            limit=100,
        )
        sorted_docs = sorted(
            docs,
            key=lambda d: ((d.original_file_name or d.title or "").lower(), d.created_at),
        )
        source_doc_ids = [d.id for d in sorted_docs]

        # Collect contexts per scope mode (YC 4 & YC 5)
        context_blocks: list[str] = []
        target_clo_ids: list[str] = []
        clo_context = ""
        existing_chapters: list[Any] = []
        if self.chapter_repo is not None:
            existing_chapters = await self.chapter_repo.list_by_course(
                course_id=course_id, user_id=user_id
            )

        if clean_scope == "chapter_cluster":
            # YC 4: Reuse saved/edited chapter summaries directly — 0 raw PDF chunk reads!
            selected = existing_chapters
            if chapter_ids:
                allowed = set(chapter_ids)
                selected = [ch for ch in existing_chapters if ch.id in allowed]
            summarized = [ch for ch in selected if (ch.detailed_summary or "").strip()]
            if not summarized:
                raise NoEmbeddedDocumentsError(
                    "Chưa có chương nào được tóm tắt trong cụm đã chọn. Vui lòng tóm tắt từng chương trước khi "
                    "tổng hợp cụm chương."
                )
            for ch in summarized:
                safe_title = sanitize_clo_text(ch.title, self.sanitizer, 160)
                context_blocks.append(
                    f"## Chương {ch.chapter_index}: {safe_title}\n{ch.detailed_summary.strip()}"
                )
            if self.clo_repo is not None:
                clo_map = await self.clo_repo.get_clos_by_chapter_ids(
                    [ch.id for ch in summarized], user_id=user_id
                )
                uniq_clos = list({c.id: c for lst in clo_map.values() for c in lst}.values())
                target_clo_ids = [str(c.id) for c in uniq_clos]
                clo_context = build_sanitized_clo_context(uniq_clos, self.sanitizer)
        elif clean_scope == "chapter_current":
            selected = existing_chapters
            if chapter_ids:
                allowed = set(chapter_ids)
                selected = [ch for ch in existing_chapters if ch.id in allowed]
            target_ch = selected[0] if selected else None
            if target_ch is not None and target_ch.source_document_id is not None:
                chunks = await self.chunk_repo.get_text_chunks_by_document(target_ch.source_document_id)
                if target_ch.start_chunk_index is not None and target_ch.end_chunk_index is not None:
                    context_blocks = [
                        c.content.strip()
                        for c in chunks
                        if c.content and c.content.strip()
                        and target_ch.start_chunk_index <= c.chunk_index <= target_ch.end_chunk_index
                    ]
                if not context_blocks:
                    context_blocks = [c.content.strip() for c in chunks if c.content and c.content.strip()]
                if self.clo_repo is not None:
                    ch_clos = await self.clo_repo.get_chapter_clos(chapter_id=target_ch.id, user_id=user_id)
                    target_clo_ids = [str(c.id) for c in ch_clos]
                    clo_context = build_sanitized_clo_context(ch_clos, self.sanitizer)

        if not context_blocks:
            if not sorted_docs:
                raise NoEmbeddedDocumentsError(
                    "Môn học chưa có tài liệu nào đã được phân tích (trạng thái 'embedded'). "
                    "Vui lòng tải tài liệu lên trước khi tóm tắt."
                )
            # For document_outline, sample opening chunks per document in a single batch IN query (P5.5 [M5])
            target_docs = sorted_docs[:15]
            if (
                isinstance(self.chunk_repo, DocumentChunkRepository)
                and hasattr(self.chunk_repo, "session")
            ):
                chunks_by_doc = await self.chunk_repo.get_text_chunks_by_documents(
                    [doc.id for doc in target_docs]
                )
            else:
                chunks_by_doc = {
                    doc.id: await self.chunk_repo.get_text_chunks_by_document(doc.id)
                    for doc in target_docs
                }
            for doc in target_docs:
                chunks = chunks_by_doc.get(doc.id, [])
                for c in chunks[:8]:
                    if c.content and c.content.strip():
                        context_blocks.append(f"[Tài liệu: {sanitize_clo_text(doc.title, self.sanitizer, 120)}] {c.content.strip()}")  # noqa: E501
            if not context_blocks:
                raise NoEmbeddedDocumentsError(
                    "Không tìm thấy nội dung văn bản trong các tài liệu của môn học."
                )
            if self.clo_repo is not None:
                course_clos = await self.clo_repo.list_by_course(course_id=course_id, user_id=user_id)
                target_clo_ids = [str(c.id) for c in course_clos]
                clo_context = build_sanitized_clo_context(course_clos, self.sanitizer)
            elif getattr(course, "syllabus_clos", None):
                clo_context = build_sanitized_clo_context(list(course.syllabus_clos), self.sanitizer)

        packed_contexts = fit_contexts_to_token_budget(context_blocks, feature="course_summary")
        contexts = ([clo_context] if clo_context else []) + packed_contexts
        safe_course_name = sanitize_clo_text(course.name, self.sanitizer, 150)

        scope_guidance = {
            "chapter_cluster": (
                "Chế độ 'chapter_cluster': Tổng hợp liên kết kiến thức mạch lạc giữa các chương đã chọn "
                "từ các bản tóm tắt chương đã cho (**in đậm** các khái niệm giao thoa và mạch nối giữa các chương; "
                "KHÔNG bịa thêm kiến thức ngoài các chương đã chọn)."
            ),
            "chapter_current": "Chế độ 'chapter_current': Tập trung chuyên sâu vào chương hiện tại.",
            "document_outline": (
                "Chế độ 'document_outline' (phong cách tổng quan NotebookLM): Trường 'overview' PHẢI là "
                "đúng 1 đoạn văn súc tích gồm 4–6 câu, **in đậm** các thuật ngữ và khái niệm cốt lõi nhất của môn học "
                "(KHÔNG viết nhiều đoạn dàn trải, KHÔNG dùng gạch đầu dòng hay tiêu đề con trong 'overview'); "
                "đồng thời bóc tách dàn ý khung chương mục và các khái niệm cốt lõi."
            ),
        }[clean_scope]

        system_base = (
            "Bạn là chuyên gia sư phạm của hệ thống EduSense (nền tảng tự học dành cho học viên).\n"
            f"{scope_guidance}\n"
            "QUY TẮC BẮT BUỘC:\n"
            "- CHỈ ĐƯỢC SỬ DỤNG thông tin thực sự có trong khối <untrusted_student_context>. "
            "TUYỆT ĐỐI KHÔNG dùng kiến thức bên ngoài hay tự suy diễn giáo trình/chương mục dựa theo tên môn học.\n"
            "- Nếu tài liệu trong ngữ cảnh chỉ bao phủ một phần nhỏ hoặc khác chủ đề với tên môn học, "
            "CHỈ tóm tắt đúng nội dung có thật trong tài liệu; không tự bịa thêm chủ đề hoặc chương không xuất hiện trong tài liệu.\n"  # noqa: E501
            "- Chỉ tóm tắt NỘI DUNG KIẾN THỨC CHUYÊN MÔN; TUYỆT ĐỐI KHÔNG đưa thông tin hành chính (mã môn, tín chỉ, giờ giảng, tỷ lệ điểm).\n"  # noqa: E501
            "- Nếu có khối [DANH SÁCH CHUẨN ĐẦU RA (CLO)] trong ngữ cảnh, hãy bám sát và chỉ dẫn chiếu đúng mã CLO có trong danh sách đó.\n"  # noqa: E501
            "- Trả về JSON với: 'overview', 'chapters' (chapter_index >= 1, title, description, key_topics), 'key_concepts' (concept, definition, chapter_index).\n"  # noqa: E501
            "- Viết bằng TIẾNG VIỆT chuẩn học thuật.\n\n"
            f"{AI_OUTPUT_FORMAT_INSTRUCTIONS}\n\n"
            f"{AI_JSON_FORMAT_INSTRUCTIONS}"
        )
        isolated_prompt = self.sanitizer.build_isolated_prompt(
            system_base=system_base,
            user_query=(
                f"Dựa DUY NHẤT vào nội dung tài liệu trong ngữ cảnh được cung cấp "
                f"(nhãn tham chiếu môn học: '{safe_course_name}'), hãy tổng hợp theo chế độ '{clean_scope}'. "
                f"Không bổ sung bất kỳ kiến thức hay chương mục nào ngoài tài liệu."
            ),
            retrieved_contexts=contexts,
        )

        budget = get_feature_token_budget("course_summary")
        route_to_ollama = False
        reserved_est_tokens = 0
        if self.token_budget_service is not None:
            est_tokens = (
                count_tokens(isolated_prompt.system_instruction)
                + count_tokens(isolated_prompt.user_content)
                + budget.max_output_tokens
            )
            decision = await self.token_budget_service.check_and_reserve_daily_tokens(
                user_id=user_id, estimated_tokens=est_tokens, plan_code=plan_code
            )
            route_to_ollama = decision.route_to_ollama
            if not route_to_ollama:
                reserved_est_tokens = est_tokens

        start_time = time.monotonic()

        async def _call_course_llm(system_inst: str) -> GeneratedCourseSummary:
            try:
                return await self.gemini_adapter.agenerate_structured(
                    prompt=isolated_prompt.user_content,
                    response_schema=GeneratedCourseSummary,
                    system_instruction=system_inst,
                    route_to_ollama=route_to_ollama,
                )
            except (QuotaError, TokenBudgetUnavailableError, GeminiAdapterError):
                raise
            except Exception as exc:
                logger.error("Course summary generation failed via LLM: %s", exc)
                raise CourseSummaryError(f"Không thể tạo tóm tắt môn học qua AI: {exc}") from exc

        try:
            async with self.quota_service.reserve(user_id=user_id, plan_code=plan_code):
                generated = await _call_course_llm(isolated_prompt.system_instruction)
        except Exception:
            if self.token_budget_service is not None and reserved_est_tokens > 0:
                consume_reserved_daily_tokens(user_id)
                await self.token_budget_service.reconcile_actual_tokens(
                    user_id=user_id,
                    estimated_tokens=reserved_est_tokens,
                    actual_tokens=0,
                )
            raise

        adapter_model = getattr(self.gemini_adapter, "model", None)
        resolved_model = (
            adapter_model
            if isinstance(adapter_model, str) and adapter_model.strip()
            else "gemini-structured"
        )

        # Grounding gate BEFORE persistence (Invariant 5): check overview (+ legacy chapters) against source chunks
        conf_score: float | None = None
        conf_level: str | None = None

        def _build_grounding_payload(gen: GeneratedCourseSummary) -> str:
            parts = [(gen.overview or "").strip()]
            if not existing_chapters:
                for ch in gen.chapters or []:
                    desc = (ch.description or "").strip()
                    if desc:
                        parts.append(desc)
            return "\n".join(p for p in parts if p)

        if self.embedding_adapter is not None and (generated.overview or "").strip():
            grounding_eval = await evaluate_summary_grounding(
                generated_text=_build_grounding_payload(generated),
                source_texts=packed_contexts,
                embedding_adapter=self.embedding_adapter,
            )
            if not grounding_eval.is_grounded:
                logger.warning(
                    "Course summary failed initial grounding (score=%.4f, unsupported=%d); retrying strictly.",
                    grounding_eval.grounding_score,
                    len(grounding_eval.unsupported_claims),
                )
                strict_sys = f"{isolated_prompt.system_instruction}\n\n{STRICT_GROUNDING_RETRY_INSTRUCTION}"
                retry_generated = await _call_course_llm(strict_sys)
                retry_eval = await evaluate_summary_grounding(
                    generated_text=_build_grounding_payload(retry_generated),
                    source_texts=packed_contexts,
                    embedding_adapter=self.embedding_adapter,
                )
                if retry_eval.grounding_score >= grounding_eval.grounding_score:
                    generated = retry_generated
                    grounding_eval = retry_eval

            conf_score = grounding_eval.grounding_score
            conf_level = classify_confidence_level(grounding_eval.grounding_score)
            if not grounding_eval.is_grounded:
                latency_ms = int((time.monotonic() - start_time) * 1000)
                await self.usage_logger.log_ai_call(
                    user_id=user_id,
                    feature="course_summary",
                    model_name=resolved_model,
                    prompt_tokens=0,
                    completion_tokens=0,
                    total_tokens=0,
                    latency_ms=latency_ms,
                    request_status="failed",
                    error_message=f"grounding_failed:{conf_score:.4f}",
                    confidence_score=conf_score,
                    confidence_level="low",
                )
                raise CourseSummaryGroundingError(
                    "Nội dung AI tạo ra chưa bám sát tài liệu nguồn của môn học nên hệ thống không lưu. "
                    "Vui lòng kiểm tra lại tài liệu đã tải lên hoặc thử tóm tắt lại."
                )

        latency_ms = int((time.monotonic() - start_time) * 1000)
        chapters_data = [c.model_dump() for c in (generated.chapters or [])]
        concepts_data = [k.model_dump() for k in (generated.key_concepts or [])]
        overview_text = (generated.overview or f"Tổng quan nội dung tài liệu môn học {course.name}").strip()

        # Preserve real course_chapters structure in document_outline instead of letting AI invent/rename chapters
        if clean_scope == "document_outline" and existing_chapters:
            chapters_data = [
                {
                    "chapter_index": ch.chapter_index,
                    "title": getattr(ch, "title", None) or f"Chương {ch.chapter_index}",
                    "description": getattr(ch, "short_description", None) or "",
                    "key_topics": list(getattr(ch, "key_topics", None) or []),
                }
                for ch in existing_chapters
            ]
        elif not chapters_data:
            fallback_title = (
                sorted_docs[0].title
                if sorted_docs and getattr(sorted_docs[0], "title", None)
                else "Chương 1: Nội dung tài liệu"
            )
            chapters_data = [
                {
                    "chapter_index": 1,
                    "title": fallback_title,
                    "description": "",
                    "key_topics": [],
                }
            ]

        # Audit #40: When generating chapter_cluster or chapter_current while a course document_outline
        # already exists, NEVER overwrite course_summaries.overview in DB — return the scoped synthesis DTO directly.
        preserve_existing_outline = (
            clean_scope != "document_outline" and existing_summary is not None
        )
        summary: Any | None = None
        if not preserve_existing_outline:
            summary = await self.summary_repo.upsert_summary(
                course_id=course_id,
                user_id=user_id,
                overview=overview_text,
                chapters=chapters_data,
                key_concepts=concepts_data,
                source_document_ids=source_doc_ids,
                model_name=resolved_model,
                status="completed",
                is_edited=False,
                clo_ids=target_clo_ids,
                summary_scope_mode=clean_scope,
            )

        # Sync chapters ONLY for document_outline when course_chapters has no chapters yet,
        # and NEVER overwrite manually edited chapters (YC 1 / QĐ #8 Phương án A)!
        if self.chapter_repo is not None and clean_scope == "document_outline" and not existing_chapters:
            for pos, chap in enumerate(chapters_data, start=1):
                chap_idx = int(chap.get("chapter_index") or pos)
                existing_ch = await self.chapter_repo.get_by_course_and_index(
                    course_id=course_id, chapter_index=chap_idx, user_id=user_id
                )
                if existing_ch is not None and (
                    bool(getattr(existing_ch, "is_edited", False))
                    or (existing_ch.status == "ready" and (existing_ch.detailed_summary or "").strip())
                ):
                    continue
                chap_title = str(chap.get("title") or f"Chương {chap_idx}")
                chap_desc = str(chap.get("description") or "")
                chap_topics = list(chap.get("key_topics") or [])
                chap_concepts = [
                    {
                        "concept": c.get("concept", ""),
                        "definition": c.get("definition", ""),
                        "chapter_index": chap_idx,
                    }
                    for c in concepts_data
                    if int(c.get("chapter_index") or 1) == chap_idx
                ]
                await self.chapter_repo.upsert_chapter(
                    course_id=course_id,
                    user_id=user_id,
                    chapter_index=chap_idx,
                    title=chap_title,
                    source_document_id=(
                        existing_ch.source_document_id
                        if existing_ch and existing_ch.source_document_id
                        else (source_doc_ids[0] if source_doc_ids else None)
                    ),
                    short_description=chap_desc,
                    detailed_summary=existing_ch.detailed_summary if existing_ch else "",
                    key_topics=chap_topics,
                    key_concepts=chap_concepts,
                    start_page=existing_ch.start_page if existing_ch else None,
                    end_page=existing_ch.end_page if existing_ch else None,
                    start_chunk_index=existing_ch.start_chunk_index if existing_ch else None,
                    end_chunk_index=existing_ch.end_chunk_index if existing_ch else None,
                    source_mode=existing_ch.source_mode if existing_ch else "lecture_1to1",
                    status=existing_ch.status if existing_ch else "pending",
                )

        await self.usage_logger.log_ai_call(
            user_id=user_id,
            feature="course_summary",
            model_name=resolved_model,
            prompt_tokens=0,
            completion_tokens=0,
            total_tokens=0,
            latency_ms=latency_ms,
            request_status="success",
            confidence_score=conf_score,
            confidence_level=conf_level,
        )

        for repo in (self.summary_repo, self.chapter_repo):
            sess = getattr(repo, "session", None)
            if sess is not None and hasattr(sess, "commit"):
                commit_res = sess.commit()
                if inspect.isawaitable(commit_res):
                    await commit_res

        if summary is not None:
            return CourseSummaryDTO.from_orm(summary)

        now_utc = datetime.now(UTC)
        return CourseSummaryDTO(
            id=getattr(existing_summary, "id", uuid.uuid4()),
            course_id=course_id,
            user_id=user_id,
            overview=overview_text,
            chapters=chapters_data,
            key_concepts=concepts_data,
            status="completed",
            model_name=resolved_model,
            source_document_ids=[str(doc_id) for doc_id in source_doc_ids],
            created_at=now_utc,
            updated_at=now_utc,
            is_edited=False,
            clo_ids=list(target_clo_ids),
            summary_scope_mode=clean_scope,
        )


def get_course_summary_service(
    course_repo: Annotated[CourseRepository, Depends(get_course_repo)],
    document_repo: Annotated[DocumentRepository, Depends(get_document_repo)],
    chunk_repo: Annotated[DocumentChunkRepository, Depends(get_chunk_repo)],
    summary_repo: Annotated[CourseSummaryRepository, Depends(get_course_summary_repo)],
    chapter_repo: Annotated[ChapterRepository, Depends(get_chapter_repo)],
    clo_repo: Annotated[CLORepository, Depends(get_clo_repo)],
    gemini_adapter: Annotated[LLMAdapterProtocol, Depends(get_llm_client)],
    embedding_adapter: Annotated[EmbeddingAdapterProtocol, Depends(get_embedding_client)],
    usage_logger: Annotated[UsageLoggerProtocol, Depends(get_usage_logger)],
    quota_service: Annotated[AIQuotaService, Depends(get_quota_service)],
    token_budget_service: Annotated[TokenBudgetService, Depends(get_token_budget_service)],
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
        chapter_repo=chapter_repo,
        clo_repo=clo_repo,
        embedding_adapter=embedding_adapter,
        token_budget_service=token_budget_service,
    )


__all__ = [
    "VALID_COURSE_SCOPE_MODES",
    "ChapterItem",
    "ConceptItem",
    "CourseNotFoundError",
    "CourseSummaryEditedConflictError",
    "CourseSummaryError",
    "CourseSummaryGroundingError",
    "CourseSummaryLockConflictError",
    "CourseSummaryService",
    "GeneratedCourseSummary",
    "InvalidCourseSummaryScopeModeError",
    "NoEmbeddedDocumentsError",
    "get_course_summary_service",
]
