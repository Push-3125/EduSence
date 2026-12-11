"""Regression tests for P3.5 [H11]: Short-lived ingestion transactions and idempotent micro-batch retries."""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.config import settings
from app.services.document_service import DocumentIngestionError, DocumentService


@pytest.mark.asyncio
async def test_p3_5_commits_after_claim_and_each_micro_batch_without_duplicate_chunks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Claim commits before download; each embedding batch commits; retry does not duplicate chunks."""
    monkeypatch.setattr(settings, "embedding_upsert_batch_size", 2)

    user_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    events: list[str] = []
    committed_progress: list[int] = []
    chunks_store: dict[int, dict[str, object]] = {}

    doc = SimpleNamespace(
        id=doc_id,
        user_id=user_id,
        status="pending",
        storage_object_key="docs/test.pdf",
        file_type="application/pdf",
        original_file_name="test.pdf",
        title="Test",
        total_chunks=0,
        chunks_processed=0,
    )

    session = MagicMock()

    async def _commit() -> None:
        events.append(f"commit:{doc.status}:{doc.chunks_processed}")
        committed_progress.append(doc.chunks_processed)

    session.commit = AsyncMock(side_effect=_commit)
    session.rollback = AsyncMock()

    doc_repo = MagicMock()
    doc_repo.session = session
    doc_repo.get_by_id_and_user = AsyncMock(return_value=doc)
    doc_repo.get_by_id = AsyncMock(return_value=doc)

    async def _claim(**_kw: object) -> SimpleNamespace:
        doc.status = "processing"
        events.append("claim")
        return doc

    async def _set_total(*, document_id: uuid.UUID, total_chunks: int) -> None:
        doc.total_chunks = total_chunks
        doc.chunks_processed = 0
        events.append(f"set_total:{total_chunks}")

    async def _inc(*, document_id: uuid.UUID, delta: int) -> None:
        doc.chunks_processed += delta
        events.append(f"inc:{doc.chunks_processed}")

    async def _update(target: SimpleNamespace, **fields: object) -> SimpleNamespace:
        for k, v in fields.items():
            setattr(target, k, v)
        return target

    doc_repo.claim_for_processing = AsyncMock(side_effect=_claim)
    doc_repo.set_total_chunks = AsyncMock(side_effect=_set_total)
    doc_repo.increment_chunks_processed = AsyncMock(side_effect=_inc)
    doc_repo.update = AsyncMock(side_effect=_update)

    chunk_repo = MagicMock()
    chunk_repo.session = session

    async def _upsert(*, document_id: uuid.UUID, chunks_data: list[dict[str, object]]) -> None:
        for row in chunks_data:
            chunks_store[int(row["chunk_index"])] = row  # type: ignore[arg-type]

    async def _count_null_embeddings(_document_id: uuid.UUID) -> int:
        return sum(1 for row in chunks_store.values() if row.get("embedding") is None)

    chunk_repo.upsert_chunks = AsyncMock(side_effect=_upsert)
    chunk_repo.delete_chunks_above_index = AsyncMock()
    chunk_repo.delete_chunks_by_document = AsyncMock()
    chunk_repo.count_null_embedding_chunks = AsyncMock(side_effect=_count_null_embeddings)

    storage = MagicMock()

    def _download(key: str) -> bytes:
        events.append("download")
        return b"%PDF-1.4 fake"

    storage.download_file = MagicMock(side_effect=_download)

    extraction = MagicMock()
    extraction.extract = MagicMock(
        return_value=SimpleNamespace(full_text="Chunk content", total_pages=3, is_scanned_pdf=False)
    )
    extraction.extract_text = extraction.extract

    fake_chunks = [
        SimpleNamespace(chunk_index=i, content=f"Chunk {i}", page_number=1, token_count=10)
        for i in range(5)
    ]
    chunking = MagicMock()
    chunking.chunk_document = MagicMock(return_value=fake_chunks)

    call_no = 0

    async def _aembed_fail_once(texts: list[str]) -> list[list[float]]:
        nonlocal call_no
        call_no += 1
        if call_no == 2:
            raise RuntimeError("transient embedding hiccup")
        return [[0.1] * 384 for _ in texts]

    embed_adapter = MagicMock()
    embed_adapter.model = "intfloat/multilingual-e5-small"
    embed_adapter.dimension = 384
    embed_adapter.aembed_batch = AsyncMock(side_effect=_aembed_fail_once)

    service = DocumentService(
        document_repo=doc_repo,
        course_repo=MagicMock(),
        storage_client=storage,
        chunk_repo=chunk_repo,
        embedding_adapter=embed_adapter,
        extraction_service=extraction,
        chunking_service=chunking,
    )

    # First run fails mid-way on batch 2 after batch 1 already committed
    with pytest.raises(DocumentIngestionError, match="transient embedding hiccup"):
        await service.process_document_ingestion(document_id=doc_id, user_id=user_id, raise_on_error=True)

    # Verify claim committed BEFORE download ran
    assert events.index("commit:processing:0") < events.index("download")
    # Verify batch 1 progress (2 chunks) was committed before batch 2 failed
    assert 2 in committed_progress

    # Second run (retry): succeeds cleanly and produces exactly 5 unique chunks (no duplicates)
    doc.status = "pending"
    events.clear()
    committed_progress.clear()
    result = await service.process_document_ingestion(document_id=doc_id, user_id=user_id, raise_on_error=True)
    assert result.status == "embedded"
    assert len(chunks_store) == 5
    # External reader saw progressive increments: 0 -> 2 -> 4 -> 5
    assert [2, 4, 5] == [p for p in committed_progress if p > 0][:3]
