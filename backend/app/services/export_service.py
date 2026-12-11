"""PDF & DOCX Export Service for Question Banks and Practice Attempts (YC 10).

Supports:
- Both PDF (ReportLab + embedded Unicode TTF + registerFontFamily) and DOCX (python-docx).
- Question Bank export in two modes: `questions_only` and `with_answers` (locked until graded).
- Practice Attempt review export (locked until `status == 'graded'`).
- Vietnamese Unicode diacritics, LaTeX math conversion (preserving currency like `$5 and $10`),
  normalized Markdown tables with explicit `colWidths`, XML 1.0 control-char stripping,
  RFC 5987 safe `Content-Disposition` headers, and non-blocking `asyncio.to_thread` rendering.
"""

from __future__ import annotations

import asyncio
import io
import logging
import os
import re
import threading
import unicodedata
import urllib.parse
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Annotated, Any
from xml.sax.saxutils import escape as xml_escape

from fastapi import Depends

from app.repositories.clo_repo import CLORepository, get_clo_repo
from app.repositories.practice_repo import PracticeRepository, get_practice_repo
from app.repositories.question_repo import QuestionRepository, get_question_repo

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants & Regexes
# ---------------------------------------------------------------------------

MEDIA_TYPE_PDF = "application/pdf"
MEDIA_TYPE_DOCX = (
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
)

_XML_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_SAFE_ASCII_RE = re.compile(r"[^A-Za-z0-9._-]+")
_MULTI_UNDERSCORE_RE = re.compile(r"_+")
_TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?\s*$")

_QUESTION_TYPE_LABELS: dict[str, str] = {
    "multiple_choice": "Trắc nghiệm",
    "short_answer": "Trả lời ngắn",
    "essay": "Tự luận",
}

_DIFFICULTY_LABELS: dict[str, str] = {
    "easy": "Cơ bản",
    "medium": "Trung bình",
    "hard": "Nâng cao",
}

_SUPERSCRIPT_MAP = str.maketrans(
    "0123456789+-=()ni",
    "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱ",
)
_SUBSCRIPT_MAP = str.maketrans(
    "0123456789+-=()aeoxinkm",
    "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₒₓᵢₙₖₘ",
)

_LATEX_SYMBOLS: list[tuple[str, str]] = [
    (r"\\Leftrightarrow\b", "⇔"),
    (r"\\Rightarrow\b", "⇒"),
    (r"\\Leftarrow\b", "⇐"),
    (r"\\leftrightarrow\b", "↔"),
    (r"\\rightarrow\b", "→"),
    (r"\\leftarrow\b", "←"),
    (r"\\to\b", "→"),
    (r"\\leq\b", "≤"),
    (r"\\le\b", "≤"),
    (r"\\geq\b", "≥"),
    (r"\\ge\b", "≥"),
    (r"\\neq\b", "≠"),
    (r"\\ne\b", "≠"),
    (r"\\approx\b", "≈"),
    (r"\\equiv\b", "≡"),
    (r"\\pm\b", "±"),
    (r"\\mp\b", "∓"),
    (r"\\times\b", "×"),
    (r"\\cdot\b", "·"),
    (r"\\div\b", "÷"),
    (r"\\infty\b", "∞"),
    (r"\\sum\b", "∑"),
    (r"\\prod\b", "∏"),
    (r"\\int\b", "∫"),
    (r"\\partial\b", "∂"),
    (r"\\nabla\b", "∇"),
    (r"\\notin\b", "∉"),
    (r"\\in\b", "∈"),
    (r"\\subseteq\b", "⊆"),
    (r"\\subset\b", "⊂"),
    (r"\\supseteq\b", "⊇"),
    (r"\\supset\b", "⊃"),
    (r"\\cup\b", "∪"),
    (r"\\cap\b", "∩"),
    (r"\\forall\b", "∀"),
    (r"\\exists\b", "∃"),
    (r"\\emptyset\b", "∅"),
    (r"\\cdots\b", "…"),
    (r"\\ldots\b", "…"),
    (r"\\dots\b", "…"),
    # Greek
    (r"\\alpha\b", "α"),
    (r"\\beta\b", "β"),
    (r"\\gamma\b", "γ"),
    (r"\\Gamma\b", "Γ"),
    (r"\\delta\b", "δ"),
    (r"\\Delta\b", "Δ"),
    (r"\\varepsilon\b", "ε"),
    (r"\\epsilon\b", "ε"),
    (r"\\zeta\b", "ζ"),
    (r"\\eta\b", "η"),
    (r"\\theta\b", "θ"),
    (r"\\Theta\b", "Θ"),
    (r"\\lambda\b", "λ"),
    (r"\\Lambda\b", "Λ"),
    (r"\\mu\b", "μ"),
    (r"\\nu\b", "ν"),
    (r"\\pi\b", "π"),
    (r"\\Pi\b", "Π"),
    (r"\\rho\b", "ρ"),
    (r"\\sigma\b", "σ"),
    (r"\\Sigma\b", "Σ"),
    (r"\\tau\b", "τ"),
    (r"\\varphi\b", "φ"),
    (r"\\phi\b", "φ"),
    (r"\\Phi\b", "Φ"),
    (r"\\chi\b", "χ"),
    (r"\\psi\b", "ψ"),
    (r"\\omega\b", "ω"),
    (r"\\Omega\b", "Ω"),
    # Functions
    (r"\\(log|ln|sin|cos|tan|cot|sec|csc|lim|max|min|exp|arg|det|gcd)\b", r"\1"),
]

_FONT_LOCK = threading.Lock()
# ReportLab TTFontFile.makeSubset mutates shared singleton font stream cursors without locking.
_PDF_RENDER_LOCK = threading.Lock()
_REGISTERED_PDF_FONTS: dict[str, str] | None = None


# ---------------------------------------------------------------------------
# Domain Exceptions & DTOs
# ---------------------------------------------------------------------------


class ExportError(Exception):
    """Base error for export operations."""


class ExportNotFoundError(ExportError):
    """Raised when target bank or attempt does not exist or is not owned by user."""


class ExportForbiddenError(ExportError):
    """Raised when exporting answers/review is locked until grading completes."""


class ExportValidationError(ExportError):
    """Raised when unsupported format or mode is requested."""


@dataclass(slots=True)
class ExportPayload:
    """Rendered binary export artifact ready to stream via FastAPI Response."""

    content: bytes
    media_type: str
    filename: str
    content_disposition: str


@dataclass(slots=True)
class _ExportQuestionItem:
    index: int
    question_type: str
    difficulty: str
    content: str
    options: list[str]
    correct_answer: str | None
    explanation: str | None
    clo_codes: list[str] = field(default_factory=list)
    chapter_name: str | None = None
    # Attempt-only fields
    student_answer: str | None = None
    score: float | None = None
    max_score: float | None = None
    feedback: str | None = None
    rationale: str | None = None


@dataclass(slots=True)
class _ExportDocumentSnapshot:
    title: str
    subtitle: str
    course_name: str | None
    mode: str  # "questions_only" | "with_answers" | "attempt_review"
    exported_at: str
    metadata_lines: list[str]
    questions: list[_ExportQuestionItem]


# ---------------------------------------------------------------------------
# Text, Filename, Header & LaTeX Helpers
# ---------------------------------------------------------------------------


def strip_xml_control_chars(text: str | None) -> str:
    """Remove XML 1.0 illegal control characters (e.g. \\x0c form feed from PDFs)."""
    if not text:
        return ""
    return _XML_CONTROL_CHAR_RE.sub("", str(text))


def _fold_vietnamese_ascii(text: str) -> str:
    """Convert Vietnamese diacritics into ASCII letters before filename sanitization."""
    replaced = text.replace("đ", "d").replace("Đ", "D")
    decomposed = unicodedata.normalize("NFKD", replaced)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def sanitize_filename_ascii(name: str, fallback: str = "export", max_len: int = 100) -> str:
    """Produce a safe ASCII filename stem/name with Vietnamese diacritics folded."""
    cleaned = strip_xml_control_chars(name).replace("\r", " ").replace("\n", " ")
    # Strip any directory components
    cleaned = cleaned.replace("\\", "/").split("/")[-1].strip()
    folded = _fold_vietnamese_ascii(cleaned)
    safe = _SAFE_ASCII_RE.sub("_", folded)
    safe = _MULTI_UNDERSCORE_RE.sub("_", safe).strip("._-")
    if not safe:
        safe = fallback
    return safe[:max_len]


def sanitize_storage_filename(name: str, fallback: str = "attachment") -> str:
    """Sanitize a filename before embedding into a MinIO object key (preserves extension)."""
    cleaned = strip_xml_control_chars(name).replace("\r", "").replace("\n", "")
    leaf = cleaned.replace("\\", "/").split("/")[-1].strip()
    stem, ext = os.path.splitext(leaf)
    safe_stem = sanitize_filename_ascii(stem, fallback=fallback, max_len=80)
    safe_ext = re.sub(r"[^A-Za-z0-9.]", "", ext)[:12]
    return f"{safe_stem}{safe_ext}"


def build_content_disposition(filename: str, fallback_stem: str = "download") -> str:
    """Build a safe RFC 5987 Content-Disposition header immune to header injection & latin-1 errors."""
    clean_utf8 = strip_xml_control_chars(filename).replace("\r", "").replace("\n", "")
    clean_utf8 = clean_utf8.replace("\\", "/").split("/")[-1]
    clean_utf8 = clean_utf8.replace('"', "").replace(";", "").strip()
    if not clean_utf8:
        clean_utf8 = fallback_stem

    stem, ext = os.path.splitext(clean_utf8)
    safe_ext = re.sub(r"[^A-Za-z0-9.]", "", ext)[:12]
    ascii_stem = sanitize_filename_ascii(stem, fallback=fallback_stem, max_len=90)
    ascii_filename = f"{ascii_stem}{safe_ext}"
    utf8_encoded = urllib.parse.quote(clean_utf8[:140], safe="")
    return f"attachment; filename=\"{ascii_filename}\"; filename*=UTF-8''{utf8_encoded}"


def _convert_script(expr: str, table: Mapping[int, str | int], prefix: str) -> str:
    """Map simple superscripts/subscripts to Unicode or fall back to readable caret/underscore."""
    stripped = expr.strip()
    if not stripped:
        return ""
    if all(ord(ch) in table for ch in stripped):
        return stripped.translate(table)
    return f"{prefix}({stripped})" if len(stripped) > 1 else f"{prefix}{stripped}"


def _convert_latex_expr(expr: str) -> str:
    """Convert an inner LaTeX math expression into readable Unicode."""
    out = expr.strip()
    out = re.sub(r"\\(left|right)\b", "", out)
    out = re.sub(r"\\(?:text|mathrm|mathbf|mathit|operatorname)\{([^{}]*)\}", r"\1", out)

    # Iteratively unwrap \frac{a}{b} and \sqrt{a}
    for _ in range(5):
        new_out = re.sub(
            r"\\(?:d|t)?frac\{([^{}]+)\}\{([^{}]+)\}",
            r"(\1)/(\2)",
            out,
        )
        new_out = re.sub(r"\\sqrt\[([^{}\]]+)\]\{([^{}]+)\}", r"\1√(\2)", new_out)
        new_out = re.sub(r"\\sqrt\{([^{}]+)\}", r"√(\1)", new_out)
        if new_out == out:
            break
        out = new_out

    for pattern, repl in _LATEX_SYMBOLS:
        out = re.sub(pattern, repl, out)

    # Superscripts and subscripts
    out = re.sub(
        r"\^\{([^{}]+)\}",
        lambda m: _convert_script(m.group(1), _SUPERSCRIPT_MAP, "^"),
        out,
    )
    out = re.sub(
        r"\^([A-Za-z0-9])",
        lambda m: _convert_script(m.group(1), _SUPERSCRIPT_MAP, "^"),
        out,
    )
    out = re.sub(
        r"_\{([^{}]+)\}",
        lambda m: _convert_script(m.group(1), _SUBSCRIPT_MAP, "_"),
        out,
    )
    out = re.sub(
        r"_([A-Za-z0-9])",
        lambda m: _convert_script(m.group(1), _SUBSCRIPT_MAP, "_"),
        out,
    )

    out = out.replace(r"\{", "{").replace(r"\}", "}").replace(r"\%", "%")
    out = re.sub(r"\\[,;:! ]", " ", out)
    out = re.sub(r"[{}]", "", out)
    out = re.sub(r"\s{2,}", " ", out)
    return out.strip()


def _looks_like_inline_math(inner: str) -> bool:
    """Return False for currency spans like '$5 and $10' so money prose stays untouched."""
    if not inner or inner[0].isspace() or inner[-1].isspace():
        return False
    # If inner starts with a digit and contains spaces with prose words (no math operators), treat as currency.
    if inner[0].isdigit() and " " in inner:
        has_math_op = any(ch in inner for ch in ("\\", "^", "_", "=", "+", "*", "<", ">"))
        if not has_math_op:
            return False
    return True


def convert_latex_to_readable(text: str | None) -> str:
    """Convert LaTeX math expressions to Unicode while preserving plain prose and currency."""
    cleaned = strip_xml_control_chars(text)
    if not cleaned:
        return ""

    # 1. Display math $$...$$ and \[...\]
    out = re.sub(
        r"\$\$(.+?)\$\$",
        lambda m: _convert_latex_expr(m.group(1)),
        cleaned,
        flags=re.DOTALL,
    )
    out = re.sub(
        r"\\\[(.+?)\\\]",
        lambda m: _convert_latex_expr(m.group(1)),
        out,
        flags=re.DOTALL,
    )
    # 2. Inline \(...\)
    out = re.sub(
        r"\\\((.+?)\\\)",
        lambda m: _convert_latex_expr(m.group(1)),
        out,
        flags=re.DOTALL,
    )
    # 3. Inline $...$ (guarded against currency like "$5 and $10")
    out = re.sub(
        r"(?<!\\)\$([^$\n]+?)(?<!\\)\$",
        lambda m: _convert_latex_expr(m.group(1))
        if _looks_like_inline_math(m.group(1))
        else m.group(0),
        out,
    )
    # 4. Bare LaTeX commands outside delimiters (e.g., \frac{1}{2}, \log_2 n, \le)
    if "\\" in out:
        for _ in range(3):
            updated = re.sub(
                r"\\(?:d|t)?frac\{([^{}]+)\}\{([^{}]+)\}",
                r"(\1)/(\2)",
                out,
            )
            updated = re.sub(r"\\sqrt\{([^{}]+)\}", r"√(\1)", updated)
            if updated == out:
                break
            out = updated
        for pattern, repl in _LATEX_SYMBOLS:
            out = re.sub(pattern, repl, out)
        # Apply bare sub/superscripts attached to math functions or variables (e.g. log_2 n, O(n^2))
        out = re.sub(
            r"(?<=[A-Za-z0-9)])\^\{([^{}]+)\}",
            lambda m: _convert_script(m.group(1), _SUPERSCRIPT_MAP, "^"),
            out,
        )
        out = re.sub(
            r"(?<=[A-Za-z0-9)])_\{([^{}]+)\}",
            lambda m: _convert_script(m.group(1), _SUBSCRIPT_MAP, "_"),
            out,
        )
        out = re.sub(
            r"\b(log|x|a|n|k|i|j)_([0-9])\b",
            lambda m: f"{m.group(1)}{_convert_script(m.group(2), _SUBSCRIPT_MAP, '_')}",
            out,
        )

    return out


# ---------------------------------------------------------------------------
# Markdown Block & Inline Parsing
# ---------------------------------------------------------------------------


def _split_table_row(line: str) -> list[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    return [cell.strip() for cell in stripped.split("|")]


def _parse_markdown_blocks(text: str | None) -> list[dict[str, Any]]:
    """Parse sanitized text into headings, bullets, code blocks, normalized tables, and paragraphs."""
    normalized = convert_latex_to_readable(text).replace("\r\n", "\n").replace("\r", "\n")
    if not normalized.strip():
        return []

    lines = normalized.split("\n")
    blocks: list[dict[str, Any]] = []
    idx = 0
    total = len(lines)

    while idx < total:
        raw_line = lines[idx]
        stripped = raw_line.strip()

        if not stripped:
            idx += 1
            continue

        # Fenced code block
        if stripped.startswith("```"):
            code_lines: list[str] = []
            idx += 1
            while idx < total and not lines[idx].strip().startswith("```"):
                code_lines.append(lines[idx])
                idx += 1
            if idx < total:
                idx += 1  # consume closing fence
            blocks.append({"type": "code", "text": "\n".join(code_lines)})
            continue

        # Markdown pipe table (header + separator row)
        if (
            "|" in stripped
            and idx + 1 < total
            and _TABLE_SEP_RE.match(lines[idx + 1].strip())
        ):
            headers = _split_table_row(stripped)
            idx += 2
            rows: list[list[str]] = []
            while idx < total and "|" in lines[idx] and lines[idx].strip():
                rows.append(_split_table_row(lines[idx]))
                idx += 1
            num_cols = max(
                len(headers),
                max((len(r) for r in rows), default=0),
                1,
            )
            padded_headers = headers + [""] * (num_cols - len(headers))
            padded_rows = [r + [""] * (num_cols - len(r)) for r in rows]
            blocks.append(
                {
                    "type": "table",
                    "headers": padded_headers,
                    "rows": padded_rows,
                    "num_cols": num_cols,
                }
            )
            continue

        # Headings
        heading_match = re.match(r"^(#{1,3})\s+(.+)$", stripped)
        if heading_match:
            blocks.append(
                {
                    "type": "heading",
                    "level": len(heading_match.group(1)),
                    "text": heading_match.group(2).strip(),
                }
            )
            idx += 1
            continue

        # Bullet list item
        bullet_match = re.match(r"^[-*•]\s+(.+)$", stripped)
        if bullet_match:
            blocks.append({"type": "bullet", "text": bullet_match.group(1).strip()})
            idx += 1
            continue

        # Regular paragraph: merge contiguous plain lines
        para_lines = [stripped]
        idx += 1
        while idx < total:
            nxt = lines[idx].strip()
            if (
                not nxt
                or nxt.startswith("```")
                or re.match(r"^(#{1,3})\s+", nxt)
                or re.match(r"^[-*•]\s+", nxt)
                or (
                    "|" in nxt
                    and idx + 1 < total
                    and _TABLE_SEP_RE.match(lines[idx + 1].strip())
                )
            ):
                break
            para_lines.append(nxt)
            idx += 1
        blocks.append({"type": "paragraph", "text": " ".join(para_lines)})

    return blocks


def _markdown_inline_to_rl(text: str, mono_font: str | None = None) -> str:
    """Convert inline **bold**, *italic*, `code` into XML-safe ReportLab Paragraph markup."""
    escaped = xml_escape(strip_xml_control_chars(text))
    # Inline code first so asterisks inside code stay literal
    if mono_font:
        escaped = re.sub(
            r"`([^`\n]+)`",
            rf'<font name="{mono_font}">\1</font>',
            escaped,
        )
    else:
        escaped = re.sub(r"`([^`\n]+)`", r"<b>\1</b>", escaped)
    escaped = re.sub(r"\*\*([^*\n]+?)\*\*", r"<b>\1</b>", escaped)
    escaped = re.sub(r"(?<!\*)\*([^*\n]+?)\*(?!\*)", r"<i>\1</i>", escaped)
    return escaped


def _tokenize_inline_markdown(text: str) -> list[tuple[str, str]]:
    """Split inline markdown into (style, text) tokens for python-docx runs."""
    clean = strip_xml_control_chars(text)
    pattern = re.compile(r"(`[^`\n]+`|\*\*[^*\n]+?\*\*|\*[^*\n]+?\*)")
    tokens: list[tuple[str, str]] = []
    pos = 0
    for match in pattern.finditer(clean):
        if match.start() > pos:
            tokens.append(("normal", clean[pos : match.start()]))
        raw = match.group(0)
        if raw.startswith("`") and raw.endswith("`"):
            tokens.append(("code", raw[1:-1]))
        elif raw.startswith("**") and raw.endswith("**"):
            tokens.append(("bold", raw[2:-2]))
        elif raw.startswith("*") and raw.endswith("*"):
            tokens.append(("italic", raw[1:-1]))
        else:
            tokens.append(("normal", raw))
        pos = match.end()
    if pos < len(clean):
        tokens.append(("normal", clean[pos:]))
    return tokens


# ---------------------------------------------------------------------------
# ReportLab Unicode Font Registration (Audit #27 & #48)
# ---------------------------------------------------------------------------


def _find_first_existing(paths: list[str]) -> str | None:
    for path in paths:
        if os.path.isfile(path):
            return path
    return None


def _ensure_unicode_pdf_fonts() -> dict[str, str]:
    """Register Unicode TTF fonts + fontFamily('EduSenseUnicode') once, thread-safely."""
    global _REGISTERED_PDF_FONTS
    with _FONT_LOCK:
        if _REGISTERED_PDF_FONTS is not None:
            return _REGISTERED_PDF_FONTS

        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont

        regular_path = _find_first_existing(
            [
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
                "C:/Windows/Fonts/arial.ttf",
                "C:/Windows/Fonts/segoeui.ttf",
            ]
        )
        bold_path = _find_first_existing(
            [
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
                "C:/Windows/Fonts/arialbd.ttf",
                "C:/Windows/Fonts/segoeuib.ttf",
            ]
        )
        italic_path = _find_first_existing(
            [
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf",
                "/usr/share/fonts/truetype/noto/NotoSans-Italic.ttf",
                "C:/Windows/Fonts/ariali.ttf",
                "C:/Windows/Fonts/segoeuii.ttf",
            ]
        )
        bold_italic_path = _find_first_existing(
            [
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-BoldOblique.ttf",
                "/usr/share/fonts/truetype/noto/NotoSans-BoldItalic.ttf",
                "C:/Windows/Fonts/arialbi.ttf",
                "C:/Windows/Fonts/segoeuiz.ttf",
            ]
        )
        mono_path = _find_first_existing(
            [
                "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
                "C:/Windows/Fonts/consola.ttf",
            ]
        )

        if not regular_path:
            logger.warning(
                "No Unicode TTF font found for PDF export; falling back to Helvetica "
                "(Vietnamese glyphs may be missing)."
            )
            _REGISTERED_PDF_FONTS = {
                "normal": "Helvetica",
                "bold": "Helvetica-Bold",
                "italic": "Helvetica-Oblique",
                "boldItalic": "Helvetica-BoldOblique",
                "mono": "Courier",
                "unicode_ready": "false",
            }
            return _REGISTERED_PDF_FONTS

        normal_name = "EduSenseUnicode"
        pdfmetrics.registerFont(TTFont(normal_name, regular_path))

        if bold_path:
            bold_name = "EduSenseUnicode-Bold"
            pdfmetrics.registerFont(TTFont(bold_name, bold_path))
        else:
            bold_name = normal_name

        if italic_path:
            italic_name = "EduSenseUnicode-Italic"
            pdfmetrics.registerFont(TTFont(italic_name, italic_path))
        else:
            italic_name = normal_name

        if bold_italic_path:
            bold_italic_name = "EduSenseUnicode-BoldItalic"
            pdfmetrics.registerFont(TTFont(bold_italic_name, bold_italic_path))
        else:
            bold_italic_name = bold_name

        # Critical (Audit #27): register font family so <b> and <i> tags never crash or fall back to Helvetica
        pdfmetrics.registerFontFamily(
            normal_name,
            normal=normal_name,
            bold=bold_name,
            italic=italic_name,
            boldItalic=bold_italic_name,
        )

        if mono_path:
            mono_name = "EduSenseMono"
            pdfmetrics.registerFont(TTFont(mono_name, mono_path))
        else:
            mono_name = normal_name

        _REGISTERED_PDF_FONTS = {
            "normal": normal_name,
            "bold": bold_name,
            "italic": italic_name,
            "boldItalic": bold_italic_name,
            "mono": mono_name,
            "unicode_ready": "true",
        }
        return _REGISTERED_PDF_FONTS


# ---------------------------------------------------------------------------
# PDF & DOCX Renderers (CPU-bound; always invoked via asyncio.to_thread)
# ---------------------------------------------------------------------------


def _render_pdf(snapshot: _ExportDocumentSnapshot) -> bytes:
    """Render a snapshot into a UTF-8 Vietnamese-capable PDF byte buffer."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import (
        HRFlowable,
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )

    fonts = _ensure_unicode_pdf_fonts()
    normal_font = fonts["normal"]
    bold_font = fonts["bold"]
    mono_font = fonts["mono"]

    buf = io.BytesIO()
    margin_x = 1.8 * cm
    margin_y = 1.8 * cm
    printable_width = A4[0] - (2 * margin_x)

    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=margin_x,
        rightMargin=margin_x,
        topMargin=margin_y,
        bottomMargin=margin_y,
        title=strip_xml_control_chars(snapshot.title),
        author="EduSense",
    )

    ink = colors.HexColor("#1E293B")
    muted = colors.HexColor("#475569")
    accent = colors.HexColor("#4F46E5")
    success = colors.HexColor("#0F766E")
    border = colors.HexColor("#CBD5E1")
    table_header_bg = colors.HexColor("#EEF2FF")
    code_bg = colors.HexColor("#F8FAFC")

    title_style = ParagraphStyle(
        "EduTitle",
        fontName=bold_font,
        fontSize=15,
        leading=20,
        textColor=ink,
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "EduSubtitle",
        fontName=normal_font,
        fontSize=10,
        leading=14,
        textColor=accent,
        spaceAfter=6,
    )
    meta_style = ParagraphStyle(
        "EduMeta",
        fontName=normal_font,
        fontSize=9,
        leading=13,
        textColor=muted,
        spaceAfter=2,
    )
    q_header_style = ParagraphStyle(
        "EduQHeader",
        fontName=bold_font,
        fontSize=10.5,
        leading=15,
        textColor=ink,
        spaceBefore=8,
        spaceAfter=4,
    )
    body_style = ParagraphStyle(
        "EduBody",
        fontName=normal_font,
        fontSize=10,
        leading=14.5,
        textColor=ink,
        spaceAfter=4,
    )
    indent_style = ParagraphStyle(
        "EduIndent",
        parent=body_style,
        leftIndent=14,
        spaceAfter=3,
    )
    answer_style = ParagraphStyle(
        "EduAnswer",
        parent=indent_style,
        textColor=success,
    )
    note_style = ParagraphStyle(
        "EduNote",
        parent=indent_style,
        textColor=muted,
    )
    code_style = ParagraphStyle(
        "EduCode",
        fontName=mono_font,
        fontSize=8.5,
        leading=12,
        textColor=ink,
        leftIndent=10,
        rightIndent=10,
        backColor=code_bg,
        spaceAfter=4,
    )
    cell_style = ParagraphStyle(
        "EduCell",
        fontName=normal_font,
        fontSize=8.8,
        leading=12,
        textColor=ink,
    )
    cell_header_style = ParagraphStyle(
        "EduCellHeader",
        fontName=bold_font,
        fontSize=8.8,
        leading=12,
        textColor=ink,
    )

    story: list[Any] = []
    story.append(Paragraph(_markdown_inline_to_rl(snapshot.title, mono_font), title_style))
    story.append(Paragraph(_markdown_inline_to_rl(snapshot.subtitle, mono_font), subtitle_style))
    for line in snapshot.metadata_lines:
        story.append(Paragraph(_markdown_inline_to_rl(line, mono_font), meta_style))
    story.append(Spacer(1, 6))
    story.append(HRFlowable(width="100%", thickness=0.8, color=border, spaceAfter=8))

    def append_pdf_rich(
        text: str | None,
        style: ParagraphStyle,
        prefix_bold: str | None = None,
        avail_width: float = printable_width,
    ) -> None:
        blocks = _parse_markdown_blocks(text)
        if not blocks:
            if prefix_bold:
                story.append(Paragraph(f"<b>{xml_escape(prefix_bold)}</b> —", style))
            return

        prefix_used = False
        for blk in blocks:
            btype = blk["type"]
            if btype == "table":
                if prefix_bold and not prefix_used:
                    story.append(Paragraph(f"<b>{xml_escape(prefix_bold)}</b>", style))
                    prefix_used = True
                num_cols = max(1, int(blk["num_cols"]))
                col_widths = [avail_width / num_cols] * num_cols
                table_data: list[list[Any]] = [
                    [
                        Paragraph(_markdown_inline_to_rl(cell, mono_font), cell_header_style)
                        for cell in blk["headers"]
                    ]
                ]
                for row in blk["rows"]:
                    table_data.append(
                        [
                            Paragraph(_markdown_inline_to_rl(cell, mono_font), cell_style)
                            for cell in row
                        ]
                    )
                tbl = Table(table_data, colWidths=col_widths, repeatRows=1)
                tbl.setStyle(
                    TableStyle(
                        [
                            ("BACKGROUND", (0, 0), (-1, 0), table_header_bg),
                            ("GRID", (0, 0), (-1, -1), 0.5, border),
                            ("VALIGN", (0, 0), (-1, -1), "TOP"),
                            ("TOPPADDING", (0, 0), (-1, -1), 4),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                            ("LEFTPADDING", (0, 0), (-1, -1), 5),
                            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                        ]
                    )
                )
                story.append(tbl)
                story.append(Spacer(1, 5))
            elif btype == "code":
                if prefix_bold and not prefix_used:
                    story.append(Paragraph(f"<b>{xml_escape(prefix_bold)}</b>", style))
                    prefix_used = True
                code_html = xml_escape(blk["text"]).replace("\n", "<br/>")
                story.append(Paragraph(code_html, code_style))
            elif btype == "bullet":
                body_html = f"• {_markdown_inline_to_rl(blk['text'], mono_font)}"
                if prefix_bold and not prefix_used:
                    story.append(Paragraph(f"<b>{xml_escape(prefix_bold)}</b>", style))
                    prefix_used = True
                story.append(Paragraph(body_html, indent_style))
            elif btype == "heading":
                body_html = f"<b>{_markdown_inline_to_rl(blk['text'], mono_font)}</b>"
                if prefix_bold and not prefix_used:
                    body_html = f"<b>{xml_escape(prefix_bold)}</b> {body_html}"
                    prefix_used = True
                story.append(Paragraph(body_html, style))
            else:
                body_html = _markdown_inline_to_rl(blk["text"], mono_font)
                if prefix_bold and not prefix_used:
                    body_html = f"<b>{xml_escape(prefix_bold)}</b> {body_html}"
                    prefix_used = True
                story.append(Paragraph(body_html, style))

    for item in snapshot.questions:
        type_label = _QUESTION_TYPE_LABELS.get(item.question_type, item.question_type)
        diff_label = _DIFFICULTY_LABELS.get(item.difficulty, item.difficulty)
        header_parts = [f"Câu {item.index}", f"({type_label} · {diff_label})"]
        if item.clo_codes:
            header_parts.append(" ".join(f"[{code}]" for code in item.clo_codes))
        if snapshot.mode == "attempt_review" and item.max_score is not None:
            score_txt = f"{item.score:.2f}" if item.score is not None else "—"
            header_parts.append(f"— Điểm: {score_txt}/{item.max_score:.2f}")
        story.append(Paragraph(xml_escape(" ".join(header_parts)), q_header_style))

        append_pdf_rich(item.content, body_style)

        if item.options:
            for opt_idx, opt in enumerate(item.options):
                label = chr(ord("A") + opt_idx) if opt_idx < 26 else str(opt_idx + 1)
                opt_clean = str(opt).strip()
                # Avoid doubling prefix like "A. A. ..."
                if re.match(rf"^{label}[\.\)\:]\s+", opt_clean):
                    append_pdf_rich(opt_clean, indent_style)
                else:
                    append_pdf_rich(opt_clean, indent_style, prefix_bold=f"{label}.")

        if snapshot.mode == "attempt_review":
            student_ans = item.student_answer if (item.student_answer or "").strip() else "(Bỏ trống)"
            append_pdf_rich(student_ans, indent_style, prefix_bold="Bài làm của sinh viên:")
            if item.correct_answer:
                append_pdf_rich(item.correct_answer, answer_style, prefix_bold="Đáp án chuẩn:")
            if item.feedback:
                append_pdf_rich(item.feedback, note_style, prefix_bold="Nhận xét:")
            if item.rationale and item.rationale != item.feedback:
                append_pdf_rich(item.rationale, note_style, prefix_bold="Căn cứ chấm điểm:")
            if item.explanation:
                append_pdf_rich(item.explanation, note_style, prefix_bold="Giải thích:")
        elif snapshot.mode == "with_answers":
            if item.correct_answer:
                append_pdf_rich(item.correct_answer, answer_style, prefix_bold="Đáp án:")
            if item.explanation:
                append_pdf_rich(item.explanation, note_style, prefix_bold="Giải thích:")

        story.append(Spacer(1, 4))

    with _PDF_RENDER_LOCK:
        doc.build(story)
    return buf.getvalue()


def _render_docx(snapshot: _ExportDocumentSnapshot) -> bytes:
    """Render a snapshot into a UTF-8 DOCX byte buffer with full rich-text & table support."""
    from docx import Document
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Inches, Pt, RGBColor

    doc = Document()
    normal_style = doc.styles["Normal"]
    normal_style.font.name = "DejaVu Sans"
    normal_style.font.size = Pt(10.5)

    ink = RGBColor(0x1E, 0x29, 0x3B)
    muted = RGBColor(0x47, 0x55, 0x69)
    accent = RGBColor(0x4F, 0x46, 0xE5)
    success = RGBColor(0x0F, 0x76, 0x6E)

    def _shade_cell(cell: Any, fill_hex: str) -> None:
        tc_pr = cell._tc.get_or_add_tcPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), fill_hex)
        tc_pr.append(shd)

    def _add_inline_runs(
        paragraph: Any,
        text: str,
        color: RGBColor | None = None,
        force_bold: bool = False,
    ) -> None:
        for style_kind, segment in _tokenize_inline_markdown(text):
            run = paragraph.add_run(segment)
            if style_kind == "code":
                run.font.name = "DejaVu Sans Mono"
                run.font.size = Pt(9.5)
            else:
                run.font.name = "DejaVu Sans"
            if force_bold or style_kind == "bold":
                run.bold = True
            if style_kind == "italic":
                run.italic = True
            if color is not None:
                run.font.color.rgb = color

    def _append_docx_rich(
        text: str | None,
        prefix_bold: str | None = None,
        indent_inches: float = 0.0,
        color: RGBColor | None = None,
    ) -> None:
        blocks = _parse_markdown_blocks(text)
        if not blocks:
            if prefix_bold:
                p = doc.add_paragraph()
                if indent_inches:
                    p.paragraph_format.left_indent = Inches(indent_inches)
                r = p.add_run(f"{strip_xml_control_chars(prefix_bold)} —")
                r.bold = True
                if color:
                    r.font.color.rgb = color
            return

        prefix_used = False
        for blk in blocks:
            btype = blk["type"]
            if btype == "table":
                if prefix_bold and not prefix_used:
                    p_hdr = doc.add_paragraph()
                    if indent_inches:
                        p_hdr.paragraph_format.left_indent = Inches(indent_inches)
                    r_hdr = p_hdr.add_run(strip_xml_control_chars(prefix_bold))
                    r_hdr.bold = True
                    if color:
                        r_hdr.font.color.rgb = color
                    prefix_used = True
                num_cols = max(1, int(blk["num_cols"]))
                headers = blk["headers"]
                rows = blk["rows"]
                table = doc.add_table(rows=1 + len(rows), cols=num_cols)
                table.style = "Table Grid"
                for c_idx, cell_text in enumerate(headers):
                    cell = table.cell(0, c_idx)
                    _shade_cell(cell, "EEF2FF")
                    p_cell = cell.paragraphs[0]
                    _add_inline_runs(p_cell, cell_text, color=ink, force_bold=True)
                for r_idx, row in enumerate(rows, start=1):
                    for c_idx, cell_text in enumerate(row):
                        p_cell = table.cell(r_idx, c_idx).paragraphs[0]
                        _add_inline_runs(p_cell, cell_text, color=ink)
                doc.add_paragraph()
            elif btype == "code":
                if prefix_bold and not prefix_used:
                    p_hdr = doc.add_paragraph()
                    if indent_inches:
                        p_hdr.paragraph_format.left_indent = Inches(indent_inches)
                    r_hdr = p_hdr.add_run(strip_xml_control_chars(prefix_bold))
                    r_hdr.bold = True
                    prefix_used = True
                p = doc.add_paragraph()
                p.paragraph_format.left_indent = Inches(indent_inches + 0.2)
                r = p.add_run(strip_xml_control_chars(blk["text"]))
                r.font.name = "DejaVu Sans Mono"
                r.font.size = Pt(9.0)
            elif btype == "bullet":
                if prefix_bold and not prefix_used:
                    p_hdr = doc.add_paragraph()
                    if indent_inches:
                        p_hdr.paragraph_format.left_indent = Inches(indent_inches)
                    r_hdr = p_hdr.add_run(strip_xml_control_chars(prefix_bold))
                    r_hdr.bold = True
                    if color:
                        r_hdr.font.color.rgb = color
                    prefix_used = True
                p = doc.add_paragraph(style="List Bullet")
                if indent_inches:
                    p.paragraph_format.left_indent = Inches(indent_inches + 0.25)
                _add_inline_runs(p, blk["text"], color=color)
            else:
                p = doc.add_paragraph()
                if indent_inches:
                    p.paragraph_format.left_indent = Inches(indent_inches)
                p.paragraph_format.space_after = Pt(4)
                if prefix_bold and not prefix_used:
                    r_pref = p.add_run(f"{strip_xml_control_chars(prefix_bold)} ")
                    r_pref.bold = True
                    r_pref.font.name = "DejaVu Sans"
                    if color:
                        r_pref.font.color.rgb = color
                    prefix_used = True
                _add_inline_runs(
                    p,
                    blk["text"],
                    color=color,
                    force_bold=(btype == "heading"),
                )

    # Header section
    p_title = doc.add_paragraph()
    r_title = p_title.add_run(strip_xml_control_chars(snapshot.title))
    r_title.bold = True
    r_title.font.size = Pt(16)
    r_title.font.color.rgb = ink

    p_sub = doc.add_paragraph()
    r_sub = p_sub.add_run(strip_xml_control_chars(snapshot.subtitle))
    r_sub.font.size = Pt(10.5)
    r_sub.font.color.rgb = accent

    for line in snapshot.metadata_lines:
        p_meta = doc.add_paragraph()
        p_meta.paragraph_format.space_after = Pt(2)
        r_meta = p_meta.add_run(strip_xml_control_chars(line))
        r_meta.font.size = Pt(9.5)
        r_meta.font.color.rgb = muted

    # Questions section (Audit #27: use _append_docx_rich for EVERY field)
    for item in snapshot.questions:
        type_label = _QUESTION_TYPE_LABELS.get(item.question_type, item.question_type)
        diff_label = _DIFFICULTY_LABELS.get(item.difficulty, item.difficulty)
        header_parts = [f"Câu {item.index}", f"({type_label} · {diff_label})"]
        if item.clo_codes:
            header_parts.append(" ".join(f"[{code}]" for code in item.clo_codes))
        if snapshot.mode == "attempt_review" and item.max_score is not None:
            score_txt = f"{item.score:.2f}" if item.score is not None else "—"
            header_parts.append(f"— Điểm: {score_txt}/{item.max_score:.2f}")

        p_q = doc.add_paragraph()
        p_q.paragraph_format.space_before = Pt(10)
        p_q.paragraph_format.space_after = Pt(4)
        r_q = p_q.add_run(strip_xml_control_chars(" ".join(header_parts)))
        r_q.bold = True
        r_q.font.size = Pt(11)
        r_q.font.color.rgb = ink

        _append_docx_rich(item.content, color=ink)

        if item.options:
            for opt_idx, opt in enumerate(item.options):
                label = chr(ord("A") + opt_idx) if opt_idx < 26 else str(opt_idx + 1)
                opt_clean = str(opt).strip()
                if re.match(rf"^{label}[\.\)\:]\s+", opt_clean):
                    _append_docx_rich(opt_clean, indent_inches=0.25, color=ink)
                else:
                    _append_docx_rich(
                        opt_clean,
                        prefix_bold=f"{label}.",
                        indent_inches=0.25,
                        color=ink,
                    )

        if snapshot.mode == "attempt_review":
            student_ans = (
                item.student_answer
                if (item.student_answer or "").strip()
                else "(Bỏ trống)"
            )
            _append_docx_rich(
                student_ans,
                prefix_bold="Bài làm của sinh viên:",
                indent_inches=0.2,
                color=ink,
            )
            if item.correct_answer:
                _append_docx_rich(
                    item.correct_answer,
                    prefix_bold="Đáp án chuẩn:",
                    indent_inches=0.2,
                    color=success,
                )
            if item.feedback:
                _append_docx_rich(
                    item.feedback,
                    prefix_bold="Nhận xét:",
                    indent_inches=0.2,
                    color=muted,
                )
            if item.rationale and item.rationale != item.feedback:
                _append_docx_rich(
                    item.rationale,
                    prefix_bold="Căn cứ chấm điểm:",
                    indent_inches=0.2,
                    color=muted,
                )
            if item.explanation:
                _append_docx_rich(
                    item.explanation,
                    prefix_bold="Giải thích:",
                    indent_inches=0.2,
                    color=muted,
                )
        elif snapshot.mode == "with_answers":
            if item.correct_answer:
                _append_docx_rich(
                    item.correct_answer,
                    prefix_bold="Đáp án:",
                    indent_inches=0.2,
                    color=success,
                )
            if item.explanation:
                _append_docx_rich(
                    item.explanation,
                    prefix_bold="Giải thích:",
                    indent_inches=0.2,
                    color=muted,
                )

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# ExportService
# ---------------------------------------------------------------------------


class ExportService:
    """Service coordinating tenant-scoped PDF/DOCX exports without blocking the event loop."""

    def __init__(
        self,
        question_repo: QuestionRepository,
        practice_repo: PracticeRepository,
        clo_repo: CLORepository | None = None,
    ) -> None:
        self.question_repo = question_repo
        self.practice_repo = practice_repo
        self.clo_repo = clo_repo

    async def _resolve_clo_code_map(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID | None,
        questions: list[Any],
    ) -> dict[str, str]:
        """Batch-resolve CLO UUIDs referenced by questions into display codes like 'CLO1'."""
        if not course_id or self.clo_repo is None:
            return {}
        uuid_ids: list[uuid.UUID] = []
        seen: set[uuid.UUID] = set()
        for q in questions:
            for raw_id in getattr(q, "clo_ids", None) or []:
                try:
                    parsed = uuid.UUID(str(raw_id))
                except (ValueError, TypeError):
                    continue
                if parsed not in seen:
                    seen.add(parsed)
                    uuid_ids.append(parsed)
        if not uuid_ids:
            return {}
        clos = await self.clo_repo.list_by_ids(
            clo_ids=uuid_ids,
            course_id=course_id,
            user_id=user_id,
        )
        return {str(c.id): c.code for c in clos}

    @staticmethod
    def _extract_clo_codes(question: Any, clo_map: dict[str, str]) -> list[str]:
        codes: list[str] = []
        for raw_id in getattr(question, "clo_ids", None) or []:
            key = str(raw_id).strip()
            if not key:
                continue
            resolved = clo_map.get(key)
            if resolved:
                codes.append(resolved)
            elif len(key) <= 20 and not re.match(r"^[0-9a-fA-F-]{36}$", key):
                codes.append(key)
        return list(dict.fromkeys(codes))

    async def export_question_bank(
        self,
        user_id: uuid.UUID,
        bank_id: uuid.UUID,
        fmt: str = "pdf",
        mode: str = "questions_only",
    ) -> ExportPayload:
        """Export a question bank as PDF or DOCX in `questions_only` or `with_answers` mode."""
        fmt_norm = (fmt or "").strip().lower()
        mode_norm = (mode or "").strip().lower()
        if fmt_norm not in ("pdf", "docx"):
            raise ExportValidationError("Định dạng xuất không hợp lệ. Chỉ hỗ trợ 'pdf' hoặc 'docx'.")
        if mode_norm not in ("questions_only", "with_answers"):
            raise ExportValidationError(
                "Chế độ xuất không hợp lệ. Chỉ hỗ trợ 'questions_only' hoặc 'with_answers'."
            )

        bank = await self.question_repo.get_bank(user_id=user_id, bank_id=bank_id)
        if bank is None:
            raise ExportNotFoundError(f"Không tìm thấy bộ đề {bank_id}.")

        # Security/pedagogy gate: lock answers until student completes at least 1 graded attempt
        if mode_norm == "with_answers":
            stats = await self.practice_repo.get_bank_attempt_stats(
                user_id=user_id,
                bank_id=bank_id,
            )
            if int(stats.get("completed_attempts", 0)) < 1:
                raise ExportForbiddenError(
                    "Vui lòng hoàn thành và được chấm điểm ít nhất 1 lượt làm bài trước khi xuất bộ đề kèm đáp án."
                )

        questions = list(getattr(bank, "effective_questions", None) or getattr(bank, "questions", None) or [])
        clo_map = await self._resolve_clo_code_map(
            user_id=user_id,
            course_id=getattr(bank, "course_id", None),
            questions=questions,
        )

        course_obj = getattr(bank, "course", None)
        course_name = getattr(course_obj, "name", None) if course_obj else None
        exported_at = datetime.now().strftime("%d/%m/%Y %H:%M")

        mode_label = (
            "Đề bài kèm đáp án & giải thích"
            if mode_norm == "with_answers"
            else "Chỉ đề bài (tự luyện)"
        )
        metadata_lines = [
            f"Số câu hỏi: {len(questions)} | Chế độ: {mode_label} | Xuất lúc: {exported_at}",
        ]
        if course_name:
            metadata_lines.insert(0, f"Môn học: {course_name}")
        if getattr(bank, "chapter_name", None):
            metadata_lines.append(f"Chương: {bank.chapter_name}")

        items = [
            _ExportQuestionItem(
                index=idx,
                question_type=str(getattr(q, "question_type", "multiple_choice")),
                difficulty=str(getattr(q, "difficulty", "medium")),
                content=str(getattr(q, "content", "")),
                options=list(getattr(q, "options", None) or []),
                correct_answer=getattr(q, "correct_answer", None)
                if mode_norm == "with_answers"
                else None,
                explanation=getattr(q, "explanation", None)
                if mode_norm == "with_answers"
                else None,
                clo_codes=self._extract_clo_codes(q, clo_map),
                chapter_name=getattr(q, "chapter_name", None),
            )
            for idx, q in enumerate(questions, start=1)
        ]

        snapshot = _ExportDocumentSnapshot(
            title=str(getattr(bank, "name", None) or "Bộ đề ôn tập EduSense"),
            subtitle=f"EduSense — {mode_label}",
            course_name=course_name,
            mode=mode_norm,
            exported_at=exported_at,
            metadata_lines=metadata_lines,
            questions=items,
        )

        # Run CPU-bound PDF/DOCX rendering off the Uvicorn event loop (Audit #42)
        if fmt_norm == "pdf":
            content_bytes = await asyncio.to_thread(_render_pdf, snapshot)
            media_type = MEDIA_TYPE_PDF
        else:
            content_bytes = await asyncio.to_thread(_render_docx, snapshot)
            media_type = MEDIA_TYPE_DOCX

        suffix = "kem_dap_an" if mode_norm == "with_answers" else "de_bai"
        raw_filename = f"{snapshot.title}_{suffix}.{fmt_norm}"
        ascii_filename = f"{sanitize_filename_ascii(snapshot.title, fallback='bo_de')}_{suffix}.{fmt_norm}"
        return ExportPayload(
            content=content_bytes,
            media_type=media_type,
            filename=ascii_filename,
            content_disposition=build_content_disposition(raw_filename, fallback_stem="bo_de"),
        )

    async def export_practice_attempt(
        self,
        user_id: uuid.UUID,
        attempt_id: uuid.UUID,
        fmt: str = "pdf",
    ) -> ExportPayload:
        """Export a graded practice attempt review (answers, scores, feedback, explanations)."""
        fmt_norm = (fmt or "").strip().lower()
        if fmt_norm not in ("pdf", "docx"):
            raise ExportValidationError("Định dạng xuất không hợp lệ. Chỉ hỗ trợ 'pdf' hoặc 'docx'.")

        attempt = await self.practice_repo.get_attempt(user_id=user_id, attempt_id=attempt_id)
        if attempt is None:
            raise ExportNotFoundError(f"Không tìm thấy lượt làm bài {attempt_id}.")

        if attempt.status != "graded":
            raise ExportForbiddenError(
                "Chỉ có thể xuất bản xem lại sau khi bài làm đã được chấm điểm hoàn tất."
            )

        bank = getattr(attempt, "bank", None)
        bank_questions = list(
            getattr(bank, "effective_questions", None)
            or getattr(bank, "questions", None)
            or []
        ) if bank else []
        results_by_qid = {r.question_id: r for r in (getattr(attempt, "results", None) or [])}

        # Preserve bank order, appending any result whose question wasn't in bank_questions
        ordered_questions: list[Any] = list(bank_questions)
        seen_qids = {q.id for q in ordered_questions}
        for r in getattr(attempt, "results", None) or []:
            if r.question_id not in seen_qids and getattr(r, "question", None) is not None:
                ordered_questions.append(r.question)
                seen_qids.add(r.question_id)

        course_id = getattr(bank, "course_id", None) if bank else None
        clo_map = await self._resolve_clo_code_map(
            user_id=user_id,
            course_id=course_id,
            questions=ordered_questions,
        )

        course_obj = getattr(bank, "course", None) if bank else None
        course_name = getattr(course_obj, "name", None) if course_obj else None
        bank_name = getattr(bank, "name", None) if bank else None
        exported_at = datetime.now().strftime("%d/%m/%Y %H:%M")

        total_score = float(attempt.total_score) if attempt.total_score is not None else 0.0
        max_score = float(attempt.max_score) if attempt.max_score is not None else 10.0
        pct = round((total_score / max_score) * 100, 1) if max_score > 0 else 0.0

        metadata_lines = [
            f"Tổng điểm: {total_score:.2f} / {max_score:.2f} ({pct}%) | "
            f"Số câu: {len(ordered_questions)} | Xuất lúc: {exported_at}",
        ]
        if course_name:
            metadata_lines.insert(0, f"Môn học: {course_name}")
        graded_at = getattr(attempt, "graded_at", None)
        if graded_at is not None:
            metadata_lines.append(
                f"Chấm xong lúc: {graded_at.strftime('%d/%m/%Y %H:%M')}"
            )

        items: list[_ExportQuestionItem] = []
        for idx, q in enumerate(ordered_questions, start=1):
            res = results_by_qid.get(q.id)
            items.append(
                _ExportQuestionItem(
                    index=idx,
                    question_type=str(getattr(q, "question_type", "multiple_choice")),
                    difficulty=str(getattr(q, "difficulty", "medium")),
                    content=str(getattr(q, "content", "")),
                    options=list(getattr(q, "options", None) or []),
                    correct_answer=(
                        getattr(res, "reference_answer", None)
                        if res and getattr(res, "reference_answer", None)
                        else getattr(q, "correct_answer", None)
                    ),
                    explanation=getattr(q, "explanation", None),
                    clo_codes=self._extract_clo_codes(q, clo_map),
                    chapter_name=getattr(q, "chapter_name", None),
                    student_answer=getattr(res, "answer_text", None) if res else None,
                    score=float(res.score) if (res and res.score is not None) else None,
                    max_score=float(res.max_score)
                    if (res and res.max_score is not None)
                    else None,
                    feedback=getattr(res, "feedback", None) if res else None,
                    rationale=getattr(res, "rationale", None) if res else None,
                )
            )

        title = f"Bản xem lại bài làm — {bank_name or 'Bài luyện tập'}"
        snapshot = _ExportDocumentSnapshot(
            title=title,
            subtitle="EduSense — Kết quả & Nhận xét chấm bài chi tiết",
            course_name=course_name,
            mode="attempt_review",
            exported_at=exported_at,
            metadata_lines=metadata_lines,
            questions=items,
        )

        if fmt_norm == "pdf":
            content_bytes = await asyncio.to_thread(_render_pdf, snapshot)
            media_type = MEDIA_TYPE_PDF
        else:
            content_bytes = await asyncio.to_thread(_render_docx, snapshot)
            media_type = MEDIA_TYPE_DOCX

        raw_filename = f"Xem_lai_{bank_name or 'bai_lam'}.{fmt_norm}"
        ascii_filename = f"Xem_lai_{sanitize_filename_ascii(bank_name or 'bai_lam', fallback='bai_lam')}.{fmt_norm}"
        return ExportPayload(
            content=content_bytes,
            media_type=media_type,
            filename=ascii_filename,
            content_disposition=build_content_disposition(raw_filename, fallback_stem="xem_lai_bai_lam"),
        )


def get_export_service(
    question_repo: Annotated[QuestionRepository, Depends(get_question_repo)],
    practice_repo: Annotated[PracticeRepository, Depends(get_practice_repo)],
    clo_repo: Annotated[CLORepository, Depends(get_clo_repo)],
) -> ExportService:
    """FastAPI dependency provider for ExportService."""
    return ExportService(
        question_repo=question_repo,
        practice_repo=practice_repo,
        clo_repo=clo_repo,
    )


__all__ = [
    "ExportError",
    "ExportForbiddenError",
    "ExportNotFoundError",
    "ExportPayload",
    "ExportService",
    "ExportValidationError",
    "MEDIA_TYPE_DOCX",
    "MEDIA_TYPE_PDF",
    "build_content_disposition",
    "convert_latex_to_readable",
    "get_export_service",
    "sanitize_filename_ascii",
    "sanitize_storage_filename",
    "strip_xml_control_chars",
]
