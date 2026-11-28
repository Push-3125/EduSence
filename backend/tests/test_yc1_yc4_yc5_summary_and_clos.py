"""Comprehensive tests for EduSense Upgrade YC 1, YC 4, and YC 5.

Covers:
- YC 1: Inline summary editing (document_summaries, course_chapters, course_summaries),
  is_edited=True & updated_at overwrite, tenant isolation, and downstream propagation
  into chapter_cluster synthesis and question generation.
- YC 4: 3 progress scope modes (chapter_current, chapter_cluster, document_outline),
  rejection of full_document, fixed exam-review format, 0 raw PDF reads in chapter_cluster,
  and 1-summary-per-chapter overwrite guard (409 unless confirm_overwrite=True).
- YC 5: Course CLO manual CRUD, AI extraction from Syllabus + auto chapter mapping,
  chapter_clo_mappings strict prompt scoping (chapter X receives ONLY chapter X CLOs),
  fallback banner when course has 0 CLOs, and clo_ids / clo_codes persistence on summaries & questions.
"""

from __future__ import annotations

import sys
import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.core.security import create_access_token
from app.main import app
from app.providers.gemini_adapter import get_gemini_adapter
from app.providers.usage_logger import AIUsageLogger, get_ai_usage_logger
from app.repositories.chapter_repo import CourseChapter, get_chapter_repo
from app.repositories.chunk_repo import DocumentChunk, get_chunk_repo
from app.repositories.clo_repo import CourseCLO, get_clo_repo
from app.repositories.course_repo import Course, get_course_repo
from app.repositories.course_summary_repo import (
    CourseSummary,
    CourseSummarySession,
    get_course_summary_repo,
    get_course_summary_session_repo,
)
from app.repositories.document_repo import Document, get_document_repo
from app.repositories.question_repo import Question, QuestionBank
from app.repositories.summary_repo import DocumentSummary, get_summary_repo
from app.repositories.user_repo import Role, User, UserProfile, get_user_repo
from app.services.clo_service import (
    MISSING_CLO_BANNER_MESSAGE,
    ChapterCLOMappingBatch,
    ChapterCLOMappingItem,
    ExtractedCLOBatch,
    ExtractedCLOItem,
    sanitize_summary_clo_tags,
)
from app.services.course_summary_service import (
    ChapterItem,
    ConceptItem,
    CourseSummaryService,
    GeneratedCourseSummary,
    SingleLectureSummary,
)
from app.services.question_generation_service import (
    GeneratedQuestionItem,
    GeneratedQuestionSet,
    QuestionGenerationService,
)
from app.services.quota_service import get_quota_service
from app.services.sanitizer import get_prompt_sanitizer

# ---------------------------------------------------------------------------
# In-Memory Repositories
# ---------------------------------------------------------------------------


class InMemoryUserRepo:
    def __init__(self) -> None:
        self.users: dict[uuid.UUID, User] = {}

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        return self.users.get(user_id)

    def add_user(self, email: str, plan: str = "free") -> User:
        uid = uuid.uuid4()
        now = datetime.now(UTC)
        role = Role(id=uuid.uuid4(), name="student", description="student", created_at=now, updated_at=now)
        user = User(
            id=uid,
            email=email,
            password_hash="hashed",
            is_active=True,
            is_email_verified=True,
            current_plan_code=plan,
            created_at=now,
            updated_at=now,
        )
        user.roles = [role]
        user.profile = UserProfile(user_id=uid, full_name=email, created_at=now, updated_at=now)
        self.users[uid] = user
        return user


class InMemoryCourseRepo:
    def __init__(self) -> None:
        self.courses: dict[uuid.UUID, Course] = {}

    def add_course(self, user_id: uuid.UUID, name: str = "Cấu trúc Dữ liệu") -> Course:
        now = datetime.now(UTC)
        c = Course(
            id=uuid.uuid4(),
            user_id=user_id,
            name=name,
            status="active",
            has_syllabus=False,
            syllabus_clos=[],
            reference_mode="content_driven",
            created_at=now,
            updated_at=now,
        )
        self.courses[c.id] = c
        return c

    async def get_by_id_and_user(self, course_id: uuid.UUID, user_id: uuid.UUID) -> Course | None:
        c = self.courses.get(course_id)
        return c if c and c.user_id == user_id else None

    async def get_by_id(self, course_id: uuid.UUID, user_id: uuid.UUID) -> Course | None:
        return await self.get_by_id_and_user(course_id, user_id)

    async def update_syllabus_metadata(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        syllabus_clos: list[Any],
        has_syllabus: bool = True,
        reference_mode: str = "syllabus",
    ) -> Course | None:
        c = await self.get_by_id_and_user(course_id, user_id)
        if not c:
            return None
        c.syllabus_clos = syllabus_clos
        c.has_syllabus = has_syllabus
        c.reference_mode = reference_mode
        c.updated_at = datetime.now(UTC)
        return c

    async def increment_question_generation_count(
        self, course_id: uuid.UUID, user_id: uuid.UUID
    ) -> int:
        return 1


class InMemoryChapterRepo:
    def __init__(self) -> None:
        self.chapters: dict[uuid.UUID, CourseChapter] = {}

    def add_chapter(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        chapter_index: int,
        title: str,
        detailed_summary: str = "",
        source_document_id: uuid.UUID | None = None,
        is_edited: bool = False,
        clo_ids: list[str] | None = None,
    ) -> CourseChapter:
        now = datetime.now(UTC)
        ch = CourseChapter(
            id=uuid.uuid4(),
            course_id=course_id,
            user_id=user_id,
            source_document_id=source_document_id,
            chapter_index=chapter_index,
            title=title,
            short_description=f"Mô tả {title}",
            detailed_summary=detailed_summary,
            key_topics=["Topic A"],
            key_concepts=[],
            source_mode="lecture_1to1",
            status="ready",
            is_edited=is_edited,
            clo_ids=list(clo_ids or []),
            summary_scope_mode="chapter_current",
            created_at=now,
            updated_at=now,
        )
        self.chapters[ch.id] = ch
        return ch

    async def get_by_id(self, chapter_id: uuid.UUID, user_id: uuid.UUID) -> CourseChapter | None:
        ch = self.chapters.get(chapter_id)
        return ch if ch and ch.user_id == user_id else None

    async def get_by_course_and_id(
        self, course_id: uuid.UUID, chapter_id: uuid.UUID, user_id: uuid.UUID
    ) -> CourseChapter | None:
        ch = self.chapters.get(chapter_id)
        return ch if ch and ch.course_id == course_id and ch.user_id == user_id else None

    async def get_by_course_and_index(
        self, course_id: uuid.UUID, chapter_index: int, user_id: uuid.UUID
    ) -> CourseChapter | None:
        return next(
            (
                ch
                for ch in self.chapters.values()
                if ch.course_id == course_id and ch.chapter_index == chapter_index and ch.user_id == user_id
            ),
            None,
        )

    async def list_by_course(self, course_id: uuid.UUID, user_id: uuid.UUID) -> list[CourseChapter]:
        items = [
            ch
            for ch in self.chapters.values()
            if ch.course_id == course_id and ch.user_id == user_id
        ]
        items.sort(key=lambda ch: ch.chapter_index)
        return items

    async def list_by_source_document(
        self, source_document_id: uuid.UUID, user_id: uuid.UUID
    ) -> list[CourseChapter]:
        items = [
            ch
            for ch in self.chapters.values()
            if ch.source_document_id == source_document_id and ch.user_id == user_id
        ]
        items.sort(key=lambda ch: ch.chapter_index)
        return items

    async def get_next_chapter_index(
        self, course_id: uuid.UUID, user_id: uuid.UUID
    ) -> int:
        existing = await self.list_by_course(course_id=course_id, user_id=user_id)
        if not existing:
            return 1
        return max(ch.chapter_index for ch in existing) + 1

    async def update(self, chapter: CourseChapter, **kwargs: Any) -> CourseChapter:
        for k, v in kwargs.items():
            if hasattr(chapter, k):
                setattr(chapter, k, v)
        chapter.updated_at = datetime.now(UTC)
        return chapter

    async def update_summary_content(self, chapter: CourseChapter, content: str) -> CourseChapter:
        chapter.detailed_summary = content
        chapter.is_edited = True
        chapter.updated_at = datetime.now(UTC)
        return chapter

    async def upsert_chapter(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        chapter_index: int,
        title: str,
        **kwargs: Any,
    ) -> CourseChapter:
        existing = await self.get_by_course_and_index(course_id, chapter_index, user_id)
        if existing:
            return await self.update(existing, title=title, **kwargs)
        return self.add_chapter(
            course_id=course_id,
            user_id=user_id,
            chapter_index=chapter_index,
            title=title,
            detailed_summary=kwargs.get("detailed_summary", ""),
            source_document_id=kwargs.get("source_document_id"),
            is_edited=bool(kwargs.get("is_edited", False)),
            clo_ids=kwargs.get("clo_ids"),
        )


class InMemoryCLORepo:
    def __init__(self) -> None:
        self.clos: dict[uuid.UUID, CourseCLO] = {}
        self.mappings: set[tuple[uuid.UUID, uuid.UUID]] = set()  # (chapter_id, clo_id)

    async def create_clo(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        code: str,
        description: str,
        source: str = "manual",
    ) -> CourseCLO:
        now = datetime.now(UTC)
        clo = CourseCLO(
            id=uuid.uuid4(),
            course_id=course_id,
            user_id=user_id,
            code=code.strip().upper(),
            description=description.strip(),
            source=source,
            created_at=now,
            updated_at=now,
        )
        self.clos[clo.id] = clo
        return clo

    async def upsert_clo(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        code: str,
        description: str,
        source: str = "syllabus_ai",
    ) -> CourseCLO:
        existing = await self.get_by_course_and_code(course_id, user_id, code)
        if existing:
            existing.description = description.strip()
            existing.source = source
            existing.updated_at = datetime.now(UTC)
            return existing
        return await self.create_clo(course_id, user_id, code, description, source=source)

    async def get_by_id(
        self, clo_id: uuid.UUID, course_id: uuid.UUID, user_id: uuid.UUID
    ) -> CourseCLO | None:
        clo = self.clos.get(clo_id)
        return clo if clo and clo.course_id == course_id and clo.user_id == user_id else None

    async def get_by_course_and_code(
        self, course_id: uuid.UUID, user_id: uuid.UUID, code: str
    ) -> CourseCLO | None:
        target = code.strip().upper()
        return next(
            (
                c
                for c in self.clos.values()
                if c.course_id == course_id and c.user_id == user_id and c.code.upper() == target
            ),
            None,
        )

    async def list_by_course(self, course_id: uuid.UUID, user_id: uuid.UUID) -> list[CourseCLO]:
        items = [c for c in self.clos.values() if c.course_id == course_id and c.user_id == user_id]
        items.sort(key=lambda c: c.code)
        return items

    async def list_by_ids(self, clo_ids: list[uuid.UUID], user_id: uuid.UUID) -> list[CourseCLO]:
        id_set = set(clo_ids)
        items = [c for c in self.clos.values() if c.id in id_set and c.user_id == user_id]
        items.sort(key=lambda c: c.code)
        return items

    async def update_clo(
        self,
        clo: CourseCLO,
        *,
        code: str | None = None,
        description: str | None = None,
        source: str | None = None,
    ) -> CourseCLO:
        if code is not None:
            clo.code = code.strip().upper()
        if description is not None:
            clo.description = description.strip()
        if source is not None:
            clo.source = source
        clo.updated_at = datetime.now(UTC)
        return clo

    async def delete_clo(self, clo: CourseCLO) -> None:
        self.clos.pop(clo.id, None)
        self.mappings = {(ch, cid) for (ch, cid) in self.mappings if cid != clo.id}

    async def set_chapter_clos(self, chapter_id: uuid.UUID, clo_ids: list[uuid.UUID]) -> list[uuid.UUID]:
        self.mappings = {(ch, cid) for (ch, cid) in self.mappings if ch != chapter_id}
        unique = list(dict.fromkeys(clo_ids))
        for cid in unique:
            self.mappings.add((chapter_id, cid))
        return unique

    async def set_clo_chapters(self, clo_id: uuid.UUID, chapter_ids: list[uuid.UUID]) -> list[uuid.UUID]:
        self.mappings = {(ch, cid) for (ch, cid) in self.mappings if cid != clo_id}
        unique = list(dict.fromkeys(chapter_ids))
        for ch_id in unique:
            self.mappings.add((ch_id, clo_id))
        return unique

    async def list_clos_for_chapter(
        self, chapter_id: uuid.UUID, user_id: uuid.UUID
    ) -> list[CourseCLO]:
        clo_ids = [cid for (ch, cid) in self.mappings if ch == chapter_id]
        return await self.list_by_ids(clo_ids, user_id)

    async def list_clos_for_chapters(
        self, chapter_ids: list[uuid.UUID], user_id: uuid.UUID
    ) -> dict[uuid.UUID, list[CourseCLO]]:
        res: dict[uuid.UUID, list[CourseCLO]] = {ch_id: [] for ch_id in chapter_ids}
        for ch_id in chapter_ids:
            res[ch_id] = await self.list_clos_for_chapter(ch_id, user_id)
        return res

    async def list_chapter_ids_by_clo_for_course(
        self, course_id: uuid.UUID, user_id: uuid.UUID
    ) -> dict[uuid.UUID, list[uuid.UUID]]:
        valid_clo_ids = {
            c.id for c in self.clos.values() if c.course_id == course_id and c.user_id == user_id
        }
        grouped: dict[uuid.UUID, list[uuid.UUID]] = {}
        for ch_id, clo_id in self.mappings:
            if clo_id in valid_clo_ids:
                grouped.setdefault(clo_id, []).append(ch_id)
        return grouped


class InMemoryCourseSummaryRepo:
    def __init__(self) -> None:
        self.by_course: dict[uuid.UUID, CourseSummary] = {}

    async def get_by_course_id(self, course_id: uuid.UUID, user_id: uuid.UUID) -> CourseSummary | None:
        s = self.by_course.get(course_id)
        return s if s and s.user_id == user_id else None

    async def update_overview_content(
        self, course_id: uuid.UUID, user_id: uuid.UUID, content: str
    ) -> CourseSummary | None:
        s = await self.get_by_course_id(course_id, user_id)
        if not s:
            return None
        s.overview = content
        s.is_edited = True
        s.updated_at = datetime.now(UTC)
        return s

    async def update_cluster_summary(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        cluster_summary: dict[str, Any] | None,
    ) -> CourseSummary | None:
        s = await self.get_by_course_id(course_id, user_id)
        if not s:
            return None
        s.cluster_summary = cluster_summary
        s.updated_at = datetime.now(UTC)
        return s

    async def update_cluster_overview_content(
        self, course_id: uuid.UUID, user_id: uuid.UUID, content: str
    ) -> CourseSummary | None:
        s = await self.get_by_course_id(course_id, user_id)
        if not s:
            return None
        now = datetime.now(UTC)
        base = dict(s.cluster_summary) if isinstance(s.cluster_summary, dict) else {}
        base["overview"] = content
        base["is_edited"] = True
        base["updated_at"] = now.isoformat()
        s.cluster_summary = base
        s.updated_at = now
        return s

    async def upsert_summary(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        overview: str,
        chapters: list[dict[str, Any]],
        key_concepts: list[dict[str, Any]],
        source_document_ids: list[uuid.UUID],
        model_name: str | None = None,
        status: str = "completed",
        is_edited: bool = False,
        clo_ids: list[str] | None = None,
        summary_scope_mode: str = "document_outline",
        cluster_summary: dict[str, Any] | None = None,
        preserve_cluster_summary: bool = True,
    ) -> CourseSummary:
        now = datetime.now(UTC)
        existing = self.by_course.get(course_id)
        if existing:
            existing.overview = overview
            existing.chapters = chapters
            existing.key_concepts = key_concepts
            existing.source_document_ids = [str(d) for d in source_document_ids]
            existing.model_name = model_name
            existing.status = status
            existing.is_edited = is_edited
            existing.clo_ids = list(clo_ids or [])
            existing.summary_scope_mode = summary_scope_mode
            if cluster_summary is not None or not preserve_cluster_summary:
                existing.cluster_summary = cluster_summary
            existing.updated_at = now
            return existing
        summary = CourseSummary(
            id=uuid.uuid4(),
            course_id=course_id,
            user_id=user_id,
            overview=overview,
            chapters=chapters,
            key_concepts=key_concepts,
            source_document_ids=[str(d) for d in source_document_ids],
            model_name=model_name,
            status=status,
            is_edited=is_edited,
            clo_ids=list(clo_ids or []),
            summary_scope_mode=summary_scope_mode,
            cluster_summary=cluster_summary,
            created_at=now,
            updated_at=now,
        )
        self.by_course[course_id] = summary
        return summary


class InMemorySummaryRepo:
    def __init__(self) -> None:
        self.summaries: dict[uuid.UUID, DocumentSummary] = {}

    async def create_summary(
        self,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
        summary_type: str,
        content: str,
        model_name: str | None = None,
        is_edited: bool = False,
        clo_ids: list[str] | None = None,
        summary_scope_mode: str = "document_outline",
    ) -> DocumentSummary:
        now = datetime.now(UTC)
        s = DocumentSummary(
            id=uuid.uuid4(),
            document_id=document_id,
            user_id=user_id,
            summary_type=summary_type,
            content=content,
            model_name=model_name,
            is_edited=is_edited,
            clo_ids=list(clo_ids or []),
            summary_scope_mode=summary_scope_mode,
            created_at=now,
            updated_at=now,
        )
        self.summaries[s.id] = s
        return s

    async def get_summary(self, user_id: uuid.UUID, summary_id: uuid.UUID) -> DocumentSummary | None:
        s = self.summaries.get(summary_id)
        return s if s and s.user_id == user_id else None

    async def list_summaries_by_document(
        self, user_id: uuid.UUID, document_id: uuid.UUID
    ) -> list[DocumentSummary]:
        return [
            s
            for s in self.summaries.values()
            if s.user_id == user_id and s.document_id == document_id
        ]

    async def update_summary_content(
        self, user_id: uuid.UUID, summary_id: uuid.UUID, content: str
    ) -> DocumentSummary | None:
        s = await self.get_summary(user_id, summary_id)
        if not s:
            return None
        s.content = content
        s.is_edited = True
        s.updated_at = datetime.now(UTC)
        return s

    async def delete_summary(self, user_id: uuid.UUID, summary_id: uuid.UUID) -> bool:
        s = await self.get_summary(user_id, summary_id)
        if not s:
            return False
        del self.summaries[summary_id]
        return True


class InMemoryDocumentRepo:
    def __init__(self) -> None:
        self.docs: dict[uuid.UUID, Document] = {}

    def add_doc(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        title: str,
        document_role: str = "lecture",
    ) -> Document:
        now = datetime.now(UTC)
        d = Document(
            id=uuid.uuid4(),
            user_id=user_id,
            course_id=course_id,
            title=title,
            original_file_name=f"{title}.pdf",
            storage_object_key=f"docs/{title}.pdf",
            file_type="application/pdf",
            file_size_bytes=2048,
            status="embedded",
            document_role=document_role,
            total_chunks=2,
            chunks_processed=2,
            created_at=now,
            updated_at=now,
        )
        self.docs[d.id] = d
        return d

    async def get_by_id_and_user(self, document_id: uuid.UUID, user_id: uuid.UUID) -> Document | None:
        d = self.docs.get(document_id)
        return d if d and d.user_id == user_id else None

    async def list_documents(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID | None = None,
        status: str | None = None,
        limit: int = 100,
    ) -> tuple[list[Document], int]:
        items = [
            d
            for d in self.docs.values()
            if d.user_id == user_id
            and (course_id is None or d.course_id == course_id)
            and (status is None or d.status == status)
        ]
        return items[:limit], len(items)


class InMemoryChunkRepo:
    def __init__(self) -> None:
        self.chunks: list[DocumentChunk] = []
        self.raw_doc_reads: int = 0
        self.chapter_reads: int = 0

    def add_chunk(
        self,
        document_id: uuid.UUID,
        chunk_index: int,
        content: str,
        chapter_id: uuid.UUID | None = None,
    ) -> DocumentChunk:
        now = datetime.now(UTC)
        c = DocumentChunk(
            id=uuid.uuid4(),
            document_id=document_id,
            chapter_id=chapter_id,
            chunk_index=chunk_index,
            content=content,
            page_number=chunk_index + 1,
            token_count=len(content.split()),
            embedding=[0.0] * 768,
            created_at=now,
            updated_at=now,
        )
        self.chunks.append(c)
        return c

    async def get_text_chunks_by_document(self, document_id: uuid.UUID) -> list[DocumentChunk]:
        self.raw_doc_reads += 1
        return sorted(
            [c for c in self.chunks if c.document_id == document_id],
            key=lambda c: c.chunk_index,
        )

    async def get_chunks_by_document(self, document_id: uuid.UUID) -> list[DocumentChunk]:
        return await self.get_text_chunks_by_document(document_id)

    async def get_text_chunks_by_chapter(
        self, user_id: uuid.UUID, chapter_id: uuid.UUID
    ) -> list[DocumentChunk]:
        self.chapter_reads += 1
        return sorted(
            [c for c in self.chunks if c.chapter_id == chapter_id],
            key=lambda c: c.chunk_index,
        )

    async def assign_chapter_to_document_chunks(
        self,
        document_id: uuid.UUID,
        chapter_id: uuid.UUID,
        start_chunk_index: int | None = None,
        end_chunk_index: int | None = None,
    ) -> int:
        updated = 0
        for c in self.chunks:
            if c.document_id != document_id:
                continue
            if start_chunk_index is not None and c.chunk_index < start_chunk_index:
                continue
            if end_chunk_index is not None and c.chunk_index > end_chunk_index:
                continue
            c.chapter_id = chapter_id
            updated += 1
        return updated


class RecordingGeminiAdapter:
    def __init__(self) -> None:
        self.model = "gemini-2.5-flash"
        self.calls: list[dict[str, Any]] = []

    async def agenerate_structured(
        self,
        prompt: str,
        response_schema: type[Any],
        system_instruction: str | None = None,
    ) -> Any:
        self.calls.append(
            {
                "prompt": prompt,
                "system_instruction": system_instruction or "",
                "schema": response_schema.__name__,
            }
        )
        if response_schema is ExtractedCLOBatch:
            return ExtractedCLOBatch(
                clos=[
                    ExtractedCLOItem(
                        code="CLO1",
                        description="Phân tích độ phức tạp thuật toán Big-O và đệ quy",
                        topics=["Big-O", "Độ phức tạp thuật toán"],
                    ),
                    ExtractedCLOItem(
                        code="CLO2",
                        description="Cài đặt và ứng dụng cấu trúc cây AVL cân bằng",
                        topics=["Cây AVL", "Cây nhị phân"],
                    ),
                ]
            )
        if response_schema is SingleLectureSummary:
            return SingleLectureSummary(
                title="Độ phức tạp thuật toán",
                description="Trọng tâm ôn thi Big-O và đệ quy.",
                detailed_summary="## [CLO1] Trọng tâm ôn thi Big-O\n\nNội dung chi tiết từ AI.",
                key_topics=["Big-O", "Master Theorem"],
                key_concepts=[
                    ConceptItem(
                        concept="Big-O",
                        definition="Cận trên tiệm cận thời gian chạy.",
                        chapter_index=1,
                    )
                ],
            )
        if response_schema is GeneratedCourseSummary:
            return GeneratedCourseSummary(
                overview="## Tổng hợp liên kết kiến thức\n\nBám sát các chương đã chọn.",
                chapters=[
                    ChapterItem(
                        chapter_index=1,
                        title="Phân tích độ phức tạp thuật toán",
                        description="Big-O và đệ quy",
                        key_topics=["Big-O"],
                    )
                ],
                key_concepts=[],
            )
        return GeneratedQuestionSet(
            bank_name="Đề ôn tập theo CLO",
            description="Bộ câu hỏi bám sát CLO chương",
            questions=[
                GeneratedQuestionItem(
                    question_type="multiple_choice",
                    content="Độ phức tạp tìm kiếm nhị phân theo bản tóm tắt là gì?",
                    options=["O(1)", "O(log n)", "O(n)", "O(n^2)"],
                    correct_answer="O(log n)",
                    explanation="Chia đôi không gian tìm kiếm mỗi bước.",
                    difficulty="medium",
                    taxonomy_level="comprehension",
                    chapter_index=1,
                    clo_codes=["CLO1"],
                )
            ],
        )


class StubQuotaService:
    @asynccontextmanager
    async def reserve(self, **_kwargs: Any) -> AsyncGenerator[Any, None]:
        yield SimpleNamespace(remaining=99)


class StubUsageLogger(AIUsageLogger):
    def __init__(self) -> None:
        super().__init__(repository=None)
        self.records: list[dict[str, Any]] = []

    async def log_ai_call(self, **kwargs: Any) -> None:
        self.records.append(kwargs)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture
async def env() -> AsyncGenerator[dict[str, Any], None]:
    user_repo = InMemoryUserRepo()
    course_repo = InMemoryCourseRepo()
    chapter_repo = InMemoryChapterRepo()
    clo_repo = InMemoryCLORepo()
    course_summary_repo = InMemoryCourseSummaryRepo()
    summary_repo = InMemorySummaryRepo()
    doc_repo = InMemoryDocumentRepo()
    chunk_repo = InMemoryChunkRepo()
    gemini = RecordingGeminiAdapter()
    quota = StubQuotaService()
    usage_logger = StubUsageLogger()

    user_a = user_repo.add_user("alice@edusense.edu")
    user_b = user_repo.add_user("bob@edusense.edu")
    token_a = create_access_token(subject=str(user_a.id))
    token_b = create_access_token(subject=str(user_b.id))

    course_a = course_repo.add_course(user_a.id, name="Cấu trúc Dữ liệu và Giải thuật")
    doc_lec = doc_repo.add_doc(user_a.id, course_a.id, "Lecture_DSA", document_role="lecture")
    doc_syl = doc_repo.add_doc(user_a.id, course_a.id, "Syllabus_DSA", document_role="syllabus")

    ch1 = chapter_repo.add_chapter(
        course_id=course_a.id,
        user_id=user_a.id,
        chapter_index=1,
        title="Phân tích độ phức tạp thuật toán Big-O",
        detailed_summary="Bản tóm tắt AI ban đầu Chương 1.",
        source_document_id=doc_lec.id,
    )
    ch2 = chapter_repo.add_chapter(
        course_id=course_a.id,
        user_id=user_a.id,
        chapter_index=2,
        title="Cây AVL cân bằng và phép xoay",
        detailed_summary="Bản tóm tắt AI ban đầu Chương 2.",
        source_document_id=doc_lec.id,
    )

    chunk_repo.add_chunk(doc_lec.id, 0, "Chương 1: Ký hiệu Big-O đánh giá tốc độ tăng trưởng.", chapter_id=ch1.id)
    chunk_repo.add_chunk(doc_lec.id, 1, "Chương 2: Cây AVL duy trì hiệu độ cao <= 1.", chapter_id=ch2.id)
    chunk_repo.add_chunk(
        doc_syl.id,
        0,
        "CLO1: Phân tích độ phức tạp thuật toán Big-O và đệ quy\nCLO2: Cài đặt cây AVL cân bằng",
    )

    doc_summary = await summary_repo.create_summary(
        document_id=doc_lec.id,
        user_id=user_a.id,
        summary_type="detailed",
        content="Tóm tắt tài liệu ban đầu.",
        summary_scope_mode="chapter_current",
    )

    app.dependency_overrides[get_user_repo] = lambda: user_repo
    app.dependency_overrides[get_course_repo] = lambda: course_repo
    app.dependency_overrides[get_chapter_repo] = lambda: chapter_repo
    app.dependency_overrides[get_clo_repo] = lambda: clo_repo
    app.dependency_overrides[get_course_summary_repo] = lambda: course_summary_repo
    app.dependency_overrides[get_summary_repo] = lambda: summary_repo
    app.dependency_overrides[get_document_repo] = lambda: doc_repo
    app.dependency_overrides[get_chunk_repo] = lambda: chunk_repo
    app.dependency_overrides[get_gemini_adapter] = lambda: gemini
    app.dependency_overrides[get_quota_service] = lambda: quota
    app.dependency_overrides[get_ai_usage_logger] = lambda: usage_logger

    yield {
        "user_a": user_a,
        "user_b": user_b,
        "token_a": token_a,
        "token_b": token_b,
        "course_a": course_a,
        "ch1": ch1,
        "ch2": ch2,
        "doc_lec": doc_lec,
        "doc_syl": doc_syl,
        "doc_summary": doc_summary,
        "course_repo": course_repo,
        "chapter_repo": chapter_repo,
        "clo_repo": clo_repo,
        "course_summary_repo": course_summary_repo,
        "summary_repo": summary_repo,
        "doc_repo": doc_repo,
        "chunk_repo": chunk_repo,
        "gemini": gemini,
        "quota": quota,
        "usage_logger": usage_logger,
    }

    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def client() -> AsyncGenerator[AsyncClient, None]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


# ---------------------------------------------------------------------------
# YC 1 Tests: Inline Editor & Downstream Propagation
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_yc1_inline_edit_document_and_chapter_summaries_with_tenant_isolation(
    client: AsyncClient,
    env: dict[str, Any],
) -> None:
    headers_a = {"Authorization": f"Bearer {env['token_a']}"}
    headers_b = {"Authorization": f"Bearer {env['token_b']}"}
    doc_summary_id = env["doc_summary"].id
    course_id = env["course_a"].id
    ch1_id = env["ch1"].id

    # 1. PATCH /api/v1/summaries/{summary_id}
    res_doc = await client.patch(
        f"/api/v1/summaries/{doc_summary_id}",
        json={"content": "## Bản sửa tay tài liệu\nNội dung chuẩn hóa bởi sinh viên."},
        headers=headers_a,
    )
    assert res_doc.status_code == 200
    doc_data = res_doc.json()["data"]
    assert doc_data["content"].startswith("## Bản sửa tay tài liệu")
    assert doc_data["is_edited"] is True

    # Tenant isolation: User B cannot edit User A's document summary
    res_doc_b = await client.patch(
        f"/api/v1/summaries/{doc_summary_id}",
        json={"content": "Hack"},
        headers=headers_b,
    )
    assert res_doc_b.status_code == 404

    # 2. PATCH /api/v1/courses/{course_id}/chapters/{chapter_id}/summary
    res_ch = await client.patch(
        f"/api/v1/courses/{course_id}/chapters/{ch1_id}/summary",
        json={"content": "## Ghi chú tự sửa Chương 1\nCông thức Master Theorem đặc biệt: T(n)=2T(n/2)+n."},
        headers=headers_a,
    )
    assert res_ch.status_code == 200
    ch_data = res_ch.json()["data"]
    assert "Master Theorem đặc biệt" in ch_data["detailed_summary"]
    assert ch_data["is_edited"] is True

    # Tenant isolation: User B cannot edit User A's chapter summary
    res_ch_b = await client.patch(
        f"/api/v1/courses/{course_id}/chapters/{ch1_id}/summary",
        json={"content": "Hack"},
        headers=headers_b,
    )
    assert res_ch_b.status_code == 404


# ---------------------------------------------------------------------------
# YC 4 Tests: 3 Progress Scopes, Reject full_document, Overwrite Guard, 0-PDF Cluster
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_yc4_scope_modes_overwrite_guard_and_zero_pdf_cluster_synthesis(
    client: AsyncClient,
    env: dict[str, Any],
) -> None:
    headers_a = {"Authorization": f"Bearer {env['token_a']}"}
    course_id = env["course_a"].id
    ch1 = env["ch1"]
    ch2 = env["ch2"]
    chunk_repo: InMemoryChunkRepo = env["chunk_repo"]
    gemini: RecordingGeminiAdapter = env["gemini"]

    # 1. full_document MUST be rejected (HTTP 400)
    res_full = await client.post(
        f"/api/v1/courses/{course_id}/summary",
        json={"summary_scope_mode": "full_document"},
        headers=headers_a,
    )
    assert res_full.status_code == 400

    # 2. Edit Chapter 1 inline -> is_edited=True
    edited_text = "## Chương 1 (Sửa tay)\nĐịnh lý đặc biệt XYZ_EDITED_MARKER."
    res_edit = await client.patch(
        f"/api/v1/courses/{course_id}/chapters/{ch1.id}/summary",
        json={"content": edited_text},
        headers=headers_a,
    )
    assert res_edit.status_code == 200
    assert res_edit.json()["data"]["is_edited"] is True

    # 3. chapter_cluster MUST reuse edited chapter summaries directly WITHOUT reading raw PDF chunks
    raw_reads_before = chunk_repo.raw_doc_reads
    ch_reads_before = chunk_repo.chapter_reads
    res_cluster = await client.post(
        f"/api/v1/courses/{course_id}/summary",
        json={
            "summary_scope_mode": "chapter_cluster",
            "chapter_ids": [str(ch1.id), str(ch2.id)],
        },
        headers=headers_a,
    )
    assert res_cluster.status_code == 200
    cluster_data = res_cluster.json()["data"]
    assert cluster_data["summary_scope_mode"] == "chapter_cluster"
    assert chunk_repo.raw_doc_reads == raw_reads_before
    assert chunk_repo.chapter_reads == ch_reads_before
    assert "XYZ_EDITED_MARKER" in gemini.calls[-1]["prompt"]

    # 4. 1-summary-per-chapter overwrite guard: re-summarizing edited ch1 without confirm_overwrite -> 409
    res_conflict = await client.post(
        f"/api/v1/courses/{course_id}/chapters/{ch1.id}/summary",
        json={"confirm_overwrite": False},
        headers=headers_a,
    )
    assert res_conflict.status_code == 409

    # 5. With confirm_overwrite=True -> succeeds, overwrites, resets is_edited=False
    res_overwrite = await client.post(
        f"/api/v1/courses/{course_id}/chapters/{ch1.id}/summary",
        json={"confirm_overwrite": True},
        headers=headers_a,
    )
    assert res_overwrite.status_code == 200
    overwritten = res_overwrite.json()["data"]
    assert overwritten["is_edited"] is False
    assert overwritten["summary_scope_mode"] == "chapter_current"
    assert "Trọng tâm ôn thi Big-O" in overwritten["detailed_summary"]


# ---------------------------------------------------------------------------
# YC 5 Tests: CLO CRUD, Syllabus Extraction, Strict Chapter-Scoped Prompt & Question Badges
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_yc5_clo_crud_fallback_banner_syllabus_extraction_and_strict_chapter_scoping(
    client: AsyncClient,
    env: dict[str, Any],
) -> None:
    headers_a = {"Authorization": f"Bearer {env['token_a']}"}
    headers_b = {"Authorization": f"Bearer {env['token_b']}"}
    course_id = env["course_a"].id
    ch1 = env["ch1"]
    ch2 = env["ch2"]
    gemini: RecordingGeminiAdapter = env["gemini"]

    # 1. Initially 0 CLOs -> fallback banner message returned
    res_empty = await client.get(f"/api/v1/courses/{course_id}/clos", headers=headers_a)
    assert res_empty.status_code == 200
    empty_data = res_empty.json()["data"]
    assert empty_data["has_clos"] is False
    assert empty_data["fallback_banner_message"] == MISSING_CLO_BANNER_MESSAGE

    # 2. Manual CLO creation + duplicate code conflict + update + delete
    res_c1 = await client.post(
        f"/api/v1/courses/{course_id}/clos",
        json={
            "code": "CLO1",
            "description": "Phân tích độ phức tạp thuật toán Big-O",
            "chapter_ids": [str(ch1.id)],
        },
        headers=headers_a,
    )
    assert res_c1.status_code == 201
    clo1_id = res_c1.json()["data"]["id"]
    assert res_c1.json()["data"]["source"] == "manual"
    assert res_c1.json()["data"]["chapter_ids"] == [str(ch1.id)]

    # Duplicate code -> 409
    res_dup = await client.post(
        f"/api/v1/courses/{course_id}/clos",
        json={"code": "CLO1", "description": "Duplicate"},
        headers=headers_a,
    )
    assert res_dup.status_code == 409

    # Tenant isolation: User B cannot view or mutate User A's CLOs
    assert (await client.get(f"/api/v1/courses/{course_id}/clos", headers=headers_b)).status_code == 404
    assert (
        await client.delete(f"/api/v1/courses/{course_id}/clos/{clo1_id}", headers=headers_b)
    ).status_code == 404

    # Create CLO2 mapped ONLY to Chapter 2
    res_c2 = await client.post(
        f"/api/v1/courses/{course_id}/clos",
        json={
            "code": "CLO2",
            "description": "Cài đặt và ứng dụng cây AVL cân bằng",
            "chapter_ids": [str(ch2.id)],
        },
        headers=headers_a,
    )
    assert res_c2.status_code == 201
    clo2_id = res_c2.json()["data"]["id"]

    # 3. Verify summarizing Chapter 1 injects ONLY CLO1 (NOT CLO2!) and stores clo_ids/clo_codes
    gemini.calls.clear()
    res_sum_ch1 = await client.post(
        f"/api/v1/courses/{course_id}/chapters/{ch1.id}/summary",
        json={"confirm_overwrite": True},
        headers=headers_a,
    )
    assert res_sum_ch1.status_code == 200
    ch1_sum = res_sum_ch1.json()["data"]
    assert ch1_sum["clo_ids"] == [clo1_id]
    assert ch1_sum["clo_codes"] == ["CLO1"]
    sys_prompt_used = gemini.calls[-1]["system_instruction"]
    assert "[CLO1]" in sys_prompt_used
    assert "[CLO2]" not in sys_prompt_used

    # 4. Verify AI Syllabus extraction works & maps CLOs cleanly
    res_ext = await client.post(
        f"/api/v1/courses/{course_id}/clos/extract",
        headers=headers_a,
    )
    assert res_ext.status_code == 200
    ext_data = res_ext.json()["data"]
    assert ext_data["has_clos"] is True
    assert ext_data["fallback_banner_message"] is None
    assert any(item["source"] == "syllabus_ai" for item in ext_data["items"])

    # 5. Update and delete CLO2
    res_upd = await client.patch(
        f"/api/v1/courses/{course_id}/clos/{clo2_id}",
        json={"description": "Mô tả mới cho CLO2"},
        headers=headers_a,
    )
    assert res_upd.status_code == 200
    assert res_upd.json()["data"]["description"] == "Mô tả mới cho CLO2"

    res_del = await client.delete(
        f"/api/v1/courses/{course_id}/clos/{clo2_id}",
        headers=headers_a,
    )
    assert res_del.status_code == 200


@pytest.mark.asyncio
async def test_yc1_and_yc5_downstream_question_generation_reads_edited_summary_and_chapter_clos(
    env: dict[str, Any],
) -> None:
    """Verify QuestionGenerationService reads edited chapter summary AND injects ONLY chapter CLOs."""
    user_a = env["user_a"]
    course_a = env["course_a"]
    ch1 = env["ch1"]
    ch2 = env["ch2"]
    clo_repo: InMemoryCLORepo = env["clo_repo"]
    chapter_repo: InMemoryChapterRepo = env["chapter_repo"]
    gemini: RecordingGeminiAdapter = env["gemini"]

    # Setup CLO1 -> ch1, CLO2 -> ch2
    clo1 = await clo_repo.create_clo(course_a.id, user_a.id, "CLO1", "Phân tích Big-O")
    clo2 = await clo_repo.create_clo(course_a.id, user_a.id, "CLO2", "Cây AVL cân bằng")
    await clo_repo.set_chapter_clos(ch1.id, [clo1.id])
    await clo_repo.set_chapter_clos(ch2.id, [clo2.id])

    # Inline edit ch1 summary
    await chapter_repo.update_summary_content(
        ch1,
        "## Bản sửa tay Chương 1\nQuy tắc GOLDEN_EDITED_FACT_2026 cho tìm kiếm nhị phân.",
    )

    # Minimal in-memory QuestionRepository double
    saved_questions: list[dict[str, Any]] = []
    now = datetime.now(UTC)
    bank_obj = QuestionBank(
        id=uuid.uuid4(),
        user_id=user_a.id,
        course_id=course_a.id,
        name="Chương 1",
        bank_type="chapter",
        preset_type="chapter_review",
        status="ACTIVE",
        question_count=1,
        created_at=now,
        updated_at=now,
    )
    bank_obj.questions = []
    bank_obj.bank_items = []

    question_repo = MagicMock()
    question_repo.create_bank = AsyncMock(return_value=bank_obj)

    async def _add_questions(bank_id: uuid.UUID, questions_data: list[dict[str, Any]], **_kw: Any) -> list[Any]:
        saved_questions.extend(questions_data)
        bank_obj.questions = [
            Question(
                id=uuid.uuid4(),
                question_bank_id=bank_id,
                course_id=course_a.id,
                chapter_id=q.get("chapter_id"),
                question_type=q["question_type"],
                content=q["content"],
                options=q.get("options"),
                correct_answer=q.get("correct_answer"),
                explanation=q.get("explanation"),
                difficulty=q.get("difficulty", "medium"),
                taxonomy_level=q.get("taxonomy_level", "comprehension"),
                chapter_index=q.get("chapter_index"),
                chapter_name=q.get("chapter_name"),
                clo_ids=q.get("clo_ids", []),
                created_at=now,
                updated_at=now,
            )
            for q in questions_data
        ]
        return bank_obj.questions

    question_repo.add_questions = AsyncMock(side_effect=_add_questions)
    question_repo.get_bank = AsyncMock(return_value=bank_obj)

    q_service = QuestionGenerationService(
        question_repo=question_repo,
        document_repo=env["doc_repo"],
        chunk_repo=env["chunk_repo"],
        gemini_adapter=gemini,
        usage_logger=env["usage_logger"],
        quota_service=env["quota"],
        sanitizer=get_prompt_sanitizer(),
        course_repo=env["course_repo"],
        chapter_repo=chapter_repo,
        clo_repo=clo_repo,
        summary_repo=env["summary_repo"],
    )

    gemini.calls.clear()
    bank_dto = await q_service.generate_questions_for_course(
        user_id=user_a.id,
        course_id=course_a.id,
        preset="chapter_review",
        chapter_id=ch1.id,
    )

    # 1. Edited chapter summary text MUST be present in LLM prompt
    assert "GOLDEN_EDITED_FACT_2026" in gemini.calls[-1]["prompt"]
    # 2. ONLY CLO1 (Chapter 1) injected, NEVER CLO2 (Chapter 2)
    assert "[CLO1]" in gemini.calls[-1]["system_instruction"]
    assert "[CLO2]" not in gemini.calls[-1]["system_instruction"]
    # 3. Generated question stores clo_ids and exposes clo_codes=["CLO1"]
    assert len(saved_questions) == 1
    assert saved_questions[0]["clo_ids"] == [str(clo1.id)]
    assert bank_dto.questions[0].clo_ids == [str(clo1.id)]
    assert bank_dto.questions[0].clo_codes == ["CLO1"]


@pytest.mark.asyncio
async def test_yc5_zero_clos_never_prompts_or_leaks_hallucinated_clo_tags(
    env: dict[str, Any],
) -> None:
    """When a course has 0 CLOs, cluster/chapter summaries must not prompt for [CLOx]
    and must strip any hallucinated [CLO1]/[CLO1, CLO3] tags emitted by the LLM.
    """
    user_a = env["user_a"]
    course_a = env["course_a"]
    chapter_repo: InMemoryChapterRepo = env["chapter_repo"]
    clo_repo: InMemoryCLORepo = env["clo_repo"]
    ch1 = env["ch1"]
    ch2 = env["ch2"]

    class HallucinatingCLOGemini(RecordingGeminiAdapter):
        async def agenerate_structured(
            self,
            prompt: str,
            response_schema: type[Any],
            system_instruction: str | None = None,
        ) -> Any:
            self.calls.append(
                {
                    "prompt": prompt,
                    "system_instruction": system_instruction or "",
                    "schema": response_schema.__name__,
                }
            )
            return GeneratedCourseSummary(
                overview=(
                    "1. Khái niệm cốt lõi\n"
                    "- Cải tiến quy trình: Nỗ lực có hệ thống. [CLO1]\n"
                    "- Chuỗi mục tiêu: Strategic -> Process Goals. [CLO1, CLO3]\n"
                    "- Đo lường và ROI: Balanced scorecard. [CLO4]"
                ),
                chapters=[],
                key_concepts=[],
            )

    hallucinating_gemini = HallucinatingCLOGemini()
    svc = CourseSummaryService(
        course_repo=env["course_repo"],
        document_repo=env["doc_repo"],
        chunk_repo=env["chunk_repo"],
        summary_repo=env["course_summary_repo"],
        gemini_adapter=hallucinating_gemini,
        usage_logger=env["usage_logger"],
        quota_service=env["quota"],
        sanitizer=get_prompt_sanitizer(),
        chapter_repo=chapter_repo,
        clo_repo=clo_repo,
    )

    result = await svc.generate_or_update_summary(
        user_id=user_a.id,
        course_id=course_a.id,
        summary_scope_mode="chapter_cluster",
        chapter_ids=[ch1.id, ch2.id],
    )

    sys_prompt = hallucinating_gemini.calls[-1]["system_instruction"]
    assert "[CLOx]" not in sys_prompt
    assert "KHÔNG có Chuẩn đầu ra (CLO)" in sys_prompt
    assert "[CLO" not in result.overview
    assert "Cải tiến quy trình: Nỗ lực có hệ thống." in result.overview
    assert "Chuỗi mục tiêu: Strategic -> Process Goals." in result.overview
    assert result.clo_ids == []
    assert result.clo_codes == []


@pytest.mark.asyncio
async def test_multi_document_upload_backfills_zero_token_chapter_and_includes_doc2_in_summary(
    env: dict[str, Any],
) -> None:
    """Uploading Document 2 after Document 1 was summarized must:
    1. Auto-register a 0-token chapter skeleton linked to Document 2 & its chunks (has_summary=False).
    2. Invalidate stale document_outline cache even with force_refresh=False, sending outline chunks
       of BOTH Document 1 and Document 2 to Gemini and storing both in source_document_ids.
    3. Allow chapter_current on Document 2's chapter to read ONLY Document 2's chunks.
    """
    user_a = env["user_a"]
    course_repo: InMemoryCourseRepo = env["course_repo"]
    doc_repo: InMemoryDocumentRepo = env["doc_repo"]
    chunk_repo: InMemoryChunkRepo = env["chunk_repo"]
    chapter_repo: InMemoryChapterRepo = env["chapter_repo"]
    course_summary_repo: InMemoryCourseSummaryRepo = env["course_summary_repo"]
    gemini: RecordingGeminiAdapter = env["gemini"]

    course2 = course_repo.add_course(user_a.id, name="SPQM Multi-Doc Test")
    doc1 = doc_repo.add_doc(user_a.id, course2.id, "SPQM01.pptx", document_role="lecture")
    chunk_repo.add_chunk(doc1.id, 0, "DOC1_UNIQUE_CONTENT: Foundations of Process Improvement")

    svc = CourseSummaryService(
        course_repo=course_repo,
        document_repo=doc_repo,
        chunk_repo=chunk_repo,
        summary_repo=course_summary_repo,
        gemini_adapter=gemini,
        usage_logger=env["usage_logger"],
        quota_service=env["quota"],
        sanitizer=get_prompt_sanitizer(),
        chapter_repo=chapter_repo,
        clo_repo=env["clo_repo"],
    )

    # 1. Summarize after uploading Document 1
    gemini.calls.clear()
    sum1 = await svc.generate_or_update_summary(
        user_id=user_a.id,
        course_id=course2.id,
        summary_scope_mode="document_outline",
        force_refresh=True,
    )
    assert str(doc1.id) in [str(x) for x in sum1.source_document_ids]
    assert "DOC1_UNIQUE_CONTENT" in gemini.calls[-1]["prompt"]

    # 2. Upload Document 2 (embedded, 0 linked chapters initially)
    doc2 = doc_repo.add_doc(user_a.id, course2.id, "SPQM02.pptx", document_role="lecture")
    chunk_repo.add_chunk(doc2.id, 0, "DOC2_UNIQUE_CONTENT: IDEAL Model and ROI Metrics")

    # 3. Call document_outline with force_refresh=False -> MUST detect Doc 2 as new (stale cache)
    gemini.calls.clear()
    sum2 = await svc.generate_or_update_summary(
        user_id=user_a.id,
        course_id=course2.id,
        summary_scope_mode="document_outline",
        force_refresh=False,
    )
    assert len(gemini.calls) == 1
    assert "DOC1_UNIQUE_CONTENT" in gemini.calls[-1]["prompt"]
    assert "DOC2_UNIQUE_CONTENT" in gemini.calls[-1]["prompt"]
    assert "SPQM02.pptx" in gemini.calls[-1]["system_instruction"]
    assert str(doc1.id) in [str(x) for x in sum2.source_document_ids]
    assert str(doc2.id) in [str(x) for x in sum2.source_document_ids]

    # 4. Document 2 MUST have a chapter pointing to doc2.id (never hijacked to doc1.id)
    doc2_chapters = await chapter_repo.list_by_source_document(doc2.id, user_a.id)
    assert len(doc2_chapters) == 1
    ch_doc2 = doc2_chapters[0]
    assert ch_doc2.source_document_id == doc2.id
    assert ch_doc2.detailed_summary == ""

    # 5. Summarize Document 2's chapter via chapter_current -> reads ONLY Document 2's chunks
    gemini.calls.clear()
    sum_ch2 = await svc.generate_or_update_summary(
        user_id=user_a.id,
        course_id=course2.id,
        summary_scope_mode="chapter_current",
        chapter_id=ch_doc2.id,
        force_refresh=True,
    )
    assert len(gemini.calls) == 1
    assert "DOC2_UNIQUE_CONTENT" in gemini.calls[-1]["prompt"]
    assert "DOC1_UNIQUE_CONTENT" not in gemini.calls[-1]["prompt"]
    assert sum_ch2.summary_scope_mode == "chapter_current"


def test_ai_usage_repo_registers_referenced_chat_tables_for_celery_workers() -> None:
    """Importing AIUsageRepository in Celery workers must register ai_messages & ai_conversations."""
    import app.repositories.ai_usage_repo  # noqa: F401
    from app.core.database import Base

    assert "ai_conversations" in Base.metadata.tables
    assert "ai_messages" in Base.metadata.tables
    assert "ai_usage_logs" in Base.metadata.tables


@pytest.mark.asyncio
async def test_yc5_cross_lingual_semantic_clo_auto_mapping_and_dotted_codes(
    env: dict[str, Any],
) -> None:
    """English syllabus CLOs (CLO.1, CLO.2, CLO.3) must semantically auto-map to
    Vietnamese-titled & bare-filename chapters, preserving strict chapter scoping
    and dotted CLO tag formatting during chapter_current & chapter_cluster summarization.
    """
    user_a = env["user_a"]
    course_repo: InMemoryCourseRepo = env["course_repo"]
    doc_repo: InMemoryDocumentRepo = env["doc_repo"]
    chunk_repo: InMemoryChunkRepo = env["chunk_repo"]
    chapter_repo: InMemoryChapterRepo = env["chapter_repo"]
    clo_repo: InMemoryCLORepo = env["clo_repo"]
    course_summary_repo: InMemoryCourseSummaryRepo = env["course_summary_repo"]

    course = course_repo.add_course(user_a.id, name="SPQM Bilingual Test")
    doc1 = doc_repo.add_doc(user_a.id, course.id, "SPQM01.pptx", document_role="lecture")
    doc2 = doc_repo.add_doc(user_a.id, course.id, "SPQM02.pptx", document_role="lecture")

    ch1 = chapter_repo.add_chapter(
        course_id=course.id,
        user_id=user_a.id,
        chapter_index=1,
        title="SPQM01: Giới thiệu về Quản lý Quy trình và Chất lượng Phần mềm",
        detailed_summary="Tổng quan về quy trình phần mềm và khái niệm chất lượng.",
        source_document_id=doc1.id,
    )
    ch2 = chapter_repo.add_chapter(
        course_id=course.id,
        user_id=user_a.id,
        chapter_index=2,
        title="SPQM02",
        detailed_summary="",
        source_document_id=doc2.id,
    )
    chunk_repo.add_chunk(doc1.id, 0, "Software process fundamentals and quality concepts.", chapter_id=ch1.id)
    chunk_repo.add_chunk(doc2.id, 0, "IDEAL model and CMMI process improvement models.", chapter_id=ch2.id)

    clo1 = await clo_repo.create_clo(
        course_id=course.id,
        user_id=user_a.id,
        code="CLO.1",
        description="Define the concepts of software process and quality management.",
        source="syllabus_ai",
    )
    clo2 = await clo_repo.create_clo(
        course_id=course.id,
        user_id=user_a.id,
        code="CLO.2",
        description="Identify different process improvement models like IDEAL and CMMI.",
        source="syllabus_ai",
    )
    await clo_repo.create_clo(
        course_id=course.id,
        user_id=user_a.id,
        code="CLO.3",
        description="Apply statistical process control and ROI metrics in production.",
        source="syllabus_ai",
    )

    class SemanticMappingGemini(RecordingGeminiAdapter):
        async def agenerate_structured(
            self,
            prompt: str,
            response_schema: type[Any],
            system_instruction: str | None = None,
        ) -> Any:
            self.calls.append(
                {
                    "prompt": prompt,
                    "system_instruction": system_instruction or "",
                    "schema": response_schema.__name__,
                }
            )
            if response_schema is ChapterCLOMappingBatch:
                return ChapterCLOMappingBatch(
                    mappings=[
                        ChapterCLOMappingItem(chapter_index=1, clo_codes=["CLO.1"]),
                        ChapterCLOMappingItem(chapter_index=2, clo_codes=["CLO.2"]),
                    ]
                )
            if response_schema is SingleLectureSummary:
                return SingleLectureSummary(
                    title="SPQM02: Mô hình cải tiến quy trình",
                    description="Trọng tâm IDEAL và CMMI [CLO2].",
                    detailed_summary="## Mô hình IDEAL [CLO2]\n\nNội dung chi tiết [CLO.2] và nhiễu [CLO.3].",
                    key_topics=["IDEAL", "CMMI"],
                    key_concepts=[],
                )
            if response_schema is GeneratedCourseSummary:
                return GeneratedCourseSummary(
                    overview="## Tổng hợp liên kết [CLO1]\n\nLiên kết quy trình [CLO.1] và mô hình [CLO.2].",
                    chapters=[],
                    key_concepts=[],
                )
            return await super().agenerate_structured(prompt, response_schema, system_instruction)

    gemini = SemanticMappingGemini()
    svc = CourseSummaryService(
        course_repo=course_repo,
        document_repo=doc_repo,
        chunk_repo=chunk_repo,
        summary_repo=course_summary_repo,
        gemini_adapter=gemini,
        usage_logger=env["usage_logger"],
        quota_service=env["quota"],
        sanitizer=get_prompt_sanitizer(),
        chapter_repo=chapter_repo,
        clo_repo=clo_repo,
    )

    # 1. Summarize bare-filename Chapter 2 -> auto-maps ONLY CLO.2, rewrites [CLO2] -> [CLO.2], strips unmapped [CLO.3]
    res_ch2 = await svc.generate_or_update_summary(
        user_id=user_a.id,
        course_id=course.id,
        summary_scope_mode="chapter_current",
        chapter_id=ch2.id,
        force_refresh=True,
    )
    assert res_ch2.clo_codes == ["CLO.2"]
    assert res_ch2.clo_ids == [str(clo2.id)]
    assert "[CLO.2]" in res_ch2.overview
    assert "[CLO.3]" not in res_ch2.overview

    # 2. Cluster synthesis on Chapter 1 (Vietnamese title, unmapped) + Chapter 2 ->
    #    just-in-time semantic auto-mapping on summaries ONLY (0 raw PDF reads!) maps CLO.1 to Chapter 1.
    chunk_repo.raw_doc_reads = 0
    chunk_repo.chapter_reads = 0
    res_cluster = await svc.generate_or_update_summary(
        user_id=user_a.id,
        course_id=course.id,
        summary_scope_mode="chapter_cluster",
        chapter_ids=[ch1.id, ch2.id],
    )
    assert chunk_repo.raw_doc_reads == 0
    assert chunk_repo.chapter_reads == 0
    assert set(res_cluster.clo_codes) == {"CLO.1", "CLO.2"}
    assert "[CLO.1]" in res_cluster.overview
    assert "[CLO.2]" in res_cluster.overview

    # 3. Direct unit check of dotted-code normalization in sanitize_summary_clo_tags
    cleaned = sanitize_summary_clo_tags("Mục A [CLO1] và [CLO.3]", allowed_clos=[clo1])
    assert cleaned == "Mục A [CLO.1] và"


class InMemoryCourseSummarySessionRepo:
    def __init__(self) -> None:
        self.sessions: dict[uuid.UUID, CourseSummarySession] = {}

    async def list_by_course(
        self, course_id: uuid.UUID, user_id: uuid.UUID
    ) -> list[CourseSummarySession]:
        items = [
            s
            for s in self.sessions.values()
            if s.course_id == course_id and s.user_id == user_id
        ]
        items.sort(key=lambda s: s.created_at, reverse=True)
        return items

    async def get_by_id(
        self, session_id: uuid.UUID, course_id: uuid.UUID, user_id: uuid.UUID
    ) -> CourseSummarySession | None:
        s = self.sessions.get(session_id)
        if s and s.course_id == course_id and s.user_id == user_id:
            return s
        return None

    async def get_latest_edited_for_course(
        self, course_id: uuid.UUID, user_id: uuid.UUID
    ) -> CourseSummarySession | None:
        items = [
            s
            for s in self.sessions.values()
            if s.course_id == course_id and s.user_id == user_id and s.is_edited
        ]
        if not items:
            return None
        items.sort(key=lambda s: s.updated_at, reverse=True)
        return items[0]

    async def create_session(
        self,
        *,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        title: str,
        selected_document_ids: list[uuid.UUID],
        summary_scope_mode: str,
        overview: str,
        chapters: list[dict[str, Any]],
        key_concepts: list[dict[str, Any]],
        chapter_id: uuid.UUID | None = None,
        chapter_ids: list[uuid.UUID] | None = None,
        model_name: str | None = None,
        status: str = "completed",
        is_edited: bool = False,
        clo_ids: list[str] | None = None,
    ) -> CourseSummarySession:
        now = datetime.now(UTC)
        rec = CourseSummarySession(
            id=uuid.uuid4(),
            course_id=course_id,
            user_id=user_id,
            title=title[:255],
            selected_document_ids=[str(d) for d in selected_document_ids],
            summary_scope_mode=summary_scope_mode,
            chapter_id=chapter_id,
            chapter_ids=[str(c) for c in (chapter_ids or [])],
            overview=overview,
            chapters=chapters,
            key_concepts=key_concepts,
            status=status,
            model_name=model_name,
            is_edited=is_edited,
            clo_ids=[str(c) for c in (clo_ids or [])],
            created_at=now,
            updated_at=now,
        )
        self.sessions[rec.id] = rec
        return rec

    async def update_session(
        self,
        sess: CourseSummarySession,
        **kwargs: Any,
    ) -> CourseSummarySession:
        if kwargs.get("title") is not None:
            sess.title = str(kwargs["title"])[:255]
        if kwargs.get("selected_document_ids") is not None:
            sess.selected_document_ids = [str(d) for d in kwargs["selected_document_ids"]]
        if kwargs.get("summary_scope_mode") is not None:
            sess.summary_scope_mode = kwargs["summary_scope_mode"]
        sess.chapter_id = kwargs.get("chapter_id")
        if kwargs.get("chapter_ids") is not None:
            sess.chapter_ids = [str(c) for c in kwargs["chapter_ids"]]
        for field in ("overview", "chapters", "key_concepts", "model_name", "status", "is_edited"):
            if kwargs.get(field) is not None:
                setattr(sess, field, kwargs[field])
        if kwargs.get("clo_ids") is not None:
            sess.clo_ids = [str(c) for c in kwargs["clo_ids"]]
        sess.updated_at = datetime.now(UTC)
        return sess

    async def update_session_content(
        self,
        *,
        session_id: uuid.UUID,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        content: str,
        title: str | None = None,
    ) -> CourseSummarySession | None:
        s = await self.get_by_id(session_id, course_id, user_id)
        if not s:
            return None
        s.overview = content
        if title and title.strip():
            s.title = title.strip()[:255]
        s.is_edited = True
        s.updated_at = datetime.now(UTC)
        return s

    async def delete_session(
        self, *, session_id: uuid.UUID, course_id: uuid.UUID, user_id: uuid.UUID
    ) -> bool:
        s = await self.get_by_id(session_id, course_id, user_id)
        if not s:
            return False
        del self.sessions[s.id]
        return True


@pytest.mark.asyncio
async def test_document_scoped_summary_sessions_yc1_yc4_yc5_and_tenant_isolation(
    env: dict[str, Any],
) -> None:
    """Verify full multi-session workflow:
    - Session 1 scoped strictly to Doc 1 (document_outline) excludes Doc 2 & Doc 2's CLOs.
    - Session 2 scoped strictly to Doc 2 (chapter_current) creates a 2nd independent session.
    - YC 1 inline edit on Session 2 sets is_edited=True & syncs to chapter_2 for Practice tab.
    - YC 4 rerun overwrite guard returns 409 on edited session unless confirm_overwrite=True.
    - Strict tenant isolation prevents User B from accessing/modifying/deleting User A's sessions.
    """
    session_repo = InMemoryCourseSummarySessionRepo()
    app.dependency_overrides[get_course_summary_session_repo] = lambda: session_repo

    user_a = env["user_a"]
    token_a = env["token_a"]
    token_b = env["token_b"]
    course_repo: InMemoryCourseRepo = env["course_repo"]
    doc_repo: InMemoryDocumentRepo = env["doc_repo"]
    chunk_repo: InMemoryChunkRepo = env["chunk_repo"]
    chapter_repo: InMemoryChapterRepo = env["chapter_repo"]
    clo_repo: InMemoryCLORepo = env["clo_repo"]
    gemini: RecordingGeminiAdapter = env["gemini"]

    course = course_repo.add_course(user_a.id, name="SPQM Sessions Course")
    doc1 = doc_repo.add_doc(user_a.id, course.id, "SPQM01.pptx", document_role="lecture")
    doc2 = doc_repo.add_doc(user_a.id, course.id, "SPQM02.pptx", document_role="lecture")

    ch1 = chapter_repo.add_chapter(
        course_id=course.id,
        user_id=user_a.id,
        chapter_index=1,
        title="SPQM01 Intro",
        detailed_summary="",
        source_document_id=doc1.id,
    )
    ch2 = chapter_repo.add_chapter(
        course_id=course.id,
        user_id=user_a.id,
        chapter_index=2,
        title="SPQM02 IDEAL",
        detailed_summary="",
        source_document_id=doc2.id,
    )
    chunk_repo.add_chunk(doc1.id, 0, "SESSION_DOC1_ONLY_TEXT", chapter_id=ch1.id)
    chunk_repo.add_chunk(doc2.id, 0, "SESSION_DOC2_ONLY_TEXT", chapter_id=ch2.id)

    clo1 = await clo_repo.create_clo(course.id, user_a.id, "CLO.1", "Process fundamentals")
    clo2 = await clo_repo.create_clo(course.id, user_a.id, "CLO.2", "IDEAL model")
    await clo_repo.set_chapter_clos(ch1.id, [clo1.id])
    await clo_repo.set_chapter_clos(ch2.id, [clo2.id])

    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # 1. Create Session 1 scoped ONLY to Doc 1 (document_outline)
        gemini.calls.clear()
        r1 = await client.post(
            f"/api/v1/courses/{course.id}/summary-sessions",
            headers=headers_a,
            json={
                "document_ids": [str(doc1.id)],
                "summary_scope_mode": "document_outline",
                "title": "Phiên 1 - SPQM01",
            },
        )
        assert r1.status_code == 201, r1.text
        s1 = r1.json()["data"]
        assert s1["title"] == "Phiên 1 - SPQM01"
        assert s1["selected_document_ids"] == [str(doc1.id)]
        assert s1["clo_codes"] == ["CLO.1"]
        assert "SESSION_DOC1_ONLY_TEXT" in gemini.calls[-1]["prompt"]
        assert "SESSION_DOC2_ONLY_TEXT" not in gemini.calls[-1]["prompt"]

        # 2. Reject full_document with 400
        r_bad = await client.post(
            f"/api/v1/courses/{course.id}/summary-sessions",
            headers=headers_a,
            json={"document_ids": [str(doc1.id)], "summary_scope_mode": "full_document"},
        )
        assert r_bad.status_code == 400

        # 3. Create Session 2 scoped ONLY to Doc 2 (chapter_current)
        gemini.calls.clear()
        r2 = await client.post(
            f"/api/v1/courses/{course.id}/summary-sessions",
            headers=headers_a,
            json={
                "document_ids": [str(doc2.id)],
                "summary_scope_mode": "chapter_current",
                "chapter_id": str(ch2.id),
            },
        )
        assert r2.status_code == 201, r2.text
        s2 = r2.json()["data"]
        assert s2["selected_document_ids"] == [str(doc2.id)]
        assert s2["clo_codes"] == ["CLO.2"]
        assert "SESSION_DOC2_ONLY_TEXT" in gemini.calls[-1]["prompt"]
        assert "SESSION_DOC1_ONLY_TEXT" not in gemini.calls[-1]["prompt"]

        # 4. List sessions returns 2 independent sessions
        r_list = await client.get(
            f"/api/v1/courses/{course.id}/summary-sessions", headers=headers_a
        )
        assert r_list.status_code == 200
        assert r_list.json()["data"]["total"] == 2

        # 5. YC 1 inline edit on Session 2 sets is_edited=True AND syncs to Chapter 2
        r_edit = await client.patch(
            f"/api/v1/courses/{course.id}/summary-sessions/{s2['id']}",
            headers=headers_a,
            json={"content": "## Bản sửa tay Session 2\n\nSESSION_EDITED_FACT_999"},
        )
        assert r_edit.status_code == 200
        assert r_edit.json()["data"]["is_edited"] is True
        assert ch2.is_edited is True
        assert "SESSION_EDITED_FACT_999" in ch2.detailed_summary

        # 6. YC 4 rerun overwrite guard on edited Session 2 -> 409 without confirm_overwrite
        r_409 = await client.post(
            f"/api/v1/courses/{course.id}/summary-sessions/{s2['id']}/rerun",
            headers=headers_a,
            json={"summary_scope_mode": "document_outline", "confirm_overwrite": False},
        )
        assert r_409.status_code == 409

        # With confirm_overwrite=True -> 200
        r_rerun = await client.post(
            f"/api/v1/courses/{course.id}/summary-sessions/{s2['id']}/rerun",
            headers=headers_a,
            json={"summary_scope_mode": "document_outline", "confirm_overwrite": True},
        )
        assert r_rerun.status_code == 200
        assert r_rerun.json()["data"]["summary_scope_mode"] == "document_outline"
        assert r_rerun.json()["data"]["is_edited"] is False

        # 7. Tenant isolation: User B gets 404 on list, patch, delete
        assert (
            await client.get(f"/api/v1/courses/{course.id}/summary-sessions", headers=headers_b)
        ).status_code == 404
        assert (
            await client.patch(
                f"/api/v1/courses/{course.id}/summary-sessions/{s2['id']}",
                headers=headers_b,
                json={"content": "hacked"},
            )
        ).status_code == 404
        assert (
            await client.delete(
                f"/api/v1/courses/{course.id}/summary-sessions/{s1['id']}",
                headers=headers_b,
            )
        ).status_code == 404

        # 8. Delete Session 1 succeeds while keeping chapters intact
        r_del = await client.delete(
            f"/api/v1/courses/{course.id}/summary-sessions/{s1['id']}",
            headers=headers_a,
        )
        assert r_del.status_code == 200
        assert len(await chapter_repo.list_by_course(course.id, user_a.id)) == 2


@pytest.mark.asyncio
async def test_lecture_document_with_multiple_chapters_splits_zero_token(
    env: dict[str, Any],
) -> None:
    """Phương án 1: A single lecture document containing multiple chapter headings
    (skipping a dense TOC chunk and deduplicating running slide headers) must split
    automatically into multiple chapters with exact chunk ranges using 0 AI tokens.
    """
    from app.services.chapter_service import ChapterService

    user_a = env["user_a"]
    course = env["course_repo"].add_course(user_a.id, name="Multi-Chapter Lecture Course")
    doc = env["doc_repo"].add_doc(
        user_a.id, course.id, "BaiGiang_TongHop.pdf", document_role="lecture"
    )
    chunk_repo: InMemoryChunkRepo = env["chunk_repo"]
    # Chunk 0: Table of Contents listing 3 chapters stacked together -> MUST be skipped
    chunk_repo.add_chunk(
        doc.id,
        0,
        "Mục lục\nChương 1: Tổng quan\nChương 2: Thiết kế\nChương 3: Kiểm thử",
    )
    # Chunks 1-2: Chapter 1 with repeated running header on slide 2 -> deduplicated
    chunk_repo.add_chunk(doc.id, 1, "Slide 1\nChương 1: Tổng quan hệ thống\nNội dung 1A")
    chunk_repo.add_chunk(doc.id, 2, "Chương 1: Tổng quan hệ thống\nNội dung 1B")
    # Chunks 3-4: Chapter 2
    chunk_repo.add_chunk(doc.id, 3, "Chương 2: Thiết kế kiến trúc\nNội dung 2A")
    chunk_repo.add_chunk(doc.id, 4, "Nội dung 2B tiếp theo")
    # Chunk 5: Chapter 3 (using 'Bài 3')
    chunk_repo.add_chunk(doc.id, 5, "Bài 3: Kiểm thử và bảo trì\nNội dung 3A")

    ch_svc = ChapterService(
        course_repo=env["course_repo"],
        chapter_repo=env["chapter_repo"],
        chunk_repo=chunk_repo,
        document_repo=env["doc_repo"],
    )
    created = await ch_svc.register_document_chapter_skeletons(doc)
    assert len(created) == 3
    assert "Chương 1" in created[0].title
    assert "Chương 2" in created[1].title
    assert "Bài 3" in created[2].title
    assert all(ch.source_document_id == doc.id for ch in created)

    # Single-chapter lecture document still creates 1 chapter (1-to-1)
    single_doc = env["doc_repo"].add_doc(
        user_a.id, course.id, "SPQM01.pptx", document_role="lecture"
    )
    chunk_repo.add_chunk(single_doc.id, 0, "Software Process Improvement Intro")
    chunk_repo.add_chunk(single_doc.id, 1, "Change Drivers and Business Goals")
    single_created = await ch_svc.register_document_chapter_skeletons(single_doc)
    assert len(single_created) == 1
    assert single_created[0].title == "SPQM01"


@pytest.mark.asyncio
async def test_resummarize_reuse_existing_chapters_and_isolated_cluster_summary(
    client: AsyncClient,
    env: dict[str, Any],
) -> None:
    """Verify the single-summary 3-tab workflow:
    1. Initial document_outline creates outline overview & skeleton chapters (detailed_summary="").
    2. User explicitly summarizes & edits Chapter 1 -> persisted in DB.
    3. Uploading Doc 2 and clicking re-summarize with reuse_existing_chapters=True ('Có'):
       - Regenerates document_outline overview covering Doc 1 + Doc 2.
       - Preserves Chapter 1's existing detailed_summary & is_edited=True.
       - Keeps newly uploaded Chapter 2 as skeleton (detailed_summary="").
    4. Running chapter_cluster saves cluster_summary separately WITHOUT overwriting document_outline overview,
       and PATCH /summary with scope_mode='chapter_cluster' edits ONLY cluster_summary.overview.
    5. Clicking re-summarize with reuse_existing_chapters=False ('Không'):
       - Regenerates document_outline overview.
       - Resets Chapter 1 back to skeleton (detailed_summary="", is_edited=False) and clears cluster_summary.
    """
    user_a = env["user_a"]
    headers_a = {"Authorization": f"Bearer {env['token_a']}"}
    course_repo: InMemoryCourseRepo = env["course_repo"]
    doc_repo: InMemoryDocumentRepo = env["doc_repo"]
    chunk_repo: InMemoryChunkRepo = env["chunk_repo"]
    chapter_repo: InMemoryChapterRepo = env["chapter_repo"]

    course = course_repo.add_course(user_a.id, name="Single-Summary Reuse Test")
    doc1 = doc_repo.add_doc(user_a.id, course.id, "BaiGiang_01.pdf", document_role="lecture")
    chunk_repo.add_chunk(doc1.id, 0, "DOC1_TEXT: Tổng quan hệ thống thông tin")

    # 1. Initial summarize (document_outline)
    r_init = await client.post(
        f"/api/v1/courses/{course.id}/summary",
        json={"summary_scope_mode": "document_outline", "force_refresh": True},
        headers=headers_a,
    )
    assert r_init.status_code == 200, r_init.text
    chapters_after_init = await chapter_repo.list_by_course(course.id, user_a.id)
    assert len(chapters_after_init) == 1
    ch1 = chapters_after_init[0]
    assert ch1.detailed_summary == ""

    # 2. User summarizes & edits Chapter 1
    r_ch1 = await client.post(
        f"/api/v1/courses/{course.id}/chapters/{ch1.id}/summary",
        json={"confirm_overwrite": False},
        headers=headers_a,
    )
    assert r_ch1.status_code == 200, r_ch1.text
    r_edit_ch1 = await client.patch(
        f"/api/v1/courses/{course.id}/chapters/{ch1.id}/summary",
        json={"content": "## Bản sửa tay Chương 1\nKEEP_OLD_CHAPTER_CONTENT"},
        headers=headers_a,
    )
    assert r_edit_ch1.status_code == 200, r_edit_ch1.text
    assert ch1.is_edited is True

    # 3. Upload Doc 2 and re-summarize with reuse_existing_chapters=True ('Có')
    doc2 = doc_repo.add_doc(user_a.id, course.id, "BaiGiang_02.pdf", document_role="lecture")
    chunk_repo.add_chunk(doc2.id, 0, "DOC2_TEXT: Phân tích thiết kế hướng đối tượng")

    r_reuse = await client.post(
        f"/api/v1/courses/{course.id}/summary",
        json={
            "summary_scope_mode": "document_outline",
            "force_refresh": True,
            "reuse_existing_chapters": True,
            "confirm_overwrite": True,
        },
        headers=headers_a,
    )
    assert r_reuse.status_code == 200, r_reuse.text
    outline_overview = r_reuse.json()["data"]["overview"]

    refreshed_chapters = await chapter_repo.list_by_course(course.id, user_a.id)
    assert len(refreshed_chapters) == 2
    assert "KEEP_OLD_CHAPTER_CONTENT" in refreshed_chapters[0].detailed_summary
    assert refreshed_chapters[0].is_edited is True
    assert refreshed_chapters[1].source_document_id == doc2.id
    assert refreshed_chapters[1].detailed_summary == ""

    # 4. Run chapter_cluster -> preserves document_outline overview & stores cluster_summary separately
    r_cluster = await client.post(
        f"/api/v1/courses/{course.id}/summary",
        json={
            "summary_scope_mode": "chapter_cluster",
            "chapter_ids": [str(refreshed_chapters[0].id)],
        },
        headers=headers_a,
    )
    assert r_cluster.status_code == 200, r_cluster.text
    cluster_res_data = r_cluster.json()["data"]
    assert cluster_res_data["overview"] == outline_overview
    assert cluster_res_data["summary_scope_mode"] == "document_outline"
    assert cluster_res_data["cluster_summary"] is not None
    assert cluster_res_data["cluster_summary"]["overview"]

    # Inline edit cluster_summary ONLY without touching document_outline overview
    r_edit_cluster = await client.patch(
        f"/api/v1/courses/{course.id}/summary",
        json={
            "content": "## Cụm chương sửa tay\nCLUSTER_EDITED_ONLY",
            "scope_mode": "chapter_cluster",
        },
        headers=headers_a,
    )
    assert r_edit_cluster.status_code == 200, r_edit_cluster.text
    edited_cluster_data = r_edit_cluster.json()["data"]
    assert edited_cluster_data["overview"] == outline_overview
    assert edited_cluster_data["cluster_summary"]["is_edited"] is True
    assert "CLUSTER_EDITED_ONLY" in edited_cluster_data["cluster_summary"]["overview"]

    # 5. Re-summarize with reuse_existing_chapters=False ('Không') -> resets old chapters & clears cluster_summary
    r_reset = await client.post(
        f"/api/v1/courses/{course.id}/summary",
        json={
            "summary_scope_mode": "document_outline",
            "force_refresh": True,
            "reuse_existing_chapters": False,
            "confirm_overwrite": True,
        },
        headers=headers_a,
    )
    assert r_reset.status_code == 200, r_reset.text
    assert r_reset.json()["data"]["cluster_summary"] is None
    chapters_after_reset = await chapter_repo.list_by_course(course.id, user_a.id)
    assert len(chapters_after_reset) == 2
    assert all(ch.detailed_summary == "" for ch in chapters_after_reset)
    assert all(ch.is_edited is False for ch in chapters_after_reset)
