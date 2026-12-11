"""Document chunking service with semantic boundary preservation and overlap (TASK-M3-04).

Implements the document chunking strategy using exact tiktoken (`cl100k_base`) token counting:
- Target chunk size: 425 tokens (configured via DEFAULT_TARGET_TOKENS)
- Overlap size: 70 tokens (configured via DEFAULT_OVERLAP_TOKENS)
- Boundary hierarchy: Paragraphs (\\n\\n) -> Lines (\\n) -> Sentences (. ! ? …) -> Words (space fallback)
- Enforces database constraints: ck_document_chunks_index, ck_document_chunks_page,
  ck_document_chunks_tokens, ck_document_chunks_content.
"""

import logging
import re
from dataclasses import dataclass

from app.core.ai_types import count_tokens, truncate_text_to_tokens
from app.services.extraction_service import ExtractedDocument
from app.services.token_budget_service import prefilter_document_pages

logger = logging.getLogger("edusense.chunking")

# Real-token (tiktoken cl100k_base) chunking parameters calibrated for multilingual/Vietnamese study docs
DEFAULT_TARGET_TOKENS: int = 425
DEFAULT_OVERLAP_TOKENS: int = 70

_SENTENCE_END_RE = re.compile(r'[.!?…]+(?:["”\'\)\]]*)(?=\s+|$)')
_ORDINAL_OR_INITIAL_RE = re.compile(r"(?:^|\s)(?:\d{1,3}|[IVXLCDM]{1,4}|[A-Za-zÀ-Ỹà-ỹĐđ])\.$")
_MULTI_NEWLINE_RE = re.compile(r"\n\s*\n+")


# ---------------------------------------------------------------------------
# Data Structures
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ChunkData:
    """Decoupled representation of a single text chunk extracted from a document.

    Attributes:
        chunk_index: Sequential 0-indexed position within the document (ck_document_chunks_index >= 0).
        content: Non-empty trimmed text chunk (ck_document_chunks_content).
        page_number: 1-indexed source document page or None (ck_document_chunks_page).
        token_count: Estimated token count of the chunk (ck_document_chunks_tokens >= 0).
    """

    chunk_index: int
    content: str
    page_number: int | None
    token_count: int


# ---------------------------------------------------------------------------
# Token Estimator Heuristic
# ---------------------------------------------------------------------------


def estimate_tokens(text: str) -> int:
    """Count exact tokens using shared tiktoken (`cl100k_base`) tokenizer.

    Replaces the prior ~4 chars/token heuristic which underestimated Vietnamese text by ~1.88x.

    Args:
        text: String content to count.

    Returns:
        Exact integer token count (0 for empty/whitespace string, >= 1 otherwise).
    """
    cleaned = (text or "").strip()
    if not cleaned:
        return 0
    return count_tokens(cleaned)


def _split_sentences(line: str) -> list[str]:
    """Split a single line into complete sentences without breaking ordinals/initials."""
    cleaned = line.strip()
    if not cleaned:
        return []

    sentences: list[str] = []
    start = 0
    for match in _SENTENCE_END_RE.finditer(cleaned):
        end = match.end()
        segment = cleaned[start:end].strip()
        # Keep short list/ordinal markers (e.g. '1.', 'a.', 'V.I.') attached to the following text
        if end < len(cleaned) and _ORDINAL_OR_INITIAL_RE.search(segment):
            continue
        if segment:
            sentences.append(segment)
        start = end

    tail = cleaned[start:].strip()
    if tail:
        sentences.append(tail)
    return sentences if sentences else [cleaned]


def _split_oversized_unit(unit_text: str, target_tokens: int) -> list[str]:
    """Split an oversized unit exceeding target_tokens on word boundaries without mid-word cuts."""
    if count_tokens(unit_text) <= target_tokens:
        return [unit_text]

    words = unit_text.split()
    if not words:
        return [unit_text]

    parts: list[str] = []
    current_words: list[str] = []

    for word in words:
        candidate = " ".join([*current_words, word]) if current_words else word
        if count_tokens(candidate) <= target_tokens:
            current_words.append(word)
            continue

        if current_words:
            parts.append(" ".join(current_words))
            current_words = []

        # Single unbroken word still exceeding target_tokens: slice strictly at token boundary
        if count_tokens(word) > target_tokens:
            remaining = word
            while remaining:
                head = truncate_text_to_tokens(remaining, target_tokens).strip()
                if not head:
                    head = remaining[: max(1, len(remaining) // 2)]
                parts.append(head)
                remaining = remaining[len(head) :].lstrip()
        else:
            current_words = [word]

    if current_words:
        parts.append(" ".join(current_words))

    return parts


def _decompose_to_atomic_units(cleaned: str, target_tokens: int) -> list[tuple[str, str]]:
    """Break text into (unit_text, joiner_after) units along paragraph/line/sentence boundaries."""
    paragraphs = [p.strip() for p in _MULTI_NEWLINE_RE.split(cleaned) if p.strip()]
    units: list[tuple[str, str]] = []

    for p_idx, para in enumerate(paragraphs):
        lines = [ln.strip() for ln in para.splitlines() if ln.strip()]
        for l_idx, line in enumerate(lines):
            sentences = _split_sentences(line)
            for s_idx, sentence in enumerate(sentences):
                sub_parts = _split_oversized_unit(sentence, target_tokens)
                for u_idx, part in enumerate(sub_parts):
                    is_last_sub = u_idx == len(sub_parts) - 1
                    is_last_sent = s_idx == len(sentences) - 1
                    is_last_line = l_idx == len(lines) - 1
                    is_last_para = p_idx == len(paragraphs) - 1

                    if is_last_sub and is_last_sent and is_last_line and is_last_para:
                        sep = ""
                    elif is_last_sub and is_last_sent and is_last_line:
                        sep = "\n\n"
                    elif is_last_sub and is_last_sent:
                        sep = "\n"
                    else:
                        sep = " "
                    units.append((part, sep))

    return units


def _join_units(units: list[tuple[str, str]], start: int, end: int) -> str:
    """Reconstruct text from units[start:end] preserving original paragraph/line separators."""
    pieces: list[str] = []
    for idx in range(start, end):
        text_val, sep = units[idx]
        pieces.append(text_val)
        if idx < end - 1:
            pieces.append(sep)
    return "".join(pieces).strip()


# ---------------------------------------------------------------------------
# Chunking Service Implementation
# ---------------------------------------------------------------------------


class ChunkingService:
    """Service splitting extracted documents and raw text into semantically cohesive chunks."""

    def __init__(
        self,
        default_target_tokens: int = DEFAULT_TARGET_TOKENS,
        default_overlap_tokens: int = DEFAULT_OVERLAP_TOKENS,
    ) -> None:
        self.default_target_tokens = default_target_tokens
        self.default_overlap_tokens = default_overlap_tokens

    def estimate_tokens(self, text: str) -> int:
        """Instance method proxy to estimate_tokens."""
        return estimate_tokens(text)

    def chunk_text(
        self,
        text: str,
        page_number: int | None = None,
        target_tokens: int = DEFAULT_TARGET_TOKENS,
        overlap_tokens: int = DEFAULT_OVERLAP_TOKENS,
    ) -> list[ChunkData]:
        """Split arbitrary text into overlapping chunks respecting semantic boundaries.

        Args:
            text: Raw input text to split.
            page_number: Optional 1-indexed page number to associate with produced chunks.
            target_tokens: Target token count per chunk (default 425).
            overlap_tokens: Desired token overlap between consecutive chunks (default 70).

        Returns:
            List of ChunkData items with 0-based sequential chunk_index.

        Raises:
            ValueError: If target_tokens <= 0 or overlap_tokens < 0.
        """
        cleaned = text.strip()
        if not cleaned:
            return []

        if target_tokens <= 0:
            raise ValueError(f"target_tokens must be > 0 (got {target_tokens}).")
        if overlap_tokens < 0:
            raise ValueError(f"overlap_tokens cannot be negative (got {overlap_tokens}).")
        if overlap_tokens >= target_tokens:
            overlap_tokens = max(0, target_tokens // 5)

        total_est = estimate_tokens(cleaned)
        if total_est <= target_tokens:
            return [
                ChunkData(
                    chunk_index=0,
                    content=cleaned,
                    page_number=page_number,
                    token_count=total_est,
                )
            ]

        units = _decompose_to_atomic_units(cleaned, target_tokens)
        chunks: list[ChunkData] = []
        pos = 0
        chunk_idx = 0

        while pos < len(units):
            end = pos + 1
            while end < len(units):
                candidate = _join_units(units, pos, end + 1)
                if count_tokens(candidate) <= target_tokens:
                    end += 1
                else:
                    break

            chunk_slice = _join_units(units, pos, end)
            if chunk_slice:
                chunks.append(
                    ChunkData(
                        chunk_index=chunk_idx,
                        content=chunk_slice,
                        page_number=page_number,
                        token_count=count_tokens(chunk_slice),
                    )
                )
                chunk_idx += 1

            if end >= len(units):
                break

            next_pos = end
            if overlap_tokens > 0:
                cand_start = end - 1
                while cand_start > pos:
                    overlap_slice = _join_units(units, cand_start, end)
                    if count_tokens(overlap_slice) <= overlap_tokens:
                        next_pos = cand_start
                        cand_start -= 1
                    else:
                        break

            pos = next_pos if next_pos > pos else end

        return chunks

    def chunk_document(
        self,
        extracted: ExtractedDocument,
        target_tokens: int = DEFAULT_TARGET_TOKENS,
        overlap_tokens: int = DEFAULT_OVERLAP_TOKENS,
    ) -> list[ChunkData]:
        """Chunk all pages of an ExtractedDocument while preserving source page numbers.

        Iterates through extracted pages, chunking non-empty pages and maintaining
        strictly sequential chunk indices (0, 1, 2, ...) across the entire document.

        Args:
            extracted: ExtractedDocument containing pages and metadata.
            target_tokens: Target token count per chunk (default 425).
            overlap_tokens: Desired token overlap between consecutive chunks (default 70).

        Returns:
            List of ChunkData items with globally sequential chunk_index.
        """
        all_chunks: list[ChunkData] = []
        current_index = 0

        raw_page_texts = [p.text for p in extracted.pages]
        filtered_texts = prefilter_document_pages(raw_page_texts) if len(raw_page_texts) >= 2 else raw_page_texts
        # Guard against stripping all text on very short documents
        if not any((t or "").strip() for t in filtered_texts):
            filtered_texts = raw_page_texts

        for page, filtered_text in zip(extracted.pages, filtered_texts):
            page_text = (filtered_text or "").strip()
            if not page_text:
                continue

            page_chunks = self.chunk_text(
                text=page_text,
                page_number=page.page_number,
                target_tokens=target_tokens,
                overlap_tokens=overlap_tokens,
            )

            for chunk in page_chunks:
                all_chunks.append(
                    ChunkData(
                        chunk_index=current_index,
                        content=chunk.content,
                        page_number=chunk.page_number,
                        token_count=chunk.token_count,
                    )
                )
                current_index += 1

        return all_chunks


def get_chunking_service() -> ChunkingService:
    """FastAPI dependency injection provider for ChunkingService."""
    return ChunkingService()


__all__ = [
    "DEFAULT_OVERLAP_TOKENS",
    "DEFAULT_TARGET_TOKENS",
    "ChunkData",
    "ChunkingService",
    "estimate_tokens",
    "get_chunking_service",
]
