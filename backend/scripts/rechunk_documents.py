"""Idempotent, atomic document re-chunking & re-embedding script for EduSense.

Usage (inside edusense-worker container or from backend/):
    python scripts/rechunk_documents.py --dry-run
    python scripts/rechunk_documents.py --document-id <DOC_UUID>
    python scripts/rechunk_documents.py --limit 10
    python scripts/rechunk_documents.py
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# Ensure backend root is on sys.path when executed directly as `python scripts/rechunk_documents.py`
_BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.clients.storage_client import StorageClient
from app.core.config import settings
from app.core.database import async_session_factory, engine
from app.core.interfaces import EmbeddingAdapterProtocol
from app.models.chunk import DocumentChunk
from app.models.document import Document
from app.providers.embedding_adapter import get_embedding_adapter
from app.repositories.chunk_repo import DocumentChunkRepository
from app.services.chunking_service import ChunkData, ChunkingService
from app.services.extraction_service import get_extraction_service

logger = logging.getLogger("edusense.scripts.rechunk_documents")

DEFAULT_SEC_PER_CHUNK: float = 0.41
_UPSERT_SQL_BATCH_SIZE: int = 200

ChunkReplacerFn = Callable[
    [AsyncSession, uuid.UUID, list[dict[str, Any]]],
    Awaitable[None],
]


@dataclass(slots=True)
class RechunkSummary:
    """Consolidated report emitted by rechunk_documents."""

    dry_run: bool
    model: str
    dimension: int
    documents_scanned: int = 0
    documents_skipped_up_to_date: int = 0
    documents_rechunked: int = 0
    documents_failed: int = 0
    old_chunks_total: int = 0
    estimated_new_chunks_total: int = 0
    new_chunks_total: int = 0
    estimated_seconds: float = 0.0
    elapsed_seconds: float = 0.0
    errors: list[str] = field(default_factory=list)
    per_document: list[dict[str, Any]] = field(default_factory=list)


async def _default_atomic_chunk_replacer(
    session: AsyncSession,
    document_id: uuid.UUID,
    chunks_data: list[dict[str, Any]],
) -> None:
    """Create/upsert all new chunks first, then prune stale trailing indices in same transaction."""
    repo = DocumentChunkRepository(session)
    for start in range(0, len(chunks_data), _UPSERT_SQL_BATCH_SIZE):
        await repo.create_chunks(
            document_id=document_id,
            chunks_data=chunks_data[start : start + _UPSERT_SQL_BATCH_SIZE],
        )
    await repo.delete_chunks_above_index(
        document_id=document_id,
        max_exclusive_index=len(chunks_data),
    )


def _chunks_match_existing(
    existing_chunks: list[Any],
    new_chunks: list[ChunkData],
    *,
    doc: Any,
    target_pages: int,
    target_model: str,
    target_dim: int,
) -> bool:
    """Return True only when existing DB chunks, embeddings, and doc metadata already match."""
    if len(existing_chunks) != len(new_chunks):
        return False
    if int(getattr(doc, "total_chunks", 0) or 0) != len(new_chunks):
        return False
    if int(getattr(doc, "page_count", 0) or 0) != target_pages:
        return False
    if getattr(doc, "embedding_model", None) != target_model:
        return False
    if getattr(doc, "embedding_dimension", None) != target_dim:
        return False

    for old, new in zip(existing_chunks, new_chunks):
        if getattr(old, "embedding", None) is None:
            return False
        if (
            int(old.chunk_index) != int(new.chunk_index)
            or old.content != new.content
            or old.page_number != new.page_number
            or old.token_count != new.token_count
        ):
            return False
    return True


async def _embed_all_chunks(
    adapter: EmbeddingAdapterProtocol,
    chunks: list[ChunkData],
    *,
    batch_size: int,
    expected_dim: int,
) -> list[list[float]]:
    """Compute and validate passage embeddings for every chunk before opening any write transaction."""
    all_vectors: list[list[float]] = []
    for start in range(0, len(chunks), batch_size):
        batch = chunks[start : start + batch_size]
        texts = [c.content for c in batch]
        try:
            vectors = await adapter.aembed_batch(texts, input_type="passage")
        except TypeError:
            vectors = await adapter.aembed_batch(texts)

        if len(vectors) != len(batch) or any(
            not vec or len(vec) != expected_dim for vec in vectors
        ):
            raise RuntimeError(
                f"Invalid embedding output at offset {start}: expected {len(batch)} vectors of dim {expected_dim}."
            )
        all_vectors.extend([list(v) for v in vectors])
    return all_vectors


async def rechunk_documents(
    *,
    dry_run: bool = False,
    document_id: uuid.UUID | None = None,
    limit: int | None = None,
    batch_size: int | None = None,
    sec_per_chunk: float = DEFAULT_SEC_PER_CHUNK,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
    embedding_adapter: EmbeddingAdapterProtocol | None = None,
    storage_client: Any | None = None,
    extraction_service: Any | None = None,
    chunking_service: ChunkingService | None = None,
    chunk_replacer: ChunkReplacerFn | None = None,
) -> RechunkSummary:
    """Re-chunk and re-embed embedded documents safely inside per-document atomic transactions."""
    if limit is not None and limit <= 0:
        raise ValueError("--limit must be a positive integer.")

    started = time.perf_counter()
    factory = session_factory or async_session_factory
    effective_batch = max(
        1,
        int(batch_size if batch_size is not None else settings.embedding_upsert_batch_size),
    )

    if embedding_adapter is not None:
        adapter: EmbeddingAdapterProtocol | None = embedding_adapter
        model_name = str(getattr(adapter, "model", settings.embedding_model))
        dimension = int(getattr(adapter, "dimension", settings.embedding_dimension))
    else:
        adapter = None if dry_run else get_embedding_adapter()
        model_name = (
            settings.gemini_embedding_model
            if settings.embedding_provider.strip().lower() == "gemini"
            else settings.embedding_model
        )
        dimension = int(settings.embedding_dimension)

    storage = storage_client or StorageClient()
    extractor = extraction_service or get_extraction_service()
    chunker = chunking_service or ChunkingService()
    replacer = chunk_replacer or _default_atomic_chunk_replacer

    summary = RechunkSummary(
        dry_run=dry_run,
        model=model_name,
        dimension=dimension,
    )

    # Read-only fetch of target embedded documents
    async with factory() as read_session:
        stmt = (
            select(Document)
            .where(Document.status == "embedded")
            .order_by(Document.created_at.asc(), Document.id.asc())
        )
        if document_id is not None:
            stmt = stmt.where(Document.id == document_id)
        if limit is not None:
            stmt = stmt.limit(limit)
        docs = list((await read_session.execute(stmt)).scalars().all())

    summary.documents_scanned = len(docs)

    for doc in docs:
        doc_t0 = time.perf_counter()
        old_count = int(getattr(doc, "total_chunks", 0) or 0)
        try:
            async with factory() as inspect_session:
                existing_chunks = list(
                    (
                        await inspect_session.execute(
                            select(DocumentChunk)
                            .where(DocumentChunk.document_id == doc.id)
                            .order_by(DocumentChunk.chunk_index.asc())
                        )
                    )
                    .scalars()
                    .all()
                )
            old_count = len(existing_chunks) if existing_chunks else old_count
            summary.old_chunks_total += old_count

            file_bytes = await asyncio.to_thread(storage.download_file, doc.storage_object_key)
            extract_fn = getattr(extractor, "extract_text", extractor.extract)
            extracted = await asyncio.to_thread(
                extract_fn,
                file_bytes=file_bytes,
                file_type=doc.file_type,
                filename=doc.original_file_name,
            )
            new_chunks = await asyncio.to_thread(chunker.chunk_document, extracted)
            if not new_chunks:
                raise RuntimeError(f"Extraction/chunking produced 0 chunks for document {doc.id}.")

            already_done = _chunks_match_existing(
                existing_chunks,
                new_chunks,
                doc=doc,
                target_pages=int(extracted.total_pages),
                target_model=model_name,
                target_dim=dimension,
            )
            if already_done:
                summary.documents_skipped_up_to_date += 1
                summary.per_document.append(
                    {
                        "document_id": str(doc.id),
                        "title": getattr(doc, "original_file_name", ""),
                        "status": "skipped_up_to_date",
                        "old_chunks": old_count,
                        "new_chunks": len(new_chunks),
                        "page_count": int(extracted.total_pages),
                    }
                )
                continue

            summary.estimated_new_chunks_total += len(new_chunks)
            est_sec = round(len(new_chunks) * max(0.01, float(sec_per_chunk)), 2)
            summary.estimated_seconds = round(summary.estimated_seconds + est_sec, 2)

            if dry_run:
                summary.per_document.append(
                    {
                        "document_id": str(doc.id),
                        "title": getattr(doc, "original_file_name", ""),
                        "status": "pending_rechunk",
                        "old_chunks": old_count,
                        "estimated_new_chunks": len(new_chunks),
                        "estimated_seconds": est_sec,
                        "page_count": int(extracted.total_pages),
                    }
                )
                continue

            assert adapter is not None
            vectors = await _embed_all_chunks(
                adapter,
                new_chunks,
                batch_size=effective_batch,
                expected_dim=dimension,
            )
            chunks_payload: list[dict[str, Any]] = [
                {
                    "chunk_index": chunk.chunk_index,
                    "content": chunk.content,
                    "page_number": chunk.page_number,
                    "token_count": chunk.token_count,
                    "embedding": vec,
                }
                for chunk, vec in zip(new_chunks, vectors)
            ]

            # Single atomic transaction: create/update new chunks first, prune excess, update doc metadata.
            async with factory() as write_session, write_session.begin():
                await replacer(write_session, doc.id, chunks_payload)
                await write_session.execute(
                    update(Document)
                    .where(Document.id == doc.id)
                    .values(
                        total_chunks=len(new_chunks),
                        chunks_processed=len(new_chunks),
                        page_count=int(extracted.total_pages),
                        embedding_model=model_name,
                        embedding_dimension=dimension,
                    )
                )

            summary.documents_rechunked += 1
            summary.new_chunks_total += len(new_chunks)
            doc_elapsed = round(time.perf_counter() - doc_t0, 2)
            summary.per_document.append(
                {
                    "document_id": str(doc.id),
                    "title": getattr(doc, "original_file_name", ""),
                    "status": "rechunked",
                    "old_chunks": old_count,
                    "new_chunks": len(new_chunks),
                    "page_count": int(extracted.total_pages),
                    "elapsed_seconds": doc_elapsed,
                }
            )
        except Exception as exc:
            err_msg = f"Document {doc.id} rechunk failed (existing chunks preserved): {exc}"
            logger.exception(err_msg)
            summary.documents_failed += 1
            summary.errors.append(err_msg)
            summary.per_document.append(
                {
                    "document_id": str(doc.id),
                    "title": getattr(doc, "original_file_name", ""),
                    "status": "failed",
                    "old_chunks": old_count,
                    "error": str(exc),
                }
            )

    summary.elapsed_seconds = round(time.perf_counter() - started, 2)
    return summary


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Idempotent atomic document re-chunker and re-embedder for EduSense."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Scan documents and estimate new chunk counts & time without DB writes.",
    )
    parser.add_argument(
        "--document-id",
        type=uuid.UUID,
        default=None,
        help="Process only a specific embedded document UUID.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum number of embedded documents to scan.",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=None,
        help="Embedding batch size (defaults to EMBEDDING_UPSERT_BATCH_SIZE).",
    )
    parser.add_argument(
        "--sec-per-chunk",
        type=float,
        default=DEFAULT_SEC_PER_CHUNK,
        help="Estimated seconds per chunk for --dry-run (default: 0.41).",
    )
    return parser.parse_args()


async def _async_main(args: argparse.Namespace) -> int:
    try:
        summary = await rechunk_documents(
            dry_run=args.dry_run,
            document_id=args.document_id,
            limit=args.limit,
            batch_size=args.batch_size,
            sec_per_chunk=args.sec_per_chunk,
        )
    finally:
        await engine.dispose()

    print(json.dumps(asdict(summary), ensure_ascii=False, indent=2))
    return 1 if summary.documents_failed > 0 else 0


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )
    args = _parse_args()
    raise SystemExit(asyncio.run(_async_main(args)))


if __name__ == "__main__":
    main()
