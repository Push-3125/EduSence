"""Comprehensive tests for Progress-Based Summarization ('Tùy chọn tóm tắt theo tiến độ học').

Validates all core acceptance criteria:
1. Full-document one-shot summarization and length/style toggles ('brief', 'general') are completely removed.
2. Output format is fixed to Detailed + Exam/Test Revision Focus.
3. Three selectable scope modes:
   - 'chapter_current' (default): reads ONLY chunks belonging to the selected chapter; keeps 1 active summary/chapter.
   - 'chapter_cluster': synthesizes >= 2 ready chapter summaries (prioritizing is_edited=True) with 0 raw PDF reads.
   - 'document_outline': reads ONLY TOC / headings / opening paragraphs (never full document body).
4. Regenerating over an edited summary (is_edited=True) returns 409 Conflict unless overwrite_edited=True is explicitly sent.
5. Strict multi-tenant isolation across all endpoints.
"""

from __future__ import annotations

import sys
import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.api.v1.courses import router as courses_router
from app.api.v1.summaries import router as summaries_router
from app.core.security import create_access_token, hash_password
from app.main import app
from app.providers.gemini_adapter import GeminiResponse, get_gemini_adapter
from app.providers.usage_logger import AIUsageLogger, get_ai_usage_logger
from app.repositories.chapter_repo import CourseChapter, get_chapter_repo
from app.repositories.chunk_repo import DocumentChunk, get_chunk_repo
from app.repositories.course_repo import Course, get_course_repo
from app.repositories.course_summary_repo import (
    CourseSummary,
    get_course_summary_repo,
)
from app.repositories.document_repo import Document, get_document_repo
from app.repositories.job_repo import get_job_repo
from app.repositories.summary_repo import DocumentSummary, get_summary_repo
from app.repositories.user_repo import Role, User, UserProfile, get_user_repo
from app.services.chapter_service import (
    ChapterConceptItem,
    ChapterService,
    GeneratedChapterContent,
    get_chapter_edit_service,
    get_chapter_read_service,
    get_chapter_service,
)
from app.services.course_summary_service import (
    CourseSummaryService,
    get_course_summary_service,
)
from app.services.quota_service import AIQuotaService, get_quota_service
from app.services.sanitizer import get_prompt_sanitizer
from app.services.summary_service import SummaryService, get_summary_service

if not any(getattr(r, "path", "").startswith("/api/v1/courses") for r in app.routes):
    app.include_router(courses_router)
if not any(
    getattr(r, "path", "").startswith("/api/v1/documents/{document_id}/summaries")
    for r in app.routes
):
    app.include_router(summaries_router)


# ---------------------------------------------------------------------------
# In-Memory Fakes & Spies
# ---------------------------------------------------------------------------


class _UserRepo:
    def __init__(self) -> None:
        self.users: dict[uuid.UUID, User] = {}
        self.role = Role(
            id=uuid.uuid4(),
            name="student",
            description="Student",
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        return self.users.get(user_id)

    def add_student(self, email: str, name: str) -> User:
        uid = uuid.uuid4()
        now = datetime.now(UTC)
        user = User(
            id=uid,
            email=email,
            password_hash=hash_password("Pass123!"),
            is_active=True,
            is_email_verified=True,
            current_plan_code="free",
            created_at=now,
            updated_at=now,
        )
        user.roles = [self.role]
        user.profile = UserProfile(
            user_id=uid,
            full_name=name,
            created_at=now,
            updated_at=now,
        )
        self.users[uid] = user
        return user


class _CourseRepo:
    def __init__(self) -> None:
        self.courses: dict[uuid.UUID, Course] = {}

    def add_course(self, user_id: uuid.UUID, name: str) -> Course:
        now = datetime.now(UTC)
        course = Course(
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
        self.courses[course.id] = course
        return course

    async def get_by_id_and_user(self, course_id: uuid.UUID, user_id: uuid.UUID) -> Course | None:
        c = self.courses.get(course_id)
        return c if c and c.user_id == user_id else None

    async def get_by_id(self, course_id: uuid.UUID, user_id: uuid.UUID) -> Course | None:
        return await self.get_by_id_and_user(course_id, user_id)


class _DocumentRepo:
    def __init__(self) -> None:
        self.docs: dict[uuid.UUID, Document] = {}

    def add_doc(
        self,
        user_id: uuid.UUID,
        title: str,
        course_id: uuid.UUID | None = None,
        document_role: str = "textbook",
    ) -> Document:
        now = datetime.now(UTC)
        doc = Document(
            id=uuid.uuid4(),
            user_id=user_id,
            course_id=course_id,
            title=title,
            original_file_name=f"{title}.pdf",
            storage_object_key=f"docs/{uuid.uuid4()}.pdf",
            file_type="application/pdf",
            file_size_bytes=4096,
            status="embedded",
            total_chunks=6,
            chunks_processed=6,
            document_role=document_role,
            notebook_sync_status="PENDING",
            created_at=now,
            updated_at=now,
        )
        self.docs[doc.id] = doc
        return doc

    async def get_by_id_and_user(self, document_id: uuid.UUID, user_id: uuid.UUID) -> Document | None:
        d = self.docs.get(document_id)
        return d if d and d.user_id == user_id else None

    async def list_documents(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID | None = None,
        status: str | None = None,
        limit: int = 100,
        **_: Any,
    ) -> tuple[list[Document], int]:
        items = [
            d
            for d in self.docs.values()
            if d.user_id == user_id
            and (course_id is None or d.course_id == course_id)
            and (status is None or d.status == status)
        ]
        return items[:limit], len(items)


class _SpyChunkRepo:
    """In-memory chunk repository tracking every raw chunk read call."""

    def __init__(self) -> None:
        self.chunks: list[DocumentChunk] = []
        self.doc_read_calls: int = 0
        self.chapter_read_calls: list[uuid.UUID] = []
        self.outline_read_calls: int = 0

    def reset_spies(self) -> None:
        self.doc_read_calls = 0
        self.chapter_read_calls.clear()
        self.outline_read_calls = 0

    def add_chunk(
        self,
        document_id: uuid.UUID,
        chunk_index: int,
        content: str,
        chapter_id: uuid.UUID | None = None,
        page_number: int = 1,
    ) -> DocumentChunk:
        now = datetime.now(UTC)
        c = DocumentChunk(
            id=uuid.uuid4(),
            document_id=document_id,
            chapter_id=chapter_id,
            chunk_index=chunk_index,
            content=content,
            page_number=page_number,
            token_count=len(content.split()),
            embedding=[0.0] * 768,
            created_at=now,
            updated_at=now,
        )
        self.chunks.append(c)
        return c

    async def get_text_chunks_by_document(self, document_id: uuid.UUID) -> list[DocumentChunk]:
        self.doc_read_calls += 1
        res = [c for c in self.chunks if c.document_id == document_id]
        res.sort(key=lambda c: c.chunk_index)
        return res

    async def get_chunks_by_document(self, document_id: uuid.UUID) -> list[DocumentChunk]:
        return await self.get_text_chunks_by_document(document_id)

    async def get_text_chunks_by_chapter(
        self, user_id: uuid.UUID, chapter_id: uuid.UUID
    ) -> list[DocumentChunk]:
        self.chapter_read_calls.append(chapter_id)
        res = [c for c in self.chunks if c.chapter_id == chapter_id]
        res.sort(key=lambda c: c.chunk_index)
        return res

    async def get_outline_chunks_by_document(
        self, document_id: uuid.UUID, intro_chunk_count: int = 3, max_chunks: int = 20
    ) -> list[DocumentChunk]:
        self.outline_read_calls += 1
        all_doc = [c for c in self.chunks if c.document_id == document_id]
        all_doc.sort(key=lambda c: c.chunk_index)
        selected = [
            c
            for c in all_doc
            if c.chunk_index < intro_chunk_count
            or "Chương " in c.content
            or c.content.lstrip().startswith("#")
        ]
        return selected[:max_chunks]

    async def assign_chapter_to_document_chunks(
        self,
        document_id: uuid.UUID,
        chapter_id: uuid.UUID,
        start_chunk_index: int | None = None,
        end_chunk_index: int | None = None,
    ) -> int:
        count = 0
        for c in self.chunks:
            if c.document_id != document_id:
                continue
            if start_chunk_index is not None and c.chunk_index < start_chunk_index:
                continue
            if end_chunk_index is not None and c.chunk_index > end_chunk_index:
                continue
            c.chapter_id = chapter_id
            count += 1
        return count


class _ChapterRepo:
    def __init__(self) -> None:
        self.chapters: dict[uuid.UUID, CourseChapter] = {}

    def add_chapter(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        chapter_index: int,
        title: str,
        source_document_id: uuid.UUID | None = None,
        detailed_summary: str = "",
        status: str = "pending",
        is_edited: bool = False,
        start_chunk_index: int | None = None,
        end_chunk_index: int | None = None,
    ) -> CourseChapter:
        now = datetime.now(UTC)
        ch = CourseChapter(
            id=uuid.uuid4(),
            course_id=course_id,
            user_id=user_id,
            source_document_id=source_document_id,
            chapter_index=chapter_index,
            title=title,
            short_description="Mô tả chương",
            detailed_summary=detailed_summary,
            is_edited=is_edited,
            key_topics=[],
            key_concepts=[],
            start_chunk_index=start_chunk_index,
            end_chunk_index=end_chunk_index,
            source_mode="textbook_toc",
            status=status,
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
                c
                for c in self.chapters.values()
                if c.course_id == course_id and c.chapter_index == chapter_index and c.user_id == user_id
            ),
            None,
        )

    async def list_by_course(
        self, course_id: uuid.UUID, user_id: uuid.UUID, **_: Any
    ) -> list[CourseChapter]:
        res = [
            c for c in self.chapters.values() if c.course_id == course_id and c.user_id == user_id
        ]
        res.sort(key=lambda c: c.chapter_index)
        return res

    async def list_by_source_document(
        self, source_document_id: uuid.UUID, user_id: uuid.UUID
    ) -> list[CourseChapter]:
        res = [
            c
            for c in self.chapters.values()
            if c.source_document_id == source_document_id and c.user_id == user_id
        ]
        res.sort(key=lambda c: c.chapter_index)
        return res

    async def list_by_ids(
        self,
        chapter_ids: list[uuid.UUID],
        user_id: uuid.UUID,
        course_id: uuid.UUID | None = None,
    ) -> list[CourseChapter]:
        res = [
            c
            for c in self.chapters.values()
            if c.id in chapter_ids
            and c.user_id == user_id
            and (course_id is None or c.course_id == course_id)
        ]
        res.sort(key=lambda c: c.chapter_index)
        return res

    async def get_next_chapter_index(self, course_id: uuid.UUID, user_id: uuid.UUID) -> int:
        items = await self.list_by_course(course_id, user_id)
        return (max(c.chapter_index for c in items) if items else 0) + 1

    async def update(self, chapter: CourseChapter, **kwargs: Any) -> CourseChapter:
        for k, v in kwargs.items():
            if hasattr(chapter, k):
                setattr(chapter, k, v)
        chapter.updated_at = datetime.now(UTC)
        return chapter

    async def update_chapter_summary(
        self, chapter: CourseChapter, content: str, short_description: str | None = None
    ) -> CourseChapter:
        chapter.detailed_summary = content
        if short_description is not None:
            chapter.short_description = short_description
        chapter.is_edited = True
        chapter.status = "ready"
        chapter.updated_at = datetime.now(UTC)
        return chapter


class _ScopedSummaryRepo:
    def __init__(self) -> None:
        self.items: dict[uuid.UUID, DocumentSummary] = {}

    async def get_by_scope_key(
        self, user_id: uuid.UUID, scope_key: str
    ) -> DocumentSummary | None:
        return next(
            (s for s in self.items.values() if s.user_id == user_id and s.scope_key == scope_key),
            None,
        )

    async def upsert_scoped_summary(
        self,
        user_id: uuid.UUID,
        scope_mode: str,
        scope_key: str,
        content: str,
        model_name: str | None = None,
        document_id: uuid.UUID | None = None,
        course_id: uuid.UUID | None = None,
        chapter_id: uuid.UUID | None = None,
        chapter_ids: list[uuid.UUID] | list[str] | None = None,
        is_edited: bool = False,
    ) -> DocumentSummary:
        existing = await self.get_by_scope_key(user_id=user_id, scope_key=scope_key)
        now = datetime.now(UTC)
        if existing is not None:
            existing.content = content
            existing.scope_mode = scope_mode
            existing.document_id = document_id
            existing.course_id = course_id
            existing.chapter_id = chapter_id
            existing.chapter_ids = [str(cid) for cid in (chapter_ids or [])]
            existing.is_edited = is_edited
            existing.model_name = model_name or existing.model_name
            existing.updated_at = now
            return existing

        sid = uuid.uuid4()
        row = DocumentSummary(
            id=sid,
            document_id=document_id,
            course_id=course_id,
            user_id=user_id,
            summary_type="detailed",
            scope_mode=scope_mode,
            chapter_id=chapter_id,
            chapter_ids=[str(cid) for cid in (chapter_ids or [])],
            scope_key=scope_key,
            content=content,
            is_edited=is_edited,
            model_name=model_name or "gemini-2.5-flash",
            created_at=now,
            updated_at=now,
        )
        self.items[sid] = row
        return row

    async def get_summary(
        self, user_id: uuid.UUID, summary_id: uuid.UUID
    ) -> DocumentSummary | None:
        s = self.items.get(summary_id)
        return s if s and s.user_id == user_id else None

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

    async def list_summaries_by_document(
        self, user_id: uuid.UUID, document_id: uuid.UUID
    ) -> list[DocumentSummary]:
        return [
            s for s in self.items.values() if s.user_id == user_id and s.document_id == document_id
        ]

    async def list_summaries_by_course(
        self, user_id: uuid.UUID, course_id: uuid.UUID, scope_mode: str | None = None
    ) -> list[DocumentSummary]:
        return [
            s
            for s in self.items.values()
            if s.user_id == user_id
            and s.course_id == course_id
            and (scope_mode is None or s.scope_mode == scope_mode)
        ]


class _CourseSummaryRepo:
    def __init__(self) -> None:
        self.rows: dict[uuid.UUID, CourseSummary] = {}

    async def get_by_course_id(
        self, course_id: uuid.UUID, user_id: uuid.UUID
    ) -> CourseSummary | None:
        r = self.rows.get(course_id)
        return r if r and r.user_id == user_id else None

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
        preserve_edited_overview: bool = False,
    ) -> CourseSummary:
        now = datetime.now(UTC)
        prev = self.rows.get(course_id)
        keep_ov = bool(preserve_edited_overview and prev and prev.is_edited)
        row = CourseSummary(
            id=prev.id if prev else uuid.uuid4(),
            course_id=course_id,
            user_id=user_id,
            overview=prev.overview if (keep_ov and prev) else overview,
            is_edited=True if keep_ov else is_edited,
            chapters=chapters,
            key_concepts=key_concepts,
            source_document_ids=[str(d) for d in source_document_ids],
            model_name=model_name,
            status=status,
            created_at=prev.created_at if prev else now,
            updated_at=now,
        )
        self.rows[course_id] = row
        return row

    async def sync_chapter_preview(self, **_: Any) -> None:
        return None


class _MockGemini:
    def __init__(self) -> None:
        self.model = "gemini-2.5-flash"
        self.text_calls: list[dict[str, Any]] = []
        self.structured_calls: list[dict[str, Any]] = []
        self.text_reply = (
            "## 1. Mục tiêu & Khung kiến thức cốt lõi\nNắm vững cơ chế bộ nhớ ảo.\n\n"
            "## 2. Phân tích kiến thức chi tiết\nBảng phân trang và TLB.\n\n"
            "## 3. Trọng tâm ôn tập Thi & Kiểm tra\nPhân biệt Page Fault với Segmentation Fault."
        )

    async def agenerate_text(
        self,
        prompt: str,
        system_instruction: str | None = None,
        **_: Any,
    ) -> GeminiResponse:
        self.text_calls.append({"prompt": prompt, "system_instruction": system_instruction or ""})
        return GeminiResponse(
            text=self.text_reply,
            model=self.model,
            prompt_tokens=120,
            completion_tokens=90,
            total_tokens=210,
            finish_reason="STOP",
        )

    async def agenerate_structured(
        self,
        prompt: str,
        response_schema: Any,
        system_instruction: str | None = None,
        **_: Any,
    ) -> Any:
        self.structured_calls.append(
            {"prompt": prompt, "system_instruction": system_instruction or ""}
        )
        return GeneratedChapterContent(
            title="Chương 2: Bộ nhớ ảo & Phân trang",
            short_description="Cơ chế dịch địa chỉ qua TLB và thuật toán thay thế trang LRU.",
            detailed_summary=(
                "## 1. Mục tiêu & Khung kiến thức cốt lõi\nHiểu cơ chế phân trang.\n\n"
                "## 2. Phân tích kiến thức chi tiết\nTLB tăng tốc tra cứu bảng trang.\n\n"
                "## 3. Trọng tâm ôn tập Thi & Kiểm tra\nBài tập tính Effective Access Time (EAT) và bẫy Belady."
            ),
            key_topics=["Paging", "TLB", "LRU"],
            key_concepts=[
                ChapterConceptItem(
                    concept="TLB",
                    definition="Bộ đệm ánh xạ địa chỉ tốc độ cao",
                )
            ],
        )


class _FakeQuota(AIQuotaService):
    def __init__(self) -> None:
        self.calls = 0

    async def reserve_quota(self, user_id: Any, plan_code: str = "free", target_date: Any = None) -> Any:
        self.calls += 1
        m = MagicMock()
        m.remaining = 9
        return m

    async def refund_quota(self, user_id: Any, target_date: Any = None) -> None:
        return None


class _NoopLogger(AIUsageLogger):
    def __init__(self) -> None:
        super().__init__(repository=None)

    async def log_ai_call(self, **_: Any) -> None:
        return None


def _auth(user_id: uuid.UUID) -> dict[str, str]:
    token = create_access_token(subject=str(user_id), expires_delta=timedelta(hours=1))
    return {"Authorization": f"Bearer {token}"}


@pytest_asyncio.fixture
async def progress_env() -> AsyncGenerator[dict[str, Any], None]:
    user_repo = _UserRepo()
    course_repo = _CourseRepo()
    doc_repo = _DocumentRepo()
    chunk_repo = _SpyChunkRepo()
    chapter_repo = _ChapterRepo()
    scoped_sum_repo = _ScopedSummaryRepo()
    course_sum_repo = _CourseSummaryRepo()
    gemini = _MockGemini()
    quota = _FakeQuota()
    usage_logger = _NoopLogger()
    sanitizer = get_prompt_sanitizer()
    job_repo = AsyncMock()

    alice = user_repo.add_student("alice@edusense.test", "Alice")
    bob = user_repo.add_student("bob@edusense.test", "Bob")
    course = course_repo.add_course(alice.id, "Hệ điều hành")
    doc = doc_repo.add_doc(alice.id, "Giáo trình Hệ điều hành", course_id=course.id)

    ch1 = chapter_repo.add_chapter(
        course_id=course.id,
        user_id=alice.id,
        chapter_index=1,
        title="Chương 1: Quản lý tiến trình",
        source_document_id=doc.id,
        detailed_summary="## Chương 1\nTiến trình, PCB và lập lịch Round Robin.",
        status="ready",
        is_edited=False,
        start_chunk_index=0,
        end_chunk_index=1,
    )
    ch2 = chapter_repo.add_chapter(
        course_id=course.id,
        user_id=alice.id,
        chapter_index=2,
        title="Chương 2: Bộ nhớ ảo",
        source_document_id=doc.id,
        detailed_summary="",
        status="pending",
        is_edited=False,
        start_chunk_index=2,
        end_chunk_index=3,
    )
    ch3 = chapter_repo.add_chapter(
        course_id=course.id,
        user_id=alice.id,
        chapter_index=3,
        title="Chương 3: Hệ thống tập tin",
        source_document_id=doc.id,
        detailed_summary="",
        status="pending",
        is_edited=False,
        start_chunk_index=4,
        end_chunk_index=5,
    )

    chunk_repo.add_chunk(
        doc.id, 0, "Mục lục giáo trình: Chương 1 Tiến trình, Chương 2 Bộ nhớ ảo, Chương 3 Tập tin.", ch1.id, 1
    )
    chunk_repo.add_chunk(doc.id, 1, "CHƯƠNG_1_CHUNK_ONLY: Khối điều khiển tiến trình PCB.", ch1.id, 2)
    chunk_repo.add_chunk(doc.id, 2, "Chương 2: Bộ nhớ ảo\nCHƯƠNG_2_CHUNK_A: Bảng phân trang và TLB.", ch2.id, 10)
    chunk_repo.add_chunk(doc.id, 3, "CHƯƠNG_2_CHUNK_B: Thuật toán thay thế trang LRU.", ch2.id, 11)
    chunk_repo.add_chunk(doc.id, 4, "Chương 3: Hệ thống tập tin\nCHƯƠNG_3_CHUNK_ONLY: Inode và FAT.", ch3.id, 20)
    chunk_repo.add_chunk(doc.id, 5, "BÍ_MẬT_THÂN_BÀI_KHÔNG_ĐƯỢC_ĐỌC: Chi tiết cài đặt ổ cứng mức thấp.", ch3.id, 21)

    chapter_svc = ChapterService(
        course_repo=course_repo,  # type: ignore[arg-type]
        chapter_repo=chapter_repo,  # type: ignore[arg-type]
        chunk_repo=chunk_repo,  # type: ignore[arg-type]
        summary_repo=course_sum_repo,  # type: ignore[arg-type]
        gemini_adapter=gemini,  # type: ignore[arg-type]
        usage_logger=usage_logger,
        sanitizer=sanitizer,
        quota_service=quota,
    )
    summary_svc = SummaryService(
        summary_repo=scoped_sum_repo,  # type: ignore[arg-type]
        document_repo=doc_repo,  # type: ignore[arg-type]
        chunk_repo=chunk_repo,  # type: ignore[arg-type]
        job_repo=job_repo,
        gemini_adapter=gemini,  # type: ignore[arg-type]
        usage_logger=usage_logger,
        quota_service=quota,
        sanitizer=sanitizer,
        chapter_repo=chapter_repo,  # type: ignore[arg-type]
        course_repo=course_repo,  # type: ignore[arg-type]
    )
    course_summary_svc = CourseSummaryService(
        course_repo=course_repo,  # type: ignore[arg-type]
        document_repo=doc_repo,  # type: ignore[arg-type]
        chunk_repo=chunk_repo,  # type: ignore[arg-type]
        summary_repo=course_sum_repo,  # type: ignore[arg-type]
        gemini_adapter=gemini,  # type: ignore[arg-type]
        usage_logger=usage_logger,
        quota_service=quota,
        sanitizer=sanitizer,
        chapter_repo=chapter_repo,  # type: ignore[arg-type]
        doc_summary_repo=scoped_sum_repo,  # type: ignore[arg-type]
    )

    app.dependency_overrides[get_user_repo] = lambda: user_repo
    app.dependency_overrides[get_course_repo] = lambda: course_repo
    app.dependency_overrides[get_document_repo] = lambda: doc_repo
    app.dependency_overrides[get_chunk_repo] = lambda: chunk_repo
    app.dependency_overrides[get_chapter_repo] = lambda: chapter_repo
    app.dependency_overrides[get_summary_repo] = lambda: scoped_sum_repo
    app.dependency_overrides[get_course_summary_repo] = lambda: course_sum_repo
    app.dependency_overrides[get_job_repo] = lambda: job_repo
    app.dependency_overrides[get_gemini_adapter] = lambda: gemini
    app.dependency_overrides[get_ai_usage_logger] = lambda: usage_logger
    app.dependency_overrides[get_quota_service] = lambda: quota
    app.dependency_overrides[get_chapter_read_service] = lambda: chapter_svc
    app.dependency_overrides[get_chapter_edit_service] = lambda: chapter_svc
    app.dependency_overrides[get_chapter_service] = lambda: chapter_svc
    app.dependency_overrides[get_summary_service] = lambda: summary_svc
    app.dependency_overrides[get_course_summary_service] = lambda: course_summary_svc

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield {
            "client": ac,
            "alice": alice,
            "bob": bob,
            "course": course,
            "doc": doc,
            "ch1": ch1,
            "ch2": ch2,
            "ch3": ch3,
            "chunk_repo": chunk_repo,
            "chapter_repo": chapter_repo,
            "scoped_sum_repo": scoped_sum_repo,
            "gemini": gemini,
            "quota": quota,
        }

    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# 1. Chapter Current: Reads ONLY Selected Chapter Chunks + Single Summary + 409 Overwrite Guard
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_chapter_current_reads_only_selected_chapter_and_enforces_overwrite_guard(
    progress_env: dict[str, Any],
) -> None:
    client: AsyncClient = progress_env["client"]
    alice = progress_env["alice"]
    course = progress_env["course"]
    ch2 = progress_env["ch2"]
    chunk_repo: _SpyChunkRepo = progress_env["chunk_repo"]
    gemini: _MockGemini = progress_env["gemini"]
    quota: _FakeQuota = progress_env["quota"]

    headers = _auth(alice.id)
    chunk_repo.reset_spies()

    # 1. Summarize pending Chapter 2 via POST /courses/{course_id}/chapters/{ch2.id}/summary
    res = await client.post(
        f"/api/v1/courses/{course.id}/chapters/{ch2.id}/summary",
        json={"overwrite_edited": False},
        headers=headers,
    )
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["id"] == str(ch2.id)
    assert data["status"] == "ready"
    assert data["is_edited"] is False
    assert "Trọng tâm ôn tập Thi & Kiểm tra" in data["detailed_summary"]

    # Verify ONLY Chapter 2's chunks were read (0 full-document reads, no Ch1 or Ch3 text!)
    assert chunk_repo.doc_read_calls == 0
    assert chunk_repo.chapter_read_calls == [ch2.id]
    sent_prompt = gemini.structured_calls[-1]["prompt"]
    assert "CHƯƠNG_2_CHUNK_A" in sent_prompt
    assert "CHƯƠNG_2_CHUNK_B" in sent_prompt
    assert "CHƯƠNG_1_CHUNK_ONLY" not in sent_prompt
    assert "CHƯƠNG_3_CHUNK_ONLY" not in sent_prompt
    assert "Chi tiết + Trọng tâm ôn tập" in gemini.structured_calls[-1]["system_instruction"]

    # 2. Inline-edit Chapter 2 -> sets is_edited = True
    edited_md = "## Chương 2 (Học viên hiệu đính)\n\nCông thức EAT = alpha*(TLB + mem) + (1-alpha)*(TLB + 2*mem)."
    patch_res = await client.patch(
        f"/api/v1/courses/{course.id}/chapters/{ch2.id}/summary",
        json={"content": edited_md},
        headers=headers,
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["data"]["is_edited"] is True

    # 3. Attempting to regenerate WITHOUT overwrite_edited=True MUST fail with 409 Conflict (0 AI calls)
    calls_before = len(gemini.structured_calls)
    quota_before = quota.calls
    conflict_res = await client.post(
        f"/api/v1/courses/{course.id}/chapters/{ch2.id}/summary",
        json={"overwrite_edited": False},
        headers=headers,
    )
    assert conflict_res.status_code == 409
    assert len(gemini.structured_calls) == calls_before
    assert quota.calls == quota_before
    assert ch2.detailed_summary == edited_md

    # 4. Regenerating WITH overwrite_edited=True overwrites the single row and resets is_edited=False
    ok_res = await client.post(
        f"/api/v1/courses/{course.id}/chapters/{ch2.id}/summary",
        json={"overwrite_edited": True},
        headers=headers,
    )
    assert ok_res.status_code == 200
    assert ok_res.json()["data"]["is_edited"] is False
    assert ok_res.json()["data"]["detailed_summary"] != edited_md

    # Verify chapter count remains strictly 3 (1 active summary per chapter, no duplicate rows)
    list_res = await client.get(f"/api/v1/courses/{course.id}/chapters", headers=headers)
    assert list_res.json()["data"]["total"] == 3


# ---------------------------------------------------------------------------
# 2. Chapter Cluster: 0 Raw PDF Reads + Prioritizes Edited Summaries + Rejects Pending Chapters
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_chapter_cluster_reuses_summaries_with_zero_pdf_reads_and_prioritizes_edits(
    progress_env: dict[str, Any],
) -> None:
    client: AsyncClient = progress_env["client"]
    alice = progress_env["alice"]
    course = progress_env["course"]
    doc = progress_env["doc"]
    ch1 = progress_env["ch1"]
    ch2 = progress_env["ch2"]
    ch3 = progress_env["ch3"]
    chunk_repo: _SpyChunkRepo = progress_env["chunk_repo"]
    gemini: _MockGemini = progress_env["gemini"]

    headers = _auth(alice.id)

    # 1. Fewer than 2 chapters -> 400 Bad Request
    too_few = await client.post(
        f"/api/v1/documents/{doc.id}/summaries",
        json={"scope_mode": "chapter_cluster", "chapter_ids": [str(ch1.id)]},
        headers=headers,
    )
    assert too_few.status_code == 400

    # 2. Including pending/un-summarized Chapter 3 -> 400 Bad Request
    with_pending = await client.post(
        f"/api/v1/documents/{doc.id}/summaries",
        json={"scope_mode": "chapter_cluster", "chapter_ids": [str(ch1.id), str(ch3.id)]},
        headers=headers,
    )
    assert with_pending.status_code == 400

    # 3. Student manually authors/edits Chapter 2 -> becomes ready + is_edited=True
    custom_ch2 = "## Chương 2 (Bản sửa tay của học viên)\n\nĐịnh lý Belady xảy ra với FIFO, không xảy ra với LRU."
    await client.patch(
        f"/api/v1/courses/{course.id}/chapters/{ch2.id}/summary",
        json={"content": custom_ch2},
        headers=headers,
    )
    chunk_repo.reset_spies()

    # 4. Synthesize cluster [ch1, ch2] via course endpoint -> 0 raw PDF chunk reads!
    cluster_res = await client.post(
        f"/api/v1/courses/{course.id}/summary",
        json={
            "scope_mode": "chapter_cluster",
            "chapter_ids": [str(ch2.id), str(ch1.id)],
            "overwrite_edited": False,
        },
        headers=headers,
    )
    assert cluster_res.status_code == 200
    scoped = cluster_res.json()["scoped_summary"]
    assert scoped is not None
    assert scoped["scope_mode"] == "chapter_cluster"
    assert scoped["chapter_ids"] == [str(ch1.id), str(ch2.id)]

    # CRITICAL ASSERTION: Zero raw chunk repository reads!
    assert chunk_repo.doc_read_calls == 0
    assert chunk_repo.chapter_read_calls == []
    assert chunk_repo.outline_read_calls == 0

    cluster_prompt = gemini.text_calls[-1]["prompt"]
    assert "[BẢN TÓM TẮT ĐÃ CHỈNH SỬA THỦ CÔNG — ƯU TIÊN TUYỆT ĐỐI]" in cluster_prompt
    assert "Định lý Belady xảy ra với FIFO" in cluster_prompt
    assert "CHƯƠNG_2_CHUNK_A" not in cluster_prompt

    # 5. Saved cluster summary is retrievable via GET /courses/{id}/summaries and inline-editable
    list_scoped = await client.get(
        f"/api/v1/courses/{course.id}/summaries?scope_mode=chapter_cluster",
        headers=headers,
    )
    assert list_scoped.status_code == 200
    assert len(list_scoped.json()["data"]) == 1
    cluster_sum_id = scoped["id"]

    await client.patch(
        f"/api/v1/summaries/{cluster_sum_id}",
        json={"content": "## Tổng hợp Chương 1 & 2 (Đã sửa tay)"},
        headers=headers,
    )

    # Regenerating edited cluster without overwrite_edited=True -> 409 Conflict
    cluster_conflict = await client.post(
        f"/api/v1/courses/{course.id}/summary",
        json={
            "scope_mode": "chapter_cluster",
            "chapter_ids": [str(ch1.id), str(ch2.id)],
            "overwrite_edited": False,
        },
        headers=headers,
    )
    assert cluster_conflict.status_code == 409


# ---------------------------------------------------------------------------
# 3. Document Outline: Reads ONLY TOC / Headings / Opening Paragraphs + Multi-Tenant Isolation
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_document_outline_excludes_body_chunks_and_enforces_tenant_isolation(
    progress_env: dict[str, Any],
) -> None:
    client: AsyncClient = progress_env["client"]
    alice = progress_env["alice"]
    bob = progress_env["bob"]
    course = progress_env["course"]
    doc = progress_env["doc"]
    ch1 = progress_env["ch1"]
    chunk_repo: _SpyChunkRepo = progress_env["chunk_repo"]
    gemini: _MockGemini = progress_env["gemini"]

    headers_alice = _auth(alice.id)
    headers_bob = _auth(bob.id)
    chunk_repo.reset_spies()

    # 1. Generate document_outline -> reads only TOC/opening/headings, excludes deep body chunks
    outline_res = await client.post(
        f"/api/v1/documents/{doc.id}/summaries",
        json={"scope_mode": "document_outline"},
        headers=headers_alice,
    )
    assert outline_res.status_code == 201
    outline_data = outline_res.json()["data"]
    assert outline_data["scope_mode"] == "document_outline"
    assert outline_data["summary_type"] == "detailed"
    assert chunk_repo.doc_read_calls == 0
    assert chunk_repo.outline_read_calls == 1

    outline_prompt = gemini.text_calls[-1]["prompt"]
    assert "Mục lục giáo trình" in outline_prompt
    assert "Chương 2: Bộ nhớ ảo" in outline_prompt
    assert "Chương 3: Hệ thống tập tin" in outline_prompt
    assert "BÍ_MẬT_THÂN_BÀI_KHÔNG_ĐƯỢC_ĐỌC" not in outline_prompt

    # 2. Multi-tenant isolation: Bob gets 404 across all course & chapter summary endpoints
    res_bob_ch = await client.post(
        f"/api/v1/courses/{course.id}/chapters/{ch1.id}/summary",
        json={"overwrite_edited": False},
        headers=headers_bob,
    )
    assert res_bob_ch.status_code == 404

    res_bob_course = await client.post(
        f"/api/v1/courses/{course.id}/summary",
        json={"scope_mode": "document_outline"},
        headers=headers_bob,
    )
    assert res_bob_course.status_code == 404

    res_bob_list = await client.get(
        f"/api/v1/courses/{course.id}/summaries",
        headers=headers_bob,
    )
    assert res_bob_list.status_code == 404
