"""Idempotent cleanup script for invalid (0-question) and duplicate question banks.

Usage (from backend/):
    python -m scripts.cleanup_invalid_question_banks [--dry-run]
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

from sqlalchemy import func, select

# Ensure backend root is on sys.path when executed directly
_BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.core.database import async_session_factory  # noqa: E402
from app.repositories.practice_repo import PracticeAttempt  # noqa: E402
from app.repositories.question_repo import (  # noqa: E402
    Question,
    QuestionBank,
    QuestionBankItem,
)

logger = logging.getLogger("edusense.scripts.cleanup_question_banks")


async def cleanup_question_banks(dry_run: bool = False) -> dict[str, int]:
    """Mark 0-question banks as FAILED, sync question_count, and archive duplicate active banks."""
    marked_failed = 0
    synced_counts = 0
    archived_duplicates = 0

    async with async_session_factory() as session:
        banks = list((await session.execute(select(QuestionBank))).scalars().all())

        # Count questions per bank (M2M items first, fallback to legacy question_bank_id)
        item_counts_rows = (
            await session.execute(
                select(
                    QuestionBankItem.bank_id,
                    func.count(QuestionBankItem.question_id),
                ).group_by(QuestionBankItem.bank_id)
            )
        ).all()
        item_counts = {row[0]: int(row[1]) for row in item_counts_rows}

        direct_counts_rows = (
            await session.execute(
                select(
                    Question.question_bank_id,
                    func.count(Question.id),
                ).group_by(Question.question_bank_id)
            )
        ).all()
        direct_counts = {row[0]: int(row[1]) for row in direct_counts_rows}

        attempt_counts_rows = (
            await session.execute(
                select(
                    PracticeAttempt.question_bank_id,
                    func.count(PracticeAttempt.id),
                ).group_by(PracticeAttempt.question_bank_id)
            )
        ).all()
        attempt_counts = {row[0]: int(row[1]) for row in attempt_counts_rows}

        active_groups: dict[tuple[Any, ...], list[QuestionBank]] = defaultdict(list)

        for bank in banks:
            actual_count = item_counts.get(bank.id, 0) or direct_counts.get(bank.id, 0)
            if actual_count == 0:
                if bank.status != "FAILED" or bank.question_count != 0:
                    marked_failed += 1
                    if not dry_run:
                        bank.status = "FAILED"
                        bank.question_count = 0
                continue

            if bank.question_count != actual_count:
                synced_counts += 1
                if not dry_run:
                    bank.question_count = actual_count

            if bank.status == "ACTIVE" and bank.bank_type != "consolidated":
                key = (
                    bank.user_id,
                    bank.course_id,
                    bank.name.strip(),
                    bank.source_type or bank.bank_type,
                )
                active_groups[key].append(bank)

        for group in active_groups.values():
            if len(group) <= 1:
                continue
            # Keep the bank with attempts (or newest created_at), archive older duplicates
            sorted_group = sorted(
                group,
                key=lambda b: (attempt_counts.get(b.id, 0) > 0, b.created_at),
                reverse=True,
            )
            for dup in sorted_group[1:]:
                archived_duplicates += 1
                if not dry_run:
                    dup.status = "ARCHIVED"

        if not dry_run:
            await session.commit()

    return {
        "marked_failed": marked_failed,
        "synced_counts": synced_counts,
        "archived_duplicates": archived_duplicates,
    }


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Clean up invalid and duplicate question banks.")
    parser.add_argument("--dry-run", action="store_true", help="Report changes without committing.")
    args = parser.parse_args()

    summary = asyncio.run(cleanup_question_banks(dry_run=args.dry_run))
    logger.info("Cleanup complete (dry_run=%s): %s", args.dry_run, summary)


if __name__ == "__main__":
    main()
