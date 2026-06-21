from __future__ import annotations

from pathlib import Path
from typing import Iterable

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor
from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "outputs" / "course_design_report"
IMG_DIR = OUT_DIR / "images"
DOCX_PATH = OUT_DIR / "生产运作与控制教学实验平台课程设计报告_最终版.docx"

FONT_SONG = "宋体"
FONT_HEI = "黑体"
FONT_KAI = "楷体"
FONT_EN = "Times New Roman"
FONT_CODE = "Consolas"
FONT_PATH = Path("C:/Windows/Fonts/simsun.ttc")
FONT_BOLD_PATH = Path("C:/Windows/Fonts/simhei.ttf")
FONT_YAHEI_PATH = Path("C:/Windows/Fonts/msyh.ttc")


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    path = FONT_BOLD_PATH if bold and FONT_BOLD_PATH.exists() else FONT_PATH
    if not path.exists():
        path = FONT_YAHEI_PATH
    return ImageFont.truetype(str(path), size)


def set_run_font(run, size: float | None = None, bold: bool | None = None, font: str = FONT_SONG):
    run.font.name = font
    run._element.rPr.rFonts.set(qn("w:eastAsia"), font)
    run._element.rPr.rFonts.set(qn("w:ascii"), FONT_EN if font == FONT_SONG else font)
    run._element.rPr.rFonts.set(qn("w:hAnsi"), FONT_EN if font == FONT_SONG else font)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold


def set_paragraph_format(paragraph, first_line: bool = True, after: float = 0):
    fmt = paragraph.paragraph_format
    fmt.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    fmt.space_before = Pt(0)
    fmt.space_after = Pt(after)
    if first_line:
        fmt.first_line_indent = Cm(0.74)
    paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY


def set_cell_text(cell, text: str, bold: bool = False, size: float = 10.5, align=WD_ALIGN_PARAGRAPH.CENTER):
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    cell.text = ""
    p = cell.paragraphs[0]
    p.alignment = align
    p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
    run = p.add_run(text)
    set_run_font(run, size=size, bold=bold)


def set_cell_shading(cell, fill: str):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def set_table_borders(table):
    tbl_pr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        tag = OxmlElement(f"w:{edge}")
        tag.set(qn("w:val"), "single")
        tag.set(qn("w:sz"), "6")
        tag.set(qn("w:space"), "0")
        tag.set(qn("w:color"), "808080")
        borders.append(tag)
    tbl_pr.append(borders)


def add_caption(doc: Document, text: str):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
    p.paragraph_format.space_after = Pt(6)
    r = p.add_run(text)
    set_run_font(r, size=10.5, font=FONT_SONG)


def draw_wrapped(draw: ImageDraw.ImageDraw, xy, text: str, font, fill=(20, 30, 45), max_width=260, line_gap=6, anchor="mm"):
    words = list(text)
    lines: list[str] = []
    current = ""
    for ch in words:
        bbox = draw.textbbox((0, 0), current + ch, font=font)
        if bbox[2] - bbox[0] <= max_width or not current:
            current += ch
        else:
            lines.append(current)
            current = ch
    if current:
        lines.append(current)
    line_h = font.size + line_gap
    total_h = line_h * len(lines) - line_gap
    x, y = xy
    if anchor == "mm":
        y0 = y - total_h / 2
    else:
        y0 = y
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font)
        draw.text((x - (bbox[2] - bbox[0]) / 2, y0), line, font=font, fill=fill)
        y0 += line_h


def arrow(draw, start, end, fill=(37, 99, 235), width=4):
    draw.line([start, end], fill=fill, width=width)
    x1, y1 = start
    x2, y2 = end
    if abs(x2 - x1) >= abs(y2 - y1):
        direction = 1 if x2 > x1 else -1
        pts = [(x2, y2), (x2 - 14 * direction, y2 - 8), (x2 - 14 * direction, y2 + 8)]
    else:
        direction = 1 if y2 > y1 else -1
        pts = [(x2, y2), (x2 - 8, y2 - 14 * direction), (x2 + 8, y2 - 14 * direction)]
    draw.polygon(pts, fill=fill)


def box(draw, rect, text, fill="#EFF6FF", outline="#2563EB", font=None, bold_font=None, radius=16, max_width=260):
    font = font or load_font(28)
    draw.rounded_rectangle(rect, radius=radius, fill=fill, outline=outline, width=3)
    x0, y0, x1, y1 = rect
    draw_wrapped(draw, ((x0 + x1) / 2, (y0 + y1) / 2), text, font, max_width=max_width)


def make_flow_image(path: Path, title: str, nodes: list[str], subtitle: str = ""):
    w, h = 1800, 520
    img = Image.new("RGB", (w, h), "white")
    draw = ImageDraw.Draw(img)
    title_font = load_font(38, True)
    node_font = load_font(26, True)
    sub_font = load_font(24)
    draw.text((60, 38), title, font=title_font, fill=(17, 24, 39))
    if subtitle:
        draw.text((60, 90), subtitle, font=sub_font, fill=(75, 85, 99))
    margin = 70
    gap = 35
    y0, y1 = 210, 350
    bw = (w - margin * 2 - gap * (len(nodes) - 1)) / len(nodes)
    rects = []
    for i, node in enumerate(nodes):
        x0 = margin + i * (bw + gap)
        rect = (x0, y0, x0 + bw, y1)
        rects.append(rect)
        box(draw, rect, node, font=node_font, max_width=int(bw - 40))
    for a, b in zip(rects, rects[1:]):
        arrow(draw, (a[2] + 5, (a[1] + a[3]) / 2), (b[0] - 8, (b[1] + b[3]) / 2))
    img.save(path)


def make_architecture_image(path: Path):
    w, h = 1600, 900
    img = Image.new("RGB", (w, h), "white")
    draw = ImageDraw.Draw(img)
    title_font = load_font(38, True)
    font = load_font(27, True)
    small = load_font(23)
    draw.text((60, 35), "系统总体架构图", font=title_font, fill=(17, 24, 39))
    layers = [
        ("表示层：Streamlit 多页面应用", "首页、实验管理、八个实验模块、报告导出"),
        ("服务层：业务计算与状态控制", "预测、生产计划、BOM展开、产能、库存、综合决策"),
        ("数据访问层：Repository 与参数化SQL", "实验方案复制、基础数据读取、正式结果保存"),
        ("数据层：SQLite 本地数据库", "场景、物料、BOM、工艺路线、结果、报告章节"),
    ]
    y = 120
    for name, detail in layers:
        draw.rounded_rectangle((160, y, 1440, y + 125), radius=20, fill="#F8FAFC", outline="#2563EB", width=3)
        draw.text((210, y + 24), name, font=font, fill=(30, 64, 175))
        draw.text((210, y + 72), detail, font=small, fill=(55, 65, 81))
        if y > 120:
            arrow(draw, (800, y - 30), (800, y - 4), width=5)
        y += 175
    img.save(path)


def make_use_case_image(path: Path):
    w, h = 1600, 900
    img = Image.new("RGB", (w, h), "white")
    draw = ImageDraw.Draw(img)
    title_font = load_font(38, True)
    actor_font = load_font(28, True)
    node_font = load_font(24)
    draw.text((60, 35), "系统用例图", font=title_font, fill=(17, 24, 39))
    draw.ellipse((105, 190, 175, 260), outline="#111827", width=4)
    draw.line((140, 260, 140, 400), fill="#111827", width=4)
    draw.line((80, 315, 200, 315), fill="#111827", width=4)
    draw.line((140, 400, 85, 505), fill="#111827", width=4)
    draw.line((140, 400, 195, 505), fill="#111827", width=4)
    draw.text((93, 540), "学生", font=actor_font, fill=(17, 24, 39))
    draw.rounded_rectangle((340, 130, 1460, 780), radius=24, outline="#2563EB", width=4)
    draw.text((720, 100), "生产运作与控制教学实验平台", font=actor_font, fill=(30, 64, 175))
    cases = [
        ("创建/选择实验方案", 500, 210),
        ("完成需求预测", 890, 210),
        ("制定生产计划", 1240, 210),
        ("展开物料需求", 520, 390),
        ("分析产能负荷", 895, 390),
        ("制定库存策略", 1240, 390),
        ("综合决策与方案对比", 650, 590),
        ("编辑并导出实验报告", 1120, 590),
    ]
    for text, x, y in cases:
        draw.ellipse((x - 155, y - 55, x + 155, y + 55), fill="#EFF6FF", outline="#2563EB", width=3)
        draw_wrapped(draw, (x, y), text, node_font, max_width=260)
        draw.line((210, 340, x - 155, y), fill="#94A3B8", width=2)
    img.save(path)


def make_state_image(path: Path):
    make_flow_image(
        path,
        "模块状态流转与下游失效机制",
        ["not_started\n未开始", "draft\n草稿", "completed\n已完成", "stale\n结果失效", "risk\n存在风险"],
        "只有正式提交且结果变化时，系统才提升版本并标记下游正式结果失效。",
    )


def make_er_image(path: Path):
    w, h = 1700, 950
    img = Image.new("RGB", (w, h), "white")
    draw = ImageDraw.Draw(img)
    title_font = load_font(38, True)
    font = load_font(23, True)
    small = load_font(20)
    draw.text((60, 35), "核心数据表关系示意图", font=title_font, fill=(17, 24, 39))
    tables = [
        ("scenarios\n实验方案", 130, 160),
        ("items\n物料", 450, 120),
        ("bom_lines\nBOM", 770, 120),
        ("routing_operations\n工艺路线", 1090, 120),
        ("forecast_runs\n预测结果", 130, 390),
        ("production_plans\n生产计划", 450, 390),
        ("material_requirements\n物料需求", 770, 390),
        ("capacity_results\n产能结果", 1090, 390),
        ("inventory_strategies\n库存策略", 450, 650),
        ("decision_summaries\n综合决策", 770, 650),
        ("report_sections\n报告章节", 1090, 650),
    ]
    centers = {}
    for name, x, y in tables:
        rect = (x, y, x + 260, y + 100)
        centers[name.split("\n")[0]] = (x + 130, y + 50)
        box(draw, rect, name, fill="#F8FAFC", outline="#0EA5E9", font=font, max_width=230, radius=12)
    lines = [
        ("scenarios", "items"), ("items", "bom_lines"), ("items", "routing_operations"),
        ("scenarios", "forecast_runs"), ("forecast_runs", "production_plans"),
        ("production_plans", "material_requirements"), ("production_plans", "capacity_results"),
        ("material_requirements", "inventory_strategies"), ("capacity_results", "decision_summaries"),
        ("inventory_strategies", "decision_summaries"), ("decision_summaries", "report_sections"),
    ]
    for a, b in lines:
        arrow(draw, centers[a], centers[b], fill=(100, 116, 139), width=3)
    draw.text((130, 850), "说明：图中仅展示教学实验主链路的核心关系，正式数据库还包括模块状态、历史需求、库存余额等支撑表。", font=small, fill=(75, 85, 99))
    img.save(path)


def make_chain_image(path: Path):
    w, h = 1700, 760
    img = Image.new("RGB", (w, h), "white")
    draw = ImageDraw.Draw(img)
    title_font = load_font(38, True)
    font = load_font(25, True)
    draw.text((60, 35), "综合决策参数影响链", font=title_font, fill=(17, 24, 39))
    chains = [
        ("计划生产量", "成品库存", "物料毛需求", "物料净需求", "工作中心工时", "产能负荷", "采购压力"),
        ("服务水平", "Z值", "安全库存", "订货点", "库存成本", "缺货风险"),
    ]
    y_positions = [190, 480]
    colors = [("#EFF6FF", "#2563EB"), ("#ECFDF5", "#059669")]
    for chain, y, (fill, outline) in zip(chains, y_positions, colors):
        gap = 24
        bw = (1560 - gap * (len(chain) - 1)) / len(chain)
        rects = []
        for i, node in enumerate(chain):
            x = 70 + i * (bw + gap)
            rect = (x, y, x + bw, y + 95)
            rects.append(rect)
            box(draw, rect, node, fill=fill, outline=outline, font=font, max_width=int(bw - 22), radius=12)
        for a, b in zip(rects, rects[1:]):
            arrow(draw, (a[2] + 4, (a[1] + a[3]) / 2), (b[0] - 5, (b[1] + b[3]) / 2), fill=(71, 85, 105), width=3)
    img.save(path)


def make_inventory_theory_image(path: Path):
    w, h = 1700, 850
    img = Image.new("RGB", (w, h), "white")
    draw = ImageDraw.Draw(img)
    title_font = load_font(38, True)
    font = load_font(26, True)
    small = load_font(22)
    draw.text((60, 35), "库存控制理论关系图", font=title_font, fill=(17, 24, 39))
    draw.text((80, 110), "EOQ回答“订多少”，订货点回答“什么时候订”，安全库存用于缓冲需求和供应不确定性。", font=small, fill=(75, 85, 99))
    box(draw, (95, 220, 425, 360), "年度需求D\n订货成本S\n持有成本H", fill="#EFF6FF", outline="#2563EB", font=font)
    box(draw, (610, 220, 930, 360), "经济订货批量EOQ\nsqrt(2DS/H)", fill="#EFF6FF", outline="#2563EB", font=font)
    box(draw, (1130, 220, 1510, 360), "订货数量Q\n包装倍数调整", fill="#EFF6FF", outline="#2563EB", font=font)
    arrow(draw, (430, 290), (600, 290), width=4)
    arrow(draw, (935, 290), (1120, 290), width=4)
    box(draw, (95, 510, 425, 650), "服务水平\n需求标准差\n提前期", fill="#ECFDF5", outline="#059669", font=font)
    box(draw, (610, 510, 930, 650), "安全库存SS\nZσ√L", fill="#ECFDF5", outline="#059669", font=font)
    box(draw, (1130, 510, 1510, 650), "订货点ROP\ndL + SS", fill="#ECFDF5", outline="#059669", font=font)
    arrow(draw, (430, 580), (600, 580), fill=(5, 150, 105), width=4)
    arrow(draw, (935, 580), (1120, 580), fill=(5, 150, 105), width=4)
    draw.line((1320, 365, 1320, 505), fill=(100, 116, 139), width=3)
    arrow(draw, (1320, 505), (1320, 505), fill=(100, 116, 139), width=3)
    draw.text((95, 735), "教学提示：本期净需求关注当前缺口，EOQ关注长期订货与持有成本平衡，二者不必相等。", font=small, fill=(55, 65, 81))
    img.save(path)


def make_vibe_image(path: Path):
    make_flow_image(
        path,
        "基于 Codex 的 Vibe Coding 开发闭环",
        ["自然语言描述需求", "Codex生成实现草案", "人工审阅与取舍", "运行测试与页面检查", "修正问题并迭代"],
        "该方式强调以产品意图驱动开发，同时保留人工判断、测试验证和工程边界控制。",
    )


def make_test_image(path: Path):
    w, h = 1700, 820
    img = Image.new("RGB", (w, h), "white")
    draw = ImageDraw.Draw(img)
    title_font = load_font(38, True)
    font = load_font(26, True)
    small = load_font(22)
    draw.text((60, 35), "测试验证结构", font=title_font, fill=(17, 24, 39))
    levels = [
        ("公式与算法测试", "预测误差、推荐生产量、BOM递归展开、EOQ、安全库存、订货点", "#EFF6FF", "#2563EB"),
        ("数据库与事务测试", "初始化幂等、模板复制、主键映射、软删除、失败回滚", "#F8FAFC", "#64748B"),
        ("模块状态与流程测试", "正式提交、版本变化、下游失效、stale与risk状态", "#ECFDF5", "#059669"),
        ("导出与启动检查", "Excel工作表、HTML报告、Streamlit AppTest、本地HTTP检查", "#FFF7ED", "#EA580C"),
    ]
    x0, x1 = 150, 1550
    y = 150
    for title, detail, fill, outline in levels:
        draw.rounded_rectangle((x0, y, x1, y + 115), radius=18, fill=fill, outline=outline, width=3)
        draw.text((x0 + 40, y + 22), title, font=font, fill=(17, 24, 39))
        draw.text((x0 + 360, y + 29), detail, font=small, fill=(55, 65, 81))
        if y > 150:
            arrow(draw, ((x0 + x1) / 2, y - 36), ((x0 + x1) / 2, y - 8), fill=(100, 116, 139), width=3)
        y += 155
    draw.text((150, 760), "说明：测试体系从底层公式到流程集成逐层验证，目的是保证教学实验结果可追溯、可重复和可解释。", font=small, fill=(75, 85, 99))
    img.save(path)


def make_all_images() -> dict[str, Path]:
    IMG_DIR.mkdir(parents=True, exist_ok=True)
    images = {
        "technical_route": IMG_DIR / "fig_technical_route.png",
        "use_case": IMG_DIR / "fig_use_case.png",
        "architecture": IMG_DIR / "fig_architecture.png",
        "er": IMG_DIR / "fig_er.png",
        "state": IMG_DIR / "fig_state.png",
        "chain": IMG_DIR / "fig_chain.png",
        "inventory_theory": IMG_DIR / "fig_inventory_theory.png",
        "vibe": IMG_DIR / "fig_vibe.png",
        "test": IMG_DIR / "fig_test.png",
    }
    make_flow_image(
        images["technical_route"],
        "技术路线图",
        ["课程需求分析", "教学案例建模", "数据库与状态设计", "模块化功能实现", "测试验证", "报告与导出"],
        "以生产运作实验流程为主线，将工业工程理论转化为可交互的软件功能。",
    )
    make_use_case_image(images["use_case"])
    make_architecture_image(images["architecture"])
    make_er_image(images["er"])
    make_state_image(images["state"])
    make_chain_image(images["chain"])
    make_inventory_theory_image(images["inventory_theory"])
    make_vibe_image(images["vibe"])
    make_test_image(images["test"])
    return images


def setup_document() -> Document:
    doc = Document()
    section = doc.sections[0]
    section.page_width = Cm(21)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.54)
    section.bottom_margin = Cm(2.54)
    section.left_margin = Cm(3.0)
    section.right_margin = Cm(2.6)
    section.header_distance = Cm(1.5)
    section.footer_distance = Cm(1.5)

    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = FONT_SONG
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), FONT_SONG)
    normal._element.rPr.rFonts.set(qn("w:ascii"), FONT_EN)
    normal._element.rPr.rFonts.set(qn("w:hAnsi"), FONT_EN)
    normal.font.size = Pt(12)
    normal.paragraph_format.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    normal.paragraph_format.space_after = Pt(0)

    for name, size, before, after in [("Heading 1", 16, 18, 12), ("Heading 2", 14, 12, 8), ("Heading 3", 12, 8, 4)]:
        style = styles[name]
        style.font.name = FONT_HEI
        style._element.rPr.rFonts.set(qn("w:eastAsia"), FONT_HEI)
        style._element.rPr.rFonts.set(qn("w:ascii"), FONT_EN)
        style._element.rPr.rFonts.set(qn("w:hAnsi"), FONT_EN)
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = RGBColor(0, 0, 0)
        style.paragraph_format.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)

    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = footer.add_run("第 ")
    set_run_font(run, 10.5)
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), "PAGE")
    r = OxmlElement("w:r")
    t = OxmlElement("w:t")
    t.text = "1"
    r.append(t)
    fld.append(r)
    footer._p.append(fld)
    run2 = footer.add_run(" 页")
    set_run_font(run2, 10.5)
    return doc


def add_heading(doc: Document, text: str, level: int):
    p = doc.add_heading(text, level=level)
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    for run in p.runs:
        set_run_font(run, bold=True, font=FONT_HEI)
    return p


def add_para(doc: Document, text: str, first_line: bool = True):
    p = doc.add_paragraph()
    set_paragraph_format(p, first_line=first_line)
    r = p.add_run(text)
    set_run_font(r, size=12)
    return p


def add_center_para(doc: Document, text: str, size=12, bold=False, font=FONT_SONG, after=0):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    p.paragraph_format.space_after = Pt(after)
    r = p.add_run(text)
    set_run_font(r, size=size, bold=bold, font=font)
    return p


def add_code_block(doc: Document, code: str):
    table = doc.add_table(rows=1, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(table)
    cell = table.cell(0, 0)
    set_cell_shading(cell, "F3F4F6")
    p = cell.paragraphs[0]
    p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
    p.paragraph_format.space_after = Pt(0)
    for line in code.strip("\n").splitlines():
        r = p.add_run(line + "\n")
        set_run_font(r, size=9.5, font=FONT_CODE)
    doc.add_paragraph()


def add_formula(doc: Document, formula: str, number: str):
    table = doc.add_table(rows=1, cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    table.columns[0].width = Cm(12.2)
    table.columns[1].width = Cm(2.0)
    for cell in table.rows[0].cells:
        tc_pr = cell._tc.get_or_add_tcPr()
        tc_borders = OxmlElement("w:tcBorders")
        for edge in ("top", "left", "bottom", "right"):
            tag = OxmlElement(f"w:{edge}")
            tag.set(qn("w:val"), "nil")
            tc_borders.append(tag)
        tc_pr.append(tc_borders)
    left, right = table.rows[0].cells
    set_cell_text(left, formula, size=11, align=WD_ALIGN_PARAGRAPH.CENTER)
    set_cell_text(right, f"（{number}）", size=11, align=WD_ALIGN_PARAGRAPH.RIGHT)
    doc.add_paragraph()


def add_table(doc: Document, caption: str, headers: list[str], rows: list[list[str]], widths_cm: list[float] | None = None):
    add_caption(doc, caption)
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    set_table_borders(table)
    for idx, h in enumerate(headers):
        cell = table.rows[0].cells[idx]
        set_cell_shading(cell, "E8EEF5")
        set_cell_text(cell, h, bold=True, size=10.5)
        if widths_cm:
            cell.width = Cm(widths_cm[idx])
    for row in rows:
        cells = table.add_row().cells
        for idx, value in enumerate(row):
            align = WD_ALIGN_PARAGRAPH.LEFT if len(str(value)) > 16 else WD_ALIGN_PARAGRAPH.CENTER
            set_cell_text(cells[idx], str(value), size=10.5, align=align)
            if widths_cm:
                cells[idx].width = Cm(widths_cm[idx])
    doc.add_paragraph()


def add_picture(doc: Document, path: Path, caption: str, width_cm: float = 15.2):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    run.add_picture(str(path), width=Cm(width_cm))
    add_caption(doc, caption)


def add_cover(doc: Document):
    for _ in range(2):
        doc.add_paragraph()
    add_center_para(doc, "工业工程专业综合课程设计报告", size=22, bold=True, font=FONT_HEI, after=24)
    for _ in range(2):
        doc.add_paragraph()
    add_center_para(doc, "课程设计题目名称", size=14, font=FONT_HEI, after=8)
    add_center_para(doc, "《生产运作与控制教学实验平台》的设计与实现", size=18, bold=True, font=FONT_HEI, after=30)
    for _ in range(4):
        doc.add_paragraph()
    meta = [
        ("学生姓名", "________________"),
        ("学    号", "________________"),
        ("指导教师", "________________"),
        ("学生学院", "机械工程学院"),
        ("专    业", "工业工程"),
        ("研究方向", "生产运作与控制教学实验系统开发"),
        ("论文提交时间", "2026年 6月"),
    ]
    for label, value in meta:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
        r1 = p.add_run(f"{label}   ")
        r2 = p.add_run(value)
        set_run_font(r1, size=14, font=FONT_SONG)
        set_run_font(r2, size=14, font=FONT_SONG)
    doc.add_page_break()


def add_abstract(doc: Document):
    add_heading(doc, "摘    要", 1)
    add_para(doc, "本文围绕本科《生产运作与控制》课程中实验教学环节的数字化支持需求，设计并实现了一个面向本地运行的生产运作与控制教学实验平台。平台以“USB桌面小风扇”作为贯穿式案例，将需求预测、生产计划、物料需求、产能分析、库存策略、综合决策和实验报告等教学内容组织为连续的业务流程，使学生能够在同一实验环境中观察上游参数变化对下游结果的影响。与单独讲解公式或孤立计算题相比，该系统更强调生产系统内部的逻辑联系，帮助学生理解预测误差、计划产量、BOM展开、工作中心负荷、安全库存和订货点之间的相互制约。")
    add_para(doc, "系统采用Python、Streamlit、SQLite、pandas、numpy、Plotly、openpyxl和pytest等技术实现。数据库保存正式业务数据，页面会话状态仅用于当前导航、临时输入和草稿内容。系统设计中引入模块状态、版本控制和下游失效机制，将not_started、draft、completed、stale和risk等状态贯穿于实验流程。开发过程中采用了以Codex为辅助工具的vibe coding方式，即通过自然语言描述需求、生成实现草案、人工审阅、运行测试、修正问题并持续迭代。该方式提高了原型推进效率，但系统最终仍以需求判断、代码审查、测试验证和运行检查作为质量控制依据。")
    add_para(doc, "课程设计结果表明，该平台能够较完整地支撑生产运作与控制课程中的典型实验任务。系统不仅实现了预测算法、生产计划计算、BOM递归展开、产能瓶颈识别、EOQ与订货点计算等功能，还提供了实验方案对比、综合冲突识别、Excel数据导出和HTML报告导出功能。通过本次课程设计，进一步加深了对生产运作理论、工业工程系统分析方法和轻量级全栈开发流程的理解。")
    add_para(doc, "关键词：生产运作与控制；教学实验平台；需求预测；物料需求计划；产能分析；库存策略；vibe coding")
    doc.add_page_break()
    add_heading(doc, "Abstract", 1)
    add_para(doc, "This course design focuses on the development of a local teaching experiment platform for the undergraduate course Production Operations and Control. Taking a USB desktop fan as the teaching case, the platform organizes demand forecasting, production planning, material requirements planning, capacity analysis, inventory strategy, comprehensive decision-making and experiment report generation into a continuous workflow. The system is intended to help students observe how upstream decisions affect downstream results and understand the relationship among forecasting, production quantity, BOM explosion, work center load, safety stock and reorder point.")
    add_para(doc, "The platform is implemented with Python, Streamlit, SQLite, pandas, numpy, Plotly, openpyxl and pytest. Formal business data are persisted in SQLite, while session state is only used for navigation and temporary inputs. The design introduces module status, version control and downstream invalidation rules. During development, Codex was used as a vibe coding assistant. Requirements were expressed in natural language, implementation drafts were generated and then reviewed, tested and revised manually. This process supported rapid iteration while keeping human judgement and verification as the basis of quality control.")
    add_para(doc, "The result shows that the platform can support typical experimental tasks in the course. It implements forecasting methods, production planning, BOM explosion, bottleneck identification, EOQ calculation, reorder point calculation, scenario comparison and report export. The work also deepens the understanding of production operations theory, industrial engineering analysis and lightweight full-stack development.")
    add_para(doc, "Key words: Production Operations and Control; teaching experiment platform; demand forecasting; MRP; capacity analysis; inventory strategy; vibe coding")
    doc.add_page_break()


def add_manual_toc(doc: Document):
    add_heading(doc, "目    录", 1)
    toc = [
        "摘    要",
        "Abstract",
        "1 绪论",
        "1.1 研究背景与意义",
        "1.2 课程设计目的",
        "1.3 研究内容与章节安排",
        "2 相关理论与技术基础",
        "2.1 生产运作与控制理论",
        "2.2 工业工程系统分析理论",
        "2.3 软件工程与vibe coding开发方式",
        "3 系统需求分析",
        "4 系统总体设计",
        "5 核心功能设计与实现",
        "6 系统测试与运行结果",
        "7 系统应用价值与课程设计收获",
        "8 总结与展望",
        "致谢",
        "参考文献",
        "附录",
    ]
    for item in toc:
        p = doc.add_paragraph()
        p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
        p.paragraph_format.left_indent = Cm(0.4 if item[0].isdigit() and "." in item[:4] else 0)
        r = p.add_run(item)
        set_run_font(r, size=12)
    doc.add_page_break()
    add_heading(doc, "图表目录", 1)
    figs = [
        "图1.1 技术路线图",
        "图2.1 生产运作实验流程与知识链路图",
        "图2.2 库存控制理论关系图",
        "图2.3 基于Codex的Vibe Coding开发闭环",
        "图3.1 系统用例图",
        "图4.1 系统总体架构图",
        "图4.2 核心数据表关系示意图",
        "图4.3 模块状态流转与下游失效机制",
        "图5.1 综合决策参数影响链",
        "图6.1 测试验证结构",
    ]
    tabs = [
        "表2.1 系统涉及的主要工业工程理论",
        "表3.1 功能需求列表",
        "表4.1 主要数据表说明",
        "表5.1 核心模块功能实现说明",
        "表6.1 测试内容与结果汇总",
    ]
    for item in figs + tabs:
        add_para(doc, item, first_line=False)
    doc.add_page_break()


def add_chapters(doc: Document, images: dict[str, Path]):
    add_heading(doc, "1 绪论", 1)
    add_heading(doc, "1.1 研究背景与意义", 2)
    add_para(doc, "生产运作与控制课程强调从需求、计划、物料、能力和库存等多个角度理解生产系统的运行逻辑。对于本科阶段的学生而言，课程中的公式和概念并不难在形式上记忆，真正的学习困难往往出现在概念之间的联系上。例如，需求预测结果并不是一个孤立数字，它会进一步影响生产计划；生产计划又会通过BOM展开为物料需求，同时也会转化为工艺路线上的工作中心负荷；库存策略中的安全库存和订货点则会影响采购压力与缺货风险。若教学过程只依赖板书公式或单个计算题，学生容易形成局部理解，而较难建立生产系统的整体认识。")
    add_para(doc, "在工业工程实践中，生产系统通常表现为一组相互制约的决策链条。预测偏高会带来库存积压，预测偏低可能导致交付风险；生产计划过于激进会造成产能瓶颈，计划过于保守又可能无法满足需求；采购批量过小会增加订货频率，采购批量过大则会占用库存资金。课程实验平台的价值就在于把这些关系转化为可观察、可计算、可修改的实验对象，使学生能够在反复试算中理解权衡关系。")
    add_para(doc, "本课程设计以教学实验为目标，不追求复杂企业级系统的全部功能，而是围绕课程核心概念建立一套边界清晰、数据可追溯、运行成本低的本地系统。系统以USB桌面小风扇作为案例产品，案例规模适中，物料层级、工艺路线、产能约束和库存参数都较容易被学生理解，同时又足以体现生产运作与控制的典型问题。")
    add_heading(doc, "1.2 课程设计目的", 2)
    add_para(doc, "本课程设计的直接目的，是构建一个可在本地运行的《生产运作与控制》教学实验平台，使学生能够按照实际业务逻辑完成案例概览、需求预测、生产计划、物料需求、产能分析、库存策略、综合决策和实验报告等实验步骤。系统要求正式数据保存到SQLite数据库中，页面状态只保存导航和临时输入，从而避免实验数据只停留在浏览器会话中。")
    add_para(doc, "从教学角度看，系统希望将抽象知识转化为结构化操作。学生在预测模块中选择不同预测方法，并观察误差指标；在生产计划模块中根据正式预测值制定计划，观察库存和缺货；在物料模块中通过BOM递归展开理解毛需求、损耗需求和净需求；在产能模块中把计划产量转化为工作中心工时，识别瓶颈；在库存模块中使用EOQ、安全库存和订货点制定补货方案；最后在综合决策中识别冲突、分析风险并完成实验报告。")
    add_heading(doc, "1.3 研究内容与章节安排", 2)
    add_para(doc, "本文围绕教学实验平台的设计与实现展开。第1章说明研究背景、意义和课程设计目标；第2章阐述生产运作与控制、工业工程和软件工程相关理论；第3章进行系统需求分析；第4章介绍总体架构、数据库和状态机制设计；第5章详细说明核心模块的设计与实现；第6章给出测试设计与运行结果；第7章分析系统应用价值和课程设计收获；第8章总结不足并提出后续改进方向。")
    add_picture(doc, images["technical_route"], "图1.1 技术路线图")

    add_heading(doc, "2 相关理论与技术基础", 1)
    add_heading(doc, "2.1 生产运作与控制理论", 2)
    add_para(doc, "生产运作与控制关注企业如何围绕市场需求组织生产资源，并在成本、交付、质量、库存和能力之间取得相对合理的平衡。本系统覆盖的需求预测、生产计划、物料需求、产能分析和库存策略，正是生产运作课程中最常见的知识链路。需求预测用于估计未来需求水平，主生产计划将预测结果转化为生产数量，BOM和MRP将生产计划转化为物料需求，工艺路线和工作中心能力用于判断计划是否可行，库存策略则进一步回答采购批量和订货时机问题。")
    add_para(doc, "在需求预测方面，系统实现了简单移动平均、加权移动平均、一次指数平滑和线性趋势预测，并计算MAD、MSE、MAPE等误差指标。预测模块不把误差最低作为唯一正确答案，而是要求学生填写选择理由和方法局限，这与实际生产运作管理中的决策逻辑一致。预测方法的适用性不仅取决于历史误差，也取决于需求波动、趋势变化和业务场景。")
    add_para(doc, "需求预测在课本中通常被视为生产计划的起点。预测值本身并不代表订单承诺，而是用于估计未来需求水平的管理输入。移动平均方法适合需求较平稳的场景，其优点是计算简单、受单期异常波动影响较小，但对趋势变化反应较慢；加权移动平均通过提高近期数据权重来增强响应性，但权重设置具有一定主观性；指数平滑通过平滑系数α调节对近期需求的敏感程度，α越大，预测对近期变化越敏感；线性趋势预测则适合需求存在上升或下降趋势的场景。")
    add_formula(doc, "F_t = (D_{t-1}+D_{t-2}+...+D_{t-n}) / n", "2-1")
    add_formula(doc, "F_t = Σ w_i D_{t-i}，且 Σw_i = 1", "2-2")
    add_formula(doc, "F_t = αD_{t-1} + (1-α)F_{t-1}，0 < α < 1", "2-3")
    add_formula(doc, "MAD = Σ|D_t-F_t| / n，MSE = Σ(D_t-F_t)^2 / n", "2-4")
    add_formula(doc, "MAPE = [Σ |(D_t-F_t)/D_t| / n] × 100%", "2-5")
    add_para(doc, "在物料需求方面，BOM回答“生产一个产品需要哪些物料以及数量是多少”，工艺路线则回答“产品需要经过哪些工序以及在哪些工作中心加工”。二者是生产计划向下游展开时的两个不同维度。系统把半成品保留在BOM和毛需求中，同时默认只对外购件和包装材料计算净需求，使学生能够区分结构需求和采购需求。")
    make_flow_image(
        images["technical_route"].parent / "fig_knowledge_chain.png",
        "生产运作实验流程与知识链路图",
        ["需求预测", "生产计划", "BOM/MRP", "产能分析", "库存策略", "综合决策"],
        "每个模块既是上游结果的使用者，也是下游决策的输入来源。",
    )
    add_picture(doc, images["technical_route"].parent / "fig_knowledge_chain.png", "图2.1 生产运作实验流程与知识链路图")
    add_table(doc, "表2.1 系统涉及的主要工业工程理论", ["理论/方法", "在系统中的体现", "教学关注点"], [
        ["需求预测", "多种预测方法与误差指标", "理解预测值如何影响计划"],
        ["主生产计划", "推荐生产量、正常生产、加班生产", "理解库存、缺货和成本权衡"],
        ["BOM与MRP", "多层BOM递归展开、毛需求和净需求", "区分结构用量与采购缺口"],
        ["产能平衡", "工序工时汇总、负荷率、瓶颈识别", "理解产能约束对计划可行性的影响"],
        ["库存控制", "EOQ、安全库存、订货点", "区分订多少和什么时候订"],
        ["综合决策", "冲突识别、风险分析、方案对比", "形成系统性权衡意识"],
    ], widths_cm=[3.3, 6.1, 5.2])
    add_heading(doc, "2.2 工业工程系统分析理论", 2)
    add_para(doc, "工业工程强调从系统角度分析人、机、料、法、环等要素之间的关系。本系统虽然不是面向真实工厂现场的排产系统，但它在教学上保留了工业工程分析的核心思路，即先建立对象模型，再分析流程关系，随后通过数据计算识别约束和风险。学生在实验中并不是简单填写答案，而是在一个相互关联的生产系统中不断检查计划是否合理。")
    add_para(doc, "系统中的产能模块体现了瓶颈分析思想。计划生产量先转化为各工序的标准工时，再按工作中心进行汇总，计算正常可用能力、能力差额和负荷率。负荷率最高的工作中心被标记为瓶颈，学生需要进一步判断是否通过加班、临时能力、效率提升或降低产量等方式调整。这样的过程有助于学生理解能力不是一个抽象常数，而是与工艺路线、利用率、效率和生产数量共同相关。")
    add_para(doc, "主生产计划在生产管理教材中通常承担承上启下的作用。它把预测需求、期初库存和目标期末库存转化为计划生产量，并进一步引出能力需求和物料需求。本系统采用单周期教学模型，重点突出计划量与库存、缺货和成本之间的关系。计划量过低会降低生产成本但增加缺货风险，计划量过高则可能增加期末库存和持有成本；当正常生产能力不足时，加班生产能够弥补交付缺口，但会提高单位生产成本。")
    add_formula(doc, "P = max(0, F + I_target - I_begin)", "2-6")
    add_formula(doc, "A = I_begin + P", "2-7")
    add_formula(doc, "I_end = max(0, A - F)，S = max(0, F - A)", "2-8")
    add_formula(doc, "C_total = C_regular + C_overtime + C_holding + C_shortage", "2-9")
    add_para(doc, "物料需求计划的核心是将独立需求转化为相关需求。成品需求属于独立需求，零部件需求通常由成品计划和BOM结构决定，因此属于相关需求。对于多层BOM，某一底层物料的最终单台用量等于沿父子路径逐层用量的乘积；如果同一物料通过多条路径出现，则需要累计其用量。考虑损耗率后，毛需求需要向上修正；再结合现有库存、在途数量和安全库存，才能得到真正需要补充的净需求。")
    add_formula(doc, "q_final = ∏ q_i", "2-10")
    add_formula(doc, "GR = P × q_final", "2-11")
    add_formula(doc, "AGR = ceil[GR / (1 - loss_rate)]", "2-12")
    add_formula(doc, "NR = max(0, AGR + SS - OH - IT)", "2-13")
    add_para(doc, "产能分析的理论基础是把生产计划转化为资源负荷。工序需求工时由计划生产量和单台标准工时决定，同一工作中心上的多道工序需要汇总。正常可用能力并不等同于理论工时，还需要考虑设备利用率和效率。若需求工时超过可用能力，说明计划存在产能约束；若负荷率接近100%，即使没有超载，也可能缺乏对需求波动或设备异常的缓冲。")
    add_formula(doc, "H_i = P × t_i / 60", "2-14")
    add_formula(doc, "H_wc = ΣH_i", "2-15")
    add_formula(doc, "Cap = H_theoretical × U × E", "2-16")
    add_formula(doc, "LoadRate = H_wc / Cap × 100%", "2-17")
    add_formula(doc, "Bottleneck = argmax(LoadRate_wc)", "2-18")
    add_heading(doc, "2.3 软件工程与vibe coding开发方式", 2)
    add_para(doc, "库存控制理论进一步补充了生产计划与采购决策之间的联系。经济订货批量EOQ以年度需求、单次订货成本和单位年持有成本为基础，寻找订货成本与持有成本之间的平衡点。EOQ并不等同于本期净需求，因为EOQ面向年度重复订货的成本平衡，而净需求面向当前周期的物料缺口。安全库存用于应对需求波动和提前期内的不确定性，服务水平越高，标准正态分位值Z越大，安全库存也越高。订货点则把提前期需求和安全库存结合起来，用于判断何时触发补货。")
    add_formula(doc, "EOQ = sqrt(2DS / H)", "2-19")
    add_formula(doc, "N = D / Q，T = 工作日 / N", "2-20")
    add_formula(doc, "C_order = (D / Q) × S", "2-21")
    add_formula(doc, "C_hold = (Q / 2) × H", "2-22")
    add_formula(doc, "SS = ceil(Z × σ_d × sqrt(L))", "2-23")
    add_formula(doc, "ROP = ceil(d × L + SS)", "2-24")
    add_para(doc, "其中，D表示年需求量，S表示单次订货成本，H表示单位年持有成本，Q表示订货批量，Z表示服务水平对应的标准正态分位值，σ_d表示日需求标准差，L表示采购提前期，d表示日均需求。通过这些公式，学生可以看到库存策略并不是简单补足缺口，而是在订货成本、库存持有成本和缺货风险之间进行平衡。")
    add_picture(doc, images["inventory_theory"], "图2.2 库存控制理论关系图")
    add_para(doc, "本系统采用轻量级全栈技术路线。Streamlit负责页面展示和交互，SQLite负责正式业务数据持久化，pandas和numpy用于数据处理，Plotly用于图表展示，openpyxl用于Excel导出，pytest用于自动化测试。与引入复杂Web框架相比，这一技术组合更适合本地教学实验系统，能够在较低部署成本下完成多页面交互、数据存储和计算验证。")
    add_para(doc, "开发过程中使用了Codex进行vibe coding。这里的vibe coding不是简单地把任务交给工具完成，而是以自然语言描述功能目标、业务规则和约束条件，由Codex生成实现草案，再通过人工审阅、运行测试和页面检查持续修正。该过程更接近一种意图驱动的迭代开发方式：先描述业务意图，再让代码逐步贴近意图。开发者仍然需要决定数据结构是否合理、服务层和页面层边界是否清楚、测试是否覆盖关键风险，以及最终运行结果是否符合课程设计目标。")
    add_para(doc, "在本项目中，Codex主要用于根据模块需求生成服务层、页面层和测试代码，并在测试失败时辅助定位问题。例如，当物料模块需要BOM递归展开时，开发过程先明确多层BOM、循环引用、重复父子关系和损耗率计算等规则，再生成独立的material_service.py；当库存策略模块实现EOQ和安全库存时，则把计算公式写入纯函数并用测试验证边界条件。通过这种方式，vibe coding提高了功能迭代速度，但项目质量仍依赖明确需求、模块化设计和测试验证。")
    add_picture(doc, images["vibe"], "图2.3 基于Codex的Vibe Coding开发闭环")

    add_heading(doc, "3 系统需求分析", 1)
    add_heading(doc, "3.1 教学场景与用户需求", 2)
    add_para(doc, "系统的主要使用者是学习《生产运作与控制》课程的本科学生。学生在实验中需要根据预置案例完成一套连续的分析过程，并最终形成实验报告。系统不设置登录和权限系统，原因在于本课程设计强调本地实验环境和个人学习过程，复杂的身份管理并不是当前阶段的核心需求。教师可以通过演示数据或导出的Excel与HTML报告检查学生实验结果。")
    add_para(doc, "从用户任务看，学生需要先创建或选择实验方案，然后按照模块顺序完成分析。每个模块都应当允许学生进行草稿输入和敏感性分析，但只有正式提交的结果才进入数据库并参与下游计算。这一需求决定了系统必须区分草稿值、模拟值和正式值，并在上游正式结果变化时提醒下游结果失效。")
    add_picture(doc, images["use_case"], "图3.1 系统用例图")
    add_heading(doc, "3.2 功能需求分析", 2)
    add_para(doc, "系统功能围绕生产运作实验流程组织。实验管理模块负责创建、复制、重命名和软删除方案；案例概览模块负责展示产品、BOM、工艺路线和历史需求；需求预测模块支持多种预测方法和误差比较；生产计划模块将正式预测值转化为生产计划，并计算库存、缺货和成本；物料模块展开BOM并计算毛需求、损耗需求和净需求；产能模块计算工作中心负荷并识别瓶颈；库存模块计算EOQ、安全库存和订货点；综合决策模块识别冲突并支持方案对比；实验报告模块完成章节生成、编辑和导出。")
    add_table(doc, "表3.1 功能需求列表", ["模块", "主要功能", "正式结果"], [
        ["实验管理", "创建、复制、重命名、软删除方案", "实验方案与基础数据"],
        ["需求预测", "预测方法运行、误差比较、正式采用预测值", "forecast_runs"],
        ["生产计划", "推荐产量、预设方案、自定义方案", "production_plans"],
        ["物料需求", "BOM展开、毛需求、净需求、敏感性分析", "material_requirements"],
        ["产能分析", "工艺路线、负荷率、瓶颈、调整方案", "capacity_results"],
        ["库存策略", "EOQ、安全库存、订货点、补货方案", "inventory_strategies"],
        ["综合决策", "冲突识别、风险说明、方案对比", "decision_summaries"],
        ["实验报告", "章节编辑、完成度、Excel和HTML导出", "report_sections"],
    ], widths_cm=[2.7, 8.0, 4.0])
    add_heading(doc, "3.3 非功能需求分析", 2)
    add_para(doc, "系统的非功能需求主要体现在本地可运行、数据可追溯、结构可维护和结果可验证四个方面。本地可运行要求系统不依赖云服务和远程数据库，学生只需安装依赖并运行Streamlit即可使用。数据可追溯要求正式业务数据保存到SQLite数据库，不能只保存在会话状态中。结构可维护要求业务计算不能直接堆叠在页面文件中，而应通过service层实现。结果可验证则要求关键算法和状态机制具备自动化测试。")
    add_para(doc, "这些非功能需求对系统实现产生了直接约束。数据库访问采用参数化SQL并开启foreign_keys；路径使用pathlib；页面文件主要负责输入、展示和调用服务；测试覆盖数据库初始化、事务回滚、预测算法、生产计划、BOM展开、产能瓶颈、库存策略、综合决策和报告导出。")

    add_heading(doc, "4 系统总体设计", 1)
    add_heading(doc, "4.1 系统总体架构", 2)
    add_para(doc, "系统采用分层结构。表示层由Streamlit多页面应用构成，负责导航、表单、图表和下载按钮；服务层封装业务计算和正式提交逻辑；数据访问层封装实验方案管理和基础数据读取；数据层使用SQLite保存案例模板、实验方案、正式结果和报告章节。这样的设计使页面代码保持相对简洁，也便于对预测、生产、物料、产能和库存等模块进行独立测试。")
    add_picture(doc, images["architecture"], "图4.1 系统总体架构图")
    add_heading(doc, "4.2 数据库设计", 2)
    add_para(doc, "数据库设计围绕实验方案展开。每个scenario代表一个学生实验方案，方案创建时从USB桌面小风扇模板复制基础物料、BOM、工作中心、工艺路线、历史需求和库存余额。后续各模块的正式结果都通过scenario_id关联到同一实验方案下。由于基础案例不能直接参与实验计算，模板数据复制时需要重新映射物料主键、BOM父子关系和工艺路线工作中心。")
    add_picture(doc, images["er"], "图4.2 核心数据表关系示意图")
    add_table(doc, "表4.1 主要数据表说明", ["数据表", "作用", "说明"], [
        ["scenarios", "实验方案", "保存方案名称、类型、周期和状态"],
        ["items / bom_lines", "物料与BOM", "描述产品结构和物料属性"],
        ["routing_operations", "工艺路线", "描述工序、顺序、工作中心和标准工时"],
        ["forecast_runs", "预测结果", "保存方法、误差、正式采用预测值"],
        ["production_plans", "生产计划", "保存计划产量、库存、缺货和成本"],
        ["material_requirements", "物料需求", "保存毛需求、净需求和物料状态"],
        ["capacity_results", "产能结果", "保存工作中心负荷和瓶颈状态"],
        ["inventory_strategies", "库存策略", "保存EOQ、安全库存、订货点和订购量"],
        ["decision_summaries", "综合决策", "保存冲突、风险和最终方案说明"],
        ["report_sections", "报告章节", "保存自动生成内容和学生补充内容"],
    ], widths_cm=[4.0, 4.0, 6.4])
    add_heading(doc, "4.3 状态、版本与下游失效机制", 2)
    add_para(doc, "系统将每个实验模块划分为not_started、draft、completed、stale和risk五种状态。not_started表示尚未开始，draft表示已有临时输入但没有形成正式结果，completed表示正式结果已经确认，stale表示上游正式结果变化导致当前结果需要重新计算，risk表示结果可以保留但存在明显风险。状态机制的重点在于避免学生静默使用旧结果。")
    add_para(doc, "正式提交时，系统会比较本次提交快照和上一正式快照。如果结果没有变化，则不重复增加版本；如果结果发生变化，则模块版本加一，并按依赖关系将已经有正式结果的下游模块标记为stale。这样既避免了每次输入变化都触发下游失效，也保证了正式结果链条的一致性。")
    add_picture(doc, images["state"], "图4.3 模块状态流转与下游失效机制")
    add_heading(doc, "4.4 Vibe Coding在系统设计中的应用", 2)
    add_para(doc, "本课程设计在开发过程中使用Codex进行vibe coding。具体做法是先把每轮开发目标写成较完整的自然语言需求，包括新增数据表、计算公式、页面交互、正式提交规则和测试要求；随后由Codex基于现有项目结构生成代码修改方案，并直接修改项目文件。每一轮修改后都运行pytest、导入检查和Streamlit启动检查，发现错误后继续修正。")
    add_para(doc, "这种开发方式对本项目较为适用，原因在于系统模块之间规则清楚、输入输出明确，并且可以通过自动化测试验证。Codex在生成代码时能够帮助保持相似模块的结构一致，例如forecast_service、production_service、material_service、capacity_service和inventory_service都采用了纯函数计算加服务类提交的组织方式。但是，vibe coding并不意味着弱化工程判断。数据库字段是否合理、页面是否符合教学逻辑、正式值和模拟值是否分离、下游失效是否符合业务规则，仍然需要人工逐项判断。")

    add_heading(doc, "5 核心功能设计与实现", 1)
    add_heading(doc, "5.1 实验方案管理与案例数据复制", 2)
    add_para(doc, "实验方案管理模块是整个系统的数据入口。学生点击“使用此案例”后，系统会创建新的scenario，并把模板中的物料、BOM、工作中心、工艺路线、历史需求和库存余额复制到该方案下。由于复制过程涉及多个表和主键映射，系统将其放在数据库事务中执行，任何一步失败都会回滚。")
    add_para(doc, "方案复制功能也遵循类似原则。复制已有实验方案时，只复制基础数据，不复制后续正式计算结果。复制后的模块状态恢复为案例概览已完成，其余模块未开始。这一设计使学生能够基于同一基础案例建立不同决策方案，并在“我的实验”页面进行对比。")
    add_heading(doc, "5.2 需求预测模块", 2)
    add_para(doc, "需求预测模块提供四类方法：简单移动平均、加权移动平均、一次指数平滑和线性趋势预测。系统要求学生至少运行两种不同方法，并在方法对比后选择一个正式预测结果。预测结果不仅包含下一期预测值，还保存MAD、MSE和MAPE等误差指标。实际值为0时，MAPE计算会跳过该期，以避免除零问题。")
    add_para(doc, "预测模块的教学重点不是让学生机械选择误差最低的方法，而是让学生理解模型误差和业务判断之间的关系。因此页面在预测决策阶段要求填写选择理由和方法局限。如果学生使用人工调整值，还必须填写调整原因。正式提交后，预测模块版本变化会使生产计划、物料、产能、库存、综合决策和报告等下游结果失效。")
    add_code_block(doc, """
def calculate_error_metrics(actual_values, predicted_values):
    valid_errors = []
    percentage_errors = []
    for actual, predicted in zip(actual_values, predicted_values):
        if predicted is None:
            continue
        error = actual - predicted
        valid_errors.append(error)
        if actual != 0:
            percentage_errors.append(abs(error / actual))
    mad = mean(abs(error) for error in valid_errors)
    mse = mean(error ** 2 for error in valid_errors)
    mape = mean(percentage_errors) * 100
    return {\"mad\": mad, \"mse\": mse, \"mape\": mape}
""")
    add_heading(doc, "5.3 生产计划模块", 2)
    add_para(doc, "生产计划模块以正式预测值为输入，计算推荐生产量并生成多种计划方案。推荐生产量等于预测需求加目标期末库存再减期初库存，若结果小于0则取0。系统提供满足目标库存、只使用正常能力、提前备货和自定义方案，学生可以比较正常生产量、加班量、期末库存、缺货量和总成本。")
    add_para(doc, "该模块体现了生产计划中的成本与交付权衡。使用加班可以提高交付能力，但会增加加班成本；减少生产可以降低短期成本，但可能造成缺货或目标库存不足；提前备货可以缓解后续压力，但可能形成库存占用。系统没有把某一方案设为唯一答案，而是要求学生填写选择理由和主要风险。")
    add_heading(doc, "5.4 物料需求模块", 2)
    add_para(doc, "物料需求模块以正式生产计划为输入，首先递归展开BOM，计算每种物料的最终单台用量。系统支持多层BOM和多路径累计，并检测循环引用、重复父子关系和无效用量。基础毛需求等于计划生产量乘以最终单台用量，调整后毛需求进一步考虑损耗率，净需求则在调整后毛需求的基础上加入安全库存并扣减现有库存和在途数量。")
    add_para(doc, "这一模块的教学价值在于区分毛需求与净需求。毛需求主要来源于产品结构和生产数量，反映理论消耗；净需求则进一步考虑库存状态和安全库存，反映当前需要补充的数量。系统在页面中提供完整计算过程和敏感性分析，使学生能够观察损耗率、安全库存、在途数量和生产数量变化对净需求的影响。")
    add_code_block(doc, """
def explode_bom(root_product_id, bom_lines):
    results_by_item = {}
    def visit(parent_id, multiplier, path):
        if parent_id in path:
            raise ValueError(\"BOM存在循环引用\")
        for line in children_by_parent.get(parent_id, []):
            child_id = line[\"child_item_id\"]
            usage = multiplier * line[\"quantity_per\"]
            results_by_item[child_id] += usage
            visit(child_id, usage, (*path, parent_id))
    visit(root_product_id, 1.0, tuple())
    return results_by_item
""")
    add_heading(doc, "5.5 产能分析模块", 2)
    add_para(doc, "产能分析模块以正式生产计划和工艺路线为基础，把计划生产数量转化为各工序需求工时。同一工作中心的多道工序需求会被汇总，随后与工作中心正常可用能力进行比较。正常可用能力由理论工时、利用率和效率共同决定。系统计算能力差额、负荷率和负荷状态，并将负荷率最高的工作中心标记为瓶颈。")
    add_para(doc, "当瓶颈出现后，系统支持加班、临时能力、提高利用率、提高效率、降低生产数量和组合调整等方案。降低生产数量不会直接修改正式生产计划，而是提示学生返回生产计划模块调整。这样的设计有助于学生理解局部模拟和正式决策之间的区别。")
    add_heading(doc, "5.6 库存策略模块", 2)
    add_para(doc, "库存策略模块以直流电机这一关键物料为默认分析对象。系统从物料需求模块读取本期净需求，并结合年需求量、单次订货成本、单位年持有成本、包装数量、日均需求、日需求标准差和采购提前期等参数，计算EOQ、安全库存和订货点。EOQ回答“订多少”，订货点回答“什么时候订”，两者共同构成库存补货策略。")
    add_para(doc, "安全库存使用服务水平对应的Z值计算，服务水平越高，Z值越大，安全库存越高，持有成本也会随之增加。系统支持90%、95%、97.5%、99%和自定义服务水平，并展示服务水平变化对安全库存的影响。补货方案包括净需求包装方案、EOQ向下包装方案、EOQ向上包装方案和自定义方案。若正式订购量低于净需求，系统会提示严重冲突，默认不允许提交，除非学生明确接受物料缺口并填写理由。")
    add_code_block(doc, """
def calculate_eoq(D, S, H):
    if D < 0:
        raise ValueError(\"年需求量必须大于等于0\")
    if S < 0:
        raise ValueError(\"单次订货成本必须大于等于0\")
    if H <= 0:
        raise ValueError(\"单位年持有成本必须大于0\")
    return sqrt(2 * D * S / H) if D and S else 0
""")
    add_heading(doc, "5.7 综合决策、方案对比与报告导出", 2)
    add_para(doc, "综合决策模块汇总正式预测值、正式生产量、期末库存、缺货量、物料净需求、关键物料、瓶颈工作中心、调整后最大负荷率、产能调整成本、EOQ、安全库存、订货点和正式订购数量。系统根据规则识别冲突，例如正式订购量低于关键物料净需求、调整后最高负荷率大于100%、上游模块为stale、库存策略缺失等。严重冲突会阻止综合决策完成，风险提示则要求学生在最终方案中说明。")
    add_para(doc, "方案对比功能允许选择2到4个实验方案，从预测方法、正式预测值、MAPE、计划生产量、加班量、缺货量、最大负荷率、EOQ、订货点、正式订购量和风险数量等维度进行比较。报告模块则根据各模块正式结果生成章节内容，并允许学生继续补充文字。导出功能使用BytesIO在内存中生成Excel和HTML报告，避免创建大量临时文件。")
    add_picture(doc, images["chain"], "图5.1 综合决策参数影响链")
    add_table(doc, "表5.1 核心模块功能实现说明", ["模块", "核心输入", "核心输出", "教学作用"], [
        ["需求预测", "历史需求", "正式预测值、误差指标", "理解预测对计划的影响"],
        ["生产计划", "正式预测值、库存目标", "计划产量、库存、成本", "理解成本与交付权衡"],
        ["物料需求", "计划产量、BOM、库存", "毛需求、净需求", "理解BOM和MRP逻辑"],
        ["产能分析", "计划产量、工艺路线", "负荷率、瓶颈、调整方案", "理解产能约束"],
        ["库存策略", "净需求、成本、服务水平", "EOQ、安全库存、订货点", "理解补货批量和时机"],
        ["综合决策", "全部正式结果", "冲突、风险、方案评价", "形成系统性决策"],
    ], widths_cm=[2.8, 4.0, 4.0, 4.0])

    add_heading(doc, "6 系统测试与运行结果", 1)
    add_heading(doc, "6.1 测试设计", 2)
    add_para(doc, "系统测试采用pytest进行自动化验证。测试内容覆盖数据库初始化、基础案例复制、预测算法、生产计划计算、BOM展开、物料需求、产能分析、库存策略、综合决策和报告导出。测试不是只验证函数能否运行，而是围绕课程实验中的关键规则设置断言，例如BOM循环检测、损耗率向上取整、负荷率状态边界、服务水平变化对安全库存的影响，以及正式订购量低于净需求时的冲突识别。")
    add_picture(doc, images["test"], "图6.1 测试验证结构")
    add_table(doc, "表6.1 测试内容与结果汇总", ["测试类别", "主要内容", "结果"], [
        ["数据库测试", "初始化幂等、模板不重复、事务回滚、软删除", "通过"],
        ["预测测试", "移动平均、加权移动平均、指数平滑、线性趋势、误差指标", "通过"],
        ["生产计划测试", "推荐生产量、缺货、能力限制、成本计算", "通过"],
        ["物料需求测试", "多层BOM、循环检测、损耗率、净需求、正式提交", "通过"],
        ["产能分析测试", "工时汇总、零能力、状态边界、瓶颈和调整", "通过"],
        ["库存策略测试", "EOQ、安全库存、订货点、包装倍数和冲突", "通过"],
        ["综合报告测试", "冲突识别、方案对比、完成度、Excel和HTML", "通过"],
    ], widths_cm=[3.0, 8.2, 3.0])
    add_heading(doc, "6.2 运行结果分析", 2)
    add_para(doc, "系统最终运行检查包括单元测试、代码编译检查、数据库初始化导入检查、Streamlit AppTest和本地HTTP启动检查。当前测试套件共89项测试全部通过，本地Streamlit启动能够返回HTTP 200。测试结果说明系统核心计算逻辑、数据表初始化和页面入口在当前环境下可以正常运行。")
    add_para(doc, "从运行过程看，系统较好地体现了“正式提交才影响下游”的设计原则。学生可以在页面中进行草稿输入和敏感性分析，但只有在正式提交后，系统才会保存结果、更新模块版本并检查下游状态。这样的机制减少了误操作带来的数据混乱，也使实验过程更接近真实生产管理中的版本确认和变更控制。")

    add_heading(doc, "7 系统应用价值与课程设计收获", 1)
    add_heading(doc, "7.1 教学应用价值", 2)
    add_para(doc, "本系统的教学价值主要体现在三个方面。首先，它把生产运作与控制的知识点组织成连续流程，使学生能够看到预测、计划、物料、产能和库存之间的因果关系。其次，它通过正式值、草稿值和模拟值的区分，让学生理解实验结论不能建立在随意变化的临时数据上。最后，它通过冲突识别和风险提示引导学生从单项最优转向综合权衡。")
    add_para(doc, "对于课堂教学而言，该系统可以作为课程实验平台，也可以作为教师讲解案例时的演示工具。教师可以围绕同一USB桌面小风扇案例，让学生比较不同预测方法、不同生产计划、不同库存服务水平和不同产能调整方案，从而形成多方案对比。")
    add_heading(doc, "7.2 工业工程能力培养", 2)
    add_para(doc, "工业工程能力不仅体现为会计算公式，也体现为能够分析系统、识别约束并提出相对合理的改进方向。本系统要求学生在每个模块填写理由、风险和方法局限，这种设计有助于训练分析表达能力。学生需要说明为什么EOQ不等于本期净需求，为什么服务水平变化会影响安全库存，为什么产能瓶颈会制约生产计划，为什么某些风险不一定阻止方案完成但仍需要被记录。")
    add_para(doc, "在课程设计过程中，对生产运作理论的理解也从公式层面进一步扩展到系统层面。需求预测不再只是求平均数，生产计划不再只是算产量，BOM不再只是结构表，库存策略也不再只是套用EOQ公式。每个模块都需要放在上下游关系中理解，这正是工业工程系统观的重要体现。")
    add_heading(doc, "7.3 软件开发与vibe coding收获", 2)
    add_para(doc, "从软件开发角度看，本课程设计加深了对Python轻量级全栈开发的理解。Streamlit适合快速构建数据交互界面，SQLite适合本地教学系统的数据持久化，pandas和Plotly适合处理表格与图表，pytest则为持续迭代提供了稳定反馈。项目开发过程中，服务层、页面层和数据层逐渐形成清晰边界，这比单纯实现页面功能更有价值。")
    add_para(doc, "使用Codex进行vibe coding的收获在于，它能够把自然语言需求快速转化为代码草案，并在测试反馈下不断修正。但这个过程也表明，辅助编程工具不能替代需求理解和工程判断。每一轮功能实现都需要明确哪些数据应保存到数据库、哪些内容只能作为会话临时状态、哪些规则必须通过测试验证、哪些页面交互符合教学逻辑。vibe coding更像是一种提高迭代速度的协作方式，而不是省略设计和验证的理由。")

    add_heading(doc, "8 总结与展望", 1)
    add_heading(doc, "8.1 课程设计总结", 2)
    add_para(doc, "本文设计并实现了一个面向《生产运作与控制》课程的本地教学实验平台。系统以USB桌面小风扇为案例，完成了从案例概览到实验报告的完整流程，覆盖需求预测、生产计划、物料需求、产能分析、库存策略、综合决策和方案对比等功能。平台采用SQLite保存正式业务数据，采用状态和版本机制维护实验结果的一致性，并通过自动化测试验证核心业务规则。")
    add_para(doc, "从课程设计目标看，系统较好地服务于“理解生产运作各模块之间联系”的教学需求。它不是把每个公式孤立呈现，而是让学生在一个连续实验流程中观察参数变化的影响。通过正式提交、下游失效和冲突识别等机制，系统也引导学生关注数据版本和决策一致性。")
    add_heading(doc, "8.2 不足与展望", 2)
    add_para(doc, "当前系统仍有进一步完善空间。首先，案例数量较少，后续可以增加多产品、多工序或多周期案例，使实验更接近复杂生产场景。其次，报告中的图表导出仍可以增强，例如将Plotly图表自动转为图片嵌入HTML或Word报告。再次，系统可以增加教师评分模块和实验数据批量汇总功能，方便课程管理。最后，未来也可以加入更完善的权重评分模型，让学生根据成本、交付、库存和产能设置权重，形成更细致的方案评价。")
    add_para(doc, "总体而言，本课程设计完成了一个结构较完整、逻辑较清晰、能够本地运行的教学实验平台。通过该项目，生产运作理论、工业工程分析方法和软件系统开发过程得到了结合，也为后续课程实验数字化建设提供了一个可继续扩展的基础。")

    add_heading(doc, "致    谢", 1)
    add_para(doc, "本课程设计在完成过程中得到了课程学习内容和项目开发实践的共同支持。通过对生产运作与控制相关理论的复习、对教学实验流程的梳理以及对软件功能的逐步实现，本文最终形成了较为完整的系统设计与实现报告。在此感谢课程教学提供的理论基础，也感谢开发过程中所使用的开源工具和辅助编程工具对项目实现带来的帮助。")

    add_heading(doc, "参考文献", 1)
    refs = [
        "[1] 陈荣秋, 马士华. 生产运作管理[M]. 北京: 机械工业出版社.",
        "[2] 易树平, 郭伏. 基础工业工程[M]. 北京: 机械工业出版社.",
        "[3] William J. Stevenson. Operations Management[M]. McGraw-Hill Education.",
        "[4] Nahmias S., Olsen T. Production and Operations Analysis[M]. Waveland Press.",
        "[5] Streamlit Documentation. https://docs.streamlit.io/",
        "[6] Python Software Foundation. Python Documentation. https://docs.python.org/",
        "[7] SQLite Documentation. https://www.sqlite.org/docs.html",
        "[8] OpenAI Codex Documentation and product guidance.",
    ]
    for ref in refs:
        add_para(doc, ref, first_line=False)

    add_heading(doc, "附录A 代表性代码片段", 1)
    add_para(doc, "以下代码片段展示了系统中较具有代表性的正式提交与下游失效机制。该机制用于保证上游正式结果变化后，下游已经完成的正式结果不会被静默继续使用。")
    add_code_block(doc, """
def complete_module(scenario_id, module_code, upstream_snapshot, risk_message=None):
    snapshot_json = dumps_json(upstream_snapshot)
    current = get_module_state(scenario_id, module_code)
    changed = snapshot_json != current[\"upstream_snapshot_json\"]
    next_version = current[\"version\"] + 1 if changed else current[\"version\"]
    update_module_state(module_code, next_version, snapshot_json, risk_message)
    if changed:
        invalidate_downstream(scenario_id, module_code, \"正式结果已更新\")
    return changed
""")
    add_heading(doc, "附录B 系统运行与测试命令", 1)
    add_code_block(doc, """
py -m streamlit run app.py
py -m pytest
py -c \"from src.seed import initialize_database; initialize_database(); import app\"
""")


def build_doc():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    images = make_all_images()
    doc = setup_document()
    add_cover(doc)
    add_abstract(doc)
    add_manual_toc(doc)
    add_chapters(doc, images)
    doc.save(DOCX_PATH)
    return DOCX_PATH


if __name__ == "__main__":
    print(build_doc())
