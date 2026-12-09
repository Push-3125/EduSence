"""Tests for scripts/run_migrations.py orphaned legacy revision reconciliation."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from scripts.run_migrations import (  # noqa: E402
    CANONICAL_0015,
    CANONICAL_0019,
    CANONICAL_0020,
    load_known_revisions,
    reconcile_orphaned_revision,
)


def _make_fake_engine(
    *,
    has_alembic_table: bool = True,
    db_revisions: list[str] | None = None,
    has_dead_assign_col: bool = True,
    has_ai_consent_col: bool = False,
    vector_type: str = "vector(384)",
) -> tuple[MagicMock, list[str]]:
    executed_sql: list[str] = []

    async def _fake_execute(stmt, params=None):
        sql_str = str(stmt)
        executed_sql.append(sql_str)
        res = MagicMock()
        if "to_regclass('public.alembic_version')" in sql_str:
            res.scalar.return_value = "alembic_version" if has_alembic_table else None
        elif "SELECT version_num FROM alembic_version" in sql_str:
            scalars_mock = MagicMock()
            scalars_mock.all.return_value = db_revisions or []
            res.scalars.return_value = scalars_mock
        elif "format_type(" in sql_str:
            res.scalar.return_value = vector_type
        elif "information_schema.columns" in sql_str:
            col = (params or {}).get("c")
            if col == "assignments_total":
                res.scalar.return_value = 1 if has_dead_assign_col else None
            elif col == "ai_data_consent":
                res.scalar.return_value = 1 if has_ai_consent_col else None
            else:
                res.scalar.return_value = None
        else:
            res.scalar.return_value = None
        return res

    fake_conn = AsyncMock()
    fake_conn.execute.side_effect = _fake_execute

    begin_cm = MagicMock()
    begin_cm.__aenter__ = AsyncMock(return_value=fake_conn)
    begin_cm.__aexit__ = AsyncMock(return_value=False)

    fake_engine = MagicMock()
    fake_engine.begin.return_value = begin_cm
    fake_engine.dispose = AsyncMock()
    return fake_engine, executed_sql


def test_load_known_revisions_contains_canonical_lineage() -> None:
    revs = load_known_revisions()
    assert CANONICAL_0015 in revs
    assert CANONICAL_0019 in revs
    assert CANONICAL_0020 in revs
    assert "0019_question_clo_synonyms" not in revs


@pytest.mark.asyncio
async def test_reconcile_skips_when_revision_is_known() -> None:
    revs = load_known_revisions()
    engine, executed = _make_fake_engine(db_revisions=[CANONICAL_0020])
    with patch("scripts.run_migrations.create_async_engine", return_value=engine):
        target = await reconcile_orphaned_revision("postgresql+asyncpg://u:p@h:5432/db", revs)

    assert target is None
    assert not any("DELETE FROM alembic_version" in s for s in executed)


@pytest.mark.asyncio
async def test_reconcile_skips_fresh_database() -> None:
    revs = load_known_revisions()
    engine, executed = _make_fake_engine(has_alembic_table=False)
    with patch("scripts.run_migrations.create_async_engine", return_value=engine):
        target = await reconcile_orphaned_revision("postgresql+asyncpg://u:p@h:5432/db", revs)

    assert target is None
    assert len(executed) == 1


@pytest.mark.asyncio
async def test_reconcile_orphaned_0019_question_clo_synonyms_preserves_384_vectors() -> None:
    revs = load_known_revisions()
    engine, executed = _make_fake_engine(
        db_revisions=["0019_question_clo_synonyms"],
        has_dead_assign_col=True,
        has_ai_consent_col=False,
        vector_type="vector(384)",
    )
    with patch("scripts.run_migrations.create_async_engine", return_value=engine):
        target = await reconcile_orphaned_revision("postgresql+asyncpg://u:p@h:5432/db", revs)

    assert target == CANONICAL_0015
    # Must NOT wipe existing vector(384) columns when already 384-dim
    assert not any("USING NULL" in s for s in executed)
    assert any("INSERT INTO alembic_version" in s for s in executed)


@pytest.mark.asyncio
async def test_reconcile_orphaned_768_dim_converts_safely_to_384() -> None:
    revs = load_known_revisions()
    engine, executed = _make_fake_engine(
        db_revisions=["0015_summary_edit_scope_and_clos"],
        has_dead_assign_col=True,
        has_ai_consent_col=False,
        vector_type="vector(768)",
    )
    with patch("scripts.run_migrations.create_async_engine", return_value=engine):
        target = await reconcile_orphaned_revision("postgresql+asyncpg://u:p@h:5432/db", revs)

    assert target == CANONICAL_0015
    assert any("TYPE vector(384) USING NULL" in s for s in executed)


def test_dockerignore_includes_run_migrations_script() -> None:
    """Ensure Docker build context does not exclude the migration entrypoint."""
    lines = [
        line.strip()
        for line in (BACKEND_DIR / ".dockerignore").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    assert "scripts/" not in lines
    assert "scripts" not in lines
    if "scripts/*" in lines:
        assert "!scripts/run_migrations.py" in lines
        assert lines.index("!scripts/run_migrations.py") > lines.index("scripts/*")
