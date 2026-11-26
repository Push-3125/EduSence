"""Transparent Dense-Embedding AI Confidence Scoring Service.

Computes deterministic confidence metrics across all 4 core EduSense AI flows:
1. RAG Chat (`rag_chat`)
2. Subjective / Short-Answer Grading (`essay_grading`)
3. Chapter / Progress Summarization (`chapter_summary`)
4. Question Generation (`question_generation`)

Strict Invariants:
- Never trust or parse LLM self-reported confidence numbers.
- Derive `confidence_score` in [0.0, 1.0] solely from measurable 768-dim Dense Embedding signals:
  * `retrieval_score`: weighted top-1 / top-k cosine similarity of retrieved/scoped source chunks.
  * `grounding_score`: cosine similarity between atomic output statements and source chunk vectors.
- Reuse stored `DocumentChunk.embedding` / `Question.question_embedding` vectors whenever available
  to minimize embedding latency and token cost.
"""

from __future__ import annotations

import logging
import math
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Annotated, Any, Literal

from fastapi import Depends

from app.core.config import settings
from app.providers.embedding_adapter import EmbeddingAdapter, get_embedding_adapter

logger = logging.getLogger("edusense.services.confidence")

ConfidenceLevel = Literal["high", "medium", "low"]
RAGGateAction = Literal["refuse", "warn_low_confidence", "pass"]

CONFIDENCE_HIGH_THRESHOLD: float = 0.75
CONFIDENCE_MEDIUM_THRESHOLD: float = 0.50

RAG_REFUSAL_THRESHOLD: float = 0.35
RAG_LOW_WARNING_CEILING: float = 0.50  # Covers 0.35 <= retrieval_score <= 0.4999 (0.35..0.49)

DEFAULT_RETRIEVAL_WEIGHT: float = 0.45
DEFAULT_GROUNDING_WEIGHT: float = 0.55
WEAK_CLAIM_THRESHOLD: float = 0.45


@dataclass(frozen=True)
class ConfidenceEvaluation:
    """Transparent confidence result persisted across domain tables and ai_usage_logs."""

    confidence_score: float
    confidence_level: ConfidenceLevel
    retrieval_score: float
    grounding_score: float | None
    confidence_breakdown: dict[str, Any]
    rag_gate_action: RAGGateAction = "pass"
    low_confidence_warning: bool = False
    refused_due_to_low_retrieval: bool = False


def _has_vector(vec: Any) -> bool:
    """Safely check whether a list/tuple/ndarray embedding vector is non-empty."""
    return vec is not None and len(vec) > 0


def cosine_similarity(vec_a: Sequence[float] | Any, vec_b: Sequence[float] | Any) -> float:
    """Compute cosine similarity clamped to [0.0, 1.0] for dense semantic embeddings."""
    if not _has_vector(vec_a) or not _has_vector(vec_b):
        return 0.0
    dot = 0.0
    norm_a = 0.0
    norm_b = 0.0
    for a, b in zip(vec_a, vec_b):
        fa = float(a)
        fb = float(b)
        dot += fa * fb
        norm_a += fa * fa
        norm_b += fb * fb
    if norm_a <= 0.0 or norm_b <= 0.0:
        return 0.0
    raw = dot / (math.sqrt(norm_a) * math.sqrt(norm_b))
    return round(max(0.0, min(1.0, raw)), 4)


def classify_confidence_level(score: float) -> ConfidenceLevel:
    """Classify confidence_score into 3 canonical thresholds: high, medium, low."""
    clamped = max(0.0, min(1.0, float(score)))
    if clamped >= CONFIDENCE_HIGH_THRESHOLD:
        return "high"
    if clamped >= CONFIDENCE_MEDIUM_THRESHOLD:
        return "medium"
    return "low"


def evaluate_rag_retrieval_gate(retrieval_score: float) -> RAGGateAction:
    """Evaluate RAG Chat gate rules strictly from retrieval_score.

    - retrieval_score < 0.35: refuse without calling LLM.
    - 0.35 <= retrieval_score < 0.50 (0.35..0.49): answer + red low-confidence warning + verbatim quotes.
    - retrieval_score >= 0.50: normal grounded generation.
    """
    clamped = max(0.0, min(1.0, float(retrieval_score)))
    if clamped < RAG_REFUSAL_THRESHOLD:
        return "refuse"
    if clamped < RAG_LOW_WARNING_CEILING:
        return "warn_low_confidence"
    return "pass"


def compute_retrieval_score(
    chunk_similarities: Sequence[float],
    top_k_effective: int = 3,
) -> tuple[float, dict[str, Any]]:
    """Compute deterministic retrieval_score from retrieved chunk cosine similarities."""
    cleaned = sorted(
        (max(0.0, min(1.0, float(s))) for s in chunk_similarities),
        reverse=True,
    )
    if not cleaned:
        return 0.0, {
            "top1_similarity": 0.0,
            "topk_mean_similarity": 0.0,
            "retrieved_chunk_count": 0,
            "effective_k": 0,
        }

    k_eff = max(1, min(len(cleaned), top_k_effective))
    top1 = cleaned[0]
    topk_mean = sum(cleaned[:k_eff]) / k_eff
    score = round(max(0.0, min(1.0, 0.50 * top1 + 0.50 * topk_mean)), 4)
    return score, {
        "top1_similarity": round(top1, 4),
        "topk_mean_similarity": round(topk_mean, 4),
        "retrieved_chunk_count": len(cleaned),
        "effective_k": k_eff,
    }


def compute_grounding_score_from_vectors(
    claim_vectors: Sequence[Sequence[float]],
    source_vectors: Sequence[Sequence[float]],
) -> tuple[float, dict[str, Any]]:
    """Compute statement-to-chunk dense embedding grounding_score."""
    valid_claims = [v for v in claim_vectors if _has_vector(v)]
    valid_sources = [v for v in source_vectors if _has_vector(v)]
    if not valid_claims or not valid_sources:
        return 0.0, {
            "claim_count": len(valid_claims),
            "mean_claim_similarity": 0.0,
            "min_claim_similarity": 0.0,
            "max_claim_similarity": 0.0,
            "weak_claim_count": len(valid_claims),
        }

    best_per_claim: list[float] = []
    for c_vec in valid_claims:
        best_sim = max(cosine_similarity(c_vec, s_vec) for s_vec in valid_sources)
        best_per_claim.append(best_sim)

    mean_sim = sum(best_per_claim) / len(best_per_claim)
    min_sim = min(best_per_claim)
    max_sim = max(best_per_claim)
    weak_count = sum(1 for s in best_per_claim if s < WEAK_CLAIM_THRESHOLD)

    grounding_score = round(
        max(0.0, min(1.0, 0.70 * mean_sim + 0.30 * min_sim)),
        4,
    )
    return grounding_score, {
        "claim_count": len(best_per_claim),
        "mean_claim_similarity": round(mean_sim, 4),
        "min_claim_similarity": round(min_sim, 4),
        "max_claim_similarity": round(max_sim, 4),
        "weak_claim_count": weak_count,
    }


def combine_confidence_scores(
    retrieval_score: float,
    grounding_score: float | None,
    *,
    apply_weak_retrieval_ceiling: bool = True,
    retrieval_weight: float = DEFAULT_RETRIEVAL_WEIGHT,
    grounding_weight: float = DEFAULT_GROUNDING_WEIGHT,
) -> float:
    """Combine retrieval_score and grounding_score into final confidence_score in [0.0, 1.0]."""
    ret = max(0.0, min(1.0, float(retrieval_score)))
    if grounding_score is None:
        return round(ret, 4)

    gnd = max(0.0, min(1.0, float(grounding_score)))
    weighted = retrieval_weight * ret + grounding_weight * gnd
    if apply_weak_retrieval_ceiling and ret < CONFIDENCE_MEDIUM_THRESHOLD:
        combined = min(weighted, ret)
    else:
        combined = weighted
    return round(max(0.0, min(1.0, combined)), 4)


def extract_output_statements(text: str, max_statements: int = 24) -> list[str]:
    """Split generated AI markdown/prose into atomic factual statements for dense grounding."""
    if not text or not text.strip():
        return []

    # Strip code fences and citation brackets like [1] while keeping content
    cleaned = re.sub(r"```[\s\S]*?```", " ", text)
    cleaned = re.sub(r"\[(?:\d+(?:\s*,\s*\d+)*|Doc:[^\]]+|Document:[^\]]+)\]", "", cleaned)

    statements: list[str] = []
    seen: set[str] = set()

    for raw_line in cleaned.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        # Remove markdown heading/bullet prefixes
        line = re.sub(r"^(?:#{1,6}\s+|[-*•]\s+|\d+[.)]\s+|>\s+)", "", line).strip()
        if not line or line.startswith("|---"):
            continue
        parts = re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-Ỹ0-9\"“(])", line)
        for part in parts:
            stmt = re.sub(r"\s+", " ", part).strip()
            if len(stmt) < 12:
                continue
            norm_key = stmt.lower()
            if norm_key not in seen:
                seen.add(norm_key)
                statements.append(stmt[:600])
                if len(statements) >= max_statements:
                    return statements

    if not statements:
        fallback = re.sub(r"\s+", " ", cleaned).strip()
        if fallback:
            return [fallback[:600]]
    return statements


class ConfidenceService:
    """Centralized service calculating Dense Embedding confidence for all EduSense AI flows."""

    def __init__(self, embedding_adapter: EmbeddingAdapter | None = None) -> None:
        self.embedding_adapter = embedding_adapter

    @property
    def embedding_model_name(self) -> str:
        adapter_model = (
            getattr(self.embedding_adapter, "model_name", None)
            or getattr(self.embedding_adapter, "model", None)
            if self.embedding_adapter is not None
            else None
        )
        if adapter_model:
            return str(adapter_model)
        return str(getattr(settings, "gemini_embedding_model", "gemini-embedding-001"))

    def build_rag_refusal_evaluation(
        self,
        retrieved_chunks: Sequence[Any],
    ) -> ConfidenceEvaluation:
        """Build confidence evaluation when RAG gate refuses (< 0.35) without calling LLM."""
        sims = [float(getattr(c, "similarity_score", 0.0) or 0.0) for c in retrieved_chunks]
        ret_score, ret_detail = compute_retrieval_score(sims)
        ret_detail["source_chunk_ids"] = [
            str(getattr(c, "chunk_id", getattr(c, "id", "")))
            for c in retrieved_chunks[:5]
            if getattr(c, "chunk_id", getattr(c, "id", None)) is not None
        ]
        # Guarantee score stays strictly < 0.50 (low)
        conf_score = round(min(ret_score, RAG_REFUSAL_THRESHOLD - 0.0001), 4) if ret_score >= RAG_REFUSAL_THRESHOLD else ret_score
        breakdown: dict[str, Any] = {
            "version": "1.0",
            "flow": "rag_chat",
            "formula": "retrieval_score (LLM skipped because retrieval_score < 0.35)",
            "weights": {
                "retrieval": DEFAULT_RETRIEVAL_WEIGHT,
                "grounding": DEFAULT_GROUNDING_WEIGHT,
            },
            "embedding_model": self.embedding_model_name,
            "retrieval_score": ret_score,
            "retrieval_detail": ret_detail,
            "grounding_score": None,
            "grounding_detail": None,
            "rag_gate": {
                "action": "refuse",
                "llm_called": False,
                "threshold_refuse": RAG_REFUSAL_THRESHOLD,
                "threshold_warn_max": 0.49,
            },
        }
        return ConfidenceEvaluation(
            confidence_score=max(0.0, conf_score),
            confidence_level="low",
            retrieval_score=ret_score,
            grounding_score=None,
            confidence_breakdown=breakdown,
            rag_gate_action="refuse",
            low_confidence_warning=True,
            refused_due_to_low_retrieval=True,
        )

    async def evaluate_rag_answer(
        self,
        answer_text: str,
        retrieved_chunks: Sequence[Any],
    ) -> ConfidenceEvaluation:
        """Compute Dense Embedding confidence for a generated RAG Chat answer."""
        sims = [float(getattr(c, "similarity_score", 0.0) or 0.0) for c in retrieved_chunks]
        ret_score, ret_detail = compute_retrieval_score(sims)
        ret_detail["source_chunk_ids"] = [
            str(getattr(c, "chunk_id", getattr(c, "id", "")))
            for c in retrieved_chunks[:5]
            if getattr(c, "chunk_id", getattr(c, "id", None)) is not None
        ]
        gate_action = evaluate_rag_retrieval_gate(ret_score)

        statements = extract_output_statements(answer_text)
        source_vecs, claim_vecs = await self._resolve_source_and_claim_vectors(
            source_chunks=retrieved_chunks,
            source_texts=None,
            claim_texts=statements,
        )
        gnd_score, gnd_detail = compute_grounding_score_from_vectors(claim_vecs, source_vecs)

        conf_score = combine_confidence_scores(
            ret_score,
            gnd_score,
            apply_weak_retrieval_ceiling=True,
        )
        # Ensure 0.35..0.49 gate always maps to low confidence (< 0.50)
        if gate_action == "warn_low_confidence" and conf_score >= CONFIDENCE_MEDIUM_THRESHOLD:
            conf_score = 0.49
        conf_level = classify_confidence_level(conf_score)

        breakdown: dict[str, Any] = {
            "version": "1.0",
            "flow": "rag_chat",
            "formula": "min(0.45*retrieval_score + 0.55*grounding_score, retrieval_score_if_lt_0.50)",
            "weights": {
                "retrieval": DEFAULT_RETRIEVAL_WEIGHT,
                "grounding": DEFAULT_GROUNDING_WEIGHT,
            },
            "embedding_model": self.embedding_model_name,
            "retrieval_score": ret_score,
            "retrieval_detail": ret_detail,
            "grounding_score": gnd_score,
            "grounding_detail": gnd_detail,
            "rag_gate": {
                "action": gate_action,
                "llm_called": True,
                "threshold_refuse": RAG_REFUSAL_THRESHOLD,
                "threshold_warn_max": 0.49,
            },
        }
        return ConfidenceEvaluation(
            confidence_score=conf_score,
            confidence_level=conf_level,
            retrieval_score=ret_score,
            grounding_score=gnd_score,
            confidence_breakdown=breakdown,
            rag_gate_action=gate_action,
            low_confidence_warning=(gate_action == "warn_low_confidence" or conf_level == "low"),
            refused_due_to_low_retrieval=False,
        )

    async def evaluate_flow_output(
        self,
        *,
        flow: Literal["essay_grading", "chapter_summary", "question_generation"],
        output_statements: Sequence[str] | str,
        source_chunks: Sequence[Any] | None = None,
        source_texts: Sequence[str] | None = None,
        query_text: str | None = None,
        precomputed_retrieval_similarities: Sequence[float] | None = None,
        precomputed_claim_vectors: Sequence[Sequence[float]] | None = None,
        extra_metadata: dict[str, Any] | None = None,
    ) -> ConfidenceEvaluation:
        """Compute Dense Embedding confidence for Grading, Chapter Summary, or Question Generation."""
        if isinstance(output_statements, str):
            claims = extract_output_statements(output_statements)
        else:
            claims = [s.strip()[:600] for s in output_statements if s and s.strip()][:24]

        need_claim_embed = precomputed_claim_vectors is None or not any(
            _has_vector(v) for v in precomputed_claim_vectors
        )
        source_vecs, embedded_claims, query_vec = await self._resolve_vectors_with_optional_query(
            source_chunks=source_chunks,
            source_texts=source_texts,
            claim_texts=claims if need_claim_embed else [],
            query_text=query_text if precomputed_retrieval_similarities is None else None,
        )
        claim_vecs: Sequence[Sequence[float]] = (
            embedded_claims if need_claim_embed else (precomputed_claim_vectors or [])
        )

        # 1. Compute retrieval_score
        if precomputed_retrieval_similarities is not None:
            ret_score, ret_detail = compute_retrieval_score(precomputed_retrieval_similarities)
        elif _has_vector(query_vec) and source_vecs:
            sims = [cosine_similarity(query_vec, sv) for sv in source_vecs]
            ret_score, ret_detail = compute_retrieval_score(sims)
        elif claim_vecs and source_vecs:
            # Scope-selected chunks (e.g. chapter chunks): measure source-chunk coverage similarity
            chunk_best_sims = [
                max(cosine_similarity(cv, sv) for cv in claim_vecs)
                for sv in source_vecs
            ]
            ret_score, ret_detail = compute_retrieval_score(chunk_best_sims, top_k_effective=5)
        else:
            ret_score, ret_detail = compute_retrieval_score([])

        if source_chunks:
            ret_detail["source_chunk_ids"] = [
                str(getattr(c, "chunk_id", getattr(c, "id", "")))
                for c in list(source_chunks)[:5]
                if getattr(c, "chunk_id", getattr(c, "id", None)) is not None
            ]

        # 2. Compute grounding_score
        gnd_score, gnd_detail = compute_grounding_score_from_vectors(claim_vecs, source_vecs)

        conf_score = combine_confidence_scores(
            ret_score,
            gnd_score,
            apply_weak_retrieval_ceiling=(flow == "essay_grading"),
        )
        conf_level = classify_confidence_level(conf_score)

        breakdown: dict[str, Any] = {
            "version": "1.0",
            "flow": flow,
            "formula": "0.45*retrieval_score + 0.55*grounding_score",
            "weights": {
                "retrieval": DEFAULT_RETRIEVAL_WEIGHT,
                "grounding": DEFAULT_GROUNDING_WEIGHT,
            },
            "embedding_model": self.embedding_model_name,
            "retrieval_score": ret_score,
            "retrieval_detail": ret_detail,
            "grounding_score": gnd_score,
            "grounding_detail": gnd_detail,
        }
        if extra_metadata:
            breakdown["meta"] = extra_metadata

        return ConfidenceEvaluation(
            confidence_score=conf_score,
            confidence_level=conf_level,
            retrieval_score=ret_score,
            grounding_score=gnd_score,
            confidence_breakdown=breakdown,
            rag_gate_action="pass",
            low_confidence_warning=(conf_level == "low"),
            refused_due_to_low_retrieval=False,
        )

    async def _resolve_source_and_claim_vectors(
        self,
        *,
        source_chunks: Sequence[Any] | None,
        source_texts: Sequence[str] | None,
        claim_texts: Sequence[str],
    ) -> tuple[list[list[float]], list[list[float]]]:
        src_vecs, claim_vecs, _ = await self._resolve_vectors_with_optional_query(
            source_chunks=source_chunks,
            source_texts=source_texts,
            claim_texts=claim_texts,
            query_text=None,
        )
        return src_vecs, claim_vecs

    async def _resolve_vectors_with_optional_query(
        self,
        *,
        source_chunks: Sequence[Any] | None,
        source_texts: Sequence[str] | None,
        claim_texts: Sequence[str],
        query_text: str | None,
    ) -> tuple[list[list[float]], list[list[float]], list[float] | None]:
        """Resolve source, claim, and optional query vectors in at most ONE batched embed call."""
        source_vecs: list[list[float]] = []
        texts_to_embed: list[str] = []
        missing_source_count = 0

        if source_chunks:
            for ch in list(source_chunks)[:20]:
                emb = getattr(ch, "embedding", None)
                if emb is not None and _has_vector(emb):
                    source_vecs.append([float(x) for x in emb])
                else:
                    content = str(getattr(ch, "content", "") or "").strip()
                    if content:
                        texts_to_embed.append(content[:1000])
                        missing_source_count += 1

        if source_texts and not source_vecs and missing_source_count == 0:
            for st in list(source_texts)[:16]:
                clean_st = str(st or "").strip()
                if clean_st:
                    texts_to_embed.append(clean_st[:1000])
                    missing_source_count += 1

        claim_list = [c for c in claim_texts if c and c.strip()]
        texts_to_embed.extend(claim_list)

        has_query = bool(query_text and query_text.strip())
        if has_query and query_text is not None:
            texts_to_embed.append(query_text.strip()[:800])

        if not texts_to_embed or self.embedding_adapter is None:
            return source_vecs, [], None

        try:
            batch_vectors = await self.embedding_adapter.aembed_batch(texts_to_embed)
        except Exception as exc:
            logger.warning("ConfidenceService: Batch embedding failed gracefully: %s", exc)
            return source_vecs, [], None

        idx = 0
        embedded_sources = batch_vectors[idx : idx + missing_source_count]
        idx += missing_source_count
        source_vecs.extend([[float(x) for x in v] for v in embedded_sources if _has_vector(v)])

        embedded_claims_raw = batch_vectors[idx : idx + len(claim_list)]
        idx += len(claim_list)
        claim_vecs = [[float(x) for x in v] for v in embedded_claims_raw if _has_vector(v)]

        query_vec: list[float] | None = None
        if has_query and idx < len(batch_vectors) and _has_vector(batch_vectors[idx]):
            query_vec = [float(x) for x in batch_vectors[idx]]

        return source_vecs, claim_vecs, query_vec


def get_confidence_service(
    embedding_adapter: Annotated[EmbeddingAdapter, Depends(get_embedding_adapter)],
) -> ConfidenceService:
    """FastAPI dependency provider for ConfidenceService."""
    return ConfidenceService(embedding_adapter=embedding_adapter)


__all__ = [
    "CONFIDENCE_HIGH_THRESHOLD",
    "CONFIDENCE_MEDIUM_THRESHOLD",
    "DEFAULT_GROUNDING_WEIGHT",
    "DEFAULT_RETRIEVAL_WEIGHT",
    "RAG_LOW_WARNING_CEILING",
    "RAG_REFUSAL_THRESHOLD",
    "ConfidenceEvaluation",
    "ConfidenceLevel",
    "ConfidenceService",
    "RAGGateAction",
    "classify_confidence_level",
    "combine_confidence_scores",
    "compute_grounding_score_from_vectors",
    "compute_retrieval_score",
    "cosine_similarity",
    "evaluate_rag_retrieval_gate",
    "extract_output_statements",
    "get_confidence_service",
]
