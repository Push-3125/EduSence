"""Resumable Map-Reduce batch summarization with durable checkpoints & semantic dedup (YC 2, Audit #1)."""

from __future__ import annotations

import logging
import math
import re
import time
import uuid
from dataclasses import dataclass
from typing import Awaitable, Callable

from app.providers.embedding_adapter import EmbeddingAdapter
from app.providers.gemini_adapter import GeminiAdapter
from app.providers.usage_logger import AIUsageLogger
from app.repositories.batch_checkpoint_repo import BatchCheckpointRepository
from app.services.confidence_service import ConfidenceReport, compute_generation_confidence
from app.services.sanitizer import PromptSanitizer
from app.services.token_budget_service import (
    TokenBudgetService,
    count_tokens,
    get_feature_token_budget,
    truncate_text_to_tokens,
)

logger = logging.getLogger("edusense.services.batch_summary")

ProgressCallback = Callable[[int, int, str, int], Awaitable[None]]


@dataclass
class BatchSummaryResult:
    """Output of resumable Map-Reduce summarization."""

    content: str
    total_batches: int
    completed_batches: int
    resumed_batches: int
    confidence: ConfidenceReport | None = None
    model_name: str = ""
    latency_ms: int = 0


def split_texts_into_token_batches(
    texts: list[str],
    *,
    max_batch_tokens: int = 4500,
) -> list[list[str]]:
    """Split text chunks into token-bounded batches using exact tiktoken counting."""
    budget = max(500, int(max_batch_tokens))
    batches: list[list[str]] = []
    current: list[str] = []
    current_tokens = 0

    for raw in texts:
        cleaned = (raw or "").strip()
        if not cleaned:
            continue
        tok = count_tokens(cleaned)
        if tok > budget:
            cleaned = truncate_text_to_tokens(cleaned, budget)
            tok = count_tokens(cleaned)

        if current and current_tokens + tok > budget:
            batches.append(current)
            current = [cleaned]
            current_tokens = tok
        else:
            current.append(cleaned)
            current_tokens += tok

    if current:
        batches.append(current)
    return batches


def normalize_markdown_structure(markdown: str) -> str:
    """Normalize blank lines, heading spacing, and bullet consistency."""
    if not markdown:
        return ""
    text = markdown.replace("\r\n", "\n").replace("\r", "\n").strip()
    # Collapse 3+ consecutive blank lines into at most 2
    text = re.sub(r"\n{3,}", "\n\n", text)
    # Normalize bullet markers to '- '
    text = re.sub(r"(?m)^(\s*)[•*]\s+", r"\1- ", text)
    return text.strip()


def _cosine(vec_a: list[float], vec_b: list[float]) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    na = math.sqrt(sum(a * a for a in vec_a))
    nb = math.sqrt(sum(b * b for b in vec_b))
    if na <= 0.0 or nb <= 0.0:
        return 0.0
    return dot / (na * nb)


async def postprocess_markdown_with_dedup(
    markdown: str,
    embedding_adapter: EmbeddingAdapter | None = None,
    *,
    dedup_threshold: float = 0.90,
) -> str:
    """Normalize Markdown and remove semantically duplicate bullet/paragraph lines via Dense Embedding."""
    normalized = normalize_markdown_structure(markdown)
    if not normalized:
        return ""

    blocks = [b.strip() for b in re.split(r"\n{2,}", normalized) if b.strip()]
    if len(blocks) <= 1:
        return normalized

    # Fast exact/normalized string dedup first (preserving headings)
    candidate_blocks: list[str] = []
    seen_norm: set[str] = set()
    for block in blocks:
        if block.startswith("#"):
            candidate_blocks.append(block)
            continue
        key = re.sub(r"\s+", " ", block.lower())
        if key in seen_norm:
            continue
        seen_norm.add(key)
        candidate_blocks.append(block)

    if embedding_adapter is None or len(candidate_blocks) <= 2:
        return "\n\n".join(candidate_blocks)

    # Dense semantic deduplication for non-heading content blocks
    content_indices = [
        idx for idx, blk in enumerate(candidate_blocks)
        if not blk.startswith("#") and len(blk) >= 40
    ]
    if len(content_indices) <= 1:
        return "\n\n".join(candidate_blocks)

    try:
        vectors = await embedding_adapter.aembed_batch(
            [candidate_blocks[i] for i in content_indices],
            input_type="passage",
        )
    except Exception as exc:
        logger.warning("Semantic dedup skipped due to embedding error: %s", exc)
        return "\n\n".join(candidate_blocks)

    kept_vectors: list[list[float]] = []
    drop_indices: set[int] = set()
    for idx, vec in zip(content_indices, vectors):
        if any(_cosine(vec, prev) >= dedup_threshold for prev in kept_vectors):
            drop_indices.add(idx)
        else:
            kept_vectors.append(vec)

    final_blocks = [
        blk for idx, blk in enumerate(candidate_blocks) if idx not in drop_indices
    ]
    return "\n\n".join(final_blocks)


class BatchSummaryService:
    """Orchestrates resumable Map-Reduce summarization backed by batch_job_checkpoints."""

    def __init__(
        self,
        checkpoint_repo: BatchCheckpointRepository,
        gemini_adapter: GeminiAdapter,
        embedding_adapter: EmbeddingAdapter | None = None,
        token_budget_service: TokenBudgetService | None = None,
        usage_logger: AIUsageLogger | None = None,
        sanitizer: PromptSanitizer | None = None,
    ) -> None:
        self.checkpoint_repo = checkpoint_repo
        self.gemini_adapter = gemini_adapter
        self.embedding_adapter = embedding_adapter
        self.token_budget_service = token_budget_service
        self.usage_logger = usage_logger
        self.sanitizer = sanitizer or PromptSanitizer()

    async def summarize_in_batches(
        self,
        *,
        job_id: uuid.UUID,
        user_id: uuid.UUID,
        title: str,
        texts: list[str],
        summary_type: str = "detailed",
        scope_mode: str = "document_outline",
        clo_context: str = "",
        max_batch_tokens: int | None = None,
        on_progress: ProgressCallback | None = None,
        plan_code: str = "free",
    ) -> BatchSummaryResult:
        """Execute resumable Map-Reduce summarization, committing checkpoint after every batch."""
        start_time = time.monotonic()
        budget = get_feature_token_budget("summary")
        batch_limit = max_batch_tokens or max(1500, budget.max_input_tokens - 1000)
        batches = split_texts_into_token_batches(texts, max_batch_tokens=batch_limit)
        total_batches = len(batches)
        if total_batches == 0:
            return BatchSummaryResult(content="", total_batches=0, completed_batches=0, resumed_batches=0)

        existing_rows = await self.checkpoint_repo.list_by_job(job_id)
        existing_by_idx = {r.batch_index: r for r in existing_rows}

        partial_summaries: dict[int, str] = {}
        resumed_count = 0

        for idx, row in existing_by_idx.items():
            if row.status == "completed" and isinstance(row.partial_result, dict):
                saved_text = str(row.partial_result.get("summary") or "").strip()
                if saved_text and idx < total_batches:
                    partial_summaries[idx] = saved_text
                    resumed_count += 1

        # Map Stage: execute only unfinished batches and commit each checkpoint immediately (Audit #1)
        safe_title = self.sanitizer.sanitize_document_context(title or "Tài liệu", max_length=180)
        for batch_idx, batch_chunks in enumerate(batches):
            if batch_idx in partial_summaries:
                continue

            await self.checkpoint_repo.upsert_checkpoint(
                job_id=job_id,
                batch_index=batch_idx,
                total_batches=total_batches,
                status="processing",
                commit=True,
            )

            contexts = ([clo_context] if clo_context else []) + batch_chunks
            map_system = (
                "Bạn là chuyên gia sư phạm của hệ thống EduSense.\n"
                f"Nhiệm vụ (Giai đoạn Map — phần {batch_idx + 1}/{total_batches}): "
                "Tóm tắt cô đọng, chính xác toàn bộ kiến thức chuyên môn trọng tâm trong phần tài liệu sau "
                "bằng Markdown tiếng Việt có cấu trúc rõ ràng (tiêu đề mục, gạch đầu dòng, công thức/ví dụ). "
                "Không thêm thông tin ngoài tài liệu, không đưa thông tin hành chính."
            )
            isolated = self.sanitizer.build_isolated_prompt(
                system_base=map_system,
                user_query=f"Tóm tắt phần {batch_idx + 1}/{total_batches} của tài liệu '{safe_title}' (chế độ: {scope_mode}, kiểu: {summary_type}).",  # noqa: E501
                retrieved_contexts=contexts,
            )

            route_to_ollama = False
            if self.token_budget_service is not None:
                est = count_tokens(isolated.system_instruction) + count_tokens(isolated.user_content) + budget.max_output_tokens  # noqa: E501
                decision = await self.token_budget_service.check_and_reserve_daily_tokens(
                    user_id=user_id, estimated_tokens=est, plan_code=plan_code
                )
                route_to_ollama = decision.route_to_ollama

            try:
                batch_resp = await self.gemini_adapter.agenerate_text(
                    prompt=isolated.user_content,
                    system_instruction=isolated.system_instruction,
                    max_output_tokens=min(budget.max_output_tokens, 1600),
                    route_to_ollama=route_to_ollama,
                )
                batch_text = batch_resp.text if hasattr(batch_resp, "text") else str(batch_resp)
                clean_out = normalize_markdown_structure(batch_text)
                partial_summaries[batch_idx] = clean_out
                await self.checkpoint_repo.upsert_checkpoint(
                    job_id=job_id,
                    batch_index=batch_idx,
                    total_batches=total_batches,
                    status="completed",
                    partial_result={"summary": clean_out},
                    error_message=None,
                    commit=True,
                )
            except Exception as exc:
                await self.checkpoint_repo.upsert_checkpoint(
                    job_id=job_id,
                    batch_index=batch_idx,
                    total_batches=total_batches,
                    status="failed",
                    error_message=str(exc)[:500],
                    commit=True,
                )
                raise

            completed_now = len(partial_summaries)
            if on_progress is not None:
                pct = min(80, 15 + int((completed_now / total_batches) * 65))
                await on_progress(completed_now, total_batches, "map", pct)

        # Reduce Stage: synthesize ordered batch summaries into one cohesive document
        ordered_partials = [
            f"### Phần {i + 1}/{total_batches}\n{partial_summaries[i]}"
            for i in range(total_batches)
            if i in partial_summaries
        ]

        if on_progress is not None:
            await on_progress(total_batches, total_batches, "reduce", 85)

        if len(ordered_partials) == 1:
            merged_raw = partial_summaries[0]
        else:
            reduce_contexts = ([clo_context] if clo_context else []) + ordered_partials
            reduce_system = (
                "Bạn là chuyên gia sư phạm của hệ thống EduSense.\n"
                "Nhiệm vụ (Giai đoạn Reduce): Hợp nhất các bản tóm tắt thành phần dưới đây thành "
                "MỘT bản tóm tắt học thuật mạch lạc, hoàn chỉnh, loại bỏ nội dung trùng lặp, "
                "giữ đúng công thức/khái niệm cốt lõi và bám sát CLO (nếu có). "
                "Viết bằng Markdown tiếng Việt chuẩn học thuật."
            )
            isolated_reduce = self.sanitizer.build_isolated_prompt(
                system_base=reduce_system,
                user_query=f"Hợp nhất bản tóm tắt hoàn chỉnh cho '{safe_title}' (chế độ: {scope_mode}).",
                retrieved_contexts=reduce_contexts,
            )
            route_to_ollama = False
            if self.token_budget_service is not None:
                est = count_tokens(isolated_reduce.system_instruction) + count_tokens(isolated_reduce.user_content) + budget.max_output_tokens  # noqa: E501
                decision = await self.token_budget_service.check_and_reserve_daily_tokens(
                    user_id=user_id, estimated_tokens=est, plan_code=plan_code
                )
                route_to_ollama = decision.route_to_ollama

            merged_resp = await self.gemini_adapter.agenerate_text(
                prompt=isolated_reduce.user_content,
                system_instruction=isolated_reduce.system_instruction,
                max_output_tokens=budget.max_output_tokens,
                route_to_ollama=route_to_ollama,
            )
            merged_raw = merged_resp.text if hasattr(merged_resp, "text") else str(merged_resp)

        final_md = await postprocess_markdown_with_dedup(
            merged_raw,
            embedding_adapter=self.embedding_adapter,
        )

        # Compute real confidence score via Dense Embedding (Audit #18)
        confidence: ConfidenceReport | None = None
        if self.embedding_adapter is not None and final_md.strip():
            sample_sources = texts[: min(len(texts), 12)]
            confidence = await compute_generation_confidence(
                generated_text=final_md,
                source_chunks=sample_sources,
                embedding_adapter=self.embedding_adapter,
                feature="document_summarization",
            )

        latency_ms = int((time.monotonic() - start_time) * 1000)
        adapter_model = getattr(self.gemini_adapter, "model", None)
        model_name = (
            adapter_model
            if isinstance(adapter_model, str) and adapter_model.strip()
            else "gemini-text"
        )
        if self.usage_logger is not None:
            await self.usage_logger.log_ai_call(
                user_id=user_id,
                feature="document_summarization",
                model_name=model_name,
                prompt_tokens=0,
                completion_tokens=0,
                total_tokens=0,
                latency_ms=latency_ms,
                request_status="success",
                confidence_score=confidence.score if confidence else None,
                confidence_level=confidence.level if confidence else None,
            )

        return BatchSummaryResult(
            content=final_md,
            total_batches=total_batches,
            completed_batches=total_batches,
            resumed_batches=resumed_count,
            confidence=confidence,
            model_name=model_name,
            latency_ms=latency_ms,
        )


__all__ = [
    "BatchSummaryResult",
    "BatchSummaryService",
    "normalize_markdown_structure",
    "postprocess_markdown_with_dedup",
    "split_texts_into_token_batches",
]
