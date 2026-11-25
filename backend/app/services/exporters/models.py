"""Data models for PDF and DOCX exam/attempt export rendering."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

ExportFormat = Literal["pdf", "docx"]
ExportMode = Literal["questions_only", "with_answers"]


@dataclass(slots=True)
class ExportRubricItem:
    """Single criterion grade in an essay rubric breakdown table."""

    criterion_name: str
    awarded_points: float
    max_points: float
    comment: str = ""


@dataclass(slots=True)
class ExportQuestionData:
    """Normalized question data ready for PDF/DOCX rendering."""

    index: int
    question_type: str  # 'multiple_choice' | 'short_answer' | 'essay'
    content: str
    options: list[str] = field(default_factory=list)
    correct_answer: str | None = None
    explanation: str | None = None
    difficulty: str = "medium"
    taxonomy_level: str | None = None
    chapter_index: int | None = None
    chapter_name: str | None = None
    clo_codes: list[str] = field(default_factory=list)
    document_name: str | None = None
    page_number: int | str | None = None
    quote_snippet: str | None = None

    # Populated only for Attempt Review exports
    student_answer: str | None = None
    submitted_files: list[str] = field(default_factory=list)
    awarded_score: float | None = None
    max_score: float | None = None
    ai_feedback: str | None = None
    ai_rationale: str | None = None
    reference_answer: str | None = None
    rubric_items: list[ExportRubricItem] = field(default_factory=list)


@dataclass(slots=True)
class ExportDocumentPayload:
    """Unified payload consumed by PdfExporter and DocxExporter."""

    export_kind: Literal["question_bank", "attempt_review"]
    mode: ExportMode
    title: str
    category_badge: str
    course_name: str | None = None
    course_code: str | None = None
    chapter_label: str | None = None
    description: str | None = None
    student_name: str | None = None
    submitted_at: datetime | None = None
    graded_at: datetime | None = None
    status_label: str | None = None
    total_score: float | None = None
    max_score: float = 10.0
    percentage: float | None = None
    all_clo_codes: list[str] = field(default_factory=list)
    suggested_minutes: int | None = None
    questions: list[ExportQuestionData] = field(default_factory=list)
