"""Regression tests for R-5: HNSW iterative_scan must use savepoint fallback & pinned pgvector image."""

from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.repositories.chunk_repo import DocumentChunkRepository

REPO_ROOT = Path(__file__).resolve().parents[2]


class _OldPgVectorSession:
    """Fake PostgreSQL AsyncSession simulating pgvector < 0.8.0 rejecting hnsw.iterative_scan."""

    def __init__(self) -> None:
        self.bind = SimpleNamespace(dialect=SimpleNamespace(name="postgresql"))
        self.savepoint_used = False
        self.transaction_aborted = False
        self.queries_executed: list[str] = []

    @asynccontextmanager
    async def begin_nested(self):
        self.savepoint_used = True
        try:
            yield self
        except Exception:
            # Savepoint rolls back cleanly without aborting outer transaction
            self.transaction_aborted = False
            raise

    async def execute(self, stmt, *args, **kwargs):
        sql = str(stmt)
        self.queries_executed.append(sql)
        if "hnsw.iterative_scan" in sql:
            if not self.savepoint_used:
                self.transaction_aborted = True
            raise RuntimeError('unrecognized configuration parameter "hnsw.iterative_scan"')
        if self.transaction_aborted:
            raise RuntimeError("current transaction is aborted, commands ignored until end of transaction block")
        res = MagicMock()
        res.all.return_value = []
        res.first.return_value = None
        return res


@pytest.mark.asyncio
async def test_r5_chunk_repo_iterative_scan_uses_savepoint_and_falls_back_cleanly() -> None:
    """R-5: search_similar_chunks and find_nearest_chunk_for_question must not crash on pgvector < 0.8.0."""
    session = _OldPgVectorSession()
    repo = DocumentChunkRepository(session)  # type: ignore[arg-type]

    chunks = await repo.search_similar_chunks(
        user_id=uuid.uuid4(),
        query_embedding=[0.1] * 384,
        limit=5,
    )
    assert chunks == []
    assert session.savepoint_used is True
    assert session.transaction_aborted is False

    session2 = _OldPgVectorSession()
    repo2 = DocumentChunkRepository(session2)  # type: ignore[arg-type]
    nearest = await repo2.find_nearest_chunk_for_question(
        owner_user_id=uuid.uuid4(),
        question_embedding=[0.1] * 384,
        course_id=uuid.uuid4(),
    )
    assert nearest is None
    assert session2.savepoint_used is True
    assert session2.transaction_aborted is False


def test_r5_compose_files_pin_pgvector_version_tag() -> None:
    """R-5: docker-compose.yml and docker-compose.azure.yml must pin pgvector version instead of floating :pg16."""
    for filename in ("docker-compose.yml", "docker-compose.azure.yml"):
        content = (REPO_ROOT / filename).read_text(encoding="utf-8")
        assert "pgvector/pgvector:pg16" not in content, (
            f"{filename} still uses floating image tag pgvector/pgvector:pg16"
        )
        assert "pgvector/pgvector:0.8." in content, (
            f"{filename} must pin a pgvector 0.8.x image tag"
        )
