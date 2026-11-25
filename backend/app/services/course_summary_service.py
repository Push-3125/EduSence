"""Course Summary Service for course-level synthesis and chapter extraction (NotebookLM style)."""

from __future__ import annotations

import asyncio
import inspect
import logging
import time
import uuid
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
from app.repositories.chapter_repo import ChapterRepository, get_chapter_repo
from app.repositories.chunk_repo import DocumentChunkRepository, get_chunk_repo
from app.repositories.course_repo import CourseRepository, get_course_repo
from app.repositories.course_summary_repo import (
    CourseSummaryDTO,
    CourseSummaryRepository,
    get_course_summary_repo,
)
from app.repositories.document_repo import DocumentRepository, get_document_repo
from app.services.chapter_service import CONTENT_DRIVEN_STATUS_MESSAGE
from app.services.quota_service import (
    AIQuotaService,
    QuotaError,
    get_quota_service,
)
from app.services.sanitizer import PromptSanitizer, get_prompt_sanitizer
from app.services.summary_service import (
    InvalidSummaryContentError,
    normalize_summary_markdown,
)

logger = logging.getLogger(__name__)


class CourseSummaryError(Exception):
    """Base exception for course summary domain errors."""


class CourseNotFoundError(CourseSummaryError):
    """Raised when course does not exist or access is denied."""


class CourseSummaryNotFoundError(CourseSummaryError):
    """Raised when no course summary exists yet for the requested course."""


class CourseSummaryValidationError(CourseSummaryError):
    """Raised when inline-edited course summary content is invalid."""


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


class SingleLectureSummary(BaseModel):
    title: str = Field(..., description="Short, clear title of this lecture chapter in Vietnamese")
    description: str = Field(
        ...,
        description="Concise 2-4 sentence summary of the lecture's main content to display on the chapter card",
    )
    detailed_summary: str = Field(
        ...,
        description="Detailed Markdown summary covering all main sections and takeaways of the lecture",
    )
    key_topics: list[str] = Field(default_factory=list, description="3-6 main topics in this lecture")
    key_concepts: list[ConceptItem] = Field(
        default_factory=list,
        description="2-5 core concepts/terms defined in this lecture",
    )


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
        chapter_repo: ChapterRepository | None = None,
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

    async def get_summary(
        self, user_id: uuid.UUID, course_id: uuid.UUID
    ) -> CourseSummaryDTO | None:
        """Fetch existing course summary strictly scoped to user and course."""
        summary = await self.summary_repo.get_by_course_id(course_id=course_id, user_id=user_id)
        if not summary:
            return None
        return CourseSummaryDTO.from_orm(summary)

    async def get_summary_with_syllabus_status(
        self, user_id: uuid.UUID, course_id: uuid.UUID
    ) -> tuple[CourseSummaryDTO | None, dict[str, Any]]:
        """Fetch course summary along with syllabus/content-driven status metadata."""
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

    async def update_overview(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        content: str,
    ) -> CourseSummaryDTO:
        """Overwrite course-level overview Markdown in place and mark is_edited=True (0 AI tokens)."""
        try:
            clean_content = normalize_summary_markdown(content)
        except InvalidSummaryContentError as exc:
            raise CourseSummaryValidationError(str(exc)) from exc

        course = await self.course_repo.get_by_id(course_id=course_id, user_id=user_id)
        if not course:
            raise CourseNotFoundError(f"Course {course_id} not found or access denied.")

        if hasattr(self.summary_repo, "update_overview_content"):
            updated = await self.summary_repo.update_overview_content(
                course_id=course_id,
                user_id=user_id,
                content=clean_content,
            )
        else:
            existing = await self.summary_repo.get_by_course_id(
                course_id=course_id,
                user_id=user_id,
            )
            if existing is not None:
                existing.overview = clean_content
                existing.is_edited = True
            updated = existing

        if not updated:
            raise CourseSummaryNotFoundError(
                f"No summary exists yet for course {course_id}."
            )
        return CourseSummaryDTO.from_orm(updated)

    async def generate_or_update_summary(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        plan_code: str = "free",
        force_refresh: bool = False,
        overwrite_edited: bool = False,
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

        # Sort documents chronologically by filename/title so chapters follow lecture order
        sorted_docs = sorted(
            docs,
            key=lambda d: ((d.original_file_name or d.title or "").lower(), d.created_at),
        )
        source_doc_ids = [d.id for d in sorted_docs]

        has_syllabus = bool(getattr(course, "has_syllabus", False) or False)
        syllabus_clos = getattr(course, "syllabus_clos", None)

        existing_chapters_list: list[Any] = []
        existing_by_idx: dict[int, Any] = {}
        existing_by_doc_id: dict[uuid.UUID, Any] = {}
        if self.chapter_repo is not None and hasattr(self.chapter_repo, "list_by_course"):
            raw_existing_ch: Any = self.chapter_repo.list_by_course(
                course_id=course_id,
                user_id=user_id,
            )
            if inspect.isawaitable(raw_existing_ch):
                raw_existing_ch = await raw_existing_ch
            if isinstance(raw_existing_ch, list):
                existing_chapters_list = raw_existing_ch
                for ch in raw_existing_ch:
                    existing_by_idx[int(ch.chapter_index)] = ch
                    src_doc = getattr(ch, "source_document_id", None)
                    if src_doc is not None:
                        existing_by_doc_id[src_doc] = ch

        chapters_data: list[dict[str, Any]] = []
        concepts_data: list[dict[str, Any]] = []
        detailed_by_idx: dict[int, str] = {}
        doc_id_by_idx: dict[int, uuid.UUID] = {}
        overview_text: str = ""

        start_time = time.monotonic()

        # When a course has multiple lecture files and no syllabus, read EVERY file completely
        # and summarize 1 file -> 1 chapter so no lecture is skipped or merged arbitrarily.
        if not has_syllabus and len(sorted_docs) > 1:
            per_file_contexts: list[tuple[int, Any, list[str]]] = []
            preserved_edited_rows: list[tuple[int, Any, Any]] = []
            for idx, doc in enumerate(sorted_docs, start=1):
                matched_ch = existing_by_doc_id.get(doc.id) or existing_by_idx.get(idx)
                if (
                    not overwrite_edited
                    and matched_ch is not None
                    and bool(getattr(matched_ch, "is_edited", False))
                    and getattr(matched_ch, "detailed_summary", None)
                ):
                    preserved_edited_rows.append((idx, doc, matched_ch))
                    continue

                chunks = await self.chunk_repo.get_text_chunks_by_document(doc.id)
                doc_texts = [
                    c.content.strip()
                    for c in chunks
                    if c.content and c.content.strip()
                ]
                if doc_texts:
                    per_file_contexts.append((idx, doc, doc_texts[:60]))

            if not per_file_contexts and not preserved_edited_rows:
                raise NoEmbeddedDocumentsError(
                    "Không tìm thấy nội dung văn bản trong các tài liệu của môn học."
                )

            sem = asyncio.Semaphore(4)

            async def _summarize_one_file(
                chap_idx: int,
                doc: Any,
                doc_texts: list[str],
            ) -> tuple[int, Any, SingleLectureSummary]:
                doc_label = doc.title or doc.original_file_name or f"Bài {chap_idx}"
                sys_prompt = (
                    f"Bạn là chuyên gia sư phạm của hệ thống EduSense (nền tảng hỗ trợ tự học cho mọi người muốn học: học sinh, sinh viên, người đi làm...). "
                    f"Hãy đọc toàn bộ nội dung bài giảng '{doc_label}' thuộc môn học '{course.name}' và tóm tắt thành Chương {chap_idx}.\n"
                    f"QUY TẮC BẮT BUỘC:\n"
                    f"- Trang tóm tắt là nơi học viên học kiến thức trực tiếp: phải trình bày ĐẦY ĐỦ, SÂU SẮC các khái niệm, nguyên lý, cơ chế, phương pháp và ví dụ cốt lõi, KHÔNG viết sơ sài vài dòng.\n"
                    f"- TUYỆT ĐỐI KHÔNG tóm tắt hay nhắc lại thông tin hành chính của tài liệu (mã môn, số tín chỉ, số giờ giảng dạy/tiểu luận, nhà xuất bản, bậc đào tạo, tỷ lệ điểm chuyên cần/giữa kỳ/cuối kỳ).\n"
                    f"- Luôn xưng hô là 'hệ thống' và gọi người học là 'học viên'.\n"
                    f"Yêu cầu:\n"
                    f"- 'title': Tên chương ngắn gọn, súc tích bằng tiếng Việt (không cần ghi lặp 'Chương {chap_idx}:' ở đầu).\n"
                    f"- 'description': Bản tóm lược 3-5 câu nêu bật nội dung kiến thức trọng tâm của bài.\n"
                    f"- 'detailed_summary': Bản tóm tắt kiến thức chi tiết, có chiều sâu dạng Markdown (định nghĩa, phân tích, công thức/ví dụ minh họa, điểm cần nhớ) để học viên có thể tự học trọn vẹn.\n"
                    f"- 'key_topics': 3-6 chủ đề kiến thức chính.\n"
                    f"- 'key_concepts': 3-5 khái niệm/thuật ngữ quan trọng (gán chapter_index={chap_idx}).\n\n"
                    f"{AI_OUTPUT_FORMAT_INSTRUCTIONS}\n\n"
                    f"{AI_JSON_FORMAT_INSTRUCTIONS}"
                )
                isolated = self.sanitizer.build_isolated_prompt(
                    system_base=sys_prompt,
                    user_query=f"Đọc toàn bộ tài liệu '{doc_label}' và tóm tắt nội dung chính thành Chương {chap_idx}.",
                    retrieved_contexts=doc_texts,
                )
                async with sem:
                    summary_obj: SingleLectureSummary = await self.gemini_adapter.agenerate_structured(
                        prompt=isolated.user_content,
                        response_schema=SingleLectureSummary,
                        system_instruction=isolated.system_instruction,
                    )
                return chap_idx, doc, summary_obj

            results: list[tuple[int, Any, SingleLectureSummary]] = []
            if per_file_contexts:
                async with self.quota_service.reserve(user_id=user_id, plan_code=plan_code):
                    try:
                        results = list(
                            await asyncio.gather(
                                *[
                                    _summarize_one_file(chap_idx, doc, doc_texts)
                                    for chap_idx, doc, doc_texts in per_file_contexts
                                ]
                            )
                        )
                    except (QuotaError, GeminiAdapterError):
                        raise
                    except Exception as exc:
                        logger.error("Per-lecture summary generation failed: %s", exc)
                        raise CourseSummaryError(f"Không thể tạo tóm tắt môn học qua AI: {exc}") from exc

            merged_entries: list[tuple[int, Any, SingleLectureSummary | None, Any]] = [
                (chap_idx, doc, item, None) for chap_idx, doc, item in results
            ] + [
                (chap_idx, doc, None, edited_ch)
                for chap_idx, doc, edited_ch in preserved_edited_rows
            ]

            for chap_idx, doc, item, edited_ch in sorted(merged_entries, key=lambda r: r[0]):
                if edited_ch is not None:
                    clean_title = (edited_ch.title or doc.title or f"Bài {chap_idx}").strip()
                    clean_desc = (edited_ch.short_description or "").strip()
                    chapters_data.append(
                        {
                            "chapter_index": chap_idx,
                            "title": clean_title,
                            "description": clean_desc,
                            "key_topics": list(edited_ch.key_topics or []),
                        }
                    )
                    for kc_dict in list(edited_ch.key_concepts or []):
                        if isinstance(kc_dict, dict):
                            kc_copy = dict(kc_dict)
                            kc_copy["chapter_index"] = chap_idx
                            concepts_data.append(kc_copy)
                    detailed_by_idx[chap_idx] = edited_ch.detailed_summary.strip()
                    doc_id_by_idx[chap_idx] = doc.id
                elif item is not None:
                    clean_title = (item.title or doc.title or f"Bài {chap_idx}").strip()
                    chapters_data.append(
                        {
                            "chapter_index": chap_idx,
                            "title": clean_title,
                            "description": item.description.strip(),
                            "key_topics": list(item.key_topics or []),
                        }
                    )
                    for kc in item.key_concepts or []:
                        kc_dump = kc.model_dump()
                        kc_dump["chapter_index"] = chap_idx
                        concepts_data.append(kc_dump)
                    detailed_by_idx[chap_idx] = (
                        item.detailed_summary.strip()
                        if item.detailed_summary and item.detailed_summary.strip()
                        else f"## {clean_title}\n\n{item.description.strip()}"
                    )
                    doc_id_by_idx[chap_idx] = doc.id

            bullet_lines = [
                f"- Chương {c['chapter_index']} ({c['title']}): {c['description']}"
                for c in chapters_data
            ]
            overview_text = (
                f"Môn học {course.name} gồm {len(chapters_data)} bài giảng/chương trọng tâm được tổng hợp đầy đủ từ toàn bộ tài liệu môn học:\n\n"
                + "\n".join(bullet_lines[:6])
                + ("\n..." if len(bullet_lines) > 6 else "")
            )
        else:
            # Single-document / syllabus-guided multi-chapter extraction
            all_chunks: list[str] = []
            edited_chapter_contexts: list[str] = []
            if not overwrite_edited:
                for ch in existing_chapters_list:
                    if bool(getattr(ch, "is_edited", False)) and getattr(ch, "detailed_summary", None):
                        edited_chapter_contexts.append(
                            f"[BẢN TÓM TẮT CHƯƠNG MỚI NHẤT ĐÃ CHỈNH SỬA — Chương {ch.chapter_index}: {ch.title}]\n"
                            f"{ch.detailed_summary.strip()}"
                        )

            for doc in sorted_docs:
                chunks = await self.chunk_repo.get_text_chunks_by_document(doc.id)
                for c in chunks:
                    if c.content and c.content.strip():
                        all_chunks.append(f"[Tài liệu: {doc.title}] {c.content.strip()}")

            if not all_chunks and not edited_chapter_contexts:
                raise NoEmbeddedDocumentsError(
                    "Không tìm thấy nội dung văn bản trong các tài liệu của môn học."
                )

            sampled_chunks = [
                *edited_chapter_contexts,
                *all_chunks[: max(10, 60 - len(edited_chapter_contexts))],
            ]

            syllabus_clause = (
                f"Chuẩn đầu ra môn học (CLOs) từ Đề cương: {list(syllabus_clos)[:12]}. "
                f"Hãy căn chỉnh cây chương mục và khái niệm cốt lõi bám sát các CLOs này.\n"
                if has_syllabus and isinstance(syllabus_clos, list) and syllabus_clos
                else "Môn học chưa có Đề cương riêng — hãy tổng hợp trực tiếp từ nội dung các tài liệu bài giảng (content-driven).\n"
            )
            edited_priority_clause = (
                "- ƯU TIÊN BẢN TÓM TẮT ĐÃ CHỈNH SỬA: Nếu trong ngữ cảnh có '[BẢN TÓM TẮT CHƯƠNG MỚI NHẤT ĐÃ CHỈNH SỬA]', BẮT BUỘC tổng hợp overview và khái niệm bám sát nội dung mới nhất đó.\n"
                if edited_chapter_contexts
                else ""
            )
            system_base = (
                f"Bạn là chuyên gia sư phạm của hệ thống EduSense (nền tảng tự học dành cho học viên thuộc mọi đối tượng). "
                f"Nhiệm vụ của hệ thống là tổng hợp toàn bộ kiến thức học thuật của môn học '{course.name}', "
                f"bóc tách cây chương mục học tập (Chapters) theo thứ tự logic sư phạm và liệt kê các khái niệm cốt lõi (Key Concepts). "
                f"{syllabus_clause}"
                f"QUY TẮC BẮT BUỘC:\n"
                f"{edited_priority_clause}"
                f"- Chỉ tóm tắt NỘI DUNG KIẾN THỨC CHUYÊN MÔN (các học thuyết, nguyên lý, phương pháp, khái niệm, mạch logic kiến thức) để học viên học được kiến thức thật sự.\n"
                f"- TUYỆT ĐỐI KHÔNG tóm tắt hay đưa vào các thông tin hành chính/đặc điểm riêng của tài liệu như: mã môn học, số tín chỉ, số giờ giảng dạy/tiểu luận, nhà xuất bản, đối tượng bậc học, tỷ lệ đánh giá chuyên cần/giữa kỳ/cuối kỳ.\n"
                f"- Luôn gọi người học là 'học viên' (không mặc định là 'sinh viên').\n"
                f"Yêu cầu:\n"
                f"1. 'overview': Bản tổng quan kiến thức cốt lõi đầy đủ, sâu sắc và mạch lạc về những nội dung tri thức trọng tâm của môn học.\n"
                f"2. 'chapters': Danh sách các chương học được bóc tách từ tài liệu (phải có chapter_index từ 1, title, description giàu nội dung kiến thức, key_topics).\n"
                f"3. 'key_concepts': Các thuật ngữ/khái niệm quan trọng nhất, định nghĩa đầy đủ rõ ràng kèm chapter_index tương ứng.\n"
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

            chapters_data = []
            for ch_item in generated.chapters or []:
                c_dump = ch_item.model_dump()
                c_idx = int(c_dump.get("chapter_index") or 1)
                prev_ch = existing_by_idx.get(c_idx)
                if (
                    not overwrite_edited
                    and prev_ch is not None
                    and bool(getattr(prev_ch, "is_edited", False))
                ):
                    c_dump["title"] = prev_ch.title
                    c_dump["description"] = prev_ch.short_description
                    detailed_by_idx[c_idx] = prev_ch.detailed_summary
                chapters_data.append(c_dump)
            concepts_data = [k.model_dump() for k in (generated.key_concepts or [])]
            overview_text = generated.overview or f"Tổng quan kiến thức môn học {course.name}"

        latency_ms = int((time.monotonic() - start_time) * 1000)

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
        upsert_sum_kwargs: dict[str, Any] = {
            "course_id": course_id,
            "user_id": user_id,
            "overview": overview_text or f"Tổng quan kiến thức môn học {course.name}",
            "chapters": chapters_data,
            "key_concepts": concepts_data,
            "source_document_ids": source_doc_ids,
            "model_name": resolved_model,
            "status": "completed",
        }
        upsert_sum_sig = inspect.signature(self.summary_repo.upsert_summary)
        if "preserve_edited_overview" in upsert_sum_sig.parameters:
            upsert_sum_kwargs["preserve_edited_overview"] = not overwrite_edited
        if "is_edited" in upsert_sum_sig.parameters:
            upsert_sum_kwargs["is_edited"] = False
        summary = await self.summary_repo.upsert_summary(**upsert_sum_kwargs)

        # 8b. Sync extracted chapters into course_chapters table so ChapterDetailPage works
        old_ch_indices: set[int] = set(existing_by_idx.keys())
        updated_ch_indices: set[int] = set()
        if self.chapter_repo is not None:
            upsert_ch_sig = inspect.signature(self.chapter_repo.upsert_chapter)
            supports_preserve_edited = "preserve_edited" in upsert_ch_sig.parameters
            supports_is_edited = "is_edited" in upsert_ch_sig.parameters

            for pos, chap in enumerate(chapters_data, start=1):
                chap_idx = int(chap.get("chapter_index") or pos)
                updated_ch_indices.add(chap_idx)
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
                existing_ch = await self.chapter_repo.get_by_course_and_index(
                    course_id=course_id,
                    chapter_index=chap_idx,
                    user_id=user_id,
                )
                detailed_md = (
                    detailed_by_idx[chap_idx]
                    if chap_idx in detailed_by_idx
                    else (
                        existing_ch.detailed_summary
                        if existing_ch and existing_ch.detailed_summary and existing_ch.detailed_summary.strip()
                        else f"## {chap_title}\n\n{chap_desc}"
                    )
                )
                ch_kwargs: dict[str, Any] = {
                    "course_id": course_id,
                    "user_id": user_id,
                    "chapter_index": chap_idx,
                    "title": chap_title,
                    "source_document_id": (
                        doc_id_by_idx[chap_idx]
                        if chap_idx in doc_id_by_idx
                        else (
                            existing_ch.source_document_id
                            if existing_ch and existing_ch.source_document_id
                            else (source_doc_ids[0] if source_doc_ids else None)
                        )
                    ),
                    "short_description": chap_desc,
                    "detailed_summary": detailed_md,
                    "key_topics": chap_topics,
                    "key_concepts": chap_concepts,
                    "start_page": existing_ch.start_page if existing_ch else None,
                    "end_page": existing_ch.end_page if existing_ch else None,
                    "start_chunk_index": existing_ch.start_chunk_index if existing_ch else None,
                    "end_chunk_index": existing_ch.end_chunk_index if existing_ch else None,
                    "source_mode": existing_ch.source_mode if existing_ch else "lecture_1to1",
                    "status": "ready",
                }
                if supports_preserve_edited:
                    ch_kwargs["preserve_edited"] = not overwrite_edited
                if supports_is_edited:
                    ch_kwargs["is_edited"] = (
                        bool(getattr(existing_ch, "is_edited", False))
                        if (existing_ch is not None and not overwrite_edited)
                        else False
                    )
                await self.chapter_repo.upsert_chapter(**ch_kwargs)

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

        # 10. Commit summary & chapters, then dispatch async post-summary assessment generation
        for repo in (self.summary_repo, self.chapter_repo):
            sess = getattr(repo, "session", None)
            if sess is not None and hasattr(sess, "commit"):
                commit_res = sess.commit()
                if inspect.isawaitable(commit_res):
                    await commit_res

        new_ch_indices = sorted(updated_ch_indices - old_ch_indices)

        try:
            from app.worker.tasks.question_tasks import generate_course_assessments_task

            generate_course_assessments_task.delay(
                str(course_id),
                str(user_id),
                plan_code=plan_code,
                run_key=f"{course_id}:{uuid.uuid4().hex}",
                new_ch_indices=new_ch_indices,
            )
            logger.info(
                "Dispatched generate_course_assessments_task for course=%s user=%s",
                course_id,
                user_id,
            )
        except Exception as exc:
            logger.warning("Failed to dispatch generate_course_assessments_task: %s", exc)

        return CourseSummaryDTO.from_orm(summary)


def get_course_summary_service(
    course_repo: Annotated[CourseRepository, Depends(get_course_repo)],
    document_repo: Annotated[DocumentRepository, Depends(get_document_repo)],
    chunk_repo: Annotated[DocumentChunkRepository, Depends(get_chunk_repo)],
    summary_repo: Annotated[CourseSummaryRepository, Depends(get_course_summary_repo)],
    chapter_repo: Annotated[ChapterRepository, Depends(get_chapter_repo)],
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
        chapter_repo=chapter_repo,
    )


__all__ = [
    "ChapterItem",
    "ConceptItem",
    "CourseNotFoundError",
    "CourseSummaryError",
    "CourseSummaryNotFoundError",
    "CourseSummaryService",
    "CourseSummaryValidationError",
    "GeneratedCourseSummary",
    "NoEmbeddedDocumentsError",
    "get_course_summary_service",
]
