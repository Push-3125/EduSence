"""Asynchronous Map-Reduce Batch Processing & Post-Processing Service (YC 2).

Implements YC 2 requirements:
1. Pre-processing & Token-Budget Batching: cleans noise (`prefilter_text`) and packs
   chunks/sections cleanly into batches sized to `MAX_INPUT_TOKENS_SUMMARY`.
2. Map Phase with Per-Batch Checkpointing (`batch_job_checkpoints`):
   - Persists each completed batch's intermediate summary.
   - If interrupted at batch `k`, retrying the same `job_id` skips batches `0..k-1`
     and resumes directly from batch `k`.
3. Reduce & Post-Processing Phase:
   - Merges partial batch summaries via LLM Reduce step (when >1 batch).
   - Deduplicates redundant bullets/paragraphs using Dense Embedding cosine similarity.
   - Normalizes Markdown headings, bullets, tables, and whitespace.
"""

from __future__ import annotations

import logging
import re
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from app.core.config import settings
from app.providers.embedding_adapter import (
    EmbeddingAdapter,
    cosine_similarity,
    get_embedding_adapter,
)
from app.repositories.batch_checkpoint_repo import BatchCheckpointRepository
from app.repositories.job_repo import JobRepository
from app.services.token_budget_service import count_tokens, prefilter_text

logger = logging.getLogger("edusense.services.batch_summary")

BatchSummarizerFn = Callable[[int, int, list[str]], Awaitable[str]]
ReduceSummarizerFn = Callable[[list[str]], Awaitable[str]]


@dataclass
class MapReduceResult:
    """Result returned after completing Map-Reduce & Post-Processing."""

    final_markdown: str
    total_batches: int
    completed_batches: int
    resumed_from_checkpoint: int
    deduplicated_items: int


def split_texts_into_token_batches(
    texts: list[str],
    *,
    max_batch_tokens: int | None = None,
) -> list[list[str]]:
    """Pre-filter and pack texts into token-budget-fitted batches without losing boundaries."""
    target = max(
        600,
        int(max_batch_tokens or int(settings.max_input_tokens_summary * 0.70)),
    )
    batches: list[list[str]] = []
    current_batch: list[str] = []
    current_tokens = 0

    for raw in texts:
        cleaned = prefilter_text(raw).strip()
        if not cleaned:
            continue
        t_cnt = count_tokens(cleaned)
        if current_batch and (current_tokens + t_cnt) > target:
            batches.append(current_batch)
            current_batch = [cleaned]
            current_tokens = t_cnt
        else:
            current_batch.append(cleaned)
            current_tokens += t_cnt

    if current_batch:
        batches.append(current_batch)
    return batches


def normalize_markdown_structure(markdown_text: str) -> str:
    """Normalize Markdown headings, bullet markers, spacing, and tables cleanly."""
    if not markdown_text:
        return ""
    text = markdown_text.replace("\r\n", "\n").replace("\r", "\n").strip()
    lines = text.splitlines()
    normalized: list[str] = []

    for ln in lines:
        stripped = ln.strip()
        # Normalize non-standard Unicode bullets to Markdown `- `
        if stripped.startswith(("• ", "▪ ", " ", "▫ ", "⁃ ", "‣ ", "· ")):
            stripped = "- " + stripped[2:].strip()
        elif re.match(r"^[•▪▫⁃‣·]\S", stripped):
            stripped = "- " + stripped[1:].strip()
        # Ensure blank line before headings (except first line)
        if re.match(r"^#{1,4}\s+", stripped) and normalized and normalized[-1] != "":
            normalized.append("")
        normalized.append(stripped)

    joined = "\n".join(normalized)
    joined = re.sub(r"\n{3,}", "\n\n", joined)
    return joined.strip()


async def postprocess_markdown_with_dedup(
    markdown_text: str,
    *,
    embedding_adapter: EmbeddingAdapter | None = None,
    similarity_threshold: float = 0.90,
) -> tuple[str, int]:
    """Post-process reduced Markdown: Dense-Embedding semantic deduplication + Markdown normalization."""
    normalized = normalize_markdown_structure(markdown_text)
    if not normalized:
        return "", 0

    adapter = embedding_adapter or get_embedding_adapter()
    lines = normalized.splitlines()

    # Collect candidate bullet/prose lines (skip headings, tables, code fences, short lines)
    dedup_indices: list[int] = []
    dedup_texts: list[str] = []
    in_code_block = False

    for idx, ln in enumerate(lines):
        if ln.startswith("```"):
            in_code_block = not in_code_block
            continue
        if in_code_block:
            continue
        if not ln or ln.startswith(("#", "|", "---", ">")):
            continue
        plain = re.sub(r"^[-*]\s+", "", ln).strip()
        if len(plain) >= 25:
            dedup_indices.append(idx)
            dedup_texts.append(plain)

    removed = 0
    if len(dedup_texts) >= 2:
        try:
            vectors = await adapter.aembed_passages(dedup_texts)
            kept_vecs: list[list[float]] = []
            drop_line_indices: set[int] = set()

            for line_idx, vec in zip(dedup_indices, vectors, strict=False):
                is_dup = any(
                    cosine_similarity(vec, prev_vec) >= similarity_threshold
                    for prev_vec in kept_vecs
                )
                if is_dup:
                    drop_line_indices.add(line_idx)
                    removed += 1
                else:
                    kept_vecs.append(vec)

            if drop_line_indices:
                lines = [ln for i, ln in enumerate(lines) if i not in drop_line_indices]
                normalized = normalize_markdown_structure("\n".join(lines))
        except Exception as exc:
            logger.warning("Post-processing semantic dedup skipped due to embedding error: %s", exc)

    return normalized, removed


class BatchSummaryService:
    """Executes resumable Map-Reduce summarization with per-batch DB checkpoints & polling metadata."""

    def __init__(
        self,
        checkpoint_repo: BatchCheckpointRepository,
        job_repo: JobRepository | None = None,
        embedding_adapter: EmbeddingAdapter | None = None,
    ) -> None:
        self.checkpoint_repo = checkpoint_repo
        self.job_repo = job_repo
        self.embedding_adapter = embedding_adapter or get_embedding_adapter()

    async def _update_job_progress(
        self,
        *,
        job_id: uuid.UUID,
        completed_batches: int,
        total_batches: int,
        current_stage: str,
        progress_percent: int,
        extra_result: dict[str, Any] | None = None,
    ) -> None:
        if self.job_repo is None:
            return
        payload: dict[str, Any] = {
            "completed_batches": completed_batches,
            "total_batches": total_batches,
            "current_stage": current_stage,
        }
        if extra_result:
            payload.update(extra_result)
        await self.job_repo.update_job_status(
            job_id=job_id,
            status="running",
            progress_percent=max(0, min(99, progress_percent)),
            result_payload=payload,
        )

    async def run_map_reduce(
        self,
        *,
        job_id: uuid.UUID,
        texts: list[str],
        map_fn: BatchSummarizerFn,
        reduce_fn: ReduceSummarizerFn | None = None,
        max_batch_tokens: int | None = None,
    ) -> MapReduceResult:
        """Run resumable Map-Reduce summarization with checkpoints saved after every batch."""
        batches = split_texts_into_token_batches(texts, max_batch_tokens=max_batch_tokens)
        total_batches = len(batches)
        if total_batches == 0:
            return MapReduceResult(
                final_markdown="",
                total_batches=0,
                completed_batches=0,
                resumed_from_checkpoint=0,
                deduplicated_items=0,
            )

        # Resume from existing completed checkpoints if this job was interrupted previously
        completed_map = await self.checkpoint_repo.get_completed_map(job_id)
        resumed_count = sum(1 for i in range(total_batches) if i in completed_map)
        partial_outputs: list[str] = [""] * total_batches

        completed_so_far = resumed_count
        await self._update_job_progress(
            job_id=job_id,
            completed_batches=completed_so_far,
            total_batches=total_batches,
            current_stage="map",
            progress_percent=max(5, int((completed_so_far / total_batches) * 75)),
        )

        for idx, batch_texts in enumerate(batches):
            if idx in completed_map and isinstance(completed_map[idx].get("summary"), str):
                partial_outputs[idx] = str(completed_map[idx]["summary"])
                continue

            await self.checkpoint_repo.upsert_checkpoint(
                job_id=job_id,
                batch_index=idx,
                total_batches=total_batches,
                status="processing",
            )
            try:
                batch_summary = await map_fn(idx, total_batches, batch_texts)
                partial_outputs[idx] = batch_summary
                await self.checkpoint_repo.upsert_checkpoint(
                    job_id=job_id,
                    batch_index=idx,
                    total_batches=total_batches,
                    status="completed",
                    partial_result={"summary": batch_summary},
                    error_message=None,
                )
                completed_so_far += 1
                await self._update_job_progress(
                    job_id=job_id,
                    completed_batches=completed_so_far,
                    total_batches=total_batches,
                    current_stage="map",
                    progress_percent=max(10, int((completed_so_far / total_batches) * 75)),
                )
            except Exception as exc:
                await self.checkpoint_repo.upsert_checkpoint(
                    job_id=job_id,
                    batch_index=idx,
                    total_batches=total_batches,
                    status="failed",
                    error_message=str(exc)[:500],
                )
                raise

        # Reduce phase
        await self._update_job_progress(
            job_id=job_id,
            completed_batches=total_batches,
            total_batches=total_batches,
            current_stage="reduce",
            progress_percent=82,
        )
        non_empty_partials = [p.strip() for p in partial_outputs if p and p.strip()]
        if len(non_empty_partials) == 1 or reduce_fn is None:
            reduced_text = "\n\n".join(non_empty_partials)
        else:
            reduced_text = await reduce_fn(non_empty_partials)

        # Post-processing phase (Dense Embedding dedup + Markdown normalization)
        await self._update_job_progress(
            job_id=job_id,
            completed_batches=total_batches,
            total_batches=total_batches,
            current_stage="postprocess",
            progress_percent=92,
        )
        final_md, dedup_count = await postprocess_markdown_with_dedup(
            reduced_text,
            embedding_adapter=self.embedding_adapter,
        )

        return MapReduceResult(
            final_markdown=final_md,
            total_batches=total_batches,
            completed_batches=total_batches,
            resumed_from_checkpoint=resumed_count,
            deduplicated_items=dedup_count,
        )
