"""Centralized AI Output Formatting Instructions & System Prompt Contract.

Enforces standardized, parseable, and rendered GitHub-Flavored Markdown,
LaTeX formulas (inline $...$ and block $$...$$), and strict JSON escaping
across all EduSense AI services (Chat, Summaries, Question Banks, Grading, Study Plans).
"""

from __future__ import annotations

import re

# ---------------------------------------------------------------------------
# Universal Output Format Contract for Text Generation (Markdown & LaTeX)
# ---------------------------------------------------------------------------

AI_OUTPUT_FORMAT_INSTRUCTIONS = (
    "OUTPUT FORMATTING STANDARDS:\n"
    "1. Format all explanations in clean GitHub-Flavored Markdown (GFM). Do NOT emit raw HTML tags.\n"
    "2. Tables:\n"
    "   - Use standard GFM table syntax with header row and delimiter row (e.g., | Col 1 | Col 2 |).\n"
    "   - ALWAYS insert a completely BLANK LINE immediately before the table header and immediately after the last table row.\n"  # noqa: E501
    "   - Keep each row on a single line. Limit tables to a maximum of 5 columns for clean mobile readability.\n"
    "   - Do NOT enclose markdown tables in code fences.\n"
    "3. Mathematical Formulas:\n"
    "   - Express all mathematical formulas and scientific symbols in standard LaTeX.\n"
    "   - Use `$formula$` for inline math (e.g., `$1.44 \\log n$`, `$O(n \\log n)$`, `$x^2 + y^2 = z^2$`).\n"
    "   - Use `$$formula$$` on its own dedicated blank-separated lines for block display equations.\n"
    "   - Do NOT use `\\(...\\)` or `\\[...\\]` delimiters. Do NOT substitute LaTeX with approximate Unicode symbols.\n"
    "   - For currency or standalone amounts, write them in plain text or escape them (e.g., '100 USD', '$100 USD') without math delimiters.\n"  # noqa: E501
    "4. Source Citations (RAG):\n"
    "   - When answering from retrieved documents, maintain exact grounding citations (e.g. [1], [2], or [Doc: ..., Page ...]).\n"  # noqa: E501
    "5. Code Blocks:\n"
    "   - Enclose source code in triple backticks with explicit language identifier (e.g. ```python, ```typescript).\n"
    "6. General Response:\n"
    "   - Do NOT enclose your entire response in code fences like ```markdown ... ```."
)

EDUSENSE_AUDIENCE_AND_TONE_INSTRUCTION = (
    "NGỮ CẢNH NỀN TẢNG & XƯNG HÔ:\n"
    "- EduSense là nền tảng hỗ trợ tự học cá nhân dành cho NGƯỜI MUỐN HỌC thuộc mọi đối tượng "
    "(học sinh, sinh viên, người đi làm, người tự nghiên cứu...), KHÔNG chỉ riêng sinh viên.\n"
    "- Luôn xưng hô nhất quán là 'hệ thống' (hoặc 'EduSense') và gọi người dùng là 'học viên' (hoặc 'bạn'); "
    "không mặc định gọi người học là 'sinh viên'."
)

# ---------------------------------------------------------------------------
# Structured JSON LaTeX Output Guidance
# ---------------------------------------------------------------------------

AI_JSON_FORMAT_INSTRUCTIONS = (
    "JSON OUTPUT ESCAPING RULES:\n"
    "1. When outputting JSON containing LaTeX mathematical formulas in string fields:\n"
    "   - Every LaTeX backslash MUST be double-escaped per RFC 8259 JSON standards.\n"
    "   - For example: write '\\\\frac{a}{b}' (not '\\frac'), '\\\\log n' (not '\\log'), '\\\\times' (not '\\times'), '\\\\theta' (not '\\theta').\n"  # noqa: E501
    "2. Ensure all quotes inside JSON strings are properly escaped as \\\".\n"
    "3. Return raw valid JSON conforming strictly to the requested schema."
)


# ---------------------------------------------------------------------------
# JSON Pre-parsing Sanitizer for LaTeX Backslashes
# ---------------------------------------------------------------------------

def sanitize_json_latex_escapes(raw_json: str) -> str:
    """Pre-sanitize raw JSON string containing unescaped LaTeX backslashes before JSON parsing.

    Fixes:
    - Known LaTeX commands that collide with valid JSON escape characters (\\f -> Form Feed, \\t -> Tab, \\b ->
    Backspace).
    - Invalid JSON escape characters (\\l in \\log, \\s in \\sqrt, \\a in \\alpha, etc.) that cause JSONDecodeError.
    """
    if not raw_json or not isinstance(raw_json, str):
        return ""

    # 1. Escape LaTeX commands that start with valid JSON escape characters (\f, \t, \b, \r, \n)
    # e.g., \frac -> \\frac, \times -> \\times, \theta -> \\theta, \text -> \\text, \beta -> \\beta
    sanitized = re.sub(
        r'(?<!\\)\\(frac|times|theta|text|tau|tan|beta|binom|bar|rho|nabla|nu)\b',
        r'\\\\\1',
        raw_json,
    )

    # 2. Escape all invalid JSON backslashes: \ followed by any char that is NOT ", \, /, b, f, n, r, t, u
    sanitized = re.sub(
        r'(?<!\\)\\([^"\\/bfnrtu])',
        r'\\\\\1',
        sanitized,
    )

    return sanitized
