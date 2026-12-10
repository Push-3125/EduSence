"""Regression tests for R-7: deferred Question.question_embedding must still resolve citations in rationale."""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.models.question import Question
from app.repositories.question_repo import QuestionRepository
from app.services.grading_service import GradingService


@pytest.mark.asyncio
async def test_r7_build_question_rationale_loads_deferred_question_embedding_for_vector_citation() -> None:
    """R-7: Even when Question.question_embedding is deferred/unloaded, vector chunk citation must still run."""
    q_id = uuid.uuid4()
    user_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    course_id = uuid.uuid4()

    # Build a Question ORM object and simulate SQLAlchemy defer(Question.question_embedding)
    q = Question(
        id=q_id,
        question_bank_id=uuid.uuid4(),
        course_id=course_id,
        question_type="multiple_choice",
        content="What is CMMI Level 3?",
        explanation="Defined process level.",
        correct_answer="A",
    )
    bank = SimpleNamespace(
        id=q.question_bank_id,
        user_id=user_id,
        document_id=doc_id,
        course_id=course_id,
        chapter_name="Chapter 1",
    )

    fake_session = MagicMock()
    embedding_vec = [0.25] * 384

    # Mock execute so QuestionRepository.get_question_embeddings_map returns [(q_id, embedding_vec)]
    emb_result = MagicMock()
    emb_result.all.return_value = [(q_id, embedding_vec)]
    fake_session.execute = AsyncMock(return_value=emb_result)

    practice_repo = MagicMock()
    practice_repo.session = fake_session
    question_repo = QuestionRepository(fake_session)

    svc = GradingService(
        practice_repo=practice_repo,
        question_repo=question_repo,
        gemini_adapter=MagicMock(),
        quota_service=MagicMock(),
        usage_logger=MagicMock(),
        sanitizer=MagicMock(),
    )

    fake_state = SimpleNamespace(unloaded={"question_embedding"})
    find_nearest_mock = AsyncMock(
        return_value=("chapter1_spqm.pdf", 12, "CMMI Level 3 is the Defined maturity level.")
    )

    with (
        patch("sqlalchemy.inspect", return_value=fake_state),
        patch(
            "app.services.grading_service.DocumentChunkRepository.find_nearest_chunk_for_question",
            new=find_nearest_mock,
        ),
    ):
        rationale = await svc._build_question_rationale(
            q=q,
            bank=bank,  # type: ignore[arg-type]
            user_id=user_id,
        )

    find_nearest_mock.assert_awaited_once()
    assert "chapter1_spqm.pdf" in rationale
    assert "Trang 12" in rationale
    assert "CMMI Level 3 is the Defined maturity level." in rationale


@pytest.mark.asyncio
async def test_r7_question_repo_batch_loads_embeddings_in_one_query() -> None:
    """R-7: QuestionRepository.get_question_embeddings_map fetches embeddings in 1 batch IN query."""
    q1, q2 = uuid.uuid4(), uuid.uuid4()
    v1, v2 = [0.1] * 384, [0.2] * 384
    mock_session = MagicMock()
    res = MagicMock()
    res.all.return_value = [(q1, v1), (q2, v2)]
    mock_session.execute = AsyncMock(return_value=res)

    repo = QuestionRepository(mock_session)
    loaded = await repo.get_question_embeddings_map([q1, q2])

    assert mock_session.execute.await_count == 1
    assert loaded == {q1: v1, q2: v2}
