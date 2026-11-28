"""Task 6.1 Tests: 2-Mode Question Generation, Centralized 3-Tab Bank, Auto-Enrichment & Deduplication."""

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

from app.api.v1.question_banks import router as question_banks_router
from app.core.security import create_access_token
from app.main import app
from app.providers.embedding_adapter import get_embedding_adapter
from app.providers.gemini_adapter import get_gemini_adapter
from app.providers.usage_logger import AIUsageLogger, get_ai_usage_logger
from app.repositories.chapter_repo import ChapterRepository, CourseChapter, get_chapter_repo
from app.repositories.chunk_repo import DocumentChunk, DocumentChunkRepository, get_chunk_repo
from app.repositories.course_repo import Course, CourseRepository, get_course_repo
from app.repositories.document_repo import Document, DocumentRepository, get_document_repo
from app.repositories.question_repo import Question, QuestionBank, QuestionRepository, get_question_repo
from app.repositories.user_repo import Role, User, UserProfile, UserRepository, get_user_repo
from app.services.question_generation_service import (
    GeneratedQuestionItem,
    GeneratedQuestionSet,
    QuestionGenerationService,
)
from app.services.quota_service import AIQuotaService, get_quota_service
from app.services.sanitizer import PromptSanitizer, get_prompt_sanitizer

if not any(getattr(route, "path", "").startswith("/api/v1/question-banks") for route in app.routes):
    app.include_router(question_banks_router)


# ---------------------------------------------------------------------------
# Self-contained In-Memory Test Doubles
# ---------------------------------------------------------------------------


class _RedisStub:
    def __init__(self) -> None:
        self.store: dict[str, str] = {}
        self.ttl_map: dict[str, int] = {}

    async def get(self, name: str) -> str | None:
        return self.store.get(name)

    async def delete(self, *names: str) -> int:
        return sum(1 for n in names if self.store.pop(n, None) is not None)

    async def eval(self, script: str, numkeys: int, *keys_and_args: Any) -> int:
        if numkeys == 2 and "INCR" in script:
            g_key, f_key = str(keys_and_args[0]), str(keys_and_args[1])
            g_lim, f_lim, ttl = int(keys_and_args[2]), int(keys_and_args[3]), int(keys_and_args[4])
            if int(self.store.get(f_key, 0)) >= f_lim:
                return -2
            if int(self.store.get(g_key, 0)) >= g_lim:
                return -1
            self.store[g_key] = str(int(self.store.get(g_key, 0)) + 1)
            new_f = int(self.store.get(f_key, 0)) + 1
            self.store[f_key] = str(new_f)
            self.ttl_map.setdefault(g_key, ttl)
            self.ttl_map.setdefault(f_key, ttl)
            return new_f
        if numkeys == 2 and "DECR" in script:
            g_key, f_key = str(keys_and_args[0]), str(keys_and_args[1])
            if int(self.store.get(g_key, 0)) > 0:
                self.store[g_key] = str(int(self.store[g_key]) - 1)
            if int(self.store.get(f_key, 0)) > 0:
                new_f = int(self.store[f_key]) - 1
                self.store[f_key] = str(new_f)
                return new_f
            return 0
        return 0


class _UserRepo(UserRepository):
    def __init__(self) -> None:
        self.users: dict[uuid.UUID, User] = {}

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        return self.users.get(user_id)

    def add_user(self, email: str, plan_code: str = "free") -> User:
        now = datetime.now(UTC)
        uid = uuid.uuid4()
        u = User(
            id=uid,
            email=email,
            password_hash="hash",
            is_active=True,
            is_email_verified=True,
            current_plan_code=plan_code,
            created_at=now,
            updated_at=now,
        )
        u.roles = [Role(id=uuid.uuid4(), name="student", description="Student", created_at=now, updated_at=now)]
        u.profile = UserProfile(id=uuid.uuid4(), user_id=uid, full_name="Student", created_at=now, updated_at=now)
        self.users[uid] = u
        return u


class _CourseRepo(CourseRepository):
    def __init__(self) -> None:
        self.courses: dict[uuid.UUID, Course] = {}

    async def get_by_id(self, course_id: uuid.UUID, user_id: uuid.UUID) -> Course | None:
        c = self.courses.get(course_id)
        return c if c and c.user_id == user_id else None

    async def get_by_id_and_user(self, course_id: uuid.UUID, user_id: uuid.UUID) -> Course | None:
        return await self.get_by_id(course_id=course_id, user_id=user_id)

    async def increment_question_generation_count(
        self, course_id: uuid.UUID, user_id: uuid.UUID
    ) -> int:
        c = await self.get_by_id(course_id, user_id)
        if not c:
            return 0
        c.question_generation_count += 1
        return c.question_generation_count

    def add_course(
        self,
        user_id: uuid.UUID,
        name: str,
        has_syllabus: bool = False,
        syllabus_clos: list[Any] | None = None,
    ) -> Course:
        now = datetime.now(UTC)
        c = Course(
            id=uuid.uuid4(),
            user_id=user_id,
            name=name,
            status="active",
            question_generation_count=0,
            has_syllabus=has_syllabus,
            syllabus_clos=syllabus_clos or [],
            reference_mode="syllabus" if has_syllabus else "content_driven",
            created_at=now,
            updated_at=now,
        )
        self.courses[c.id] = c
        return c


class _DocumentRepo(DocumentRepository):
    def __init__(self) -> None:
        self.docs: dict[uuid.UUID, Document] = {}

    async def get_by_id_and_user(self, document_id: uuid.UUID, user_id: uuid.UUID) -> Document | None:
        d = self.docs.get(document_id)
        return d if d and d.user_id == user_id else None

    async def list_documents(  # type: ignore[override]
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID | None = None,
        status: str | None = None,
        limit: int = 50,
        **kwargs: Any,
    ) -> tuple[list[Document], int]:
        items = [
            d
            for d in self.docs.values()
            if d.user_id == user_id
            and (course_id is None or d.course_id == course_id)
            and (status is None or d.status == status)
        ]
        return items[:limit], len(items)

    def add_doc(self, user_id: uuid.UUID, course_id: uuid.UUID, title: str, status: str = "embedded") -> Document:
        now = datetime.now(UTC)
        d = Document(
            id=uuid.uuid4(),
            user_id=user_id,
            course_id=course_id,
            title=title,
            original_file_name=f"{title}.pdf",
            storage_object_key=f"docs/{title}.pdf",
            file_type="application/pdf",
            file_size_bytes=512,
            status=status,
            total_chunks=1,
            chunks_processed=1,
            document_role="lecture",
            notebook_sync_status="PENDING",
            created_at=now,
            updated_at=now,
        )
        self.docs[d.id] = d
        return d


class _ChapterRepo(ChapterRepository):
    def __init__(self) -> None:
        self.chapters: dict[uuid.UUID, CourseChapter] = {}

    async def list_by_course(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        source_document_ids: list[uuid.UUID] | None = None,
    ) -> list[CourseChapter]:
        if source_document_ids is not None and not source_document_ids:
            return []
        res = [
            ch
            for ch in self.chapters.values()
            if ch.course_id == course_id
            and ch.user_id == user_id
            and (source_document_ids is None or ch.source_document_id in source_document_ids)
        ]
        res.sort(key=lambda ch: ch.chapter_index)
        return res

    async def get_by_course_and_id(
        self, course_id: uuid.UUID, chapter_id: uuid.UUID, user_id: uuid.UUID
    ) -> CourseChapter | None:
        ch = self.chapters.get(chapter_id)
        return ch if ch and ch.course_id == course_id and ch.user_id == user_id else None

    async def get_by_course_and_index(
        self, course_id: uuid.UUID, chapter_index: int, user_id: uuid.UUID
    ) -> CourseChapter | None:
        for ch in self.chapters.values():
            if ch.course_id == course_id and ch.user_id == user_id and ch.chapter_index == chapter_index:
                return ch
        return None

    def add_chapter(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        chapter_index: int,
        title: str,
        source_document_id: uuid.UUID | None = None,
        key_topics: list[str] | None = None,
        key_concepts: list[str] | None = None,
    ) -> CourseChapter:
        now = datetime.now(UTC)
        ch = CourseChapter(
            id=uuid.uuid4(),
            course_id=course_id,
            user_id=user_id,
            source_document_id=source_document_id,
            chapter_index=chapter_index,
            title=title,
            short_description=title,
            detailed_summary=title,
            key_topics=key_topics or [],
            key_concepts=key_concepts or [],
            source_mode="lecture_1to1",
            status="ready",
            created_at=now,
            updated_at=now,
        )
        self.chapters[ch.id] = ch
        return ch


class _ChunkRepo(DocumentChunkRepository):
    def __init__(self) -> None:
        self.chunks: list[DocumentChunk] = []

    async def get_text_chunks_by_document(self, document_id: uuid.UUID) -> list[DocumentChunk]:
        return [c for c in self.chunks if c.document_id == document_id]

    async def get_chunks_by_document(self, document_id: uuid.UUID) -> list[DocumentChunk]:
        return [c for c in self.chunks if c.document_id == document_id]

    async def get_text_chunks_by_chapter(
        self, user_id: uuid.UUID, chapter_id: uuid.UUID
    ) -> list[DocumentChunk]:
        return [c for c in self.chunks if c.chapter_id == chapter_id]

    def add_chunk(
        self, document_id: uuid.UUID, content: str, chapter_id: uuid.UUID | None = None, chunk_index: int = 0
    ) -> DocumentChunk:
        now = datetime.now(UTC)
        c = DocumentChunk(
            id=uuid.uuid4(),
            document_id=document_id,
            chapter_id=chapter_id,
            chunk_index=chunk_index,
            content=content,
            page_number=1,
            token_count=len(content.split()),
            embedding=[0.0] * 768,
            created_at=now,
            updated_at=now,
        )
        self.chunks.append(c)
        return c


class _QuestionRepo(QuestionRepository):
    def __init__(self) -> None:
        self.banks: dict[uuid.UUID, QuestionBank] = {}
        self.questions: dict[uuid.UUID, Question] = {}

    async def create_bank(
        self,
        user_id: uuid.UUID,
        name: str,
        description: str | None = None,
        course_id: uuid.UUID | None = None,
        document_id: uuid.UUID | None = None,
        bank_type: str = "document",
        preset_type: str | None = None,
        chapter_index: int | None = None,
        chapter_name: str | None = None,
    ) -> QuestionBank:
        now = datetime.now(UTC)
        b = QuestionBank(
            id=uuid.uuid4(),
            user_id=user_id,
            course_id=course_id,
            document_id=document_id,
            name=name,
            description=description,
            bank_type=bank_type,
            preset_type=preset_type,
            chapter_index=chapter_index,
            chapter_name=chapter_name,
            created_at=now,
            updated_at=now,
        )
        b.questions = []
        self.banks[b.id] = b
        return b

    async def get_bank(self, user_id: uuid.UUID, bank_id: uuid.UUID) -> QuestionBank | None:
        b = self.banks.get(bank_id)
        if not b or b.user_id != user_id:
            return None
        b.questions = [q for q in self.questions.values() if q.question_bank_id == bank_id]
        return b

    async def add_questions(
        self,
        bank_id: uuid.UUID,
        questions_data: list[dict[str, Any]],
        course_id: uuid.UUID | None = None,
    ) -> list[Question]:
        now = datetime.now(UTC)
        bank = self.banks.get(bank_id)
        resolved_course = course_id or (bank.course_id if bank else None)
        created: list[Question] = []
        for item in questions_data:
            q = Question(
                id=uuid.uuid4(),
                question_bank_id=bank_id,
                course_id=item.get("course_id") or resolved_course,
                chapter_id=item.get("chapter_id"),
                question_type=item["question_type"],
                content=item["content"],
                options=item.get("options"),
                correct_answer=item.get("correct_answer"),
                explanation=item.get("explanation"),
                difficulty=item.get("difficulty", "medium"),
                taxonomy_level=item.get("taxonomy_level", "comprehension"),
                chapter_index=item.get("chapter_index"),
                chapter_name=item.get("chapter_name"),
                question_embedding=item.get("question_embedding"),
                created_at=now,
                updated_at=now,
            )
            self.questions[q.id] = q
            created.append(q)
            if bank is not None:
                bank.questions.append(q)
        return created

    async def list_course_question_bank(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        question_type: str | None = None,
        chapter_id: uuid.UUID | None = None,
        difficulty: str | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> tuple[list[Question], int, dict[str, int]]:
        owned_banks = {b.id for b in self.banks.values() if b.user_id == user_id}
        pool = [
            q
            for q in self.questions.values()
            if q.question_bank_id in owned_banks
            and q.course_id == course_id
            and (chapter_id is None or q.chapter_id == chapter_id)
            and (difficulty is None or q.difficulty == difficulty)
        ]
        counts = {"multiple_choice": 0, "short_answer": 0, "essay": 0}
        for q in pool:
            if q.question_type in counts:
                counts[q.question_type] += 1
        filtered = [q for q in pool if question_type is None or q.question_type == question_type]
        return filtered[skip : skip + limit], len(filtered), counts

    async def get_random_questions_for_course(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        question_type: str | None = None,
        chapter_id: uuid.UUID | None = None,
        chapter_ids: list[uuid.UUID] | None = None,
        difficulty: str | None = None,
        limit: int = 10,
    ) -> list[Question]:
        if limit <= 0 or (chapter_ids is not None and len(chapter_ids) == 0):
            return []
        owned_banks = {b.id for b in self.banks.values() if b.user_id == user_id}
        res = [
            q
            for q in self.questions.values()
            if q.question_bank_id in owned_banks
            and q.course_id == course_id
            and (question_type is None or q.question_type == question_type)
            and (chapter_id is None or q.chapter_id == chapter_id)
            and (chapter_ids is None or q.chapter_id in chapter_ids)
            and (difficulty is None or q.difficulty == difficulty)
        ]
        return res[:limit]

    async def find_similar_question(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        question_type: str,
        query_embedding: list[float],
        min_similarity: float = 0.90,
    ) -> Question | None:
        owned_banks = {b.id for b in self.banks.values() if b.user_id == user_id}
        for q in self.questions.values():
            if (
                q.question_bank_id in owned_banks
                and q.course_id == course_id
                and q.question_type == question_type
                and q.question_embedding is not None
                and QuestionGenerationService._cosine_similarity(
                    query_embedding, list(q.question_embedding)
                )
                >= min_similarity
            ):
                return q
        return None


class _UsageLogger(AIUsageLogger):
    def __init__(self) -> None:
        super().__init__(repository=None)

    async def log_ai_call(self, **kwargs: Any) -> Any:  # type: ignore[override]
        return None


def _auth(uid: uuid.UUID) -> dict[str, str]:
    token = create_access_token(subject=str(uid), expires_delta=timedelta(minutes=30))
    return {"Authorization": f"Bearer {token}"}


@pytest_asyncio.fixture
async def env() -> AsyncGenerator[dict[str, Any], None]:
    user_repo = _UserRepo()
    course_repo = _CourseRepo()
    doc_repo = _DocumentRepo()
    chapter_repo = _ChapterRepo()
    chunk_repo = _ChunkRepo()
    question_repo = _QuestionRepo()
    quota_svc = AIQuotaService(redis_client=_RedisStub())
    gemini = MagicMock()
    gemini.model = "gemini-3.8-flash"
    gemini.agenerate_structured = AsyncMock()
    emb = MagicMock()
    emb.aembed_batch = AsyncMock(
        side_effect=lambda texts: [[1.0 if j == i else 0.0 for j in range(768)] for i in range(len(texts))]
    )

    app.dependency_overrides[get_user_repo] = lambda: user_repo
    app.dependency_overrides[get_course_repo] = lambda: course_repo
    app.dependency_overrides[get_document_repo] = lambda: doc_repo
    app.dependency_overrides[get_chapter_repo] = lambda: chapter_repo
    app.dependency_overrides[get_chunk_repo] = lambda: chunk_repo
    app.dependency_overrides[get_question_repo] = lambda: question_repo
    app.dependency_overrides[get_ai_usage_logger] = lambda: _UsageLogger()
    app.dependency_overrides[get_quota_service] = lambda: quota_svc
    app.dependency_overrides[get_gemini_adapter] = lambda: gemini
    app.dependency_overrides[get_embedding_adapter] = lambda: emb
    app.dependency_overrides[get_prompt_sanitizer] = lambda: PromptSanitizer()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield {
            "client": client,
            "user_repo": user_repo,
            "course_repo": course_repo,
            "doc_repo": doc_repo,
            "chapter_repo": chapter_repo,
            "chunk_repo": chunk_repo,
            "question_repo": question_repo,
            "gemini": gemini,
            "emb": emb,
        }
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# Mode 1 Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_mode1_course_prefixed_route_content_driven_and_default_all_embedded_docs(
    env: dict[str, Any],
) -> None:
    """Mode 1 via POST /courses/{course_id}/question-banks/generate-custom defaults to all embedded docs & injects chapter concepts when has_syllabus=False."""
    user = env["user_repo"].add_user("m1@example.com")
    course = env["course_repo"].add_course(user.id, name="Kỹ thuật phần mềm", has_syllabus=False)
    doc_emb = env["doc_repo"].add_doc(user.id, course.id, "Lecture 1", status="embedded")
    doc_pend = env["doc_repo"].add_doc(user.id, course.id, "Pending Doc", status="pending")
    ch1 = env["chapter_repo"].add_chapter(
        course.id,
        user.id,
        1,
        "Agile & Scrum",
        source_document_id=doc_emb.id,
        key_topics=["Sprint Planning", "Retrospective"],
        key_concepts=["Velocity"],
    )
    env["chunk_repo"].add_chunk(doc_emb.id, "Scrum quy trình phát triển lặp.", ch1.id, 0)
    env["chunk_repo"].add_chunk(doc_pend.id, "SHOULD_NOT_APPEAR", None, 0)

    env["gemini"].agenerate_structured = AsyncMock(
        return_value=GeneratedQuestionSet(
            bank_name="Custom SE",
            questions=[
                GeneratedQuestionItem(
                    question_type="multiple_choice",
                    content="Ai chịu trách nhiệm Product Backlog?",
                    options=["Product Owner", "Scrum Master", "Dev", "QA"],
                    correct_answer="Product Owner",
                    difficulty="medium",
                ),
                GeneratedQuestionItem(
                    question_type="short_answer",
                    content="Velocity là gì?",
                    correct_answer="Tổng story points hoàn thành mỗi Sprint.",
                    difficulty="medium",
                ),
                GeneratedQuestionItem(
                    question_type="essay",
                    content="Phân tích quy trình Sprint Retrospective.",
                    correct_answer="Đánh giá điều làm tốt, chưa tốt và hành động cải tiến.",
                    difficulty="medium",
                ),
            ],
        )
    )

    res = await env["client"].post(
        f"/api/v1/courses/{course.id}/question-banks/generate-custom",
        json={
            "num_multiple_choice": 1,
            "num_short_answer": 1,
            "num_essay": 1,
            "difficulty": "medium",
        },
        headers=_auth(user.id),
    )
    assert res.status_code == 201
    questions = res.json()["data"]["questions"]
    assert len(questions) == 3
    assert {q["question_type"] for q in questions} == {"multiple_choice", "short_answer", "essay"}

    prompt_sent = env["gemini"].agenerate_structured.call_args.kwargs
    assert "Sprint Planning" in prompt_sent["system_instruction"]
    assert "Velocity" in prompt_sent["system_instruction"]
    assert "SHOULD_NOT_APPEAR" not in prompt_sent["prompt"]


@pytest.mark.asyncio
async def test_mode1_validation_rejects_zero_total_questions(env: dict[str, Any]) -> None:
    """Mode 1 rejects total < 1 with HTTP 422."""
    user = env["user_repo"].add_user("m1_val@example.com")
    course = env["course_repo"].add_course(user.id, name="Test")
    res = await env["client"].post(
        f"/api/v1/courses/{course.id}/question-banks/generate-custom",
        json={"num_multiple_choice": 0, "num_short_answer": 0, "num_essay": 0},
        headers=_auth(user.id),
    )
    assert res.status_code == 422


# ---------------------------------------------------------------------------
# Mode 2 Tests (chapter_review, midterm, final + post-validation)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_mode2_chapter_review_and_final_presets(env: dict[str, Any]) -> None:
    """Verify chapter_review scopes strictly to chapter_id chunks, while final includes all chapters."""
    user = env["user_repo"].add_user("m2@example.com")
    course = env["course_repo"].add_course(user.id, name="Cấu trúc dữ liệu")
    doc = env["doc_repo"].add_doc(user.id, course.id, "DSA")
    ch1 = env["chapter_repo"].add_chapter(course.id, user.id, 1, "Danh sách liên kết", doc.id)
    ch2 = env["chapter_repo"].add_chapter(course.id, user.id, 2, "Cây nhị phân", doc.id)
    env["chunk_repo"].add_chunk(doc.id, "CHAPTER_1_LINKED_LIST", ch1.id, 0)
    env["chunk_repo"].add_chunk(doc.id, "CHAPTER_2_BINARY_TREE", ch2.id, 1)

    env["gemini"].agenerate_structured = AsyncMock(
        return_value=GeneratedQuestionSet(
            bank_name="Ôn tập chương",
            questions=[
                GeneratedQuestionItem(
                    question_type="multiple_choice",
                    content=f"Câu hỏi chương 1 số {i}",
                    options=["A", "B", "C", "D"],
                    correct_answer="A",
                    taxonomy_level="application",
                )
                for i in range(10)
            ]
            + [
                GeneratedQuestionItem(
                    question_type="short_answer",
                    content=f"Câu ngắn chương 1 số {i}",
                    correct_answer="Ngắn gọn",
                )
                for i in range(2)
            ],
        )
    )

    # 1. chapter_review targeted to ch1 -> only CHAPTER_1_LINKED_LIST in prompt
    res_ch = await env["client"].post(
        f"/api/v1/courses/{course.id}/question-banks/generate",
        json={"preset": "chapter_review", "chapter_id": str(ch1.id)},
        headers=_auth(user.id),
    )
    assert res_ch.status_code == 201
    ch_prompt = env["gemini"].agenerate_structured.call_args.kwargs["prompt"]
    assert "CHAPTER_1_LINKED_LIST" in ch_prompt
    assert "CHAPTER_2_BINARY_TREE" not in ch_prompt
    assert all(q["chapter_id"] == str(ch1.id) for q in res_ch.json()["data"]["questions"])

    # 2. final -> ignores chapter_id and includes BOTH chapters
    env["gemini"].agenerate_structured.reset_mock()
    res_final = await env["client"].post(
        f"/api/v1/courses/{course.id}/question-banks/generate",
        json={"preset": "final", "chapter_id": str(ch1.id)},
        headers=_auth(user.id),
    )
    assert res_final.status_code == 201
    final_prompt = env["gemini"].agenerate_structured.call_args.kwargs["prompt"]
    assert "CHAPTER_1_LINKED_LIST" in final_prompt
    assert "CHAPTER_2_BINARY_TREE" in final_prompt
    assert res_final.json()["data"]["chapter_index"] is None


# ---------------------------------------------------------------------------
# Centralized 3-Tab Course Question Bank & Tenant Isolation
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_centralized_course_question_bank_filters_counts_and_isolation(
    env: dict[str, Any],
) -> None:
    """Verify GET /api/v1/courses/{course_id}/question-bank filters, counts_by_type, BE-06, and 404 tenant isolation."""
    alice = env["user_repo"].add_user("alice_qb@example.com")
    bob = env["user_repo"].add_user("bob_qb@example.com")
    course = env["course_repo"].add_course(alice.id, name="Xác suất thống kê")
    ch1 = env["chapter_repo"].add_chapter(course.id, alice.id, 1, "Biến ngẫu nhiên")
    ch2 = env["chapter_repo"].add_chapter(course.id, alice.id, 2, "Phân phối chuẩn")

    bank = await env["question_repo"].create_bank(
        user_id=alice.id, name="Ngân hàng XSTK", course_id=course.id
    )
    await env["question_repo"].add_questions(
        bank.id,
        [
            {
                "course_id": course.id,
                "chapter_id": ch1.id,
                "question_type": "multiple_choice",
                "content": "Kỳ vọng của biến ngẫu nhiên rời rạc?",
                "options": ["Sum(x*p)", "Max(x)", "Min(x)", "Var(x)"],
                "correct_answer": "Sum(x*p)",
                "explanation": "Định nghĩa kỳ vọng.",
                "difficulty": "easy",
            },
            {
                "course_id": course.id,
                "chapter_id": ch2.id,
                "question_type": "short_answer",
                "content": "Phương sai phân phối chuẩn tắc N(0,1)?",
                "correct_answer": "1",
                "difficulty": "medium",
            },
            {
                "course_id": course.id,
                "chapter_id": ch2.id,
                "question_type": "essay",
                "content": "Chứng minh định lý giới hạn trung tâm.",
                "correct_answer": "Dựa vào hàm đặc trưng.",
                "difficulty": "hard",
            },
        ],
    )

    # 1. All items
    res_all = await env["client"].get(
        f"/api/v1/courses/{course.id}/question-bank",
        headers=_auth(alice.id),
    )
    assert res_all.status_code == 200
    payload = res_all.json()["data"]
    assert payload["counts_by_type"] == {"multiple_choice": 1, "short_answer": 1, "essay": 1}
    assert len(payload["items"]) == 3
    for item in payload["items"]:
        assert "correct_answer" not in item
        assert "explanation" not in item

    # 2. Composite filter: chapter_id=ch2 & question_type=essay
    res_filt = await env["client"].get(
        f"/api/v1/courses/{course.id}/question-bank?chapter_id={ch2.id}&question_type=essay&difficulty=hard",
        headers=_auth(alice.id),
    )
    assert res_filt.status_code == 200
    filt_data = res_filt.json()["data"]
    assert len(filt_data["items"]) == 1
    assert filt_data["items"][0]["question_type"] == "essay"
    assert filt_data["counts_by_type"] == {"multiple_choice": 0, "short_answer": 0, "essay": 1}

    # 3. Tenant isolation: Bob gets 404 on Alice's course question bank
    res_bob = await env["client"].get(
        f"/api/v1/courses/{course.id}/question-bank",
        headers=_auth(bob.id),
    )
    assert res_bob.status_code == 404


@pytest.mark.asyncio
async def test_custom_chapter_review_preset_categorizes_under_chapter_exercises(
    env: dict[str, Any],
) -> None:
    """POST /api/v1/question-banks/generate-custom with preset_type='chapter_review'
    creates a chapter-classified bank ('bank_type=chapter', 'preset_type=chapter_review', 'name=Chương X').
    """
    alice = env["user_repo"].add_user("alice_chquiz@example.com")
    bob = env["user_repo"].add_user("bob_chquiz@example.com")
    course = env["course_repo"].add_course(alice.id, name="Trí tuệ nhân tạo")
    doc = env["doc_repo"].add_doc(alice.id, course.id, "AI_Chap1.pdf", status="embedded")
    ch1 = env["chapter_repo"].add_chapter(
        course.id, alice.id, 1, "Tổng quan AI", source_document_id=doc.id
    )
    env["chunk_repo"].add_chunk(
        doc.id,
        "Trí tuệ nhân tạo gồm tác tử thông minh, tìm kiếm không gian trạng thái và học máy.",
        chapter_id=ch1.id,
    )
    env["gemini"].agenerate_structured = AsyncMock(
        return_value=GeneratedQuestionSet(
            bank_name="AI generated title that should be overridden",
            questions=[
                GeneratedQuestionItem(
                    question_type="multiple_choice",
                    content="Tác tử thông minh (Intelligent Agent) nhận thông tin từ đâu?",
                    options=["Cảm biến (Sensors)", "Bộ truyền động", "Trình biên dịch", "Ổ cứng"],
                    correct_answer="Cảm biến (Sensors)",
                    difficulty="medium",
                ),
                GeneratedQuestionItem(
                    question_type="multiple_choice",
                    content="Thuật toán BFS thuộc nhóm tìm kiếm nào?",
                    options=["Tìm kiếm không có thông tin", "Heuristic", "Học tăng cường", "Học sâu"],
                    correct_answer="Tìm kiếm không có thông tin",
                    difficulty="medium",
                ),
                GeneratedQuestionItem(
                    question_type="short_answer",
                    content="Nêu 2 thành phần cơ bản của bài toán tìm kiếm không gian trạng thái.",
                    correct_answer="Trạng thái khởi đầu và trạng thái đích.",
                    difficulty="medium",
                ),
            ],
        )
    )

    res = await env["client"].post(
        "/api/v1/question-banks/generate-custom",
        headers=_auth(alice.id),
        json={
            "course_id": str(course.id),
            "chapter_ids": [str(ch1.id)],
            "num_multiple_choice": 2,
            "num_short_answer": 1,
            "num_essay": 0,
            "difficulty": "medium",
            "preset_type": "chapter_review",
        },
    )
    assert res.status_code == 201, res.text
    bank = res.json()["data"]
    assert bank["bank_type"] == "chapter"
    assert bank["preset_type"] == "chapter_review"
    assert bank["chapter_index"] == 1
    assert bank["name"] == "Chương 1"
    assert len(bank["questions"]) == 3

    # Tenant isolation: Bob cannot generate a chapter quiz on Alice's course
    res_bob = await env["client"].post(
        "/api/v1/question-banks/generate-custom",
        headers=_auth(bob.id),
        json={
            "course_id": str(course.id),
            "chapter_ids": [str(ch1.id)],
            "num_multiple_choice": 2,
            "num_short_answer": 0,
            "num_essay": 0,
            "difficulty": "easy",
            "preset_type": "chapter_review",
        },
    )
    assert res_bob.status_code == 404
