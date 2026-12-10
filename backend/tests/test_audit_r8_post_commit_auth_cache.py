"""Regression tests for R-8: auth cache invalidation must run AFTER session.commit(), not right after flush()."""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.auth_cache import AUTH_USER_CACHE_PREFIX, invalidate_cached_auth_user
from app.core.database import async_session_factory, get_worker_session_factory
from app.repositories.user_repo import UserRepository


@pytest.mark.asyncio
async def test_r8_auth_cache_invalidation_deferred_until_after_commit() -> None:
    """R-8: Calling invalidate_cached_auth_user inside an open transaction must not evict Redis before commit."""
    from app.core.database import EduSenseAsyncSession

    events: list[str] = []
    uid = uuid.uuid4()

    class _FakeRedis:
        async def delete(self, key: str) -> int:
            events.append(f"redis_delete:{key}")
            return 1

    # Construct an EduSenseAsyncSession instance without opening a real DB connection
    session = EduSenseAsyncSession(bind=None)

    async def _fake_super_commit(self_arg) -> None:
        events.append("db_commit")

    async def _fake_super_rollback(self_arg) -> None:
        events.append("db_rollback")

    with (
        patch("app.core.auth_cache.get_redis_client", return_value=_FakeRedis()),
        patch.object(session, "in_transaction", return_value=True),
        patch("sqlalchemy.ext.asyncio.AsyncSession.commit", new=_fake_super_commit),
        patch("sqlalchemy.ext.asyncio.AsyncSession.rollback", new=_fake_super_rollback),
    ):
        await invalidate_cached_auth_user(uid, session=session)
        assert events == [], f"Redis was invalidated before commit! events={events}"

        await session.commit()
        assert events == ["db_commit", f"redis_delete:{AUTH_USER_CACHE_PREFIX}{uid}"], (
            f"Expected db_commit before redis_delete, got {events}"
        )

        # Verify rollback clears pending invalidations without touching Redis
        events.clear()
        await invalidate_cached_auth_user(uid, session=session)
        await session.rollback()
        assert events == ["db_rollback"], f"Rollback must not evict Redis, got {events}"


@pytest.mark.asyncio
async def test_r8_user_repo_passes_session_so_flush_does_not_evict_before_commit() -> None:
    """R-8: UserRepository mutations must defer Redis invalidation until commit instead of flushing-then-evicting."""
    from app.core.database import EduSenseAsyncSession

    uid = uuid.uuid4()
    redis_deletes: list[str] = []

    class _FakeRedis:
        async def delete(self, key: str) -> int:
            redis_deletes.append(key)
            return 1

    session = EduSenseAsyncSession(bind=None)
    exec_res = MagicMock()
    exec_res.rowcount = 1

    with (
        patch("app.core.auth_cache.get_redis_client", return_value=_FakeRedis()),
        patch.object(session, "in_transaction", return_value=True),
        patch.object(session, "execute", new=AsyncMock(return_value=exec_res)),
        patch.object(session, "flush", new=AsyncMock()),
        patch("sqlalchemy.ext.asyncio.AsyncSession.commit", new=AsyncMock()),
    ):
        repo = UserRepository(session)
        updated = await repo.update_user_status(uid, is_active=False)
        assert updated is not None
        assert redis_deletes == [], "UserRepository evicted auth cache before session.commit()!"

        await session.commit()
        assert redis_deletes == [f"{AUTH_USER_CACHE_PREFIX}{uid}"]


def test_r8_session_factories_use_post_commit_session_class() -> None:
    """R-8: Both API and Worker session factories must use EduSenseAsyncSession."""
    from app.core.database import EduSenseAsyncSession

    assert async_session_factory.class_ is EduSenseAsyncSession
    assert get_worker_session_factory().class_ is EduSenseAsyncSession
