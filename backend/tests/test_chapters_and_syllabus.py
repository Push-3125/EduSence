"""Tests for Phase 1 & Phase 2: Document Roles, Syllabus Fallback, Chapter Splitting & Zero-Token Reads."""

from __future__ import annotations

import sys
import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.api.v1.courses import router as courses_router
from app.api.v1.documents import router as documents_router
from app.core.security import create_access_token, hash_password
from app.main import app
from app.repositories.chapter_repo import CourseChapter, get_chapter_repo
from app.repositories.chunk_repo import DocumentChunk, DocumentChunkRepository
from app.repositories.course_repo import Course, CourseRepository, get_course_repo
from app.repositories.course_summary_repo import CourseSummary, CourseSummaryRepository, get_course_summary_repo
from app.repositories.document_repo import Document, DocumentRepository, get_document_repo
from app.repositories.user_repo import Role, User, UserProfile, UserRepository, get_user_repo
from app.services.chapter_service import (
    CONTENT_DRIVEN_STATUS_MESSAGE,
    ChapterConceptItem,
    ChapterService,
    ExtractedCLOItem,
    ExtractedSyllabusCLOs,
    ExtractedTextbookTOC,
    GeneratedChapterContent,
    TextbookTOCEntry,
    get_chapter_edit_service,
    get_chapter_read_service,
)
from app.services.course_service import CourseService, get_course_service
from app.services.course_summary_service import CourseSummaryService, get_course_summary_service
from app.services.document_service import DocumentService, get_document_service
from app.services.sanitizer import get_prompt_sanitizer

if not any(getattr(route, "path", "").startswith("/api/v1/courses") for route in app.routes):
    app.include_router(courses_router)
if not any(getattr(route, "path", "").startswith("/api/v1/documents") for route in app.routes):
    app.include_router(documents_router)


# ---------------------------------------------------------------------------
# In-Memory Test Doubles
# ---------------------------------------------------------------------------


class FakeUserRepository(UserRepository):
    def __init__(self) -> None:
        self.users: dict[uuid.UUID, User] = {}
        self.roles: dict[str, Role] = {
            "student": Role(
                id=uuid.uuid4(),
                name="student",
                description="Student role",
                created_at=datetime.now(UTC),
                updated_at=datetime.now(UTC),
            )
        }

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        return self.users.get(user_id)

    async def create_test_user(self, email: str, full_name: str = "Student") -> User:
        user_id = uuid.uuid4()
        now = datetime.now(UTC)
        user = User(
            id=user_id,
            email=email,
            password_hash=hash_password("ValidPass123!"),
            is_active=True,
            is_email_verified=True,
            current_plan_code="free",
            created_at=now,
            updated_at=now,
        )
        user.roles = [self.roles["student"]]
        user.profile = UserProfile(
            user_id=user_id,
            full_name=full_name,
            created_at=now,
            updated_at=now,
        )
        self.users[user_id] = user
        return user


class FakeCourseRepository(CourseRepository):
    def __init__(self) -> None:
        self.courses: dict[uuid.UUID, Course] = {}

    async def create(
        self,
        user_id: uuid.UUID,
        name: str,
        course_code: str | None = None,
        description: str | None = None,
        instructor: str | None = None,
        semester: str | None = None,
        academic_year: str | None = None,
        status: str = "active",
        has_syllabus: bool = False,
        syllabus_clos: list[Any] | None = None,
        reference_mode: str = "content_driven",
    ) -> Course:
        now = datetime.now(UTC)
        course = Course(
            id=uuid.uuid4(),
            user_id=user_id,
            name=name.strip(),
            course_code=course_code,
            description=description,
            instructor=instructor,
            semester=semester,
            academic_year=academic_year,
            status=status,
            has_syllabus=has_syllabus,
            syllabus_clos=syllabus_clos if syllabus_clos is not None else [],
            reference_mode=reference_mode,
            created_at=now,
            updated_at=now,
        )
        self.courses[course.id] = course
        return course

    async def get_by_id_and_user(
        self, course_id: uuid.UUID, user_id: uuid.UUID
    ) -> Course | None:
        c = self.courses.get(course_id)
        return c if c and c.user_id == user_id else None

    async def get_by_id(
        self, course_id: uuid.UUID, user_id: uuid.UUID
    ) -> Course | None:
        return await self.get_by_id_and_user(course_id=course_id, user_id=user_id)

    async def get_by_code_semester_year(
        self,
        user_id: uuid.UUID,
        course_code: str | None,
        semester: str | None,
        academic_year: str | None,
    ) -> Course | None:
        return None

    async def update_syllabus_metadata(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        syllabus_clos: list[Any],
        has_syllabus: bool = True,
        reference_mode: str = "syllabus",
    ) -> Course | None:
        course = await self.get_by_id_and_user(course_id=course_id, user_id=user_id)
        if not course:
            return None
        course.has_syllabus = has_syllabus
        course.syllabus_clos = syllabus_clos
        course.reference_mode = reference_mode
        course.updated_at = datetime.now(UTC)
        return course


class FakeDocumentRepository(DocumentRepository):
    def __init__(self) -> None:
        self.documents: dict[uuid.UUID, Document] = {}

    async def create(
        self,
        user_id: uuid.UUID,
        title: str,
        original_file_name: str,
        storage_object_key: str,
        file_type: str,
        file_size_bytes: int,
        course_id: uuid.UUID | None = None,
        page_count: int | None = None,
        status: str = "pending",
        id: uuid.UUID | None = None,
        document_role: str = "lecture",
        notebook_source_id: str | None = None,
        notebook_sync_status: str = "PENDING",
    ) -> Document:
        now = datetime.now(UTC)
        doc = Document(
            id=id or uuid.uuid4(),
            user_id=user_id,
            course_id=course_id,
            title=title.strip(),
            original_file_name=original_file_name.strip(),
            storage_object_key=storage_object_key.strip(),
            file_type=file_type.strip(),
            file_size_bytes=file_size_bytes,
            page_count=page_count,
            status=status,
            total_chunks=0,
            chunks_processed=0,
            processing_error_code=None,
            document_role=document_role,
            notebook_source_id=notebook_source_id,
            notebook_sync_status=notebook_sync_status,
            created_at=now,
            updated_at=now,
        )
        self.documents[doc.id] = doc
        return doc

    async def get_by_id_and_user(
        self, document_id: uuid.UUID, user_id: uuid.UUID
    ) -> Document | None:
        doc = self.documents.get(document_id)
        return doc if doc and doc.user_id == user_id else None

    async def list_by_user(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID | None = None,
        status: str | None = None,
        search_query: str | None = None,
        file_type: str | None = None,
        tag: str | None = None,
        sort_by: str = "created_at",
        sort_order: str = "desc",
        skip: int = 0,
        limit: int = 50,
        document_role: str | None = None,
    ) -> tuple[list[Document], int]:
        matching = [
            d
            for d in self.documents.values()
            if d.user_id == user_id
            and (course_id is None or d.course_id == course_id)
            and (status is None or d.status == status)
            and (document_role is None or d.document_role == document_role)
        ]
        matching.sort(key=lambda d: d.created_at, reverse=True)
        return matching[skip : skip + limit], len(matching)

    async def update(self, document: Document, **kwargs: Any) -> Document:
        for k, v in kwargs.items():
            if hasattr(document, k):
                setattr(document, k, v)
        document.updated_at = datetime.now(UTC)
        return document


class FakeChunkRepository(DocumentChunkRepository):
    def __init__(self) -> None:
        self.chunks: list[DocumentChunk] = []

    def add_chunk(
        self,
        document_id: uuid.UUID,
        chunk_index: int,
        content: str,
        page_number: int | None = 1,
    ) -> DocumentChunk:
        now = datetime.now(UTC)
        chunk = DocumentChunk(
            id=uuid.uuid4(),
            document_id=document_id,
            chapter_id=None,
            chunk_index=chunk_index,
            content=content,
            page_number=page_number,
            token_count=len(content.split()),
            embedding=[0.01] * 768,
            created_at=now,
            updated_at=now,
        )
        self.chunks.append(chunk)
        return chunk

    async def get_text_chunks_by_document(
        self, document_id: uuid.UUID
    ) -> list[DocumentChunk]:
        matched = [c for c in self.chunks if c.document_id == document_id]
        matched.sort(key=lambda c: c.chunk_index)
        return matched

    async def get_text_chunks_by_chapter(
        self, user_id: uuid.UUID, chapter_id: uuid.UUID
    ) -> list[DocumentChunk]:
        matched = [c for c in self.chunks if c.chapter_id == chapter_id]
        matched.sort(key=lambda c: c.chunk_index)
        return matched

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


class FakeChapterRepository:
    def __init__(self) -> None:
        self.chapters: dict[uuid.UUID, CourseChapter] = {}

    async def upsert_chapter(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        chapter_index: int,
        title: str,
        source_document_id: uuid.UUID | None = None,
        short_description: str = "",
        detailed_summary: str = "",
        key_topics: list[Any] | None = None,
        key_concepts: list[Any] | None = None,
        start_page: int | None = None,
        end_page: int | None = None,
        start_chunk_index: int | None = None,
        end_chunk_index: int | None = None,
        source_mode: str = "lecture_1to1",
        status: str = "ready",
        preserve_edited: bool = False,
        is_edited: bool = False,
    ) -> CourseChapter:
        now = datetime.now(UTC)
        existing = next(
            (
                ch
                for ch in self.chapters.values()
                if ch.course_id == course_id and ch.chapter_index == chapter_index
            ),
            None,
        )
        if existing is not None:
            keep_edited = bool(preserve_edited and getattr(existing, "is_edited", False))
            existing.source_document_id = source_document_id
            if not keep_edited:
                existing.title = title[:500]
                existing.short_description = short_description
                existing.detailed_summary = detailed_summary
                existing.is_edited = is_edited
            existing.key_topics = key_topics if key_topics is not None else []
            existing.key_concepts = key_concepts if key_concepts is not None else []
            existing.start_page = start_page
            existing.end_page = end_page
            existing.start_chunk_index = start_chunk_index
            existing.end_chunk_index = end_chunk_index
            existing.source_mode = source_mode
            existing.status = status
            existing.updated_at = now
            return existing

        ch = CourseChapter(
            id=uuid.uuid4(),
            course_id=course_id,
            user_id=user_id,
            source_document_id=source_document_id,
            chapter_index=chapter_index,
            title=title[:500],
            short_description=short_description,
            detailed_summary=detailed_summary,
            is_edited=is_edited,
            key_topics=key_topics if key_topics is not None else [],
            key_concepts=key_concepts if key_concepts is not None else [],
            start_page=start_page,
            end_page=end_page,
            start_chunk_index=start_chunk_index,
            end_chunk_index=end_chunk_index,
            source_mode=source_mode,
            status=status,
            created_at=now,
            updated_at=now,
        )
        self.chapters[ch.id] = ch
        return ch

    async def update(self, chapter: CourseChapter, **kwargs: Any) -> CourseChapter:
        for key, value in kwargs.items():
            if hasattr(chapter, key):
                setattr(chapter, key, value)
        chapter.updated_at = datetime.now(UTC)
        return chapter

    async def update_chapter_summary(
        self,
        chapter: CourseChapter,
        content: str,
        short_description: str | None = None,
    ) -> CourseChapter:
        chapter.detailed_summary = content
        if short_description is not None:
            chapter.short_description = short_description
        chapter.is_edited = True
        if chapter.status in ("pending", "generating", "failed"):
            chapter.status = "ready"
        chapter.updated_at = datetime.now(UTC)
        return chapter

    async def get_by_id(
        self, chapter_id: uuid.UUID, user_id: uuid.UUID
    ) -> CourseChapter | None:
        ch = self.chapters.get(chapter_id)
        return ch if ch and ch.user_id == user_id else None

    async def list_by_ids(
        self,
        chapter_ids: list[uuid.UUID],
        user_id: uuid.UUID,
        course_id: uuid.UUID | None = None,
    ) -> list[CourseChapter]:
        items = [
            ch
            for ch in self.chapters.values()
            if ch.id in chapter_ids
            and ch.user_id == user_id
            and (course_id is None or ch.course_id == course_id)
        ]
        items.sort(key=lambda ch: ch.chapter_index)
        return items

    async def list_by_course(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        source_document_ids: list[uuid.UUID] | None = None,
    ) -> list[CourseChapter]:
        items = [
            ch
            for ch in self.chapters.values()
            if ch.course_id == course_id
            and ch.user_id == user_id
            and (source_document_ids is None or ch.source_document_id in source_document_ids)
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
        existing = [
            ch.chapter_index
            for ch in self.chapters.values()
            if ch.course_id == course_id and ch.user_id == user_id
        ]
        return (max(existing) if existing else 0) + 1

    async def get_by_course_and_id(
        self, course_id: uuid.UUID, chapter_id: uuid.UUID, user_id: uuid.UUID
    ) -> CourseChapter | None:
        ch = self.chapters.get(chapter_id)
        if ch and ch.course_id == course_id and ch.user_id == user_id:
            return ch
        return None

    async def get_by_course_and_index(
        self, course_id: uuid.UUID, chapter_index: int, user_id: uuid.UUID
    ) -> CourseChapter | None:
        return next(
            (
                ch
                for ch in self.chapters.values()
                if ch.course_id == course_id
                and ch.chapter_index == chapter_index
                and ch.user_id == user_id
            ),
            None,
        )

    async def delete_by_source_document(
        self, source_document_id: uuid.UUID, user_id: uuid.UUID
    ) -> int:
        to_delete = [
            cid
            for cid, ch in self.chapters.items()
            if ch.source_document_id == source_document_id and ch.user_id == user_id
        ]
        for cid in to_delete:
            del self.chapters[cid]
        return len(to_delete)


class FakeCourseSummaryRepository(CourseSummaryRepository):
    def __init__(self) -> None:
        self.summaries: dict[uuid.UUID, CourseSummary] = {}

    async def get_by_course_id(
        self, course_id: uuid.UUID, user_id: uuid.UUID
    ) -> CourseSummary | None:
        s = self.summaries.get(course_id)
        return s if s and s.user_id == user_id else None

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
        prev = self.summaries.get(course_id)
        keep_ov = bool(preserve_edited_overview and prev and getattr(prev, "is_edited", False))
        summary = CourseSummary(
            id=prev.id if prev else uuid.uuid4(),
            course_id=course_id,
            user_id=user_id,
            overview=prev.overview if (keep_ov and prev) else overview,
            is_edited=True if keep_ov else is_edited,
            chapters=chapters,
            key_concepts=key_concepts,
            source_document_ids=[str(doc_id) for doc_id in source_document_ids],
            model_name=model_name,
            status=status,
            created_at=prev.created_at if prev else now,
            updated_at=now,
        )
        self.summaries[course_id] = summary
        return summary

    async def update_overview_content(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        content: str,
    ) -> CourseSummary | None:
        summary = await self.get_by_course_id(course_id=course_id, user_id=user_id)
        if not summary:
            return None
        summary.overview = content
        summary.is_edited = True
        summary.updated_at = datetime.now(UTC)
        return summary

    async def sync_chapter_preview(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        chapter_index: int,
        short_description: str,
    ) -> None:
        summary = await self.get_by_course_id(course_id=course_id, user_id=user_id)
        if not summary or not isinstance(summary.chapters, list):
            return
        updated_chapters: list[dict[str, Any]] = []
        for item in summary.chapters:
            if isinstance(item, dict) and item.get("chapter_index") == chapter_index:
                copied = dict(item)
                copied["description"] = short_description
                updated_chapters.append(copied)
            else:
                updated_chapters.append(item)
        summary.chapters = updated_chapters
        summary.updated_at = datetime.now(UTC)


class FakeStorageClient:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def upload_file(
        self, object_name: str, file_data: bytes, length: int, content_type: str
    ) -> None:
        self.objects[object_name] = file_data

    def delete_file(self, object_name: str) -> None:
        self.objects.pop(object_name, None)

    def generate_presigned_download_url(self, object_name: str, **kwargs: Any) -> str:
        return f"https://minio.local/presigned/{object_name}"


def make_auth_headers(user_id: uuid.UUID) -> dict[str, str]:
    token = create_access_token(subject=str(user_id), expires_delta=timedelta(hours=1))
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def fake_user_repo() -> FakeUserRepository:
    return FakeUserRepository()


@pytest.fixture
def fake_course_repo() -> FakeCourseRepository:
    return FakeCourseRepository()


@pytest.fixture
def fake_doc_repo() -> FakeDocumentRepository:
    return FakeDocumentRepository()


@pytest.fixture
def fake_chunk_repo() -> FakeChunkRepository:
    return FakeChunkRepository()


@pytest.fixture
def fake_chapter_repo() -> FakeChapterRepository:
    return FakeChapterRepository()


@pytest.fixture
def fake_summary_repo() -> FakeCourseSummaryRepository:
    return FakeCourseSummaryRepository()


@pytest.fixture
def fake_storage() -> FakeStorageClient:
    return FakeStorageClient()


@pytest_asyncio.fixture
async def student_a(fake_user_repo: FakeUserRepository) -> User:
    return await fake_user_repo.create_test_user("student.a@edusense.test", "Alice")


@pytest_asyncio.fixture
async def student_b(fake_user_repo: FakeUserRepository) -> User:
    return await fake_user_repo.create_test_user("student.b@edusense.test", "Bob")


@pytest_asyncio.fixture
async def client(
    fake_user_repo: FakeUserRepository,
    fake_course_repo: FakeCourseRepository,
    fake_doc_repo: FakeDocumentRepository,
    fake_chunk_repo: FakeChunkRepository,
    fake_chapter_repo: FakeChapterRepository,
    fake_summary_repo: FakeCourseSummaryRepository,
    fake_storage: FakeStorageClient,
) -> AsyncGenerator[AsyncClient, None]:
    course_svc = CourseService(course_repo=fake_course_repo)
    doc_svc = DocumentService(
        document_repo=fake_doc_repo,
        course_repo=fake_course_repo,
        storage_client=fake_storage,  # type: ignore[arg-type]
        chunk_repo=fake_chunk_repo,
    )
    chapter_read_svc = ChapterService(
        course_repo=fake_course_repo,
        chapter_repo=fake_chapter_repo,  # type: ignore[arg-type]
        summary_repo=fake_summary_repo,
    )
    summary_svc = CourseSummaryService(
        course_repo=fake_course_repo,
        document_repo=fake_doc_repo,
        chunk_repo=fake_chunk_repo,
        summary_repo=fake_summary_repo,
        gemini_adapter=MagicMock(),
        usage_logger=MagicMock(),
        quota_service=MagicMock(),
        sanitizer=get_prompt_sanitizer(),
        chapter_repo=fake_chapter_repo,  # type: ignore[arg-type]
    )

    app.dependency_overrides[get_user_repo] = lambda: fake_user_repo
    app.dependency_overrides[get_course_repo] = lambda: fake_course_repo
    app.dependency_overrides[get_document_repo] = lambda: fake_doc_repo
    app.dependency_overrides[get_chapter_repo] = lambda: fake_chapter_repo
    app.dependency_overrides[get_course_summary_repo] = lambda: fake_summary_repo
    app.dependency_overrides[get_course_service] = lambda: course_svc
    app.dependency_overrides[get_document_service] = lambda: doc_svc
    app.dependency_overrides[get_chapter_read_service] = lambda: chapter_read_svc
    app.dependency_overrides[get_chapter_edit_service] = lambda: chapter_read_svc
    app.dependency_overrides[get_course_summary_service] = lambda: summary_svc

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# 1. Document Role Upload & Auto-Detection
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_document_role_upload_explicit_and_auto_detection(
    client: AsyncClient,
    student_a: User,
    fake_course_repo: FakeCourseRepository,
) -> None:
    course = await fake_course_repo.create(user_id=student_a.id, name="Giải tích 1")
    headers = make_auth_headers(student_a.id)

    with patch("app.worker.tasks.document_tasks.ingest_document_task.delay"):
        # Explicit roles
        res_lec = await client.post(
            "/api/v1/documents/upload",
            data={"course_id": str(course.id), "document_role": "lecture"},
            files={"file": ("week1_slides.pdf", b"%PDF-1.4 lecture", "application/pdf")},
            headers=headers,
        )
        assert res_lec.status_code == 201
        assert res_lec.json()["data"]["document_role"] == "lecture"

        res_tb = await client.post(
            "/api/v1/documents/upload",
            data={"course_id": str(course.id), "document_role": "textbook"},
            files={"file": ("book.pdf", b"%PDF-1.4 textbook", "application/pdf")},
            headers=headers,
        )
        assert res_tb.status_code == 201
        assert res_tb.json()["data"]["document_role"] == "textbook"

        # Auto-detection when document_role omitted
        res_auto_syl = await client.post(
            "/api/v1/documents/upload",
            data={"course_id": str(course.id), "title": "Đề cương học phần Giải tích 1"},
            files={"file": ("de_cuong.pdf", b"%PDF-1.4 syllabus", "application/pdf")},
            headers=headers,
        )
        assert res_auto_syl.status_code == 201
        assert res_auto_syl.json()["data"]["document_role"] == "syllabus"

        res_auto_tb = await client.post(
            "/api/v1/documents/upload",
            data={"course_id": str(course.id)},
            files={"file": ("Giáo trình Toán cao cấp.pdf", b"%PDF-1.4 tb", "application/pdf")},
            headers=headers,
        )
        assert res_auto_tb.status_code == 201
        assert res_auto_tb.json()["data"]["document_role"] == "textbook"

        # Role filtering in GET /api/v1/documents
        res_list = await client.get(
            "/api/v1/documents?document_role=syllabus",
            headers=headers,
        )
        assert res_list.status_code == 200
        assert res_list.json()["data"]["total"] == 1
        assert res_list.json()["data"]["items"][0]["document_role"] == "syllabus"


# ---------------------------------------------------------------------------
# 2. Non-Blocking Syllabus Fallback (content_driven)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_course_without_syllabus_returns_content_driven_status(
    client: AsyncClient,
    student_a: User,
    fake_course_repo: FakeCourseRepository,
) -> None:
    course = await fake_course_repo.create(
        user_id=student_a.id,
        name="Cấu trúc dữ liệu",
        has_syllabus=False,
        reference_mode="content_driven",
    )
    headers = make_auth_headers(student_a.id)

    res_course = await client.get(f"/api/v1/courses/{course.id}", headers=headers)
    assert res_course.status_code == 200
    course_data = res_course.json()["data"]
    assert course_data["has_syllabus"] is False
    assert course_data["reference_mode"] == "content_driven"
    assert course_data["syllabus_status_message"] == CONTENT_DRIVEN_STATUS_MESSAGE

    res_summary = await client.get(f"/api/v1/courses/{course.id}/summary", headers=headers)
    assert res_summary.status_code == 200
    summary_payload = res_summary.json()
    assert summary_payload["has_syllabus"] is False
    assert summary_payload["reference_mode"] == "content_driven"
    assert summary_payload["syllabus_status_message"] == CONTENT_DRIVEN_STATUS_MESSAGE

    res_chapters = await client.get(f"/api/v1/courses/{course.id}/chapters", headers=headers)
    assert res_chapters.status_code == 200
    chapters_data = res_chapters.json()["data"]
    assert chapters_data["has_syllabus"] is False
    assert chapters_data["reference_mode"] == "content_driven"
    assert chapters_data["syllabus_status_message"] == CONTENT_DRIVEN_STATUS_MESSAGE


# ---------------------------------------------------------------------------
# 3. Syllabus Late-Upload Preserves Existing Chapters
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_late_syllabus_upload_preserves_existing_chapters(
    client: AsyncClient,
    student_a: User,
    fake_course_repo: FakeCourseRepository,
    fake_doc_repo: FakeDocumentRepository,
    fake_chunk_repo: FakeChunkRepository,
    fake_chapter_repo: FakeChapterRepository,
    fake_summary_repo: FakeCourseSummaryRepository,
) -> None:
    course = await fake_course_repo.create(user_id=student_a.id, name="Hệ điều hành")

    # Pre-create 3 chapters before syllabus exists
    original_ids: list[uuid.UUID] = []
    for idx in range(1, 4):
        ch = await fake_chapter_repo.upsert_chapter(
            course_id=course.id,
            user_id=student_a.id,
            chapter_index=idx,
            title=f"Chương {idx}: Chủ đề {idx}",
            short_description=f"Mô tả ngắn chương {idx}.",
            detailed_summary=f"## Chi tiết chương {idx}",
            key_topics=[f"Topic {idx}"],
            key_concepts=[{"concept": f"Concept {idx}", "definition": f"Def {idx}"}],
            source_mode="lecture_1to1",
            status="ready",
        )
        original_ids.append(ch.id)

    syllabus_doc = await fake_doc_repo.create(
        user_id=student_a.id,
        course_id=course.id,
        title="Đề cương Hệ điều hành",
        original_file_name="syllabus_os.pdf",
        storage_object_key=f"docs/{student_a.id}/syl.pdf",
        file_type="application/pdf",
        file_size_bytes=1024,
        status="embedded",
        document_role="syllabus",
    )
    fake_chunk_repo.add_chunk(
        syllabus_doc.id,
        0,
        "CLO1: Hiểu tiến trình và lập lịch CPU. CLO2: Quản lý bộ nhớ ảo và hệ thống file.",
        page_number=1,
    )

    mock_gemini = MagicMock()
    mock_gemini.model = "gemini-2.5-flash"
    mock_gemini.agenerate_structured = AsyncMock(
        return_value=ExtractedSyllabusCLOs(
            clos=[
                ExtractedCLOItem(code="CLO1", description="Hiểu tiến trình và lập lịch CPU", topics=["Process"]),
                ExtractedCLOItem(code="CLO2", description="Quản lý bộ nhớ ảo", topics=["Memory"]),
            ]
        )
    )

    chapter_service = ChapterService(
        course_repo=fake_course_repo,
        chapter_repo=fake_chapter_repo,  # type: ignore[arg-type]
        chunk_repo=fake_chunk_repo,
        summary_repo=fake_summary_repo,
        gemini_adapter=mock_gemini,
        usage_logger=None,
        sanitizer=get_prompt_sanitizer(),
    )
    result = await chapter_service.process_document_post_ingestion(syllabus_doc)
    assert result == []

    # Course updated to syllabus mode
    assert course.has_syllabus is True
    assert course.reference_mode == "syllabus"
    assert len(course.syllabus_clos) == 2

    # All 3 existing chapters kept identical IDs & content
    chapters_after = await fake_chapter_repo.list_by_course(course.id, student_a.id)
    assert [c.id for c in chapters_after] == original_ids
    assert [c.title for c in chapters_after] == [
        "Chương 1: Chủ đề 1",
        "Chương 2: Chủ đề 2",
        "Chương 3: Chủ đề 3",
    ]
    assert chapters_after[0].detailed_summary == "## Chi tiết chương 1"

    # Course detail API reflects updated syllabus status
    res = await client.get(f"/api/v1/courses/{course.id}", headers=make_auth_headers(student_a.id))
    assert res.status_code == 200
    assert res.json()["data"]["has_syllabus"] is True
    assert res.json()["data"]["reference_mode"] == "syllabus"
    assert res.json()["data"]["syllabus_status_message"] is None


# ---------------------------------------------------------------------------
# 4. Auto Chapter Splitting (lecture 1-1 & textbook TOC)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_lecture_1to1_chapter_splitting_and_idempotent_retry(
    fake_user_repo: FakeUserRepository,
    fake_course_repo: FakeCourseRepository,
    fake_doc_repo: FakeDocumentRepository,
    fake_chunk_repo: FakeChunkRepository,
    fake_chapter_repo: FakeChapterRepository,
    fake_summary_repo: FakeCourseSummaryRepository,
) -> None:
    student = await fake_user_repo.create_test_user("lec@edusense.test")
    course = await fake_course_repo.create(user_id=student.id, name="Mạng máy tính")

    doc1 = await fake_doc_repo.create(
        user_id=student.id,
        course_id=course.id,
        title="Bài 1: Mô hình OSI",
        original_file_name="bai1.pdf",
        storage_object_key="docs/bai1.pdf",
        file_type="application/pdf",
        file_size_bytes=512,
        status="embedded",
        document_role="lecture",
    )
    c1_0 = fake_chunk_repo.add_chunk(doc1.id, 0, "Mô hình OSI gồm 7 tầng.", page_number=1)
    c1_1 = fake_chunk_repo.add_chunk(doc1.id, 1, "Tầng vật lý truyền bit.", page_number=2)

    doc2 = await fake_doc_repo.create(
        user_id=student.id,
        course_id=course.id,
        title="Bài 2: Giao thức TCP/IP",
        original_file_name="bai2.pdf",
        storage_object_key="docs/bai2.pdf",
        file_type="application/pdf",
        file_size_bytes=512,
        status="embedded",
        document_role="lecture",
    )
    c2_0 = fake_chunk_repo.add_chunk(doc2.id, 0, "TCP đảm bảo truyền tin tin cậy.", page_number=1)

    mock_gemini = MagicMock()
    mock_gemini.model = "gemini-2.5-flash"
    mock_gemini.agenerate_structured = AsyncMock(
        side_effect=[
            GeneratedChapterContent(
                title="Chương 1: Mô hình OSI",
                short_description="Giới thiệu mô hình 7 tầng OSI. Nền tảng truyền thông mạng.",
                detailed_summary="## Mô hình OSI\n- 7 tầng chuẩn hóa",
                key_topics=["OSI 7 layers", "Encapsulation"],
                key_concepts=[ChapterConceptItem(concept="OSI", definition="Mô hình tham chiếu 7 tầng")],
            ),
            GeneratedChapterContent(
                title="Chương 2: Giao thức TCP/IP",
                short_description="Tổng quan bộ giao thức TCP/IP. Đảm bảo kết nối đầu-cuối.",
                detailed_summary="## TCP/IP\n- Handshake 3 bước",
                key_topics=["TCP", "IP"],
                key_concepts=[ChapterConceptItem(concept="TCP", definition="Giao thức hướng kết nối")],
            ),
            GeneratedChapterContent(
                title="Chương 1: Mô hình OSI (Updated)",
                short_description="Mô tả cập nhật sau retry.",
                detailed_summary="## Mô hình OSI (Updated)",
                key_topics=["OSI"],
                key_concepts=[],
            ),
        ]
    )

    service = ChapterService(
        course_repo=fake_course_repo,
        chapter_repo=fake_chapter_repo,  # type: ignore[arg-type]
        chunk_repo=fake_chunk_repo,
        summary_repo=fake_summary_repo,
        gemini_adapter=mock_gemini,
        sanitizer=get_prompt_sanitizer(),
    )

    ch1_list = await service.process_document_post_ingestion(doc1)
    ch2_list = await service.process_document_post_ingestion(doc2)
    assert len(ch1_list) == 1
    assert len(ch2_list) == 1
    assert ch1_list[0].chapter_index == 1
    assert ch2_list[0].chapter_index == 2
    assert ch1_list[0].source_mode == "lecture_1to1"
    assert ch1_list[0].status == "pending"
    assert ch2_list[0].status == "pending"
    assert ch1_list[0].detailed_summary == ""
    assert c1_0.chapter_id == ch1_list[0].id
    assert c1_1.chapter_id == ch1_list[0].id
    assert c2_0.chapter_id == ch2_list[0].id
    # Post-ingestion creates 0-token pending skeletons without calling Gemini
    mock_gemini.agenerate_structured.assert_not_called()

    # Does NOT auto-create fake course_summaries before user clicks Summarize
    summary = await fake_summary_repo.get_by_course_id(course.id, student.id)
    assert summary is None

    # Summarizing chapter 1 via progress mode populates its single active summary
    ch1_detail = await service.summarize_single_chapter(
        user_id=student.id,
        course_id=course.id,
        chapter_identifier=ch1_list[0].id,
    )
    assert ch1_detail.status == "ready"
    assert ch1_detail.title == "Chương 1: Mô hình OSI"
    assert mock_gemini.agenerate_structured.call_count == 1

    # If a course summary already exists, chapter splitting syncs its chapters list and preserves ready summary
    await fake_summary_repo.upsert_summary(
        course_id=course.id,
        user_id=student.id,
        overview="Tổng quan do người dùng bấm nút tạo",
        chapters=[],
        key_concepts=[],
        source_document_ids=[doc1.id],
    )

    # Idempotent re-run on doc1 keeps 2 chapters total and preserves chapter 1's ready summary
    await service.process_document_post_ingestion(doc1)
    all_chapters = await fake_chapter_repo.list_by_course(course.id, student.id)
    assert len(all_chapters) == 2
    assert all_chapters[0].title == "Chương 1: Mô hình OSI"
    assert all_chapters[0].status == "ready"
    synced_summary = await fake_summary_repo.get_by_course_id(course.id, student.id)
    assert synced_summary is not None
    assert len(synced_summary.chapters) == 2


@pytest.mark.asyncio
async def test_textbook_toc_splitting_and_chunk_mapping(
    fake_user_repo: FakeUserRepository,
    fake_course_repo: FakeCourseRepository,
    fake_doc_repo: FakeDocumentRepository,
    fake_chunk_repo: FakeChunkRepository,
    fake_chapter_repo: FakeChapterRepository,
    fake_summary_repo: FakeCourseSummaryRepository,
) -> None:
    student = await fake_user_repo.create_test_user("tb@edusense.test")
    course = await fake_course_repo.create(user_id=student.id, name="Trí tuệ nhân tạo")

    tb_doc = await fake_doc_repo.create(
        user_id=student.id,
        course_id=course.id,
        title="Giáo trình Trí tuệ nhân tạo",
        original_file_name="ai_textbook.pdf",
        storage_object_key="docs/ai_textbook.pdf",
        file_type="application/pdf",
        file_size_bytes=4096,
        status="embedded",
        document_role="textbook",
    )
    chunks: list[DocumentChunk] = []
    for idx in range(6):
        page = (idx // 2) * 5 + 1
        chunks.append(
            fake_chunk_repo.add_chunk(
                tb_doc.id,
                idx,
                f"Nội dung đoạn {idx} của giáo trình AI.",
                page_number=page,
            )
        )

    mock_gemini = MagicMock()
    mock_gemini.model = "gemini-2.5-flash"
    mock_gemini.agenerate_structured = AsyncMock(
        side_effect=[
            ExtractedTextbookTOC(
                chapters=[
                    TextbookTOCEntry(
                        title="Chương 1: Tìm kiếm không gian trạng thái",
                        start_chunk_index=0,
                        end_chunk_index=2,
                        start_page=1,
                        end_page=15,
                    ),
                    TextbookTOCEntry(
                        title="Chương 2: Học máy cơ bản",
                        start_chunk_index=3,
                        end_chunk_index=5,
                        start_page=16,
                        end_page=30,
                    ),
                ]
            ),
            GeneratedChapterContent(
                title="Chương 1: Tìm kiếm không gian trạng thái",
                short_description="Các giải thuật BFS, DFS, A*.",
                detailed_summary="## Tìm kiếm\n- BFS, DFS, A*",
                key_topics=["BFS", "A*"],
                key_concepts=[ChapterConceptItem(concept="Heuristic", definition="Hàm ước lượng chi phí")],
            ),
            GeneratedChapterContent(
                title="Chương 2: Học máy cơ bản",
                short_description="Học có giám sát và không giám sát.",
                detailed_summary="## Học máy\n- Hồi quy, phân lớp",
                key_topics=["Supervised Learning"],
                key_concepts=[ChapterConceptItem(concept="Overfitting", definition="Mô hình học vẹt")],
            ),
        ]
    )

    service = ChapterService(
        course_repo=fake_course_repo,
        chapter_repo=fake_chapter_repo,  # type: ignore[arg-type]
        chunk_repo=fake_chunk_repo,
        summary_repo=fake_summary_repo,
        gemini_adapter=mock_gemini,
        sanitizer=get_prompt_sanitizer(),
    )
    created = await service.process_document_post_ingestion(tb_doc)
    assert len(created) == 2
    assert created[0].source_mode == "textbook_toc"
    assert created[0].status == "pending"
    assert created[1].status == "pending"
    assert created[0].detailed_summary == ""
    assert created[0].start_page == 1
    assert created[0].end_page == 15
    assert created[0].start_chunk_index == 0
    assert created[0].end_chunk_index == 2
    assert created[1].start_page == 16
    assert created[1].end_page == 30
    # Only TOC boundary extraction ran (1 AI call); zero bulk per-chapter summary calls!
    assert mock_gemini.agenerate_structured.call_count == 1

    for c in chunks[:3]:
        assert c.chapter_id == created[0].id
    for c in chunks[3:]:
        assert c.chapter_id == created[1].id


# ---------------------------------------------------------------------------
# 5. Zero-Token Chapter Read Endpoints & Ownership Enforcement
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_zero_token_chapter_reads_and_tenant_isolation(
    client: AsyncClient,
    student_a: User,
    student_b: User,
    fake_course_repo: FakeCourseRepository,
    fake_chapter_repo: FakeChapterRepository,
) -> None:
    course_a = await fake_course_repo.create(user_id=student_a.id, name="Cơ sở dữ liệu")
    ch2 = await fake_chapter_repo.upsert_chapter(
        course_id=course_a.id,
        user_id=student_a.id,
        chapter_index=2,
        title="Chương 2: Chuẩn hóa BCNF",
        short_description="Phụ thuộc hàm và dạng chuẩn.",
        detailed_summary="## Chuẩn hóa\n- 1NF, 2NF, 3NF, BCNF",
        key_topics=["BCNF", "Functional Dependency"],
        key_concepts=[{"concept": "BCNF", "definition": "Boyce-Codd Normal Form"}],
        start_page=11,
        end_page=25,
    )
    ch1 = await fake_chapter_repo.upsert_chapter(
        course_id=course_a.id,
        user_id=student_a.id,
        chapter_index=1,
        title="Chương 1: Mô hình ER",
        short_description="Thực thể và mối kết hợp.",
        detailed_summary="## Mô hình ER\n- Entity, Relationship",
        key_topics=["ER Diagram"],
        key_concepts=[{"concept": "Entity", "definition": "Đối tượng dữ liệu"}],
        start_page=1,
        end_page=10,
    )

    headers_a = make_auth_headers(student_a.id)
    headers_b = make_auth_headers(student_b.id)

    with (
        patch("app.providers.gemini_adapter.get_gemini_adapter") as mock_gemini_dep,
        patch("app.services.quota_service.get_quota_service") as mock_quota_dep,
    ):
        # 1. List chapters ordered by chapter_index ASC (0 AI calls)
        res_list = await client.get(
            f"/api/v1/courses/{course_a.id}/chapters",
            headers=headers_a,
        )
        assert res_list.status_code == 200
        payload = res_list.json()["data"]
        assert payload["total"] == 2
        assert [item["chapter_index"] for item in payload["items"]] == [1, 2]
        assert payload["items"][0]["id"] == str(ch1.id)
        assert payload["items"][1]["id"] == str(ch2.id)
        assert payload["syllabus_status_message"] == CONTENT_DRIVEN_STATUS_MESSAGE

        # 2. Detail by chapter UUID
        res_detail_uuid = await client.get(
            f"/api/v1/courses/{course_a.id}/chapters/{ch2.id}",
            headers=headers_a,
        )
        assert res_detail_uuid.status_code == 200
        detail_data = res_detail_uuid.json()["data"]
        assert detail_data["course_title"] == "Cơ sở dữ liệu"
        assert detail_data["detailed_summary"] == "## Chuẩn hóa\n- 1NF, 2NF, 3NF, BCNF"
        assert detail_data["key_topics"] == ["BCNF", "Functional Dependency"]

        # 3. Detail by integer chapter_index
        res_detail_idx = await client.get(
            f"/api/v1/courses/{course_a.id}/chapters/1",
            headers=headers_a,
        )
        assert res_detail_idx.status_code == 200
        assert res_detail_idx.json()["data"]["id"] == str(ch1.id)

        # Zero AI / Quota invocations
        mock_gemini_dep.assert_not_called()
        mock_quota_dep.assert_not_called()

    # 4. Tenant isolation: Student B cannot read Student A's chapters
    res_b_list = await client.get(
        f"/api/v1/courses/{course_a.id}/chapters",
        headers=headers_b,
    )
    assert res_b_list.status_code == 404

    res_b_detail = await client.get(
        f"/api/v1/courses/{course_a.id}/chapters/{ch1.id}",
        headers=headers_b,
    )
    assert res_b_detail.status_code == 404


# ---------------------------------------------------------------------------
# 6. Inline Chapter & Course Summary Editing (PATCH Endpoints + Preserve Guard)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_patch_chapter_and_course_summary_inline_edit_and_preserve_guard(
    client: AsyncClient,
    student_a: User,
    student_b: User,
    fake_course_repo: FakeCourseRepository,
    fake_doc_repo: FakeDocumentRepository,
    fake_chunk_repo: FakeChunkRepository,
    fake_chapter_repo: FakeChapterRepository,
    fake_summary_repo: FakeCourseSummaryRepository,
) -> None:
    course_a = await fake_course_repo.create(user_id=student_a.id, name="Kiến trúc máy tính")
    doc_a = await fake_doc_repo.create(
        user_id=student_a.id,
        course_id=course_a.id,
        title="Bài 1: Pipeline CPU",
        original_file_name="pipeline.pdf",
        storage_object_key="docs/pipeline.pdf",
        file_type="application/pdf",
        file_size_bytes=2048,
        status="embedded",
        document_role="lecture",
    )
    fake_chunk_repo.add_chunk(doc_a.id, 0, "Pipeline 5 tầng: IF, ID, EX, MEM, WB.")

    ch1 = await fake_chapter_repo.upsert_chapter(
        course_id=course_a.id,
        user_id=student_a.id,
        chapter_index=1,
        title="Chương 1: Pipeline CPU",
        source_document_id=doc_a.id,
        short_description="Mô tả gốc của AI.",
        detailed_summary="## Pipeline\n- Nội dung AI ban đầu.",
    )
    await fake_summary_repo.upsert_summary(
        course_id=course_a.id,
        user_id=student_a.id,
        overview="Tổng quan gốc của AI.",
        chapters=[
            {
                "chapter_index": 1,
                "title": "Chương 1: Pipeline CPU",
                "description": "Mô tả gốc của AI.",
                "key_topics": [],
            }
        ],
        key_concepts=[],
        source_document_ids=[doc_a.id],
    )

    headers_a = make_auth_headers(student_a.id)
    headers_b = make_auth_headers(student_b.id)

    # 1. Edit chapter summary by UUID
    edited_ch_md = "## Pipeline 5 giai đoạn (Đã hiệu đính)\n\nHazard dữ liệu được xử lý nhờ cơ chế Forwarding và Stall."
    res_patch_uuid = await client.patch(
        f"/api/v1/courses/{course_a.id}/chapters/{ch1.id}/summary",
        json={"content": edited_ch_md},
        headers=headers_a,
    )
    assert res_patch_uuid.status_code == 200
    ch_payload = res_patch_uuid.json()["data"]
    assert ch_payload["detailed_summary"] == edited_ch_md
    assert ch_payload["content"] == edited_ch_md
    assert ch_payload["is_edited"] is True
    assert "Forwarding" in ch_payload["short_description"]

    # Course summary chapters preview description was synced too
    cs_after_ch = await fake_summary_repo.get_by_course_id(course_a.id, student_a.id)
    assert cs_after_ch is not None
    assert "Forwarding" in cs_after_ch.chapters[0]["description"]

    # 2. Edit chapter summary by integer chapter_index
    edited_ch_md_v2 = "## Pipeline nâng cao\n\nBranch Prediction giúp giảm thiểu Control Hazard trong kiến trúc siêu vô hướng."
    res_patch_idx = await client.patch(
        f"/api/v1/courses/{course_a.id}/chapters/1/summary",
        json={"content": edited_ch_md_v2},
        headers=headers_a,
    )
    assert res_patch_idx.status_code == 200
    assert res_patch_idx.json()["data"]["detailed_summary"] == edited_ch_md_v2
    assert res_patch_idx.json()["data"]["is_edited"] is True

    # 3. Edit course-level summary overview inline
    edited_course_ov = "### Tổng quan môn Kiến trúc máy tính (Bản học viên chỉnh sửa)\n\nTrọng tâm ôn thi: Pipeline, Cache Coherence và Bộ nhớ ảo."
    res_patch_course = await client.patch(
        f"/api/v1/courses/{course_a.id}/summary",
        json={"content": edited_course_ov},
        headers=headers_a,
    )
    assert res_patch_course.status_code == 200
    ov_data = res_patch_course.json()["data"]
    assert ov_data["overview"] == edited_course_ov
    assert ov_data["is_edited"] is True

    # 4. Validation & Authorization checks (422 empty, 401 unauth, 404 cross-tenant)
    res_empty = await client.patch(
        f"/api/v1/courses/{course_a.id}/chapters/{ch1.id}/summary",
        json={"content": "   "},
        headers=headers_a,
    )
    assert res_empty.status_code == 422

    res_unauth = await client.patch(
        f"/api/v1/courses/{course_a.id}/chapters/{ch1.id}/summary",
        json={"content": "Hợp lệ"},
    )
    assert res_unauth.status_code == 401

    res_cross_ch = await client.patch(
        f"/api/v1/courses/{course_a.id}/chapters/{ch1.id}/summary",
        json={"content": "User B ghi đè"},
        headers=headers_b,
    )
    assert res_cross_ch.status_code == 404

    res_cross_ov = await client.patch(
        f"/api/v1/courses/{course_a.id}/summary",
        json={"content": "User B ghi đè tổng quan"},
        headers=headers_b,
    )
    assert res_cross_ov.status_code == 404

    # 5. Re-running post-ingestion chapter splitting preserves student's inline edits!
    mock_gemini = MagicMock()
    mock_gemini.model = "gemini-2.5-flash"
    mock_gemini.agenerate_structured = AsyncMock(
        return_value=GeneratedChapterContent(
            title="Chương 1: Tên mới từ AI",
            short_description="Mô tả AI tự sinh lại.",
            detailed_summary="## Bản AI sinh lại không được phép ghi đè",
            key_topics=["CPU"],
            key_concepts=[],
        )
    )
    chapter_svc = ChapterService(
        course_repo=fake_course_repo,
        chapter_repo=fake_chapter_repo,  # type: ignore[arg-type]
        chunk_repo=fake_chunk_repo,
        summary_repo=fake_summary_repo,
        gemini_adapter=mock_gemini,
        sanitizer=get_prompt_sanitizer(),
    )
    await chapter_svc.process_document_post_ingestion(doc_a)

    reloaded_ch1 = await fake_chapter_repo.get_by_course_and_id(course_a.id, ch1.id, student_a.id)
    assert reloaded_ch1 is not None
    assert reloaded_ch1.detailed_summary == edited_ch_md_v2
    assert reloaded_ch1.is_edited is True

    reloaded_cs = await fake_summary_repo.get_by_course_id(course_a.id, student_a.id)
    assert reloaded_cs is not None
    assert reloaded_cs.overview == edited_course_ov
    assert reloaded_cs.is_edited is True
