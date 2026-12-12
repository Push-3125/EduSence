"""Course Learning Outcomes (CLO) service: CRUD, Syllabus AI extraction & chapter mapping (YC 5).

Security & Audit invariants enforced:
- Audit #14: All CLO codes/descriptions and chapter titles are sanitized via PromptSanitizer
  before being placed inside fenced prompt context (never raw in system_instruction).
- Audit #39: QuotaError / QuotaExceededError / QuotaServiceUnavailableError /
  TokenBudgetUnavailableError are ALWAYS re-raised (never swallowed by regex fallback).
  All LLM calls go through token budget + AIUsageLogger.
- Strict tenant isolation: every operation verifies (course_id, user_id) ownership.
"""

from __future__ import annotations

import inspect
import logging
import re
import time
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Any

from fastapi import Depends
from pydantic import BaseModel, Field

from app.clients.ai_client import get_llm_client
from app.core.errors import (
    ChapterLockTimeoutError,
    GeminiAdapterError,
    TokenBudgetUnavailableError,
)
from app.core.interfaces import LLMAdapterProtocol, UsageLoggerProtocol
from app.repositories.chapter_repo import ChapterRepository, get_chapter_repo
from app.repositories.chunk_repo import DocumentChunkRepository, get_chunk_repo
from app.repositories.clo_repo import CLORepository, CourseCLO, get_clo_repo
from app.repositories.course_repo import CourseRepository, get_course_repo
from app.repositories.document_repo import DocumentRepository, get_document_repo
from app.services.quota_service import AIQuotaService, QuotaError, get_quota_service
from app.services.sanitizer import PromptSanitizer, get_prompt_sanitizer
from app.services.token_budget_service import (
    TokenBudgetService,
    count_tokens,
    fit_prompt_to_budget,
    get_feature_token_budget,
    get_token_budget_service,
)
from app.services.usage_service import get_usage_logger

logger = logging.getLogger("edusense.services.clo")

_CLO_CODE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._\- ]{0,49}$")
_FALLBACK_CLO_RE = re.compile(
    r"^\s*(?:(CLO\s*\d+(?:\.\d+)?|G\d+(?:\.\d+)?|LO\s*\d+(?:\.\d+)?|CĐR\s*\d+(?:\.\d+)?|CDR\s*\d+(?:\.\d+)?))\s*[:.\-–—]?\s*(.{10,400})$",
    re.IGNORECASE,
)
_VIETNAMESE_DIACRITIC_RE = re.compile(
    r"[àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ"
    r"ÀÁẠẢÃÂẦẤẬẨẪĂẰẮẶẲẴÈÉẸẺẼÊỀẾỆỂỄÌÍỊỈĨÒÓỌỎÕÔỒỐỘỔỖƠỜỚỢỞỠÙÚỤỦŨƯỪỨỰỬỮỲÝỴỶỸĐ]"
)
_CLO_LANG_SUFFIX_RE = re.compile(
    r"(?:[\s_\-\(\[]+(?:EN|ENG|ENGLISH|VN|VI|VIE|VIETNAMESE)[\)\]]*)$",
    re.IGNORECASE,
)
_CANONICAL_CLO_NUM_RE = re.compile(
    r"^(?:CLO|LO|CĐR|CDR|G)\s*[-._]?\s*(\d+(?:\.\d+)*)$",
    re.IGNORECASE,
)


def _has_vietnamese_diacritics(text: str) -> bool:
    """Return True when text contains Vietnamese diacritical characters."""
    return bool(_VIETNAMESE_DIACRITIC_RE.search(text or ""))


def normalize_vietnamese_clos(items: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deduplicate bilingual (VN + EN) CLO entries and keep Vietnamese-only descriptions.

    Handles common bilingual syllabus patterns:
    - Same code repeated in VN and EN (e.g. CLO1 VN + CLO1 EN, or CLO1-VN + CLO1-EN)
    - Paired code aliases (e.g. CLO1 VN + LO1/G1 EN)
    - Separate English duplicate entries alongside Vietnamese CLOs
    If every extracted item lacks Vietnamese diacritics (e.g. regex fallback on an
    English-only document while AI is offline), items are preserved so no data is lost.
    """
    deduped: list[dict[str, Any]] = []
    group_to_idx: dict[str, int] = {}

    for raw in items:
        if not isinstance(raw, dict):
            continue
        raw_code = str(raw.get("code") or "").strip()
        desc = str(raw.get("description") or "").strip()
        if not raw_code or not desc:
            continue

        cleaned_code = _CLO_LANG_SUFFIX_RE.sub("", raw_code).strip()
        cleaned_code = re.sub(r"\s+", "", cleaned_code).upper()[:50]
        if not cleaned_code:
            continue

        num_match = _CANONICAL_CLO_NUM_RE.match(cleaned_code)
        group_key = f"NUM:{num_match.group(1)}" if num_match else cleaned_code
        is_vi = _has_vietnamese_diacritics(desc)

        entry = dict(raw)
        is_cdr = bool(num_match) and cleaned_code.startswith(("CĐR", "CDR"))
        entry["code"] = f"CLO{num_match.group(1)}" if (num_match and is_cdr) else cleaned_code
        entry["description"] = desc

        if group_key in group_to_idx:
            existing_idx = group_to_idx[group_key]
            existing_vi = _has_vietnamese_diacritics(str(deduped[existing_idx].get("description") or ""))
            # Prefer Vietnamese over English when both exist for the same CLO code/number
            if is_vi and not existing_vi:
                deduped[existing_idx] = entry
        else:
            group_to_idx[group_key] = len(deduped)
            deduped.append(entry)

    # If Vietnamese CLOs are present, drop any remaining English-only duplicate CLOs
    has_any_vietnamese = any(
        _has_vietnamese_diacritics(str(item.get("description") or "")) for item in deduped
    )
    if has_any_vietnamese:
        deduped = [
            item
            for item in deduped
            if _has_vietnamese_diacritics(str(item.get("description") or ""))
        ]

    return deduped


class CLOServiceError(Exception):
    """Base error for CLO service."""


class CLOCourseNotFoundError(CLOServiceError):
    """Raised when the target course does not exist or belongs to another user."""


class CLOChapterNotFoundError(CLOServiceError):
    """Raised when the target chapter does not exist in the course."""


class CLONotFoundError(CLOServiceError):
    """Raised when a CLO record does not exist or belongs to another user."""


class CLOConflictError(CLOServiceError):
    """Raised when a duplicate CLO code is created/updated in the same course."""


class CLOValidationError(CLOServiceError):
    """Raised when CLO input fields fail domain validation."""


class _ExtractedCLOEntry(BaseModel):
    code: str = Field(..., description="Short CLO code e.g. CLO1, CLO2")
    description: str = Field(..., description="Concise learning outcome description")


class _ExtractedCLOResponse(BaseModel):
    clos: list[_ExtractedCLOEntry] = Field(default_factory=list)


class _ChapterCLOMapEntry(BaseModel):
    chapter_index: int = Field(..., ge=1)
    clo_codes: list[str] = Field(default_factory=list)


class _AutoMapCLOResponse(BaseModel):
    mappings: list[_ChapterCLOMapEntry] = Field(default_factory=list)


@dataclass
class CLODTO:
    """Decoupled Data Transfer Object representing a CourseCLO."""

    id: uuid.UUID
    course_id: uuid.UUID
    user_id: uuid.UUID
    code: str
    description: str
    source: str
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_orm(cls, clo: CourseCLO) -> CLODTO:
        return cls(
            id=clo.id,
            course_id=clo.course_id,
            user_id=clo.user_id,
            code=clo.code,
            description=clo.description,
            source=clo.source,
            created_at=clo.created_at,
            updated_at=clo.updated_at,
        )


def sanitize_clo_text(text: str, sanitizer: PromptSanitizer | None = None, max_length: int = 400) -> str:
    """Sanitize untrusted CLO text / chapter titles against prompt injection (Audit #14)."""
    active = sanitizer or PromptSanitizer()
    cleaned = active.sanitize_document_context(text or "", max_length=max_length)
    return re.sub(r"\s+", " ", cleaned).strip()


def build_sanitized_clo_context(
    clos: Sequence[CLODTO | CourseCLO | dict[str, Any]],
    sanitizer: PromptSanitizer | None = None,
) -> str:
    """Format CLOs as a sanitized untrusted-context block (never placed raw in system_instruction)."""
    if not clos:
        return ""
    active = sanitizer or PromptSanitizer()
    lines: list[str] = ["[DANH SÁCH CHUẨN ĐẦU RA (CLO) CỦA PHẠM VI NÀY]"]
    for item in clos[:20]:
        if isinstance(item, dict):
            raw_code = str(item.get("code") or "").strip()
            raw_desc = str(item.get("description") or "").strip()
        else:
            raw_code = str(getattr(item, "code", "") or "").strip()
            raw_desc = str(getattr(item, "description", "") or "").strip()
        safe_code = sanitize_clo_text(raw_code, active, max_length=32)
        safe_desc = sanitize_clo_text(raw_desc, active, max_length=350)
        if safe_code and safe_desc:
            lines.append(f"- [{safe_code}]: {safe_desc}")
    return "\n".join(lines) if len(lines) > 1 else ""


def filter_valid_clo_codes(
    candidate_codes: Sequence[str],
    valid_clos: Sequence[CLODTO | CourseCLO],
) -> list[str]:
    """Strip any AI-hallucinated CLO codes not present in the course's valid CLOs."""
    canonical = {c.code.strip().upper(): c.code.strip() for c in valid_clos if c.code}
    seen: set[str] = set()
    kept: list[str] = []
    for raw in candidate_codes or []:
        key = str(raw).strip().strip("[]").upper()
        if key in canonical and key not in seen:
            seen.add(key)
            kept.append(canonical[key])
    return kept


class CLOService:
    """Service managing Course Learning Outcomes (CLOs) and chapter mappings."""

    def __init__(
        self,
        clo_repo: CLORepository,
        course_repo: CourseRepository,
        chapter_repo: ChapterRepository | None = None,
        document_repo: DocumentRepository | None = None,
        chunk_repo: DocumentChunkRepository | None = None,
        gemini_adapter: LLMAdapterProtocol | None = None,
        usage_logger: UsageLoggerProtocol | None = None,
        quota_service: AIQuotaService | None = None,
        token_budget_service: TokenBudgetService | None = None,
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
        self.token_budget_service = token_budget_service
        self.sanitizer = sanitizer or PromptSanitizer()

    async def _require_course(self, course_id: uuid.UUID, user_id: uuid.UUID):
        course = await self.course_repo.get_by_id_and_user(course_id=course_id, user_id=user_id)
        if course is None:
            raise CLOCourseNotFoundError(f"Course '{course_id}' not found.")
        return course

    async def _sync_course_syllabus_clos(self, course_id: uuid.UUID, user_id: uuid.UUID) -> None:
        """Keep courses.syllabus_clos synced with course_clos for backward compatibility."""
        course = await self.course_repo.get_by_id_and_user(course_id=course_id, user_id=user_id)
        if course is None:
            return
        all_clos = await self.clo_repo.list_by_course(course_id=course_id, user_id=user_id)
        payload = [
            {"id": str(c.id), "code": c.code, "description": c.description, "source": c.source}
            for c in all_clos
        ]
        update_kwargs: dict[str, Any] = {"syllabus_clos": payload}
        if all_clos:
            update_kwargs["has_syllabus"] = True
            update_kwargs["reference_mode"] = "syllabus"
        await self.course_repo.update(course, **update_kwargs)

    async def list_course_clos(self, course_id: uuid.UUID, user_id: uuid.UUID) -> list[CLODTO]:
        await self._require_course(course_id, user_id)
        rows = await self.clo_repo.list_by_course(course_id=course_id, user_id=user_id)
        return [CLODTO.from_orm(r) for r in rows]

    async def create_clo(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        code: str,
        description: str,
        source: str = "manual",
    ) -> CLODTO:
        await self._require_course(course_id, user_id)
        clean_code = (code or "").strip().upper()
        clean_desc = (description or "").strip()
        if not clean_code or not _CLO_CODE_RE.match(clean_code):
            raise CLOValidationError("CLO code must be 1-50 alphanumeric characters (e.g. CLO1).")
        if not clean_desc:
            raise CLOValidationError("CLO description cannot be empty.")

        existing = await self.clo_repo.get_by_code(course_id=course_id, user_id=user_id, code=clean_code)
        if existing is not None:
            raise CLOConflictError(f"CLO code '{clean_code}' already exists in this course.")

        created = await self.clo_repo.create(
            course_id=course_id,
            user_id=user_id,
            code=clean_code,
            description=clean_desc,
            source=source if source in ("manual", "syllabus_ai") else "manual",
        )
        await self._sync_course_syllabus_clos(course_id, user_id)
        return CLODTO.from_orm(created)

    async def update_clo(
        self,
        course_id: uuid.UUID,
        clo_id: uuid.UUID,
        user_id: uuid.UUID,
        code: str | None = None,
        description: str | None = None,
    ) -> CLODTO:
        await self._require_course(course_id, user_id)
        clo = await self.clo_repo.get_by_id(clo_id=clo_id, course_id=course_id, user_id=user_id)
        if clo is None:
            raise CLONotFoundError(f"CLO '{clo_id}' not found.")

        updates: dict[str, Any] = {}
        if code is not None:
            clean_code = code.strip().upper()
            if not clean_code or not _CLO_CODE_RE.match(clean_code):
                raise CLOValidationError("CLO code must be 1-50 alphanumeric characters.")
            dup = await self.clo_repo.get_by_code(course_id=course_id, user_id=user_id, code=clean_code)
            if dup is not None and dup.id != clo.id:
                raise CLOConflictError(f"CLO code '{clean_code}' already exists in this course.")
            updates["code"] = clean_code
        if description is not None:
            clean_desc = description.strip()
            if not clean_desc:
                raise CLOValidationError("CLO description cannot be empty.")
            updates["description"] = clean_desc

        if updates:
            clo = await self.clo_repo.update(clo, **updates)
            await self._sync_course_syllabus_clos(course_id, user_id)
        return CLODTO.from_orm(clo)

    async def delete_clo(
        self,
        course_id: uuid.UUID,
        clo_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> None:
        await self._require_course(course_id, user_id)
        clo = await self.clo_repo.get_by_id(clo_id=clo_id, course_id=course_id, user_id=user_id)
        if clo is None:
            raise CLONotFoundError(f"CLO '{clo_id}' not found.")
        await self.clo_repo.delete(clo)
        await self._sync_course_syllabus_clos(course_id, user_id)

    async def get_chapter_clos(
        self,
        course_id: uuid.UUID,
        chapter_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> list[CLODTO]:
        await self._require_course(course_id, user_id)
        if self.chapter_repo is None:
            raise CLOServiceError("ChapterRepository is not configured.")
        chapter = await self.chapter_repo.get_by_course_and_id(
            course_id=course_id, chapter_id=chapter_id, user_id=user_id
        )
        if chapter is None:
            raise CLOChapterNotFoundError(f"Chapter '{chapter_id}' not found.")
        rows = await self.clo_repo.get_chapter_clos(chapter_id=chapter_id, user_id=user_id)
        return [CLODTO.from_orm(r) for r in rows]

    async def _acquire_chapter_lock(
        self,
        course_id: uuid.UUID,
        *,
        lock_timeout_ms: int | None = 3000,
    ) -> None:
        if self.chapter_repo is None:
            return
        lock_fn = getattr(self.chapter_repo, "acquire_course_lock", None)
        if callable(lock_fn):
            await lock_fn(course_id, lock_timeout_ms=lock_timeout_ms)

    async def _commit_if_chapter_session(self) -> None:
        if self.chapter_repo is None:
            return
        db_session = getattr(self.chapter_repo, "session", None)
        if db_session is not None and hasattr(db_session, "commit"):
            commit_res = db_session.commit()
            if inspect.isawaitable(commit_res):
                await commit_res

    async def set_chapter_clos(
        self,
        course_id: uuid.UUID,
        chapter_id: uuid.UUID,
        user_id: uuid.UUID,
        clo_ids: list[uuid.UUID],
    ) -> list[CLODTO]:
        await self._require_course(course_id, user_id)
        if self.chapter_repo is None:
            raise CLOServiceError("ChapterRepository is not configured.")
        await self._acquire_chapter_lock(course_id, lock_timeout_ms=3000)
        chapter = await self.chapter_repo.get_by_course_and_id(
            course_id=course_id, chapter_id=chapter_id, user_id=user_id
        )
        if chapter is None:
            raise CLOChapterNotFoundError(f"Chapter '{chapter_id}' not found.")

        mapped = await self.clo_repo.replace_chapter_clos(
            chapter_id=chapter_id,
            course_id=course_id,
            user_id=user_id,
            clo_ids=clo_ids,
        )
        # Keep denormalized chapter.clo_ids synced
        await self.chapter_repo.update(chapter, clo_ids=[str(c.id) for c in mapped])
        return [CLODTO.from_orm(c) for c in mapped]

    async def extract_clos_from_syllabus(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        plan_code: str = "free",
        document_id: uuid.UUID | None = None,
    ) -> list[CLODTO]:
        """Extract CLOs from the course's syllabus document using AI (with regex fallback).

        Never swallows QuotaError / TokenBudgetUnavailableError (Audit #39).
        """
        course = await self._require_course(course_id, user_id)
        if self.document_repo is None or self.chunk_repo is None:
            raise CLOServiceError("Document/Chunk repositories are not configured.")

        docs, _ = await self.document_repo.list_documents(
            user_id=user_id,
            course_id=course_id,
            status="embedded",
            limit=50,
        )
        target_docs = []
        if document_id is not None:
            target_docs = [d for d in docs if d.id == document_id]
        else:
            target_docs = [d for d in docs if getattr(d, "document_role", "") == "syllabus"]
            if not target_docs:
                target_docs = docs[:3]

        if not target_docs:
            raise CLOValidationError("Chưa có tài liệu đề cương (hoặc tài liệu đã xử lý) để trích xuất CLO.")

        raw_texts: list[str] = []
        for doc in target_docs[:3]:
            chunks = await self.chunk_repo.get_text_chunks_by_document(doc.id)
            raw_texts.extend(c.content.strip() for c in chunks if c.content and c.content.strip())

        if not raw_texts:
            raise CLOValidationError("Tài liệu đề cương chưa có nội dung văn bản để trích xuất CLO.")

        budget = get_feature_token_budget("clo_extract")
        safe_course_name = sanitize_clo_text(course.name, self.sanitizer, max_length=150)
        packed = raw_texts[:25]

        extracted_items: list[dict[str, str]] = []
        start_time = time.monotonic()

        if self.gemini_adapter is not None:
            system_base = (
                "Bạn là chuyên gia phân tích đề cương đại học của hệ thống EduSense.\n"
                "Nhiệm vụ: Trích xuất danh sách Chuẩn đầu ra môn học (CLO — Course Learning Outcomes) "
                "từ tài liệu đề cương trong khối ngữ cảnh bên dưới.\n"
                "Yêu cầu BẮT BUỘC:\n"
                "- Trả về JSON với trường 'clos': danh sách {code, description}.\n"
                "- Chuẩn hóa mã code ngắn gọn, duy nhất (ví dụ: CLO1, CLO2, ...).\n"
                "- CHỈ xuất duy nhất 1 bản bằng TIẾNG VIỆT cho mỗi CLO.\n"
                "- Nếu đề cương là song ngữ Việt - Anh (có cả dòng/bảng tiếng Việt và tiếng Anh "
                "cho cùng một chuẩn đầu ra), TUYỆT ĐỐI KHÔNG tách thành 2 CLO (1 tiếng Anh, "
                "1 tiếng Việt) và KHÔNG kèm bản dịch tiếng Anh trong mô tả.\n"
                "- Nếu đề cương gốc chỉ viết bằng tiếng Anh, hãy dịch chính xác toàn bộ mô tả sang tiếng Việt.\n"
                "- Chỉ trích xuất nội dung chuẩn đầu ra học thuật; bỏ qua thông tin hành chính/giảng viên."
            )
            budgeted = fit_prompt_to_budget(
                sanitizer=self.sanitizer,
                system_base=system_base,
                user_query=f"Trích xuất danh sách Chuẩn đầu ra (CLO) cho môn học: {safe_course_name}",
                contexts=raw_texts,
                response_schema=_ExtractedCLOResponse,
                feature="clo_extract",
            )
            packed = list(budgeted.kept_contexts) or packed

            # Fail-closed daily token budget check (Audit #4, #5, #39)
            route_to_ollama = False
            if self.token_budget_service is not None:
                est_tokens = budgeted.total_input_tokens + budget.max_output_tokens
                decision = await self.token_budget_service.check_and_reserve_daily_tokens(
                    user_id=user_id,
                    estimated_tokens=est_tokens,
                    plan_code=plan_code,
                )
                route_to_ollama = decision.route_to_ollama

            # Never swallow QuotaError or TokenBudgetUnavailableError (Audit #39)
            try:
                if self.quota_service is not None:
                    async with self.quota_service.reserve(user_id=user_id, plan_code=plan_code):
                        ai_resp: _ExtractedCLOResponse = await self.gemini_adapter.agenerate_structured(
                            prompt=budgeted.user_content,
                            response_schema=_ExtractedCLOResponse,
                            system_instruction=budgeted.system_instruction,
                            route_to_ollama=route_to_ollama,
                        )
                else:
                    ai_resp = await self.gemini_adapter.agenerate_structured(
                        prompt=budgeted.user_content,
                        response_schema=_ExtractedCLOResponse,
                        system_instruction=budgeted.system_instruction,
                        route_to_ollama=route_to_ollama,
                    )

                extracted_items = normalize_vietnamese_clos(
                    [
                        {"code": c.code.strip().upper(), "description": c.description.strip()}
                        for c in (ai_resp.clos or [])
                        if c.code.strip() and c.description.strip()
                    ]
                )
                await self._log_ai_call(
                    user_id=user_id,
                    feature="clo_extract",
                    latency_ms=int((time.monotonic() - start_time) * 1000),
                    status="success",
                )
            except (QuotaError, TokenBudgetUnavailableError):
                raise
            except (GeminiAdapterError, Exception) as exc:
                logger.warning("AI CLO extraction failed for course %s, falling back to regex: %s", course_id, exc)
                await self._log_ai_call(
                    user_id=user_id,
                    feature="clo_extract",
                    latency_ms=int((time.monotonic() - start_time) * 1000),
                    status="failed",
                    error_message=str(exc),
                )

        if not extracted_items:
            extracted_items = self._regex_extract_clos(packed)

        if not extracted_items:
            return await self.list_course_clos(course_id=course_id, user_id=user_id)

        await self.clo_repo.upsert_bulk(
            course_id=course_id,
            user_id=user_id,
            items=extracted_items,
            source="syllabus_ai",
        )
        await self._sync_course_syllabus_clos(course_id, user_id)
        return await self.list_course_clos(course_id=course_id, user_id=user_id)

    async def auto_map_clos_to_chapters(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        plan_code: str = "free",
    ) -> dict[str, list[str]]:
        """Auto-map course CLOs to chapters with sanitized prompts, token budget & usage logging (#14, #39)."""
        await self._require_course(course_id, user_id)
        if self.chapter_repo is None:
            raise CLOServiceError("ChapterRepository is not configured.")

        clos = await self.clo_repo.list_by_course(course_id=course_id, user_id=user_id)
        chapters = await self.chapter_repo.list_by_course(course_id=course_id, user_id=user_id)
        if not clos or not chapters:
            return {}

        code_to_clo_id = {c.code.strip().upper(): c.id for c in clos}
        clo_id_to_desc_tokens = {
            c.id: set(re.findall(r"\w{3,}", c.description.lower())) for c in clos
        }
        default_clo_id = clos[0].id
        chapter_snapshots = [
            (ch.id, ch.chapter_index, ch.title, ch.short_description or "") for ch in chapters
        ]
        chapter_indices = {idx for _chid, idx, _t, _d in chapter_snapshots}
        mapped_result: dict[int, list[uuid.UUID]] = {}

        if self.gemini_adapter is not None:
            clo_context = build_sanitized_clo_context(clos, self.sanitizer)
            chapter_lines = [
                f"- Chương {idx}: {sanitize_clo_text(title, self.sanitizer, 160)} | "
                f"{sanitize_clo_text(short_desc, self.sanitizer, 220)}"
                for _chid, idx, title, short_desc in chapter_snapshots[:30]
            ]
            # Close read transaction before LLM call so Postgres does not stay idle in transaction
            await self._commit_if_chapter_session()
            system_base = (
                "Bạn là trợ lý sư phạm EduSense. Hãy ánh xạ mỗi chương học với các mã CLO phù hợp "
                "chỉ sử dụng đúng các mã CLO có trong danh sách ngữ cảnh. Trả về JSON {mappings: [{chapter_index,"
                " clo_codes}]}."
            )
            isolated = self.sanitizer.build_isolated_prompt(
                system_base=system_base,
                user_query="Ánh xạ các chương học với mã CLO tương ứng.",
                retrieved_contexts=[clo_context, "\n".join(chapter_lines)],
            )
            budget = get_feature_token_budget("clo_extract")
            start_time = time.monotonic()

            route_to_ollama = False
            if self.token_budget_service is not None:
                est = count_tokens(isolated.system_instruction) + count_tokens(isolated.user_content) + budget.max_output_tokens  # noqa: E501
                decision = await self.token_budget_service.check_and_reserve_daily_tokens(
                    user_id=user_id, estimated_tokens=est, plan_code=plan_code
                )
                route_to_ollama = decision.route_to_ollama

            try:
                if self.quota_service is not None:
                    async with self.quota_service.reserve(user_id=user_id, plan_code=plan_code):
                        resp: _AutoMapCLOResponse = await self.gemini_adapter.agenerate_structured(
                            prompt=isolated.user_content,
                            response_schema=_AutoMapCLOResponse,
                            system_instruction=isolated.system_instruction,
                            route_to_ollama=route_to_ollama,
                        )
                else:
                    resp = await self.gemini_adapter.agenerate_structured(
                        prompt=isolated.user_content,
                        response_schema=_AutoMapCLOResponse,
                        system_instruction=isolated.system_instruction,
                        route_to_ollama=route_to_ollama,
                    )

                for entry in resp.mappings or []:
                    if entry.chapter_index in chapter_indices:
                        valid_codes = filter_valid_clo_codes(entry.clo_codes, clos)
                        mapped_result[entry.chapter_index] = [
                            code_to_clo_id[c.upper()] for c in valid_codes if c.upper() in code_to_clo_id
                        ]
                await self._log_ai_call(
                    user_id=user_id,
                    feature="clo_auto_map",
                    latency_ms=int((time.monotonic() - start_time) * 1000),
                    status="success",
                )
            except (QuotaError, TokenBudgetUnavailableError):
                raise
            except (GeminiAdapterError, Exception) as exc:
                logger.warning("AI CLO auto-map failed for course %s: %s", course_id, exc)
                await self._log_ai_call(
                    user_id=user_id,
                    feature="clo_auto_map",
                    latency_ms=int((time.monotonic() - start_time) * 1000),
                    status="failed",
                    error_message=str(exc),
                )

        # Deterministic keyword-overlap fallback for any unmapped chapter (keyed by chapter_id)
        snapshot_to_clo_ids: dict[uuid.UUID, list[uuid.UUID]] = {}
        for chid, ch_idx, ch_title, ch_short_desc in chapter_snapshots:
            clo_ids = mapped_result.get(ch_idx)
            if clo_ids is None:
                ch_tokens = set(re.findall(r"\w{3,}", f"{ch_title} {ch_short_desc}".lower()))
                scored: list[tuple[int, uuid.UUID]] = []
                for clo_id, clo_tokens in clo_id_to_desc_tokens.items():
                    overlap = len(ch_tokens & clo_tokens)
                    if overlap > 0:
                        scored.append((overlap, clo_id))
                scored.sort(key=lambda x: x[0], reverse=True)
                clo_ids = [cid for _, cid in scored[:3]] or [default_clo_id]
            snapshot_to_clo_ids[chid] = clo_ids

        # Acquire course lock and re-fetch chapters fresh BEFORE persisting mappings & chapter.clo_ids
        await self._acquire_chapter_lock(course_id, lock_timeout_ms=3000)
        fresh_chapters = await self.chapter_repo.list_by_course(course_id=course_id, user_id=user_id)
        live_chapters = {ch.id: ch for ch in fresh_chapters}
        dropped_ids = sorted(str(cid) for cid in (snapshot_to_clo_ids.keys() - live_chapters.keys()))
        if dropped_ids:
            logger.info(
                "Skipping CLO auto-map persistence for chapters removed or merged during LLM call in course %s: %s",
                course_id,
                dropped_ids,
            )
        chapter_to_clo_ids: dict[uuid.UUID, list[uuid.UUID]] = {
            cid: cids
            for cid, cids in snapshot_to_clo_ids.items()
            if cid in live_chapters
        }
        if not chapter_to_clo_ids:
            return {}

        summary_out: dict[str, list[str]] = {}
        if isinstance(self.clo_repo, CLORepository) and hasattr(self.clo_repo, "session"):
            persisted_map = await self.clo_repo.replace_chapters_clos_bulk(
                chapter_to_clo_ids=chapter_to_clo_ids,
                course_id=course_id,
                user_id=user_id,
            )
            for ch in fresh_chapters:
                if ch.id not in chapter_to_clo_ids:
                    continue
                persisted = persisted_map.get(ch.id, [])
                await self.chapter_repo.update(ch, clo_ids=[str(c.id) for c in persisted])
                summary_out[str(ch.id)] = [c.code for c in persisted]
        else:
            for ch in fresh_chapters:
                if ch.id not in chapter_to_clo_ids:
                    continue
                persisted = await self.clo_repo.replace_chapter_clos(
                    chapter_id=ch.id,
                    course_id=course_id,
                    user_id=user_id,
                    clo_ids=chapter_to_clo_ids[ch.id],
                )
                await self.chapter_repo.update(ch, clo_ids=[str(c.id) for c in persisted])
                summary_out[str(ch.id)] = [c.code for c in persisted]

        return summary_out

    @staticmethod
    def _regex_extract_clos(texts: list[str]) -> list[dict[str, str]]:
        candidates: list[dict[str, str]] = []
        for block in texts:
            for line in block.splitlines():
                m = _FALLBACK_CLO_RE.match(line.strip())
                if not m:
                    continue
                code = re.sub(r"\s+", "", m.group(1).upper())
                desc = m.group(2).strip()
                if len(desc) >= 10:
                    candidates.append({"code": code, "description": desc})
                if len(candidates) >= 40:
                    break
        normalized = normalize_vietnamese_clos(candidates)
        return [
            {"code": str(item["code"]), "description": str(item["description"])}
            for item in normalized[:15]
        ]

    async def _log_ai_call(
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
            latency_ms=latency_ms,
            request_status=status,
            error_message=error_message,
        )


def get_clo_service(
    clo_repo: Annotated[CLORepository, Depends(get_clo_repo)],
    course_repo: Annotated[CourseRepository, Depends(get_course_repo)],
    chapter_repo: Annotated[ChapterRepository, Depends(get_chapter_repo)],
    document_repo: Annotated[DocumentRepository, Depends(get_document_repo)],
    chunk_repo: Annotated[DocumentChunkRepository, Depends(get_chunk_repo)],
    gemini_adapter: Annotated[LLMAdapterProtocol, Depends(get_llm_client)],
    usage_logger: Annotated[UsageLoggerProtocol, Depends(get_usage_logger)],
    quota_service: Annotated[AIQuotaService, Depends(get_quota_service)],
    token_budget_service: Annotated[TokenBudgetService, Depends(get_token_budget_service)],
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
        token_budget_service=token_budget_service,
        sanitizer=sanitizer,
    )


__all__ = [
    "CLOChapterNotFoundError",
    "CLOConflictError",
    "CLOCourseNotFoundError",
    "CLODTO",
    "CLONotFoundError",
    "CLOService",
    "CLOServiceError",
    "CLOValidationError",
    "ChapterLockTimeoutError",
    "build_sanitized_clo_context",
    "filter_valid_clo_codes",
    "get_clo_service",
    "normalize_vietnamese_clos",
    "sanitize_clo_text",
]
