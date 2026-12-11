"""Regression tests for R-4: OTP attempt_count/lockout must survive get_db() rollback, and /resend-otp rate-limited."""

from __future__ import annotations

import os
import secrets
import socket
import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.security import hash_token
from app.main import app
from app.repositories.user_repo import User, UserRepository, VerificationToken
from app.services.auth_service import AuthService, InvalidTokenError, get_auth_service


class _RollbackAwareSession:
    """Fake session mirroring FastAPI get_db(): uncommitted token updates vanish on rollback()."""

    def __init__(self, tokens: dict[uuid.UUID, dict[str, Any]]) -> None:
        self._committed = tokens
        self._pending: dict[uuid.UUID, dict[str, Any]] = {k: dict(v) for k, v in tokens.items()}
        self.commit_calls = 0

    def working(self, token_id: uuid.UUID) -> dict[str, Any]:
        return self._pending[token_id]

    async def commit(self) -> None:
        self.commit_calls += 1
        self._committed.clear()
        for k, v in self._pending.items():
            self._committed[k] = dict(v)

    async def rollback(self) -> None:
        self._pending = {k: dict(v) for k, v in self._committed.items()}


class _RollbackAwareUserRepo:
    def __init__(self, user: SimpleNamespace, token_row: dict[str, Any]) -> None:
        self._user = user
        self._committed_tokens: dict[uuid.UUID, dict[str, Any]] = {token_row["id"]: dict(token_row)}
        self.session = _RollbackAwareSession(self._committed_tokens)

    async def get_by_email(self, email: str) -> SimpleNamespace | None:
        return self._user if email == self._user.email else None

    async def get_latest_active_verification_token_for_user(
        self, user_id: uuid.UUID, purpose: str
    ) -> SimpleNamespace | None:
        now = datetime.now(UTC)
        for row in self.session._pending.values():
            if (
                row["user_id"] == user_id
                and row["purpose"] == purpose
                and row["consumed_at"] is None
                and row["expires_at"] > now
            ):
                return SimpleNamespace(**row)
        return None

    async def get_valid_verification_token(
        self, token_hash: str, purpose: str, user_id: uuid.UUID | None = None
    ) -> SimpleNamespace | None:
        now = datetime.now(UTC)
        for row in self.session._pending.values():
            if (
                row["token_hash"] == token_hash
                and row["purpose"] == purpose
                and (user_id is None or row["user_id"] == user_id)
                and row["consumed_at"] is None
                and row["expires_at"] > now
                and row["attempt_count"] < 5
            ):
                return SimpleNamespace(**row)
        return None

    async def increment_token_attempts(self, token_id: uuid.UUID) -> int:
        row = self.session.working(token_id)
        row["attempt_count"] += 1
        return int(row["attempt_count"])

    async def consume_verification_token(self, token_id: uuid.UUID, consumed_at: datetime | None = None) -> bool:
        row = self.session.working(token_id)
        row["consumed_at"] = consumed_at or datetime.now(UTC)
        return True

    async def consume_active_tokens_for_user(self, user_id: uuid.UUID, purpose: str) -> None:
        for row in self.session._pending.values():
            if row["user_id"] == user_id and row["purpose"] == purpose and row["consumed_at"] is None:
                row["consumed_at"] = datetime.now(UTC)

    async def update_user_password(self, user_id: uuid.UUID, password_hash: str) -> bool:
        return True

    async def revoke_all_user_sessions(self, user_id: uuid.UUID) -> int:
        return 0

    async def mark_email_verified(self, user_id: uuid.UUID) -> bool:
        return True


@pytest.mark.asyncio
async def test_r4_reset_password_wrong_otp_commits_attempts_and_locks_after_5_despite_get_db_rollback() -> None:
    """R-4: 5 wrong password-reset OTPs must persist attempt_count & lock token even when get_db() rolls back 400."""
    user_id = uuid.uuid4()
    user = SimpleNamespace(
        id=user_id,
        email="r4_reset@edusense.local",
        is_active=True,
        roles=[],
        profile=None,
        current_plan_code="free",
        created_at=datetime.now(UTC),
    )
    correct_otp = "654321"
    token_id = uuid.uuid4()
    repo = _RollbackAwareUserRepo(
        user,
        {
            "id": token_id,
            "user_id": user_id,
            "purpose": "password_reset",
            "token_hash": hash_token(correct_otp),
            "attempt_count": 0,
            "consumed_at": None,
            "expires_at": datetime.now(UTC) + timedelta(hours=1),
        },
    )
    svc = AuthService(user_repo=repo)  # type: ignore[arg-type]

    for i in range(5):
        with pytest.raises(InvalidTokenError):
            await svc.reset_password(
                token=f"00000{i}",
                new_password="NewStrongPassword123!",
                email=user.email,
            )
        # Simulate FastAPI get_db() rolling back when endpoint raises HTTPException(400)
        await repo.session.rollback()

    assert repo._committed_tokens[token_id]["attempt_count"] == 5
    assert repo._committed_tokens[token_id]["consumed_at"] is not None

    # 6th attempt with the CORRECT OTP must be rejected because the token is permanently locked
    with pytest.raises(InvalidTokenError):
        await svc.reset_password(
            token=correct_otp,
            new_password="NewStrongPassword123!",
            email=user.email,
        )


@pytest.mark.asyncio
async def test_r4_verify_otp_wrong_attempts_commit_and_lock_after_5_despite_get_db_rollback() -> None:
    """R-4: 5 wrong /verify-otp attempts must persist attempt_count & lock token despite get_db() rollback."""
    user_id = uuid.uuid4()
    user = SimpleNamespace(
        id=user_id,
        email="r4_verify@edusense.local",
        is_active=True,
        roles=[],
        profile=None,
        current_plan_code="free",
        created_at=datetime.now(UTC),
    )
    correct_otp = "123456"
    token_id = uuid.uuid4()
    repo = _RollbackAwareUserRepo(
        user,
        {
            "id": token_id,
            "user_id": user_id,
            "purpose": "email_verification",
            "token_hash": hash_token(correct_otp),
            "attempt_count": 0,
            "consumed_at": None,
            "expires_at": datetime.now(UTC) + timedelta(minutes=10),
        },
    )
    svc = AuthService(user_repo=repo)  # type: ignore[arg-type]

    for i in range(5):
        with pytest.raises(InvalidTokenError):
            await svc.verify_registration_otp(email=user.email, otp=f"99999{i}")
        # Simulate FastAPI get_db() rollback on HTTPException(400)
        await repo.session.rollback()

    assert repo._committed_tokens[token_id]["attempt_count"] == 5
    assert repo._committed_tokens[token_id]["consumed_at"] is not None

    with pytest.raises(InvalidTokenError):
        await svc.verify_registration_otp(email=user.email, otp=correct_otp)


@pytest.mark.asyncio
async def test_r4_resend_otp_enforces_redis_rate_limit() -> None:
    """R-4: POST /api/v1/auth/resend-otp must enforce Redis rate limit to block OTP email flooding."""
    counters: dict[str, int] = {}

    class _FakeRedis:
        async def incr(self, key: str) -> int:
            counters[key] = counters.get(key, 0) + 1
            return counters[key]

        async def expire(self, key: str, ttl: int) -> bool:
            return True

        async def ttl(self, key: str) -> int:
            return 3600

    mock_auth_service = MagicMock()
    mock_auth_service.resend_registration_otp = AsyncMock(return_value=(False, None))

    app.dependency_overrides[get_auth_service] = lambda: mock_auth_service
    try:
        with patch("app.api.v1.auth.get_redis_client", return_value=_FakeRedis()):
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                statuses: list[int] = []
                for _ in range(5):
                    resp = await client.post(
                        "/api/v1/auth/resend-otp",
                        json={"email": "flood@edusense.local"},
                    )
                    statuses.append(resp.status_code)
        assert 429 in statuses, f"Expected HTTP 429 from /resend-otp rate limit, got {statuses}"
    finally:
        app.dependency_overrides.pop(get_auth_service, None)


@pytest.mark.postgres
@pytest.mark.asyncio
async def test_r4_postgres_otp_lockout_persists_across_rollback() -> None:
    """R-4 live Postgres verification: attempt_count persists in DB after simulated get_db() rollback."""
    test_db_url = os.environ.get("TEST_DATABASE_URL")
    if not test_db_url:
        try:
            socket.gethostbyname("postgres")
            test_db_url = "postgresql+asyncpg://edusense:edusense_dev_password@postgres:5432/edusense_test"
        except socket.gaierror:
            pytest.skip("TEST_DATABASE_URL not set and postgres host unreachable")

    engine = create_async_engine(test_db_url, echo=False)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    user_id = uuid.uuid4()
    email = f"r4_pg_{uuid.uuid4().hex[:8]}@edusense.local"
    while True:
        correct_otp = f"{secrets.randbelow(900_000) + 100_000:06d}"
        if not correct_otp.startswith("11111") and correct_otp != "778899":
            break
    try:
        async with factory() as setup_session:
            user = User(
                id=user_id,
                email=email,
                password_hash="not-used",
                is_active=True,
                is_email_verified=True,
                current_plan_code="free",
            )
            setup_session.add(user)
            await setup_session.flush()
            tok = VerificationToken(
                id=uuid.uuid4(),
                user_id=user_id,
                purpose="password_reset",
                token_hash=hash_token(correct_otp),
                expires_at=datetime.now(UTC) + timedelta(hours=1),
                attempt_count=0,
            )
            setup_session.add(tok)
            token_id = tok.id
            await setup_session.commit()

        for i in range(5):
            async with factory() as req_session:
                svc = AuthService(user_repo=UserRepository(req_session))
                with pytest.raises(InvalidTokenError):
                    await svc.reset_password(
                        token=f"11111{i}",
                        new_password="NewStrongPassword123!",
                        email=email,
                    )
                # Mirror get_db() rollback on HTTPException
                await req_session.rollback()

        async with factory() as verify_session:
            db_tok = (
                await verify_session.execute(
                    select(VerificationToken).where(VerificationToken.id == token_id)
                )
            ).scalar_one()
            assert db_tok.attempt_count == 5
            assert db_tok.consumed_at is not None
    finally:
        async with factory() as cleanup_session:
            await cleanup_session.execute(
                delete(VerificationToken).where(VerificationToken.user_id == user_id)
            )
            await cleanup_session.execute(delete(User).where(User.id == user_id))
            await cleanup_session.commit()
        await engine.dispose()
