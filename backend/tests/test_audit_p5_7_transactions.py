"""Tests for P5.7 [M6]: repositories flush without committing; atomic ON CONFLICT in tag/notebook repos."""

from __future__ import annotations

import ast
import uuid
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.repositories.notebook_mapping_repo import NotebookMappingRepository
from app.repositories.tag_repo import TagRepository

REPOS_DIR = Path(__file__).resolve().parents[1] / "app" / "repositories"


@pytest.mark.parametrize(
    "repo_filename",
    ["payment_repo.py", "chat_repo.py", "study_plan_repo.py"],
)
def test_repositories_never_call_session_commit(repo_filename: str) -> None:
    """Repositories must flush() and let service/endpoint/task boundaries own commit/rollback."""
    source = (REPOS_DIR / repo_filename).read_text(encoding="utf-8")
    tree = ast.parse(source, filename=repo_filename)
    commit_lines = [
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "commit"
    ]
    assert commit_lines == [], f"{repo_filename} still calls commit() at lines {commit_lines}"


@pytest.mark.asyncio
async def test_tag_and_notebook_mapping_use_atomic_on_conflict_insert() -> None:
    """TagRepository and NotebookMappingRepository must use INSERT ... ON CONFLICT DO NOTHING."""
    session = MagicMock()
    exec_result = MagicMock()
    exec_result.scalar_one_or_none.return_value = MagicMock(id=uuid.uuid4())
    exec_result.scalar_one.return_value = MagicMock(id=uuid.uuid4())
    session.execute = AsyncMock(return_value=exec_result)
    session.flush = AsyncMock()
    session.bind = None

    tag_repo = TagRepository(session)
    await tag_repo.get_or_create_tag(user_id=uuid.uuid4(), name="Midterm")
    first_sql = str(session.execute.await_args_list[0].args[0])
    assert "ON CONFLICT" in first_sql.upper()

    session.execute.reset_mock()
    await tag_repo.tag_document(user_id=uuid.uuid4(), document_id=uuid.uuid4(), tag_id=uuid.uuid4())
    tag_doc_sql = str(session.execute.await_args_list[0].args[0])
    assert "ON CONFLICT" in tag_doc_sql.upper()

    session.execute.reset_mock()
    nb_repo = NotebookMappingRepository(session)
    await nb_repo.get_or_create(course_id=uuid.uuid4(), user_id=uuid.uuid4())
    nb_sql = str(session.execute.await_args_list[0].args[0])
    assert "ON CONFLICT" in nb_sql.upper()
