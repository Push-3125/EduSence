"""Phase 3 tests for Tasks 3.2, 3.3, and 3.4:
- Task 3.2: User rate limiting (`feature="question_gen"`) dual-key Lua script, refund, and `/subscriptions/quota`.
- Task 3.3: Auto-enrichment, vector similarity deduplication, and centralized 3-tab question bank (`GET
/question-banks/course/{course_id}`).
- Task 3.4: `short_answer` support, Mode 1 (Custom 4-step), Mode 2 (Preset matrix + post-validation), and Question
Bank Fallback.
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

from app.api.v1.question_banks import router as question_banks_router
from app.api.v1.subscriptions import router as subscriptions_router
from app.core.security import create_access_token
from app.main import app
from app.providers.gemini_adapter import (
    GeminiRateLimitError,
)
from app.providers.usage_logger import AIUsageLogger
from app.repositories.chapter_repo import ChapterRepository, CourseChapter, get_chapter_repo
from app.repositories.chunk_repo import DocumentChunk, DocumentChunkRepository, get_chunk_repo
from app.repositories.course_repo import Course, CourseRepository, get_course_repo
from app.repositories.document_repo import Document, DocumentRepository, get_document_repo
from app.repositories.question_repo import Question, QuestionBank, QuestionRepository, get_question_repo
from app.repositories.user_repo import Role, User, UserProfile, UserRepository, get_user_repo
from app.services.question_generation_service import (
    FALLBACK_MESSAGE,
    GeneratedQuestionItem,
    GeneratedQuestionSet,
    QuestionGenerationService,
)
from app.services.quota_service import (
    AIQuotaService,
    QuotaExceededError,
    get_quota_service,
)
from app.services.sanitizer import PromptSanitizer, get_prompt_sanitizer
from app.services.token_budget_service import (
    TokenBudgetDecision,
    TokenBudgetService,
    get_token_budget_service,
)

for r in (question_banks_router, subscriptions_router):
    if not any(getattr(route, "path", "").startswith(r.prefix) for route in app.routes):
        app.include_router(r)


# ---------------------------------------------------------------------------
# In-Memory Test Doubles
# ---------------------------------------------------------------------------


class DualKeyMockRedis:
    """In-memory Redis double supporting 1-key and 2-key RESERVE/REFUND Lua scripts."""

    def __init__(self) -> None:
        self.store: dict[str, str] = {}
        self.ttl_map: dict[str, int] = {}

    async def get(self, name: str) -> str | None:
        return self.store.get(name)

    async def delete(self, *names: str) -> int:
        cnt = 0
        for name in names:
            if name in self.store:
                del self.store[name]
                self.ttl_map.pop(name, None)
                cnt += 1
        return cnt

    async def eval(self, script: str, numkeys: int, *keys_and_args: Any) -> int:
        if numkeys == 2 and "INCR" in script:
            g_key = str(keys_and_args[0])
            f_key = str(keys_and_args[1])
            g_limit = int(keys_and_args[2])
            f_limit = int(keys_and_args[3])
            ttl = int(keys_and_args[4])

            f_cur = self.store.get(f_key)
            if f_cur is not None and int(f_cur) >= f_limit:
                return -2
            g_cur = self.store.get(g_key)
            if g_cur is not None and int(g_cur) >= g_limit:
                return -1

            new_g = (int(g_cur) if g_cur is not None else 0) + 1
            new_f = (int(f_cur) if f_cur is not None else 0) + 1
            self.store[g_key] = str(new_g)
            self.store[f_key] = str(new_f)
            self.ttl_map.setdefault(g_key, ttl)
            self.ttl_map.setdefault(f_key, ttl)
            return new_f

        if numkeys == 2 and "DECR" in script:
            g_key = str(keys_and_args[0])
            f_key = str(keys_and_args[1])
            g_cur = self.store.get(g_key)
            if g_cur is not None and int(g_cur) > 0:
                self.store[g_key] = str(int(g_cur) - 1)
            f_cur = self.store.get(f_key)
            if f_cur is not None and int(f_cur) > 0:
                new_f = int(f_cur) - 1
                self.store[f_key] = str(new_f)
                return new_f
            return 0

        key = str(keys_and_args[0])
        if "INCR" in script:
            limit = int(keys_and_args[1])
            ttl = int(keys_and_args[2])
            cur = self.store.get(key)
            if cur is not None and int(cur) >= limit:
                return -1
            new_val = (int(cur) if cur is not None else 0) + 1
            self.store[key] = str(new_val)
            self.ttl_map.setdefault(key, ttl)
            return new_val

        if "DECR" in script:
            cur = self.store.get(key)
            if cur is None or int(cur) <= 0:
                return 0
            new_val = int(cur) - 1
            self.store[key] = str(new_val)
            return new_val
        return 0


class InMemoryUserRepo(UserRepository):
    def __init__(self) -> None:
        self.users: dict[uuid.UUID, User] = {}

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        return self.users.get(user_id)

    async def create_user(  # type: ignore[override]
        self, email: str, plan_code: str = "free"
    ) -> User:
        uid = uuid.uuid4()
        now = datetime.now(UTC)
        user = User(
            id=uid,
            email=email,
            password_hash="hash",
            is_active=True,
            is_email_verified=True,
            current_plan_code=plan_code,
            created_at=now,
            updated_at=now,
        )
        user.roles = [
            Role(id=uuid.uuid4(), name="student", description="Student", created_at=now, updated_at=now)
        ]
        user.profile = UserProfile(id=uuid.uuid4(), user_id=uid, full_name="Student", created_at=now, updated_at=now)
        self.users[uid] = user
        return user


class InMemoryCourseRepo(CourseRepository):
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
        name: str = "Lập trình Hướng đối tượng",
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


class InMemoryDocumentRepo(DocumentRepository):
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

    def add_doc(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID | None,
        title: str,
        status: str = "embedded",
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
            file_size_bytes=1024,
            status=status,
            total_chunks=2,
            chunks_processed=2,
            document_role="lecture",
            notebook_sync_status="PENDING",
            created_at=now,
            updated_at=now,
        )
        self.docs[d.id] = d
        return d


class InMemoryChapterRepo(ChapterRepository):
    def __init__(self) -> None:
        self.chapters: dict[uuid.UUID, CourseChapter] = {}

    async def list_by_course(
        self,
        course_id: uuid.UUID,
        user_id: uuid.UUID,
        source_document_ids: list[uuid.UUID] | None = None,
    ) -> list[CourseChapter]:
        if source_document_ids is not None and len(source_document_ids) == 0:
            return []
        items = [
            ch
            for ch in self.chapters.values()
            if ch.course_id == course_id
            and ch.user_id == user_id
            and (source_document_ids is None or ch.source_document_id in source_document_ids)
        ]
        items.sort(key=lambda ch: ch.chapter_index)
        return items

    async def get_by_course_and_id(
        self,
        course_id: uuid.UUID,
        chapter_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> CourseChapter | None:
        ch = self.chapters.get(chapter_id)
        if ch and ch.course_id == course_id and ch.user_id == user_id:
            return ch
        return None

    async def get_by_course_and_index(
        self,
        course_id: uuid.UUID,
        chapter_index: int,
        user_id: uuid.UUID,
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
            short_description=f"Tóm tắt {title}",
            detailed_summary=f"Chi tiết {title}",
            key_topics=key_topics or [f"Topic {chapter_index}"],
            key_concepts=key_concepts or [f"Concept {chapter_index}"],
            source_mode="lecture_1to1",
            status="ready",
            created_at=now,
            updated_at=now,
        )
        self.chapters[ch.id] = ch
        return ch


class InMemoryChunkRepo(DocumentChunkRepository):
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
        self,
        document_id: uuid.UUID,
        content: str,
        chapter_id: uuid.UUID | None = None,
        chunk_index: int = 0,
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
            embedding=[0.1] * 768,
            created_at=now,
            updated_at=now,
        )
        self.chunks.append(c)
        return c


class InMemoryQuestionRepo(QuestionRepository):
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
        bank = QuestionBank(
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
        bank.questions = []
        self.banks[bank.id] = bank
        return bank

    async def get_bank(self, user_id: uuid.UUID, bank_id: uuid.UUID) -> QuestionBank | None:
        bank = self.banks.get(bank_id)
        if not bank or bank.user_id != user_id:
            return None
        bank.questions = [q for q in self.questions.values() if q.question_bank_id == bank_id]
        return bank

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
        owned_bank_ids = {b.id for b in self.banks.values() if b.user_id == user_id}
        pool = [
            q
            for q in self.questions.values()
            if q.question_bank_id in owned_bank_ids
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
        owned_bank_ids = {b.id for b in self.banks.values() if b.user_id == user_id}
        results = [
            q
            for q in self.questions.values()
            if q.question_bank_id in owned_bank_ids
            and q.course_id == course_id
            and (question_type is None or q.question_type == question_type)
            and (chapter_id is None or q.chapter_id == chapter_id)
            and (chapter_ids is None or q.chapter_id in chapter_ids)
            and (difficulty is None or q.difficulty == difficulty)
        ]
        return results[:limit]

    async def find_similar_question(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID,
        question_type: str,
        query_embedding: list[float],
        min_similarity: float = 0.90,
    ) -> Question | None:
        owned_bank_ids = {b.id for b in self.banks.values() if b.user_id == user_id}
        for q in self.questions.values():
            if (
                q.question_bank_id in owned_bank_ids
                and q.course_id == course_id
                and q.question_type == question_type
                and q.question_embedding is not None
            ):
                sim = QuestionGenerationService._cosine_similarity(
                    query_embedding, list(q.question_embedding)
                )
                if sim >= min_similarity:
                    return q
        return None


class FakeUsageLogger(AIUsageLogger):
    def __init__(self) -> None:
        super().__init__(repository=None)
        self.calls: list[dict[str, Any]] = []

    async def log_ai_call(self, **kwargs: Any) -> Any:  # type: ignore[override]
        self.calls.append(kwargs)
        return None


def make_auth_header(user_id: uuid.UUID) -> dict[str, str]:
    token = create_access_token(subject=str(user_id), expires_delta=timedelta(minutes=30))
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------------------
# Task 3.2 Tests: Question-Gen Feature Quota & Subscriptions Quota Endpoint
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_question_gen_feature_quota_dual_key_and_refund() -> None:
    """Verify atomic dual-key Lua reservation, feature cap error, and dual-key refund."""
    redis = DualKeyMockRedis()
    svc = AIQuotaService(
        redis_client=redis,
        free_limit=10,
        pro_limit=150,
        free_question_gen_limit=2,
        pro_question_gen_limit=50,
    )
    uid = uuid.uuid4()
    g_key = svc.get_quota_key(uid)
    f_key = svc.get_quota_key(uid, feature="question_gen")
    assert f_key.startswith(f"quota:ai:question_gen:{uid}:")

    # 1. Success reserve increments BOTH keys
    async with svc.reserve(user_id=uid, plan_code="free", feature="question_gen") as st:
        assert st.feature == "question_gen"
        assert st.limit == 2
        assert st.used == 1
        assert st.remaining == 1
    assert redis.store[g_key] == "1"
    assert redis.store[f_key] == "1"

    # 2. Failure inside block refunds BOTH keys
    with pytest.raises(RuntimeError):
        async with svc.reserve(user_id=uid, plan_code="free", feature="question_gen"):
            assert redis.store[g_key] == "2"
            assert redis.store[f_key] == "2"
            raise RuntimeError("Simulated Gemini failure")
    assert redis.store[g_key] == "1"
    assert redis.store[f_key] == "1"

    # 3. Second success reaches cap (2/2)
    async with svc.reserve(user_id=uid, plan_code="free", feature="question_gen"):
        pass
    assert redis.store[g_key] == "2"
    assert redis.store[f_key] == "2"

    # 4. Third attempt exceeds question_gen cap -> raises QuotaExceededError(feature="question_gen")
    with pytest.raises(QuotaExceededError) as exc_info:
        async with svc.reserve(user_id=uid, plan_code="free", feature="question_gen"):
            pass
    assert exc_info.value.feature == "question_gen"
    # Global counter must remain 2 (not incremented when feature cap fails)
    assert redis.store[g_key] == "2"
    assert redis.store[f_key] == "2"


@pytest.mark.asyncio
async def test_subscriptions_quota_endpoint_returns_global_and_question_gen() -> None:
    """Verify GET /api/v1/subscriptions/quota returns global and question_gen quotas."""
    user_repo = InMemoryUserRepo()
    free_user = await user_repo.create_user("free_q@example.com", plan_code="free")
    pro_user = await user_repo.create_user("pro_q@example.com", plan_code="pro")

    redis = DualKeyMockRedis()
    quota_svc = AIQuotaService(redis_client=redis)
    async with quota_svc.reserve(user_id=free_user.id, plan_code="free", feature="question_gen"):
        pass

    app.dependency_overrides[get_user_repo] = lambda: user_repo
    app.dependency_overrides[get_quota_service] = lambda: quota_svc
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            res_free = await client.get(
                "/api/v1/subscriptions/quota",
                headers=make_auth_header(free_user.id),
            )
            assert res_free.status_code == 200
            data_free = res_free.json()["data"]
            assert data_free["limit"] == 50
            assert data_free["used"] == 1
            assert data_free["question_gen"]["feature"] == "question_gen"
            assert data_free["question_gen"]["limit"] == 5
            assert data_free["question_gen"]["used"] == 1
            assert data_free["question_gen"]["remaining"] == 4

            res_pro = await client.get(
                "/api/v1/subscriptions/quota",
                headers=make_auth_header(pro_user.id),
            )
            assert res_pro.status_code == 200
            data_pro = res_pro.json()["data"]
            assert data_pro["limit"] == 300
            assert data_pro["question_gen"]["limit"] == 50
    finally:
        app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# Task 3.3 & 3.4 API + Service Integration Tests
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture
async def phase3_env() -> AsyncGenerator[dict[str, Any], None]:
    user_repo = InMemoryUserRepo()
    course_repo = InMemoryCourseRepo()
    doc_repo = InMemoryDocumentRepo()
    chapter_repo = InMemoryChapterRepo()
    chunk_repo = InMemoryChunkRepo()
    question_repo = InMemoryQuestionRepo()
    usage_logger = FakeUsageLogger()
    redis = DualKeyMockRedis()
    quota_svc = AIQuotaService(redis_client=redis, free_question_gen_limit=5)
    sanitizer = PromptSanitizer()

    gemini = MagicMock()
    gemini.model = "gemini-3.8-flash"
    gemini.agenerate_structured = AsyncMock()

    emb = MagicMock()
    emb.aembed_batch = AsyncMock(
        side_effect=lambda texts: [[float(i + 1) / 100.0] * 768 for i in range(len(texts))]
    )

    token_budget_svc = MagicMock(spec=TokenBudgetService)
    token_budget_svc.check_and_reserve_daily_tokens = AsyncMock(
        return_value=TokenBudgetDecision(
            allowed=True,
            used_tokens=0,
            daily_budget=15000,
            route_to_ollama=False,
            fallback_reason="none",
        )
    )
    token_budget_svc.record_daily_tokens = AsyncMock(return_value=0)
    token_budget_svc.reconcile_actual_tokens = AsyncMock(return_value=0)

    app.dependency_overrides[get_user_repo] = lambda: user_repo
    app.dependency_overrides[get_course_repo] = lambda: course_repo
    app.dependency_overrides[get_document_repo] = lambda: doc_repo
    app.dependency_overrides[get_chapter_repo] = lambda: chapter_repo
    app.dependency_overrides[get_chunk_repo] = lambda: chunk_repo
    app.dependency_overrides[get_question_repo] = lambda: question_repo
    from app.clients.ai_client import get_embedding_client, get_llm_client
    from app.services.usage_service import get_usage_logger

    app.dependency_overrides[get_usage_logger] = lambda: usage_logger
    app.dependency_overrides[get_quota_service] = lambda: quota_svc
    app.dependency_overrides[get_token_budget_service] = lambda: token_budget_svc
    app.dependency_overrides[get_llm_client] = lambda: gemini
    app.dependency_overrides[get_embedding_client] = lambda: emb
    app.dependency_overrides[get_prompt_sanitizer] = lambda: sanitizer

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield {
            "client": client,
            "user_repo": user_repo,
            "course_repo": course_repo,
            "doc_repo": doc_repo,
            "chapter_repo": chapter_repo,
            "chunk_repo": chunk_repo,
            "question_repo": question_repo,
            "quota_svc": quota_svc,
            "redis": redis,
            "gemini": gemini,
            "emb": emb,
        }

    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_mode1_custom_4step_syllabus_injection_and_3tab_bank(
    phase3_env: dict[str, Any],
) -> None:
    """Verify Mode 1 generates exact 5 MC + 2 SA + 1 Essay, injects syllabus CLOs, and populates 3-tab endpoint without
    quota.
    """
    client: AsyncClient = phase3_env["client"]
    user = await phase3_env["user_repo"].create_user("mode1@example.com")
    course = phase3_env["course_repo"].add_course(
        user.id,
        name="Cơ sở dữ liệu",
        has_syllabus=True,
        syllabus_clos=[{"code": "CLO1", "description": "Thiết kế lược đồ ER và chuẩn hóa 3NF"}],
    )
    doc1 = phase3_env["doc_repo"].add_doc(user.id, course.id, "Slide Chuong 1")
    doc2 = phase3_env["doc_repo"].add_doc(user.id, course.id, "Slide Chuong 2")
    ch1 = phase3_env["chapter_repo"].add_chapter(course.id, user.id, 1, "Mô hình ER", doc1.id)
    ch2 = phase3_env["chapter_repo"].add_chapter(course.id, user.id, 2, "Chuẩn hóa", doc2.id)
    phase3_env["chunk_repo"].add_chunk(doc1.id, "Thực thể, thuộc tính và mối kết hợp ER.", ch1.id, 0)
    phase3_env["chunk_repo"].add_chunk(doc2.id, "Dạng chuẩn 1NF, 2NF, 3NF và BCNF.", ch2.id, 0)

    # Distinct embeddings per item so deduplication keeps all 8
    phase3_env["emb"].aembed_batch = AsyncMock(
        side_effect=lambda texts: [
            [1.0 if j == i else 0.0 for j in range(768)] for i in range(len(texts))
        ]
    )

    gen_items = [
        GeneratedQuestionItem(
            question_type="multiple_choice",
            content=f"Câu trắc nghiệm số {i}",
            options=["Đáp án A", "Đáp án B", "Đáp án C", "Đáp án D"],
            correct_answer="Đáp án A",
            explanation="Giải thích chi tiết",
            difficulty="hard",
            taxonomy_level="application",
            chapter_index=1 if i < 3 else 2,
        )
        for i in range(5)
    ] + [
        GeneratedQuestionItem(
            question_type="short_answer",
            content=f"Câu hỏi ngắn số {i}",
            options=None,
            correct_answer="Trả lời ngắn gọn",
            difficulty="hard",
            taxonomy_level="comprehension",
            chapter_index=1,
        )
        for i in range(2)
    ] + [
        GeneratedQuestionItem(
            question_type="essay",
            content="Câu tự luận phân tích chuẩn hóa 3NF",
            options=None,
            correct_answer="Phân tích phụ thuộc hàm và tách bảng đạt 3NF.",
            difficulty="hard",
            taxonomy_level="advanced_application",
            chapter_index=2,
        )
    ]
    phase3_env["gemini"].agenerate_structured = AsyncMock(
        return_value=GeneratedQuestionSet(bank_name="Đề tùy chỉnh CSDL", questions=gen_items)
    )

    auth = make_auth_header(user.id)
    res = await client.post(
        "/api/v1/question-banks/generate-custom",
        json={
            "course_id": str(course.id),
            "document_ids": [str(doc1.id), str(doc2.id)],
            "chapter_ids": [str(ch1.id), str(ch2.id)],
            "num_multiple_choice": 5,
            "num_short_answer": 2,
            "num_essay": 1,
            "difficulty": "hard",
        },
        headers=auth,
    )
    assert res.status_code == 201
    body = res.json()
    assert body["is_fallback"] is False
    assert len(body["data"]["questions"]) == 8

    # Verify Syllabus CLO was injected into Gemini system instruction
    call_kwargs = phase3_env["gemini"].agenerate_structured.call_args.kwargs
    assert "CLO1" in call_kwargs["system_instruction"]

    # Verify BE-06: no correct_answer / explanation exposed
    for q in body["data"]["questions"]:
        assert "correct_answer" not in q
        assert "explanation" not in q
        assert q["course_id"] == str(course.id)
        assert q["chapter_id"] in (str(ch1.id), str(ch2.id))

    # Check centralized 3-tab question bank (0 AI tokens: should NOT touch quota)
    quota_before = dict(phase3_env["redis"].store)
    tab_res = await client.get(
        f"/api/v1/question-banks/course/{course.id}?question_type=short_answer",
        headers=auth,
    )
    assert tab_res.status_code == 200
    tab_data = tab_res.json()["data"]
    assert tab_data["counts_by_type"] == {"multiple_choice": 5, "short_answer": 2, "essay": 1}
    assert len(tab_data["items"]) == 2
    assert all(item["question_type"] == "short_answer" for item in tab_data["items"])
    assert phase3_env["redis"].store == quota_before


@pytest.mark.asyncio
async def test_vector_dedup_prevents_duplicate_course_questions(phase3_env: dict[str, Any]) -> None:
    """Verify vector similarity deduplication removes near-duplicate questions via find_similar_question."""
    client: AsyncClient = phase3_env["client"]
    user = await phase3_env["user_repo"].create_user("dedup@example.com")
    course = phase3_env["course_repo"].add_course(user.id, name="Mạng máy tính")
    doc = phase3_env["doc_repo"].add_doc(user.id, course.id, "TCP IP")
    ch = phase3_env["chapter_repo"].add_chapter(course.id, user.id, 1, "Tầng vận chuyển", doc.id)
    phase3_env["chunk_repo"].add_chunk(doc.id, "TCP cung cấp truyền tin cậy.", ch.id, 0)

    # Pre-seed an existing question with orthogonal vector e_0
    e0 = [1.0] + [0.0] * 767
    e1 = [0.0, 1.0] + [0.0] * 766
    existing_bank = await phase3_env["question_repo"].create_bank(
        user_id=user.id, name="Existing", course_id=course.id
    )
    await phase3_env["question_repo"].add_questions(
        existing_bank.id,
        [
            {
                "course_id": course.id,
                "chapter_id": ch.id,
                "question_type": "multiple_choice",
                "content": "TCP là giao thức hướng kết nối?",
                "options": ["Đúng", "Sai"],
                "correct_answer": "Đúng",
                "difficulty": "medium",
                "question_embedding": e0,
            }
        ],
    )

    # First generated question has e0 (duplicate of DB!), second has e1 (unique)
    phase3_env["emb"].aembed_batch = AsyncMock(return_value=[e0, e1])
    phase3_env["gemini"].agenerate_structured = AsyncMock(
        return_value=GeneratedQuestionSet(
            bank_name="Mạng máy tính",
            questions=[
                GeneratedQuestionItem(
                    question_type="multiple_choice",
                    content="Giao thức TCP có phải hướng kết nối không?",
                    options=["Có", "Không"],
                    correct_answer="Có",
                    difficulty="medium",
                ),
                GeneratedQuestionItem(
                    question_type="multiple_choice",
                    content="UDP khác TCP ở điểm nào?",
                    options=["Không kết nối", "Chậm hơn", "Đảm bảo thứ tự", "Có Bắt tay 3 bước"],
                    correct_answer="Không kết nối",
                    difficulty="medium",
                ),
            ],
        )
    )

    res = await client.post(
        "/api/v1/question-banks/generate?async_mode=false",
        json={
            "course_id": str(course.id),
            "num_multiple_choice": 2,
            "difficulty": "medium",
        },
        headers=make_auth_header(user.id),
    )
    assert res.status_code == 201
    # Unique question saved + duplicate replaced/supplemented or filtered; no duplicate content added
    contents = [q["content"] for q in res.json()["data"]["questions"]]
    assert "UDP khác TCP ở điểm nào?" in contents
    assert "Giao thức TCP có phải hướng kết nối không?" not in contents


@pytest.mark.asyncio
async def test_mode2_midterm_ignores_chapter_and_supplements_deficit(
    phase3_env: dict[str, Any],
) -> None:
    """Verify Mode 2 midterm ignores chapter param, uses first half of chapters, and supplements deficit from DB."""
    client: AsyncClient = phase3_env["client"]
    user = await phase3_env["user_repo"].create_user("mode2@example.com")
    course = phase3_env["course_repo"].add_course(user.id, name="Hệ điều hành")
    doc = phase3_env["doc_repo"].add_doc(user.id, course.id, "OS Textbook")

    chapters = [
        phase3_env["chapter_repo"].add_chapter(course.id, user.id, i, f"Chương {i}", doc.id)
        for i in range(1, 5)
    ]
    for idx, ch in enumerate(chapters, start=1):
        phase3_env["chunk_repo"].add_chunk(doc.id, f"NOI_DUNG_CHUONG_{idx}", ch.id, idx)

    # Pre-seed 1 essay question in DB to supplement AI deficit (midterm needs 1 essay)
    seed_bank = await phase3_env["question_repo"].create_bank(
        user_id=user.id, name="Seed", course_id=course.id
    )
    await phase3_env["question_repo"].add_questions(
        seed_bank.id,
        [
            {
                "course_id": course.id,
                "chapter_id": chapters[0].id,
                "question_type": "essay",
                "content": "Phân tích hiện tượng Deadlock và 4 điều kiện Coffman.",
                "options": None,
                "correct_answer": "4 điều kiện: Mutual Exclusion, Hold and Wait, No Preemption, Circular Wait.",
                "difficulty": "hard",
            }
        ],
    )

    phase3_env["emb"].aembed_batch = AsyncMock(
        side_effect=lambda texts: [
            [1.0 if j == i else 0.0 for j in range(768)] for i in range(len(texts))
        ]
    )

    # AI returns only 2 MCQs and 0 essays (under-produced)
    phase3_env["gemini"].agenerate_structured = AsyncMock(
        return_value=GeneratedQuestionSet(
            bank_name="Giữa kỳ OS",
            questions=[
                GeneratedQuestionItem(
                    question_type="multiple_choice",
                    content="Tiến trình khác luồng ở điểm nào?",
                    options=["Không gian địa chỉ riêng", "Chia sẻ heap", "Nhẹ hơn", "Không có PCB"],
                    correct_answer="Không gian địa chỉ riêng",
                ),
                GeneratedQuestionItem(
                    question_type="multiple_choice",
                    content="Thuật toán lập lịch nào gây Starvation?",
                    options=["SJF", "Round Robin", "FCFS", "FIFO"],
                    correct_answer="SJF",
                ),
            ],
        )
    )

    res = await client.post(
        f"/api/v1/courses/{course.id}/question-banks/generate",
        json={"preset": "midterm", "chapter_index": 4, "chapter_name": "Should be ignored"},
        headers=make_auth_header(user.id),
    )
    assert res.status_code == 201
    data = res.json()["data"]
    assert data["chapter_index"] is None
    assert data["chapter_name"] is None
    # Verify midterm only sent first half chapters (1 and 2) to Gemini, NOT chapter 3/4
    prompt_sent = phase3_env["gemini"].agenerate_structured.call_args.kwargs["prompt"]
    assert "NOI_DUNG_CHUONG_1" in prompt_sent
    assert "NOI_DUNG_CHUONG_2" in prompt_sent
    assert "NOI_DUNG_CHUONG_3" not in prompt_sent
    assert "NOI_DUNG_CHUONG_4" not in prompt_sent

    # Post-validation supplemented the 1 missing essay from DB!
    types = [q["question_type"] for q in data["questions"]]
    assert "essay" in types


@pytest.mark.asyncio
async def test_question_bank_fallback_on_429_and_quota_exhaustion(
    phase3_env: dict[str, Any],
) -> None:
    """Verify Question Bank Fallback returns HTTP 201 + is_fallback=True and refunds Redis quota on Gemini 429."""
    client: AsyncClient = phase3_env["client"]
    user = await phase3_env["user_repo"].create_user("fallback@example.com")
    course = phase3_env["course_repo"].add_course(user.id, name="Trí tuệ nhân tạo")
    doc = phase3_env["doc_repo"].add_doc(user.id, course.id, "AI Notes")
    ch = phase3_env["chapter_repo"].add_chapter(course.id, user.id, 1, "Tìm kiếm Heuristic", doc.id)
    phase3_env["chunk_repo"].add_chunk(doc.id, "Thuật toán A* sử dụng hàm f(n)=g(n)+h(n).", ch.id, 0)

    # Seed matching questions in DB for fallback
    seed_bank = await phase3_env["question_repo"].create_bank(
        user_id=user.id, name="Course Pool", course_id=course.id
    )
    await phase3_env["question_repo"].add_questions(
        seed_bank.id,
        [
            {
                "course_id": course.id,
                "chapter_id": ch.id,
                "question_type": "multiple_choice",
                "content": "Điều kiện để A* tìm được đường đi tối ưu là gì?",
                "options": ["h(n) admissible", "h(n) = 0", "g(n) = 0", "Không có"],
                "correct_answer": "h(n) admissible",
                "difficulty": "medium",
            },
            {
                "course_id": course.id,
                "chapter_id": ch.id,
                "question_type": "short_answer",
                "content": "Nêu công thức hàm đánh giá của A*.",
                "options": None,
                "correct_answer": "f(n) = g(n) + h(n)",
                "difficulty": "medium",
            },
        ],
    )

    phase3_env["gemini"].agenerate_structured = AsyncMock(
        side_effect=GeminiRateLimitError("429 Resource Exhausted")
    )

    auth = make_auth_header(user.id)
    g_key = phase3_env["quota_svc"].get_quota_key(user.id)
    f_key = phase3_env["quota_svc"].get_quota_key(user.id, feature="question_gen")

    res = await client.post(
        "/api/v1/question-banks/generate-custom",
        json={
            "course_id": str(course.id),
            "chapter_ids": [str(ch.id)],
            "num_multiple_choice": 1,
            "num_short_answer": 1,
            "difficulty": "medium",
        },
        headers=auth,
    )
    assert res.status_code == 201
    body = res.json()
    assert body["is_fallback"] is True
    assert body["fallback_message"] == FALLBACK_MESSAGE
    assert body["data"]["is_fallback"] is True
    assert body["data"]["fallback_message"] == FALLBACK_MESSAGE
    assert len(body["data"]["questions"]) == 2
    for q in body["data"]["questions"]:
        assert "correct_answer" not in q
        assert "explanation" not in q

    # Quota MUST have been refunded back to 0!
    assert phase3_env["redis"].store.get(g_key, "0") == "0"
    assert phase3_env["redis"].store.get(f_key, "0") == "0"

    # Now exhaust question_gen quota completely (5/5) and verify fallback triggers without hitting Gemini
    phase3_env["redis"].store[f_key] = "5"
    phase3_env["gemini"].agenerate_structured.reset_mock()
    res_q = await client.post(
        "/api/v1/question-banks/generate-custom",
        json={
            "course_id": str(course.id),
            "chapter_ids": [str(ch.id)],
            "num_multiple_choice": 1,
            "difficulty": "medium",
        },
        headers=auth,
    )
    assert res_q.status_code == 201
    assert res_q.json()["is_fallback"] is True
    phase3_env["gemini"].agenerate_structured.assert_not_called()


@pytest.mark.asyncio
async def test_question_bank_fallback_empty_db_raises_clear_domain_error(
    phase3_env: dict[str, Any],
) -> None:
    """When Gemini fails AND DB has 0 matching questions, raise QuestionBankFallbackEmptyError -> HTTP 503."""
    client: AsyncClient = phase3_env["client"]
    user = await phase3_env["user_repo"].create_user("empty_fb@example.com")
    course = phase3_env["course_repo"].add_course(user.id, name="Giải tích")
    doc = phase3_env["doc_repo"].add_doc(user.id, course.id, "Giải tích 1")
    phase3_env["chunk_repo"].add_chunk(doc.id, "Giới hạn và đạo hàm.", None, 0)
    phase3_env["gemini"].agenerate_structured = AsyncMock(
        side_effect=GeminiRateLimitError("429 upstream")
    )

    res = await client.post(
        "/api/v1/question-banks/generate-custom",
        json={
            "course_id": str(course.id),
            "num_multiple_choice": 3,
            "difficulty": "hard",
        },
        headers=make_auth_header(user.id),
    )
    assert res.status_code == 503
    assert "ngân hàng câu hỏi" in res.json()["error"]["message"].lower()


@pytest.mark.asyncio
async def test_short_answer_in_document_gen_and_manual_add(
    phase3_env: dict[str, Any],
) -> None:
    """Verify short_answer works in generate_questions_from_document and manual add_question."""
    client: AsyncClient = phase3_env["client"]
    user = await phase3_env["user_repo"].create_user("sa@example.com")
    doc = phase3_env["doc_repo"].add_doc(user.id, None, "Vật lý đại cương")
    phase3_env["chunk_repo"].add_chunk(doc.id, "Định luật Newton thứ hai F = m*a.", None, 0)

    phase3_env["gemini"].agenerate_structured = AsyncMock(
        return_value=GeneratedQuestionSet(
            bank_name="Câu hỏi ngắn Vật lý",
            questions=[
                GeneratedQuestionItem(
                    question_type="short_answer",
                    content="Phát biểu công thức định luật II Newton.",
                    options=None,
                    correct_answer="F = m * a",
                )
            ],
        )
    )
    auth = make_auth_header(user.id)
    res_gen = await client.post(
        "/api/v1/question-banks/generate?async_mode=false",
        json={
            "document_id": str(doc.id),
            "num_questions": 1,
            "question_type": "short_answer",
            "difficulty": "easy",
        },
        headers=auth,
    )
    assert res_gen.status_code == 201
    bank_id = res_gen.json()["data"]["id"]
    assert res_gen.json()["data"]["questions"][0]["question_type"] == "short_answer"
    assert res_gen.json()["data"]["questions"][0]["options"] is None

    res_add = await client.post(
        f"/api/v1/question-banks/{bank_id}/questions",
        json={
            "question_type": "short_answer",
            "content": "Đơn vị của lực trong hệ SI là gì?",
            "correct_answer": "Newton (N)",
            "difficulty": "easy",
        },
        headers=auth,
    )
    assert res_add.status_code == 201
    assert res_add.json()["data"]["question_type"] == "short_answer"
