"""TDD unit tests for backend/scripts/rechunk_documents.py and backend/.dockerignore."""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.services.extraction_service import ExtractedDocument, ExtractedPage
from scripts.rechunk_documents import RechunkSummary, rechunk_documents


@dataclass
class _FakeDocument:
    id: uuid.UUID
    storage_object_key: str
    file_type: str = "text/plain"
    original_file_name: str = "lecture.txt"
    status: str = "embedded"
    page_count: int | None = 1
    total_chunks: int = 1
    chunks_processed: int = 1
    embedding_model: str | None = "intfloat/multilingual-e5-small"
    embedding_dimension: int | None = 384
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass
class _FakeChunkRow:
    id: uuid.UUID
    document_id: uuid.UUID
    chunk_index: int
    content: str
    page_number: int | None = 1
    token_count: int | None = 900
    embedding: list[float] | None = field(default_factory=lambda: [0.1] * 384)


class _TransactionalStore:
    """Minimal transactional in-memory store testing commit/rollback atomicity."""

    def __init__(self, docs: list[_FakeDocument], chunks: list[_FakeChunkRow]) -> None:
        self.docs = {d.id: d for d in docs}
        self.chunks: dict[tuple[uuid.UUID, int], _FakeChunkRow] = {
            (c.document_id, c.chunk_index): c for c in chunks
        }
        self.tx_commits = 0
        self.tx_rollbacks = 0
        self.fail_on_upsert = False

    def snapshot_chunks(self, doc_id: uuid.UUID) -> list[_FakeChunkRow]:
        return sorted(
            [c for (did, _), c in self.chunks.items() if did == doc_id],
            key=lambda c: c.chunk_index,
        )

    def make_session_factory(self) -> async_sessionmaker[AsyncSession]:
        store = self

        class _TxContext:
            def __init__(self, sess: _FakeSession) -> None:
                self._sess = sess
                self._docs_backup: dict[uuid.UUID, _FakeDocument] = {}
                self._chunks_backup: dict[tuple[uuid.UUID, int], _FakeChunkRow] = {}

            async def __aenter__(self) -> _TxContext:
                self._docs_backup = {
                    k: _FakeDocument(**vars(v)) for k, v in store.docs.items()
                }
                self._chunks_backup = {
                    k: _FakeChunkRow(**vars(v)) for k, v in store.chunks.items()
                }
                return self

            async def __aexit__(self, exc_type: object, _exc: object, _tb: object) -> None:
                if exc_type is not None:
                    store.docs = self._docs_backup
                    store.chunks = self._chunks_backup
                    store.tx_rollbacks += 1
                else:
                    store.tx_commits += 1

        class _FakeSession:
            async def __aenter__(self) -> _FakeSession:
                return self

            async def __aexit__(self, *_exc: object) -> None:
                return None

            def begin(self) -> _TxContext:
                return _TxContext(self)

            async def flush(self) -> None:
                return None

            async def execute(self, stmt: object, *_args: object, **_kwargs: object) -> SimpleNamespace:
                sql = str(stmt).strip().upper()
                params = stmt.compile().params  # type: ignore[attr-defined]
                if sql.startswith("SELECT DOCUMENTS"):
                    rows = [d for d in store.docs.values() if d.status == "embedded"]
                    for k, v in params.items():
                        if k == "id_1" and isinstance(v, uuid.UUID):
                            rows = [d for d in rows if d.id == v]
                    rows.sort(key=lambda d: (d.created_at, d.id))
                    for k, v in params.items():
                        if k == "param_1" and isinstance(v, int):
                            rows = rows[:v]
                    return SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: rows))

                if sql.startswith("SELECT DOCUMENT_CHUNKS"):
                    doc_id = next(v for v in params.values() if isinstance(v, uuid.UUID))
                    crows = store.snapshot_chunks(doc_id)
                    return SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: crows))

                if sql.startswith("UPDATE DOCUMENTS"):
                    doc_id = next(v for v in params.values() if isinstance(v, uuid.UUID))
                    doc = store.docs[doc_id]
                    for field_name in (
                        "total_chunks",
                        "chunks_processed",
                        "page_count",
                        "embedding_model",
                        "embedding_dimension",
                    ):
                        if field_name in params:
                            setattr(doc, field_name, params[field_name])
                    return SimpleNamespace(rowcount=1)

                raise AssertionError(f"Unexpected SQL in test store: {sql}")

        return _FakeSession  # type: ignore[return-value]

    def apply_atomic_replace(
        self,
        *,
        doc_id: uuid.UUID,
        new_rows: list[dict[str, object]],
    ) -> None:
        if self.fail_on_upsert:
            raise RuntimeError("Simulated DB failure during atomic chunk replacement")
        for row in new_rows:
            idx = int(row["chunk_index"])  # type: ignore[arg-type]
            key = (doc_id, idx)
            existing = self.chunks.get(key)
            self.chunks[key] = _FakeChunkRow(
                id=existing.id if existing else uuid.uuid4(),
                document_id=doc_id,
                chunk_index=idx,
                content=str(row["content"]),
                page_number=int(row["page_number"]) if row.get("page_number") is not None else None,  # type: ignore[arg-type]
                token_count=int(row["token_count"]) if row.get("token_count") is not None else None,  # type: ignore[arg-type]
                embedding=list(row["embedding"]),  # type: ignore[arg-type]
            )
        to_delete = [k for k in self.chunks if k[0] == doc_id and k[1] >= len(new_rows)]
        for k in to_delete:
            del self.chunks[k]


def _make_extracted_vn() -> ExtractedDocument:
    sentence = (
        "Tư tưởng Hồ Chí Minh là nền tảng tư tưởng và kim chỉ nam cho hành động của Đảng ta. "
    )
    page_text = (sentence * 25).strip()
    return ExtractedDocument(
        pages=[ExtractedPage(page_number=1, text=page_text)],
        total_pages=5,
        full_text=page_text,
        file_type="application/pdf",
    )


def test_rechunk_dry_run_reports_estimates_without_writes_or_embeddings() -> None:
    """--dry-run must estimate new chunks & time without calling embedder or mutating DB."""
    doc = _FakeDocument(id=uuid.uuid4(), storage_object_key="docs/pos361.pdf", total_chunks=1)
    old_chunk = _FakeChunkRow(
        id=uuid.uuid4(),
        document_id=doc.id,
        chunk_index=0,
        content="Old oversized chunk text.",
        token_count=900,
    )
    store = _TransactionalStore([doc], [old_chunk])

    embedder = SimpleNamespace(
        model="intfloat/multilingual-e5-small",
        dimension=384,
        aembed_batch=AsyncMock(side_effect=AssertionError("Must not embed during dry-run")),
    )
    storage = SimpleNamespace(download_file=lambda key: b"%PDF-dummy")
    extractor = SimpleNamespace(extract=lambda **_kw: _make_extracted_vn())

    summary: RechunkSummary = asyncio.run(
        rechunk_documents(
            dry_run=True,
            session_factory=store.make_session_factory(),
            embedding_adapter=embedder,  # type: ignore[arg-type]
            storage_client=storage,
            extraction_service=extractor,
            chunk_replacer=lambda _sess, doc_id, rows: store.apply_atomic_replace(
                doc_id=doc_id, new_rows=rows
            ),
        )
    )

    assert summary.dry_run is True
    assert summary.documents_scanned == 1
    assert summary.documents_rechunked == 0
    assert summary.old_chunks_total == 1
    assert summary.estimated_new_chunks_total >= 2
    assert summary.estimated_seconds > 0.0
    assert store.tx_commits == 0
    assert store.snapshot_chunks(doc.id)[0].content == "Old oversized chunk text."


def test_rechunk_atomic_replaces_and_is_idempotent() -> None:
    """First run atomically updates chunks & doc metadata; second run skips as up-to-date."""
    doc = _FakeDocument(id=uuid.uuid4(), storage_object_key="docs/pos361.pdf", total_chunks=1)
    old_chunk = _FakeChunkRow(
        id=uuid.uuid4(),
        document_id=doc.id,
        chunk_index=0,
        content="Old stale chunk text.",
        token_count=900,
    )
    store = _TransactionalStore([doc], [old_chunk])

    async def fake_embed(texts: list[str], **_kw: object) -> list[list[float]]:
        return [[0.25] * 384 for _ in texts]

    embed_mock = AsyncMock(side_effect=fake_embed)
    embedder = SimpleNamespace(
        model="intfloat/multilingual-e5-small",
        dimension=384,
        aembed_batch=embed_mock,
    )
    storage = SimpleNamespace(download_file=lambda key: b"%PDF-dummy")
    extractor = SimpleNamespace(extract=lambda **_kw: _make_extracted_vn())

    async def replace_fn(_sess: object, doc_id: uuid.UUID, rows: list[dict[str, object]]) -> None:
        store.apply_atomic_replace(doc_id=doc_id, new_rows=rows)

    first = asyncio.run(
        rechunk_documents(
            dry_run=False,
            session_factory=store.make_session_factory(),
            embedding_adapter=embedder,  # type: ignore[arg-type]
            storage_client=storage,
            extraction_service=extractor,
            chunk_replacer=replace_fn,
        )
    )
    assert first.documents_rechunked == 1
    assert first.documents_failed == 0
    assert first.new_chunks_total >= 2
    assert doc.total_chunks == first.new_chunks_total
    assert doc.page_count == 5
    assert store.tx_commits == 1
    assert len(store.snapshot_chunks(doc.id)) == first.new_chunks_total

    # Second run must detect identical chunks and skip with 0 embedder calls & 0 commits
    embed_mock.reset_mock()
    second = asyncio.run(
        rechunk_documents(
            dry_run=False,
            session_factory=store.make_session_factory(),
            embedding_adapter=embedder,  # type: ignore[arg-type]
            storage_client=storage,
            extraction_service=extractor,
            chunk_replacer=replace_fn,
        )
    )
    assert second.documents_rechunked == 0
    assert second.documents_skipped_up_to_date == 1
    assert embed_mock.await_count == 0
    assert store.tx_commits == 1


def test_rechunk_error_preserves_old_chunks_and_reports_failure() -> None:
    """When embedding or DB write fails, old chunks stay intact and error is reported."""
    doc_fail = _FakeDocument(id=uuid.uuid4(), storage_object_key="docs/fail.pdf", total_chunks=1)
    doc_ok = _FakeDocument(id=uuid.uuid4(), storage_object_key="docs/ok.pdf", total_chunks=1)
    c_fail = _FakeChunkRow(
        id=uuid.uuid4(), document_id=doc_fail.id, chunk_index=0, content="Original Fail Chunk", token_count=850
    )
    c_ok = _FakeChunkRow(
        id=uuid.uuid4(), document_id=doc_ok.id, chunk_index=0, content="Original OK Chunk", token_count=850
    )
    store = _TransactionalStore([doc_fail, doc_ok], [c_fail, c_ok])

    call_count = 0

    async def flaky_embed(texts: list[str], **_kw: object) -> list[list[float]]:
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            raise RuntimeError("ONNX failure on first doc")
        return [[0.5] * 384 for _ in texts]

    embedder = SimpleNamespace(
        model="intfloat/multilingual-e5-small",
        dimension=384,
        aembed_batch=AsyncMock(side_effect=flaky_embed),
    )
    storage = SimpleNamespace(download_file=lambda key: b"%PDF-dummy")
    extractor = SimpleNamespace(extract=lambda **_kw: _make_extracted_vn())

    async def replace_fn(_sess: object, doc_id: uuid.UUID, rows: list[dict[str, object]]) -> None:
        store.apply_atomic_replace(doc_id=doc_id, new_rows=rows)

    summary = asyncio.run(
        rechunk_documents(
            dry_run=False,
            session_factory=store.make_session_factory(),
            embedding_adapter=embedder,  # type: ignore[arg-type]
            storage_client=storage,
            extraction_service=extractor,
            chunk_replacer=replace_fn,
        )
    )

    assert summary.documents_failed == 1
    assert len(summary.errors) == 1
    assert str(doc_fail.id) in summary.errors[0]
    # Failed doc retains original chunk 100% untouched
    kept_fail = store.snapshot_chunks(doc_fail.id)
    assert len(kept_fail) == 1
    assert kept_fail[0].content == "Original Fail Chunk"
    assert doc_fail.total_chunks == 1
    # Subsequent doc still succeeded
    assert summary.documents_rechunked == 1
    assert len(store.snapshot_chunks(doc_ok.id)) >= 2

    # Also verify DB write failure inside transaction rolls back cleanly without 0-chunk window
    store.fail_on_upsert = True
    summary_db_fail = asyncio.run(
        rechunk_documents(
            document_id=doc_fail.id,
            dry_run=False,
            session_factory=store.make_session_factory(),
            embedding_adapter=SimpleNamespace(
                model="intfloat/multilingual-e5-small",
                dimension=384,
                aembed_batch=AsyncMock(side_effect=lambda texts, **_kw: [[0.5] * 384 for _ in texts]),
            ),  # type: ignore[arg-type]
            storage_client=storage,
            extraction_service=extractor,
            chunk_replacer=replace_fn,
        )
    )
    assert summary_db_fail.documents_failed == 1
    assert store.tx_rollbacks == 1
    assert store.snapshot_chunks(doc_fail.id)[0].content == "Original Fail Chunk"


def test_rechunk_filters_by_document_id_and_limit() -> None:
    """--document-id and --limit restrict the scanned set accurately."""
    d1 = _FakeDocument(id=uuid.uuid4(), storage_object_key="docs/1.pdf")
    d2 = _FakeDocument(id=uuid.uuid4(), storage_object_key="docs/2.pdf")
    c1 = _FakeChunkRow(id=uuid.uuid4(), document_id=d1.id, chunk_index=0, content="C1")
    c2 = _FakeChunkRow(id=uuid.uuid4(), document_id=d2.id, chunk_index=0, content="C2")
    store = _TransactionalStore([d1, d2], [c1, c2])

    embedder = SimpleNamespace(
        model="intfloat/multilingual-e5-small",
        dimension=384,
        aembed_batch=AsyncMock(return_value=[]),
    )
    storage = SimpleNamespace(download_file=lambda key: b"%PDF-dummy")
    extractor = SimpleNamespace(extract=lambda **_kw: _make_extracted_vn())

    s_limit = asyncio.run(
        rechunk_documents(
            dry_run=True,
            limit=1,
            session_factory=store.make_session_factory(),
            embedding_adapter=embedder,  # type: ignore[arg-type]
            storage_client=storage,
            extraction_service=extractor,
        )
    )
    assert s_limit.documents_scanned == 1

    s_doc = asyncio.run(
        rechunk_documents(
            dry_run=True,
            document_id=d2.id,
            session_factory=store.make_session_factory(),
            embedding_adapter=embedder,  # type: ignore[arg-type]
            storage_client=storage,
            extraction_service=extractor,
        )
    )
    assert s_doc.documents_scanned == 1
    assert s_doc.per_document[0]["document_id"] == str(d2.id)


def test_dockerignore_keeps_worker_maintenance_scripts() -> None:
    """backend/.dockerignore must whitelist backfill_embeddings.py and rechunk_documents.py."""
    dockerignore_path = Path(__file__).resolve().parents[1] / ".dockerignore"
    lines = {ln.strip() for ln in dockerignore_path.read_text(encoding="utf-8").splitlines()}
    assert "!scripts/rechunk_documents.py" in lines
    assert "!scripts/backfill_embeddings.py" in lines
