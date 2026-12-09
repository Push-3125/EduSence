"""Unit tests for centralized prompt formatting contract and JSON LaTeX sanitizer."""

import json

from pydantic import BaseModel

from app.core.prompts import (
    AI_JSON_FORMAT_INSTRUCTIONS,
    AI_OUTPUT_FORMAT_INSTRUCTIONS,
    sanitize_json_latex_escapes,
)


class SampleMathItem(BaseModel):
    title: str
    formula: str
    explanation: str


def test_prompts_contract_constants():
    """Verify presence of all required contract rules."""
    assert "GitHub-Flavored Markdown (GFM)" in AI_OUTPUT_FORMAT_INSTRUCTIONS
    assert "Do NOT emit raw HTML" in AI_OUTPUT_FORMAT_INSTRUCTIONS
    assert "BLANK LINE" in AI_OUTPUT_FORMAT_INSTRUCTIONS
    assert "$formula$" in AI_OUTPUT_FORMAT_INSTRUCTIONS
    assert "$$formula$$" in AI_OUTPUT_FORMAT_INSTRUCTIONS
    assert "Do NOT use `\\(...\\)` or `\\[...\\]`" in AI_OUTPUT_FORMAT_INSTRUCTIONS
    assert "RFC 8259" in AI_JSON_FORMAT_INSTRUCTIONS


def test_sanitize_json_latex_escapes_with_valid_and_invalid_escapes():
    r"""Verify that unescaped LaTeX backslashes like \frac, \times, \log are sanitized."""
    # Raw JSON with unescaped backslashes simulating what LLM returns
    # \log has invalid escape \l
    # \frac has \f which standard JSON parses as formfeed \x0c
    # \times has \t which standard JSON parses as tab \x09
    raw_invalid_json = '{"title": "Toán học", "formula": "\\frac{1}{2} + \\log(n)", "explanation": "Nhân \\times và góc \\theta"}'  # noqa: E501

    # Directly calling json.loads on invalid escape fails
    # But after sanitizing, it should parse cleanly into Pydantic model
    sanitized = sanitize_json_latex_escapes(raw_invalid_json)
    data = json.loads(sanitized)
    item = SampleMathItem.model_validate(data)

    assert item.title == "Toán học"
    assert "\\frac" in item.formula
    assert "\\log" in item.formula
    assert "\\times" in item.explanation
    assert "\\theta" in item.explanation
