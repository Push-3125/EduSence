"""PDF & DOCX Practice Export Service with Vietnamese Unicode, Math & Table Support (YC 10).

Supports:
- Question Banks (chapter review, weakness 70/30 set, midterm, final):
  * `mode = "questions_only"` (printable worksheet without answers)
  * `mode = "with_answers"` (includes reference answer, accepted synonyms, detailed explanation, `[CLOx]` badges)
- Graded Practice Attempt Review:
  * Student answer, per-question score, confidence badge, rubric table, reference answer, feedback & rationale.

Formats:
- PDF via ReportLab with embedded DejaVuSans Unicode TTF font (100% Vietnamese diacritics).
- DOCX via `python-docx` with styled tables and UTF-8 Vietnamese font (DejaVu Sans / Arial).

Adheres strictly to Invariant 6 (strict `user_id` ownership verification on every export).
"""

from __future__ import annotations

import io
import logging
import os
import re
import uuid
from dataclasses import dataclass
from typing import Annotated, Any, Literal
from xml.sax.saxutils import escape as xml_escape

from docx import Document as DocxDocument
from docx.shared import Inches, Pt, RGBColor
from fastapi import Depends
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.repositories.clo_repo import CLORepository, get_clo_repo
from app.repositories.practice_repo import PracticeRepository, get_practice_repo
from app.repositories.question_repo import QuestionRepository, get_question_repo

ExportFormat = Literal["pdf", "docx"]
ExportMode = Literal["questions_only", "with_answers"]

_REGISTERED_FONT_REGULAR = "Helvetica"
_REGISTERED_FONT_BOLD = "Helvetica-Bold"
_FONTS_INITIALIZED = False

_UNICODE_FONT_CANDIDATES: list[tuple[str, str]] = [
    (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ),
    (
        "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    ),
    (
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
    ),
    (
        "C:/Windows/Fonts/DejaVuSans.ttf",
        "C:/Windows/Fonts/DejaVuSans-Bold.ttf",
    ),
]


class ExportNotFoundError(Exception):
    """Raised when the requested bank or attempt does not exist or is not owned by the user."""


class ExportAnswersLockedError(Exception):
    """Raised when attempting to export answers before the student has a graded attempt."""


@dataclass(frozen=True)
class ExportedFile:
    """Rendered binary document ready for HTTP attachment streaming."""

    content: bytes
    media_type: str
    filename: str


def _ensure_unicode_pdf_fonts() -> tuple[str, str]:
    """Register Unicode TTF fonts for Vietnamese PDF rendering once per process."""
    global _REGISTERED_FONT_REGULAR, _REGISTERED_FONT_BOLD, _FONTS_INITIALIZED
    if _FONTS_INITIALIZED:
        return _REGISTERED_FONT_REGULAR, _REGISTERED_FONT_BOLD

    for reg_path, bold_path in _UNICODE_FONT_CANDIDATES:
        if os.path.exists(reg_path):
            try:
                pdfmetrics.registerFont(TTFont("EduSenseUnicode", reg_path))
                _REGISTERED_FONT_REGULAR = "EduSenseUnicode"
                if os.path.exists(bold_path):
                    pdfmetrics.registerFont(TTFont("EduSenseUnicode-Bold", bold_path))
                    _REGISTERED_FONT_BOLD = "EduSenseUnicode-Bold"
                else:
                    _REGISTERED_FONT_BOLD = "EduSenseUnicode"
                break
            except Exception as exc:
                logging.getLogger("edusense.services.export").debug(
                    "Unicode font candidate %s skipped: %s", reg_path, exc
                )
                continue

    _FONTS_INITIALIZED = True
    return _REGISTERED_FONT_REGULAR, _REGISTERED_FONT_BOLD


_LATEX_REPLACEMENTS: list[tuple[str, str]] = [
    (r"\\alpha\b", "α"),
    (r"\\beta\b", "β"),
    (r"\\gamma\b", "γ"),
    (r"\\delta\b", "δ"),
    (r"\\Delta\b", "Δ"),
    (r"\\lambda\b", "λ"),
    (r"\\mu\b", "μ"),
    (r"\\sigma\b", "σ"),
    (r"\\Sigma\b", "Σ"),
    (r"\\pi\b", "π"),
    (r"\\theta\b", "θ"),
    (r"\\omega\b", "ω"),
    (r"\\Omega\b", "Ω"),
    (r"\\leq\b|\\le\b", "≤"),
    (r"\\geq\b|\\ge\b", "≥"),
    (r"\\neq\b|\\ne\b", "≠"),
    (r"\\approx\b", "≈"),
    (r"\\times\b", "×"),
    (r"\\cdot\b", "·"),
    (r"\\pm\b", "±"),
    (r"\\infty\b", "∞"),
    (r"\\sum\b", "∑"),
    (r"\\prod\b", "∏"),
    (r"\\int\b", "∫"),
    (r"\\sqrt\{([^}]+)\}", r"√(\1)"),
    (r"\\frac\{([^}]+)\}\{([^}]+)\}", r"(\1)/(\2)"),
    (r"\\rightarrow\b|\\to\b", "→"),
    (r"\\leftarrow\b", "←"),
    (r"\\Rightarrow\b", "⇒"),
    (r"\\iff\b|\\Leftrightarrow\b", "⇔"),
    (r"\\in\b", "∈"),
    (r"\\notin\b", "∉"),
    (r"\\subset\b", "⊂"),
    (r"\\subseteq\b", "⊆"),
    (r"\\cup\b", "∪"),
    (r"\\cap\b", "∩"),
    (r"\\forall\b", "∀"),
    (r"\\exists\b", "∃"),
    (r"\^2\b", "²"),
    (r"\^3\b", "³"),
]


def _format_math_and_markdown_plain(text: str | None) -> str:
    """Convert inline LaTeX math and Markdown emphasis into clean readable Unicode text."""
    if not text:
        return ""
    out = str(text).replace("\r\n", "\n").replace("\r", "\n")
    # Strip $$ / $ delimiters while converting common math symbols
    out = re.sub(r"\$\$(.*?)\$\$", r"\1", out, flags=re.DOTALL)
    out = re.sub(r"\$([^$\n]+)\$", r"\1", out)
    out = re.sub(r"\\\((.*?)\\\)", r"\1", out)
    out = re.sub(r"\\\[(.*?)\\\]", r"\1", out, flags=re.DOTALL)
    for pattern, repl in _LATEX_REPLACEMENTS:
        out = re.sub(pattern, repl, out)
    # Strip markdown bold/code wrappers cleanly
    out = re.sub(r"\*\*([^*]+)\*\*", r"\1", out)
    out = re.sub(r"`([^`]+)`", r"\1", out)
    return out.strip()


def _extract_markdown_tables(text: str) -> list[tuple[str, Any]]:
    """Split text into ('text', str) and ('table', list[list[str]]) blocks."""
    lines = (text or "").splitlines()
    blocks: list[tuple[str, Any]] = []
    text_buf: list[str] = []
    table_buf: list[list[str]] = []

    def _flush_text() -> None:
        if text_buf:
            joined = "\n".join(text_buf).strip()
            if joined:
                blocks.append(("text", joined))
            text_buf.clear()

    def _flush_table() -> None:
        if table_buf:
            blocks.append(("table", list(table_buf)))
            table_buf.clear()

    for ln in lines:
        stripped = ln.strip()
        if stripped.startswith("|") and stripped.endswith("|") and stripped.count("|") >= 2:
            cells = [c.strip() for c in stripped.strip("|").split("|")]
            # Skip separator rows like |---|---|
            if all(re.fullmatch(r":?-{2,}:?", c.replace(" ", "")) for c in cells if c):
                continue
            _flush_text()
            table_buf.append([_format_math_and_markdown_plain(c) for c in cells])
        else:
            _flush_table()
            text_buf.append(ln)

    _flush_table()
    _flush_text()
    return blocks


def _safe_filename(raw: str, ext: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_\-]+", "_", raw.strip())[:60].strip("_") or "edusense_export"
    return f"{slug}.{ext}"


def _confidence_label_vi(level: str | None, score: float | None) -> str:
    if level == "high":
        base = "Cao"
    elif level == "medium":
        base = "Trung bình"
    elif level == "low":
        base = "Thấp"
    else:
        return ""
    if score is not None:
        return f"{base} ({score:.0%})"
    return base


class ExportService:
    """Builds Vietnamese-capable PDF and DOCX files for question banks and graded attempts."""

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
        course_id: uuid.UUID | None,
        user_id: uuid.UUID,
    ) -> dict[str, str]:
        if course_id is None or self.clo_repo is None:
            return {}
        clos = await self.clo_repo.list_by_course(course_id=course_id, user_id=user_id)
        return {str(c.id): c.code for c in clos}

    @staticmethod
    def _clo_badges(clo_ids: list[str] | None, clo_map: dict[str, str]) -> str:
        if not clo_ids:
            return ""
        codes: list[str] = []
        for raw in clo_ids:
            code = clo_map.get(str(raw), str(raw) if str(raw).upper().startswith("CLO") else "")
            if code:
                codes.append(f"[{code}]")
        return " ".join(dict.fromkeys(codes))

    async def export_question_bank(
        self,
        *,
        user_id: uuid.UUID,
        bank_id: uuid.UUID,
        fmt: ExportFormat = "docx",
        mode: ExportMode = "questions_only",
    ) -> ExportedFile:
        """Export a student-owned question bank as DOCX (or internal PDF) in questions_only or with_answers mode.

        Exporting with_answers is strictly locked until the student has completed at least one
        graded attempt for this question bank.
        """
        bank = await self.question_repo.get_bank(user_id=user_id, bank_id=bank_id)
        if bank is None:
            raise ExportNotFoundError("Không tìm thấy bộ câu hỏi hoặc bạn không có quyền truy cập.")

        if mode == "with_answers":
            has_graded = False
            if hasattr(self.practice_repo, "has_graded_attempt"):
                has_graded = bool(
                    await self.practice_repo.has_graded_attempt(
                        user_id=user_id,
                        bank_id=bank_id,
                    )
                )
            elif hasattr(self.practice_repo, "list_attempts"):
                listed = await self.practice_repo.list_attempts(
                    user_id=user_id,
                    bank_id=bank_id,
                    skip=0,
                    limit=100,
                )
                candidates = listed[0] if isinstance(listed, tuple) else []
                has_graded = any(
                    getattr(a, "status", None) == "graded"
                    or getattr(a, "graded_at", None) is not None
                    for a in candidates
                )
            if not has_graded:
                raise ExportAnswersLockedError(
                    "Bạn cần hoàn thành bài tập và nhận kết quả chấm điểm từ AI trước khi xuất file có đáp án."
                )

        raw_eff = getattr(bank, "effective_questions", None)
        questions = list(raw_eff) if isinstance(raw_eff, list) and raw_eff else list(bank.questions or [])
        clo_map = await self._resolve_clo_code_map(bank.course_id, user_id)

        title = bank.name or "Bộ câu hỏi ôn tập"
        subtitle = (
            "Chế độ: Đề bài kèm đáp án & giải thích chi tiết"
            if mode == "with_answers"
            else "Chế độ: Chỉ đề bài (dùng để tự luyện / in ấn)"
        )
        meta_rows = [
            ["Tên bộ đề", title],
            ["Số câu hỏi", str(len(questions))],
            ["Định dạng xuất", subtitle],
        ]

        sections: list[dict[str, Any]] = []
        for idx, q in enumerate(questions, start=1):
            clo_str = self._clo_badges(getattr(q, "clo_ids", None), clo_map)
            q_type_vi = {
                "multiple_choice": "Trắc nghiệm",
                "short_answer": "Trả lời ngắn",
                "essay": "Tự luận",
            }.get(str(q.question_type or "").lower(), str(q.question_type or ""))

            item: dict[str, Any] = {
                "heading": f"Câu {idx} ({q_type_vi})" + (f" {clo_str}" if clo_str else ""),
                "body": _format_math_and_markdown_plain(q.content),
                "options": [
                    _format_math_and_markdown_plain(str(opt))
                    for opt in (q.options if isinstance(q.options, list) else [])
                ],
                "is_open": str(q.question_type or "").lower() in ("short_answer", "essay"),
            }
            if mode == "with_answers":
                item["answer"] = _format_math_and_markdown_plain(q.correct_answer)
                syns = getattr(q, "accepted_synonyms", None) or []
                if syns:
                    item["synonyms"] = ", ".join(str(s) for s in syns)
                item["explanation"] = _format_math_and_markdown_plain(q.explanation)
            sections.append(item)

        suffix = "co_dap_an" if mode == "with_answers" else "de_bai"
        if fmt == "docx":
            data = self._render_docx(title=title, meta_rows=meta_rows, sections=sections)
            return ExportedFile(
                content=data,
                media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                filename=_safe_filename(f"{title}_{suffix}", "docx"),
            )

        data = self._render_pdf(title=title, meta_rows=meta_rows, sections=sections)
        return ExportedFile(
            content=data,
            media_type="application/pdf",
            filename=_safe_filename(f"{title}_{suffix}", "pdf"),
        )

    async def export_practice_attempt(
        self,
        *,
        user_id: uuid.UUID,
        attempt_id: uuid.UUID,
        fmt: ExportFormat = "docx",
    ) -> ExportedFile:
        """Export a student's graded practice attempt review (answers, scores, feedback, rubric)."""
        attempt = await self.practice_repo.get_attempt(user_id=user_id, attempt_id=attempt_id)
        if attempt is None:
            raise ExportNotFoundError("Không tìm thấy bài làm hoặc bạn không có quyền truy cập.")

        if attempt.status != "graded" and getattr(attempt, "graded_at", None) is None:
            raise ExportAnswersLockedError(
                "Bài làm chưa được chấm điểm xong nên chưa thể xuất bản xem lại có đáp án."
            )

        bank = attempt.bank
        course_id = bank.course_id if bank else None
        clo_map = await self._resolve_clo_code_map(course_id, user_id)
        bank_name = (bank.name if bank and bank.name else "Bài làm luyện tập")
        title = f"Bản xem lại bài làm — {bank_name}"

        tot = float(attempt.total_score or 0.0)
        mx = float(attempt.max_score or 10.0)
        pct = round((tot / mx) * 100.0, 1) if mx > 0 else 0.0
        meta_rows = [
            ["Bộ đề", bank_name],
            ["Điểm đạt được", f"{tot:.2f} / {mx:.2f} ({pct:.1f}%)"],
            ["Trạng thái", str(attempt.status)],
        ]

        sections: list[dict[str, Any]] = []
        for idx, res in enumerate(attempt.results or [], start=1):
            q = res.question
            clo_str = self._clo_badges(getattr(q, "clo_ids", None) if q else None, clo_map)
            q_score = float(res.score or 0.0)
            q_max = float(res.max_score or 0.0)
            conf_str = _confidence_label_vi(
                getattr(res, "confidence_level", None),
                getattr(res, "confidence_score", None),
            )
            heading = f"Câu {idx} — Điểm: {q_score:.2f}/{q_max:.2f}"
            if clo_str:
                heading += f" {clo_str}"
            if conf_str:
                heading += f" | Độ tin cậy: {conf_str}"

            rubric_rows: list[list[str]] = []
            if isinstance(res.rubric_breakdown, list) and res.rubric_breakdown:
                rubric_rows.append(["Tiêu chí", "Điểm", "Nhận xét"])
                for item in res.rubric_breakdown:
                    if isinstance(item, dict):
                        rubric_rows.append(
                            [
                                _format_math_and_markdown_plain(str(item.get("criterion_name", ""))),
                                f"{float(item.get('awarded_points') or 0.0):.2f}/{float(item.get('max_points') or 0.0):.2f}",
                                _format_math_and_markdown_plain(str(item.get("comment", ""))),
                            ]
                        )

            ref_answer = res.reference_answer or (getattr(q, "correct_answer", None) if q else None)
            sections.append(
                {
                    "heading": heading,
                    "body": _format_math_and_markdown_plain(q.content if q else ""),
                    "options": [
                        _format_math_and_markdown_plain(str(opt))
                        for opt in (q.options if q and isinstance(q.options, list) else [])
                    ],
                    "student_answer": _format_math_and_markdown_plain(
                        res.answer_text or "(Chưa trả lời)"
                    ),
                    "answer": _format_math_and_markdown_plain(ref_answer),
                    "feedback": _format_math_and_markdown_plain(res.feedback),
                    "explanation": _format_math_and_markdown_plain(res.rationale),
                    "rubric_table": rubric_rows,
                }
            )

        if fmt == "docx":
            data = self._render_docx(title=title, meta_rows=meta_rows, sections=sections)
            return ExportedFile(
                content=data,
                media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                filename=_safe_filename(f"review_{bank_name}", "docx"),
            )

        data = self._render_pdf(title=title, meta_rows=meta_rows, sections=sections)
        return ExportedFile(
            content=data,
            media_type="application/pdf",
            filename=_safe_filename(f"review_{bank_name}", "pdf"),
        )

    def _render_pdf(
        self,
        *,
        title: str,
        meta_rows: list[list[str]],
        sections: list[dict[str, Any]],
    ) -> bytes:
        font_reg, font_bold = _ensure_unicode_pdf_fonts()
        buf = io.BytesIO()
        doc = SimpleDocTemplate(
            buf,
            pagesize=A4,
            leftMargin=1.8 * cm,
            rightMargin=1.8 * cm,
            topMargin=1.8 * cm,
            bottomMargin=1.8 * cm,
            title=title,
        )
        base_styles = getSampleStyleSheet()
        style_title = ParagraphStyle(
            "EduTitle",
            parent=base_styles["Heading1"],
            fontName=font_bold,
            fontSize=15,
            leading=20,
            textColor=colors.HexColor("#1E293B"),
            spaceAfter=10,
        )
        style_q_head = ParagraphStyle(
            "EduQHead",
            parent=base_styles["Heading3"],
            fontName=font_bold,
            fontSize=11,
            leading=15,
            textColor=colors.HexColor("#1D4ED8"),
            spaceBefore=10,
            spaceAfter=4,
        )
        style_body = ParagraphStyle(
            "EduBody",
            parent=base_styles["Normal"],
            fontName=font_reg,
            fontSize=10,
            leading=14.5,
            textColor=colors.HexColor("#0F172A"),
            spaceAfter=4,
        )
        style_label = ParagraphStyle(
            "EduLabel",
            parent=style_body,
            fontName=font_bold,
            textColor=colors.HexColor("#0F766E"),
        )
        style_cell = ParagraphStyle(
            "EduCell",
            parent=style_body,
            fontSize=9,
            leading=12,
            spaceAfter=0,
        )

        story: list[Any] = [
            Paragraph(xml_escape(title), style_title),
        ]

        # Metadata summary table
        if meta_rows:
            tbl_data = [
                [
                    Paragraph(f"<b>{xml_escape(r[0])}</b>", style_cell),
                    Paragraph(xml_escape(r[1]), style_cell),
                ]
                for r in meta_rows
            ]
            meta_tbl = Table(tbl_data, colWidths=[4.2 * cm, 13.0 * cm])
            meta_tbl.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F1F5F9")),
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("PADDING", (0, 0), (-1, -1), 5),
                    ]
                )
            )
            story.append(meta_tbl)
            story.append(Spacer(1, 10))

        def _append_rich_text(raw_text: str) -> None:
            for kind, val in _extract_markdown_tables(raw_text):
                if kind == "table" and val:
                    rl_rows = [
                        [Paragraph(xml_escape(cell), style_cell) for cell in row]
                        for row in val
                    ]
                    t = Table(rl_rows, repeatRows=1)
                    t.setStyle(
                        TableStyle(
                            [
                                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E2E8F0")),
                                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#94A3B8")),
                                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                ("PADDING", (0, 0), (-1, -1), 4),
                            ]
                        )
                    )
                    story.append(t)
                    story.append(Spacer(1, 4))
                else:
                    html_text = xml_escape(str(val)).replace("\n", "<br/>")
                    story.append(Paragraph(html_text, style_body))

        for sec in sections:
            story.append(Paragraph(xml_escape(sec["heading"]), style_q_head))
            if sec.get("body"):
                _append_rich_text(sec["body"])
            for opt in sec.get("options") or []:
                story.append(Paragraph(f"• {xml_escape(opt)}", style_body))
            if sec.get("is_open") and "answer" not in sec and "student_answer" not in sec:
                story.append(
                    Paragraph(
                        "Trả lời: ____________________________________________________________",
                        style_body,
                    )
                )
            if sec.get("student_answer") is not None:
                story.append(Paragraph("<b>Bài làm của bạn:</b>", style_label))
                _append_rich_text(sec["student_answer"])
            if sec.get("answer"):
                story.append(Paragraph("<b>Đáp án chuẩn:</b>", style_label))
                _append_rich_text(sec["answer"])
            if sec.get("synonyms"):
                story.append(
                    Paragraph(
                        f"<b>Từ đồng nghĩa chấp nhận:</b> {xml_escape(sec['synonyms'])}",
                        style_body,
                    )
                )
            if sec.get("feedback"):
                story.append(Paragraph("<b>Nhận xét chấm bài:</b>", style_label))
                _append_rich_text(sec["feedback"])
            if sec.get("rubric_table"):
                rl_rows = [
                    [Paragraph(xml_escape(c), style_cell) for c in row]
                    for row in sec["rubric_table"]
                ]
                rt = Table(rl_rows, colWidths=[4.2 * cm, 2.2 * cm, 10.8 * cm], repeatRows=1)
                rt.setStyle(
                    TableStyle(
                        [
                            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E2E8F0")),
                            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#94A3B8")),
                            ("VALIGN", (0, 0), (-1, -1), "TOP"),
                            ("PADDING", (0, 0), (-1, -1), 4),
                        ]
                    )
                )
                story.append(rt)
                story.append(Spacer(1, 4))
            if sec.get("explanation"):
                story.append(Paragraph("<b>Giải thích / Căn cứ:</b>", style_label))
                _append_rich_text(sec["explanation"])
            story.append(Spacer(1, 6))

        doc.build(story)
        return buf.getvalue()

    def _render_docx(
        self,
        *,
        title: str,
        meta_rows: list[list[str]],
        sections: list[dict[str, Any]],
    ) -> bytes:
        doc = DocxDocument()
        normal_style = doc.styles["Normal"]
        normal_style.font.name = "DejaVu Sans"
        normal_style.font.size = Pt(10.5)

        h = doc.add_heading(title, level=1)
        for run in h.runs:
            run.font.name = "DejaVu Sans"
            run.font.color.rgb = RGBColor(0x1E, 0x29, 0x3B)

        if meta_rows:
            tbl = doc.add_table(rows=len(meta_rows), cols=2)
            tbl.style = "Table Grid"
            for r_idx, row in enumerate(meta_rows):
                tbl.cell(r_idx, 0).text = row[0]
                tbl.cell(r_idx, 1).text = row[1]
            doc.add_paragraph("")

        def _append_docx_rich(raw_text: str) -> None:
            for kind, val in _extract_markdown_tables(raw_text):
                if kind == "table" and val:
                    n_cols = max(len(r) for r in val)
                    t = doc.add_table(rows=len(val), cols=n_cols)
                    t.style = "Table Grid"
                    for r_i, row in enumerate(val):
                        for c_i in range(n_cols):
                            t.cell(r_i, c_i).text = row[c_i] if c_i < len(row) else ""
                else:
                    doc.add_paragraph(str(val))

        for sec in sections:
            sh = doc.add_heading(sec["heading"], level=2)
            for run in sh.runs:
                run.font.name = "DejaVu Sans"
                run.font.color.rgb = RGBColor(0x1D, 0x4E, 0xD8)

            if sec.get("body"):
                _append_docx_rich(sec["body"])
            for opt in sec.get("options") or []:
                p = doc.add_paragraph(f"• {opt}")
                p.paragraph_format.left_indent = Inches(0.25)
            if sec.get("is_open") and "answer" not in sec and "student_answer" not in sec:
                doc.add_paragraph("Trả lời: ______________________________________________________")
            if sec.get("student_answer") is not None:
                p = doc.add_paragraph()
                r = p.add_run("Bài làm của bạn: ")
                r.bold = True
                p.add_run(sec["student_answer"])
            if sec.get("answer"):
                p = doc.add_paragraph()
                r = p.add_run("Đáp án chuẩn: ")
                r.bold = True
                p.add_run(sec["answer"])
            if sec.get("synonyms"):
                p = doc.add_paragraph()
                r = p.add_run("Từ đồng nghĩa chấp nhận: ")
                r.bold = True
                p.add_run(sec["synonyms"])
            if sec.get("feedback"):
                p = doc.add_paragraph()
                r = p.add_run("Nhận xét chấm bài: ")
                r.bold = True
                p.add_run(sec["feedback"])
            if sec.get("rubric_table"):
                rows = sec["rubric_table"]
                t = doc.add_table(rows=len(rows), cols=3)
                t.style = "Table Grid"
                for r_i, row in enumerate(rows):
                    for c_i in range(min(3, len(row))):
                        t.cell(r_i, c_i).text = row[c_i]
            if sec.get("explanation"):
                p = doc.add_paragraph()
                r = p.add_run("Giải thích / Căn cứ: ")
                r.bold = True
                p.add_run(sec["explanation"])

        buf = io.BytesIO()
        doc.save(buf)
        return buf.getvalue()


async def get_export_service(
    question_repo: Annotated[QuestionRepository, Depends(get_question_repo)],
    practice_repo: Annotated[PracticeRepository, Depends(get_practice_repo)],
    clo_repo: Annotated[CLORepository, Depends(get_clo_repo)],
) -> ExportService:
    return ExportService(
        question_repo=question_repo,
        practice_repo=practice_repo,
        clo_repo=clo_repo,
    )
