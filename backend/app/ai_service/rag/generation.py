"""GenerationModule inside AI Service (C4 Level 3 Figure 4/5 & Level 4 Figure 12/13).

Calls the shared LLMProvider adapter and enforces mandatory two-tier GroundingChecker
evaluation before returning any answer (QA-05):
  1. Well-grounded -> status='grounded' + answer + verified citations.
  2. Low grounding confidence -> status='low-grounding warning' + answer + disclaimer + citations.
  3. No relevant chunks -> status='no grounding found' + standard no-information message.
"""

from __future__ import annotations

import time
import uuid
from typing import Literal

from app.core.ai_types import (
    FALLBACK_NO_INFO_TEXT,
    AnswerResult,
    NormalizedCitation,
    RetrievedChunk,
)
from app.core.interfaces import LLMAdapterProtocol
from app.providers.gemini_adapter import get_gemini_adapter
from app.providers.usage_logger import auto_persist_adapter_usage
from app.services.confidence_service import (
    RAG_CAUTION_WARNING,
    compute_rag_confidence,
    evaluate_rag_retrieval_gate,
)
from app.services.grounding_checker import GroundingChecker


class GenerationModule:
    """Executes LLM generation followed by mandatory two-tier GroundingChecker verification."""

    def __init__(
        self,
        llm_provider: LLMAdapterProtocol | None = None,
        grounding_checker: GroundingChecker | None = None,
    ) -> None:
        self._llm_provider = llm_provider
        self._grounding_checker = grounding_checker or GroundingChecker()

    async def generate(
        self,
        *,
        prompt: str,
        chunks: list[RetrievedChunk],
        system_instruction: str | None = None,
        temperature: float = 0.3,
        max_output_tokens: int | None = None,
        quota_warning: bool = False,
        route_to_ollama: bool = False,
        fallback_reason: str = "none",
        user_id: uuid.UUID | None = None,
    ) -> AnswerResult:
        """Generate answer via LLMProvider, verify grounding, and return fixed AnswerResult."""
        _ = user_id
        gate_decision, retrieval_score = evaluate_rag_retrieval_gate(chunks)
        if not chunks or gate_decision == "abstain":
            return AnswerResult(
                status="no grounding found",
                answer=FALLBACK_NO_INFO_TEXT,
                sources=[],
                disclaimer=None,
                quota_warning=quota_warning,
                grounding_score=0.0,
                confidence_score=0.0,
                confidence_level="low",
                model="edusense-rag-retrieval",
                provider_used="retrieval_gate",
                fallback_reason="no_relevant_chunks",
            )

        adapter = self._llm_provider or get_gemini_adapter()
        t0 = time.monotonic()
        llm_resp = await adapter.agenerate_text(
            prompt=prompt,
            system_instruction=system_instruction,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
            route_to_ollama=route_to_ollama,
            fallback_reason=fallback_reason,
        )
        latency_ms = int((time.monotonic() - t0) * 1000)

        evaluation = await self._grounding_checker.verify_and_ground(
            generated_text=llm_resp.text,
            retrieved_chunks=chunks,
        )
        sources = [
            NormalizedCitation(
                chunk_id=vc.chunk_id,
                document_id=vc.document_id,
                document_title=vc.document_title,
                page_number=vc.page_number,
                excerpt=vc.quoted_text,
                relevance_score=vc.relevance_score,
                citation_order=vc.citation_order,
            )
            for vc in evaluation.verified_citations
        ]
        conf = compute_rag_confidence(
            retrieval_score=max(retrieval_score, max(c.similarity_score for c in chunks)),
            grounding_score=evaluation.grounding_score,
            cited_count=len(sources),
        )

        # Two-tier grounding classification (QA-05 / Architecture Design §4.4.2)
        status_label: Literal["grounded", "low-grounding warning", "no grounding found"]
        if evaluation.is_grounded and evaluation.grounding_score >= 0.5 and gate_decision == "answer":
            status_label = "grounded"
            disclaimer = None
            answer_text = evaluation.final_text
        else:
            status_label = "low-grounding warning"
            disclaimer = RAG_CAUTION_WARNING
            answer_text = evaluation.final_text or llm_resp.text

        await auto_persist_adapter_usage(
            model_name=llm_resp.model,
            prompt_tokens=llm_resp.prompt_tokens,
            completion_tokens=llm_resp.completion_tokens,
            total_tokens=llm_resp.total_tokens,
            latency_ms=latency_ms,
            provider_used=llm_resp.provider_used,
            fallback_reason=llm_resp.fallback_reason,
            confidence_score=conf.score,
            confidence_level=conf.level,
        )

        return AnswerResult(
            status=status_label,
            answer=answer_text,
            sources=sources,
            disclaimer=disclaimer,
            quota_warning=quota_warning,
            grounding_score=evaluation.grounding_score,
            confidence_score=conf.score,
            confidence_level=conf.level,
            model=llm_resp.model,
            provider_used=llm_resp.provider_used,
            fallback_reason=llm_resp.fallback_reason,
            prompt_tokens=llm_resp.prompt_tokens,
            completion_tokens=llm_resp.completion_tokens,
            total_tokens=llm_resp.total_tokens,
        )


__all__ = ["GenerationModule"]
