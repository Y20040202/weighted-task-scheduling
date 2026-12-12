"""把 Markdown 报告转换为 Word（支持标题、段落、列表、代码块、表格、图片与行内加粗/代码）。"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "报告_任务调度与结果核验.md"
OUTPUT = ROOT / "报告_任务调度与结果核验.docx"

BODY_FONT = "宋体"
HEAD_FONT = "黑体"
CODE_FONT = "Consolas"
BODY_SIZE = 12.0
IMAGE_WIDTH_CM = 12.8
INLINE = re.compile(r"(\*\*.+?\*\*|`[^`]+`)")


def style_run(run, font=BODY_FONT, size=BODY_SIZE, bold=False, color=None):
    run.font.name = font
    run.font.size = Pt(size)
    run.font.bold = bold
    run._element.rPr.rFonts.set(qn("w:eastAsia"), font)
    run.font.color.rgb = color or RGBColor(0, 0, 0)


def add_inline(paragraph, text, size=BODY_SIZE):
    """处理 **加粗** 与 `代码`。"""
    for piece in INLINE.split(text):
        if not piece:
            continue
        if piece.startswith("**") and piece.endswith("**"):
            style_run(paragraph.add_run(piece[2:-2]), size=size, bold=True)
        elif piece.startswith("`") and piece.endswith("`"):
            style_run(paragraph.add_run(piece[1:-1]), font=CODE_FONT, size=size - 1.2)
        else:
            style_run(paragraph.add_run(piece), size=size)


def shade(cell, fill):
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    cell._tc.get_or_add_tcPr().append(shd)


def display_width(text):
    """中文按 2 个字符宽度计算，用于按内容分配列宽。"""
    return sum(2 if ord(ch) > 127 else 1 for ch in text.replace("**", "").replace("`", ""))


def set_widths(table, rows, total_cm=15.4, min_cm=1.5):
    cols = len(rows[0])
    weights = []
    for index in range(cols):
        longest = max(display_width(row[index]) for row in rows if index < len(row))
        weights.append(max(longest, 4))
    total = sum(weights)
    widths = [max(min_cm, total_cm * weight / total) for weight in weights]
    scale = total_cm / sum(widths)
    widths = [width * scale for width in widths]

    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    table._tbl.tblPr.append(layout)

    margins = OxmlElement("w:tblCellMar")
    for side in ("left", "right"):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), "60")
        node.set(qn("w:type"), "dxa")
        margins.append(node)
    table._tbl.tblPr.append(margins)

    for row in table.rows:
        for index, width in enumerate(widths):
            if index < len(row.cells):
                row.cells[index].width = Cm(width)
    for index, width in enumerate(widths):
        table.columns[index].width = Cm(width)


def add_table(doc, rows, font_size=8.2):
    cols = max(len(row) for row in rows)
    rows = [row + [""] * (cols - len(row)) for row in rows]
    table = doc.add_table(rows=1, cols=cols)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False

    header = table.rows[0]
    tr_pr = header._tr.get_or_add_trPr()
    tr_pr.append(OxmlElement("w:cantSplit"))
    repeat = OxmlElement("w:tblHeader")
    repeat.set(qn("w:val"), "true")
    tr_pr.append(repeat)

    for cell, text in zip(header.cells, rows[0]):
        cell.text = ""
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(1)
        p.paragraph_format.space_before = Pt(1)
        add_inline(p, text, size=font_size)
        for run in p.runs:
            run.font.bold = True
            run.font.color.rgb = RGBColor(255, 255, 255)
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        shade(cell, "1F4E79")

    for index, row in enumerate(rows[1:]):
        table_row = table.add_row()
        table_row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        cells = table_row.cells
        for column, (cell, text) in enumerate(zip(cells, row)):
            cell.text = ""
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(1)
            p.paragraph_format.space_before = Pt(1)
            right = column > 0 and bool(re.fullmatch(r"[\d\s.,%]+", text)) and any(ch.isdigit() for ch in text)
            p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if right else WD_ALIGN_PARAGRAPH.LEFT
            add_inline(p, text, size=font_size)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            if index % 2:
                shade(cell, "F2F6FA")
            if index < len(rows) - 2:            # 让表格整体尽量不跨页
                for paragraph in cell.paragraphs:
                    paragraph.paragraph_format.keep_with_next = True

    set_widths(table, rows)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def add_image(doc, path, caption):
    paragraph = doc.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.space_before = Pt(4)
    paragraph.paragraph_format.space_after = Pt(2)
    run = paragraph.add_run()
    run.add_picture(str(path), width=Cm(IMAGE_WIDTH_CM))
    cap = doc.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap.paragraph_format.space_after = Pt(8)
    style_run(cap.add_run(caption), size=9, color=RGBColor(0x40, 0x40, 0x40))


def add_heading(doc, text, level):
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(9 if level == 1 else 6)
    paragraph.paragraph_format.space_after = Pt(3)
    paragraph.paragraph_format.keep_with_next = True
    style_run(paragraph.add_run(text), font=HEAD_FONT, size=14 if level == 1 else 12, bold=True)
    return paragraph


def add_footer(section):
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    style_run(footer.add_run("带收益的区间调度课程项目　　第 "), size=8)
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), "PAGE")
    footer._p.append(field)
    style_run(footer.add_run(" 页"), size=8)


def main() -> int:
    if not SOURCE.is_file():
        print(f"缺少报告源文件：{SOURCE}", file=sys.stderr)
        return 1

    doc = Document()
    normal = doc.styles["Normal"]
    normal.font.name = BODY_FONT
    normal.font.size = Pt(BODY_SIZE)
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), BODY_FONT)

    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(1.9)
    section.bottom_margin = Cm(1.7)
    section.left_margin = Cm(2.4)
    section.right_margin = Cm(2.4)
    add_footer(section)

    lines = SOURCE.read_text(encoding="utf-8").splitlines()
    i = 0
    in_code = False
    code: list[str] = []
    while i < len(lines):
        line = lines[i]

        if line.startswith("```"):
            if in_code:
                block = doc.add_paragraph()
                block.paragraph_format.left_indent = Cm(0.6)
                block.paragraph_format.space_before = Pt(2)
                block.paragraph_format.space_after = Pt(6)
                block.paragraph_format.line_spacing = 1.1
                style_run(block.add_run("\n".join(code)), font=CODE_FONT, size=8.0)
                code = []
                in_code = False
            else:
                in_code = True
            i += 1
            continue

        if in_code:
            code.append(line)
            i += 1
            continue

        if line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [cell.strip() for cell in lines[i].strip().strip("|").split("|")]
                if not all(set(cell) <= set(":- ") for cell in cells):
                    rows.append(cells)
                i += 1
            if rows:
                add_table(doc, rows)
            continue

        image = re.match(r"!\[(.*?)\]\((.+?)\)", line.strip())
        if image:
            caption, relative = image.group(1), image.group(2)
            path = ROOT / relative
            if path.is_file():
                add_image(doc, path, caption)
            i += 1
            continue

        if line.startswith("# "):
            paragraph = doc.add_paragraph()
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            paragraph.paragraph_format.space_after = Pt(8)
            style_run(paragraph.add_run(line[2:]), font=HEAD_FONT, size=17, bold=True)
        elif line.startswith("## "):
            add_heading(doc, line[3:], 1)
        elif line.startswith("### "):
            add_heading(doc, line[4:], 2)
        elif line.startswith("- "):
            paragraph = doc.add_paragraph(style="List Bullet")
            paragraph.paragraph_format.space_after = Pt(2)
            paragraph.paragraph_format.line_spacing = 1.2
            add_inline(paragraph, line[2:])
        elif line.strip():
            paragraph = doc.add_paragraph()
            paragraph.paragraph_format.space_after = Pt(3)
            paragraph.paragraph_format.line_spacing = 1.2
            paragraph.paragraph_format.first_line_indent = Pt(24)   # 首行缩进 2 字符（小四）
            paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            add_inline(paragraph, line.strip())
        i += 1

    tmp = OUTPUT.with_suffix(".tmp.docx")
    doc.save(tmp)
    try:
        tmp.replace(OUTPUT)
    except PermissionError:
        print(f"目标文件被占用（可能已在 Word/WPS 中打开），已生成临时文件：{tmp.name}")
        return 2

    check = Document(OUTPUT)
    text = "\n".join(p.text for p in check.paragraphs)
    text += "\n".join(cell.text for table in check.tables for row in table.rows for cell in row.cells)
    if "带收益的区间调度" not in text or "\ufffd" in text:
        raise RuntimeError("DOCX 文本完整性检查失败")
    print(f"已生成 {OUTPUT.name}：{len(check.tables)} 张表，{len(check.inline_shapes)} 张图，{len(check.paragraphs)} 段")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
