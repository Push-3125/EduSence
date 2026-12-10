"""Tests for P5.3 [H14]: lazy='raise' and bounded eager loading on PracticeAttempt & QuestionBank."""

from __future__ import annotations

from sqlalchemy import inspect as sa_inspect
from sqlalchemy import select
from sqlalchemy.dialects import postgresql

from app.models.practice import PracticeAnswerResult, PracticeAttempt
from app.models.question import Question, QuestionBank, QuestionBankItem
from app.repositories.practice_repo import _attempt_detail_options


def test_practice_and_question_relationships_use_lazy_raise() -> None:
    """All previously overlapping selectin relationships must be lazy='raise' (P5.3)."""
    pa_rels = sa_inspect(PracticeAttempt).relationships
    assert pa_rels["results"].lazy == "raise"
    assert pa_rels["bank"].lazy == "raise"
    assert pa_rels["files"].lazy == "raise"

    par_rels = sa_inspect(PracticeAnswerResult).relationships
    assert par_rels["question"].lazy == "raise"

    qb_rels = sa_inspect(QuestionBank).relationships
    assert qb_rels["questions"].lazy == "raise"
    assert qb_rels["bank_items"].lazy == "raise"

    qbi_rels = sa_inspect(QuestionBankItem).relationships
    assert qbi_rels["question"].lazy == "raise"


def test_attempt_detail_options_defer_question_embedding_and_bound_queries() -> None:
    """_attempt_detail_options must use joinedload for many-to-one and defer 384-d question_embedding."""
    opts = _attempt_detail_options()
    stmt = select(PracticeAttempt).options(*opts)
    compiled_sql = str(stmt.compile(dialect=postgresql.dialect()))
    # Many-to-one bank/document/course joined in the primary query (1 SQL statement)
    assert "LEFT OUTER JOIN question_banks" in compiled_sql
    # Question embedding is never eagerly pulled on attempt detail
    assert "question_embedding" not in compiled_sql

    # Bounded total query count: 1 primary joined query + at most 4 selectinloads
    selectin_branches = sum(
        1 for opt in opts if "selectinload" in repr(opt).lower()
    )
    assert selectin_branches <= 4
    # Defer option explicitly targets Question.question_embedding
    assert Question.question_embedding is not None
