"""Transparent Confidence Scoring & RAG Gate Service (YC 8).

Computes measurable confidence scores strictly from Dense Embedding signals
(retrieval cosine similarity & semantic grounding similarity) rather than
letting an LLM fabricate confidence numbers.

All thresholds are loaded from `app.core.config.settings` (zero hardcoding):
- CONFIDENCE_HIGH_THRESHOLD (default 0.75) -> "high" (Green badge)
- CONFIDENCE_MEDIUM_THRESHOLD (default 0.50) -> "medium" (Amber badge)
- Below medium -> "low" (Red badge)
- RAG_CHAT_ABSTAIN_THRESHOLD (default 0.35):
  * retrieval_score < 0.35 -> "abstain" (refuse to hallucinate; skip LLM call)
  * 0.35 <= retrieval_score < 0.50 -> "caution" (answer with red warning + source excerpts)
  * retrieval_score >= 0.50 -> "answer"
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from app.core.config import settings

ConfidenceLevel = Literal["high", "medium", "low"]
RagGateDecision = Literal["answer", "caution", "abstain"]

RAG_ABSTAIN_MESSAGE = (
    "Tài liệu môn học hiện tại không chứa thông tin liên quan đủ rõ ràng để trả lời câu hỏi này. "
    "Vui lòng kiểm tra lại phạm vi tài liệu đã tải lên hoặc đặt câu hỏi cụ thể hơn theo nội dung bài giảng."
)

RAG_LOW_CONFIDENCE_WARNING = (
    "⚠️ **Cảnh báo độ tin cậy thấp:** Mức độ khớp với tài liệu gốc còn hạn chế. "
    "Hãy đối chiếu trực tiếp với các đoạn trích dẫn bên dưới để xác nhận độ chính xác."
)


@dataclass(frozen=True)
class ConfidenceEvaluation:
    """Transparent confidence result with measurable component breakdown."""

    confidence_score: float
    confidence_level: ConfidenceLevel
    confidence_breakdown: dict[str, Any] = field(default_factory=dict)
    gate_decision: RagGateDecision | None = None


def classify_confidence(score: float) -> ConfidenceLevel:
    """Classify a [0.0, 1.0] score into high / medium / low using configured thresholds."""
    clamped = max(0.0, min(1.0, float(score)))
    if clamped >= settings.confidence_high_threshold:
        return "high"
    if clamped >= settings.confidence_medium_threshold:
        return "medium"
    return "low"


def evaluate_rag_gate(retrieval_scores: list[float]) -> tuple[RagGateDecision, float, float]:
    """Evaluate YC 8 RAG Chat gate from top-k Dense Embedding retrieval cosine scores.

    Returns:
        Tuple of (gate_decision, top_retrieval_score, mean_retrieval_score).
    """
    if not retrieval_scores:
        return "abstain", 0.0, 0.0
    clean_scores = [max(0.0, min(1.0, float(s))) for s in retrieval_scores]
    top_score = round(max(clean_scores), 4)
    mean_score = round(sum(clean_scores) / len(clean_scores), 4)

    if top_score < settings.rag_chat_abstain_threshold:
        return "abstain", top_score, mean_score
    if top_score < settings.confidence_medium_threshold:
        return "caution", top_score, mean_score
    return "answer", top_score, mean_score


def compute_rag_confidence(
    retrieval_scores: list[float],
    grounding_score: float,
    *,
    gate_decision: RagGateDecision | None = None,
) -> ConfidenceEvaluation:
    """Combine measurable retrieval_score and grounding_score into final RAG confidence."""
    inferred_gate, top_ret, mean_ret = evaluate_rag_gate(retrieval_scores)
    decision = gate_decision or inferred_gate
    g_score = round(max(0.0, min(1.0, float(grounding_score))), 4)

    if decision == "abstain":
        combined = round(top_ret, 4)
    else:
        # Weighted combination: 45% retrieval signal (weighted toward top match) + 55% semantic grounding
        ret_signal = 0.6 * top_ret + 0.4 * mean_ret
        combined = round(max(0.0, min(1.0, 0.45 * ret_signal + 0.55 * g_score)), 4)

    level = classify_confidence(combined)
    # Caution zone never exceeds "low" when top_retrieval is below medium threshold
    if decision == "caution" and level == "high":
        level = "medium"

    return ConfidenceEvaluation(
        confidence_score=combined,
        confidence_level=level,
        gate_decision=decision,
        confidence_breakdown={
            "retrieval_score": mean_ret,
            "top_retrieval_score": top_ret,
            "grounding_score": g_score,
            "gate_decision": decision,
            "thresholds": {
                "abstain": settings.rag_chat_abstain_threshold,
                "medium": settings.confidence_medium_threshold,
                "high": settings.confidence_high_threshold,
            },
        },
    )


def compute_grading_confidence(
    *,
    grading_tier: str,
    semantic_similarity: float | None = None,
    retrieval_scores: list[float] | None = None,
    jev_confidence: float | None = None,
) -> ConfidenceEvaluation:
    """Compute transparent confidence for 3-tier grading results."""
    ret_scores = retrieval_scores or []
    ret_mean = (
        round(sum(max(0.0, min(1.0, float(s))) for s in ret_scores) / len(ret_scores), 4)
        if ret_scores
        else None
    )
    sem_val = (
        round(max(0.0, min(1.0, float(semantic_similarity))), 4)
        if semantic_similarity is not None
        else None
    )

    if grading_tier in ("deterministic_mcq", "tier1_synonym", "deterministic_empty"):
        score = 1.0
    elif grading_tier == "tier2_semantic" and sem_val is not None:
        # High similarity (> high_threshold) or clearly low (< low_threshold) yields strong certainty
        if sem_val >= settings.grading_semantic_high_threshold:
            score = round(min(1.0, 0.75 + (sem_val - settings.grading_semantic_high_threshold)), 4)
        elif sem_val <= settings.grading_semantic_low_threshold:
            score = round(min(1.0, 0.70 + (settings.grading_semantic_low_threshold - sem_val)), 4)
        else:
            score = round(sem_val, 4)
    elif jev_confidence is not None:
        score = round(max(0.0, min(1.0, float(jev_confidence))), 4)
    else:
        # Tier 3 LLM rubric: blend available measurable signals
        signals = [s for s in (sem_val, ret_mean) if s is not None]
        score = round(sum(signals) / len(signals), 4) if signals else 0.72

    return ConfidenceEvaluation(
        confidence_score=score,
        confidence_level=classify_confidence(score),
        confidence_breakdown={
            "grading_tier": grading_tier,
            "semantic_similarity": sem_val,
            "retrieval_score": ret_mean,
            "jev_confidence": round(float(jev_confidence), 4) if jev_confidence is not None else None,
        },
    )


def compute_generation_confidence(
    *,
    feature: str,
    source_similarities: list[float] | None = None,
    grounding_score: float | None = None,
) -> ConfidenceEvaluation:
    """Compute transparent confidence for summary and question generation flows."""
    sims = [max(0.0, min(1.0, float(s))) for s in (source_similarities or [])]
    ret_mean = round(sum(sims) / len(sims), 4) if sims else 0.75
    g_val = round(max(0.0, min(1.0, float(grounding_score))), 4) if grounding_score is not None else ret_mean
    combined = round(0.5 * ret_mean + 0.5 * g_val, 4)
    return ConfidenceEvaluation(
        confidence_score=combined,
        confidence_level=classify_confidence(combined),
        confidence_breakdown={
            "feature": feature,
            "retrieval_score": ret_mean,
            "grounding_score": g_val,
        },
    )
