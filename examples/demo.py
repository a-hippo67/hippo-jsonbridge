"""演示：把三种文档摊成对象、改一改、再压回去。 / Demo: expand three office formats into objects, edit, and write them back.

    python examples/demo.py

不需要参数，样本不存在时会自动生成。 / No arguments; samples are generated automatically when missing.
"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

import make_samples  # noqa: E402
from ooxml_bridge import Sheet, Slide, Word  # noqa: E402


def demo_word(src: str, out: str) -> None:
    """Word 读写演示 / Word read-write demo."""
    doc = Word.open(src)
    print("[docx] %d 块，%d 表，%d 图 / blocks, tables, images" % (len(doc.blocks), len(doc.tables), len(doc.images)))
    print("  首段样式 / first paragraph style:", doc.paragraphs[0].style, "|", doc.paragraphs[0].text)
    for run in doc.paragraphs[1].runs:
        print("  run: %-6r bold=%s size=%s" % (run.text, run.bold, run.font_size_pt))

    # 改一个字，保留粗体；再追加一节。 / Change bold runs, then append a section.
    for run in doc.paragraphs[1].runs:
        if run.bold:
            run.text = "【改】/EDIT"
    doc.add_heading("附加章节 / Added Section", 2)
    doc.add_paragraph("这一页是程序写进去的。 / Written by code.")
    doc.save(out)
    print("  -> 已写出 / written:", out)


def demo_sheet(src: str, out: str) -> None:
    """Excel 读写演示 / Excel read-write demo."""
    wb = Sheet.open(src)
    print("[xlsx] 工作表 / sheets:", wb.sheetnames)
    ws = wb.sheets[0]
    print("  A1=%r B2=%r C2 公式/formula=%r" % (ws["A1"], ws["B2"], ws.cell("C2").formula))
    ws["D1"] = "毛利 / Margin"
    ws["D2"] = "=B2*0.3"  # 写入公式 / write formula
    ws["D3"] = 360.15
    wb.save(out)
    print("  -> 已写出 / written:", out)


def demo_slide(src: str, out: str) -> None:
    """PowerPoint 读写演示 / PowerPoint read-write demo."""
    prs = Slide.open(src)
    print("[pptx] %d 页，画布 %s / slides, canvas" % (len(prs.slides), prs.size_inches))
    for page in prs.slides:
        print("  第 %d 页 [%s] %s / page" % (page.index + 1, page.layout_name, page.title))
    prs.slides[0].shapes[0].text = "由对象改写的标题 / Title edited via object"
    page = prs.add_slide()
    page.add_textbox("新一页由 add_slide() + add_textbox() 生成 / New page via add_slide() + add_textbox()", 914400, 1828800)
    prs.save(out)
    print("  -> 已写出 / written:", out)


def main() -> int:
    samples = os.path.join(ROOT, "tests", "samples")  # 样本随测试仓库维护 / samples live under tests/
    objdir = os.path.join(ROOT, "out")
    os.makedirs(samples, exist_ok=True)
    os.makedirs(objdir, exist_ok=True)
    if not os.path.exists(os.path.join(samples, "sample.docx")):
        make_samples.main()

    demo_word(os.path.join(samples, "sample.docx"), os.path.join(objdir, "demo.docx"))
    demo_sheet(os.path.join(samples, "sample.xlsx"), os.path.join(objdir, "demo.xlsx"))
    demo_slide(os.path.join(samples, "sample.pptx"), os.path.join(objdir, "demo.pptx"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
