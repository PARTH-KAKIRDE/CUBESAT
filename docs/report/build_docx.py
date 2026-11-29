"""Build CubeSat_Project_Report.docx from docs/report/content/*.md.

Usage: python docs/report/build_docx.py
"""
import re
from pathlib import Path

from PIL import Image
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn

ROOT = Path(__file__).parent
CONTENT = ROOT / "content"

CHAPTERS = [
    "00_front_matter.md",
    "01_introduction.md",
    "02_theory.md",
    "03_architecture.md",
    "04_mechanical.md",
    "05_eps.md",
    "06_adcs.md",
    "07_ttc.md",
    "08_payload.md",
    "09_software.md",
    "10_power_budget.md",
    "11_testing.md",
    "12_results.md",
    "13_conclusion.md",
    "14_appendix.md",
]

CONTENT_WIDTH_IN = 6.75  # Letter 8.5" - 1.0" left - 0.75" right
MAX_IMG_WIDTH_IN = 6.0
MAX_IMG_HEIGHT_IN = 6.8


# ---------------------------------------------------------------------------
# XML helpers
# ---------------------------------------------------------------------------

def set_cell_shading(cell, fill_hex):
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def set_cell_margins(cell, top=80, bottom=80, left=120, right=120):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for side, val in [("top", top), ("bottom", bottom), ("left", left), ("right", right)]:
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def set_table_borders(table, color="B0BEC5", sz="4"):
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:bottom w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:left w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:right w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:insideH w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:insideV w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f"</w:tblBorders>"
    )
    tblPr.append(borders)


def set_row_cant_split(row):
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:cantSplit"))


def set_row_header(row):
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:tblHeader"))


def add_bottom_border(paragraph, color="1B365D", sz="8"):
    pPr = paragraph._p.get_or_add_pPr()
    pBdr = parse_xml(
        f'<w:pBdr {nsdecls("w")}>'
        f'<w:bottom w:val="single" w:sz="{sz}" w:space="4" w:color="{color}"/>'
        f"</w:pBdr>"
    )
    pPr.append(pBdr)


def add_left_border(paragraph, color="90A4AE", sz="12"):
    pPr = paragraph._p.get_or_add_pPr()
    pBdr = parse_xml(
        f'<w:pBdr {nsdecls("w")}>'
        f'<w:left w:val="single" w:sz="{sz}" w:space="8" w:color="{color}"/>'
        f"</w:pBdr>"
    )
    pPr.append(pBdr)


def add_page_number_field(paragraph):
    run = paragraph.add_run()
    run.font.name = "Times New Roman"
    run.font.size = Pt(10)
    fld1 = parse_xml(r'<w:fldChar %s w:fldCharType="begin"/>' % nsdecls("w"))
    instr = parse_xml(r'<w:instrText %s xml:space="preserve"> PAGE </w:instrText>' % nsdecls("w"))
    fld2 = parse_xml(r'<w:fldChar %s w:fldCharType="separate"/>' % nsdecls("w"))
    fld3 = parse_xml(r'<w:fldChar %s w:fldCharType="end"/>' % nsdecls("w"))
    run._r.append(fld1)
    run._r.append(instr)
    run._r.append(fld2)
    run._r.append(fld3)


def add_toc_field(paragraph):
    run = paragraph.add_run()
    fld1 = parse_xml(r'<w:fldChar %s w:fldCharType="begin" w:dirty="true"/>' % nsdecls("w"))
    instr = parse_xml(
        r'<w:instrText %s xml:space="preserve"> TOC \o "1-3" \h \z \u </w:instrText>' % nsdecls("w")
    )
    fld2 = parse_xml(r'<w:fldChar %s w:fldCharType="separate"/>' % nsdecls("w"))
    fld3 = parse_xml(r'<w:fldChar %s w:fldCharType="end"/>' % nsdecls("w"))
    run._r.append(fld1)
    run._r.append(instr)
    run._r.append(fld2)
    run._r.append(fld3)


def set_page_number_start(section, start=1):
    sectPr = section._sectPr
    pgNumType = parse_xml(f'<w:pgNumType {nsdecls("w")} w:start="{start}"/>')
    sectPr.append(pgNumType)


# ---------------------------------------------------------------------------
# Inline & block builders
# ---------------------------------------------------------------------------

INLINE_RE = re.compile(r"(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)")


def add_runs(par, text, font_size=None, force_italic=False):
    """Add runs handling **bold**, *italic*, and `code` inline markup."""
    for tok in INLINE_RE.split(text):
        if not tok:
            continue
        if tok.startswith("**") and tok.endswith("**"):
            r = par.add_run(tok[2:-2])
            r.bold = True
            if force_italic:
                r.italic = True
        elif tok.startswith("*") and tok.endswith("*") and len(tok) > 2:
            r = par.add_run(tok[1:-1])
            r.italic = True
        elif tok.startswith("`") and tok.endswith("`"):
            r = par.add_run(tok[1:-1])
            r.font.name = "Consolas"
            r.font.size = Pt(9.5)
        else:
            r = par.add_run(tok)
            if force_italic:
                r.italic = True
        if font_size and not (tok.startswith("`") and tok.endswith("`")):
            r.font.size = Pt(font_size)


def add_table(doc, rows):
    cells = [[c.strip() for c in row.strip().strip("|").split("|")] for row in rows]
    cells = [r for r in cells if not all(set(c) <= set(":- ") for c in r)]
    if not cells:
        return
    header, body = cells[0], cells[1:]
    ncols = len(header)
    t = doc.add_table(rows=1, cols=ncols)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    set_table_borders(t)

    col_w = Inches(CONTENT_WIDTH_IN / ncols)
    set_row_cant_split(t.rows[0])
    set_row_header(t.rows[0])
    for i, h in enumerate(header):
        cell = t.rows[0].cells[i]
        cell.width = col_w
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        set_cell_shading(cell, "E8EEF5")
        set_cell_margins(cell, top=90, bottom=90, left=110, right=110)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = 1.15
        add_runs(p, h, font_size=10)
        for r in p.runs:
            r.bold = True

    for r_idx, row in enumerate(body):
        tr = t.add_row()
        set_row_cant_split(tr)
        for i in range(ncols):
            c = row[i] if i < len(row) else ""
            cell = tr.cells[i]
            cell.width = col_w
            cell.vertical_alignment = WD_ALIGN_VERTICAL.TOP
            if r_idx % 2 == 1:
                set_cell_shading(cell, "FAFBFD")
            set_cell_margins(cell, top=70, bottom=70, left=110, right=110)
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.15
            add_runs(p, c, font_size=10)

    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_before = Pt(0)
    spacer.paragraph_format.space_after = Pt(4)


def add_code_block(doc, code_lines):
    t = doc.add_table(rows=1, cols=1)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    set_table_borders(t, color="CFD8DC", sz="4")
    set_row_cant_split(t.rows[0])
    cell = t.rows[0].cells[0]
    cell.width = Inches(CONTENT_WIDTH_IN)
    set_cell_shading(cell, "F5F7FA")
    set_cell_margins(cell, top=100, bottom=100, left=140, right=140)
    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.1
    r = p.add_run("\n".join(code_lines))
    r.font.name = "Consolas"
    r.font.size = Pt(8.5)
    r.font.color.rgb = RGBColor(0x1E, 0x29, 0x3B)

    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_before = Pt(0)
    spacer.paragraph_format.space_after = Pt(4)


def fit_image_dims(img_path):
    with Image.open(img_path) as im:
        w_px, h_px = im.size
    if w_px <= 0 or h_px <= 0:
        return Inches(MAX_IMG_WIDTH_IN), None
    aspect = h_px / w_px
    w_in = MAX_IMG_WIDTH_IN
    h_in = w_in * aspect
    if h_in > MAX_IMG_HEIGHT_IN:
        h_in = MAX_IMG_HEIGHT_IN
        w_in = h_in / aspect
    return Inches(w_in), Inches(h_in)


class FigureCounter:
    def __init__(self):
        self.count = 0

    def next(self):
        self.count += 1
        return self.count


# ---------------------------------------------------------------------------
# Markdown converter (with proper line-wrapping unwrap!)
# ---------------------------------------------------------------------------

def is_block_start(line, next_line=""):
    s = line.strip()
    if not s:
        return True
    if s.startswith("```") or s.startswith(">"):
        return True
    if re.match(r"^#{1,4}\s+", line):
        return True
    if re.match(r"^!\[([^\]]*)\]\(([^)]+)\)", s):
        return True
    if re.match(r"^\s*[-*]\s+", line):
        return True
    if re.match(r"^\s*\d+\.\s+", line):
        return True
    if s in ("---", "***", "___"):
        return True
    if s.startswith("|") and re.match(r"^\s*\|[\s:|-]+\|", next_line):
        return True
    return False


def convert_md(doc, path, fig_counter):
    convert_md_text(doc, path.read_text(encoding="utf-8"), fig_counter)


def convert_md_text(doc, md_text, fig_counter):
    lines = md_text.splitlines()
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        stripped = line.strip()

        # Code fence
        if stripped.startswith("```"):
            code_buf = []
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                code_buf.append(lines[i])
                i += 1
            i += 1  # skip closing fence
            add_code_block(doc, code_buf)
            continue

        # Table block
        if stripped.startswith("|") and i + 1 < n and re.match(r"^\s*\|[\s:|-]+\|", lines[i + 1]):
            tbl = [line]
            i += 1
            while i < n and lines[i].strip().startswith("|"):
                tbl.append(lines[i])
                i += 1
            add_table(doc, tbl)
            continue

        # Headings
        m = re.match(r"^(#{1,4})\s+(.*)", line)
        if m:
            level = len(m.group(1))
            text = m.group(2).strip()
            if level == 1:
                h = doc.add_heading(text, level=1)
                add_bottom_border(h, color="1B365D", sz="8")
            else:
                doc.add_heading(text, level=min(level, 4))
            i += 1
            continue

        # Blockquote (join consecutive > lines)
        if stripped.startswith(">"):
            bq_parts = [stripped.lstrip(">").strip()]
            i += 1
            while i < n and lines[i].strip().startswith(">"):
                bq_parts.append(lines[i].strip().lstrip(">").strip())
                i += 1
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.left_indent = Inches(0.35)
            p.paragraph_format.right_indent = Inches(0.2)
            p.paragraph_format.space_before = Pt(4)
            p.paragraph_format.space_after = Pt(6)
            p.paragraph_format.line_spacing = 1.25
            add_left_border(p)
            add_runs(p, " ".join(bq_parts), font_size=11, force_italic=True)
            continue

        # Image
        img = re.match(r"^!\[([^\]]*)\]\(([^)]+)\)", stripped)
        if img:
            rel = img.group(2)
            img_path = (CONTENT / rel).resolve()
            if not img_path.exists():
                img_path = (ROOT / rel).resolve()
            if img_path.exists():
                w_in, h_in = fit_image_dims(img_path)
                p = doc.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p.paragraph_format.space_before = Pt(6)
                p.paragraph_format.space_after = Pt(3)
                p.paragraph_format.keep_with_next = True
                try:
                    p.add_run().add_picture(str(img_path), width=w_in, height=h_in)
                except Exception:
                    add_runs(p, f"[Image: {img.group(1)}]")
                fig_num = fig_counter.next()
                cap_text = f"Figure {fig_num}: {img.group(1)}" if img.group(1) else f"Figure {fig_num}"
                cap = doc.add_paragraph()
                cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
                cap.paragraph_format.space_before = Pt(2)
                cap.paragraph_format.space_after = Pt(10)
                rr = cap.add_run(cap_text)
                rr.italic = True
                rr.font.name = "Times New Roman"
                rr.font.size = Pt(10)
            i += 1
            continue

        # Bullet list item (with wrapped continuation lines)
        if re.match(r"^\s*[-*]\s+", line):
            parts = [re.sub(r"^\s*[-*]\s+", "", line).strip()]
            i += 1
            while i < n and lines[i].startswith("  ") and not is_block_start(lines[i], lines[i + 1] if i + 1 < n else ""):
                parts.append(lines[i].strip())
                i += 1
            p = doc.add_paragraph(style="List Bullet")
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(3)
            p.paragraph_format.line_spacing = 1.3
            add_runs(p, " ".join(parts), font_size=11.5)
            continue

        # Numbered list item (with wrapped continuation lines)
        if re.match(r"^\s*\d+\.\s+", line):
            parts = [re.sub(r"^\s*\d+\.\s+", "", line).strip()]
            i += 1
            while i < n and lines[i].startswith("  ") and not is_block_start(lines[i], lines[i + 1] if i + 1 < n else ""):
                parts.append(lines[i].strip())
                i += 1
            p = doc.add_paragraph(style="List Number")
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(3)
            p.paragraph_format.line_spacing = 1.3
            add_runs(p, " ".join(parts), font_size=11.5)
            continue

        # Horizontal rule / blank line
        if stripped in ("---", "***", "___") or stripped == "":
            i += 1
            continue

        # Regular paragraph: unwrap consecutive lines into one paragraph
        para_parts = [stripped]
        i += 1
        while i < n:
            nxt = lines[i]
            nxt2 = lines[i + 1] if i + 1 < n else ""
            if is_block_start(nxt, nxt2):
                break
            para_parts.append(nxt.strip())
            i += 1
        p = doc.add_paragraph()
        add_runs(p, " ".join(para_parts))


# ---------------------------------------------------------------------------
# Document styling, Front Matter, and Main Build
# ---------------------------------------------------------------------------

def configure_section(section):
    section.page_width = Inches(8.5)
    section.page_height = Inches(11.0)
    section.left_margin = Inches(1.0)
    section.right_margin = Inches(0.75)
    section.top_margin = Inches(0.985)
    section.bottom_margin = Inches(0.985)


def configure_styles(doc):
    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(12)
    normal.font.color.rgb = RGBColor(0x00, 0x00, 0x00)
    normal.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    normal.paragraph_format.line_spacing = 1.35
    normal.paragraph_format.space_before = Pt(0)
    normal.paragraph_format.space_after = Pt(6)

    for level, size, align, sb, sa in [
        ("Heading 1", 18, WD_ALIGN_PARAGRAPH.CENTER, 0, 16),
        ("Heading 2", 14, WD_ALIGN_PARAGRAPH.LEFT, 14, 6),
        ("Heading 3", 12, WD_ALIGN_PARAGRAPH.LEFT, 10, 4),
        ("Heading 4", 11.5, WD_ALIGN_PARAGRAPH.LEFT, 8, 3),
    ]:
        st = doc.styles[level]
        st.font.name = "Times New Roman"
        st.font.size = Pt(size)
        st.font.bold = True
        st.font.italic = (level == "Heading 4")
        st.font.color.rgb = RGBColor(0x00, 0x00, 0x00)
        st.paragraph_format.alignment = align
        st.paragraph_format.space_before = Pt(sb)
        st.paragraph_format.space_after = Pt(sa)
        st.paragraph_format.keep_with_next = True


def add_centered_line(doc, text, size=12, bold=False, italic=False, space_after=4):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.15
    r = p.add_run(text)
    r.font.name = "Times New Roman"
    r.font.size = Pt(size)
    r.bold = bold
    r.italic = italic
    return p


def build_front_matter(doc, fig_counter):
    fm = CONTENT / "00_front_matter.md"
    text = fm.read_text(encoding="utf-8")

    # Extract team members from 00_front_matter.md
    members = []
    in_submitted = False
    for line in text.splitlines():
        if line.strip().startswith("Submitted By"):
            in_submitted = True
            continue
        if in_submitted:
            if line.strip().startswith("-"):
                members.append(line.strip().lstrip("-").strip())
            elif line.strip() == "":
                continue
            else:
                break

    # Title page (VJTI Black Book style)
    for _ in range(2):
        doc.add_paragraph()
    add_centered_line(doc, "VEERMATA JIJABAI TECHNOLOGICAL INSTITUTE", size=16, bold=True, space_after=4)
    add_centered_line(doc, "MUMBAI, MAHARASHTRA - 400019", size=12, bold=False, space_after=4)
    add_centered_line(doc, "Academic Year 2026–2027", size=11, italic=True, space_after=24)

    add_centered_line(doc, "A Project Report on", size=13, italic=True, space_after=8)
    add_centered_line(doc, "DESIGN AND DEVELOPMENT OF A 2U CUBESAT", size=16, bold=True, space_after=2)
    add_centered_line(doc, "ENGINEERING MODEL", size=16, bold=True, space_after=24)

    add_centered_line(doc, "Submitted in partial fulfilment of the requirements for the degree of", size=11, space_after=2)
    add_centered_line(doc, "BACHELOR OF TECHNOLOGY", size=12, bold=True, space_after=2)
    add_centered_line(doc, "in", size=11, space_after=2)
    add_centered_line(doc, "ELECTRICAL ENGINEERING", size=12, bold=True, space_after=22)

    add_centered_line(doc, "Submitted By", size=12, bold=True, space_after=6)
    for m in (members or ["Abhijit Dalal (241060901)"]):
        add_centered_line(doc, m, size=11.5, space_after=3)

    doc.add_paragraph()
    add_centered_line(doc, "Under the Guidance of", size=12, bold=True, space_after=4)
    add_centered_line(doc, "[Guide Name]", size=12, space_after=20)
    add_centered_line(doc, "Department of Electrical Engineering", size=12, bold=True, space_after=2)
    add_centered_line(doc, "Veermata Jijabai Technological Institute, Mumbai", size=11.5, space_after=0)

    doc.add_page_break()

    # Abstract & Team section
    idx = text.find("## Abstract")
    if idx != -1:
        abs_text = text[idx:].replace("## Abstract (draft)", "# ABSTRACT")
        convert_md_text(doc, abs_text, fig_counter)

    doc.add_page_break()

    # Table of Contents page
    toc_h = add_centered_line(doc, "TABLE OF CONTENTS", size=16, bold=True, space_after=14)
    add_bottom_border(toc_h, color="1B365D", sz="8")
    toc_p = doc.add_paragraph()
    toc_p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    add_toc_field(toc_p)
    note = doc.add_paragraph()
    note.alignment = WD_ALIGN_PARAGRAPH.LEFT
    r = note.add_run("(Right-click above and select 'Update Field' in Microsoft Word to populate page numbers.)")
    r.italic = True
    r.font.size = Pt(9.5)
    r.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)


def main():
    doc = Document()
    configure_section(doc.sections[0])
    configure_styles(doc)
    fig_counter = FigureCounter()

    # Section 0: Front matter (no header/footer)
    build_front_matter(doc, fig_counter)

    # Section 1: Main body with running header + page numbers starting at 1
    body_sec = doc.add_section()
    configure_section(body_sec)
    body_sec.header.is_linked_to_previous = False
    body_sec.footer.is_linked_to_previous = False
    set_page_number_start(body_sec, start=1)

    hdr_p = body_sec.header.paragraphs[0]
    hdr_p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    hdr_r = hdr_p.add_run("Design and Development of a 2U CubeSat Engineering Model")
    hdr_r.font.name = "Times New Roman"
    hdr_r.font.size = Pt(9.5)
    hdr_r.italic = True
    hdr_r.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)
    add_bottom_border(hdr_p, color="CBD5E1", sz="4")

    ftr_p = body_sec.footer.paragraphs[0]
    ftr_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_page_number_field(ftr_p)

    for idx, name in enumerate(CHAPTERS[1:]):
        if idx > 0:
            doc.add_page_break()
        convert_md(doc, CONTENT / name, fig_counter)

    out = ROOT / "CubeSat_Project_Report.docx"
    doc.save(out)
    print(f"Wrote {out} ({fig_counter.count} figures)")


if __name__ == "__main__":
    main()
