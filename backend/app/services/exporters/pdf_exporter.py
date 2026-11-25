"""PDF Exporter using fpdf2 with embedded Unicode fonts, 300-DPI LaTeX mathtext, and GFM/Rubric tables."""

from __future__ import annotations

import io
import re
from pathlib import Path

from fpdf import FPDF
from fpdf.enums import TableBordersLayout
from fpdf.fonts import FontFace

from app.services.exporters.content_parser import (
    CodeBlock,
    InlineSpan,
    ListItemBlock,
    MathDisplayBlock,
    ParagraphBlock,
    TableBlock,
    parse_markdown_blocks,
    strip_markdown_plain,
)
from app.services.exporters.math_renderer import (
    FONTS_DIR,
    latex_to_unicode_text,
    needs_graphical_math,
    render_latex_to_png,
)
from app.services.exporters.models import (
    ExportDocumentPayload,
    ExportQuestionData,
    ExportRubricItem,
)

# Brand & Semantic Print Palette (aligned with docs/DESIGN.md pdf & light tokens)
COLOR_PRIMARY = (91, 52, 230)  # #5B34E6
COLOR_PRIMARY_DARK = (42, 17, 136)  # #2A1188
COLOR_PRIMARY_BG = (237, 232, 253)  # #EDE8FD
COLOR_PRIMARY_TINT = (246, 243, 255)  # #F6F3FF
COLOR_BORDER_PURPLE = (214, 205, 255)  # #D6CDFF
COLOR_TEXT_MAIN = (15, 14, 23)  # #0F0E17
COLOR_TEXT_SUB = (72, 69, 84)  # #484554
COLOR_TEXT_MUTED = (110, 106, 128)  # #6E6A80
COLOR_BORDER_LIGHT = (229, 226, 240)  # #E5E2F0
COLOR_ROW_ALT = (249, 248, 253)  # #F9F8FD
COLOR_SUCCESS_TEXT = (6, 95, 75)  # #065F4B
COLOR_SUCCESS_BG = (232, 246, 242)  # #E8F6F2
COLOR_WARNING_TEXT = (124, 58, 7)  # #7C3A07
COLOR_WARNING_BG = (251, 243, 230)  # #FBF3E6

FONT_BODY = "EduUnicode"
FONT_MONO = "EduMono"


def _format_question_type_vi(q_type: str) -> str:
    low = (q_type or "").lower()
    if low == "multiple_choice":
        return "Trắc nghiệm"
    if low == "short_answer":
        return "Câu hỏi ngắn"
    if low == "essay":
        return "Tự luận"
    return q_type


def _format_difficulty_vi(diff: str | None) -> str:
    low = (diff or "").lower()
    if low == "easy":
        return "Dễ"
    if low == "medium":
        return "Trung bình"
    if low == "hard":
        return "Khó"
    return diff or "Trung bình"


def _format_taxonomy_vi(tax: str | None) -> str | None:
    low = (tax or "").lower()
    mapping = {
        "recognition": "Nhận biết",
        "comprehension": "Thông hiểu",
        "application": "Vận dụng",
        "advanced_application": "Vận dụng cao",
    }
    return mapping.get(low)


def _is_option_match(option_text: str, index: int, target: str | None) -> bool:
    if not target or not target.strip():
        return False
    norm_target = target.strip().lower()
    norm_opt = option_text.strip().lower()
    letter = chr(65 + index).lower()
    if norm_target in {letter, f"{letter}.", f"{letter})"}:
        return True
    if norm_target == norm_opt:
        return True
    stripped_opt = re.sub(r"^[a-d][\.\)\:\-]\s*", "", norm_opt).strip()
    stripped_target = re.sub(r"^[a-d][\.\)\:\-]\s*", "", norm_target).strip()
    return bool(stripped_opt and stripped_opt == stripped_target)


def _format_option_label(option_text: str, index: int) -> str:
    letter = chr(65 + index)
    if re.match(r"^[A-Da-d][\.\)\:\-]\s+", option_text.strip()):
        return option_text.strip()
    return f"{letter}. {option_text.strip()}"


def _clean_cell_with_math(cell: str) -> str:
    """Convert inline $...$ inside table cells into clean Unicode math text."""
    text = strip_markdown_plain(cell)
    return re.sub(r"\$([^\$\n]+)\$", lambda m: latex_to_unicode_text(m.group(1)), text)


class _EduSensePDF(FPDF):
    """Custom FPDF subclass with EduSense academic header/footer and bundled Unicode fonts."""

    def __init__(self, footer_note: str) -> None:
        super().__init__(orientation="P", unit="mm", format="A4")
        self.footer_note = footer_note
        self._register_unicode_fonts()
        self.set_margins(left=15, top=15, right=15)
        self.set_auto_page_break(auto=True, margin=16)
        self.alias_nb_pages()

    def _register_unicode_fonts(self) -> None:
        regular = FONTS_DIR / "DejaVuSans.ttf"
        bold = FONTS_DIR / "DejaVuSans-Bold.ttf"
        italic = FONTS_DIR / "DejaVuSans-Oblique.ttf"
        bold_italic = FONTS_DIR / "DejaVuSans-BoldOblique.ttf"
        mono = FONTS_DIR / "DejaVuSansMono.ttf"

        # System Linux Docker fallback if assets dir was moved
        if not regular.exists():
            sys_dir = Path("/usr/share/fonts/truetype/dejavu")
            regular = sys_dir / "DejaVuSans.ttf"
            bold = sys_dir / "DejaVuSans-Bold.ttf"
            italic = sys_dir / "DejaVuSans.ttf"
            bold_italic = sys_dir / "DejaVuSans-Bold.ttf"
            mono = sys_dir / "DejaVuSansMono.ttf"

        self.add_font(FONT_BODY, style="", fname=str(regular))
        self.add_font(FONT_BODY, style="B", fname=str(bold if bold.exists() else regular))
        self.add_font(FONT_BODY, style="I", fname=str(italic if italic.exists() else regular))
        self.add_font(
            FONT_BODY,
            style="BI",
            fname=str(bold_italic if bold_italic.exists() else (bold if bold.exists() else regular)),
        )
        self.add_font(FONT_MONO, style="", fname=str(mono if mono.exists() else regular))
        self.add_font(FONT_MONO, style="B", fname=str(mono if mono.exists() else regular))

    def footer(self) -> None:
        self.set_y(-12)
        self.set_draw_color(*COLOR_BORDER_LIGHT)
        self.set_line_width(0.25)
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.ln(1.5)
        self.set_font(FONT_BODY, style="", size=8)
        self.set_text_color(*COLOR_TEXT_MUTED)
        usable_w = self.w - self.l_margin - self.r_margin
        self.cell(usable_w * 0.72, 5, self.footer_note, align="L")
        self.cell(usable_w * 0.28, 5, f"Trang {self.page_no()} / {{nb}}", align="R")


class PdfExporter:
    """Renders ExportDocumentPayload into A4 PDF bytes with Vietnamese Unicode, Math, and Tables."""

    def render(self, payload: ExportDocumentPayload) -> bytes:
        footer_label = (
            "EduSense Academic AI • Bản xem lại bài đã làm"
            if payload.export_kind == "attempt_review"
            else (
                "EduSense Academic AI • Đề kèm Đáp án & [CLO]"
                if payload.mode == "with_answers"
                else "EduSense Academic AI • Phiếu đề bài tự làm"
            )
        )
        pdf = _EduSensePDF(footer_note=footer_label)
        pdf.add_page()

        self._render_document_banner(pdf, payload)
        if payload.export_kind == "question_bank" and payload.mode == "questions_only":
            self._render_student_info_box(pdf)
        elif payload.export_kind == "attempt_review":
            self._render_attempt_summary_box(pdf, payload)

        for q in payload.questions:
            self._render_question(pdf, payload, q)

        raw_out = pdf.output()
        return bytes(raw_out)

    def _usable_width(self, pdf: FPDF) -> float:
        return pdf.w - pdf.l_margin - pdf.r_margin

    def _render_document_banner(self, pdf: FPDF, payload: ExportDocumentPayload) -> None:
        w = self._usable_width(pdf)
        mode_text = (
            "ĐÃ CHẤM ĐIỂM AI"
            if payload.export_kind == "attempt_review"
            else ("KÈM ĐÁP ÁN & [CLO]" if payload.mode == "with_answers" else "CHỈ ĐỀ BÀI (IN TỰ LÀM)")
        )

        pdf.set_font(FONT_BODY, style="B", size=8.5)
        pdf.set_text_color(*COLOR_PRIMARY)
        pdf.cell(
            w * 0.68,
            5,
            f"EDUSENSE ACADEMIC AI  •  {payload.category_badge.upper()}",
            align="L",
        )

        # Mode pill on top right
        pdf.set_fill_color(*COLOR_PRIMARY_BG)
        pdf.set_draw_color(*COLOR_BORDER_PURPLE)
        pdf.set_text_color(*COLOR_PRIMARY_DARK)
        pdf.set_font(FONT_BODY, style="B", size=8)
        pdf.cell(w * 0.32, 6, mode_text, border=1, align="C", fill=True, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(1.5)

        # Main Title
        pdf.set_font(FONT_BODY, style="B", size=14)
        pdf.set_text_color(*COLOR_TEXT_MAIN)
        pdf.multi_cell(w, 6.8, payload.title)
        pdf.ln(1)

        # Metadata subtitle line
        meta_parts: list[str] = []
        if payload.course_code and payload.course_name:
            meta_parts.append(f"Học phần: {payload.course_code} - {payload.course_name}")
        elif payload.course_name:
            meta_parts.append(f"Học phần: {payload.course_name}")
        if payload.chapter_label:
            meta_parts.append(payload.chapter_label)
        meta_parts.append(f"Số câu hỏi: {len(payload.questions)} câu")
        if payload.suggested_minutes and payload.export_kind == "question_bank":
            meta_parts.append(f"Thời lượng gợi ý: {payload.suggested_minutes} phút")
        if payload.student_name and payload.export_kind == "attempt_review":
            meta_parts.append(f"Sinh viên: {payload.student_name}")
        if payload.submitted_at and payload.export_kind == "attempt_review":
            meta_parts.append(f"Nộp lúc: {payload.submitted_at.strftime('%d/%m/%Y %H:%M')}")
        if payload.all_clo_codes and (
            payload.mode == "with_answers" or payload.export_kind == "attempt_review"
        ):
            clo_str = ", ".join(f"[{c}]" for c in payload.all_clo_codes)
            meta_parts.append(f"Chuẩn đầu ra: {clo_str}")

        pdf.set_font(FONT_BODY, style="", size=9)
        pdf.set_text_color(*COLOR_TEXT_SUB)
        pdf.multi_cell(w, 5, "  •  ".join(meta_parts))

        pdf.ln(2)
        pdf.set_draw_color(*COLOR_PRIMARY)
        pdf.set_line_width(0.5)
        pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
        pdf.set_line_width(0.2)
        pdf.ln(3.5)

    def _render_student_info_box(self, pdf: FPDF) -> None:
        pdf.set_font(FONT_BODY, style="", size=9)
        pdf.set_text_color(*COLOR_TEXT_MAIN)
        pdf.set_draw_color(*COLOR_BORDER_LIGHT)
        cell_style = FontFace(fill_color=COLOR_ROW_ALT)
        with pdf.table(
            width=self._usable_width(pdf),
            col_widths=(55, 45),
            padding=2.2,
            first_row_as_headings=False,
            borders_layout=TableBordersLayout.ALL,
        ) as table:
            r1 = table.row(style=cell_style)
            r1.cell("Họ và tên SV: ...........................................................")
            r1.cell("Mã số SV: .............................................")
            r2 = table.row(style=cell_style)
            r2.cell("Ngày tự luyện: ........ / ........ / 2026")
            r2.cell("Điểm tự chấm: ................ / 10.0 điểm")
        pdf.ln(3.5)

    def _render_attempt_summary_box(self, pdf: FPDF, payload: ExportDocumentPayload) -> None:
        score_10 = (
            round((payload.total_score / payload.max_score) * 10, 2)
            if payload.total_score is not None and payload.max_score > 0
            else 0.0
        )
        pct_text = f" ({payload.percentage:.0f}%)" if payload.percentage is not None else ""
        clo_summary = (
            ", ".join(f"[{c}]" for c in payload.all_clo_codes)
            if payload.all_clo_codes
            else "Đối chiếu theo tài liệu môn học"
        )
        status_vi = payload.status_label or "Đã chấm điểm"

        pdf.set_draw_color(*COLOR_BORDER_PURPLE)
        pdf.set_font(FONT_BODY, style="B", size=9)
        head_face = FontFace(color=COLOR_PRIMARY_DARK, fill_color=COLOR_PRIMARY_BG, emphasis="B")
        body_face = FontFace(color=COLOR_TEXT_MAIN, fill_color=COLOR_ROW_ALT, emphasis="B")
        with pdf.table(
            width=self._usable_width(pdf),
            col_widths=(34, 33, 33),
            padding=2.2,
            headings_style=head_face,
            borders_layout=TableBordersLayout.ALL,
        ) as table:
            hr = table.row()
            hr.cell("TỔNG ĐIỂM THANG 10")
            hr.cell("TRẠNG THÁI BÀI LÀM")
            hr.cell("CHUẨN ĐẦU RA ĐÁNH GIÁ")
            dr = table.row(style=body_face)
            dr.cell(f"{score_10:.1f} / 10.0 điểm{pct_text}")
            dr.cell(status_vi)
            dr.cell(clo_summary)
        pdf.ln(3.5)

    def _render_question(
        self,
        pdf: FPDF,
        payload: ExportDocumentPayload,
        q: ExportQuestionData,
    ) -> None:
        if pdf.get_y() > pdf.h - 48:
            pdf.add_page()

        w = self._usable_width(pdf)
        show_clos = payload.mode == "with_answers" or payload.export_kind == "attempt_review"

        # Question Header
        header_tokens = [f"Câu {q.index:02d}"]
        if show_clos and q.clo_codes:
            header_tokens.extend(f"[{code}]" for code in q.clo_codes)

        meta_badges = [_format_question_type_vi(q.question_type), _format_difficulty_vi(q.difficulty)]
        tax_vi = _format_taxonomy_vi(q.taxonomy_level)
        if show_clos and tax_vi:
            meta_badges.append(tax_vi)
        if payload.export_kind == "attempt_review" and q.awarded_score is not None:
            mx = q.max_score if q.max_score is not None else 1.0
            meta_badges.append(f"Điểm: {q.awarded_score:g} / {mx:g}")

        pdf.set_font(FONT_BODY, style="B", size=10)
        pdf.set_text_color(*COLOR_PRIMARY)
        left_title = "  ".join(header_tokens)
        right_meta = "  •  ".join(meta_badges)
        pdf.multi_cell(w, 5.5, f"{left_title}   ({right_meta})")
        pdf.set_x(pdf.l_margin)

        # Question Content AST (Markdown + Math + Tables + Code)
        self._render_markdown_content(pdf, q.content, base_size=9.8)

        # Multiple-choice options
        if q.question_type == "multiple_choice" and q.options:
            self._render_mcq_options(pdf, payload, q)

        # Mode-specific sections
        if payload.export_kind == "question_bank":
            if payload.mode == "questions_only":
                if q.question_type in ("short_answer", "essay"):
                    line_cnt = 2 if q.question_type == "short_answer" else 5
                    self._render_answer_blank_lines(pdf, line_cnt)
            else:
                self._render_answer_key_box(pdf, q)
        elif payload.export_kind == "attempt_review":
            self._render_attempt_question_review(pdf, q)

        pdf.ln(3)

    def _render_markdown_content(
        self,
        pdf: FPDF,
        raw_text: str | None,
        *,
        base_size: float = 9.5,
        text_color: tuple[int, int, int] = COLOR_TEXT_MAIN,
    ) -> None:
        blocks = parse_markdown_blocks(raw_text)
        w = self._usable_width(pdf)

        for block in blocks:
            if isinstance(block, ParagraphBlock):
                self._render_spans_block(pdf, block.spans, base_size=base_size, text_color=text_color)
            elif isinstance(block, ListItemBlock):
                prefixed = [InlineSpan(kind="text", text=f"  {block.marker} ", bold=True), *block.spans]
                self._render_spans_block(pdf, prefixed, base_size=base_size, text_color=text_color)
            elif isinstance(block, MathDisplayBlock):
                self._render_display_math(pdf, block.latex)
            elif isinstance(block, TableBlock):
                self._render_gfm_table(pdf, block)
            elif isinstance(block, CodeBlock):
                pdf.set_fill_color(*COLOR_ROW_ALT)
                pdf.set_draw_color(*COLOR_BORDER_LIGHT)
                pdf.set_font(FONT_MONO, style="", size=8.5)
                pdf.set_text_color(*COLOR_TEXT_MAIN)
                pdf.multi_cell(w, 4.8, block.code, border=1, fill=True)
                pdf.ln(1.5)

    def _render_spans_block(
        self,
        pdf: FPDF,
        spans: list[InlineSpan],
        *,
        base_size: float = 9.5,
        text_color: tuple[int, int, int] = COLOR_TEXT_MAIN,
    ) -> None:
        if not spans:
            return
        w = self._usable_width(pdf)

        # Extract any complex graphical formulas to render cleanly alongside readable text
        graphical_formulas: list[str] = []
        composed_parts: list[str] = []
        for sp in spans:
            if sp.kind == "math":
                uni = latex_to_unicode_text(sp.text)
                composed_parts.append(uni)
                if needs_graphical_math(sp.text):
                    graphical_formulas.append(sp.text)
            else:
                composed_parts.append(sp.text)

        # If single bold-only or simple mixed line, render via write() to preserve bold/italic runs
        pdf.set_x(pdf.l_margin)
        pdf.set_text_color(*text_color)
        for sp in spans:
            if sp.kind == "math":
                pdf.set_font(FONT_BODY, style="I", size=base_size)
                pdf.set_text_color(*COLOR_PRIMARY_DARK)
                pdf.write(5.2, latex_to_unicode_text(sp.text))
                pdf.set_text_color(*text_color)
            elif sp.code:
                pdf.set_font(FONT_MONO, style="", size=base_size - 0.5)
                pdf.write(5.2, sp.text)
            else:
                style = ("B" if sp.bold else "") + ("I" if sp.italic else "")
                pdf.set_font(FONT_BODY, style=style, size=base_size)
                pdf.write(5.2, sp.text)
        pdf.ln(5.6)

        for formula in graphical_formulas:
            rendered = render_latex_to_png(formula, dpi=300, fontsize=10.5)
            if rendered is not None:
                png_bytes, img_w, img_h = rendered
                draw_w = min(img_w, w - 8)
                draw_h = img_h * (draw_w / img_w) if img_w > 0 else img_h
                if pdf.get_y() + draw_h + 4 > pdf.h - 18:
                    pdf.add_page()
                pdf.image(io.BytesIO(png_bytes), x=pdf.l_margin + 4, w=draw_w)
                pdf.ln(1.5)

    def _render_display_math(self, pdf: FPDF, latex: str) -> None:
        w = self._usable_width(pdf)
        rendered = render_latex_to_png(latex, dpi=300, fontsize=11.5)
        if rendered is not None:
            png_bytes, img_w, img_h = rendered
            draw_w = min(img_w, w - 12)
            draw_h = img_h * (draw_w / img_w) if img_w > 0 else img_h
            if pdf.get_y() + draw_h + 6 > pdf.h - 18:
                pdf.add_page()
            x_pos = pdf.l_margin + max(0.0, (w - draw_w) / 2.0)
            pdf.ln(1)
            pdf.image(io.BytesIO(png_bytes), x=x_pos, w=draw_w)
            pdf.ln(2)
        else:
            pdf.set_fill_color(*COLOR_ROW_ALT)
            pdf.set_draw_color(*COLOR_BORDER_PURPLE)
            pdf.set_font(FONT_BODY, style="I", size=10)
            pdf.set_text_color(*COLOR_PRIMARY_DARK)
            pdf.multi_cell(w, 6, latex_to_unicode_text(latex), border=1, align="C", fill=True)
            pdf.ln(1.5)

    def _render_gfm_table(self, pdf: FPDF, tbl_block: TableBlock) -> None:
        if not tbl_block.headers:
            return
        pdf.ln(1)
        pdf.set_draw_color(*COLOR_BORDER_PURPLE)
        pdf.set_font(FONT_BODY, style="", size=8.8)
        pdf.set_text_color(*COLOR_TEXT_MAIN)

        head_style = FontFace(color=COLOR_PRIMARY_DARK, fill_color=COLOR_PRIMARY_BG, emphasis="B")
        alt_style = FontFace(fill_color=COLOR_ROW_ALT)

        with pdf.table(
            width=self._usable_width(pdf),
            padding=2.0,
            headings_style=head_style,
            borders_layout=TableBordersLayout.ALL,
        ) as table:
            h_row = table.row()
            for h_cell in tbl_block.headers:
                h_row.cell(_clean_cell_with_math(h_cell))
            for r_idx, d_row in enumerate(tbl_block.rows):
                row_obj = table.row(style=alt_style if r_idx % 2 == 1 else None)
                for d_cell in d_row:
                    row_obj.cell(_clean_cell_with_math(d_cell))
        pdf.ln(2)

    def _render_mcq_options(
        self,
        pdf: FPDF,
        payload: ExportDocumentPayload,
        q: ExportQuestionData,
    ) -> None:
        w = self._usable_width(pdf)
        for idx, opt in enumerate(q.options):
            formatted = _format_option_label(str(opt), idx)
            clean_opt = _clean_cell_with_math(formatted)
            is_correct = _is_option_match(str(opt), idx, q.correct_answer)
            is_student = _is_option_match(str(opt), idx, q.student_answer)

            pdf.set_x(pdf.l_margin + 3)
            if payload.export_kind == "question_bank" and payload.mode == "questions_only":
                pdf.set_font(FONT_BODY, style="", size=9.3)
                pdf.set_text_color(*COLOR_TEXT_MAIN)
                pdf.multi_cell(w - 3, 5.2, f"☐  {clean_opt}")
            elif payload.mode == "with_answers" and payload.export_kind == "question_bank":
                if is_correct:
                    pdf.set_fill_color(*COLOR_SUCCESS_BG)
                    pdf.set_draw_color(*COLOR_BORDER_PURPLE)
                    pdf.set_font(FONT_BODY, style="B", size=9.3)
                    pdf.set_text_color(*COLOR_SUCCESS_TEXT)
                    pdf.multi_cell(w - 3, 5.4, f"✓  {clean_opt}  (Đáp án chuẩn)", fill=True)
                else:
                    pdf.set_font(FONT_BODY, style="", size=9.3)
                    pdf.set_text_color(*COLOR_TEXT_SUB)
                    pdf.multi_cell(w - 3, 5.2, f"    {clean_opt}")
            else:
                # Attempt review
                suffix_tags: list[str] = []
                if is_student:
                    suffix_tags.append("Bài chọn của SV")
                if is_correct:
                    suffix_tags.append("Đáp án đúng")
                tag_str = f"  [{' • '.join(suffix_tags)}]" if suffix_tags else ""
                if is_correct:
                    pdf.set_fill_color(*COLOR_SUCCESS_BG)
                    pdf.set_font(FONT_BODY, style="B", size=9.3)
                    pdf.set_text_color(*COLOR_SUCCESS_TEXT)
                    pdf.multi_cell(w - 3, 5.4, f"✓  {clean_opt}{tag_str}", fill=True)
                elif is_student and not is_correct:
                    pdf.set_fill_color(*COLOR_WARNING_BG)
                    pdf.set_font(FONT_BODY, style="B", size=9.3)
                    pdf.set_text_color(*COLOR_WARNING_TEXT)
                    pdf.multi_cell(w - 3, 5.4, f"✗  {clean_opt}{tag_str}", fill=True)
                else:
                    pdf.set_font(FONT_BODY, style="", size=9.3)
                    pdf.set_text_color(*COLOR_TEXT_SUB)
                    pdf.multi_cell(w - 3, 5.2, f"    {clean_opt}")

    def _render_answer_blank_lines(self, pdf: FPDF, count: int) -> None:
        w = self._usable_width(pdf)
        pdf.ln(1)
        pdf.set_font(FONT_BODY, style="I", size=8.5)
        pdf.set_text_color(*COLOR_TEXT_MUTED)
        pdf.cell(w, 4.5, "Phần bài làm tự ghi:", new_x="LMARGIN", new_y="NEXT")
        pdf.set_draw_color(*COLOR_TEXT_MUTED)
        for _ in range(count):
            pdf.ln(5.5)
            y = pdf.get_y()
            pdf.line(pdf.l_margin + 2, y, pdf.w - pdf.r_margin, y)
        pdf.ln(2)

    def _render_answer_key_box(self, pdf: FPDF, q: ExportQuestionData) -> None:
        w = self._usable_width(pdf)
        pdf.ln(1.5)
        lines: list[str] = []
        clo_prefix = f" ({', '.join(f'[{c}]' for c in q.clo_codes)})" if q.clo_codes else ""
        if q.correct_answer:
            lines.append(f"Đáp án chuẩn{clo_prefix}: {_clean_cell_with_math(q.correct_answer)}")
        if q.explanation:
            lines.append(f"Giải thích chi tiết: {_clean_cell_with_math(q.explanation)}")
        if q.document_name or q.page_number is not None:
            cite_parts = []
            if q.document_name:
                cite_parts.append(f"Tài liệu: {q.document_name}")
            if q.page_number is not None:
                cite_parts.append(f"Trang {q.page_number}")
            lines.append("Nguồn tham chiếu: " + " — ".join(cite_parts))

        if not lines:
            return

        pdf.set_fill_color(*COLOR_PRIMARY_TINT)
        pdf.set_draw_color(*COLOR_BORDER_PURPLE)
        pdf.set_font(FONT_BODY, style="", size=8.9)
        pdf.set_text_color(*COLOR_TEXT_MAIN)
        pdf.multi_cell(w, 5.0, "\n".join(lines), border=1, fill=True)

    def _render_attempt_question_review(self, pdf: FPDF, q: ExportQuestionData) -> None:
        w = self._usable_width(pdf)
        pdf.ln(1.5)

        student_ans = (q.student_answer or "").strip() or "(Sinh viên chưa nhập câu trả lời)"
        ans_lines = [f"Bài làm của sinh viên: {_clean_cell_with_math(student_ans)}"]
        if q.submitted_files:
            ans_lines.append(f"Tệp đính kèm đã nộp: {', '.join(q.submitted_files)}")

        pdf.set_fill_color(*COLOR_ROW_ALT)
        pdf.set_draw_color(*COLOR_BORDER_LIGHT)
        pdf.set_font(FONT_BODY, style="", size=8.9)
        pdf.set_text_color(*COLOR_TEXT_MAIN)
        pdf.multi_cell(w, 5.0, "\n".join(ans_lines), border=1, fill=True)

        eval_lines: list[str] = []
        if q.ai_feedback:
            eval_lines.append(f"Nhận xét chấm bài: {_clean_cell_with_math(q.ai_feedback)}")
        ref_ans = q.reference_answer or q.correct_answer
        if ref_ans:
            eval_lines.append(f"Đáp án chuẩn đối chiếu: {_clean_cell_with_math(ref_ans)}")
        rationale_txt = q.ai_rationale or q.explanation
        if rationale_txt:
            eval_lines.append(f"Căn cứ lý thuyết: {_clean_cell_with_math(rationale_txt)}")

        if eval_lines:
            pdf.ln(1)
            pdf.set_fill_color(*COLOR_SUCCESS_BG)
            pdf.set_draw_color(*COLOR_BORDER_PURPLE)
            pdf.set_font(FONT_BODY, style="", size=8.9)
            pdf.set_text_color(*COLOR_SUCCESS_TEXT)
            pdf.multi_cell(w, 5.0, "\n".join(eval_lines), border=1, fill=True)

        if q.rubric_items:
            self._render_rubric_table(pdf, q.rubric_items)

    def _render_rubric_table(self, pdf: FPDF, rubric_items: list[ExportRubricItem]) -> None:
        pdf.ln(1.5)
        pdf.set_draw_color(*COLOR_BORDER_PURPLE)
        pdf.set_font(FONT_BODY, style="", size=8.6)
        pdf.set_text_color(*COLOR_TEXT_MAIN)
        head_style = FontFace(color=COLOR_PRIMARY_DARK, fill_color=COLOR_PRIMARY_BG, emphasis="B")
        alt_style = FontFace(fill_color=COLOR_ROW_ALT)

        with pdf.table(
            width=self._usable_width(pdf),
            col_widths=(32, 16, 52),
            padding=1.8,
            headings_style=head_style,
            borders_layout=TableBordersLayout.ALL,
        ) as table:
            hr = table.row()
            hr.cell("Tiêu chí Rubric")
            hr.cell("Điểm đạt")
            hr.cell("Nhận xét chi tiết")
            for idx, rb in enumerate(rubric_items):
                r = table.row(style=alt_style if idx % 2 == 1 else None)
                r.cell(_clean_cell_with_math(rb.criterion_name))
                r.cell(f"{rb.awarded_points:g} / {rb.max_points:g}")
                r.cell(_clean_cell_with_math(rb.comment))
