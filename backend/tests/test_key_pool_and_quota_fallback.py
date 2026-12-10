"""Task 6.1 Tests: Gemini Key Pool Rotation, Stateless Model Fallback, Feature Quota & Question Bank Fallback."""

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
from google.genai import types
from httpx import ASGITransport, AsyncClient

from app.api.v1.question_banks import router as question_banks_router
from app.core.security import create_access_token
from app.main import app
from app.providers.gemini_adapter import (
    GeminiAdapter,
    GeminiRateLimitError,
    GeminiServiceUnavailableError,
)
from app.providers.key_pool import GeminiKeyPoolManager, compute_key_id
from app.providers.usage_logger import AIUsageLogger
from app.repositories.chapter_repo import ChapterRepository, CourseChapter, get_chapter_repo
from app.repositories.chunk_repo import DocumentChunk, DocumentChunkRepository, get_chunk_repo
from app.repositories.course_repo import Course, CourseRepository, get_course_repo
from app.repositories.document_repo import Document, DocumentRepository, get_document_repo
from app.repositories.question_repo import Question, QuestionBank, QuestionRepository, get_question_repo
from app.repositories.user_repo import Role, User, UserProfile, UserRepository, get_user_repo
from app.services.question_generation_service import FALLBACK_MESSAGE
from app.services.quota_service import AIQuotaService, QuotaExceededError, get_quota_service
from app.services.sanitizer import PromptSanitizer, get_prompt_sanitizer

if not any(getattr(route, "path", "").startswith("/api/v1/question-banks") for route in app.routes):
    app.include_router(question_banks_router)


# ---------------------------------------------------------------------------
# In-Memory Key Pool & Redis Stubs
# ---------------------------------------------------------------------------


class _SyncAsyncRedisDouble:
    """In-memory Redis double supporting both sync key-pool methods and async quota Lua scripts."""

    def __init__(self) -> None:
        self.store: dict[str, Any] = {}
        self.ttl_map: dict[str, int] = {}

    # Sync methods (used by GeminiKeyPoolManager sync path)
    def incr(self, name: str) -> int:
        val = int(self.store.get(name, 0)) + 1
        self.store[name] = val
        return val

    def mget(self, names: list[str]) -> list[Any]:
        return [self.store.get(n) for n in names]

    def get(self, name: str) -> Any:
        return self.store.get(name)

    def set(self, name: str, value: Any, ex: int | None = None) -> bool:
        self.store[name] = value
        if ex is not None:
            self.ttl_map[name] = ex
        return True


class _AsyncQuotaRedis:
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


def _make_genai_response(text: str) -> types.GenerateContentResponse:
    parts = [types.Part.from_text(text=text)]
    candidate = types.Candidate(
        content=types.Content(parts=parts),
        finish_reason=types.FinishReason.STOP,
    )
    usage = types.GenerateContentResponseUsageMetadata(
        prompt_token_count=5,
        candidates_token_count=5,
        total_token_count=10,
    )
    return types.GenerateContentResponse(candidates=[candidate], usage_metadata=usage)


# ---------------------------------------------------------------------------
# Task 3.1 Tests: Key Pool Rotation & Stateless Model Fallback
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_key_pool_429_rotates_to_second_key_and_never_stores_raw_key_in_redis() -> None:
    """When Key 1 returns 429, GeminiKeyPoolManager cools down key_id in Redis and rotates to Key 2."""
    key1 = "AIzaSyTestKeyOneSecretValue1111"
    key2 = "AIzaSyTestKeyTwoSecretValue2222"
    redis_double = _SyncAsyncRedisDouble()
    pool = GeminiKeyPoolManager(
        api_keys=[key1, key2],
        sync_redis_client=redis_double,
        redis_client=redis_double,
        cooldown_seconds=60,
    )

    # Ensure repr and Redis contain NO raw API keys
    assert key1 not in repr(pool)
    assert key2 not in repr(pool)
    key1_id = compute_key_id(key1)
    key2_id = compute_key_id(key2)
    assert len(key1_id) == 8

    attempts: list[tuple[str, str]] = []

    def _client_factory(api_key: str) -> Any:
        client = MagicMock()

        def _generate_content(*, model: str, contents: Any, config: Any = None) -> Any:
            attempts.append((compute_key_id(api_key), model))
            if api_key == key1:
                raise GeminiRateLimitError("429 RESOURCE_EXHAUSTED on key 1")
            return _make_genai_response("Success from Key 2")

        client.aio.models.generate_content = AsyncMock(side_effect=_generate_content)
        return client

    adapter = GeminiAdapter(
        model="gemini-3.8-flash",
        fallback_models=["gemini-2.5-flash", "gemini-2.5-flash-lite"],
        key_pool=pool,
        client_factory=_client_factory,
        max_retries=0,
        initial_retry_delay=0.0,
    )

    resp = await adapter.agenerate_text("Test prompt")
    assert resp.text == "Success from Key 2"
    assert attempts == [(key1_id, "gemini-3.8-flash"), (key2_id, "gemini-3.8-flash")]
    assert pool.is_in_cooldown(key1_id) is True
    assert pool.is_in_cooldown(key2_id) is False
    # Verify Redis store never holds raw keys
    serialized_redis = str(redis_double.store)
    assert key1 not in serialized_redis
    assert key2 not in serialized_redis


@pytest.mark.asyncio
async def test_stateless_model_fallback_chain_does_not_mutate_adapter_model() -> None:
    """When primary model hits 429 on all keys, adapter falls back to gemini-2.5-flash without mutating adapter.model.
    """
    key1 = "AIzaSyFallbackKey1SecretValue"
    key2 = "AIzaSyFallbackKey2SecretValue"
    redis_double = _SyncAsyncRedisDouble()
    pool = GeminiKeyPoolManager(
        api_keys=[key1, key2],
        sync_redis_client=redis_double,
        redis_client=redis_double,
    )

    tried_models: list[str] = []

    def _client_factory(api_key: str) -> Any:
        client = MagicMock()

        def _generate_content(*, model: str, contents: Any, config: Any = None) -> Any:
            tried_models.append(model)
            if model == "gemini-3.8-flash":
                raise GeminiRateLimitError("429 on primary model")
            return _make_genai_response(f"Success on {model}")

        client.aio.models.generate_content = AsyncMock(side_effect=_generate_content)
        return client

    adapter = GeminiAdapter(
        model="gemini-3.8-flash",
        fallback_models=["gemini-2.5-flash", "gemini-2.5-flash-lite"],
        key_pool=pool,
        client_factory=_client_factory,
        max_retries=0,
        initial_retry_delay=0.0,
    )

    resp = await adapter.agenerate_text("Fallback test")
    assert resp.text == "Success on gemini-2.5-flash"
    assert resp.model == "gemini-2.5-flash"
    assert "gemini-3.8-flash" in tried_models
    assert "gemini-2.5-flash" in tried_models
    # Crucial invariant: singleton adapter.model MUST NOT be mutated!
    assert adapter.model == "gemini-3.8-flash"


# ---------------------------------------------------------------------------
# Task 3.2 & 3.4 Question Bank Fallback + Unlimited Reads Tests
# ---------------------------------------------------------------------------


class _UserRepo(UserRepository):
    def __init__(self) -> None:
        self.users: dict[uuid.UUID, User] = {}

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        return self.users.get(user_id)

    def add_user(self, email: str) -> User:
        now = datetime.now(UTC)
        uid = uuid.uuid4()
        u = User(
            id=uid,
            email=email,
            password_hash="hash",
            is_active=True,
            is_email_verified=True,
            current_plan_code="free",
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

    def add_course(self, user_id: uuid.UUID, name: str = "AI Fundamentals") -> Course:
        now = datetime.now(UTC)
        c = Course(
            id=uuid.uuid4(),
            user_id=user_id,
            name=name,
            status="active",
            question_generation_count=0,
            has_syllabus=False,
            syllabus_clos=[],
            reference_mode="content_driven",
            created_at=now,
            updated_at=now,
        )
        self.courses[c.id] = c
        return c


class _DocumentRepo(DocumentRepository):
    def __init__(self) -> None:
        self.docs: dict[uuid.UUID, Document] = {}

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

    def add_doc(self, user_id: uuid.UUID, course_id: uuid.UUID, title: str) -> Document:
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
            status="embedded",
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
        return []


class _ChunkRepo(DocumentChunkRepository):
    def __init__(self) -> None:
        self.chunks: list[DocumentChunk] = []

    async def get_text_chunks_by_document(self, document_id: uuid.UUID) -> list[DocumentChunk]:
        return [c for c in self.chunks if c.document_id == document_id]

    async def get_chunks_by_document(self, document_id: uuid.UUID) -> list[DocumentChunk]:
        return [c for c in self.chunks if c.document_id == document_id]

    def add_chunk(self, document_id: uuid.UUID, content: str) -> None:
        now = datetime.now(UTC)
        self.chunks.append(
            DocumentChunk(
                id=uuid.uuid4(),
                document_id=document_id,
                chapter_id=None,
                chunk_index=0,
                content=content,
                page_number=1,
                token_count=len(content.split()),
                embedding=[0.0] * 768,
                created_at=now,
                updated_at=now,
            )
        )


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

    async def list_banks(
        self,
        user_id: uuid.UUID,
        skip: int = 0,
        limit: int = 50,
        course_id: uuid.UUID | None = None,
    ) -> tuple[list[QuestionBank], int]:
        res = [b for b in self.banks.values() if b.user_id == user_id]
        return res[skip : skip + limit], len(res)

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
            if q.question_bank_id in owned_banks and q.course_id == course_id
        ]
        counts = {"multiple_choice": 0, "short_answer": 0, "essay": 0}
        for q in pool:
            if q.question_type in counts:
                counts[q.question_type] += 1
        return pool[skip : skip + limit], len(pool), counts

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
        owned_banks = {b.id for b in self.banks.values() if b.user_id == user_id}
        res = [
            q
            for q in self.questions.values()
            if q.question_bank_id in owned_banks
            and q.course_id == course_id
            and (question_type is None or q.question_type == question_type)
            and (difficulty is None or q.difficulty == difficulty)
        ]
        return res[:limit]


class _UsageLogger(AIUsageLogger):
    def __init__(self) -> None:
        super().__init__(repository=None)

    async def log_ai_call(self, **kwargs: Any) -> Any:  # type: ignore[override]
        return None


def _auth(uid: uuid.UUID) -> dict[str, str]:
    token = create_access_token(subject=str(uid), expires_delta=timedelta(minutes=30))
    return {"Authorization": f"Bearer {token}"}


@pytest_asyncio.fixture
async def fb_env() -> AsyncGenerator[dict[str, Any], None]:
    user_repo = _UserRepo()
    course_repo = _CourseRepo()
    doc_repo = _DocumentRepo()
    chapter_repo = _ChapterRepo()
    chunk_repo = _ChunkRepo()
    question_repo = _QuestionRepo()
    redis = _AsyncQuotaRedis()
    quota_svc = AIQuotaService(redis_client=redis, free_question_gen_limit=5)
    gemini = MagicMock()
    gemini.model = "gemini-3.8-flash"
    gemini.agenerate_structured = AsyncMock()
    emb = MagicMock()
    emb.aembed_batch = AsyncMock(return_value=[])

    app.dependency_overrides[get_user_repo] = lambda: user_repo
    app.dependency_overrides[get_course_repo] = lambda: course_repo
    app.dependency_overrides[get_document_repo] = lambda: doc_repo
    app.dependency_overrides[get_chapter_repo] = lambda: chapter_repo
    app.dependency_overrides[get_chunk_repo] = lambda: chunk_repo
    app.dependency_overrides[get_question_repo] = lambda: question_repo
    from app.clients.ai_client import get_embedding_client, get_llm_client
    from app.services.usage_service import get_usage_logger

    app.dependency_overrides[get_usage_logger] = lambda: _UsageLogger()
    app.dependency_overrides[get_quota_service] = lambda: quota_svc
    app.dependency_overrides[get_llm_client] = lambda: gemini
    app.dependency_overrides[get_embedding_client] = lambda: emb
    app.dependency_overrides[get_prompt_sanitizer] = lambda: PromptSanitizer()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield {
            "client": client,
            "user_repo": user_repo,
            "course_repo": course_repo,
            "doc_repo": doc_repo,
            "chunk_repo": chunk_repo,
            "question_repo": question_repo,
            "quota_svc": quota_svc,
            "redis": redis,
            "gemini": gemini,
        }
    app.dependency_overrides.clear()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "exc",
    [
        GeminiRateLimitError("429 Too Many Requests"),
        GeminiServiceUnavailableError("503 Overloaded"),
        QuotaExceededError("Question gen daily cap hit", feature="question_gen"),
    ],
)
async def test_question_bank_fallback_refunds_quota_and_returns_201_for_ai_and_quota_errors(
    fb_env: dict[str, Any],
    exc: Exception,
) -> None:
    """Verify Question Bank Fallback activates cleanly on 429, 503, and QuotaExceededError, refunding Redis quota."""
    user = fb_env["user_repo"].add_user("fb_user@example.com")
    course = fb_env["course_repo"].add_course(user.id)
    doc = fb_env["doc_repo"].add_doc(user.id, course.id, "ML Notes")
    fb_env["chunk_repo"].add_chunk(doc.id, "Gradient descent optimization.")

    seed_bank = await fb_env["question_repo"].create_bank(
        user_id=user.id, name="Pool", course_id=course.id
    )
    await fb_env["question_repo"].add_questions(
        seed_bank.id,
        [
            {
                "course_id": course.id,
                "question_type": "multiple_choice",
                "content": "Gradient descent cập nhật tham số theo hướng nào?",
                "options": ["Ngược chiều gradient", "Cùng chiều gradient", "Ngẫu nhiên", "Không đổi"],
                "correct_answer": "Ngược chiều gradient",
                "difficulty": "medium",
            }
        ],
    )

    fb_env["gemini"].agenerate_structured = AsyncMock(side_effect=exc)
    g_key = fb_env["quota_svc"].get_quota_key(user.id)
    f_key = fb_env["quota_svc"].get_quota_key(user.id, feature="question_gen")

    res = await fb_env["client"].post(
        f"/api/v1/courses/{course.id}/question-banks/generate-custom",
        json={"num_multiple_choice": 1, "difficulty": "medium"},
        headers=_auth(user.id),
    )
    assert res.status_code == 201
    body = res.json()
    assert body["is_fallback"] is True
    assert body["fallback_message"] == FALLBACK_MESSAGE
    assert len(body["data"]["questions"]) == 1
    assert fb_env["redis"].store.get(g_key, "0") == "0"
    assert fb_env["redis"].store.get(f_key, "0") == "0"


@pytest.mark.asyncio
async def test_viewing_question_banks_and_course_pool_never_consumes_quota(
    fb_env: dict[str, Any],
) -> None:
    """Even when user's question_gen & global quotas are 100% exhausted, viewing existing banks & course pool succeeds
    (0 quota).
    """
    user = fb_env["user_repo"].add_user("reader@example.com")
    course = fb_env["course_repo"].add_course(user.id)
    bank = await fb_env["question_repo"].create_bank(
        user_id=user.id, name="Saved Bank", course_id=course.id
    )
    await fb_env["question_repo"].add_questions(
        bank.id,
        [
            {
                "course_id": course.id,
                "question_type": "short_answer",
                "content": "Câu hỏi đã lưu sẵn",
                "correct_answer": "Đáp án",
            }
        ],
    )

    # Max out BOTH global and question_gen quotas
    g_key = fb_env["quota_svc"].get_quota_key(user.id)
    f_key = fb_env["quota_svc"].get_quota_key(user.id, feature="question_gen")
    fb_env["redis"].store[g_key] = "10"
    fb_env["redis"].store[f_key] = "5"

    auth = _auth(user.id)
    assert (await fb_env["client"].get(f"/api/v1/courses/{course.id}/question-bank", headers=auth)).status_code == 200
    assert (await fb_env["client"].get("/api/v1/question-banks", headers=auth)).status_code == 200
    assert (await fb_env["client"].get(f"/api/v1/question-banks/{bank.id}", headers=auth)).status_code == 200
    assert fb_env["redis"].store[g_key] == "10"
    assert fb_env["redis"].store[f_key] == "5"
