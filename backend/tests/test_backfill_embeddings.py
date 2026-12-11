"""Unit tests for backend/scripts/backfill_embeddings.py."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, cast

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.providers.embedding_adapter import EmbeddingAdapter
from scripts.backfill_embeddings import backfill_embeddings, main


@dataclass
class _FakeDoc:
    id: uuid.UUID
    status: str = "embedded"
    embedding_model: str | None = None
    embedding_dimension: int | None = None


@dataclass
class _FakeChunk:
    id: uuid.UUID
    document_id: uuid.UUID
    chunk_index: int
    content: str
    embedding: list[float] | None = None


@dataclass
class _FakeQuestion:
    id: uuid.UUID
    content: str
    question_embedding: list[float] | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))


class _FakeScalarResult:
    def __init__(self, items: list[Any]) -> None:
        self._items = items

    def all(self) -> list[Any]:
        return list(self._items)


class _FakeExecuteResult:
    def __init__(self, items: list[Any] | None = None, scalar_val: Any = None, rowcount: int = 0) -> None:
        self._items = items or []
        self._scalar_val = scalar_val
        self.rowcount = rowcount

    def scalar_one(self) -> Any:
        return self._scalar_val

    def scalars(self) -> _FakeScalarResult:
        return _FakeScalarResult(self._items)


class _InMemoryBackfillDB:
    """Minimal in-memory store mimicking SQLAlchemy queries executed by backfill_embeddings."""

    def __init__(
        self,
        docs: list[_FakeDoc],
        chunks: list[_FakeChunk],
        questions: list[_FakeQuestion],
    ) -> None:
        self.docs = {d.id: d for d in docs}
        self.chunks = list(chunks)
        self.questions = list(questions)
        self.commit_count = 0

    def session_factory(self) -> async_sessionmaker[AsyncSession]:
        db = self

        class _Session:
            async def __aenter__(self) -> _Session:
                return self

            async def __aexit__(self, *_exc: object) -> None:
                return None

            async def commit(self) -> None:
                db.commit_count += 1

            async def execute(self, stmt: Any) -> _FakeExecuteResult:
                sql = str(stmt)
                compiled = stmt.compile()
                params = compiled.params

                # UPDATE documents SET embedding_model=..., embedding_dimension=...
                if sql.lstrip().upper().startswith("UPDATE DOCUMENTS"):
                    target_ids: set[uuid.UUID] = set()
                    for k, v in params.items():
                        if "id" in k and isinstance(v, (list, tuple, set)):
                            target_ids.update(v)
                    model_val = params.get("embedding_model")
                    dim_val = params.get("embedding_dimension")
                    updated = 0
                    for doc_id in target_ids:
                        doc = db.docs.get(doc_id)
                        if doc and doc.status == "embedded":
                            doc.embedding_model = model_val
                            doc.embedding_dimension = dim_val
                            updated += 1
                    return _FakeExecuteResult(rowcount=updated)

                # COUNT queries
                if "count(" in sql.lower():
                    if "distinct(documents.id)" in sql.lower():
                        doc_ids = {
                            c.document_id
                            for c in db.chunks
                            if c.embedding is None and db.docs[c.document_id].status == "embedded"
                        }
                        return _FakeExecuteResult(scalar_val=len(doc_ids))
                    if "document_chunks.id" in sql.lower():
                        cnt = sum(
                            1
                            for c in db.chunks
                            if c.embedding is None and db.docs[c.document_id].status == "embedded"
                        )
                        return _FakeExecuteResult(scalar_val=cnt)
                    if "questions.id" in sql.lower():
                        cnt = sum(1 for q in db.questions if q.question_embedding is None)
                        return _FakeExecuteResult(scalar_val=cnt)

                # DISTINCT document_chunks.document_id still missing
                if "distinct(document_chunks.document_id)" in sql.lower():
                    candidate_ids: set[uuid.UUID] = set()
                    for k, v in params.items():
                        if "document_id" in k and isinstance(v, (list, tuple, set)):
                            candidate_ids.update(v)
                    missing = [
                        c.document_id
                        for c in db.chunks
                        if c.document_id in candidate_ids and c.embedding is None
                    ]
                    return _FakeExecuteResult(items=list(set(missing)))

                # SELECT documents.id for missing metadata
                if "FROM documents" in sql and "EXISTS" in sql:
                    ids = []
                    for d in db.docs.values():
                        if d.status == "embedded" and (
                            d.embedding_model is None or d.embedding_dimension is None
                        ):
                            has_vec = any(
                                c.document_id == d.id and c.embedding is not None
                                for c in db.chunks
                            )
                            if has_vec:
                                ids.append(d.id)
                    return _FakeExecuteResult(items=ids)

                # SELECT document_chunks batch
                if "FROM document_chunks" in sql:
                    limit_val = next(
                        (v for k, v in params.items() if "param" in k and isinstance(v, int)),
                        None,
                    )
                    chunk_rows = [
                        c
                        for c in db.chunks
                        if c.embedding is None and db.docs[c.document_id].status == "embedded"
                    ]
                    chunk_rows.sort(key=lambda c: (str(c.document_id), c.chunk_index, str(c.id)))
                    if limit_val is not None:
                        chunk_rows = chunk_rows[:limit_val]
                    return _FakeExecuteResult(items=chunk_rows)

                # SELECT questions batch
                if "FROM questions" in sql:
                    limit_val = next(
                        (v for k, v in params.items() if "param" in k and isinstance(v, int)),
                        None,
                    )
                    excluded: set[uuid.UUID] = set()
                    for k, v in params.items():
                        if "id" in k and isinstance(v, (list, tuple, set)):
                            excluded.update(v)
                    q_rows = [
                        q
                        for q in db.questions
                        if q.question_embedding is None and q.id not in excluded
                    ]
                    q_rows.sort(key=lambda q: (q.created_at, str(q.id)))
                    if limit_val is not None:
                        q_rows = q_rows[:limit_val]
                    return _FakeExecuteResult(items=q_rows)

                raise AssertionError(f"Unhandled SQL in test double: {sql}")

        factory: Callable[[], Any] = lambda: _Session()  # noqa: E731
        return cast(async_sessionmaker[AsyncSession], factory)


class _CountingEmbeddingAdapter(EmbeddingAdapter):
    def __init__(self) -> None:
        super().__init__(
            provider="local_dense",
            model="intfloat/multilingual-e5-small",
            dimension=384,
            test_mode=True,
        )
        self.batch_calls: int = 0

    async def aembed_batch(
        self,
        texts: list[str],
        *,
        input_type: Any = "passage",
    ) -> list[list[float]]:
        self.batch_calls += 1
        return await super().aembed_batch(texts, input_type=input_type)


@pytest.mark.asyncio
async def test_backfill_dry_run_does_not_mutate_db() -> None:
    doc = _FakeDoc(id=uuid.uuid4(), status="embedded")
    pending_doc = _FakeDoc(id=uuid.uuid4(), status="pending")
    chunks = [
        _FakeChunk(id=uuid.uuid4(), document_id=doc.id, chunk_index=0, content="Chunk 0"),
        _FakeChunk(id=uuid.uuid4(), document_id=doc.id, chunk_index=1, content="Chunk 1"),
        _FakeChunk(id=uuid.uuid4(), document_id=pending_doc.id, chunk_index=0, content="Skip me"),
    ]
    questions = [
        _FakeQuestion(id=uuid.uuid4(), content="What is pgvector?"),
    ]
    db = _InMemoryBackfillDB([doc, pending_doc], chunks, questions)
    adapter = _CountingEmbeddingAdapter()

    summary = await backfill_embeddings(
        dry_run=True,
        session_factory=db.session_factory(),
        embedding_adapter=adapter,
    )

    assert summary.dry_run is True
    assert summary.pending_documents == 1
    assert summary.pending_chunks == 2
    assert summary.pending_questions == 1
    assert summary.chunks_backfilled == 0
    assert summary.questions_backfilled == 0
    assert adapter.batch_calls == 0
    assert db.commit_count == 0
    assert chunks[0].embedding is None
    assert doc.embedding_model is None


@pytest.mark.asyncio
async def test_backfill_limit_partial_doc_then_complete_and_idempotent() -> None:
    doc = _FakeDoc(id=uuid.uuid4(), status="embedded")
    chunks = [
        _FakeChunk(id=uuid.uuid4(), document_id=doc.id, chunk_index=i, content=f"Chunk text {i}")
        for i in range(5)
    ]
    questions = [
        _FakeQuestion(id=uuid.uuid4(), content=f"Question {i}?")
        for i in range(4)
    ]
    db = _InMemoryBackfillDB([doc], chunks, questions)
    adapter = _CountingEmbeddingAdapter()

    # Pass 1: --limit 2 with batch_size=2 -> 2 chunks, 2 questions; doc NOT stamped yet (3 chunks left)
    s1 = await backfill_embeddings(
        limit=2,
        batch_size=2,
        session_factory=db.session_factory(),
        embedding_adapter=adapter,
    )
    assert s1.chunks_backfilled == 2
    assert s1.questions_backfilled == 2
    assert s1.documents_metadata_updated == 0
    assert doc.embedding_model is None
    assert doc.embedding_dimension is None

    # Pass 2: finish remaining 3 chunks (2 batches: 2 + 1) and 2 questions (1 batch)
    s2 = await backfill_embeddings(
        batch_size=2,
        session_factory=db.session_factory(),
        embedding_adapter=adapter,
    )
    assert s2.chunks_backfilled == 3
    assert s2.questions_backfilled == 2
    assert s2.documents_metadata_updated == 1
    assert doc.embedding_model == "intfloat/multilingual-e5-small"
    assert doc.embedding_dimension == 384
    assert all(c.embedding is not None and len(c.embedding) == 384 for c in chunks)
    assert all(q.question_embedding is not None and len(q.question_embedding) == 384 for q in questions)

    # Pass 3: idempotent re-run does zero work
    calls_before = adapter.batch_calls
    commits_before = db.commit_count
    s3 = await backfill_embeddings(
        batch_size=2,
        session_factory=db.session_factory(),
        embedding_adapter=adapter,
    )
    assert s3.pending_chunks == 0
    assert s3.pending_questions == 0
    assert s3.chunks_backfilled == 0
    assert s3.questions_backfilled == 0
    assert s3.documents_metadata_updated == 0
    assert adapter.batch_calls == calls_before
    assert db.commit_count == commits_before


def test_cli_rejects_non_positive_limit() -> None:
    assert main(["--limit", "0", "--dry-run"]) == 2
    assert main(["--limit", "-5", "--dry-run"]) == 2


@pytest.mark.asyncio
async def test_document_ingestion_refuses_embedded_when_embedding_batch_incomplete() -> None:
    from unittest.mock import AsyncMock, MagicMock

    from app.services.document_service import DocumentService
    from app.services.extraction_service import ExtractedDocument, ExtractedPage

    doc_id = uuid.uuid4()
    user_id = uuid.uuid4()
    fake_doc = MagicMock()
    fake_doc.id = doc_id
    fake_doc.user_id = user_id
    fake_doc.status = "processing"
    fake_doc.file_type = "txt"
    fake_doc.storage_object_key = "docs/test.txt"
    fake_doc.object_key = "docs/test.txt"
    fake_doc.original_file_name = "test.txt"
    fake_doc.total_chunks = 0
    fake_doc.chunks_processed = 0

    doc_repo = MagicMock()
    doc_repo.session = None
    doc_repo.get_by_id = AsyncMock(return_value=fake_doc)
    doc_repo.get_by_id_and_user = AsyncMock(return_value=fake_doc)
    doc_repo.claim_for_processing = AsyncMock(return_value=fake_doc)
    update_calls: list[dict[str, Any]] = []

    async def _fake_update(_doc: Any, **kwargs: Any) -> Any:
        update_calls.append(kwargs)
        for k, v in kwargs.items():
            setattr(fake_doc, k, v)
        return fake_doc

    doc_repo.update = AsyncMock(side_effect=_fake_update)

    storage = MagicMock()
    storage.download_file = MagicMock(
        return_value=b"A sufficiently long sample document text for chunking."
    )

    chunk_repo = MagicMock()
    chunk_repo.session = None
    chunk_repo.delete_chunks_by_document = AsyncMock(return_value=0)
    chunk_repo.create_chunks = AsyncMock(return_value=[])

    sample_text = "Sample extracted document text for embedding test."
    extraction = MagicMock()
    extraction.extract = MagicMock(
        return_value=ExtractedDocument(
            pages=[ExtractedPage(page_number=1, text=sample_text)],
            total_pages=1,
            full_text=sample_text,
            file_type="txt",
            is_scanned_pdf=False,
        )
    )

    bad_adapter = MagicMock()
    bad_adapter.model = "intfloat/multilingual-e5-small"
    bad_adapter.dimension = 384
    bad_adapter.aembed_batch = AsyncMock(return_value=[None])

    svc = DocumentService(
        document_repo=doc_repo,
        course_repo=MagicMock(),
        storage_client=storage,
        chunk_repo=chunk_repo,
        embedding_adapter=bad_adapter,
        extraction_service=extraction,
    )
    result = await svc.process_document_ingestion(document_id=doc_id, user_id=user_id)

    assert result.status == "failed"
    assert not any(call.get("status") == "embedded" for call in update_calls)


@pytest.mark.asyncio
async def test_add_question_computes_question_embedding() -> None:
    from unittest.mock import AsyncMock, MagicMock

    from app.services.question_generation_service import QuestionGenerationService

    user_id = uuid.uuid4()
    bank_id = uuid.uuid4()
    course_id = uuid.uuid4()

    fake_bank = MagicMock()
    fake_bank.id = bank_id
    fake_bank.course_id = course_id

    captured_payloads: list[list[dict[str, Any]]] = []
    created_q = MagicMock()
    created_q.id = uuid.uuid4()
    created_q.question_bank_id = bank_id
    created_q.course_id = course_id
    created_q.chapter_id = None
    created_q.question_type = "short_answer"
    created_q.content = "Define ACID properties in PostgreSQL."
    created_q.options = None
    created_q.correct_answer = "Atomicity, Consistency, Isolation, Durability"
    created_q.explanation = None
    created_q.difficulty = "medium"
    created_q.taxonomy_level = "comprehension"
    created_q.chapter_index = None
    created_q.chapter_name = None
    created_q.clo_ids = []
    created_q.accepted_synonyms = []
    created_q.source_chunk_id = None
    created_q.source_citation = None
    created_q.usage_count = 0
    created_q.created_at = datetime.now(UTC)

    q_repo = MagicMock()
    q_repo.get_bank = AsyncMock(return_value=fake_bank)

    async def _capture_add(*, bank_id: uuid.UUID, questions_data: list[dict[str, Any]]) -> list[Any]:
        captured_payloads.append(questions_data)
        return [created_q]

    q_repo.add_questions = AsyncMock(side_effect=_capture_add)

    adapter = _CountingEmbeddingAdapter()
    svc = QuestionGenerationService(
        question_repo=q_repo,
        document_repo=MagicMock(),
        chunk_repo=MagicMock(),
        gemini_adapter=MagicMock(),
        usage_logger=MagicMock(),
        quota_service=MagicMock(),
        sanitizer=MagicMock(),
        embedding_adapter=adapter,
    )

    await svc.add_question(
        user_id=user_id,
        bank_id=bank_id,
        question_type="short_answer",
        content="Define ACID properties in PostgreSQL.",
        correct_answer="Atomicity, Consistency, Isolation, Durability",
    )

    assert len(captured_payloads) == 1
    payload = captured_payloads[0][0]
    assert "question_embedding" in payload
    assert isinstance(payload["question_embedding"], list)
    assert len(payload["question_embedding"]) == 384

