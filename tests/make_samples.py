"""生成三个"有内容、有坑"的样本文件，供保真测试使用。  / Generates three "contentful, trap-laden" sample files for fidelity tests.  / Generates three "contentful, trap-laden" sample files for fidelity tests.

刻意加入：中文、混排 run（粗体/斜体）、表格、图片、公式、多个工作表、多张幻灯片。  / deliberately included: Chinese text, mixed runs (bold/italic), tables, images, formulas, multiple sheets, multiple slides.  / deliberately included: Chinese text, mixed runs (bold/italic), tables, images, formulas, multiple sheets, multiple slides.
这些是 OOXML 里最容易在往返中掉东西的地方。  / these are the places OOXML most easily loses things in a roundtrip.  / these are the places OOXML most easily loses things in a roundtrip.
"""
from __future__ import annotations

import base64
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "samples")

# 1x1 红色 PNG  / 1x1 red PNG  / 1x1 red PNG
PNG_1PX = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def make_docx(path: str) -> None:
    from docx import Document
    from docx.shared import Pt

    doc = Document()
    doc.add_heading("对象化文档桥接测试", level=1)
    p = doc.add_paragraph()
    p.add_run("这是一段")
    r = p.add_run("混排")
    r.bold = True
    r.font.size = Pt(14)
    p.add_run("文本，用于检验 run 级保真。")

    doc.add_paragraph("第二段：包含符号 & < > \" ' 以及 emoji 之外的字符。", style="List Bullet")

    table = doc.add_table(rows=2, cols=3)
    table.style = "Table Grid"
    for i, text in enumerate(["名称", "数量", "备注"]):
        table.cell(0, i).text = text
    for i, text in enumerate(["螺丝", "12", "M3×8"]):
        table.cell(1, i).text = text

    img = os.path.join(OUT, "_pixel.png")
    doc.add_picture(img)
    doc.save(path)


def make_xlsx(path: str) -> None:
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "销售"
    ws["A1"] = "区域"
    ws["B1"] = "金额"
    ws["C1"] = "占比"
    rows = [("华东", 1200.5, "=B2/$B$5"), ("华南", 880, "=B3/$B$5"), ("华北", 640.25, "=B4/$B$5")]
    for i, row in enumerate(rows, start=2):
        for j, v in enumerate(row, start=1):
            ws.cell(i, j, v)
    ws["A5"] = "合计"
    ws["B5"] = "=SUM(B2:B4)"

    ws2 = wb.create_sheet("配置")
    ws2["A1"] = "key"
    ws2["B1"] = "value"
    ws2["A2"] = "debug"
    ws2["B2"] = True
    ws2["A3"] = "阈值"
    ws2["B3"] = 0.75
    wb.save(path)


def make_pptx(path: str) -> None:
    from pptx import Presentation
    from pptx.util import Inches, Pt

    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[0])
    slide.shapes.title.text = "对象化演示文稿"
    slide.placeholders[1].text = "把 .pptx 摊成对象，再压回去"

    s2 = prs.slides.add_slide(prs.slide_layouts[5])
    s2.shapes.title.text = "三个格式，一套模型"
    box = s2.shapes.add_textbox(Inches(1), Inches(1.8), Inches(6), Inches(1))
    tf = box.text_frame
    tf.text = "Word / Excel / PowerPoint"
    para = tf.add_paragraph()
    para.text = "共享 OPC 与关系层"
    para.font.size = Pt(18)

    rows, cols = 2, 2
    tbl = s2.shapes.add_table(rows, cols, Inches(1), Inches(3.2), Inches(4), Inches(1)).table
    tbl.cell(0, 0).text = "格式"
    tbl.cell(0, 1).text = "主文档"
    tbl.cell(1, 0).text = "docx"
    tbl.cell(1, 1).text = "word/document.xml"
    prs.save(path)


def main() -> int:
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "_pixel.png"), "wb") as fh:
        fh.write(PNG_1PX)
    targets = [
        ("sample.docx", make_docx),
        ("sample.xlsx", make_xlsx),
        ("sample.pptx", make_pptx),
    ]
    for name, fn in targets:
        path = os.path.join(OUT, name)
        fn(path)
        print("generated %-14s %8d bytes" % (name, os.path.getsize(path)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
