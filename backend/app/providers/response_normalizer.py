"""Response Normalizer converting Primary & NotebookLM outputs into unified EduSense format (YC 6, 7, 8).

Normalizes Markdown text and cross-checks citations against authorized `retrieved_chunks`
via Dense-Embedding `GroundingChecker`, preserving transparent confidence scores and breakdowns.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from typing import Any, Literal

from app.services.confidence_service import ConfidenceLevel, compute_rag_confidence
from app.services.grounding_checker import (
    GroundingChecker,
    VerifiedCitation,
    compute_semantic_grounding,
)
from app.services.retrieval_service import RetrievedChunk


@dataclass(frozen=True)
class NormalizedCitation:
    """Standardized citation payload exposed by EduSense Chat API."""

    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    page_number: int | None
    excerpt: str | None = None
    relevance_score: float = 0.0
    citation_order: int = 1


@dataclass
class NormalizedChatResponse:
    """Unified chat payload produced by ResponseNormalizer with YC 8 confidence metrics."""

    content: str
    citations: list[NormalizedCitation] = field(default_factory=list)
    provider: Literal["primary_rag", "notebooklm_fallback"] = "primary_rag"
    verified_citations: list[VerifiedCitation] = field(default_factory=list)
    grounding_score: float = 0.0
    is_grounded: bool = True
    confidence_score: float = 0.0
    confidence_level: ConfidenceLevel = "low"
    confidence_breakdown: dict[str, Any] = field(default_factory=dict)


def _normalize_markdown(text: str) -> str:
    """Normalize line endings and excessive blank lines in Markdown output."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    return re.sub(r"\n{3,}", "\n\n", normalized)


class ResponseNormalizer:
    """Normalizes Markdown content and grounds citations against retrieved document chunks."""

    def __init__(self, grounding_checker: GroundingChecker | None = None) -> None:
        self.grounding_checker = grounding_checker

    def _to_normalized_citations(
        self, verified: list[VerifiedCitation]
    ) -> list[NormalizedCitation]:
        return [
            NormalizedCitation(
                chunk_id=vc.chunk_id,
                document_id=vc.document_id,
                document_title=vc.document_title,
                page_number=vc.page_number,
                excerpt=vc.quoted_text,
                relevance_score=vc.relevance_score,
                citation_order=vc.citation_order,
            )
            for vc in verified
        ]

    def _fallback_chunk_matching(
        self,
        text: str,
        retrieved_chunks: list[RetrievedChunk],
        raw_references: list[dict[str, Any]] | None = None,
    ) -> list[VerifiedCitation]:
        """Match references or answer content against authorized retrieved chunks via Dense Embedding."""
        if not retrieved_chunks:
            return []

        ref_snippets: list[str] = []
        if raw_references:
            for ref in raw_references:
                cited = ref.get("cited_text")
                if isinstance(cited, str) and cited.strip():
                    ref_snippets.append(cited.strip())

        probe_texts = ref_snippets if ref_snippets else [text]
        matched: dict[uuid.UUID, tuple[RetrievedChunk, str | None, float]] = {}

        adapter = (
            self.grounding_checker.embedding_adapter
            if self.grounding_checker is not None
            else None
        )
        for probe in probe_texts:
            for chunk in retrieved_chunks:
                sim_score, quote = compute_semantic_grounding(
                    probe, chunk.content, embedding_adapter=adapter
                )
                if sim_score >= 0.25:
                    existing = matched.get(chunk.chunk_id)
                    if existing is None or sim_score > existing[2]:
                        matched[chunk.chunk_id] = (
                            chunk,
                            quote or chunk.content[:200].strip(),
                            sim_score,
                        )

        ordered = sorted(matched.values(), key=lambda item: item[2], reverse=True)
        return [
            VerifiedCitation(
                citation_order=idx,
                chunk_id=chunk.chunk_id,
                document_id=chunk.document_id,
                document_title=chunk.document_title,
                page_number=chunk.page_number,
                quoted_text=quote,
                relevance_score=score,
            )
            for idx, (chunk, quote, score) in enumerate(ordered, start=1)
        ]

    async def normalize(
        self,
        *,
        raw_text: str,
        provider: Literal["primary_rag", "notebooklm_fallback"],
        retrieved_chunks: list[RetrievedChunk],
        raw_references: list[dict[str, Any]] | None = None,
        gate_decision: Literal["answer", "caution", "abstain"] | None = None,
    ) -> NormalizedChatResponse:
        """Normalize raw provider response into EduSense's unified content + citations + confidence schema."""
        clean_markdown = _normalize_markdown(raw_text)
        ret_scores = [c.similarity_score for c in retrieved_chunks]

        if provider == "primary_rag":
            if self.grounding_checker is not None and retrieved_chunks:
                grounding_eval = await self.grounding_checker.verify_and_ground(
                    generated_text=clean_markdown,
                    retrieved_chunks=retrieved_chunks,
                )
                conf = compute_rag_confidence(
                    retrieval_scores=ret_scores,
                    grounding_score=grounding_eval.grounding_score,
                    gate_decision=gate_decision,
                )
                verified_list = list(grounding_eval.verified_citations)
                # Ensure caution zone always shows verbatim source excerpts for student verification
                if not verified_list and retrieved_chunks:
                    verified_list = [
                        VerifiedCitation(
                            citation_order=idx,
                            chunk_id=ch.chunk_id,
                            document_id=ch.document_id,
                            document_title=ch.document_title,
                            page_number=ch.page_number,
                            quoted_text=ch.content[:240].strip(),
                            relevance_score=round(ch.similarity_score, 4),
                        )
                        for idx, ch in enumerate(retrieved_chunks[:3], start=1)
                    ]
                return NormalizedChatResponse(
                    content=grounding_eval.final_text,
                    citations=self._to_normalized_citations(verified_list),
                    provider=provider,
                    verified_citations=verified_list,
                    grounding_score=grounding_eval.grounding_score,
                    is_grounded=grounding_eval.is_grounded,
                    confidence_score=conf.confidence_score,
                    confidence_level=conf.confidence_level,
                    confidence_breakdown=conf.confidence_breakdown,
                )
            conf = compute_rag_confidence(
                retrieval_scores=ret_scores,
                grounding_score=0.0,
                gate_decision=gate_decision,
            )
            return NormalizedChatResponse(
                content=clean_markdown,
                citations=[],
                provider=provider,
                verified_citations=[],
                grounding_score=0.0,
                is_grounded=False,
                confidence_score=conf.confidence_score,
                confidence_level=conf.confidence_level,
                confidence_breakdown=conf.confidence_breakdown,
            )

        # NotebookLM Fallback normalization
        verified: list[VerifiedCitation] = []
        final_content = clean_markdown
        g_score = 0.65
        is_grounded = True

        if self.grounding_checker is not None and retrieved_chunks:
            grounding_eval = await self.grounding_checker.verify_and_ground(
                generated_text=clean_markdown,
                retrieved_chunks=retrieved_chunks,
            )
            verified = list(grounding_eval.verified_citations)
            g_score = grounding_eval.grounding_score
            is_grounded = grounding_eval.is_grounded
            if grounding_eval.is_grounded and grounding_eval.final_text:
                final_content = grounding_eval.final_text

        if not verified and retrieved_chunks:
            verified = self._fallback_chunk_matching(
                clean_markdown, retrieved_chunks, raw_references=raw_references
            )

        conf = compute_rag_confidence(
            retrieval_scores=ret_scores,
            grounding_score=g_score,
            gate_decision=gate_decision,
        )
        return NormalizedChatResponse(
            content=final_content,
            citations=self._to_normalized_citations(verified),
            provider=provider,
            verified_citations=verified,
            grounding_score=g_score,
            is_grounded=is_grounded,
            confidence_score=conf.confidence_score,
            confidence_level=conf.confidence_level,
            confidence_breakdown=conf.confidence_breakdown,
        )


__all__ = [
    "NormalizedChatResponse",
    "NormalizedCitation",
    "ResponseNormalizer",
]
