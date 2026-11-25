"""DOCX Exporter using python-docx with Unicode fonts, native Word OMML equations, and Plan-aligned layout."""

from __future__ import annotations

import io
import re

import docx
from docx.document import Document as DocxDocument
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Mm, Pt, RGBColor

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
    latex_to_omml_xml,
    latex_to_unicode_text,
    render_latex_to_png,
)
from app.services.exporters.models import (
    ExportDocumentPayload,
    ExportQuestionData,
    ExportRubricItem,
)

UNICODE_FONT_NAME = "DejaVu Sans"
MONO_FONT_NAME = "DejaVu Sans Mono"

RGB_PRIMARY = RGBColor(0x5B, 0x34, 0xE6)
RGB_PRIMARY_DARK = RGBColor(0x2A, 0x11, 0x88)
RGB_TEXT_MAIN = RGBColor(0x0F, 0x0E, 0x17)
RGB_TEXT_SUB = RGBColor(0x48, 0x45, 0x54)
RGB_TEXT_MUTED = RGBColor(0x6E, 0x6A, 0x80)
RGB_SUCCESS = RGBColor(0x06, 0x5F, 0x4B)
RGB_WARNING = RGBColor(0x7C, 0x3A, 0x07)


def _set_run_unicode_font(run, font_name: str = UNICODE_FONT_NAME, fill_hex: str | None = None) -> None:
    run.font.name = font_name
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.get_or_add_rFonts()
    rfonts.set(qn("w:ascii"), font_name)
    rfonts.set(qn("w:hAnsi"), font_name)
    rfonts.set(qn("w:cs"), font_name)
    rfonts.set(qn("w:eastAsia"), font_name)
    if fill_hex:
        rpr.append(parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="{fill_hex}"/>'))


def _set_cell_shading(cell, hex_color: str) -> None:
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="{hex_color}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def _set_cell_margins(
    cell, top_dxa: int = 90, bottom_dxa: int = 90, left_dxa: int = 140, right_dxa: int = 140
) -> None:
    tc_mar = parse_xml(
        f"""
        <w:tcMar {nsdecls("w")}>
            <w:top w:w="{top_dxa}" w:type="dxa"/>
            <w:bottom w:w="{bottom_dxa}" w:type="dxa"/>
            <w:left w:w="{left_dxa}" w:type="dxa"/>
            <w:right w:w="{right_dxa}" w:type="dxa"/>
        </w:tcMar>
        """
    )
    cell._tc.get_or_add_tcPr().append(tc_mar)


def _set_callout_cell_borders(cell, accent_hex: str, border_hex: str = "D6CDFF") -> None:
    """Apply 3pt left accent bar + subtle outer frame matching the Plan review layout."""
    tc_borders = parse_xml(
        f"""
        <w:tcBorders {nsdecls("w")}>
            <w:top w:val="single" w:sz="4" w:space="0" w:color="{border_hex}"/>
            <w:left w:val="single" w:sz="24" w:space="0" w:color="{accent_hex}"/>
            <w:bottom w:val="single" w:sz="4" w:space="0" w:color="{border_hex}"/>
            <w:right w:val="single" w:sz="4" w:space="0" w:color="{border_hex}"/>
        </w:tcBorders>
        """
    )
    cell._tc.get_or_add_tcPr().append(tc_borders)


def _insert_tbl_borders(table, borders_xml: str) -> None:
    """Insert <w:tblBorders> before <w:tblLook> to satisfy strict ECMA-376 CT_TblPr sequence."""
    tbl_pr = table._tbl.tblPr
    existing = tbl_pr.find(qn("w:tblBorders"))
    if existing is not None:
        tbl_pr.remove(existing)
    borders = parse_xml(borders_xml)
    tbl_look = tbl_pr.find(qn("w:tblLook"))
    if tbl_look is not None:
        tbl_look.addprevious(borders)
    else:
        tbl_pr.append(borders)


def _set_table_borders(table, border_hex: str = "D6CDFF", inside_hex: str | None = None) -> None:
    in_color = inside_hex or border_hex
    _insert_tbl_borders(
        table,
        f"""
        <w:tblBorders {nsdecls("w")}>
            <w:top w:val="single" w:sz="6" w:space="0" w:color="{border_hex}"/>
            <w:left w:val="single" w:sz="6" w:space="0" w:color="{border_hex}"/>
            <w:bottom w:val="single" w:sz="6" w:space="0" w:color="{border_hex}"/>
            <w:right w:val="single" w:sz="6" w:space="0" w:color="{border_hex}"/>
            <w:insideH w:val="single" w:sz="4" w:space="0" w:color="{in_color}"/>
            <w:insideV w:val="single" w:sz="4" w:space="0" w:color="{in_color}"/>
        </w:tblBorders>
        """,
    )


def _set_header_banner_borders(table) -> None:
    """Borderless 2-column banner with a crisp 2pt #5B34E6 bottom divider."""
    _insert_tbl_borders(
        table,
        f"""
        <w:tblBorders {nsdecls("w")}>
            <w:top w:val="none" w:sz="0" w:space="0" w:color="auto"/>
            <w:left w:val="none" w:sz="0" w:space="0" w:color="auto"/>
            <w:bottom w:val="single" w:sz="16" w:space="0" w:color="5B34E6"/>
            <w:right w:val="none" w:sz="0" w:space="0" w:color="auto"/>
            <w:insideH w:val="none" w:sz="0" w:space="0" w:color="auto"/>
            <w:insideV w:val="none" w:sz="0" w:space="0" w:color="auto"/>
        </w:tblBorders>
        """,
    )


def _set_borderless_grid(table) -> None:
    _insert_tbl_borders(
        table,
        f"""
        <w:tblBorders {nsdecls("w")}>
            <w:top w:val="none" w:sz="0" w:space="0" w:color="auto"/>
            <w:left w:val="none" w:sz="0" w:space="0" w:color="auto"/>
            <w:bottom w:val="none" w:sz="0" w:space="0" w:color="auto"/>
            <w:right w:val="none" w:sz="0" w:space="0" w:color="auto"/>
            <w:insideH w:val="none" w:sz="0" w:space="0" w:color="auto"/>
            <w:insideV w:val="none" w:sz="0" w:space="0" w:color="auto"/>
        </w:tblBorders>
        """,
    )


def _repeat_header_row(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    tr_pr.append(parse_xml(f'<w:tblHeader {nsdecls("w")}/>'))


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


class DocxExporter:
    """Renders ExportDocumentPayload into Word (.docx) bytes matching the approved Plan layout."""

    def render(self, payload: ExportDocumentPayload) -> bytes:
        doc = docx.Document()
        self._configure_document_styles(doc, payload)
        self._render_banner(doc, payload)

        if payload.export_kind == "question_bank" and payload.mode == "questions_only":
            self._render_student_info_table(doc)
        elif payload.export_kind == "attempt_review":
            self._render_attempt_summary_table(doc, payload)

        for q in payload.questions:
            self._render_question(doc, payload, q)

        out = io.BytesIO()
        doc.save(out)
        return out.getvalue()

    def _configure_document_styles(self, doc: DocxDocument, payload: ExportDocumentPayload) -> None:
        normal = doc.styles["Normal"]
        normal.font.name = UNICODE_FONT_NAME
        normal.font.size = Pt(10)
        normal.font.color.rgb = RGB_TEXT_MAIN
        rpr = normal.element.get_or_add_rPr()
        rfonts = rpr.get_or_add_rFonts()
        rfonts.set(qn("w:ascii"), UNICODE_FONT_NAME)
        rfonts.set(qn("w:hAnsi"), UNICODE_FONT_NAME)
        rfonts.set(qn("w:cs"), UNICODE_FONT_NAME)
        rfonts.set(qn("w:eastAsia"), UNICODE_FONT_NAME)

        footer_note = (
            "Xuất từ hệ thống EduSense Academic AI • Bản xem lại bài đã làm"
            if payload.export_kind == "attempt_review"
            else (
                "Xuất từ hệ thống EduSense Academic AI • Chế độ: with_answers"
                if payload.mode == "with_answers"
                else "Xuất từ hệ thống EduSense Academic AI • Chế độ: questions_only"
            )
        )
        for section in doc.sections:
            section.page_width = Mm(210)
            section.page_height = Mm(297)
            section.top_margin = Inches(0.65)
            section.bottom_margin = Inches(0.65)
            section.left_margin = Inches(0.7)
            section.right_margin = Inches(0.7)

            fp = section.footer.paragraphs[0]
            ppr = fp._p.get_or_add_pPr()
            ppr.append(
                parse_xml(
                    f'<w:pBdr {nsdecls("w")}><w:top w:val="single" w:sz="4" w:space="4" w:color="E5E2F0"/></w:pBdr>'
                )
            )
            ppr.append(parse_xml(f'<w:tabs {nsdecls("w")}><w:tab w:val="right" w:pos="9890"/></w:tabs>'))
            fp.alignment = WD_ALIGN_PARAGRAPH.LEFT
            fr = fp.add_run(f"{footer_note}\tTrang ")
            _set_run_unicode_font(fr)
            fr.font.size = Pt(8.5)
            fr.font.color.rgb = RGB_TEXT_MUTED
            fp._p.append(
                parse_xml(
                    f'<w:fldSimple {nsdecls("w")} w:instr="PAGE"><w:r><w:t>1</w:t></w:r></w:fldSimple>'
                )
            )
            fr_sep = fp.add_run(" / ")
            _set_run_unicode_font(fr_sep)
            fr_sep.font.size = Pt(8.5)
            fr_sep.font.color.rgb = RGB_TEXT_MUTED
            fp._p.append(
                parse_xml(
                    f'<w:fldSimple {nsdecls("w")} w:instr="NUMPAGES"><w:r><w:t>1</w:t></w:r></w:fldSimple>'
                )
            )

    def _render_banner(self, doc: DocxDocument, payload: ExportDocumentPayload) -> None:
        score_10 = (
            round((payload.total_score / payload.max_score) * 10, 1)
            if payload.total_score is not None and payload.max_score > 0
            else 0.0
        )
        if payload.export_kind == "attempt_review":
            pill_text = f"Tổng điểm: {score_10:.1f} / 10"
            pill_fill, pill_border, pill_rgb = "EDE8FD", "5B34E6", RGB_PRIMARY_DARK
        elif payload.mode == "with_answers":
            pill_text = "KÈM ĐÁP ÁN & [CLO]"
            pill_fill, pill_border, pill_rgb = "E8F6F2", "B7E3D8", RGB_SUCCESS
        else:
            pill_text = "CHỈ ĐỀ BÀI (IN TỰ LÀM)"
            pill_fill, pill_border, pill_rgb = "EDE8FD", "D6CDFF", RGB_PRIMARY_DARK

        tbl = doc.add_table(rows=1, cols=2)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        _set_header_banner_borders(tbl)
        left_cell, right_cell = tbl.rows[0].cells[0], tbl.rows[0].cells[1]
        left_cell.width = Inches(5.05)
        right_cell.width = Inches(1.82)
        _set_cell_margins(left_cell, top_dxa=0, bottom_dxa=140, left_dxa=0, right_dxa=120)
        _set_cell_margins(right_cell, top_dxa=20, bottom_dxa=140, left_dxa=80, right_dxa=0)
        right_cell.vertical_alignment = WD_ALIGN_VERTICAL.TOP

        p_brand = left_cell.paragraphs[0]
        p_brand.paragraph_format.space_after = Pt(2)
        rb = p_brand.add_run(f"EDUSENSE ACADEMIC AI  •  {payload.category_badge.upper()}")
        _set_run_unicode_font(rb)
        rb.bold = True
        rb.font.size = Pt(8.5)
        rb.font.color.rgb = RGB_PRIMARY

        p_title = left_cell.add_paragraph()
        p_title.paragraph_format.space_after = Pt(3)
        rt = p_title.add_run(payload.title)
        _set_run_unicode_font(rt)
        rt.bold = True
        rt.font.size = Pt(14.5)
        rt.font.color.rgb = RGB_TEXT_MAIN

        meta_parts: list[str] = []
        if payload.course_code and payload.course_name:
            meta_parts.append(f"Học phần: {payload.course_code} — {payload.course_name}")
        elif payload.course_name:
            meta_parts.append(f"Học phần: {payload.course_name}")
        if payload.chapter_label:
            meta_parts.append(payload.chapter_label)
        meta_parts.append(f"Số câu: {len(payload.questions):02d} câu")
        if payload.suggested_minutes and payload.export_kind == "question_bank":
            meta_parts.append(f"Thời lượng gợi ý: {payload.suggested_minutes} phút")
        if payload.student_name and payload.export_kind == "attempt_review":
            meta_parts.append(f"Sinh viên: {payload.student_name}")
        if payload.submitted_at and payload.export_kind == "attempt_review":
            meta_parts.append(f"Nộp lúc: {payload.submitted_at.strftime('%d/%m/%Y %H:%M')}")
        if payload.all_clo_codes and (
            payload.mode == "with_answers" or payload.export_kind == "attempt_review"
        ):
            meta_parts.append("Chuẩn đầu ra: " + ", ".join(f"[{c}]" for c in payload.all_clo_codes))

        p_meta = left_cell.add_paragraph()
        p_meta.paragraph_format.space_after = Pt(0)
        rm = p_meta.add_run("  •  ".join(meta_parts))
        _set_run_unicode_font(rm)
        rm.font.size = Pt(9)
        rm.font.color.rgb = RGB_TEXT_SUB

        # Right Mode Pill Box (insert pBdr & shd BEFORE spacing/jc per CT_PPr sequence)
        p_pill = right_cell.paragraphs[0]
        ppr = p_pill._p.get_or_add_pPr()
        ppr.append(
            parse_xml(
                f"""
                <w:pBdr {nsdecls("w")}>
                    <w:top w:val="single" w:sz="6" w:space="4" w:color="{pill_border}"/>
                    <w:left w:val="single" w:sz="6" w:space="6" w:color="{pill_border}"/>
                    <w:bottom w:val="single" w:sz="6" w:space="4" w:color="{pill_border}"/>
                    <w:right w:val="single" w:sz="6" w:space="6" w:color="{pill_border}"/>
                </w:pBdr>
                """
            )
        )
        ppr.append(parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="{pill_fill}"/>'))
        p_pill.paragraph_format.space_after = Pt(0)
        p_pill.alignment = WD_ALIGN_PARAGRAPH.CENTER
        rp = p_pill.add_run(pill_text)
        _set_run_unicode_font(rp)
        rp.bold = True
        rp.font.size = Pt(9)
        rp.font.color.rgb = pill_rgb

        spacer = doc.add_paragraph()
        spacer.paragraph_format.space_after = Pt(4)

    def _render_student_info_table(self, doc: DocxDocument) -> None:
        tbl = doc.add_table(rows=2, cols=2)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        _set_table_borders(tbl, "E5E2F0")
        cells_text = [
            (
                ("Họ và tên SV: ", ".................................................."),
                ("Mã số SV: ", ".........................................."),
            ),
            (
                ("Ngày tự luyện: ", "........ / ........ / 2026"),
                ("Điểm tự chấm: ", ".............. / 10.0 điểm"),
            ),
        ]
        for r_i, row_vals in enumerate(cells_text):
            for c_i, (lbl, dots) in enumerate(row_vals):
                cell = tbl.rows[r_i].cells[c_i]
                _set_cell_shading(cell, "F9F8FD")
                _set_cell_margins(cell)
                p = cell.paragraphs[0]
                p.paragraph_format.space_after = Pt(0)
                rl = p.add_run(lbl)
                _set_run_unicode_font(rl)
                rl.bold = True
                rl.font.size = Pt(9.5)
                rd = p.add_run(dots)
                _set_run_unicode_font(rd)
                rd.font.size = Pt(9.5)
                rd.font.color.rgb = RGB_TEXT_MUTED
        doc.add_paragraph().paragraph_format.space_after = Pt(2)

    def _render_attempt_summary_table(self, doc: DocxDocument, payload: ExportDocumentPayload) -> None:
        score_10 = (
            round((payload.total_score / payload.max_score) * 10, 2)
            if payload.total_score is not None and payload.max_score > 0
            else 0.0
        )
        pct_text = f" ({payload.percentage:.0f}%)" if payload.percentage is not None else ""
        full_cnt = sum(
            1
            for q in payload.questions
            if q.awarded_score is not None
            and q.max_score is not None
            and q.max_score > 0
            and q.awarded_score >= q.max_score
        )
        clo_summary = (
            " • ".join(f"[{c}] Đạt" for c in payload.all_clo_codes)
            if payload.all_clo_codes
            else "Đối chiếu tài liệu học phần"
        )
        tbl = doc.add_table(rows=1, cols=3)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        _set_table_borders(tbl, "D6CDFF")
        cards = [
            ("TỔNG ĐIỂM ĐẠT ĐƯỢC", f"{score_10:.1f} / 10.0{pct_text}"),
            ("TỶ LỆ CÂU ĐẠT TỐI ĐA", f"{full_cnt} / {len(payload.questions)} câu ({payload.status_label or 'Đã chấm'})"),
            ("ĐÁNH GIÁ CHUẨN ĐẦU RA", clo_summary),
        ]
        for idx, (label, val) in enumerate(cards):
            cell = tbl.rows[0].cells[idx]
            _set_cell_shading(cell, "EDE8FD" if idx == 0 else "F9F8FD")
            _set_cell_margins(cell)
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            rl = p.add_run(f"{label}\n")
            _set_run_unicode_font(rl)
            rl.bold = True
            rl.font.size = Pt(8)
            rl.font.color.rgb = RGB_PRIMARY if idx == 0 else RGB_TEXT_SUB
            rv = p.add_run(val)
            _set_run_unicode_font(rv)
            rv.bold = True
            rv.font.size = Pt(10.5)
            rv.font.color.rgb = RGB_PRIMARY_DARK if idx == 0 else RGB_TEXT_MAIN
        doc.add_paragraph().paragraph_format.space_after = Pt(2)

    def _render_question(
        self,
        doc: DocxDocument,
        payload: ExportDocumentPayload,
        q: ExportQuestionData,
    ) -> None:
        show_clos = payload.mode == "with_answers" or payload.export_kind == "attempt_review"
        p_head = doc.add_paragraph()
        p_head.paragraph_format.keep_with_next = True
        p_head.paragraph_format.space_before = Pt(7)
        p_head.paragraph_format.space_after = Pt(3)

        r_num = p_head.add_run(f"Câu {q.index:02d}  ")
        _set_run_unicode_font(r_num)
        r_num.bold = True
        r_num.font.size = Pt(10.5)
        r_num.font.color.rgb = RGB_PRIMARY

        if show_clos and q.clo_codes:
            for c in q.clo_codes:
                r_clo = p_head.add_run(f" [{c}] ")
                _set_run_unicode_font(r_clo, fill_hex="EDE8FD")
                r_clo.bold = True
                r_clo.font.size = Pt(9)
                r_clo.font.color.rgb = RGB_PRIMARY_DARK
                p_head.add_run("  ")

        meta_badges = [_format_question_type_vi(q.question_type), _format_difficulty_vi(q.difficulty)]
        tax_vi = _format_taxonomy_vi(q.taxonomy_level)
        if show_clos and tax_vi:
            meta_badges.append(tax_vi)
        r_meta = p_head.add_run(f" {' • '.join(meta_badges)} ")
        _set_run_unicode_font(r_meta, fill_hex="F0EEF7")
        r_meta.bold = True
        r_meta.font.size = Pt(8.5)
        r_meta.font.color.rgb = RGB_TEXT_SUB

        if payload.export_kind == "attempt_review" and q.awarded_score is not None:
            mx = q.max_score if q.max_score is not None else 1.0
            is_full = mx > 0 and q.awarded_score >= mx
            p_head.add_run("  ")
            r_sc = p_head.add_run(
                f" Điểm: {q.awarded_score:g} / {mx:g}{' • Chính xác' if is_full else ''} "
            )
            _set_run_unicode_font(r_sc, fill_hex="E8F6F2" if is_full else "FBF3E6")
            r_sc.bold = True
            r_sc.font.size = Pt(8.5)
            r_sc.font.color.rgb = RGB_SUCCESS if is_full else RGB_WARNING

        self._render_markdown_blocks(doc, q.content)

        if q.question_type == "multiple_choice" and q.options:
            self._render_mcq_options(doc, payload, q)

        if payload.export_kind == "question_bank":
            if payload.mode == "questions_only":
                if q.question_type in ("short_answer", "essay"):
                    lines = 2 if q.question_type == "short_answer" else 5
                    lbl_p = doc.add_paragraph()
                    lbl_p.paragraph_format.space_before = Pt(2)
                    lbl_p.paragraph_format.space_after = Pt(2)
                    rl = lbl_p.add_run("Bài làm:")
                    _set_run_unicode_font(rl)
                    rl.bold = True
                    rl.italic = True
                    rl.font.size = Pt(9)
                    rl.font.color.rgb = RGB_TEXT_SUB
                    for _ in range(lines):
                        pl = doc.add_paragraph(" ")
                        pl._p.get_or_add_pPr().append(
                            parse_xml(
                                f'<w:pBdr {nsdecls("w")}><w:bottom w:val="dotted" w:sz="6" w:space="1" w:color="8A84A3"/></w:pBdr>'
                            )
                        )
                        pl.paragraph_format.space_before = Pt(7)
                        pl.paragraph_format.space_after = Pt(2)
            else:
                self._render_answer_box(doc, q)
        elif payload.export_kind == "attempt_review":
            self._render_attempt_review_blocks(doc, q)

    def _append_spans_to_paragraph(self, paragraph, spans: list[InlineSpan]) -> None:
        for sp in spans:
            if sp.kind == "math":
                omml_bytes = latex_to_omml_xml(sp.text, display=False)
                if omml_bytes is not None:
                    paragraph._p.append(parse_xml(omml_bytes))
                    continue
                rendered = render_latex_to_png(sp.text, dpi=300, fontsize=10.5)
                if rendered is not None:
                    png_bytes, img_w, _ = rendered
                    run_img = paragraph.add_run()
                    run_img.add_picture(io.BytesIO(png_bytes), width=Mm(min(img_w, 145)))
                    continue
                r_math = paragraph.add_run(latex_to_unicode_text(sp.text))
                _set_run_unicode_font(r_math)
                r_math.italic = True
                r_math.font.color.rgb = RGB_PRIMARY_DARK
            elif sp.code:
                rc = paragraph.add_run(f" {sp.text} ")
                _set_run_unicode_font(rc, MONO_FONT_NAME, fill_hex="F0EEF7")
                rc.bold = True
                rc.font.size = Pt(9.5)
                rc.font.color.rgb = RGB_PRIMARY_DARK
            else:
                rt = paragraph.add_run(sp.text)
                _set_run_unicode_font(rt)
                rt.bold = sp.bold
                rt.italic = sp.italic

    def _render_markdown_blocks(self, doc_or_cell, raw_text: str | None) -> None:
        blocks = parse_markdown_blocks(raw_text)
        for block in blocks:
            if isinstance(block, ParagraphBlock):
                p = doc_or_cell.add_paragraph()
                p.paragraph_format.space_after = Pt(3)
                self._append_spans_to_paragraph(p, block.spans)
            elif isinstance(block, ListItemBlock):
                p = doc_or_cell.add_paragraph()
                p.paragraph_format.left_indent = Inches(0.2)
                p.paragraph_format.space_after = Pt(2)
                rm = p.add_run(f"{block.marker} ")
                _set_run_unicode_font(rm)
                rm.bold = True
                self._append_spans_to_paragraph(p, block.spans)
            elif isinstance(block, MathDisplayBlock):
                p = doc_or_cell.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p.paragraph_format.space_before = Pt(3)
                p.paragraph_format.space_after = Pt(4)
                omml_bytes = latex_to_omml_xml(block.latex, display=True)
                if omml_bytes is not None:
                    p._p.append(parse_xml(omml_bytes))
                else:
                    rendered = render_latex_to_png(block.latex, dpi=300, fontsize=11.5)
                    if rendered is not None:
                        png_bytes, img_w, _ = rendered
                        p.add_run().add_picture(io.BytesIO(png_bytes), width=Mm(min(img_w, 155)))
                    else:
                        rm = p.add_run(latex_to_unicode_text(block.latex))
                        _set_run_unicode_font(rm)
                        rm.italic = True
            elif isinstance(block, TableBlock):
                self._render_gfm_table(doc_or_cell, block)
            elif isinstance(block, CodeBlock):
                tbl = doc_or_cell.add_table(rows=1, cols=1)
                _set_table_borders(tbl, "CBD5E1")
                cell = tbl.rows[0].cells[0]
                _set_cell_shading(cell, "F8FAFC")
                _set_cell_margins(cell)
                rc = cell.paragraphs[0].add_run(block.code)
                _set_run_unicode_font(rc, MONO_FONT_NAME)
                rc.font.size = Pt(9)

    def _render_gfm_table(self, doc_or_cell, tbl_block: TableBlock) -> None:
        if not tbl_block.headers:
            return
        cols = len(tbl_block.headers)
        tbl = doc_or_cell.add_table(rows=1 + len(tbl_block.rows), cols=cols)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        _set_table_borders(tbl, "D6CDFF", inside_hex="E5E2F0")
        _repeat_header_row(tbl.rows[0])

        for c_idx, h_text in enumerate(tbl_block.headers):
            cell = tbl.rows[0].cells[c_idx]
            _set_cell_shading(cell, "EDE8FD")
            _set_cell_margins(cell)
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            self._append_spans_to_paragraph(
                p,
                [InlineSpan(kind="text", text=strip_markdown_plain(h_text), bold=True)],
            )
            for r in p.runs:
                r.font.size = Pt(9.5)
                r.font.color.rgb = RGB_PRIMARY_DARK

        for r_idx, row_vals in enumerate(tbl_block.rows, start=1):
            for c_idx, val in enumerate(row_vals):
                cell = tbl.rows[r_idx].cells[c_idx]
                if r_idx % 2 == 0:
                    _set_cell_shading(cell, "F9F8FD")
                _set_cell_margins(cell)
                p = cell.paragraphs[0]
                p.paragraph_format.space_after = Pt(0)
                blocks = parse_markdown_blocks(val)
                if blocks and isinstance(blocks[0], ParagraphBlock):
                    self._append_spans_to_paragraph(p, blocks[0].spans)
                else:
                    rr = p.add_run(strip_markdown_plain(val))
                    _set_run_unicode_font(rr)
                for r in p.runs:
                    r.font.size = Pt(9.5)
                    if c_idx == 0:
                        r.bold = True

    def _render_mcq_options(
        self,
        doc: DocxDocument,
        payload: ExportDocumentPayload,
        q: ExportQuestionData,
    ) -> None:
        use_two_cols = len(q.options) % 2 == 0 and all(len(str(o)) <= 44 for o in q.options)
        if use_two_cols:
            tbl = doc.add_table(rows=len(q.options) // 2, cols=2)
            tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
            _set_borderless_grid(tbl)
            for idx, opt in enumerate(q.options):
                cell = tbl.rows[idx // 2].cells[idx % 2]
                _set_cell_margins(cell, top_dxa=55, bottom_dxa=55, left_dxa=110, right_dxa=110)
                p = cell.paragraphs[0]
                p.paragraph_format.space_after = Pt(0)
                self._populate_option_paragraph(p, cell, payload, q, str(opt), idx)
            return

        for idx, opt in enumerate(q.options):
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Inches(0.22)
            p.paragraph_format.space_after = Pt(2)
            self._populate_option_paragraph(p, None, payload, q, str(opt), idx)

    def _populate_option_paragraph(
        self,
        p,
        cell,
        payload: ExportDocumentPayload,
        q: ExportQuestionData,
        opt: str,
        idx: int,
    ) -> None:
        label = _format_option_label(opt, idx)
        is_correct = _is_option_match(opt, idx, q.correct_answer)
        is_student = _is_option_match(opt, idx, q.student_answer)

        prefix = "☐  " if (payload.export_kind == "question_bank" and payload.mode == "questions_only") else ""
        if payload.mode == "with_answers" and payload.export_kind == "question_bank" and is_correct:
            prefix = "✓  "
            if cell is not None:
                _set_cell_shading(cell, "E8F6F2")
        elif payload.export_kind == "attempt_review":
            if is_correct:
                prefix = "✓  "
                if cell is not None:
                    _set_cell_shading(cell, "E8F6F2")
            elif is_student:
                prefix = "✗  "
                if cell is not None:
                    _set_cell_shading(cell, "FBF3E6")

        if prefix:
            rp = p.add_run(prefix)
            _set_run_unicode_font(rp)
            rp.bold = is_correct or is_student

        blocks = parse_markdown_blocks(label)
        if blocks and isinstance(blocks[0], ParagraphBlock):
            self._append_spans_to_paragraph(p, blocks[0].spans)
        else:
            ro = p.add_run(label)
            _set_run_unicode_font(ro)

        if payload.mode == "with_answers" and payload.export_kind == "question_bank" and is_correct:
            rs = p.add_run("   (Đáp án chuẩn)")
            _set_run_unicode_font(rs)
            rs.bold = True
            for r in p.runs:
                r.bold = True
                r.font.color.rgb = RGB_SUCCESS
                r.font.size = Pt(9.5)
        elif payload.export_kind == "attempt_review":
            tags: list[str] = []
            if is_student:
                tags.append("Bài chọn của SV")
            if is_correct:
                tags.append("Đáp án đúng")
            if tags:
                rt = p.add_run(f"   [{' • '.join(tags)}]")
                _set_run_unicode_font(rt)
                rt.bold = True
            for r in p.runs:
                r.font.size = Pt(9.5)
                if is_correct:
                    r.bold = True
                    r.font.color.rgb = RGB_SUCCESS
                elif is_student:
                    r.bold = True
                    r.font.color.rgb = RGB_WARNING
        else:
            for r in p.runs:
                r.font.size = Pt(9.5)

    def _render_answer_box(self, doc: DocxDocument, q: ExportQuestionData) -> None:
        if not (q.correct_answer or q.explanation or q.document_name):
            return
        tbl = doc.add_table(rows=1, cols=1)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        cell = tbl.rows[0].cells[0]
        _set_callout_cell_borders(cell, accent_hex="5B34E6", border_hex="D6CDFF")
        _set_cell_shading(cell, "F6F3FF")
        _set_cell_margins(cell, top_dxa=100, bottom_dxa=100, left_dxa=160, right_dxa=140)

        first_used = False
        clo_tag = f" ({', '.join(f'[{c}]' for c in q.clo_codes)})" if q.clo_codes else ""
        if q.correct_answer:
            p0 = cell.paragraphs[0]
            first_used = True
            p0.paragraph_format.space_after = Pt(2)
            rk = p0.add_run(f"Đáp án chuẩn{clo_tag}: ")
            _set_run_unicode_font(rk)
            rk.bold = True
            rk.font.size = Pt(9.5)
            rk.font.color.rgb = RGB_PRIMARY_DARK
            ans_blocks = parse_markdown_blocks(q.correct_answer)
            if ans_blocks and isinstance(ans_blocks[0], ParagraphBlock):
                self._append_spans_to_paragraph(p0, ans_blocks[0].spans)
            else:
                ra = p0.add_run(q.correct_answer)
                _set_run_unicode_font(ra)

        if q.explanation:
            pe = cell.add_paragraph() if first_used else cell.paragraphs[0]
            first_used = True
            pe.paragraph_format.space_after = Pt(2)
            rexp = pe.add_run("Lời giải thích chi tiết: ")
            _set_run_unicode_font(rexp)
            rexp.bold = True
            rexp.font.size = Pt(9.5)
            rexp.font.color.rgb = RGB_PRIMARY_DARK
            exp_blocks = parse_markdown_blocks(q.explanation)
            if exp_blocks and isinstance(exp_blocks[0], ParagraphBlock):
                self._append_spans_to_paragraph(pe, exp_blocks[0].spans)
                for extra in exp_blocks[1:]:
                    if isinstance(extra, ParagraphBlock):
                        px = cell.add_paragraph()
                        px.paragraph_format.space_after = Pt(2)
                        self._append_spans_to_paragraph(px, extra.spans)
            else:
                rt = pe.add_run(q.explanation)
                _set_run_unicode_font(rt)

        if q.document_name or q.page_number is not None:
            pc = cell.add_paragraph() if first_used else cell.paragraphs[0]
            pc.paragraph_format.space_after = Pt(0)
            src = []
            if q.document_name:
                src.append(f"Giáo trình: {q.document_name}")
            if q.page_number is not None:
                src.append(f"Trang {q.page_number}")
            rc = pc.add_run("Nguồn trích dẫn: " + " — ".join(src))
            _set_run_unicode_font(rc)
            rc.italic = True
            rc.font.size = Pt(9)
            rc.font.color.rgb = RGB_TEXT_SUB

    def _render_attempt_review_blocks(self, doc: DocxDocument, q: ExportQuestionData) -> None:
        # Student submission box
        sub_tbl = doc.add_table(rows=1, cols=1)
        sub_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        sub_cell = sub_tbl.rows[0].cells[0]
        _set_callout_cell_borders(sub_cell, accent_hex="484554", border_hex="CBD5E1")
        _set_cell_shading(sub_cell, "F8FAFC")
        _set_cell_margins(sub_cell, top_dxa=95, bottom_dxa=95, left_dxa=160, right_dxa=140)
        ps = sub_cell.paragraphs[0]
        ps.paragraph_format.space_after = Pt(0)
        rl = ps.add_run("Bài làm của sinh viên: ")
        _set_run_unicode_font(rl)
        rl.bold = True
        rl.font.size = Pt(9.5)
        ans_txt = (q.student_answer or "").strip() or "(Sinh viên chưa nhập câu trả lời)"
        ra = ps.add_run(ans_txt)
        _set_run_unicode_font(ra)
        ra.font.size = Pt(9.5)

        if q.submitted_files:
            pf = sub_cell.add_paragraph()
            pf.paragraph_format.space_after = Pt(0)
            rf = pf.add_run(f"Tệp đính kèm đã nộp: {', '.join(q.submitted_files)}")
            _set_run_unicode_font(rf)
            rf.italic = True
            rf.font.size = Pt(9)

        # AI Feedback & Reference Answer box
        if q.ai_feedback or q.reference_answer or q.correct_answer or q.ai_rationale or q.explanation:
            fb_tbl = doc.add_table(rows=1, cols=1)
            fb_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
            fb_cell = fb_tbl.rows[0].cells[0]
            _set_callout_cell_borders(fb_cell, accent_hex="0B7A68", border_hex="B7E3D8")
            _set_cell_shading(fb_cell, "E8F6F2")
            _set_cell_margins(fb_cell, top_dxa=95, bottom_dxa=95, left_dxa=160, right_dxa=140)
            first_used = False

            if q.ai_feedback:
                pfb = fb_cell.paragraphs[0]
                first_used = True
                pfb.paragraph_format.space_after = Pt(2)
                rk = pfb.add_run("Nhận xét chấm bài từ AI: ")
                _set_run_unicode_font(rk)
                rk.bold = True
                rk.font.size = Pt(9.5)
                rk.font.color.rgb = RGB_SUCCESS
                rv = pfb.add_run(strip_markdown_plain(q.ai_feedback))
                _set_run_unicode_font(rv)
                rv.font.size = Pt(9.5)

            ref_ans = q.reference_answer or q.correct_answer
            if ref_ans:
                pref = fb_cell.add_paragraph() if first_used else fb_cell.paragraphs[0]
                first_used = True
                pref.paragraph_format.space_after = Pt(2)
                rk = pref.add_run("Đáp án chuẩn tham khảo: ")
                _set_run_unicode_font(rk)
                rk.bold = True
                rk.font.size = Pt(9.5)
                rk.font.color.rgb = RGB_PRIMARY_DARK
                rv = pref.add_run(strip_markdown_plain(ref_ans))
                _set_run_unicode_font(rv)
                rv.font.size = Pt(9.5)

            rat = q.ai_rationale or q.explanation
            if rat:
                prat = fb_cell.add_paragraph() if first_used else fb_cell.paragraphs[0]
                prat.paragraph_format.space_after = Pt(0)
                rk = prat.add_run("Căn cứ lý thuyết: ")
                _set_run_unicode_font(rk)
                rk.bold = True
                rk.font.size = Pt(9.5)
                rk.font.color.rgb = RGB_TEXT_SUB
                rv = prat.add_run(strip_markdown_plain(rat))
                _set_run_unicode_font(rv)
                rv.font.size = Pt(9.5)

        if q.rubric_items:
            self._render_rubric_table(doc, q.rubric_items)

    def _render_rubric_table(self, doc: DocxDocument, rubric_items: list[ExportRubricItem]) -> None:
        p_lbl = doc.add_paragraph()
        p_lbl.paragraph_format.space_before = Pt(4)
        p_lbl.paragraph_format.space_after = Pt(2)
        rl = p_lbl.add_run("Bảng chấm điểm chi tiết theo Tiêu chí Rubric:")
        _set_run_unicode_font(rl)
        rl.bold = True
        rl.font.size = Pt(9)
        rl.font.color.rgb = RGB_PRIMARY_DARK

        tbl = doc.add_table(rows=1 + len(rubric_items), cols=3)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        _set_table_borders(tbl, "D6CDFF", inside_hex="E5E2F0")
        _repeat_header_row(tbl.rows[0])
        headers = ["Tiêu chí Rubric", "Điểm đạt", "Nhận xét chi tiết"]
        for c_i, h in enumerate(headers):
            cell = tbl.rows[0].cells[c_i]
            _set_cell_shading(cell, "EDE8FD")
            _set_cell_margins(cell)
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            rh = p.add_run(h)
            _set_run_unicode_font(rh)
            rh.bold = True
            rh.font.size = Pt(9.5)
            rh.font.color.rgb = RGB_PRIMARY_DARK

        for r_i, rb in enumerate(rubric_items, start=1):
            vals = [
                rb.criterion_name,
                f"{rb.awarded_points:g} / {rb.max_points:g}",
                rb.comment,
            ]
            for c_i, val in enumerate(vals):
                cell = tbl.rows[r_i].cells[c_i]
                if r_i % 2 == 0:
                    _set_cell_shading(cell, "F9F8FD")
                _set_cell_margins(cell)
                p = cell.paragraphs[0]
                p.paragraph_format.space_after = Pt(0)
                rv = p.add_run(strip_markdown_plain(val))
                _set_run_unicode_font(rv)
                rv.font.size = Pt(9)
                if c_i in (0, 1):
                    rv.bold = True
                if c_i == 1:
                    rv.font.color.rgb = RGB_PRIMARY
