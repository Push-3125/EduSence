"""Confidence scoring and RAG retrieval gating service (YC 8).

Computes transparent, reproducible confidence scores (0.0-1.0) from measurable
Dense Embedding & grounding signals rather than LLM self-reported numbers.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Literal

from app.core.config import settings
from app.services.retrieval_service import RetrievedChunk

ConfidenceLevel = Literal["high", "medium", "low"]
RagGateDecision = Literal["answer", "caution", "abstain"]

RAG_CAUTION_WARNING = (
    "\n\n> ⚠️ **Cảnh báo độ tin cậy thấp**: Mức độ liên quan của tài liệu tham khảo còn thấp. "
    "Hãy đối chiếu trực tiếp với các đoạn trích dẫn nguồn bên dưới trước khi sử dụng."
)


@dataclass(frozen=True)
class ConfidenceResult:
    """Structured confidence telemetry stored in ai_usage_logs, ai_messages, and grading results."""

    score: float
    level: ConfidenceLevel
    breakdown: dict[str, Any] = field(default_factory=dict)
    gate_decision: RagGateDecision = "answer"


def _clamp01(value: float) -> float:
    return round(max(0.0, min(1.0, float(value))), 4)


def classify_confidence_level(
    score: float,
    *,
    gate_decision: RagGateDecision | None = None,
) -> ConfidenceLevel:
    """Classify confidence score into high / medium / low using configured thresholds.

    Audit #18: RAG responses gated as 'caution' or 'abstain' are always classified 'low'
    so the UI consistently renders the low-confidence warning badge.
    """
    if gate_decision in ("caution", "abstain"):
        return "low"
    clamped = _clamp01(score)
    if clamped >= settings.confidence_high_threshold:
        return "high"
    if clamped >= settings.confidence_medium_threshold:
        return "medium"
    return "low"


def evaluate_rag_retrieval_gate(
    chunks: list[RetrievedChunk],
) -> tuple[RagGateDecision, float]:
    """Evaluate top-k retrieval similarity against configured RAG gate thresholds.

    Returns:
        (gate_decision, retrieval_score):
        - retrieval_score < rag_chat_abstain_threshold (0.35) -> ('abstain', score)
        - retrieval_score < confidence_medium_threshold (0.50) -> ('caution', score)
        - otherwise -> ('answer', score)
    """
    if not chunks:
        return "abstain", 0.0

    top_scores = sorted(
        (max(0.0, min(1.0, float(ch.similarity_score))) for ch in chunks),
        reverse=True,
    )[:3]
    retrieval_score = _clamp01(sum(top_scores) / len(top_scores))

    if retrieval_score < settings.rag_chat_abstain_threshold:
        return "abstain", retrieval_score
    if retrieval_score < settings.confidence_medium_threshold:
        return "caution", retrieval_score
    return "answer", retrieval_score


def compute_rag_confidence(
    *,
    retrieval_score: float,
    grounding_score: float,
    gate_decision: RagGateDecision = "answer",
    cited_count: int = 0,
) -> ConfidenceResult:
    """Compute confidence telemetry for a RAG chat response."""
    r_score = _clamp01(retrieval_score)
    g_score = _clamp01(grounding_score)
    if gate_decision == "abstain":
        score = _clamp01(min(r_score, max(0.0, settings.rag_chat_abstain_threshold - 0.01)))
    else:
        score = _clamp01(0.5 * r_score + 0.5 * g_score)
    level = classify_confidence_level(score, gate_decision=gate_decision)
    return ConfidenceResult(
        score=score,
        level=level,
        gate_decision=gate_decision,
        breakdown={
            "source": "rag_chat",
            "retrieval_score": r_score,
            "grounding_score": g_score,
            "cited_count": max(0, int(cited_count)),
            "gate_decision": gate_decision,
        },
    )


def compute_grading_confidence(
    *,
    grading_tier: str,
    semantic_similarity: float | None = None,
    rag_retrieval_score: float | None = None,
    jev_confidence: float | None = None,
    is_deterministic: bool = False,
) -> ConfidenceResult:
    """Compute confidence telemetry for objective, semantic, or LLM-rubric grading."""
    if is_deterministic or grading_tier in (
        "tier1_synonym",
        "deterministic_mcq",
        "deterministic_empty",
    ):
        return ConfidenceResult(
            score=1.0,
            level="high",
            breakdown={
                "source": "grading",
                "grading_tier": grading_tier,
                "semantic_similarity": 1.0 if semantic_similarity is None else _clamp01(semantic_similarity),
                "deterministic": True,
            },
        )

    if grading_tier == "tier4_degraded":
        return ConfidenceResult(
            score=0.0,
            level="low",
            breakdown={
                "source": "grading",
                "grading_tier": grading_tier,
                "degraded": True,
            },
        )

    if grading_tier in ("tier2_semantic_high", "tier2_semantic_low"):
        sim = _clamp01(semantic_similarity if semantic_similarity is not None else 0.0)
        # High similarity -> high confidence; very low similarity -> confident mismatch (1 - sim)
        score = sim if grading_tier == "tier2_semantic_high" else _clamp01(1.0 - sim)
        return ConfidenceResult(
            score=score,
            level=classify_confidence_level(score),
            breakdown={
                "source": "grading",
                "grading_tier": grading_tier,
                "semantic_similarity": sim,
            },
        )

    # Tier 3 LLM rubric grading
    if jev_confidence is not None:
        score = _clamp01(jev_confidence)
    else:
        signals: list[float] = []
        if rag_retrieval_score is not None and rag_retrieval_score > 0:
            signals.append(_clamp01(rag_retrieval_score))
        if semantic_similarity is not None and semantic_similarity > 0:
            signals.append(_clamp01(semantic_similarity))
        score = _clamp01(sum(signals) / len(signals)) if signals else 0.72

    return ConfidenceResult(
        score=score,
        level=classify_confidence_level(score),
        breakdown={
            "source": "grading",
            "grading_tier": grading_tier,
            "semantic_similarity": _clamp01(semantic_similarity) if semantic_similarity is not None else None,
            "rag_retrieval_score": _clamp01(rag_retrieval_score) if rag_retrieval_score is not None else None,
            "jev_confidence": _clamp01(jev_confidence) if jev_confidence is not None else None,
        },
    )


def compute_summary_confidence(
    *,
    grounding_score: float,
    coverage_ratio: float = 1.0,
) -> ConfidenceResult:
    """Compute confidence telemetry for chapter/course summary generation."""
    g_score = _clamp01(grounding_score)
    cov = _clamp01(coverage_ratio)
    score = _clamp01(0.7 * g_score + 0.3 * cov)
    return ConfidenceResult(
        score=score,
        level=classify_confidence_level(score),
        breakdown={
            "source": "summary",
            "grounding_score": g_score,
            "coverage_ratio": cov,
        },
    )


def compute_question_gen_confidence(
    *,
    avg_grounding_score: float,
    dedup_pass_ratio: float = 1.0,
) -> ConfidenceResult:
    """Compute confidence telemetry for AI question generation."""
    g_score = _clamp01(avg_grounding_score)
    dedup = _clamp01(dedup_pass_ratio)
    score = _clamp01(0.75 * g_score + 0.25 * dedup)
    return ConfidenceResult(
        score=score,
        level=classify_confidence_level(score),
        breakdown={
            "source": "question_gen",
            "avg_grounding_score": g_score,
            "dedup_pass_ratio": dedup,
        },
    )


ConfidenceReport = ConfidenceResult


async def compute_generation_confidence(
    *,
    generated_text: str,
    source_chunks: list[str],
    embedding_adapter: Any,
    feature: str = "summary",
) -> ConfidenceResult:
    """Measure real Dense Embedding alignment between generated output and source chunks (Audit #18)."""
    clean_gen = (generated_text or "").strip()
    clean_sources = [s.strip() for s in (source_chunks or []) if s and s.strip()][:12]
    if not clean_gen or not clean_sources or embedding_adapter is None:
        return ConfidenceResult(
            score=0.0,
            level="low",
            breakdown={"source": feature, "reason": "no_source_or_output"},
        )

    try:
        gen_vecs = await embedding_adapter.aembed_batch([clean_gen[:2000]], input_type="query")
        src_vecs = await embedding_adapter.aembed_batch(
            [s[:1200] for s in clean_sources], input_type="passage"
        )
        if not gen_vecs or not src_vecs:
            return ConfidenceResult(score=0.0, level="low", breakdown={"source": feature})

        gv = gen_vecs[0]
        gn = math.sqrt(sum(x * x for x in gv))
        sims: list[float] = []
        for sv in src_vecs:
            sn = math.sqrt(sum(x * x for x in sv))
            if gn > 0.0 and sn > 0.0:
                sims.append(sum(a * b for a, b in zip(gv, sv)) / (gn * sn))
        if not sims:
            return ConfidenceResult(score=0.0, level="low", breakdown={"source": feature})

        top_sims = sorted(sims, reverse=True)[:3]
        raw_sim = _clamp01(sum(top_sims) / len(top_sims))
        return compute_summary_confidence(grounding_score=raw_sim, coverage_ratio=raw_sim)
    except Exception:
        return ConfidenceResult(
            score=0.0,
            level="low",
            breakdown={"source": feature, "reason": "embedding_error"},
        )


__all__ = [
    "ConfidenceLevel",
    "ConfidenceReport",
    "ConfidenceResult",
    "RAG_CAUTION_WARNING",
    "RagGateDecision",
    "classify_confidence_level",
    "compute_generation_confidence",
    "compute_grading_confidence",
    "compute_question_gen_confidence",
    "compute_rag_confidence",
    "compute_summary_confidence",
    "evaluate_rag_retrieval_gate",
]
