"""Tests for P5.5 [M5]: batch upserts (CLO/Weakness) and IN-clause batch queries eliminating N+1."""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.repositories.chunk_repo import DocumentChunkRepository
from app.repositories.clo_repo import CLORepository
from app.repositories.payment_repo import PaymentRepository
from app.repositories.weakness_repo import WeaknessRepository


@pytest.mark.asyncio
async def test_clo_upsert_bulk_executes_single_batch_insert() -> None:
    """Upserting 5 CLOs must execute 1 batch pg_insert, not 5 loop queries."""
    session = MagicMock()
    res_mock = MagicMock()
    res_mock.scalars.return_value.all.return_value = []
    session.execute = AsyncMock(return_value=res_mock)
    session.flush = AsyncMock()

    repo = CLORepository(session)
    await repo.upsert_bulk(
        course_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        items=[{"code": f"CLO{i}", "description": f"Outcome {i}"} for i in range(1, 6)],
    )
    assert session.execute.await_count == 1


@pytest.mark.asyncio
async def test_weakness_upsert_course_profiles_executes_single_batch_insert() -> None:
    """Upserting 5 weakness profiles (with a duplicate key) must run 1 batch pg_insert."""
    session = MagicMock()
    upsert_res = MagicMock()
    upsert_res.scalars.return_value.all.return_value = []
    list_res = MagicMock()
    list_res.scalars.return_value.all.return_value = []
    session.execute = AsyncMock(side_effect=[upsert_res, list_res])
    session.flush = AsyncMock()

    repo = WeaknessRepository(session)
    ch1 = uuid.uuid4()
    rows = [
        {"chapter_id": ch1, "clo_id": None, "weighted_score": 0.4, "questions_answered": 2, "is_weak": True},
        # Duplicate scope key should be deduplicated before multi-row ON CONFLICT DO UPDATE
        {"chapter_id": ch1, "clo_id": None, "weighted_score": 0.6, "questions_answered": 3, "is_weak": False},
        {"chapter_id": uuid.uuid4(), "clo_id": None, "weighted_score": 0.8, "questions_answered": 5, "is_weak": False},
    ]
    await repo.upsert_course_profiles(
        user_id=uuid.uuid4(),
        course_id=uuid.uuid4(),
        rows=rows,
    )
    # 1 batch upsert + 1 list_profiles for pruning (0 delete because existing is empty)
    assert session.execute.await_count == 2


@pytest.mark.asyncio
async def test_batch_in_queries_for_chunks_and_payments_execute_once() -> None:
    """Batch IN queries for document chunks, chapter chunks, and payment references execute 1 query each."""
    session = MagicMock()
    res_mock = MagicMock()
    res_mock.scalars.return_value.all.return_value = []
    session.execute = AsyncMock(return_value=res_mock)

    chunk_repo = DocumentChunkRepository(session)
    d_ids = [uuid.uuid4(), uuid.uuid4(), uuid.uuid4()]
    out_docs = await chunk_repo.get_text_chunks_by_documents(d_ids)
    assert set(out_docs.keys()) == set(d_ids)
    assert session.execute.await_count == 1

    c_ids = [uuid.uuid4(), uuid.uuid4()]
    out_ch = await chunk_repo.get_text_chunks_by_chapters(uuid.uuid4(), c_ids)
    assert set(out_ch.keys()) == set(c_ids)
    assert session.execute.await_count == 2

    pay_repo = PaymentRepository(session)
    out_pay = await pay_repo.get_transactions_by_references(["REF1", "REF2", "REF1"])
    assert out_pay == {}
    assert session.execute.await_count == 3
