"""Backward-compatible Course Learning Outcome ([CLOx]) resolver for exported questions."""

from __future__ import annotations

import re
import unicodedata
from typing import Any

CLO_TAG_PATTERN = re.compile(r"\b(CLO\s*[-_]?\s*\d+|G\d+)\b", re.IGNORECASE)


def normalize_clo_code(raw: str) -> str:
    """Normalize a CLO identifier (e.g. 'clo 1', 'CLO-01', '[CLO2]') into 'CLO1' / 'CLO2'."""
    cleaned = raw.strip().strip("[](){}").upper()
    cleaned = re.sub(r"[\s\-_]+", "", cleaned)
    m = re.match(r"^CLO0*(\d+)$", cleaned)
    if m:
        return f"CLO{int(m.group(1))}"
    return cleaned


def _tokenize_vietnamese(text: str) -> set[str]:
    """Tokenize Vietnamese/English academic text into lowercase normalized keywords (>=3 chars)."""
    if not text:
        return set()
    norm = unicodedata.normalize("NFC", text.lower())
    words = re.findall(r"[a-z0-9à-ỹ]+", norm)
    stopwords = {
        "của",
        "các",
        "cho",
        "trong",
        "với",
        "những",
        "được",
        "một",
        "hai",
        "khi",
        "nào",
        "sau",
        "đây",
        "hãy",
        "trình",
        "bày",
        "nêu",
        "giải",
        "thích",
        "chương",
        "phần",
        "bài",
        "học",
        "sinh",
        "viên",
        "khả",
        "năng",
        "hiểu",
        "biết",
        "vận",
        "dụng",
        "the",
        "and",
        "for",
        "with",
    }
    return {w for w in words if len(w) >= 3 and w not in stopwords}


def extract_course_clos(course: Any | None) -> list[dict[str, Any]]:
    """Extract normalized CLO entries from a Course ORM/DTO if available."""
    if course is None:
        return []
    raw_clos = getattr(course, "syllabus_clos", None)
    if not isinstance(raw_clos, list) or not raw_clos:
        return []

    parsed: list[dict[str, Any]] = []
    for idx, entry in enumerate(raw_clos, start=1):
        if isinstance(entry, dict):
            raw_code = str(entry.get("code") or entry.get("id") or f"CLO{idx}")
            code = normalize_clo_code(raw_code)
            desc = str(entry.get("description") or entry.get("title") or "")
            raw_topics = entry.get("topics")
            topics = [str(t) for t in raw_topics] if isinstance(raw_topics, list) else []
            if code:
                parsed.append({"code": code, "description": desc, "topics": topics})
        elif isinstance(entry, str) and entry.strip():
            m = CLO_TAG_PATTERN.search(entry)
            code = normalize_clo_code(m.group(1)) if m else f"CLO{idx}"
            parsed.append({"code": code, "description": entry.strip(), "topics": []})
    return parsed


def resolve_question_clos(
    question: Any,
    course: Any | None = None,
    fallback_index: int = 0,
) -> list[str]:
    """Resolve [CLOx] codes for a question using 3-tier backward-compatible logic:

    1. Explicit `clo_codes` / `clo_code` stored in `question.citation_metadata` or inline `[CLOx]` tags.
    2. Keyword/topic overlap against `course.syllabus_clos` (with chapter-index deterministic mapping
       if the course has extracted syllabus CLOs).
    3. Empty list `[]` when the course has no syllabus CLOs (never fabricates ungrounded CLOs).
    """
    explicit: list[str] = []

    raw_meta = getattr(question, "citation_metadata", None)
    if isinstance(raw_meta, dict):
        meta_clos = raw_meta.get("clo_codes") or raw_meta.get("clos")
        if isinstance(meta_clos, list):
            for c in meta_clos:
                if isinstance(c, str) and c.strip():
                    norm = normalize_clo_code(c)
                    if norm and norm not in explicit:
                        explicit.append(norm)
        elif isinstance(raw_meta.get("clo_code"), str) and raw_meta["clo_code"].strip():
            norm = normalize_clo_code(raw_meta["clo_code"])
            if norm:
                explicit.append(norm)

    if explicit:
        return explicit

    # Check inline [CLOx] tags in content or explanation
    content_str = str(getattr(question, "content", "") or "")
    explanation_str = str(getattr(question, "explanation", "") or "")
    for match in CLO_TAG_PATTERN.finditer(f"{content_str} {explanation_str}"):
        norm = normalize_clo_code(match.group(1))
        if norm and norm not in explicit:
            explicit.append(norm)
    if explicit:
        return explicit

    # Tier 2: Match against course.syllabus_clos if present
    course_clos = extract_course_clos(course)
    if not course_clos:
        return []

    chapter_name = str(getattr(question, "chapter_name", "") or "")
    q_tokens = _tokenize_vietnamese(f"{chapter_name} {content_str} {explanation_str}")

    scored: list[tuple[int, str]] = []
    for clo in course_clos:
        clo_text = " ".join([clo["description"], *clo["topics"]])
        clo_tokens = _tokenize_vietnamese(clo_text)
        overlap = len(q_tokens & clo_tokens)
        if overlap > 0:
            scored.append((overlap, clo["code"]))

    if scored:
        scored.sort(key=lambda item: item[0], reverse=True)
        best_score = scored[0][0]
        matched = [code for sc, code in scored if sc >= max(2, best_score - 1)][:2]
        if not matched:
            matched = [scored[0][1]]
        return matched

    # Deterministic mapping within verified course CLOs by chapter_index / question index
    ch_idx = getattr(question, "chapter_index", None)
    if isinstance(ch_idx, int) and ch_idx >= 1:
        chosen = course_clos[(ch_idx - 1) % len(course_clos)]["code"]
        return [chosen]

    chosen = course_clos[fallback_index % len(course_clos)]["code"]
    return [chosen]
