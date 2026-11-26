"""Response Normalizer converting Primary & NotebookLM outputs into unified EduSense format (Task 4.3).

Normalizes Markdown text and cross-checks citations against authorized `retrieved_chunks`
via `GroundingChecker` so both `primary_rag` and `notebooklm_fallback` return identical payloads:
    { content, citations: [{ chunk_id, document_id, document_title, page_number, excerpt }], provider }
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from typing import Any, Literal

from app.services.grounding_checker import (
    GroundingChecker,
    VerifiedCitation,
    compute_ngram_overlap,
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
    """Unified chat payload produced by ResponseNormalizer."""

    content: str
    citations: list[NormalizedCitation] = field(default_factory=list)
    provider: Literal["primary_rag", "notebooklm_fallback"] = "primary_rag"
    verified_citations: list[VerifiedCitation] = field(default_factory=list)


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
        """Convert GroundingChecker VerifiedCitation objects to NormalizedCitation."""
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
        """Match NotebookLM references or answer content against authorized retrieved chunks."""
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

        for probe in probe_texts:
            for chunk in retrieved_chunks:
                overlap, quote = compute_ngram_overlap(probe, chunk.content)
                if overlap >= 0.15:
                    existing = matched.get(chunk.chunk_id)
                    if existing is None or overlap > existing[2]:
                        matched[chunk.chunk_id] = (
                            chunk,
                            quote or chunk.content[:200].strip(),
                            overlap,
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
        ensure_source_passages: bool = False,
    ) -> NormalizedChatResponse:
        """Normalize raw provider response into EduSense's unified content + citations schema."""
        clean_markdown = _normalize_markdown(raw_text)

        if provider == "primary_rag":
            if self.grounding_checker is not None and retrieved_chunks:
                grounding_eval = await self.grounding_checker.verify_and_ground(
                    generated_text=clean_markdown,
                    retrieved_chunks=retrieved_chunks,
                    ensure_source_passages=ensure_source_passages,
                )
                return NormalizedChatResponse(
                    content=grounding_eval.final_text,
                    citations=self._to_normalized_citations(grounding_eval.verified_citations),
                    provider=provider,
                    verified_citations=grounding_eval.verified_citations,
                )
            if ensure_source_passages and retrieved_chunks:
                fallback_verified = [
                    VerifiedCitation(
                        citation_order=idx,
                        chunk_id=chunk.chunk_id,
                        document_id=chunk.document_id,
                        document_title=chunk.document_title,
                        page_number=chunk.page_number,
                        quoted_text=chunk.content.strip()[:300] if chunk.content else None,
                        relevance_score=round(max(0.0, min(1.0, float(chunk.similarity_score))), 4),
                    )
                    for idx, chunk in enumerate(retrieved_chunks[:3], start=1)
                ]
                return NormalizedChatResponse(
                    content=clean_markdown,
                    citations=self._to_normalized_citations(fallback_verified),
                    provider=provider,
                    verified_citations=fallback_verified,
                )
            return NormalizedChatResponse(
                content=clean_markdown,
                citations=[],
                provider=provider,
                verified_citations=[],
            )

        # NotebookLM Fallback normalization:
        # Ground against authorized retrieved_chunks without erasing valid NotebookLM Markdown
        # when retrieved_chunks are sparse or absent.
        verified: list[VerifiedCitation] = []
        final_content = clean_markdown

        if self.grounding_checker is not None and retrieved_chunks:
            grounding_eval = await self.grounding_checker.verify_and_ground(
                generated_text=clean_markdown,
                retrieved_chunks=retrieved_chunks,
            )
            verified = list(grounding_eval.verified_citations)
            if grounding_eval.is_grounded and grounding_eval.final_text:
                final_content = grounding_eval.final_text

        if not verified and retrieved_chunks:
            verified = self._fallback_chunk_matching(
                clean_markdown, retrieved_chunks, raw_references=raw_references
            )

        return NormalizedChatResponse(
            content=final_content,
            citations=self._to_normalized_citations(verified),
            provider=provider,
            verified_citations=verified,
        )


__all__ = [
    "NormalizedChatResponse",
    "NormalizedCitation",
    "ResponseNormalizer",
]
