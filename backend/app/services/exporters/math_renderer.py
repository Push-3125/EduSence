"""LaTeX math rendering utilities for DOCX (native Word OMML) and PDF (300 DPI mathtext + Unicode fallback)."""

from __future__ import annotations

import io
import logging
import re
from pathlib import Path

import latex2mathml.converter
import matplotlib
from lxml import etree
from PIL import Image, ImageChops

matplotlib.use("Agg")
from matplotlib import mathtext  # noqa: E402

logger = logging.getLogger("edusense.services.exporters.math")

OMML_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NSMAP = {"m": OMML_NS, "w": W_NS}

FONTS_DIR = Path(__file__).resolve().parent.parent.parent / "assets" / "fonts"

_LATEX_UNICODE_MAP: list[tuple[str, str]] = [
    (r"\implies", r"\Rightarrow"),
    (r"\iff", r"\Leftrightarrow"),
    (r"\land", r"\wedge"),
    (r"\lor", r"\vee"),
    (r"\lnot", r"\neg"),
    (r"\bmod", r"\mathrm{mod}\ "),
    (r"\pmod", r"\mathrm{mod}\ "),
    (r"\leqslant", r"\leq"),
    (r"\geqslant", r"\geq"),
    (r"\ne", r"\neq"),
    (r"\le", r"\leq"),
    (r"\ge", r"\geq"),
]

_PLAIN_UNICODE_REPLACEMENTS: list[tuple[str, str]] = [
    (r"\Theta", "Θ"),
    (r"\Omega", "Ω"),
    (r"\Delta", "Δ"),
    (r"\Sigma", "Σ"),
    (r"\Lambda", "Λ"),
    (r"\Pi", "Π"),
    (r"\alpha", "α"),
    (r"\beta", "β"),
    (r"\gamma", "γ"),
    (r"\delta", "δ"),
    (r"\epsilon", "ε"),
    (r"\theta", "θ"),
    (r"\lambda", "λ"),
    (r"\mu", "μ"),
    (r"\pi", "π"),
    (r"\sigma", "σ"),
    (r"\omega", "ω"),
    (r"\sum", "∑"),
    (r"\prod", "∏"),
    (r"\int", "∫"),
    (r"\infty", "∞"),
    (r"\approx", "≈"),
    (r"\neq", "≠"),
    (r"\leq", "≤"),
    (r"\geq", "≥"),
    (r"\le", "≤"),
    (r"\ge", "≥"),
    (r"\pm", "±"),
    (r"\times", "×"),
    (r"\cdot", "·"),
    (r"\div", "÷"),
    (r"\rightarrow", "→"),
    (r"\Rightarrow", "⇒"),
    (r"\leftrightarrow", "↔"),
    (r"\Leftrightarrow", "⇔"),
    (r"\in", "∈"),
    (r"\notin", "∉"),
    (r"\subset", "⊂"),
    (r"\subseteq", "⊆"),
    (r"\cup", "∪"),
    (r"\cap", "∩"),
    (r"\emptyset", "∅"),
    (r"\forall", "∀"),
    (r"\exists", "∃"),
    (r"\log", "log"),
    (r"\ln", "ln"),
    (r"\sin", "sin"),
    (r"\cos", "cos"),
    (r"\tan", "tan"),
    (r"\lim", "lim"),
    (r"\max", "max"),
    (r"\min", "min"),
]

_SUPERSCRIPT_MAP = str.maketrans("0123456789+-=()ni", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱ")
_SUBSCRIPT_MAP = str.maketrans("0123456789+-=()ijknm", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ᵢⱼₖₙₘ")


def sanitize_latex_for_mathtext(latex: str) -> str:
    """Normalize common LaTeX aliases so matplotlib.mathtext and latex2mathml parse reliably."""
    cleaned = latex.strip()
    for src, dst in _LATEX_UNICODE_MAP:
        cleaned = cleaned.replace(src, dst)
    # Replace \text{...} with \mathrm{...} when ASCII so mathtext renders cleanly
    cleaned = re.sub(
        r"\\text\{([^{}]+)\}",
        lambda m: f"\\mathrm{{{m.group(1).replace(' ', r'\ ')}}}",
        cleaned,
    )
    return cleaned


def latex_to_unicode_text(latex: str) -> str:
    """Readable Unicode representation of a LaTeX expression (used for table cells or safe fallback)."""
    s = latex.strip()
    s = re.sub(r"\\text\{([^{}]*)\}", r"\1", s)
    s = re.sub(r"\\mathrm\{([^{}]*)\}", r"\1", s)
    s = re.sub(r"\\mathbf\{([^{}]*)\}", r"\1", s)
    # \frac{a}{b} -> (a)/(b)
    while r"\frac{" in s:
        next_s = re.sub(r"\\frac\{([^{}]+)\}\{([^{}]+)\}", r"(\1)/(\2)", s)
        if next_s == s:
            break
        s = next_s
    # \sqrt{x} -> √(x)
    s = re.sub(r"\\sqrt\{([^{}]+)\}", r"√(\1)", s)
    for macro, sym in _PLAIN_UNICODE_REPLACEMENTS:
        s = s.replace(macro, sym)
    # Simple superscripts x^2 or x^{2n}
    s = re.sub(
        r"\^\{([0-9+\-=()ni]+)\}",
        lambda m: m.group(1).translate(_SUPERSCRIPT_MAP),
        s,
    )
    s = re.sub(
        r"\^([0-9ni])",
        lambda m: m.group(1).translate(_SUPERSCRIPT_MAP),
        s,
    )
    # Simple subscripts a_i or a_{ij}
    s = re.sub(
        r"_\{([0-9+\-=()ijknm]+)\}",
        lambda m: m.group(1).translate(_SUBSCRIPT_MAP),
        s,
    )
    s = re.sub(
        r"_([0-9ijknm])",
        lambda m: m.group(1).translate(_SUBSCRIPT_MAP),
        s,
    )
    s = s.replace(r"\{", "{").replace(r"\}", "}").replace(r"\,", " ").replace(r"\;", " ")
    s = re.sub(r"[{}]", "", s)
    return s.strip()


def needs_graphical_math(latex: str) -> bool:
    """Return True when the formula contains multi-level structures best rendered as 300 DPI mathtext in PDF."""
    return bool(
        re.search(
            r"\\(?:frac|sqrt|sum|prod|int|lim|binom|matrix|pmatrix|bmatrix|overline|underline|hat|vec)",
            latex,
        )
    )


def render_latex_to_png(
    latex: str,
    *,
    dpi: int = 300,
    fontsize: float = 10.5,
    color: str = "#0F0E17",
) -> tuple[bytes, float, float] | None:
    """Render a LaTeX formula to cropped transparent PNG bytes + physical dimensions (width_mm, height_mm).

    Returns None if matplotlib.mathtext cannot parse the expression, allowing caller to fall back cleanly.
    """
    cleaned = sanitize_latex_for_mathtext(latex)
    if not cleaned or re.search(r"[à-ỹÀ-Ỹ]", cleaned):
        return None

    # Single-line mathtext
    single_line = " ".join(cleaned.splitlines()).strip()
    expr = f"${single_line}$"

    try:
        raw_buf = io.BytesIO()
        matplotlib.rcParams["mathtext.fontset"] = "dejavusans"
        mathtext.math_to_image(expr, raw_buf, dpi=dpi, format="png", prop=matplotlib.font_manager.FontProperties(size=fontsize), color=color)
        raw_buf.seek(0)
        with Image.open(raw_buf) as img:
            rgba = img.convert("RGBA")
            # Crop transparent/white margins tightly
            bg = Image.new("RGBA", rgba.size, (255, 255, 255, 0))
            diff = ImageChops.difference(rgba, bg)
            bbox = diff.getbbox()
            cropped = rgba.crop(bbox) if bbox else rgba

            out_buf = io.BytesIO()
            cropped.save(out_buf, format="PNG")
            png_bytes = out_buf.getvalue()
            width_mm = (cropped.width / dpi) * 25.4
            height_mm = (cropped.height / dpi) * 25.4
            return png_bytes, width_mm, height_mm
    except Exception as exc:
        logger.debug("Mathtext fallback to Unicode for expression (%s)", type(exc).__name__)
        return None


# ---------------------------------------------------------------------------
# Pure-Python MathML -> Word OMML (<m:oMath>) Builder (Zero MS Office / XSLT file needed)
# ---------------------------------------------------------------------------


def _m_el(tag: str) -> etree._Element:
    return etree.Element(f"{{{OMML_NS}}}{tag}", nsmap=NSMAP)


def _m_run(text: str) -> etree._Element:
    r = _m_el("r")
    t = _m_el("t")
    t.text = text
    r.append(t)
    return r


def _local_tag(el: etree._Element) -> str:
    tag = str(el.tag)
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _convert_mml_node(node: etree._Element) -> list[etree._Element]:
    """Recursively translate MathML 3 elements into WordprocessingML Office Math (OMML) elements."""
    tag = _local_tag(node)
    children = [c for c in node if isinstance(c.tag, str)]

    if tag in ("math", "mrow", "mstyle", "mpadded", "mphantom", "semantics"):
        out: list[etree._Element] = []
        for ch in children:
            if _local_tag(ch) == "annotation":
                continue
            out.extend(_convert_mml_node(ch))
        return out

    if tag in ("mi", "mn", "mo", "mtext", "ms"):
        txt = "".join(node.itertext())
        return [_m_run(txt)] if txt else []

    if tag == "mspace":
        return [_m_run(" ")]

    if tag == "mfrac" and len(children) >= 2:
        f_el = _m_el("f")
        num = _m_el("num")
        den = _m_el("den")
        for c in _convert_mml_node(children[0]):
            num.append(c)
        for c in _convert_mml_node(children[1]):
            den.append(c)
        f_el.append(num)
        f_el.append(den)
        return [f_el]

    if tag == "msqrt":
        rad = _m_el("rad")
        rad_pr = _m_el("radPr")
        deg_hide = _m_el("degHide")
        deg_hide.set(f"{{{OMML_NS}}}val", "1")
        rad_pr.append(deg_hide)
        deg = _m_el("deg")
        e_el = _m_el("e")
        for ch in children:
            for c in _convert_mml_node(ch):
                e_el.append(c)
        rad.extend([rad_pr, deg, e_el])
        return [rad]

    if tag == "mroot" and len(children) >= 2:
        rad = _m_el("rad")
        e_el = _m_el("e")
        deg = _m_el("deg")
        for c in _convert_mml_node(children[0]):
            e_el.append(c)
        for c in _convert_mml_node(children[1]):
            deg.append(c)
        rad.extend([deg, e_el])
        return [rad]

    if tag == "msup" and len(children) >= 2:
        s_sup = _m_el("sSup")
        e_el = _m_el("e")
        sup = _m_el("sup")
        for c in _convert_mml_node(children[0]):
            e_el.append(c)
        for c in _convert_mml_node(children[1]):
            sup.append(c)
        s_sup.extend([e_el, sup])
        return [s_sup]

    if tag == "msub" and len(children) >= 2:
        s_sub = _m_el("sSub")
        e_el = _m_el("e")
        sub = _m_el("sub")
        for c in _convert_mml_node(children[0]):
            e_el.append(c)
        for c in _convert_mml_node(children[1]):
            sub.append(c)
        s_sub.extend([e_el, sub])
        return [s_sub]

    if tag in ("msubsup", "munderover") and len(children) >= 3:
        base_txt = "".join(children[0].itertext()).strip()
        if base_txt in {"∑", "∏", "∫", "⋃", "⋂"}:
            nary = _m_el("nary")
            nary_pr = _m_el("naryPr")
            chr_el = _m_el("chr")
            chr_el.set(f"{{{OMML_NS}}}val", base_txt)
            lim_loc = _m_el("limLoc")
            lim_loc.set(f"{{{OMML_NS}}}val", "undOvr" if tag == "munderover" else "subSup")
            nary_pr.extend([chr_el, lim_loc])
            sub = _m_el("sub")
            sup = _m_el("sup")
            e_el = _m_el("e")
            for c in _convert_mml_node(children[1]):
                sub.append(c)
            for c in _convert_mml_node(children[2]):
                sup.append(c)
            nary.extend([nary_pr, sub, sup, e_el])
            return [nary]

        s_sub_sup = _m_el("sSubSup")
        e_el = _m_el("e")
        sub = _m_el("sub")
        sup = _m_el("sup")
        for c in _convert_mml_node(children[0]):
            e_el.append(c)
        for c in _convert_mml_node(children[1]):
            sub.append(c)
        for c in _convert_mml_node(children[2]):
            sup.append(c)
        s_sub_sup.extend([e_el, sub, sup])
        return [s_sub_sup]

    if tag == "munder" and len(children) >= 2:
        lim_low = _m_el("limLow")
        e_el = _m_el("e")
        lim = _m_el("lim")
        for c in _convert_mml_node(children[0]):
            e_el.append(c)
        for c in _convert_mml_node(children[1]):
            lim.append(c)
        lim_low.extend([e_el, lim])
        return [lim_low]

    if tag == "mover" and len(children) >= 2:
        lim_upp = _m_el("limUpp")
        e_el = _m_el("e")
        lim = _m_el("lim")
        for c in _convert_mml_node(children[0]):
            e_el.append(c)
        for c in _convert_mml_node(children[1]):
            lim.append(c)
        lim_upp.extend([e_el, lim])
        return [lim_upp]

    if tag == "mfenced":
        d_el = _m_el("d")
        d_pr = _m_el("dPr")
        beg = _m_el("begChr")
        beg.set(f"{{{OMML_NS}}}val", node.get("open", "("))
        end = _m_el("endChr")
        end.set(f"{{{OMML_NS}}}val", node.get("close", ")"))
        d_pr.extend([beg, end])
        d_el.append(d_pr)
        for ch in children:
            e_el = _m_el("e")
            for c in _convert_mml_node(ch):
                e_el.append(c)
            d_el.append(e_el)
        return [d_el]

    if tag == "mtable":
        m_mat = _m_el("m")
        for row in children:
            if _local_tag(row) != "mtr":
                continue
            mr = _m_el("mr")
            for cell in row:
                if _local_tag(cell) != "mtd":
                    continue
                e_el = _m_el("e")
                for c in _convert_mml_node(cell):
                    e_el.append(c)
                mr.append(e_el)
            m_mat.append(mr)
        return [m_mat]

    # Fallback: flatten text or child elements
    fallback_items: list[etree._Element] = []
    if children:
        for ch in children:
            fallback_items.extend(_convert_mml_node(ch))
        return fallback_items
    raw_txt = "".join(node.itertext())
    return [_m_run(raw_txt)] if raw_txt else []


def latex_to_omml_xml(latex: str, *, display: bool = False) -> bytes | None:
    """Convert a LaTeX math expression into serialized Word OMML XML bytes (<m:oMath> or <m:oMathPara>)."""
    cleaned = sanitize_latex_for_mathtext(latex)
    if not cleaned:
        return None
    try:
        mml_str = latex2mathml.converter.convert(cleaned)
        mml_root = etree.fromstring(mml_str.encode("utf-8"))
        omath = _m_el("oMath")
        converted = _convert_mml_node(mml_root)
        if not converted:
            return None
        # Merge adjacent nary + following operand expression so ∑_{i=1}^n i attaches 'i' inside <m:e>
        i = 0
        while i < len(converted):
            cur = converted[i]
            if _local_tag(cur) == "nary" and i + 1 < len(converted):
                e_slot = cur.find(f"{{{OMML_NS}}}e")
                if e_slot is not None and len(e_slot) == 0:
                    e_slot.append(converted[i + 1])
                    omath.append(cur)
                    i += 2
                    continue
            omath.append(cur)
            i += 1

        if display:
            para = _m_el("oMathPara")
            para.append(omath)
            return etree.tostring(para, encoding="utf-8")
        return etree.tostring(omath, encoding="utf-8")
    except Exception as exc:
        logger.debug("OMML conversion fallback for expression (%s)", type(exc).__name__)
        return None
