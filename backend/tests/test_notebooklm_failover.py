"""Comprehensive tests for NotebookLM Failover, Encryption, Sync & Graceful Degradation (Phase 4).

Covers Task 6.1 requirements for Phase 4:
1. Fernet Session Encryption & Cookie Redaction (`sanitize_error_message`).
2. Automatic Failover (`PrimaryRAGProvider` -> `NotebookLMFallbackProvider`) ONLY on quota/infra errors
   (429, 502, 503, Timeout, GeminiCircuitOpenError), Context Injection (3-5 turns), and
   `ResponseNormalizer` + `GroundingChecker` unified output (`provider`, `citations`).
3. Course / Tenant Isolation before touching any AI provider or `notebook_id` (service + API 403).
4. All 3 `GlobalChatExceptionHandler` Graceful Degradation scenarios with exact Vietnamese
   messages, 240s CircuitBreaker trip, audit + daily-deduplicated admin alert, priority=9 sync
   dispatch, and quota refund.
5. Isolated 1-1 `NotebookSyncService` and `@idempotent_task` worker task behavior.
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

import pytest
from httpx import ASGITransport, AsyncClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.api.v1.chat import router as chat_router
from app.core.errors import (
    DEGRADED_MESSAGE_QUOTA_OR_SERVICE,
    DEGRADED_MESSAGE_SESSION_EXPIRED,
    DEGRADED_MESSAGE_SYNC_IN_PROGRESS,
)
from app.core.security import create_access_token
from app.main import app
from app.providers.circuit_breaker import CircuitState
from app.providers.gemini_adapter import (
    GeminiAdapterError,
    GeminiCircuitOpenError,
    GeminiConfigurationError,
    GeminiRateLimitError,
    GeminiResponse,
    GeminiServiceUnavailableError,
    GeminiTimeoutError,
)
from app.providers.notebooklm_provider import (
    NotebookLMConfigurationError,
    NotebookLMFallbackProvider,
    decrypt_session_data,
    encrypt_session_data,
    generate_fernet_key,
    parse_decrypted_session,
)
from app.providers.usage_logger import sanitize_error_message
from app.repositories.chat_repo import AIConversation, AIMessage
from app.repositories.user_repo import Role, User, get_user_repo
from app.services.chat_service import (
    ChatService,
    CourseAccessDeniedError,
    get_chat_service,
)
from app.services.email_service import EmailService
from app.services.grounding_checker import GroundingChecker
from app.services.notebook_sync_service import NotebookSyncService
from app.services.retrieval_service import RetrievalResult, RetrievedChunk
from app.worker.tasks.notebook_tasks import enqueue_notebooklm_sync

if not any(getattr(route, "path", "").startswith("/api/v1/chat") for route in app.routes):
    app.include_router(chat_router)


# ---------------------------------------------------------------------------
# In-Memory Test Doubles
# ---------------------------------------------------------------------------


class FakeQuotaService:
    """In-memory quota double verifying atomic reservation and refund on failure."""

    def __init__(self) -> None:
        self.used = 0
        self.refund_count = 0

    @asynccontextmanager
    async def reserve(self, user_id: uuid.UUID, plan_code: str = "free") -> AsyncGenerator[None, None]:
        del user_id, plan_code
        self.used += 1
        try:
            yield
        except Exception:
            self.used = max(0, self.used - 1)
            self.refund_count += 1
            raise


class FakeUserRepo:
    """In-memory UserRepository supporting active user & admin role lookup."""

    def __init__(self) -> None:
        self.users: dict[uuid.UUID, User] = {}
        self.admins: list[User] = []

    def seed_user(self, *, is_admin: bool = False, email: str | None = None) -> User:
        uid = uuid.uuid4()
        role = Role(id=uuid.uuid4(), name="admin" if is_admin else "student")
        user = User(
            id=uid,
            email=email or f"user-{uid.hex[:6]}@edusense.edu.vn",
            password_hash="hashed",
            is_active=True,
            is_email_verified=True,
            current_plan_code="free",
        )
        user.roles = [role]
        self.users[uid] = user
        if is_admin:
            self.admins.append(user)
        return user

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        return self.users.get(user_id)

    async def list_users(
        self,
        page: int = 1,
        page_size: int = 20,
        search: str | None = None,
        is_active: bool | None = None,
        plan_code: str | None = None,
        role_name: str | None = None,
    ) -> tuple[list[User], int]:
        del page, page_size, search, is_active, plan_code
        if role_name == "admin":
            return list(self.admins), len(self.admins)
        all_users = list(self.users.values())
        return all_users, len(all_users)


class FakeChatRepo:
    """In-memory ChatRepository storing conversations and ordered messages."""

    def __init__(self) -> None:
        self.conversations: dict[uuid.UUID, AIConversation] = {}
        self.messages: dict[uuid.UUID, list[AIMessage]] = {}

    async def create_conversation(
        self,
        user_id: uuid.UUID,
        title: str | None = None,
        course_id: uuid.UUID | None = None,
        conversation_type: str = "general",
    ) -> AIConversation:
        now = datetime.now(UTC)
        cid = uuid.uuid4()
        conv = AIConversation(
            id=cid,
            user_id=user_id,
            title=title,
            course_id=course_id,
            conversation_type=conversation_type,
            created_at=now,
            updated_at=now,
        )
        conv.messages = []
        self.conversations[cid] = conv
        self.messages[cid] = []
        return conv

    async def get_conversation(
        self, user_id: uuid.UUID, conversation_id: uuid.UUID
    ) -> AIConversation | None:
        conv = self.conversations.get(conversation_id)
        if conv is None or conv.user_id != user_id:
            return None
        conv.messages = list(self.messages.get(conversation_id, []))
        return conv

    async def add_message(
        self,
        conversation_id: uuid.UUID,
        role: str,
        content: str,
        model_name: str | None = None,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        latency_ms: int | None = None,
    ) -> AIMessage:
        now = datetime.now(UTC)
        msg = AIMessage(
            id=uuid.uuid4(),
            conversation_id=conversation_id,
            role=role,
            content=content,
            model_name=model_name,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            latency_ms=latency_ms,
            created_at=now,
            updated_at=now,
        )
        self.messages.setdefault(conversation_id, []).append(msg)
        return msg

    async def get_messages(
        self,
        user_id: uuid.UUID,
        conversation_id: uuid.UUID,
        limit: int = 100,
    ) -> list[AIMessage]:
        conv = self.conversations.get(conversation_id)
        if conv is None or conv.user_id != user_id:
            return []
        return list(self.messages.get(conversation_id, []))[-limit:]

    async def update_conversation_title(
        self, user_id: uuid.UUID, conversation_id: uuid.UUID, title: str
    ) -> AIConversation | None:
        conv = await self.get_conversation(user_id, conversation_id)
        if conv is None:
            return None
        conv.title = title
        return conv


class FakeNotificationRepo:
    """In-memory NotificationRepository enforcing daily deduplication_key."""

    def __init__(self) -> None:
        self.records: list[dict[str, Any]] = []

    async def exists_by_dedup_key(
        self, user_id: uuid.UUID, channel: str, deduplication_key: str
    ) -> bool:
        return any(
            r["user_id"] == user_id
            and r["channel"] == channel
            and r["deduplication_key"] == deduplication_key
            for r in self.records
        )

    async def create(self, **kwargs: Any) -> SimpleNamespace:
        self.records.append(dict(kwargs))
        return SimpleNamespace(id=uuid.uuid4(), **kwargs)


def _make_auth_header(user: User) -> dict[str, str]:
    token = create_access_token(subject=str(user.id))
    return {"Authorization": f"Bearer {token}"}


def _make_retrieved_chunk(
    *,
    content: str = "Consensus in Raft separates leader election and log replication.",
    title: str = "Raft Consensus Paper",
    page_number: int = 4,
) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        document_title=title,
        chunk_index=0,
        page_number=page_number,
        content=content,
        similarity_score=0.93,
    )


def _build_chat_service_harness(
    *,
    gemini_exc: Exception | None = None,
    gemini_text: str = "Raft separates leader election and log replication [1].",
    nlm_side_effect: Any = None,
    mapping_status: str = "SYNCED",
    mapping_notebook_id: str | None = "nb-course-isolated-001",
    sync_dispatcher: Any = None,
) -> dict[str, Any]:
    """Assemble an isolated ChatService harness with mocked providers and repos."""
    user_repo = FakeUserRepo()
    student_a = user_repo.seed_user(is_admin=False, email="alice@edusense.edu.vn")
    student_b = user_repo.seed_user(is_admin=False, email="bob@edusense.edu.vn")
    admin_user = user_repo.seed_user(is_admin=True, email="admin@edusense.edu.vn")
    course_a = uuid.uuid4()

    course_repo = MagicMock()

    async def _get_course(course_id: uuid.UUID, user_id: uuid.UUID) -> Any:
        if course_id == course_a and user_id == student_a.id:
            return SimpleNamespace(id=course_a, user_id=student_a.id, name="Distributed Systems")
        return None

    course_repo.get_by_id_and_user = AsyncMock(side_effect=_get_course)

    chat_repo = FakeChatRepo()
    quota_service = FakeQuotaService()
    usage_logger = MagicMock()
    usage_logger.log_ai_call = AsyncMock()

    chunk = _make_retrieved_chunk()
    retrieval_service = MagicMock()
    retrieval_service.retrieve_context = AsyncMock(
        return_value=RetrievalResult(
            chunks=[chunk],
            query="Raft",
            total_found=1,
            has_relevant_context=True,
            formatted_context=chunk.content,
        )
    )

    gemini_prompts: list[str] = []
    gemini_adapter = MagicMock()

    async def _agenerate_text(
        prompt: str, system_instruction: str | None = None, **kwargs: Any
    ) -> GeminiResponse:
        del system_instruction, kwargs
        gemini_prompts.append(prompt)
        if gemini_exc is not None:
            raise gemini_exc
        return GeminiResponse(
            text=gemini_text,
            model="gemini-3.8-flash",
            prompt_tokens=20,
            completion_tokens=15,
            total_tokens=35,
            finish_reason="STOP",
        )

    gemini_adapter.agenerate_text = AsyncMock(side_effect=_agenerate_text)

    mapping_repo = MagicMock()
    mapping_repo.get_by_course_id = AsyncMock(
        return_value=SimpleNamespace(
            course_id=course_a,
            user_id=student_a.id,
            notebook_id=mapping_notebook_id,
            sync_status=mapping_status,
        )
    )

    fernet_key = generate_fernet_key()
    encrypted_session = encrypt_session_data(
        "SID=topsecret_sid; __Secure-1PSID=topsecret_1psid", fernet_key
    )
    nlm_calls: list[tuple[str, str]] = []

    def _nlm_client_factory(session_dict: dict[str, Any]) -> Any:
        assert "cookies" in session_dict
        client = MagicMock()

        async def _ask(nb_id: str, prompt: str) -> dict[str, Any]:
            nlm_calls.append((nb_id, prompt))
            if isinstance(nlm_side_effect, Exception):
                raise nlm_side_effect
            if callable(nlm_side_effect):
                return nlm_side_effect(nb_id, prompt)
            return {
                "answer": "Raft separates leader election and log replication [1].",
                "references": [],
            }

        client.chat.ask = AsyncMock(side_effect=_ask)
        return client

    nlm_provider = NotebookLMFallbackProvider(
        encryption_key=fernet_key,
        encrypted_session=encrypted_session,
        circuit_breaker_timeout_seconds=240,
        client_factory=_nlm_client_factory,
    )

    audit_repo = MagicMock()
    audit_repo.log_security_event = AsyncMock()
    notification_repo = FakeNotificationRepo()
    email_service = EmailService(test_mode=True)
    sync_calls: list[dict[str, Any]] = []

    def _default_sync_dispatch(**kwargs: Any) -> bool:
        sync_calls.append(kwargs)
        return True

    service = ChatService(
        chat_repo=chat_repo,  # type: ignore[arg-type]
        gemini_adapter=gemini_adapter,
        quota_service=quota_service,  # type: ignore[arg-type]
        usage_logger=usage_logger,
        retrieval_service=retrieval_service,
        grounding_checker=GroundingChecker(),
        course_repo=course_repo,
        notebook_mapping_repo=mapping_repo,
        notebooklm_provider=nlm_provider,
        audit_repo=audit_repo,
        notification_repo=notification_repo,  # type: ignore[arg-type]
        user_repo=user_repo,  # type: ignore[arg-type]
        email_service=email_service,
        sync_dispatcher=sync_dispatcher or _default_sync_dispatch,
    )

    return {
        "service": service,
        "user_repo": user_repo,
        "student_a": student_a,
        "student_b": student_b,
        "admin_user": admin_user,
        "course_a": course_a,
        "chunk": chunk,
        "chat_repo": chat_repo,
        "quota_service": quota_service,
        "gemini_adapter": gemini_adapter,
        "gemini_prompts": gemini_prompts,
        "mapping_repo": mapping_repo,
        "nlm_provider": nlm_provider,
        "nlm_calls": nlm_calls,
        "audit_repo": audit_repo,
        "notification_repo": notification_repo,
        "email_service": email_service,
        "sync_calls": sync_calls,
        "retrieval_service": retrieval_service,
    }


# ---------------------------------------------------------------------------
# 1. Fernet Session Encryption & Cookie Redaction Tests
# ---------------------------------------------------------------------------


def test_fernet_session_encryption_roundtrip_and_invalid_inputs() -> None:
    """Fernet AES-128-CBC + HMAC-SHA256 encrypts/decrypts cookie strings & JSON dicts safely."""
    key = generate_fernet_key()
    cookie_header = "SID=val_sid_123; HSID=val_hsid_456; __Secure-1PSID=val_1psid_789"
    token = encrypt_session_data(cookie_header, key)

    assert "val_sid_123" not in token
    assert "val_1psid_789" not in token
    decrypted = decrypt_session_data(token, key)
    assert decrypted == cookie_header

    parsed = parse_decrypted_session(decrypted)
    cookie_names = {c["name"] for c in parsed["cookies"]}
    assert {"SID", "HSID", "__Secure-1PSID"} == cookie_names

    # Dict roundtrip
    json_token = encrypt_session_data({"cookies": [{"name": "SID", "value": "abc"}], "origins": []}, key)
    parsed_json = parse_decrypted_session(decrypt_session_data(json_token, key))
    assert parsed_json["cookies"][0]["value"] == "abc"

    # Wrong key or tampered ciphertext fails cleanly without exposing raw payload
    wrong_key = generate_fernet_key()
    with pytest.raises(NotebookLMConfigurationError):
        decrypt_session_data(token, wrong_key)
    with pytest.raises(NotebookLMConfigurationError):
        encrypt_session_data("SID=abc", "not-a-valid-fernet-key")


def test_sanitize_error_message_redacts_cookies_and_fernet_tokens() -> None:
    """sanitize_error_message strips Cookie headers, Google auth cookies, and Fernet tokens."""
    raw_err = (
        "HTTP 403 failed: Cookie: SID=abc123SECRET; HSID=def456SECRET; __Secure-1PSID=ghi789SECRET; "
        "__Secure-3PSID=jkl000SECRET; token=gAAAAAABn1234567890abcdefghijklmnopqrstuvwxyz"
    )
    sanitized = sanitize_error_message(raw_err)
    assert sanitized is not None
    for secret in (
        "abc123SECRET",
        "def456SECRET",
        "ghi789SECRET",
        "jkl000SECRET",
        "gAAAAAABn1234567890abcdefghijklmnopqrstuvwxyz",
    ):
        assert secret not in sanitized
    assert "[REDACTED" in sanitized

    json_cookie_err = 'Failed parsing {"__Secure-1PSID": "secret_json_cookie_val", "course_id": "123"}'
    sanitized_json = sanitize_error_message(json_cookie_err)
    assert sanitized_json is not None
    assert "secret_json_cookie_val" not in sanitized_json
    assert '"course_id": "123"' in sanitized_json


# ---------------------------------------------------------------------------
# 2. Automatic Failover, Context Injection & ResponseNormalizer Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_primary_rag_success_never_calls_notebooklm() -> None:
    """When PrimaryRAGProvider succeeds, NotebookLMFallbackProvider must never be invoked."""
    harness = _build_chat_service_harness()
    svc: ChatService = harness["service"]
    student_a: User = harness["student_a"]
    course_a: uuid.UUID = harness["course_a"]

    conv = await svc.create_conversation(
        user_id=student_a.id, title="Raft Study", course_id=course_a, conversation_type="rag"
    )
    res = await svc.send_message(student_a.id, conv.id, "Explain Raft leader election.")

    assert res.provider == "primary_rag"
    assert res.degraded is False
    assert len(res.citations) == 1
    assert res.citations[0].chunk_id == harness["chunk"].chunk_id
    assert len(harness["nlm_calls"]) == 0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "primary_error",
    [
        GeminiRateLimitError("429 RESOURCE_EXHAUSTED"),
        GeminiServiceUnavailableError("503 UNAVAILABLE"),
        GeminiAdapterError("Gemini server error (HTTP 502): Bad Gateway"),
        GeminiTimeoutError("Request timed out"),
        GeminiCircuitOpenError("Primary circuit open"),
    ],
)
async def test_automatic_failover_with_context_injection_and_normalization(
    primary_error: Exception,
) -> None:
    """Failover activates on 429/502/503/Timeout/CircuitOpen, injects 3-5 turns, and normalizes citations."""
    harness = _build_chat_service_harness(gemini_exc=primary_error)
    svc: ChatService = harness["service"]
    chat_repo: FakeChatRepo = harness["chat_repo"]
    student_a: User = harness["student_a"]
    course_a: uuid.UUID = harness["course_a"]

    conv = await svc.create_conversation(
        user_id=student_a.id, title="Distributed Systems", course_id=course_a, conversation_type="rag"
    )
    # Seed 4 prior conversation turns (context injection expects last 3-5 turns)
    for idx in range(1, 5):
        await chat_repo.add_message(conv.id, "user", f"Prior question {idx}")
        await chat_repo.add_message(conv.id, "assistant", f"Prior answer {idx}")

    res = await svc.send_message(student_a.id, conv.id, "How does Raft elect leaders?")

    assert res.provider == "notebooklm_fallback"
    assert res.degraded is False
    assert res.message.provider == "notebooklm_fallback"
    assert len(res.citations) == 1
    assert res.citations[0].chunk_id == harness["chunk"].chunk_id
    assert res.citations[0].document_id == harness["chunk"].document_id
    assert res.citations[0].document_title == "Raft Consensus Paper"
    assert res.citations[0].page_number == 4
    assert res.citations[0].excerpt is not None

    # Verify strict 1-1 notebook_id isolation & 3-5 turn context injection
    assert len(harness["nlm_calls"]) == 1
    called_nb_id, called_prompt = harness["nlm_calls"][0]
    assert called_nb_id == "nb-course-isolated-001"
    assert "Prior question 1" in called_prompt
    assert "Prior answer 4" in called_prompt
    assert "How does Raft elect leaders?" in called_prompt
    assert harness["quota_service"].used == 1


@pytest.mark.asyncio
async def test_non_infra_primary_error_does_not_failover() -> None:
    """Non-quota/non-infra errors (e.g. GeminiConfigurationError) do NOT invoke NotebookLM."""
    harness = _build_chat_service_harness(
        gemini_exc=GeminiConfigurationError("Invalid temperature")
    )
    svc: ChatService = harness["service"]
    student_a: User = harness["student_a"]
    course_a: uuid.UUID = harness["course_a"]

    conv = await svc.create_conversation(
        user_id=student_a.id, title="Config Error", course_id=course_a, conversation_type="rag"
    )
    with pytest.raises(GeminiConfigurationError):
        await svc.send_message(student_a.id, conv.id, "Hello")

    assert len(harness["nlm_calls"]) == 0
    assert harness["quota_service"].used == 0


# ---------------------------------------------------------------------------
# 3. Course / Tenant Isolation Tests (Service + API)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_course_isolation_blocks_unauthorized_user_before_provider() -> None:
    """User B referencing User A's course_id is blocked before any AI provider or notebook_id lookup."""
    harness = _build_chat_service_harness()
    svc: ChatService = harness["service"]
    student_b: User = harness["student_b"]
    course_a: uuid.UUID = harness["course_a"]

    # 1. Blocked on conversation creation
    with pytest.raises(CourseAccessDeniedError):
        await svc.create_conversation(
            user_id=student_b.id,
            title="Unauthorized",
            course_id=course_a,
            conversation_type="rag",
        )

    # 2. Even if an existing conversation points to course_a for another user, blocked before retrieval/LLM
    chat_repo: FakeChatRepo = harness["chat_repo"]
    forged_conv = await chat_repo.create_conversation(
        user_id=student_b.id,
        title="Forged",
        course_id=course_a,
        conversation_type="rag",
    )
    with pytest.raises(CourseAccessDeniedError):
        await svc.send_message(student_b.id, forged_conv.id, "Steal notebook data")

    harness["retrieval_service"].retrieve_context.assert_not_called()
    harness["mapping_repo"].get_by_course_id.assert_not_called()
    assert len(harness["nlm_calls"]) == 0


@pytest.mark.asyncio
async def test_api_course_isolation_returns_403_and_graceful_degradation_envelope() -> None:
    """API endpoint returns 403 for cross-tenant course_id and 200 degraded envelope on fallback error."""
    harness = _build_chat_service_harness(
        gemini_exc=GeminiRateLimitError("429 quota"),
        nlm_side_effect=RuntimeError("429 RESOURCE_EXHAUSTED"),
    )
    svc: ChatService = harness["service"]
    student_a: User = harness["student_a"]
    student_b: User = harness["student_b"]
    course_a: uuid.UUID = harness["course_a"]

    app.dependency_overrides[get_user_repo] = lambda: harness["user_repo"]
    app.dependency_overrides[get_chat_service] = lambda: svc

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            # User B attempting to bind User A's course_id -> 403
            res_forbidden = await ac.post(
                "/api/v1/chat/conversations",
                json={
                    "title": "Cross-tenant",
                    "course_id": str(course_a),
                    "conversation_type": "rag",
                },
                headers=_make_auth_header(student_b),
            )
            assert res_forbidden.status_code == 403

            # User A creates valid RAG conversation and sends message hitting graceful degradation
            res_create = await ac.post(
                "/api/v1/chat/conversations",
                json={
                    "title": "Course QA",
                    "course_id": str(course_a),
                    "conversation_type": "rag",
                },
                headers=_make_auth_header(student_a),
            )
            assert res_create.status_code == 201
            conv_id = res_create.json()["data"]["id"]

            res_msg = await ac.post(
                f"/api/v1/chat/conversations/{conv_id}/messages",
                json={"content": "Explain Raft."},
                headers=_make_auth_header(student_a),
            )
            assert res_msg.status_code == 200
            data = res_msg.json()["data"]
            assert data["degraded"] is True
            assert data["reason"] == "quota_or_service_error"
            assert data["degraded_message"] == DEGRADED_MESSAGE_QUOTA_OR_SERVICE
            assert data["provider"] == "notebooklm_fallback"
            assert data["message"]["content"] == DEGRADED_MESSAGE_QUOTA_OR_SERVICE
    finally:
        app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# 4. GlobalChatExceptionHandler Graceful Degradation Scenarios
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_degradation_scenario_1_notebooklm_quota_or_service_error() -> None:
    """Scenario 1: NotebookLMQuotaError/ServiceError opens ~240s CircuitBreaker & refunds quota."""
    harness = _build_chat_service_harness(
        gemini_exc=GeminiRateLimitError("429 quota"),
        nlm_side_effect=RuntimeError("503 Service Unavailable"),
    )
    svc: ChatService = harness["service"]
    student_a: User = harness["student_a"]
    course_a: uuid.UUID = harness["course_a"]
    nlm_provider: NotebookLMFallbackProvider = harness["nlm_provider"]

    conv = await svc.create_conversation(
        user_id=student_a.id, title="Quota Test", course_id=course_a, conversation_type="rag"
    )
    res = await svc.send_message(student_a.id, conv.id, "Explain Paxos.")

    assert res.degraded is True
    assert res.reason == "quota_or_service_error"
    assert res.degraded_message == DEGRADED_MESSAGE_QUOTA_OR_SERVICE
    assert res.message.content == DEGRADED_MESSAGE_QUOTA_OR_SERVICE
    assert nlm_provider.circuit_breaker.state == CircuitState.OPEN
    assert nlm_provider.circuit_breaker.recovery_timeout == 240.0
    assert harness["quota_service"].used == 0
    assert harness["quota_service"].refund_count == 1


@pytest.mark.asyncio
async def test_degradation_scenario_2_session_expired_audits_and_alerts_once_per_day() -> None:
    """Scenario 2: NotebookLMSessionExpiredError logs audit event + daily-deduplicated admin alert."""
    harness = _build_chat_service_harness(
        gemini_exc=GeminiServiceUnavailableError("503"),
        nlm_side_effect=RuntimeError("401 Unauthorized: cookie expired"),
    )
    svc: ChatService = harness["service"]
    student_a: User = harness["student_a"]
    course_a: uuid.UUID = harness["course_a"]

    conv = await svc.create_conversation(
        user_id=student_a.id, title="Auth Test", course_id=course_a, conversation_type="rag"
    )
    res1 = await svc.send_message(student_a.id, conv.id, "First prompt")
    res2 = await svc.send_message(student_a.id, conv.id, "Second prompt same day")

    assert res1.degraded is True
    assert res1.reason == "session_expired"
    assert res1.degraded_message == DEGRADED_MESSAGE_SESSION_EXPIRED
    assert res2.reason == "session_expired"

    # Security audit logged per occurrence
    assert harness["audit_repo"].log_security_event.await_count == 2
    audit_kwargs = harness["audit_repo"].log_security_event.await_args_list[0].kwargs
    assert audit_kwargs["event_type"] == "notebooklm_session_expired"
    assert audit_kwargs["severity"] == "critical"

    # Admin in-app & email alerts strictly deduplicated once per day!
    notif_records = harness["notification_repo"].records
    in_app_alerts = [r for r in notif_records if r["channel"] == "in_app"]
    email_alerts = [r for r in notif_records if r["channel"] == "email"]
    assert len(in_app_alerts) == 1
    assert len(email_alerts) == 1
    assert len(harness["email_service"].sent_emails) == 1
    assert harness["quota_service"].used == 0
    assert harness["quota_service"].refund_count == 2


@pytest.mark.asyncio
async def test_degradation_scenario_3_not_synced_dispatches_priority_9_and_refunds() -> None:
    """Scenario 3: NotebookLMNotSyncedError enqueues priority=9 sync task & refunds quota."""
    dispatched: list[dict[str, Any]] = []

    def _capture_enqueue(**kwargs: Any) -> bool:
        dispatched.append(kwargs)
        return True

    harness = _build_chat_service_harness(
        gemini_exc=GeminiRateLimitError("429"),
        mapping_status="PENDING",
        mapping_notebook_id=None,
        sync_dispatcher=_capture_enqueue,
    )
    svc: ChatService = harness["service"]
    student_a: User = harness["student_a"]
    course_a: uuid.UUID = harness["course_a"]

    conv = await svc.create_conversation(
        user_id=student_a.id, title="Sync Test", course_id=course_a, conversation_type="rag"
    )
    res = await svc.send_message(student_a.id, conv.id, "Explain B-trees.")

    assert res.degraded is True
    assert res.reason == "sync_in_progress"
    assert res.degraded_message == DEGRADED_MESSAGE_SYNC_IN_PROGRESS
    assert len(dispatched) == 1
    assert dispatched[0]["course_id"] == course_a
    assert dispatched[0]["high_priority"] is True
    assert harness["quota_service"].used == 0
    assert harness["quota_service"].refund_count == 1


def test_enqueue_notebooklm_sync_uses_priority_9(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify enqueue_notebooklm_sync passes priority=9 to Celery apply_async."""
    mock_apply = MagicMock()
    monkeypatch.setattr(
        "app.worker.tasks.notebook_tasks.sync_course_document_to_notebooklm_task.apply_async",
        mock_apply,
    )
    cid = uuid.uuid4()
    uid = uuid.uuid4()
    ok = enqueue_notebooklm_sync(
        course_id=cid,
        user_id=uid,
        action="upsert",
        high_priority=True,
        idempotency_suffix="urgent1",
    )
    assert ok is True
    mock_apply.assert_called_once()
    assert mock_apply.call_args.kwargs["priority"] == 9
    assert mock_apply.call_args.kwargs["kwargs"]["course_id"] == str(cid)


# ---------------------------------------------------------------------------
# 5. NotebookSyncService 1-1 Mapping Isolation Test
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_notebook_sync_service_maintains_1_to_1_isolation() -> None:
    """NotebookSyncService creates one isolated notebook per course and marks SYNCED."""
    user_id = uuid.uuid4()
    course_id = uuid.uuid4()
    doc_id = uuid.uuid4()

    course_repo = MagicMock()
    course_repo.get_by_id_and_user = AsyncMock(
        return_value=SimpleNamespace(id=course_id, user_id=user_id, name="OS")
    )
    doc = SimpleNamespace(
        id=doc_id,
        user_id=user_id,
        course_id=course_id,
        title="Lecture 1",
        notebook_source_id=None,
    )
    doc_repo = MagicMock()
    doc_repo.get_by_id_and_user = AsyncMock(return_value=doc)
    doc_repo.update_notebook_sync_status = AsyncMock()

    chunk_repo = MagicMock()
    chunk_repo.get_chunks_by_document = AsyncMock(
        return_value=[SimpleNamespace(content="OS manages CPU and memory.")]
    )

    mapping_state = SimpleNamespace(
        course_id=course_id,
        user_id=user_id,
        notebook_id=None,
        sync_status="PENDING",
    )
    mapping_repo = MagicMock()
    mapping_repo.get_by_course_id = AsyncMock(return_value=mapping_state)

    async def _upsert_mapping(**kw: Any) -> Any:
        mapping_state.notebook_id = kw.get("notebook_id")
        mapping_state.sync_status = kw.get("sync_status", "PENDING")
        return mapping_state

    mapping_repo.upsert_mapping = AsyncMock(side_effect=_upsert_mapping)
    mapping_repo.update_sync_status = AsyncMock(return_value=mapping_state)

    nlm_provider = MagicMock()
    nlm_provider.create_notebook = AsyncMock(return_value="nb-os-1")
    nlm_provider.add_text_source = AsyncMock(return_value="src-lec-1")

    sync_svc = NotebookSyncService(
        course_repo=course_repo,
        document_repo=doc_repo,
        chunk_repo=chunk_repo,
        mapping_repo=mapping_repo,
        notebooklm_provider=nlm_provider,
    )
    result = await sync_svc.sync_course_document(
        course_id=course_id,
        document_id=doc_id,
        user_id=user_id,
        action="upsert",
    )

    assert result["status"] == "SYNCED"
    assert result["notebook_id"] == "nb-os-1"
    assert result["notebook_source_id"] == "src-lec-1"
    nlm_provider.create_notebook.assert_awaited_once_with("EduSense - OS")
    nlm_provider.add_text_source.assert_awaited_once_with(
        notebook_id="nb-os-1",
        title="Lecture 1",
        content="OS manages CPU and memory.",
    )
    doc_repo.update_notebook_sync_status.assert_awaited_once()
    mapping_repo.update_sync_status.assert_awaited_once()


@pytest.mark.asyncio
async def test_notebook_sync_delete_succeeds_after_db_row_deleted_and_on_course_move(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Regression (#44): delete sync uses explicit notebook_source_id even if DB row is already deleted or moved."""
    user_id = uuid.uuid4()
    old_course_id = uuid.uuid4()
    new_course_id = uuid.uuid4()
    doc_id = uuid.uuid4()

    course_repo = MagicMock()
    course_repo.get_by_id_and_user = AsyncMock(
        return_value=SimpleNamespace(id=old_course_id, user_id=user_id, name="OS")
    )
    chunk_repo = MagicMock()
    mapping_repo = MagicMock()
    mapping_repo.get_by_course_id = AsyncMock(
        return_value=SimpleNamespace(
            course_id=old_course_id,
            user_id=user_id,
            notebook_id="nb-old-1",
            sync_status="SYNCED",
        )
    )
    mapping_repo.update_sync_status = AsyncMock()

    # Case 1: Document row already deleted from PostgreSQL before worker runs
    doc_repo_deleted = MagicMock()
    doc_repo_deleted.get_by_id_and_user = AsyncMock(return_value=None)
    doc_repo_deleted.update_notebook_sync_status = AsyncMock()

    nlm_provider = MagicMock()
    nlm_provider.delete_source = AsyncMock()

    sync_svc = NotebookSyncService(
        course_repo=course_repo,
        document_repo=doc_repo_deleted,
        chunk_repo=chunk_repo,
        mapping_repo=mapping_repo,
        notebooklm_provider=nlm_provider,
    )
    res_deleted = await sync_svc.sync_course_document(
        course_id=old_course_id,
        document_id=doc_id,
        user_id=user_id,
        action="delete",
        notebook_source_id="src-orphan-1",
    )
    assert res_deleted["status"] == "SYNCED"
    assert res_deleted["notebook_source_id"] == "src-orphan-1"
    nlm_provider.delete_source.assert_awaited_once_with(
        notebook_id="nb-old-1", source_id="src-orphan-1"
    )
    doc_repo_deleted.update_notebook_sync_status.assert_not_awaited()

    # Case 2: Document moved to new_course_id (new source already upserted); old delete must NOT wipe
    # doc.notebook_source_id
    moved_doc = SimpleNamespace(
        id=doc_id,
        user_id=user_id,
        course_id=new_course_id,
        title="Lecture 1",
        notebook_source_id="src-new-course",
    )
    doc_repo_moved = MagicMock()
    doc_repo_moved.get_by_id_and_user = AsyncMock(return_value=moved_doc)
    doc_repo_moved.update_notebook_sync_status = AsyncMock()
    nlm_provider.delete_source.reset_mock()

    sync_svc_moved = NotebookSyncService(
        course_repo=course_repo,
        document_repo=doc_repo_moved,
        chunk_repo=chunk_repo,
        mapping_repo=mapping_repo,
        notebooklm_provider=nlm_provider,
    )
    await sync_svc_moved.sync_course_document(
        course_id=old_course_id,
        document_id=doc_id,
        user_id=user_id,
        action="delete",
        notebook_source_id="src-old-course",
    )
    nlm_provider.delete_source.assert_awaited_once_with(
        notebook_id="nb-old-1", source_id="src-old-course"
    )
    doc_repo_moved.update_notebook_sync_status.assert_not_awaited()

    # Case 3: enqueue_notebooklm_sync forwards notebook_source_id to apply_async
    mock_apply = MagicMock()
    monkeypatch.setattr(
        "app.worker.tasks.notebook_tasks.sync_course_document_to_notebooklm_task.apply_async",
        mock_apply,
    )
    ok = enqueue_notebooklm_sync(
        course_id=old_course_id,
        document_id=doc_id,
        action="delete",
        user_id=user_id,
        notebook_source_id="src-old-course",
    )
    assert ok is True
    assert mock_apply.call_args.kwargs["kwargs"]["notebook_source_id"] == "src-old-course"
