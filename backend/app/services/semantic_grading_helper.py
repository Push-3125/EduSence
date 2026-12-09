"""3-Tier Semantic Grading Helper for short-answer questions (YC 7, Audit #19).

Tier 1: Normalized exact & `accepted_synonyms` match (0 LLM tokens).
Tier 2: Dense Embedding cosine similarity with Vietnamese (diacritic & non-diacritic)
        and English negation-trap guard (Audit #19) that forces negation mismatches to Tier 3.
Tier 3: Escalates ambiguous or negation-sensitive responses to LLM rubric grading.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from dataclasses import dataclass
from typing import Literal

from app.core.ai_types import cosine_similarity
from app.core.config import settings
from app.core.interfaces import EmbeddingAdapterProtocol

logger = logging.getLogger("edusense.services.semantic_grading")

GradingTierDecision = Literal[
    "tier1_synonym",
    "tier2_semantic_high",
    "tier2_semantic_low",
    "tier3_llm_needed",
]

# Negation & polarity-flip markers in Vietnamese (diacritic + ASCII) and English (Audit #19)
_NEGATION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (label, re.compile(rf"(?<!\w){pattern}(?!\w)", re.IGNORECASE))
    for label, pattern in (
        ("khong", r"khong"),
        ("chua", r"chua"),
        ("chang", r"chang"),
        ("dung", r"dung"),
        ("cam", r"cam"),
        ("ngoai_tru", r"ngoai\s+tru"),
        ("tru_khi", r"tru\s+khi"),
        ("trai_nguoc", r"trai\s+nguoc"),
        ("nguoc_lai", r"nguoc\s+lai"),
        ("vo_hieu", r"vo\s+hieu"),
        ("phi", r"phi\s+\w+"),
        ("sai", r"sai"),
        ("not", r"not"),
        ("no", r"no"),
        ("never", r"never"),
        ("neither", r"neither"),
        ("nor", r"nor"),
        ("without", r"without"),
        ("except", r"except"),
        ("false", r"false"),
        ("incorrect", r"incorrect"),
        ("opposite", r"opposite"),
        ("unlike", r"unlike"),
    )
)


@dataclass(frozen=True)
class SemanticGradingDecision:
    """Result of evaluating Tier 1 (synonyms) and Tier 2 (Dense Embedding cosine)."""

    tier: GradingTierDecision
    awarded_score: float | None = None
    semantic_similarity: float | None = None
    has_negation_risk: bool = False
    reason: str = ""
    feedback: str | None = None


def normalize_short_answer(text: str) -> str:
    """Normalize text for deterministic Tier 1 matching (case, whitespace, trailing punctuation)."""
    if not text:
        return ""
    norm = unicodedata.normalize("NFKC", text).strip().lower()
    norm = re.sub(r"[\s\t\n]+", " ", norm)
    norm = re.sub(r"[.,;:!?]+$", "", norm)
    return norm.strip()


def strip_vietnamese_diacritics(text: str) -> str:
    """Fold Vietnamese diacritics (including đ/Đ) to ASCII for non-diacritic negation checks."""
    if not text:
        return ""
    replaced = text.replace("đ", "d").replace("Đ", "D")
    decomposed = unicodedata.normalize("NFD", replaced)
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn").lower()


def extract_negation_markers(text: str) -> set[str]:
    """Return canonical negation/polarity-flip markers present in text (diacritic or ASCII)."""
    folded = strip_vietnamese_diacritics(normalize_short_answer(text))
    if not folded:
        return set()
    return {label for label, pat in _NEGATION_PATTERNS if pat.search(folded)}


def contains_negation_trap(student_ans: str, reference_ans: str) -> bool:
    """Return True when student and reference answers differ in negation/polarity markers.

    Catches both accented ("không phải", "chưa đúng", "ngoại trừ") and unaccented
    ("khong phai", "chua dung", "ngoai tru") Vietnamese negations so Tier 2 cosine
    similarity never misgrades an opposite statement as correct (Audit #19).
    """
    student_neg = extract_negation_markers(student_ans)
    ref_neg = extract_negation_markers(reference_ans)
    return student_neg != ref_neg


def build_reference_candidates(
    reference_ans: str,
    accepted_synonyms: list[str] | None = None,
) -> list[str]:
    """Collect deduplicated candidate reference answers from correct_answer and accepted_synonyms."""
    candidates: list[str] = []
    seen: set[str] = set()

    raw_parts = re.split(r"[;/|]", reference_ans or "")
    for raw in [*raw_parts, *(accepted_synonyms or [])]:
        if not isinstance(raw, str):
            continue
        cleaned = raw.strip()
        key = normalize_short_answer(cleaned)
        if key and key not in seen:
            seen.add(key)
            candidates.append(cleaned)

    return candidates


async def evaluate_short_answer_tiers(
    *,
    student_ans: str,
    reference_ans: str,
    accepted_synonyms: list[str] | None,
    max_score: float,
    embedding_adapter: EmbeddingAdapterProtocol | None = None,
) -> SemanticGradingDecision:
    """Evaluate a non-empty short answer across Tier 1 (synonyms) and Tier 2 (Dense cosine)."""
    student_norm = normalize_short_answer(student_ans)
    if not student_norm:
        return SemanticGradingDecision(
            tier="tier3_llm_needed",
            reason="Empty normalized student answer.",
        )

    candidates = build_reference_candidates(reference_ans, accepted_synonyms)
    if not candidates:
        return SemanticGradingDecision(
            tier="tier3_llm_needed",
            reason="No reference candidates available for deterministic/semantic match.",
        )

    # Tier 1: Deterministic exact & accepted_synonyms match (0 LLM tokens)
    for cand in candidates:
        if student_norm == normalize_short_answer(cand):
            return SemanticGradingDecision(
                tier="tier1_synonym",
                awarded_score=round(max_score, 2),
                semantic_similarity=1.0,
                has_negation_risk=False,
                reason="Khớp chính xác với đáp án chuẩn hoặc danh sách từ đồng nghĩa chấp nhận.",
                feedback="Chính xác !",
            )

    # Audit #19: Negation-trap check BEFORE Tier 2 cosine similarity
    # If student answer polarity disagrees with EVERY candidate, escalate immediately to Tier 3 LLM.
    if all(contains_negation_trap(student_ans, cand) for cand in candidates):
        return SemanticGradingDecision(
            tier="tier3_llm_needed",
            awarded_score=None,
            semantic_similarity=None,
            has_negation_risk=True,
            reason="Phát hiện từ phủ định/đối nghịch (có dấu hoặc không dấu) — chuyển Tầng 3 LLM chấm sâu.",
        )

    # Tier 2: Dense Embedding Cosine Similarity
    if embedding_adapter is None:
        return SemanticGradingDecision(
            tier="tier3_llm_needed",
            reason="Embedding adapter unavailable; escalating to Tier 3 LLM.",
        )

    try:
        student_vecs = await embedding_adapter.aembed_batch([student_ans.strip()], input_type="query")
        cand_vecs = await embedding_adapter.aembed_batch(candidates, input_type="passage")
        vectors = [*student_vecs, *cand_vecs]
    except TypeError:
        try:
            vectors = await embedding_adapter.aembed_batch([student_ans.strip(), *candidates])
        except Exception as exc:
            logger.warning("Tier 2 dense embedding failed, escalating to Tier 3 LLM: %s", exc)
            return SemanticGradingDecision(
                tier="tier3_llm_needed",
                reason=f"Tier 2 embedding error: {type(exc).__name__}",
            )
    except Exception as exc:
        logger.warning("Tier 2 dense embedding failed, escalating to Tier 3 LLM: %s", exc)
        return SemanticGradingDecision(
            tier="tier3_llm_needed",
            reason=f"Tier 2 embedding error: {type(exc).__name__}",
        )

    if len(vectors) < 2:
        return SemanticGradingDecision(
            tier="tier3_llm_needed",
            reason="Insufficient embedding vectors returned.",
        )

    student_vec = vectors[0]
    best_sim = max(
        cosine_similarity(student_vec, cand_vec)
        for cand_vec in vectors[1:]
    )
    best_sim = round(max(0.0, min(1.0, float(best_sim))), 4)

    if best_sim >= settings.grading_semantic_high_threshold:
        return SemanticGradingDecision(
            tier="tier2_semantic_high",
            awarded_score=round(max_score, 2),
            semantic_similarity=best_sim,
            has_negation_risk=False,
            reason=f"Khớp ngữ nghĩa cao qua Dense Embedding (cosine={best_sim:.2f}).",
            feedback=f"Chính xác về mặt ngữ nghĩa (độ tương đồng {int(best_sim * 100)}%).",
        )

    if best_sim <= settings.grading_semantic_low_threshold:
        return SemanticGradingDecision(
            tier="tier2_semantic_low",
            awarded_score=0.0,
            semantic_similarity=best_sim,
            has_negation_risk=False,
            reason=f"Độ tương đồng ngữ nghĩa quá thấp (cosine={best_sim:.2f}).",
            feedback=f"Chưa chính xác. Câu trả lời chưa khớp với nội dung đáp án chuẩn: {reference_ans}.",
        )

    # Ambiguous middle band -> escalate to Tier 3 LLM rubric grading
    return SemanticGradingDecision(
        tier="tier3_llm_needed",
        awarded_score=None,
        semantic_similarity=best_sim,
        has_negation_risk=False,
        reason=f"Độ tương đồng nằm vùng lưng chừng (cosine={best_sim:.2f}) — chuyển Tầng 3 LLM chấm theo rubric.",
    )


__all__ = [
    "GradingTierDecision",
    "SemanticGradingDecision",
    "build_reference_candidates",
    "contains_negation_trap",
    "evaluate_short_answer_tiers",
    "extract_negation_markers",
    "normalize_short_answer",
    "strip_vietnamese_diacritics",
]
