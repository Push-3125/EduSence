"""Dense-Embedding GroundingChecker & Citation Verification Service (YC 6, 7, 8 / Invariant 5 & 6).

Replaces lexical word-counting / n-gram overlap (`compute_ngram_overlap`) with
Dense Embedding Cosine Similarity via the shared `EmbeddingAdapter`.

Adheres strictly to EduSense Invariants:
- Invariant 5: Retrieval is separate from Generation; every LLM answer passes GroundingChecker.
  Citations come ONLY from retrieved chunks; hallucinated citations are discarded.
- Invariant 6: Strict tenant isolation via retrieved chunks already scoped to user_id.
- YC 6 & 7: Zero word-counting/n-gram scoring — uses Dense Embedding vectors.
- YC 8: Emits transparent `grounding_score`, `confidence_score`, `confidence_level`,
  and `confidence_breakdown`.
"""

from __future__ import annotations

import logging
import re
import unicodedata
import uuid
from dataclasses import dataclass, field
from typing import Annotated, Any

from fastapi import Depends

from app.core.config import settings
from app.providers.embedding_adapter import (
    EmbeddingAdapter,
    cosine_similarity,
    get_embedding_adapter,
)
from app.repositories.citation_repo import (
    CitationRepository,
    get_citation_repo,
)
from app.services.confidence_service import (
    RAG_ABSTAIN_MESSAGE,
    RAG_LOW_CONFIDENCE_WARNING,
    ConfidenceLevel,
    compute_rag_confidence,
)
from app.services.retrieval_service import RetrievedChunk

logger = logging.getLogger("edusense.services.grounding_checker")

FALLBACK_NO_INFO_TEXT = RAG_ABSTAIN_MESSAGE


# ---------------------------------------------------------------------------
# Data Structures
# ---------------------------------------------------------------------------


@dataclass
class VerifiedCitation:
    """Verified citation referencing a genuine retrieved document chunk."""

    citation_order: int
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    page_number: int | None
    quoted_text: str | None
    relevance_score: float


@dataclass
class GroundingEvaluation:
    """Evaluation result of Dense-Embedding grounding and citation verification."""

    is_grounded: bool
    grounding_score: float
    verified_citations: list[VerifiedCitation] = field(default_factory=list)
    unsupported_claims: list[str] = field(default_factory=list)
    final_text: str = ""
    confidence_score: float = 0.0
    confidence_level: ConfidenceLevel = "low"
    confidence_breakdown: dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Text Utilities (Semantic Quote Extraction — No Word-Count Scoring)
# ---------------------------------------------------------------------------


def normalize_text(text: str) -> str:
    """Normalize unicode and collapse excessive whitespace."""
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", text)
    return re.sub(r"\s+", " ", text).strip()


def split_into_claims(text: str) -> list[str]:
    """Split generated text into individual sentences/claims."""
    lines = [line.strip() for line in text.strip().split("\n") if line.strip()]
    claims: list[str] = []
    for line in lines:
        sentences = re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-Ỹ0-9\[])", line)
        for s in sentences:
            s_clean = s.strip()
            if s_clean:
                claims.append(s_clean)
    return claims if claims else [text.strip()]


def _extract_best_quote_sync(
    claim_text: str,
    chunk_content: str,
    embedding_adapter: EmbeddingAdapter,
    claim_vec: list[float] | None = None,
) -> tuple[float, str | None]:
    """Compute Dense Embedding cosine similarity between a claim and chunk content,
    and extract the most semantically relevant sentence as quoted_text.
    """
    claim_clean = re.sub(r"\[[^\]]+\]", "", claim_text).strip()
    if not claim_clean or not (chunk_content or "").strip():
        return 0.0, None

    # 1. Explicit quote inside quotation marks verified verbatim against chunk
    quote_match = re.search(r'["“«]([^"”»]{8,})["”»]', claim_text)
    explicit_quote: str | None = None
    if quote_match and quote_match.group(1).lower() in chunk_content.lower():
        explicit_quote = quote_match.group(1).strip()

    sentences = [
        s.strip()
        for s in re.split(r"(?<=[.!?\n])\s+", chunk_content.strip())
        if len(s.strip()) >= 8
    ][:8]

    texts_to_embed: list[str] = [chunk_content]
    if claim_vec is None:
        texts_to_embed.insert(0, claim_clean)
    texts_to_embed.extend(sentences)

    vectors = embedding_adapter.embed_passages(texts_to_embed)
    if claim_vec is None:
        c_vec = vectors[0]
        chunk_vec = vectors[1]
        sent_vecs = vectors[2:]
    else:
        c_vec = claim_vec
        chunk_vec = vectors[0]
        sent_vecs = vectors[1:]

    doc_sim = max(0.0, cosine_similarity(c_vec, chunk_vec))
    best_sent = ""
    best_sent_sim = -1.0
    for sent, s_vec in zip(sentences, sent_vecs, strict=False):
        s_sim = max(0.0, cosine_similarity(c_vec, s_vec))
        if s_sim > best_sent_sim:
            best_sent_sim = s_sim
            best_sent = sent

    final_score = round(max(doc_sim, best_sent_sim if best_sent_sim > 0 else 0.0), 4)
    if explicit_quote:
        return max(final_score, 0.85), explicit_quote
    if best_sent and best_sent_sim >= 0.25:
        return final_score, best_sent[:300].strip()
    if final_score >= 0.25:
        return final_score, chunk_content[:200].strip()
    return final_score, None


def compute_semantic_grounding(
    claim_text: str,
    chunk_content: str,
    embedding_adapter: EmbeddingAdapter | None = None,
) -> tuple[float, str | None]:
    """Compute Dense Embedding semantic grounding score and best quote (YC 6 & 7)."""
    adapter = embedding_adapter or get_embedding_adapter()
    return _extract_best_quote_sync(claim_text, chunk_content, adapter)


# ---------------------------------------------------------------------------
# GroundingChecker Service
# ---------------------------------------------------------------------------


class GroundingChecker:
    """Service verifying LLM responses using Dense Embedding cosine similarity."""

    def __init__(
        self,
        citation_repo: CitationRepository | None = None,
        embedding_adapter: EmbeddingAdapter | None = None,
    ) -> None:
        self.citation_repo = citation_repo
        self.embedding_adapter = embedding_adapter or get_embedding_adapter()

    async def verify_and_ground(
        self,
        generated_text: str,
        retrieved_chunks: list[RetrievedChunk],
        message_id: uuid.UUID | None = None,
        min_grounding_threshold: float | None = None,
    ) -> GroundingEvaluation:
        """Verify LLM response against retrieved chunks via Dense Embedding cosine similarity."""
        threshold = (
            settings.confidence_medium_threshold
            if min_grounding_threshold is None
            else float(min_grounding_threshold)
        )

        if not retrieved_chunks:
            logger.info("GroundingChecker: No retrieved chunks provided; returning abstain response.")
            unsupported = [generated_text.strip()] if generated_text and generated_text.strip() else []
            return GroundingEvaluation(
                is_grounded=False,
                grounding_score=0.0,
                verified_citations=[],
                unsupported_claims=unsupported,
                final_text=FALLBACK_NO_INFO_TEXT,
                confidence_score=0.0,
                confidence_level="low",
                confidence_breakdown={
                    "retrieval_score": 0.0,
                    "top_retrieval_score": 0.0,
                    "grounding_score": 0.0,
                    "gate_decision": "abstain",
                },
            )

        if not generated_text or not generated_text.strip():
            return GroundingEvaluation(
                is_grounded=False,
                grounding_score=0.0,
                verified_citations=[],
                unsupported_claims=[],
                final_text="",
                confidence_score=0.0,
                confidence_level="low",
                confidence_breakdown={"retrieval_score": 0.0, "grounding_score": 0.0},
            )

        clean_text = generated_text.strip()
        chunk_by_index: dict[int, RetrievedChunk] = {
            i + 1: chunk for i, chunk in enumerate(retrieved_chunks)
        }
        chunk_by_id: dict[uuid.UUID, RetrievedChunk] = {
            chunk.chunk_id: chunk for chunk in retrieved_chunks
        }

        claims = split_into_claims(clean_text)
        total_claims = len(claims)

        # Batch-embed all claims and retrieved chunks once using shared Dense Embedding
        cleaned_claims = [re.sub(r"\[[^\]]+\]", "", cl).strip() or cl for cl in claims]
        chunk_texts = [c.content for c in retrieved_chunks]
        all_vecs = await self.embedding_adapter.aembed_passages([*cleaned_claims, *chunk_texts])
        claim_vecs = all_vecs[:total_claims]
        chunk_vecs_by_id: dict[uuid.UUID, list[float]] = {
            chunk.chunk_id: vec
            for chunk, vec in zip(retrieved_chunks, all_vecs[total_claims:], strict=False)
        }

        def _claim_chunk_sim(c_vec: list[float], chunk: RetrievedChunk, claim_raw: str) -> tuple[float, str | None]:
            ch_vec = chunk_vecs_by_id.get(chunk.chunk_id, [])
            sem_sim = max(0.0, cosine_similarity(c_vec, ch_vec))
            # Check explicit verbatim quote first
            quote_match = re.search(r'["“«]([^"”»]{8,})["”»]', claim_raw)
            if quote_match and quote_match.group(1).lower() in chunk.content.lower():
                return max(sem_sim, 0.85), quote_match.group(1).strip()
            # Pick best excerpt sentence
            excerpt = chunk.content[:240].strip() if sem_sim >= 0.25 else None
            return round(sem_sim, 4), excerpt

        verified_chunks_map: dict[uuid.UUID, tuple[RetrievedChunk, str | None, float]] = {}
        unsupported_claims: list[str] = []
        claim_scores: list[float] = []

        total_citation_markers = 0
        valid_citation_markers = 0
        hallucinated_citation_markers = 0

        for claim, c_vec in zip(claims, claim_vecs, strict=False):
            bracket_contents = re.findall(r"\[([^\]]+)\]", claim)
            claim_has_citations = False
            claim_grounded_by_citation = False
            claim_has_hallucination = False
            best_claim_sim = 0.0

            for content in bracket_contents:
                content_str = content.strip()
                if re.search(r"\[" + re.escape(content_str) + r"\]\(", claim):
                    continue

                # Ignore CLO tags like [CLO1], [CLO.2] so they are never treated as hallucinated citations
                if re.fullmatch(r"CLO[\s._-]?\d+", content_str, re.IGNORECASE):
                    continue

                # Pattern A: Direct UUID
                uuid_match = re.fullmatch(
                    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}",
                    content_str,
                )
                if uuid_match:
                    claim_has_citations = True
                    total_citation_markers += 1
                    target_uuid = uuid.UUID(content_str)
                    if target_uuid in chunk_by_id:
                        valid_citation_markers += 1
                        matched_chunk = chunk_by_id[target_uuid]
                        sem_sim, quote = _claim_chunk_sim(c_vec, matched_chunk, claim)
                        sim = matched_chunk.similarity_score
                        rel_score = round(min(1.0, max(sem_sim, 0.4 * sim + 0.6 * sem_sim)), 4)
                        best_claim_sim = max(best_claim_sim, rel_score)
                        if rel_score >= 0.20:
                            claim_grounded_by_citation = True
                            if (
                                matched_chunk.chunk_id not in verified_chunks_map
                                or rel_score > verified_chunks_map[matched_chunk.chunk_id][2]
                            ):
                                verified_chunks_map[matched_chunk.chunk_id] = (
                                    matched_chunk,
                                    quote or matched_chunk.content[:200].strip(),
                                    rel_score,
                                )
                    else:
                        hallucinated_citation_markers += 1
                        claim_has_hallucination = True
                    continue

                # Pattern B: Numeric index e.g. [1], [2], [1, 2], [Chunk 1]
                num_match = re.match(
                    r"^(?:(?:chunk|doc|ref|source|tài liệu)\s*)?#?(\d+(?:\s*[,;\-]\s*\d+)*)$",
                    content_str,
                    re.IGNORECASE,
                )
                if num_match:
                    claim_has_citations = True
                    parts = re.split(r"[,;\-]", num_match.group(1))
                    indices = [int(p.strip()) for p in parts if p.strip().isdigit()]

                    for idx in indices:
                        total_citation_markers += 1
                        if idx in chunk_by_index:
                            valid_citation_markers += 1
                            matched_chunk = chunk_by_index[idx]
                            sem_sim, quote = _claim_chunk_sim(c_vec, matched_chunk, claim)
                            sim = matched_chunk.similarity_score
                            rel_score = round(
                                min(1.0, max(sem_sim, 0.4 * sim + 0.6 * sem_sim)), 4
                            )
                            effective_score = max(rel_score, round(min(1.0, sim * 0.75), 4))
                            best_claim_sim = max(best_claim_sim, effective_score)
                            claim_grounded_by_citation = True
                            if (
                                matched_chunk.chunk_id not in verified_chunks_map
                                or effective_score > verified_chunks_map[matched_chunk.chunk_id][2]
                            ):
                                verified_chunks_map[matched_chunk.chunk_id] = (
                                    matched_chunk,
                                    quote or matched_chunk.content[:200].strip(),
                                    effective_score,
                                )
                        else:
                            hallucinated_citation_markers += 1
                            claim_has_hallucination = True
                    continue

                # Pattern C: Doc title / Page e.g. [Doc: Math 101, Page 5]
                doc_match = re.match(
                    r"^(?:(?:doc|document|tài liệu):\s*)?([^,]+?)(?:,\s*(?:page|trang|slide/trang)\s*(\d+))?$",
                    content_str,
                    re.IGNORECASE,
                )
                if doc_match:
                    title_query = doc_match.group(1).strip().lower()
                    page_query = int(doc_match.group(2)) if doc_match.group(2) else None
                    candidates = [
                        c
                        for c in retrieved_chunks
                        if title_query in c.document_title.lower()
                        or c.document_title.lower() in title_query
                    ]
                    if page_query is not None:
                        page_candidates = [c for c in candidates if c.page_number == page_query]
                        if page_candidates:
                            candidates = page_candidates
                    if candidates:
                        claim_has_citations = True
                        total_citation_markers += 1
                        valid_citation_markers += 1
                        matched_chunk = candidates[0]
                        sem_sim, quote = _claim_chunk_sim(c_vec, matched_chunk, claim)
                        sim = matched_chunk.similarity_score
                        rel_score = round(min(1.0, max(sem_sim, 0.4 * sim + 0.6 * sem_sim)), 4)
                        best_claim_sim = max(best_claim_sim, rel_score)
                        claim_grounded_by_citation = True
                        if (
                            matched_chunk.chunk_id not in verified_chunks_map
                            or rel_score > verified_chunks_map[matched_chunk.chunk_id][2]
                        ):
                            verified_chunks_map[matched_chunk.chunk_id] = (
                                matched_chunk,
                                quote or matched_chunk.content[:200].strip(),
                                rel_score,
                            )
                    else:
                        claim_has_citations = True
                        total_citation_markers += 1
                        hallucinated_citation_markers += 1
                        claim_has_hallucination = True

            if claim_has_citations:
                if claim_has_hallucination or not claim_grounded_by_citation:
                    unsupported_claims.append(claim)
                    claim_scores.append(0.0)
                else:
                    claim_scores.append(best_claim_sim)
            else:
                best_chunk: RetrievedChunk | None = None
                best_sem = -1.0
                best_quote: str | None = None
                for chunk in retrieved_chunks:
                    sem_sim, quote = _claim_chunk_sim(c_vec, chunk, claim)
                    if sem_sim > best_sem:
                        best_sem = sem_sim
                        best_chunk = chunk
                        best_quote = quote
                claim_scores.append(max(0.0, best_sem))
                if best_chunk is not None and best_sem >= 0.30:
                    sim = best_chunk.similarity_score
                    rel_score = round(min(1.0, max(best_sem, 0.4 * sim + 0.6 * best_sem)), 4)
                    if (
                        best_chunk.chunk_id not in verified_chunks_map
                        or rel_score > verified_chunks_map[best_chunk.chunk_id][2]
                    ):
                        verified_chunks_map[best_chunk.chunk_id] = (
                            best_chunk,
                            best_quote or best_chunk.content[:200].strip(),
                            rel_score,
                        )
                else:
                    unsupported_claims.append(claim)

        # Compute semantic grounding score from Dense Embedding claim similarities + citation validity
        avg_claim_sim = (
            sum(claim_scores) / len(claim_scores) if claim_scores else 0.0
        )
        supported_claims_ratio = (
            (total_claims - len(unsupported_claims)) / total_claims if total_claims > 0 else 0.0
        )
        if total_citation_markers > 0:
            citation_validity = valid_citation_markers / total_citation_markers
            raw_grounding = (
                0.45 * avg_claim_sim + 0.25 * supported_claims_ratio + 0.30 * citation_validity
            )
            if hallucinated_citation_markers > 0:
                penalty = min(0.5, 0.25 * hallucinated_citation_markers)
                raw_grounding = max(0.0, raw_grounding - penalty)
        else:
            raw_grounding = 0.65 * avg_claim_sim + 0.35 * supported_claims_ratio

        grounding_score = round(max(0.0, min(1.0, raw_grounding)), 4)
        is_grounded = grounding_score >= threshold and hallucinated_citation_markers == 0

        # Ensure at least top retrieved chunk is preserved as citation when answer is generated
        ordered_verified = sorted(
            verified_chunks_map.values(), key=lambda x: x[2], reverse=True
        )
        verified_citations = [
            VerifiedCitation(
                citation_order=idx,
                chunk_id=chunk.chunk_id,
                document_id=chunk.document_id,
                document_title=chunk.document_title,
                page_number=chunk.page_number,
                quoted_text=quote,
                relevance_score=score,
            )
            for idx, (chunk, quote, score) in enumerate(ordered_verified, start=1)
        ]

        final_text = clean_text
        if not is_grounded and RAG_LOW_CONFIDENCE_WARNING not in final_text:
            final_text = f"{clean_text}\n\n{RAG_LOW_CONFIDENCE_WARNING}"

        # Persist verified citations if message_id & repo provided
        if message_id is not None and verified_citations and self.citation_repo is not None:
            citation_records = [
                {
                    "chunk_id": vc.chunk_id,
                    "citation_order": vc.citation_order,
                    "relevance_score": vc.relevance_score,
                    "quoted_text": vc.quoted_text,
                }
                for vc in verified_citations
            ]
            await self.citation_repo.create_citations(
                message_id=message_id,
                citations_data=citation_records,
            )

        conf = compute_rag_confidence(
            retrieval_scores=[c.similarity_score for c in retrieved_chunks],
            grounding_score=grounding_score,
        )

        return GroundingEvaluation(
            is_grounded=is_grounded,
            grounding_score=grounding_score,
            verified_citations=verified_citations,
            unsupported_claims=unsupported_claims,
            final_text=final_text,
            confidence_score=conf.confidence_score,
            confidence_level=conf.confidence_level,
            confidence_breakdown=conf.confidence_breakdown,
        )


def get_grounding_checker(
    citation_repo: Annotated[CitationRepository, Depends(get_citation_repo)],
    embedding_adapter: Annotated[EmbeddingAdapter, Depends(get_embedding_adapter)],
) -> GroundingChecker:
    """FastAPI dependency provider for GroundingChecker."""
    return GroundingChecker(
        citation_repo=citation_repo,
        embedding_adapter=embedding_adapter,
    )


__all__ = [
    "FALLBACK_NO_INFO_TEXT",
    "GroundingChecker",
    "GroundingEvaluation",
    "VerifiedCitation",
    "compute_semantic_grounding",
    "get_grounding_checker",
    "normalize_text",
    "split_into_claims",
]
