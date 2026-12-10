"""Regression tests for R-12: detect INVALID concurrent unique indexes after migration (never skip silently)."""

from __future__ import annotations

import os
import socket
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine


@pytest.mark.asyncio
async def test_r12_verify_concurrent_indexes_valid_raises_on_invalid_index() -> None:
    """R-12: Migration entrypoint must fail loudly if PostgreSQL leaves any INVALID index."""
    from scripts.run_migrations import verify_concurrent_indexes_valid

    mock_conn = MagicMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = ["uq_payment_transactions_reference_code"]
    mock_conn.execute = AsyncMock(return_value=mock_result)

    class _FakeConnectCtx:
        async def __aenter__(self):
            return mock_conn

        async def __aexit__(self, *args):
            return False

    mock_engine = MagicMock()
    mock_engine.connect.return_value = _FakeConnectCtx()
    mock_engine.dispose = AsyncMock()

    with patch("scripts.run_migrations.create_async_engine", return_value=mock_engine):
        with pytest.raises(RuntimeError, match="uq_payment_transactions_reference_code"):
            await verify_concurrent_indexes_valid("postgresql+asyncpg://u:p@localhost:5432/db")


@pytest.mark.asyncio
async def test_r12_verify_concurrent_indexes_valid_passes_when_all_indexes_valid() -> None:
    """R-12: verify_concurrent_indexes_valid returns empty list when no INVALID indexes exist."""
    from scripts.run_migrations import verify_concurrent_indexes_valid

    mock_conn = MagicMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = []
    mock_conn.execute = AsyncMock(return_value=mock_result)

    class _FakeConnectCtx:
        async def __aenter__(self):
            return mock_conn

        async def __aexit__(self, *args):
            return False

    mock_engine = MagicMock()
    mock_engine.connect.return_value = _FakeConnectCtx()
    mock_engine.dispose = AsyncMock()

    with patch("scripts.run_migrations.create_async_engine", return_value=mock_engine):
        invalid = await verify_concurrent_indexes_valid("postgresql+asyncpg://u:p@localhost:5432/db")
    assert invalid == []


@pytest.mark.postgres
@pytest.mark.asyncio
async def test_r12_postgres_reproduces_invalid_concurrent_unique_index_and_guard_catches_it() -> None:
    """R-12 live Postgres test: proves duplicate data leaves INVALID index on CONCURRENTLY IF NOT EXISTS,
    and verifies verify_concurrent_indexes_valid catches it."""
    from scripts.run_migrations import verify_concurrent_indexes_valid

    test_db_url = os.environ.get("TEST_DATABASE_URL")
    if not test_db_url:
        try:
            socket.gethostbyname("postgres")
            test_db_url = "postgresql+asyncpg://edusense:edusense_dev_password@postgres:5432/edusense_test"
        except socket.gaierror:
            pytest.skip("TEST_DATABASE_URL not set and postgres host unreachable")

    suffix = uuid.uuid4().hex[:8]
    tbl = f"r12_tmp_dup_{suffix}"
    idx = f"uq_{tbl}_ref"
    engine = create_async_engine(test_db_url, echo=False, isolation_level="AUTOCOMMIT")
    try:
        async with engine.connect() as conn:
            await conn.execute(text(f"CREATE TABLE {tbl} (id INT, reference_code TEXT)"))
            await conn.execute(text(f"INSERT INTO {tbl} VALUES (1, 'EDU_DUP'), (2, 'EDU_DUP')"))

            # First run fails with UniqueViolation and leaves an INVALID index behind
            with pytest.raises(Exception):
                await conn.execute(
                    text(
                        f"CREATE UNIQUE INDEX CONCURRENTLY IF NOT EXISTS {idx} "
                        f"ON {tbl} (reference_code) WHERE reference_code IS NOT NULL"
                    )
                )

            # Second run with IF NOT EXISTS succeeds silently despite INVALID index (confirming R-12!)
            await conn.execute(
                text(
                    f"CREATE UNIQUE INDEX CONCURRENTLY IF NOT EXISTS {idx} "
                    f"ON {tbl} (reference_code) WHERE reference_code IS NOT NULL"
                )
            )

        # Our post-migration guard MUST detect the INVALID index and raise loudly
        with pytest.raises(RuntimeError, match=idx):
            await verify_concurrent_indexes_valid(test_db_url)
    finally:
        async with engine.connect() as conn:
            await conn.execute(text(f"DROP TABLE IF EXISTS {tbl} CASCADE"))
        await engine.dispose()
