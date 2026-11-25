"""Markdown, GitHub-Flavored Markdown (GFM) table, and LaTeX math AST parser for document export."""

from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass(slots=True)
class InlineSpan:
    """Inline segment within a paragraph or list item."""

    kind: LiteralSpanKind
    text: str
    bold: bool = False
    italic: bool = False
    code: bool = False


LiteralSpanKind = str  # 'text' | 'math'


@dataclass(slots=True)
class ParagraphBlock:
    """Paragraph of formatted inline spans and/or inline math."""

    spans: list[InlineSpan] = field(default_factory=list)


@dataclass(slots=True)
class ListItemBlock:
    """Bullet or numbered list item."""

    marker: str
    spans: list[InlineSpan] = field(default_factory=list)


@dataclass(slots=True)
class MathDisplayBlock:
    """Standalone display equation block ($$ ... $$ or \\[ ... \\])."""

    latex: str


@dataclass(slots=True)
class TableBlock:
    """Parsed GFM pipe table."""

    headers: list[str]
    rows: list[list[str]]


@dataclass(slots=True)
class CodeBlock:
    """Fenced code block."""

    language: str
    code: str


ParsedBlock = ParagraphBlock | ListItemBlock | MathDisplayBlock | TableBlock | CodeBlock

_TABLE_DELIM_RE = re.compile(r"^\s*\|?\s*:?-+:?(?:\s*\|\s*:?-+:?)+\s*\|?\s*$")
_TABLE_ROW_RE = re.compile(r"^\s*\|.*\|\s*$")
_BULLET_RE = re.compile(r"^\s*(?:[-*•▪‣])\s+(.*)$")
_NUMBERED_RE = re.compile(r"^\s*(\d+[\.\)])\s+(.*)$")


def _is_probable_math(inner: str) -> bool:
    """Distinguish genuine inline LaTeX math ($x^2$, $O(n \\log n)$) from currency ($100)."""
    if not inner or inner.startswith(" ") or inner.endswith(" "):
        return False
    if re.match(r"^[0-9]+(?:[.,][0-9]+)*(?:\s*(?:USD|VND|k|K|M|đ|đồng|/tháng|/năm))?$", inner, re.I):
        return False
    if re.search(r"\\[a-zA-Z]+|[\^_=+\-*/<>]|(?:\b[OΘΩ]\s*\()", inner):
        return True
    if len(inner) <= 24 and not re.search(r"[à-ỹÀ-Ỹ]", inner):
        return True
    return False


def _protect_currency_dollars(text: str) -> str:
    """Escape standalone currency symbols (e.g. $100, $50.00) as \\$ while preserving valid $...$ math."""
    if "$" not in text:
        return text

    math_tokens: list[str] = []

    def _mask_display(m: re.Match[str]) -> str:
        idx = len(math_tokens)
        math_tokens.append(m.group(0))
        return f"@@@EXPORT_MATH_{idx}@@@"

    masked = re.sub(r"\$\$[\s\S]*?\$\$", _mask_display, text)

    def _mask_inline(m: re.Match[str]) -> str:
        inner = m.group(1)
        if _is_probable_math(inner):
            idx = len(math_tokens)
            math_tokens.append(m.group(0))
            return f"@@@EXPORT_MATH_{idx}@@@"
        return m.group(0)

    # First escape obvious currency followed by prose (e.g. "$100 nhưng...") before pairing $...$
    masked = re.sub(
        r"(?<!\\)\$([0-9]+(?:[.,][0-9]+)*(?:\s*(?:USD|VND|k|K|M|đ|đồng|/tháng|/năm))?)(?=\s+[a-zA-Zà-ỹÀ-Ỹ]|[.,;!?)]|$)",
        r"\\$\1",
        masked,
    )
    masked = re.sub(r"(?<!\\)\$([^\$\n]+?)(?<!\\)\$", _mask_inline, masked)
    masked = re.sub(
        r"(?<!\\)\$([0-9]+(?:[.,][0-9]+)*)",
        r"\\$\1",
        masked,
    )
    return re.sub(
        r"@@@EXPORT_MATH_(\d+)@@@",
        lambda m: math_tokens[int(m.group(1))],
        masked,
    )


def normalize_export_markdown(raw: str | None) -> str:
    """Normalize line endings, LaTeX delimiters (\\(...\\), \\[...\\]), currency symbols, and outer fences."""
    if not raw:
        return ""
    text = raw.replace("\r\n", "\n").replace("\r", "\n").strip()
    m_wrap = re.match(r"^```(?:markdown|md)\s*\n([\s\S]*?)\n```$", text, re.I)
    if m_wrap:
        text = m_wrap.group(1).strip()

    # Convert \[ ... \] -> $$ ... $$ and \( ... \) -> $ ... $
    text = re.sub(
        r"\\\[([\s\S]*?)\\\]",
        lambda m: f"\n$$\n{m.group(1).strip()}\n$$\n",
        text,
    )
    text = re.sub(
        r"\\\(([\s\S]*?)\\\)",
        lambda m: f"${m.group(1).strip()}$",
        text,
    )
    return _protect_currency_dollars(text)


def parse_inline_spans(line: str) -> list[InlineSpan]:
    """Parse a single line into text spans (bold, italic, inline code) and inline math spans."""
    if not line:
        return []

    spans: list[InlineSpan] = []
    # Tokenize inline code `...` and inline math $...$ first
    token_re = re.compile(r"(`[^`\n]+`)|((?<!\\)\$[^\$\n]+?(?<!\\)\$)")
    pos = 0
    for match in token_re.finditer(line):
        if match.start() > pos:
            _append_formatted_text_spans(spans, line[pos : match.start()])
        code_tok, math_tok = match.group(1), match.group(2)
        if code_tok is not None:
            spans.append(InlineSpan(kind="text", text=code_tok[1:-1], code=True))
        elif math_tok is not None:
            inner = math_tok[1:-1]
            if _is_probable_math(inner):
                spans.append(InlineSpan(kind="math", text=inner.strip()))
            else:
                _append_formatted_text_spans(spans, math_tok)
        pos = match.end()

    if pos < len(line):
        _append_formatted_text_spans(spans, line[pos:])

    return spans


def _append_formatted_text_spans(out: list[InlineSpan], text: str) -> None:
    """Split plain text by **bold** and *italic* markers."""
    if not text:
        return
    # Unescape \$ -> $
    cleaned = text.replace(r"\$", "$")
    fmt_re = re.compile(r"(\*\*[^*]+\*\*|\*[^*\n]+\*)")
    idx = 0
    for m in fmt_re.finditer(cleaned):
        if m.start() > idx:
            out.append(InlineSpan(kind="text", text=cleaned[idx : m.start()]))
        tok = m.group(1)
        if tok.startswith("**") and tok.endswith("**"):
            out.append(InlineSpan(kind="text", text=tok[2:-2], bold=True))
        elif tok.startswith("*") and tok.endswith("*"):
            out.append(InlineSpan(kind="text", text=tok[1:-1], italic=True))
        idx = m.end()
    if idx < len(cleaned):
        out.append(InlineSpan(kind="text", text=cleaned[idx:]))


def _split_table_cells(row_line: str) -> list[str]:
    stripped = row_line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    return [cell.strip() for cell in stripped.split("|")]


def strip_markdown_plain(cell_text: str) -> str:
    """Clean basic markdown wrappers inside table headers/cells while keeping math readable."""
    cleaned = re.sub(r"\*\*([^*]+)\*\*", r"\1", cell_text)
    cleaned = re.sub(r"`([^`]+)`", r"\1", cleaned)
    return cleaned.strip()


def parse_markdown_blocks(raw: str | None) -> list[ParsedBlock]:
    """Parse Markdown + GFM tables + LaTeX display/inline math + fenced code into blocks."""
    normalized = normalize_export_markdown(raw)
    if not normalized:
        return []

    lines = normalized.split("\n")
    blocks: list[ParsedBlock] = []
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # 1. Fenced code block ```lang ... ```
        if stripped.startswith("```"):
            lang = stripped[3:].strip()
            code_lines: list[str] = []
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            if i < n:
                i += 1
            blocks.append(CodeBlock(language=lang, code="\n".join(code_lines)))
            continue

        # 2. Display math $$ ... $$ (single-line or multi-line)
        if stripped.startswith("$$"):
            if stripped.endswith("$$") and len(stripped) > 4:
                blocks.append(MathDisplayBlock(latex=stripped[2:-2].strip()))
                i += 1
                continue
            math_lines: list[str] = []
            first_rem = stripped[2:].strip()
            if first_rem:
                math_lines.append(first_rem)
            i += 1
            while i < n:
                cur = lines[i].strip()
                if cur.endswith("$$"):
                    before = cur[:-2].strip()
                    if before:
                        math_lines.append(before)
                    i += 1
                    break
                math_lines.append(lines[i])
                i += 1
            latex_body = "\n".join(math_lines).strip()
            if latex_body:
                blocks.append(MathDisplayBlock(latex=latex_body))
            continue

        # 3. GFM Pipe Table
        if _TABLE_ROW_RE.match(line) and (i + 1 < n) and _TABLE_DELIM_RE.match(lines[i + 1]):
            headers = _split_table_cells(line)
            col_count = max(1, len(headers))
            i += 2  # Skip header + delimiter
            rows: list[list[str]] = []
            while i < n and _TABLE_ROW_RE.match(lines[i]):
                cells = _split_table_cells(lines[i])
                if len(cells) < col_count:
                    cells.extend([""] * (col_count - len(cells)))
                elif len(cells) > col_count:
                    cells = cells[:col_count]
                rows.append(cells)
                i += 1
            blocks.append(TableBlock(headers=headers, rows=rows))
            continue

        # 4. Markdown headings (#, ##, ###)
        m_head = re.match(r"^#{1,6}\s+(.*)$", stripped)
        if m_head:
            blocks.append(
                ParagraphBlock(spans=[InlineSpan(kind="text", text=m_head.group(1).strip(), bold=True)])
            )
            i += 1
            continue

        # 5. Bullet list item
        m_bul = _BULLET_RE.match(line)
        if m_bul:
            blocks.append(ListItemBlock(marker="•", spans=parse_inline_spans(m_bul.group(1).strip())))
            i += 1
            continue

        # 6. Numbered list item
        m_num = _NUMBERED_RE.match(line)
        if m_num:
            blocks.append(
                ListItemBlock(marker=m_num.group(1), spans=parse_inline_spans(m_num.group(2).strip()))
            )
            i += 1
            continue

        # 7. Blockquote (> ...)
        if stripped.startswith(">"):
            bq_text = re.sub(r"^>\s*", "", stripped)
            spans = parse_inline_spans(bq_text)
            for sp in spans:
                if sp.kind == "text" and not sp.code:
                    sp.italic = True
            blocks.append(ParagraphBlock(spans=spans))
            i += 1
            continue

        # 8. Standard paragraph line
        blocks.append(ParagraphBlock(spans=parse_inline_spans(stripped)))
        i += 1

    return blocks
