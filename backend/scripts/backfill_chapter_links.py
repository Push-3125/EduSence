"""Idempotent, batched backfill script for document_chunks.chapter_id and question_banks.chapter_id.

Usage (inside edusense-worker / edusense-backend container or from backend/):
    python scripts/backfill_chapter_links.py --dry-run
    python scripts/backfill_chapter_links.py --course-id <COURSE_UUID>
    python scripts/backfill_chapter_links.py --batch-size 500 --vacuum --report-file /tmp/backfill_report.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import re
import sys
import time
import unicodedata
import uuid
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy import and_, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

# Ensure backend root is on sys.path when executed directly as `python scripts/backfill_chapter_links.py`
_BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.core.database import async_session_factory, engine
from app.models.chapter import CourseChapter
from app.models.chunk import DocumentChunk
from app.models.question import Question, QuestionBank, QuestionBankItem
from app.repositories.chapter_repo import ChapterRepository

logger = logging.getLogger("edusense.scripts.backfill_chapter_links")

DEFAULT_BATCH_SIZE: int = 500
DEFAULT_COURSE_LOCK_TIMEOUT_MS: int = 30_000


def normalize_chapter_name(name: str | None) -> str:
    """Normalize chapter titles/names identically for strict QuestionBank backfill matching."""
    nfkc = unicodedata.normalize("NFKC", name or "")
    return re.sub(r"\s+", " ", nfkc.strip().lower())


@dataclass(slots=True)
class BackfillReport:
    """Structured operational summary produced by backfill_chapter_links."""

    dry_run: bool
    batch_size: int
    courses_scanned: int = 0
    chunks_updated: int = 0
    chunks_skipped_overlap: int = 0
    question_banks_updated: int = 0
    question_banks_skipped: int = 0
    vacuum_executed: bool = False
    elapsed_seconds: float = 0.0
    overlapping_ranges: list[dict[str, Any]] = field(default_factory=list)
    ambiguous_unbounded_docs: list[dict[str, Any]] = field(default_factory=list)
    unmatched_question_banks: list[dict[str, Any]] = field(default_factory=list)


def _detect_overlapping_ranges(
    chapters: list[CourseChapter],
) -> tuple[list[dict[str, Any]], dict[uuid.UUID, set[int]]]:
    """Identify overlapping [start_chunk_index, end_chunk_index] ranges within each document."""
    by_doc: dict[uuid.UUID, list[CourseChapter]] = defaultdict(list)
    for ch in chapters:
        if ch.source_document_id is not None:
            by_doc[ch.source_document_id].append(ch)

    overlaps: list[dict[str, Any]] = []
    ambiguous_indices: dict[uuid.UUID, set[int]] = defaultdict(set)

    for doc_id, doc_chapters in by_doc.items():
        bounded = [
            ch
            for ch in doc_chapters
            if ch.start_chunk_index is not None and ch.end_chunk_index is not None
        ]
        bounded.sort(
            key=lambda c: (
                int(c.start_chunk_index or 0),
                int(c.end_chunk_index or 0),
                str(c.id),
            )
        )
        for i in range(len(bounded)):
            a = bounded[i]
            a_start = int(a.start_chunk_index or 0)
            a_end = int(a.end_chunk_index or 0)
            for j in range(i + 1, len(bounded)):
                b = bounded[j]
                b_start = int(b.start_chunk_index or 0)
                b_end = int(b.end_chunk_index or 0)
                if b_start <= a_end and a_start <= b_end:
                    ov_start = max(a_start, b_start)
                    ov_end = min(a_end, b_end)
                    overlaps.append(
                        {
                            "course_id": str(a.course_id),
                            "source_document_id": str(doc_id),
                            "chapter_a_id": str(a.id),
                            "chapter_a_index": a.chapter_index,
                            "chapter_b_id": str(b.id),
                            "chapter_b_index": b.chapter_index,
                            "overlap_start": ov_start,
                            "overlap_end": ov_end,
                        }
                    )
                    logger.warning(
                        "Overlapping chunk range [%d..%d] between chapters %s and %s on doc %s; "
                        "skipping ambiguous indices.",
                        ov_start,
                        ov_end,
                        a.id,
                        b.id,
                        doc_id,
                    )
                    ambiguous_indices[doc_id].update(range(ov_start, ov_end + 1))

    return overlaps, ambiguous_indices


async def _backfill_course_chunks(
    session: AsyncSession,
    *,
    course_id: uuid.UUID,
    chapters: list[CourseChapter],
    batch_size: int,
    dry_run: bool,
    report: BackfillReport,
) -> None:
    overlaps, ambiguous_by_doc = _detect_overlapping_ranges(chapters)
    report.overlapping_ranges.extend(overlaps)

    by_doc: dict[uuid.UUID, list[CourseChapter]] = defaultdict(list)
    for ch in chapters:
        if ch.source_document_id is not None:
            by_doc[ch.source_document_id].append(ch)

    for doc_id, ambiguous_indices in ambiguous_by_doc.items():
        if not ambiguous_indices:
            continue
        amb_stmt = select(DocumentChunk.id).where(
            DocumentChunk.document_id == doc_id,
            DocumentChunk.chapter_id.is_(None),
            DocumentChunk.chunk_index.in_(sorted(ambiguous_indices)),
        )
        amb_rows = (await session.scalars(amb_stmt)).all()
        report.chunks_skipped_overlap += len(amb_rows)

    for doc_id, doc_chapters in by_doc.items():
        ambiguous_indices = ambiguous_by_doc.get(doc_id, set())
        bounded = [
            ch
            for ch in doc_chapters
            if ch.start_chunk_index is not None and ch.end_chunk_index is not None
        ]
        unbounded = [
            ch
            for ch in doc_chapters
            if ch.start_chunk_index is None or ch.end_chunk_index is None
        ]

        if unbounded and len(doc_chapters) > 1:
            report.ambiguous_unbounded_docs.append(
                {
                    "course_id": str(course_id),
                    "source_document_id": str(doc_id),
                    "chapter_ids": [str(ch.id) for ch in unbounded],
                    "reason": "multiple_chapters_with_null_range",
                }
            )
            logger.warning(
                "Skipping unbounded chapter backfill for doc %s in course %s (%d chapters share document).",
                doc_id,
                course_id,
                len(doc_chapters),
            )

        for ch in bounded:
            conditions = [
                DocumentChunk.document_id == doc_id,
                DocumentChunk.chapter_id.is_(None),
                DocumentChunk.chunk_index >= int(ch.start_chunk_index or 0),
                DocumentChunk.chunk_index <= int(ch.end_chunk_index or 0),
            ]
            if ambiguous_indices:
                conditions.append(DocumentChunk.chunk_index.notin_(sorted(ambiguous_indices)))

            stmt = (
                select(DocumentChunk.id)
                .where(and_(*conditions))
                .order_by(DocumentChunk.chunk_index.asc())
            )
            eligible_ids = list((await session.scalars(stmt)).all())
            if not eligible_ids:
                continue

            report.chunks_updated += len(eligible_ids)
            if not dry_run:
                for start in range(0, len(eligible_ids), batch_size):
                    batch_ids = eligible_ids[start : start + batch_size]
                    await session.execute(
                        update(DocumentChunk)
                        .where(
                            DocumentChunk.id.in_(batch_ids),
                            DocumentChunk.chapter_id.is_(None),
                        )
                        .values(chapter_id=ch.id)
                    )
                await session.flush()

        # Unambiguous single-chapter 1-to-1 lecture document without explicit range
        if len(doc_chapters) == 1 and len(unbounded) == 1:
            sole_chapter = unbounded[0]
            sole_stmt = (
                select(DocumentChunk.id)
                .where(
                    DocumentChunk.document_id == doc_id,
                    DocumentChunk.chapter_id.is_(None),
                )
                .order_by(DocumentChunk.chunk_index.asc())
            )
            sole_ids = list((await session.scalars(sole_stmt)).all())
            if sole_ids:
                report.chunks_updated += len(sole_ids)
                if not dry_run:
                    for start in range(0, len(sole_ids), batch_size):
                        batch_ids = sole_ids[start : start + batch_size]
                        await session.execute(
                            update(DocumentChunk)
                            .where(
                                DocumentChunk.id.in_(batch_ids),
                                DocumentChunk.chapter_id.is_(None),
                            )
                            .values(chapter_id=sole_chapter.id)
                        )
                    await session.flush()


async def _collect_bank_question_chapter_votes(
    session: AsyncSession,
    bank_id: uuid.UUID,
) -> list[uuid.UUID]:
    """Gather non-null Question.chapter_id values linked directly or via QuestionBankItem."""
    direct_rows = list(
        (
            await session.scalars(
                select(Question.chapter_id).where(
                    Question.question_bank_id == bank_id,
                    Question.chapter_id.is_not(None),
                )
            )
        ).all()
    )
    m2m_rows = list(
        (
            await session.scalars(
                select(Question.chapter_id)
                .join(QuestionBankItem, QuestionBankItem.question_id == Question.id)
                .where(
                    QuestionBankItem.bank_id == bank_id,
                    Question.chapter_id.is_not(None),
                )
            )
        ).all()
    )
    return [cid for cid in (*direct_rows, *m2m_rows) if cid is not None]


async def _backfill_course_question_banks(
    session: AsyncSession,
    *,
    course_id: uuid.UUID,
    chapters: list[CourseChapter],
    batch_size: int,
    dry_run: bool,
    report: BackfillReport,
) -> None:
    chapter_by_index = {ch.chapter_index: ch for ch in chapters}
    banks_stmt = (
        select(QuestionBank)
        .where(
            QuestionBank.course_id == course_id,
            QuestionBank.chapter_id.is_(None),
            QuestionBank.chapter_index.is_not(None),
        )
        .order_by(QuestionBank.created_at.asc(), QuestionBank.id.asc())
    )
    banks = list((await session.scalars(banks_stmt)).all())

    pending_updates: list[tuple[uuid.UUID, uuid.UUID]] = []
    for bank in banks:
        idx = bank.chapter_index
        candidate = chapter_by_index.get(idx) if idx is not None else None
        if candidate is None:
            report.question_banks_skipped += 1
            report.unmatched_question_banks.append(
                {
                    "course_id": str(course_id),
                    "question_bank_id": str(bank.id),
                    "chapter_index": idx,
                    "chapter_name": bank.chapter_name,
                    "reason": "chapter_index_not_found",
                }
            )
            continue

        norm_bank_name = normalize_chapter_name(bank.chapter_name)
        norm_chap_title = normalize_chapter_name(candidate.title)
        if not norm_bank_name or norm_bank_name != norm_chap_title:
            report.question_banks_skipped += 1
            report.unmatched_question_banks.append(
                {
                    "course_id": str(course_id),
                    "question_bank_id": str(bank.id),
                    "chapter_index": idx,
                    "chapter_name": bank.chapter_name,
                    "expected_chapter_title": candidate.title,
                    "reason": "chapter_name_mismatch",
                }
            )
            continue

        votes = await _collect_bank_question_chapter_votes(session, bank.id)
        if votes:
            majority_chapter_id, _ = Counter(votes).most_common(1)[0]
            if majority_chapter_id != candidate.id:
                report.question_banks_skipped += 1
                report.unmatched_question_banks.append(
                    {
                        "course_id": str(course_id),
                        "question_bank_id": str(bank.id),
                        "chapter_index": idx,
                        "chapter_name": bank.chapter_name,
                        "candidate_chapter_id": str(candidate.id),
                        "majority_question_chapter_id": str(majority_chapter_id),
                        "reason": "question_majority_mismatch",
                    }
                )
                continue

        pending_updates.append((bank.id, candidate.id))

    if pending_updates:
        report.question_banks_updated += len(pending_updates)
        if not dry_run:
            for start in range(0, len(pending_updates), batch_size):
                for bank_id, chap_id in pending_updates[start : start + batch_size]:
                    await session.execute(
                        update(QuestionBank)
                        .where(
                            QuestionBank.id == bank_id,
                            QuestionBank.chapter_id.is_(None),
                        )
                        .values(chapter_id=chap_id)
                    )
                await session.flush()


async def run_backfill(
    *,
    session_factory: async_sessionmaker[Any] = async_session_factory,
    dry_run: bool = False,
    course_id: uuid.UUID | None = None,
    batch_size: int = DEFAULT_BATCH_SIZE,
    run_vacuum: bool = False,
    vacuum_engine: Any | None = None,
    report_file: Path | None = None,
) -> BackfillReport:
    """Backfill document_chunks.chapter_id and question_banks.chapter_id course-by-course under lock."""
    t0 = time.monotonic()
    resolved_batch_size = max(1, int(batch_size))
    report = BackfillReport(dry_run=dry_run, batch_size=resolved_batch_size)

    async with session_factory() as list_session:
        course_stmt = select(CourseChapter.course_id).distinct().order_by(CourseChapter.course_id.asc())
        if course_id is not None:
            course_stmt = course_stmt.where(CourseChapter.course_id == course_id)
        target_course_ids = list((await list_session.scalars(course_stmt)).all())
        await list_session.commit()

    for cid in target_course_ids:
        report.courses_scanned += 1
        async with session_factory() as session:
            async with session.begin():
                chapter_repo = ChapterRepository(session)
                await chapter_repo.acquire_course_lock(
                    cid,
                    lock_timeout_ms=DEFAULT_COURSE_LOCK_TIMEOUT_MS,
                )
                chapters = list(
                    (
                        await session.scalars(
                            select(CourseChapter)
                            .where(CourseChapter.course_id == cid)
                            .order_by(CourseChapter.chapter_index.asc())
                        )
                    ).all()
                )
                await _backfill_course_chunks(
                    session,
                    course_id=cid,
                    chapters=chapters,
                    batch_size=resolved_batch_size,
                    dry_run=dry_run,
                    report=report,
                )
                await _backfill_course_question_banks(
                    session,
                    course_id=cid,
                    chapters=chapters,
                    batch_size=resolved_batch_size,
                    dry_run=dry_run,
                    report=report,
                )

    if run_vacuum and not dry_run:
        target_engine = vacuum_engine or engine
        async with target_engine.connect() as raw_conn:
            autocommit_conn = await raw_conn.execution_options(isolation_level="AUTOCOMMIT")
            await autocommit_conn.exec_driver_sql("VACUUM ANALYZE document_chunks")
            await autocommit_conn.exec_driver_sql("VACUUM ANALYZE question_banks")
        report.vacuum_executed = True

    report.elapsed_seconds = round(time.monotonic() - t0, 3)

    if report_file is not None:
        report_file.parent.mkdir(parents=True, exist_ok=True)
        report_file.write_text(json.dumps(asdict(report), ensure_ascii=False, indent=2), encoding="utf-8")

    return report


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Idempotent batched backfill for document_chunks.chapter_id and question_banks.chapter_id.",
    )
    parser.add_argument("--dry-run", action="store_true", help="Inspect and report counts without modifying rows.")
    parser.add_argument("--course-id", type=uuid.UUID, default=None, help="Restrict backfill to a single course UUID.")
    parser.add_argument(
        "--batch-size",
        type=int,
        default=DEFAULT_BATCH_SIZE,
        help=f"Batch size for UPDATE statements (default: {DEFAULT_BATCH_SIZE}).",
    )
    parser.add_argument(
        "--vacuum",
        action="store_true",
        help="Run VACUUM ANALYZE on document_chunks and question_banks after non-dry-run backfill.",
    )
    parser.add_argument(
        "--report-file",
        type=Path,
        default=None,
        help="Optional JSON output path for unmatched/overlapping backfill diagnostics.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    args = _parse_args(argv)
    report = asyncio.run(
        run_backfill(
            dry_run=bool(args.dry_run),
            course_id=args.course_id,
            batch_size=int(args.batch_size),
            run_vacuum=bool(args.vacuum),
            report_file=args.report_file,
        )
    )
    print(json.dumps(asdict(report), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
