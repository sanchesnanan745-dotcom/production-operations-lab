from __future__ import annotations

import re
import shutil
from datetime import datetime
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt


ROOT = Path(__file__).resolve().parents[1]
REPORT_DIR = ROOT / "outputs" / "course_design_report"
REPORT = REPORT_DIR / "生产运作与控制教学实验平台课程设计报告_最终版.docx"


HEADING_1_RE = re.compile(r"^(\d+)\s+.+")
HEADING_2_RE = re.compile(r"^(\d+)\.(\d+)\s+.+")
HEADING_3_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)\s+.+")
FIGURE_RE = re.compile(r"^图\d+\.\d+\s+.+")
TABLE_RE = re.compile(r"^表\d+\.\d+\s+.+")


def set_east_asia_font(run, east_asia: str, ascii_font: str | None = None) -> None:
    ascii_font = ascii_font or east_asia
    run.font.name = ascii_font
    r_pr = run._element.get_or_add_rPr()
    r_fonts = r_pr.rFonts
    if r_fonts is None:
        r_fonts = OxmlElement("w:rFonts")
        r_pr.append(r_fonts)
    r_fonts.set(qn("w:eastAsia"), east_asia)
    r_fonts.set(qn("w:ascii"), ascii_font)
    r_fonts.set(qn("w:hAnsi"), ascii_font)


def set_style_font(style, east_asia: str, ascii_font: str, size_pt: float, bold: bool = False) -> None:
    font = style.font
    font.name = ascii_font
    font.size = Pt(size_pt)
    font.bold = bold
    r_pr = style._element.get_or_add_rPr()
    r_fonts = r_pr.rFonts
    if r_fonts is None:
        r_fonts = OxmlElement("w:rFonts")
        r_pr.append(r_fonts)
    r_fonts.set(qn("w:eastAsia"), east_asia)
    r_fonts.set(qn("w:ascii"), ascii_font)
    r_fonts.set(qn("w:hAnsi"), ascii_font)


def set_paragraph_line(paragraph, line_pt: float = 20.0, before: float = 0.0, after: float = 0.0) -> None:
    fmt = paragraph.paragraph_format
    fmt.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    fmt.line_spacing = Pt(line_pt)
    fmt.space_before = Pt(before)
    fmt.space_after = Pt(after)


def add_field(paragraph, instruction: str, placeholder: str = "") -> None:
    begin_run = paragraph.add_run()
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    begin_run._r.append(fld_begin)

    instr_run = paragraph.add_run()
    instr_text = OxmlElement("w:instrText")
    instr_text.set(qn("xml:space"), "preserve")
    instr_text.text = f" {instruction} "
    instr_run._r.append(instr_text)

    sep_run = paragraph.add_run()
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    sep_run._r.append(fld_sep)

    if placeholder:
        paragraph.add_run(placeholder)

    end_run = paragraph.add_run()
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    end_run._r.append(fld_end)


def set_update_fields_on_open(doc: Document) -> None:
    settings = doc.settings.element
    for old in settings.findall(qn("w:updateFields")):
        settings.remove(old)
    update = OxmlElement("w:updateFields")
    update.set(qn("w:val"), "true")
    settings.append(update)


def paragraph_bottom_border(paragraph) -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    p_bdr = p_pr.find(qn("w:pBdr"))
    if p_bdr is None:
        p_bdr = OxmlElement("w:pBdr")
        p_pr.append(p_bdr)
    bottom = p_bdr.find(qn("w:bottom"))
    if bottom is None:
        bottom = OxmlElement("w:bottom")
        p_bdr.append(bottom)
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "6")
    bottom.set(qn("w:space"), "1")
    bottom.set(qn("w:color"), "000000")


def clear_paragraph(paragraph) -> None:
    for child in list(paragraph._p):
        paragraph._p.remove(child)


def remove_page_number_restart(section) -> None:
    sect_pr = section._sectPr
    pg_num_type = sect_pr.find(qn("w:pgNumType"))
    if pg_num_type is not None:
        sect_pr.remove(pg_num_type)


def configure_styles(doc: Document) -> None:
    styles = doc.styles

    normal = styles["Normal"]
    set_style_font(normal, "宋体", "Times New Roman", 12)
    normal.paragraph_format.first_line_indent = Pt(24)
    normal.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    normal.paragraph_format.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    normal.paragraph_format.line_spacing = Pt(20)
    normal.paragraph_format.space_before = Pt(0)
    normal.paragraph_format.space_after = Pt(0)

    for name in ["Body Text", "Body Text Indent", "Body Text Indent 2"]:
        if name in styles:
            set_style_font(styles[name], "宋体", "Times New Roman", 12)
            styles[name].paragraph_format.first_line_indent = Pt(24)
            styles[name].paragraph_format.line_spacing_rule = WD_LINE_SPACING.EXACTLY
            styles[name].paragraph_format.line_spacing = Pt(20)
            styles[name].paragraph_format.space_before = Pt(0)
            styles[name].paragraph_format.space_after = Pt(0)

    h1 = styles["Heading 1"]
    set_style_font(h1, "黑体", "Times New Roman", 15, True)
    h1.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    h1.paragraph_format.first_line_indent = Pt(0)
    h1.paragraph_format.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    h1.paragraph_format.line_spacing = Pt(20)
    h1.paragraph_format.space_before = Pt(12)
    h1.paragraph_format.space_after = Pt(12)

    h2 = styles["Heading 2"]
    set_style_font(h2, "黑体", "Times New Roman", 14, True)
    h2.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    h2.paragraph_format.first_line_indent = Pt(0)
    h2.paragraph_format.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    h2.paragraph_format.line_spacing = Pt(20)
    h2.paragraph_format.space_before = Pt(10)
    h2.paragraph_format.space_after = Pt(6)

    h3 = styles["Heading 3"]
    set_style_font(h3, "黑体", "Times New Roman", 12, True)
    h3.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    h3.paragraph_format.first_line_indent = Pt(0)
    h3.paragraph_format.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    h3.paragraph_format.line_spacing = Pt(20)
    h3.paragraph_format.space_before = Pt(6)
    h3.paragraph_format.space_after = Pt(3)

    for toc_name, left, size in [("TOC 1", 0, 12), ("TOC 2", 21, 12), ("TOC 3", 42, 12)]:
        if toc_name in styles:
            st = styles[toc_name]
            set_style_font(st, "宋体", "Times New Roman", size)
            st.paragraph_format.left_indent = Pt(left)
            st.paragraph_format.first_line_indent = Pt(0)
            st.paragraph_format.line_spacing_rule = WD_LINE_SPACING.EXACTLY
            st.paragraph_format.line_spacing = Pt(20)
            st.paragraph_format.space_before = Pt(0)
            st.paragraph_format.space_after = Pt(0)

    for name in ["Header", "Footer"]:
        if name in styles:
            set_style_font(styles[name], "宋体", "Times New Roman", 9)

    if "Caption" in styles:
        set_style_font(styles["Caption"], "宋体", "Times New Roman", 10.5)
        styles["Caption"].paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
        styles["Caption"].paragraph_format.first_line_indent = Pt(0)
        styles["Caption"].paragraph_format.line_spacing_rule = WD_LINE_SPACING.EXACTLY
        styles["Caption"].paragraph_format.line_spacing = Pt(18)
        styles["Caption"].paragraph_format.space_before = Pt(3)
        styles["Caption"].paragraph_format.space_after = Pt(6)


def configure_sections(doc: Document) -> None:
    for section in doc.sections:
        section.page_width = Cm(21)
        section.page_height = Cm(29.7)
        section.top_margin = Cm(2.5)
        section.bottom_margin = Cm(2.2)
        section.left_margin = Cm(2.8)
        section.right_margin = Cm(2.2)
        section.header_distance = Cm(1.5)
        section.footer_distance = Cm(1.5)
        section.different_first_page_header_footer = False
        remove_page_number_restart(section)

        section.header.is_linked_to_previous = False
        section.footer.is_linked_to_previous = False

        header = section.header
        for p in header.paragraphs[1:]:
            p._element.getparent().remove(p._element)
        hp = header.paragraphs[0] if header.paragraphs else header.add_paragraph()
        clear_paragraph(hp)
        hp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        hp.paragraph_format.first_line_indent = Pt(0)
        set_paragraph_line(hp, 14)
        add_field(hp, 'STYLEREF "Heading 1"', "当前章节")
        paragraph_bottom_border(hp)
        for run in hp.runs:
            set_east_asia_font(run, "宋体", "Times New Roman")
            run.font.size = Pt(9)

        footer = section.footer
        for p in footer.paragraphs[1:]:
            p._element.getparent().remove(p._element)
        fp = footer.paragraphs[0] if footer.paragraphs else footer.add_paragraph()
        clear_paragraph(fp)
        fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        fp.paragraph_format.first_line_indent = Pt(0)
        set_paragraph_line(fp, 14)
        r1 = fp.add_run("第 ")
        add_field(fp, "PAGE", "1")
        r2 = fp.add_run(" 页")
        for run in [r1, *fp.runs, r2]:
            set_east_asia_font(run, "宋体", "Times New Roman")
            run.font.size = Pt(9)


def format_runs(paragraph, east_asia: str, ascii_font: str, size: float, bold: bool | None = None) -> None:
    for run in paragraph.runs:
        set_east_asia_font(run, east_asia, ascii_font)
        run.font.size = Pt(size)
        if bold is not None:
            run.font.bold = bold


def normalize_paragraphs(doc: Document) -> None:
    for idx, paragraph in enumerate(doc.paragraphs):
        text = paragraph.text.strip()
        if not text:
            continue

        if text.replace(" ", "") == "目录":
            paragraph.style = doc.styles["Normal"]
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            paragraph.paragraph_format.first_line_indent = Pt(0)
            set_paragraph_line(paragraph, 20, 12, 12)
            format_runs(paragraph, "黑体", "Times New Roman", 15, True)
            continue

        if text in {"摘    要", "Abstract", "图表目录"} or HEADING_1_RE.match(text):
            if not HEADING_2_RE.match(text):
                paragraph.style = doc.styles["Heading 1"]
                paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                paragraph.paragraph_format.first_line_indent = Pt(0)
                format_runs(paragraph, "黑体" if text != "Abstract" else "Times New Roman", "Times New Roman", 15, True)
                continue

        if HEADING_2_RE.match(text) and not HEADING_3_RE.match(text):
            paragraph.style = doc.styles["Heading 2"]
            paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
            paragraph.paragraph_format.first_line_indent = Pt(0)
            format_runs(paragraph, "黑体", "Times New Roman", 14, True)
            continue

        if HEADING_3_RE.match(text):
            paragraph.style = doc.styles["Heading 3"]
            paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
            paragraph.paragraph_format.first_line_indent = Pt(0)
            format_runs(paragraph, "黑体", "Times New Roman", 12, True)
            continue

        if FIGURE_RE.match(text) or TABLE_RE.match(text):
            paragraph.style = doc.styles["Caption"] if "Caption" in doc.styles else doc.styles["Normal"]
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            paragraph.paragraph_format.first_line_indent = Pt(0)
            set_paragraph_line(paragraph, 18, 3, 6)
            format_runs(paragraph, "宋体", "Times New Roman", 10.5, False)
            continue

        # Cover title and metadata near the beginning.
        if idx < 10:
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            paragraph.paragraph_format.first_line_indent = Pt(0)
            if "课程设计报告" in text:
                format_runs(paragraph, "黑体", "Times New Roman", 22, True)
                set_paragraph_line(paragraph, 28, 6, 8)
            else:
                format_runs(paragraph, "宋体", "Times New Roman", 14, False)
                set_paragraph_line(paragraph, 24, 2, 2)
            continue

        paragraph.style = doc.styles["Normal"]
        paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        paragraph.paragraph_format.first_line_indent = Pt(24)
        set_paragraph_line(paragraph, 20, 0, 0)
        format_runs(paragraph, "宋体", "Times New Roman", 12)


def insert_toc_if_missing(doc: Document) -> None:
    if any(p.text.strip().replace(" ", "") == "目录" for p in doc.paragraphs):
        return

    insert_before = None
    for p in doc.paragraphs:
        if p.text.strip() == "图表目录":
            insert_before = p
            break
    if insert_before is None:
        return

    title = insert_before.insert_paragraph_before("目    录")
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.first_line_indent = Pt(0)
    set_paragraph_line(title, 20, 12, 12)
    title.runs[0].font.bold = True
    set_east_asia_font(title.runs[0], "黑体", "Times New Roman")
    title.runs[0].font.size = Pt(15)

    toc = insert_before.insert_paragraph_before()
    toc.paragraph_format.first_line_indent = Pt(0)
    toc.paragraph_format.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    toc.paragraph_format.line_spacing = Pt(20)
    add_field(toc, r'TOC \o "1-3" \h \z \u', "右键更新域生成目录")
    for run in toc.runs:
        set_east_asia_font(run, "宋体", "Times New Roman")
        run.font.size = Pt(12)

    br = insert_before.insert_paragraph_before()
    br.add_run().add_break(WD_BREAK.PAGE)


def normalize_tables(doc: Document) -> None:
    for table in doc.tables:
        table.autofit = True
        for row_idx, row in enumerate(table.rows):
            for cell in row.cells:
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                for paragraph in cell.paragraphs:
                    paragraph.paragraph_format.first_line_indent = Pt(0)
                    set_paragraph_line(paragraph, 16, 0, 0)
                    if row_idx == 0:
                        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    for run in paragraph.runs:
                        set_east_asia_font(run, "宋体", "Times New Roman")
                        run.font.size = Pt(10.5)
                        if row_idx == 0:
                            run.font.bold = True


def normalize_images(doc: Document) -> None:
    max_width = Inches(5.8)
    for shape in doc.inline_shapes:
        if shape.width > max_width:
            ratio = max_width / shape.width
            shape.width = max_width
            shape.height = int(shape.height * ratio)

    for paragraph in doc.paragraphs:
        if paragraph._p.xpath(".//w:drawing"):
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            paragraph.paragraph_format.first_line_indent = Pt(0)
            paragraph.paragraph_format.space_before = Pt(6)
            paragraph.paragraph_format.space_after = Pt(3)


def main() -> None:
    if not REPORT.exists():
        raise FileNotFoundError(REPORT)

    backup = REPORT.with_name(
        f"{REPORT.stem}_格式修订前备份_{datetime.now().strftime('%Y%m%d_%H%M%S')}{REPORT.suffix}"
    )
    shutil.copy2(REPORT, backup)

    doc = Document(str(REPORT))
    configure_styles(doc)
    insert_toc_if_missing(doc)
    configure_sections(doc)
    normalize_paragraphs(doc)
    normalize_tables(doc)
    normalize_images(doc)
    set_update_fields_on_open(doc)
    doc.save(str(REPORT))
    print(f"formatted={REPORT}")
    print(f"backup={backup}")


if __name__ == "__main__":
    main()
