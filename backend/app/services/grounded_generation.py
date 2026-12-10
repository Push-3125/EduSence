"""Shared grounded generation pipeline for document, course, and chapter summaries (P6.6)."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Generic, TypeVar

from app.core.interfaces import EmbeddingAdapterProtocol
from app.services.confidence_service import classify_confidence_level
from app.services.grounding_checker import (
    STRICT_GROUNDING_RETRY_INSTRUCTION,
    GroundingEvaluation,
    evaluate_summary_grounding,
)
from app.services.token_budget_service import (
    TokenBudgetService,
    consume_reserved_daily_tokens,
    count_tokens,
)

logger = logging.getLogger("edusense.services.grounded_generation")

T = TypeVar("T")


@dataclass(frozen=True)
class GroundedGenerationOutcome(Generic[T]):
    """Outcome of a quota/token-guarded LLM generation with grounding verification."""

    result: T
    grounding_eval: GroundingEvaluation | None
    confidence_score: float | None
    confidence_level: str | None
    route_to_ollama: bool


async def run_grounded_generation(
    *,
    user_id: uuid.UUID,
    plan_code: str,
    system_instruction: str,
    user_content: str,
    max_output_tokens: int,
    source_texts: list[str],
    generate_fn: Callable[[str, bool], Awaitable[T]],
    extract_text_fn: Callable[[T], str],
    token_budget_service: TokenBudgetService | None = None,
    quota_service: Any | None = None,
    embedding_adapter: EmbeddingAdapterProtocol | None = None,
    log_label: str = "Summary",
) -> GroundedGenerationOutcome[T]:
    """Execute daily-token reservation, quota guard, LLM generation, and grounding retry.

    Guarantees:
    - Reserves daily tokens before calling the LLM and refunds reserved tokens if
      generation or retry raises an exception (P1.4).
    - Evaluates generated text against `source_texts` when `embedding_adapter` is
      configured, running a single strict grounding retry if initial grounding fails
      and retaining the higher-scoring output.
    """
    route_to_ollama = False
    reserved_est_tokens = 0

    async def _reserve_tokens() -> None:
        nonlocal route_to_ollama, reserved_est_tokens
        if token_budget_service is not None:
            est_tokens = (
                count_tokens(system_instruction)
                + count_tokens(user_content)
                + max_output_tokens
            )
            decision = await token_budget_service.check_and_reserve_daily_tokens(
                user_id=user_id,
                estimated_tokens=est_tokens,
                plan_code=plan_code,
            )
            route_to_ollama = decision.route_to_ollama
            if not route_to_ollama:
                reserved_est_tokens = est_tokens

    async def _refund_tokens() -> None:
        nonlocal reserved_est_tokens
        if token_budget_service is not None and reserved_est_tokens > 0:
            to_refund = reserved_est_tokens
            reserved_est_tokens = 0
            consume_reserved_daily_tokens(user_id)
            await token_budget_service.reconcile_actual_tokens(
                user_id=user_id,
                estimated_tokens=to_refund,
                actual_tokens=0,
            )

    initial_llm_succeeded = False
    try:
        if quota_service is not None:
            async with quota_service.reserve(user_id=user_id, plan_code=plan_code):
                await _reserve_tokens()
                result = await generate_fn(system_instruction, route_to_ollama)
                initial_llm_succeeded = True
        else:
            await _reserve_tokens()
            result = await generate_fn(system_instruction, route_to_ollama)
            initial_llm_succeeded = True

        grounding_eval: GroundingEvaluation | None = None
        conf_score: float | None = None
        conf_level: str | None = None
        eval_text = (extract_text_fn(result) or "").strip()

        if embedding_adapter is not None and eval_text:
            grounding_eval = await evaluate_summary_grounding(
                generated_text=eval_text,
                source_texts=source_texts,
                embedding_adapter=embedding_adapter,
            )
            if not grounding_eval.is_grounded:
                logger.warning(
                    "%s failed initial grounding (score=%.4f, unsupported=%d); retrying strictly.",
                    log_label,
                    grounding_eval.grounding_score,
                    len(grounding_eval.unsupported_claims),
                )
                strict_sys = f"{system_instruction}\n\n{STRICT_GROUNDING_RETRY_INSTRUCTION}"
                retry_result = await generate_fn(strict_sys, route_to_ollama)
                retry_eval = await evaluate_summary_grounding(
                    generated_text=(extract_text_fn(retry_result) or "").strip(),
                    source_texts=source_texts,
                    embedding_adapter=embedding_adapter,
                )
                if retry_eval.grounding_score >= grounding_eval.grounding_score:
                    result = retry_result
                    grounding_eval = retry_eval

            conf_score = grounding_eval.grounding_score
            conf_level = classify_confidence_level(grounding_eval.grounding_score)

        return GroundedGenerationOutcome(
            result=result,
            grounding_eval=grounding_eval,
            confidence_score=conf_score,
            confidence_level=conf_level,
            route_to_ollama=route_to_ollama,
        )
    except Exception:
        # Only refund reserved tokens when the initial LLM call itself failed;
        # once initial_llm_succeeded is True, real tokens were consumed (R-10).
        if not initial_llm_succeeded:
            await _refund_tokens()
        raise


__all__ = ["GroundedGenerationOutcome", "run_grounded_generation"]
