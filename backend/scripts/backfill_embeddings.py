"""Idempotent backfill script for missing document_chunks and questions embeddings.

Usage (inside edusense-worker container or from backend/):
    python scripts/backfill_embeddings.py --dry-run
    python scripts/backfill_embeddings.py --limit 50
    python scripts/backfill_embeddings.py
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# Ensure backend root is on sys.path when executed directly as `python scripts/backfill_embeddings.py`
_BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.core.config import settings
from app.core.database import async_session_factory
from app.core.interfaces import EmbeddingAdapterProtocol
from app.models.chunk import DocumentChunk
from app.models.document import Document
from app.models.question import Question
from app.providers.embedding_adapter import get_embedding_adapter

logger = logging.getLogger("edusense.scripts.backfill_embeddings")


@dataclass(slots=True)
class BackfillSummary:
    """Summary counts returned by backfill_embeddings."""

    dry_run: bool
    model: str
    dimension: int
    pending_documents: int
    pending_chunks: int
    pending_questions: int
    chunks_backfilled: int = 0
    documents_metadata_updated: int = 0
    questions_backfilled: int = 0
    questions_skipped_empty: int = 0


async def _count_pending(session: AsyncSession) -> tuple[int, int, int]:
    """Return (pending_documents, pending_chunks, pending_questions)."""
    pending_chunks = int(
        (
            await session.execute(
                select(func.count(DocumentChunk.id))
                .join(Document, Document.id == DocumentChunk.document_id)
                .where(
                    Document.status == "embedded",
                    DocumentChunk.embedding.is_(None),
                )
            )
        ).scalar_one()
    )

    pending_documents = int(
        (
            await session.execute(
                select(func.count(func.distinct(Document.id)))
                .join(DocumentChunk, DocumentChunk.document_id == Document.id)
                .where(
                    Document.status == "embedded",
                    DocumentChunk.embedding.is_(None),
                )
            )
        ).scalar_one()
    )

    pending_questions = int(
        (
            await session.execute(
                select(func.count(Question.id)).where(Question.question_embedding.is_(None))
            )
        ).scalar_one()
    )

    return pending_documents, pending_chunks, pending_questions


async def _update_completed_documents_metadata(
    session: AsyncSession,
    candidate_doc_ids: set[uuid.UUID],
    *,
    model_name: str,
    dimension: int,
) -> int:
    """Stamp embedding_model/embedding_dimension on embedded docs with zero NULL chunks remaining."""
    if not candidate_doc_ids:
        return 0

    still_missing_rows = (
        await session.execute(
            select(func.distinct(DocumentChunk.document_id)).where(
                DocumentChunk.document_id.in_(candidate_doc_ids),
                DocumentChunk.embedding.is_(None),
            )
        )
    ).scalars().all()
    still_missing = set(still_missing_rows)
    completed_ids = candidate_doc_ids - still_missing
    if not completed_ids:
        return 0

    result = await session.execute(
        update(Document)
        .where(
            Document.id.in_(completed_ids),
            Document.status == "embedded",
        )
        .values(
            embedding_model=model_name,
            embedding_dimension=dimension,
        )
    )
    await session.commit()
    return int(getattr(result, "rowcount", 0) or 0)


async def backfill_embeddings(
    *,
    dry_run: bool = False,
    limit: int | None = None,
    batch_size: int | None = None,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
    embedding_adapter: EmbeddingAdapterProtocol | None = None,
) -> BackfillSummary:
    """Backfill NULL embeddings on embedded documents' chunks and questions in committed batches."""
    if limit is not None and limit <= 0:
        raise ValueError("--limit must be a positive integer.")

    effective_batch_size = max(
        1,
        int(batch_size if batch_size is not None else settings.embedding_upsert_batch_size),
    )
    factory = session_factory or async_session_factory

    if embedding_adapter is not None:
        adapter = embedding_adapter
        model_name = str(getattr(adapter, "model", settings.embedding_model))
        dimension = int(getattr(adapter, "dimension", settings.embedding_dimension))
    else:
        model_name = (
            settings.gemini_embedding_model
            if settings.embedding_provider.strip().lower() == "gemini"
            else settings.embedding_model
        )
        dimension = int(settings.embedding_dimension)
        adapter = None

    async with factory() as session:
        pending_docs, pending_chunks, pending_questions = await _count_pending(session)

    summary = BackfillSummary(
        dry_run=dry_run,
        model=model_name,
        dimension=dimension,
        pending_documents=pending_docs,
        pending_chunks=pending_chunks,
        pending_questions=pending_questions,
    )

    if dry_run:
        return summary

    if pending_chunks == 0 and pending_questions == 0:
        # Still stamp any embedded doc that has embedded chunks but NULL metadata (idempotent)
        async with factory() as session:
            missing_meta_ids = set(
                (
                    await session.execute(
                        select(Document.id)
                        .where(
                            Document.status == "embedded",
                            (Document.embedding_model.is_(None))
                            | (Document.embedding_dimension.is_(None)),
                        )
                        .where(
                            select(DocumentChunk.id)
                            .where(
                                DocumentChunk.document_id == Document.id,
                                DocumentChunk.embedding.is_not(None),
                            )
                            .exists()
                        )
                    )
                )
                .scalars()
                .all()
            )
            if missing_meta_ids:
                summary.documents_metadata_updated = await _update_completed_documents_metadata(
                    session,
                    missing_meta_ids,
                    model_name=model_name,
                    dimension=dimension,
                )
        return summary

    if adapter is None:
        adapter = get_embedding_adapter()
        summary.model = str(getattr(adapter, "model", model_name))
        summary.dimension = int(getattr(adapter, "dimension", dimension))

    # 1. Backfill document_chunks for documents with status='embedded'
    touched_doc_ids: set[uuid.UUID] = set()
    remaining_chunk_budget = limit

    while True:
        if remaining_chunk_budget is not None and remaining_chunk_budget <= 0:
            break
        fetch_size = (
            min(effective_batch_size, remaining_chunk_budget)
            if remaining_chunk_budget is not None
            else effective_batch_size
        )

        async with factory() as session:
            chunk_rows = list(
                (
                    await session.execute(
                        select(DocumentChunk)
                        .join(Document, Document.id == DocumentChunk.document_id)
                        .where(
                            Document.status == "embedded",
                            DocumentChunk.embedding.is_(None),
                        )
                        .order_by(
                            DocumentChunk.document_id.asc(),
                            DocumentChunk.chunk_index.asc(),
                            DocumentChunk.id.asc(),
                        )
                        .limit(fetch_size)
                    )
                )
                .scalars()
                .all()
            )
            if not chunk_rows:
                break

            texts = [c.content or "" for c in chunk_rows]
            vectors = await adapter.aembed_batch(texts, input_type="passage")
            if len(vectors) != len(chunk_rows):
                raise RuntimeError(
                    f"Embedding count mismatch for chunks: got {len(vectors)}, expected {len(chunk_rows)}."
                )

            batch_doc_ids: set[uuid.UUID] = set()
            for chunk, vec in zip(chunk_rows, vectors):
                chunk.embedding = vec
                batch_doc_ids.add(chunk.document_id)

            await session.commit()
            summary.chunks_backfilled += len(chunk_rows)
            touched_doc_ids.update(batch_doc_ids)

            if remaining_chunk_budget is not None:
                remaining_chunk_budget -= len(chunk_rows)

            logger.info(
                "Backfilled chunk batch: +%d (total=%d/%d)",
                len(chunk_rows),
                summary.chunks_backfilled,
                pending_chunks,
            )

    if touched_doc_ids:
        async with factory() as session:
            summary.documents_metadata_updated = await _update_completed_documents_metadata(
                session,
                touched_doc_ids,
                model_name=summary.model,
                dimension=summary.dimension,
            )

    # 2. Backfill questions with question_embedding IS NULL
    remaining_question_budget = limit
    skipped_question_ids: set[uuid.UUID] = set()

    while True:
        if remaining_question_budget is not None and remaining_question_budget <= 0:
            break
        fetch_size = (
            min(effective_batch_size, remaining_question_budget)
            if remaining_question_budget is not None
            else effective_batch_size
        )

        async with factory() as session:
            q_stmt = (
                select(Question)
                .where(Question.question_embedding.is_(None))
                .order_by(Question.created_at.asc(), Question.id.asc())
                .limit(fetch_size)
            )
            if skipped_question_ids:
                q_stmt = q_stmt.where(Question.id.notin_(skipped_question_ids))

            question_rows = list((await session.execute(q_stmt)).scalars().all())
            if not question_rows:
                break

            embeddable: list[tuple[Question, str]] = []
            for q in question_rows:
                cleaned = (q.content or "").strip()
                if not cleaned:
                    skipped_question_ids.add(q.id)
                    summary.questions_skipped_empty += 1
                    continue
                embeddable.append((q, cleaned))

            if not embeddable:
                continue

            vectors = await adapter.aembed_batch(
                [text_val for _, text_val in embeddable],
                input_type="passage",
            )
            if len(vectors) != len(embeddable):
                raise RuntimeError(
                    f"Embedding count mismatch for questions: got {len(vectors)}, expected {len(embeddable)}."
                )

            for (q, _), vec in zip(embeddable, vectors):
                q.question_embedding = vec

            await session.commit()
            summary.questions_backfilled += len(embeddable)

            if remaining_question_budget is not None:
                remaining_question_budget -= len(embeddable)

            logger.info(
                "Backfilled question batch: +%d (total=%d/%d)",
                len(embeddable),
                summary.questions_backfilled,
                pending_questions,
            )

    return summary


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Idempotently backfill NULL embeddings for document_chunks and questions."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Inspect and print counts to be processed without modifying the database.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum number of chunks and maximum number of questions to backfill in this run.",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=None,
        help="Override EMBEDDING_UPSERT_BATCH_SIZE for this run.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    args = _build_parser().parse_args(argv)
    if args.limit is not None and args.limit <= 0:
        logger.error("--limit must be a positive integer.")
        return 2

    summary = asyncio.run(
        backfill_embeddings(
            dry_run=args.dry_run,
            limit=args.limit,
            batch_size=args.batch_size,
        )
    )

    if summary.dry_run:
        will_chunks = (
            min(summary.pending_chunks, args.limit)
            if args.limit is not None
            else summary.pending_chunks
        )
        will_questions = (
            min(summary.pending_questions, args.limit)
            if args.limit is not None
            else summary.pending_questions
        )
        print(
            f"[DRY-RUN] model={summary.model} (dim={summary.dimension}) | "
            f"pending_documents={summary.pending_documents} | "
            f"pending_chunks={summary.pending_chunks} (will_process={will_chunks}) | "
            f"pending_questions={summary.pending_questions} (will_process={will_questions})"
        )
    else:
        print(
            f"[DONE] model={summary.model} (dim={summary.dimension}) | "
            f"chunks_backfilled={summary.chunks_backfilled}/{summary.pending_chunks} | "
            f"documents_metadata_updated={summary.documents_metadata_updated} | "
            f"questions_backfilled={summary.questions_backfilled}/{summary.pending_questions} | "
            f"questions_skipped_empty={summary.questions_skipped_empty}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
