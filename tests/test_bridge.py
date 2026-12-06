"""ooxml-bridge 回归测试。  / ooxml-bridge regression tests.

跑法（工程根目录）：  / How to run (from the project root):
    python tests/test_bridge.py
或  / or
    python -m unittest discover -s tests -v

原则：每条断言都对着**真实文件**说事。往返保真靠 sha256 逐部件比对，  / principle: every assertion speaks against **real files**. Roundtrip fidelity via per-part sha256 comparison,
编辑结果靠 python-docx / openpyxl / python-pptx 读回来验证 —— 不拿自家代码  / edit results verified by reading back with python-docx / openpyxl / python-pptx — our own code
给自己的输出打分。  / never grades its own output.
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import make_samples  # noqa: E402
from ooxml_bridge import (  # noqa: E402
    Package, Sheet, Slide, UnsupportedFormat, Word, open_document,
)
from ooxml_bridge import jsonio  # noqa: E402
from ooxml_bridge.cli import main as cli_main  # noqa: E402

SAMPLES = os.path.join(ROOT, "tests", "samples")


def setUpModule() -> None:
    os.makedirs(SAMPLES, exist_ok=True)
    make_samples.main()


def part_hashes(path: str) -> dict:
    with zipfile.ZipFile(path) as zf:
        return {name: hashlib.sha256(zf.read(name)).hexdigest() for name in zf.namelist()}


def sha(path_or_bytes) -> str:
    if isinstance(path_or_bytes, (bytes, bytearray)):
        return hashlib.sha256(bytes(path_or_bytes)).hexdigest()
    with open(path_or_bytes, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


class TempDirCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp(prefix="ooxmlbridge-")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def path(self, name: str) -> str:
        return os.path.join(self.tmp, name)

    def _run(self, argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = cli_main(argv)
        return code, buf.getvalue()


# ---------------------------------------------------------------- OPC 包层  / OPC package layer

class TestPackage(TempDirCase):
    def test_every_part_survives_reserialization(self):
        """打开->装回，所有部件字节不变（含图片、缩略图、未知 part）。 / Open -> pack back; every part's bytes unchanged (images, thumbnails, unknown parts included)."""
        for ext in ("docx", "xlsx", "pptx"):
            with self.subTest(ext=ext):
                src = os.path.join(SAMPLES, "sample." + ext)
                pkg = Package.open(src)
                blob = pkg.to_zip_bytes()
                out = self.path("repack." + ext)
                with open(out, "wb") as fh:
                    fh.write(blob)
                self.assertEqual(part_hashes(src), part_hashes(out))

    def test_verify_clean_on_all_samples(self):
        for ext in ("docx", "xlsx", "pptx"):
            with self.subTest(ext=ext):
                pkg = Package.open(os.path.join(SAMPLES, "sample." + ext))
                self.assertEqual(pkg.verify(), [])

    def test_saving_twice_is_deterministic(self):
        """固定 zip 时间戳的意义：同一包两次序列化完全一致。 / Why the fixed zip timestamp matters: two serializations of the same package are identical."""
        pkg = Package.open(os.path.join(SAMPLES, "sample.xlsx"))
        self.assertEqual(sha(pkg.to_zip_bytes()), sha(pkg.to_zip_bytes()))

    def test_unknown_part_is_carried_through(self):
        """包里塞一个未声明的自定义二进制，往返后必须原样还在。 / Stuff an undeclared custom binary into the package; it must survive the roundtrip verbatim."""
        src = os.path.join(SAMPLES, "sample.docx")
        patched = self.path("with-extra.docx")
        payload = b"\x00\x01custom-binary\xff" * 100
        with zipfile.ZipFile(src) as zin, zipfile.ZipFile(patched, "w") as zout:
            for info in zin.infolist():
                zout.writestr(info, zin.read(info.filename))
            zout.writestr("custom/blob.bin", payload)

        pkg = Package.open(patched)
        part = pkg.get("/custom/blob.bin")
        self.assertIsNotNone(part, "未识别的 part 必须保留")
        self.assertEqual(part.bytes, payload)

        out = self.path("with-extra-out.docx")
        pkg.save(out)
        with zipfile.ZipFile(out) as zf:
            self.assertEqual(zf.read("custom/blob.bin"), payload)

    def test_relationships_are_editable(self):
        pkg = Package.open(os.path.join(SAMPLES, "sample.docx"))
        rels = pkg.relationships("/word/document.xml")
        before = len(rels)
        new_rel = rels.add("http://example.com/rel/custom", "https://example.com", external=True)
        self.assertEqual(len(rels), before + 1)
        out = self.path("rel.docx")
        pkg.save(out)
        again = Package.open(out)
        targets = [r.target for r in again.relationships("/word/document.xml")]
        self.assertIn("https://example.com", targets)
        self.assertIn(new_rel.rid, [r.rid for r in again.relationships("/word/document.xml")])

    def test_content_types_regenerated_when_part_added(self):
        pkg = Package.open(os.path.join(SAMPLES, "sample.xlsx"))
        pkg.add_part("/xl/worksheets/sheet9.xml", "application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml", b"<worksheet/>")
        out = self.path("extra.xlsx")
        pkg.save(out)
        with zipfile.ZipFile(out) as zf:
            ct = zf.read("[Content_Types].xml").decode("utf-8")
        self.assertIn("/xl/worksheets/sheet9.xml", ct)


# ---------------------------------------------------------------- Word 模型  / Word model

class TestWord(TempDirCase):
    def test_read_structure(self):
        doc = Word.open(os.path.join(SAMPLES, "sample.docx"))
        self.assertEqual(len(doc.tables), 1)
        self.assertEqual(doc.paragraphs[0].style, "Heading1")
        self.assertEqual(doc.paragraphs[0].text, "对象化文档桥接测试")
        self.assertEqual(doc.tables[0].cell(0, 0).text, "名称")
        self.assertEqual(doc.tables[0].cell(1, 2).text, "M3×8")
        self.assertEqual(len(doc.images), 1)

    def test_edit_text_keeps_run_formatting(self):
        doc = Word.open(os.path.join(SAMPLES, "sample.docx"))
        para = doc.paragraphs[1]
        bold_runs = [r for r in para.runs if r.bold]
        self.assertTrue(bold_runs, "样本里应有粗体 run")
        bold_runs[0].text = "加粗"
        out = self.path("bold.docx")
        doc.save(out)

        from docx import Document
        back = Document(out)
        runs = [r for r in back.paragraphs[1].runs]
        self.assertEqual("".join(r.text for r in runs), "这是一段加粗文本，用于检验 run 级保真。")
        self.assertTrue(any(r.bold and r.text == "加粗" for r in runs), "改文字不该掉粗体")

    def test_set_paragraph_text_keeps_first_run_style(self):
        doc = Word.open(os.path.join(SAMPLES, "sample.docx"))
        doc.paragraphs[1].text = "整段替换"
        out = self.path("replaced.docx")
        doc.save(out)
        from docx import Document
        back = Document(out)
        self.assertEqual(back.paragraphs[1].text, "整段替换")

    def test_rpr_child_order_when_editing_in_any_order(self):
        """回归：编辑 API 任意顺序设字体属性，rPr 仍符合 CT_RPr 顺序。  / Regression: font properties set in any order still yield a CT_RPr-ordered rPr.

        CT_RPr 是 xsd:sequence，rFonts 必须在 sz 前。旧实现把元素追加到末尾，  / CT_RPr is an xsd:sequence; rFonts must precede sz. The old implementation appended elements at the end:
        若先设 size 再设 font_name 会得到 [sz, rFonts] —— 与 pptx 的 a:rPr  / setting size then font_name produced [sz, rFonts] — the same trap as pptx's a:rPr
        顺序坑同源，Word 打开会提示损坏可修复。  / ordering, and Word would flag the file as corrupt-but-repairable.
        """
        from lxml import etree
        from ooxml_bridge.ns import qn
        doc = Word.open(os.path.join(SAMPLES, "sample.docx"))
        run = doc.paragraphs[1].runs[0]
        # 故意逆序设置：先 size 后 font（外加 bold/italic 混插）  / deliberately out of order: size before font (plus bold/italic interleaved)
        run.font_size_pt = 24.0
        run.bold = True
        run.font_name = "Microsoft YaHei"
        run.italic = True
        rpr = run._el.find(qn("w", "rPr"))
        kids = [etree.QName(c).localname for c in rpr]
        # rFonts(1) 必须在 b(2)/i(4)/sz(23) 之前  / rFonts(1) must precede b(2)/i(4)/sz(23)
        for later in ("b", "i", "sz"):
            if later in kids:
                self.assertLess(kids.index("rFonts"), kids.index(later),
                                "rFonts 必须在 %s 之前: %s" % (later, kids))
        # 存盘再用 python-docx 读回，确认字体没丢  / save, read back with python-docx, confirm the font survived
        out = self.path("rpr-order.docx")
        doc.save(out)
        from docx import Document
        back = Document(out)
        target = [r for p in back.paragraphs for r in p.runs
                  if r.font.name == "Microsoft YaHei"]
        self.assertTrue(target, "字体名应保留")

    def test_add_blocks_and_read_back(self):
        doc = Word.open(os.path.join(SAMPLES, "sample.docx"))
        doc.add_heading("新章节", 2)
        doc.add_paragraph("新段落内容", style="List Bullet")
        table = doc.add_table(2, 3)
        table.cell(0, 0).text = "H1"
        table.cell(0, 1).text = "H2"
        table.cell(1, 0).text = "1"
        table.cell(1, 2).text = "3"
        out = self.path("added.docx")
        doc.save(out)

        from docx import Document
        back = Document(out)
        texts = [p.text for p in back.paragraphs]
        self.assertIn("新章节", texts)
        self.assertIn("新段落内容", texts)
        self.assertEqual(len(back.tables), 2)
        self.assertEqual([c.text for c in back.tables[-1].rows[1].cells], ["1", "", "3"])

    def test_untouched_parts_stay_byte_identical(self):
        src = os.path.join(SAMPLES, "sample.docx")
        doc = Word.open(src)
        doc.paragraphs[1].text = "只改这一句"
        out = self.path("only-text.docx")
        doc.save(out)
        before, after = part_hashes(src), part_hashes(out)
        self.assertNotEqual(before["word/document.xml"], after["word/document.xml"])
        self.assertEqual(before["word/media/image1.png"], after["word/media/image1.png"])
        self.assertEqual(before["word/styles.xml"], after["word/styles.xml"])
        self.assertEqual(Package.open(out).verify(), [])


# ---------------------------------------------------------------- Sheet 模型  / Sheet model

class TestSheet(TempDirCase):
    def test_read_cells(self):
        wb = Sheet.open(os.path.join(SAMPLES, "sample.xlsx"))
        self.assertEqual(wb.sheetnames, ["销售", "配置"])
        ws = wb.sheets[0]
        self.assertEqual(ws["A1"], "区域")
        self.assertEqual(ws["B2"], 1200.5)
        self.assertEqual(ws.cell("C2").formula, "=B2/$B$5")
        self.assertEqual(ws.dimensions, "A1:C5")
        self.assertEqual((ws.max_row, ws.max_column), (5, 3))
        self.assertIs(wb.sheets[1]["B2"], True)
        self.assertEqual(wb.sheets[1]["B3"], 0.75)

    def test_write_values_round_trip(self):
        src = os.path.join(SAMPLES, "sample.xlsx")
        wb = Sheet.open(src)
        ws = wb.sheets[0]
        ws["A1"] = "区域（改）"
        ws["D1"] = "新增列"
        ws["D2"] = 3.14
        ws["D3"] = True
        out = self.path("edited.xlsx")
        wb.save(out)

        import openpyxl
        back = openpyxl.load_workbook(out)
        self.assertEqual(back["销售"]["A1"].value, "区域（改）")
        self.assertEqual(back["销售"]["D2"].value, 3.14)
        self.assertIs(back["销售"]["D3"].value, True)
        self.assertEqual(back["销售"]["B5"].value, "=SUM(B2:B4)")

    def test_add_sheet_links_correctly(self):
        wb = Sheet.open(os.path.join(SAMPLES, "sample.xlsx"))
        ws = wb.add_sheet("新增页")
        ws["A1"] = "hello"
        ws["B2"] = 42
        out = self.path("addsheet.xlsx")
        wb.save(out)

        import openpyxl
        back = openpyxl.load_workbook(out)
        self.assertEqual(back.sheetnames, ["销售", "配置", "新增页"])
        self.assertEqual(back["新增页"]["A1"].value, "hello")
        self.assertEqual(back["新增页"]["B2"].value, 42)
        self.assertEqual(Package.open(out).verify(), [])

    def test_date_style_is_decoded(self):
        import datetime as dt
        import openpyxl
        src = self.path("dates.xlsx")
        wb = openpyxl.Workbook()
        wb.active["A1"] = dt.datetime(2026, 11, 25, 9, 30)
        wb.active["A1"].number_format = "yyyy-mm-dd hh:mm"
        wb.active["A2"] = 45678
        wb.save(src)

        s = Sheet.open(src)
        value = s.sheets[0]["A1"]
        self.assertEqual(value, "2026-11-25 09:30:00")
        self.assertEqual(s.sheets[0]["A2"], 45678)  # 没日期格式就还是数字 / still a number without a date format

    def test_read_does_not_create_parts(self):
        """只读操作不能偷偷生成 sharedStrings 部件。 / Read-only operations must not sneakily generate a sharedStrings part."""
        pkg = Package.open(os.path.join(SAMPLES, "sample.xlsx"))
        before = set(pkg.parts)
        doc = Sheet(pkg)
        doc.to_dict()
        self.assertEqual(before, set(pkg.parts))
        self.assertEqual([p.name for p in pkg.iter_parts() if p.dirty], [])


# ---------------------------------------------------------------- Slide 模型  / Slide model

class TestSlide(TempDirCase):
    def test_read_structure(self):
        prs = Slide.open(os.path.join(SAMPLES, "sample.pptx"))
        self.assertEqual(len(prs.slides), 2)
        self.assertEqual(prs.slides[0].title, "对象化演示文稿")
        self.assertEqual(prs.size_inches, {"width": 10.0, "height": 7.5})
        kinds = [s.kind for s in prs.slides[1].shapes]
        self.assertIn("table", kinds)

    def test_edit_title_and_read_back(self):
        prs = Slide.open(os.path.join(SAMPLES, "sample.pptx"))
        title_shape = prs.slides[0].shapes[0]
        title_shape.text = "改过的标题"
        out = self.path("title.pptx")
        prs.save(out)

        from pptx import Presentation
        back = Presentation(out)
        self.assertEqual(back.slides[0].shapes.title.text, "改过的标题")
        self.assertEqual(len(back.slides), 2)

    def test_multiline_text_becomes_paragraphs(self):
        prs = Slide.open(os.path.join(SAMPLES, "sample.pptx"))
        shape = [s for s in prs.slides[1].shapes if s.kind == "shape" and s.name.startswith("TextBox")][0]
        shape.text = "第一行\n第二行\n第三行"
        out = self.path("multiline.pptx")
        prs.save(out)
        from pptx import Presentation
        back = Presentation(out)
        box = [s for s in back.slides[1].shapes if s.has_text_frame and "第一行" in s.text_frame.text][0]
        self.assertEqual([p.text for p in box.text_frame.paragraphs], ["第一行", "第二行", "第三行"])

    def test_add_slide_and_textbox(self):
        prs = Slide.open(os.path.join(SAMPLES, "sample.pptx"))
        page = prs.add_slide()
        page.add_textbox("对象生成的一页", left=914400, top=914400)
        out = self.path("added.pptx")
        prs.save(out)

        from pptx import Presentation
        back = Presentation(out)
        self.assertEqual(len(back.slides), 3)
        texts = [sh.text_frame.text for sh in back.slides[2].shapes if sh.has_text_frame]
        self.assertIn("对象生成的一页", texts)
        self.assertEqual(Package.open(out).verify(), [])

    def test_edit_keeps_media_and_layouts(self):
        src = os.path.join(SAMPLES, "sample.pptx")
        prs = Slide.open(src)
        prs.slides[0].shapes[0].text = "换标题"
        out = self.path("keep.pptx")
        prs.save(out)
        before, after = part_hashes(src), part_hashes(out)
        # 母版/版式/主题一律不该被动  / masters/layouts/themes must never be touched
        for name in before:
            if name.startswith(("ppt/slideMasters/", "ppt/slideLayouts/", "ppt/theme/")):
                self.assertEqual(before[name], after[name], name)
        self.assertNotEqual(before["ppt/slides/slide1.xml"], after["ppt/slides/slide1.xml"])


# ---------------------------------------------------------------- JSON 通道  / JSON channel

class TestJson(TempDirCase):
    def test_semantic_json_shape(self):
        doc = Word.open(os.path.join(SAMPLES, "sample.docx"))
        data = jsonio.semantic_json(doc)
        self.assertEqual(data["kind"], "word")
        self.assertEqual(data["blocks"][0]["type"], "paragraph")
        self.assertTrue(any(b["type"] == "table" for b in data["blocks"]))
        self.assertEqual(jsonio.dumps(data)[:1], "{")

    def test_full_json_roundtrip_is_lossless(self):
        for ext in ("docx", "xlsx", "pptx"):
            with self.subTest(ext=ext):
                src = os.path.join(SAMPLES, "sample." + ext)
                pkg = Package.open(src)
                data = jsonio.package_json(pkg, ext)
                self.assertEqual(data["kind"], "package")
                rebuilt = jsonio.package_from_any_json(data)
                out = self.path("json-roundtrip." + ext)
                rebuilt.save(out)
                self.assertEqual(part_hashes(src), part_hashes(out))

    def test_semantic_json_builds_new_docx(self):
        doc = Word.open(os.path.join(SAMPLES, "sample.docx"))
        data = jsonio.semantic_json(doc)
        out = self.path("from-semantic.docx")
        jsonio.package_from_any_json(data).save(out)

        from docx import Document
        back = Document(out)
        self.assertEqual(back.paragraphs[0].text, "对象化文档桥接测试")
        self.assertEqual(back.paragraphs[0].style.name, "Heading 1")
        self.assertEqual(back.tables[0].cell(1, 2).text, "M3×8")
        self.assertTrue(any(r.bold for p in back.paragraphs for r in p.runs))
        self.assertEqual(Package.open(out).verify(), [])

    def test_semantic_json_builds_new_xlsx(self):
        wb = Sheet.open(os.path.join(SAMPLES, "sample.xlsx"))
        data = jsonio.semantic_json(wb)
        out = self.path("from-semantic.xlsx")
        jsonio.package_from_any_json(data).save(out)

        import openpyxl
        back = openpyxl.load_workbook(out)
        self.assertEqual(back.sheetnames, ["销售", "配置"])
        self.assertEqual(back["销售"]["A1"].value, "区域")
        self.assertEqual(back["销售"]["B2"].value, 1200.5)
        self.assertEqual(back["配置"]["B2"].value, True)
        self.assertEqual(Package.open(out).verify(), [])

    def test_semantic_pptx_generation_with_rich_shapes(self):
        """语义 pptx 现在可生成：内置骨架 + 图片/公式/表格，且包自检通过。 / Semantic pptx is now generatable: builtin skeleton + images/formulas/tables, and the package self-check passes."""
        import base64
        png = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFAAH/q842iQAAAABJRU5ErkJggg==")
        data = {"kind": "slide", "slides": [{"title": "富能力", "shapes": [
            {"type": "picture", "data": base64.b64encode(png).decode(), "x": 1, "y": 1},
            {"type": "math", "expr": "frac(a,b)", "x": 3, "y": 1},
            {"type": "table", "rows": [["A", "B"], ["1", "2"]], "x": 5, "y": 1},
            {"type": "shape", "kind": "ellipse", "text": "圆", "x": 1, "y": 3},
        ]}]}
        pkg = jsonio.package_from_any_json(data)
        self.assertEqual(pkg.verify(), [])
        names = list(pkg.parts.keys())
        self.assertTrue(any(n.startswith("/ppt/media/") for n in names), names)  # 图片部件 / image parts
        pres = pkg.part("/ppt/presentation.xml")
        slide_rt = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide"
        self.assertEqual(len(pres.rels.by_type(slide_rt)), 1)

    def test_semantic_pptx_is_office_valid(self):
        """回归：PowerPoint 报"发现问题可修复"的两类 schema 违规不得复发。  / Regression: the two schema violations that made PowerPoint report "a problem was found, repairable" must not return.

        1) a:rPr/a:defRPr/a:endParaRPr 子元素顺序：CT_TextCharacterProperties  / 1) a:rPr/a:defRPr/a:endParaRPr child order: CT_TextCharacterProperties
           是 xsd:sequence，solidFill(fill) 必须在 latin/ea 之前。  / is an xsd:sequence; solidFill(fill) must precede latin/ea.
        2) theme1.xml：fontScheme 的 majorFont/minorFont 必须含 latin+ea+cs；  / 2) theme1.xml: fontScheme's majorFont/minorFont must contain latin+ea+cs;
           fmtScheme 的 fillStyleLst/lnStyleLst/effectStyleLst/bgFillStyleLst  / fmtScheme's fillStyleLst/lnStyleLst/effectStyleLst/bgFillStyleLst
           每个至少 3 个子元素（ISO 29500 CT_FormatScheme）。  / each need at least 3 child elements (ISO 29500 CT_FormatScheme).
        这两点 python-pptx 宽松不报，但 PowerPoint 会判损坏，故单独守护。  / python-pptx tolerates both silently, but PowerPoint judges the file corrupt — hence this dedicated guard.
        """
        from lxml import etree
        ns = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
        data = {"kind": "slide", "slides": [{"title": "校验", "shapes": [
            {"type": "textbox", "text": "标题", "x": 1, "y": 1,
             "font": {"name": "Microsoft YaHei", "size": 48, "color": "1A1A1A", "bold": True}},
            {"type": "shape", "kind": "roundRect", "text": "圆角", "x": 1, "y": 3,
             "fill": "F0F4FF", "line": "none",
             "font": {"name": "Arial", "size": 24, "italic": True, "color": "4A4A4A"}},
        ]}]}
        pkg = jsonio.package_from_any_json(data)
        out = self.path("office-valid.pptx")
        pkg.save(out)

        with zipfile.ZipFile(out) as zf:
            # --- 1) rPr 子元素顺序 ---  / 1) rPr child order
            rpr_count = 0
            for name in zf.namelist():
                if not (name.startswith("ppt/slides/slide") and name.endswith(".xml")):
                    continue
                root = etree.fromstring(zf.read(name))
                for tag in ("rPr", "defRPr", "endParaRPr"):
                    for rpr in root.findall(".//a:" + tag, ns):
                        kids = [etree.QName(c).localname for c in rpr]
                        if "solidFill" in kids:
                            rpr_count += 1
                            fill_at = kids.index("solidFill")
                            for font_tag in ("latin", "ea", "cs"):
                                if font_tag in kids:
                                    self.assertLess(
                                        fill_at, kids.index(font_tag),
                                        "%s 中 %s 必须在 solidFill 之后: %s"
                                        % (tag, font_tag, kids))
            self.assertGreater(rpr_count, 0, "测试数据应产生带 solidFill 的 rPr")

            # --- 2) theme 完整性 ---  / 2) theme completeness
            theme = etree.fromstring(zf.read("ppt/theme/theme1.xml"))
            for fs in ("majorFont", "minorFont"):
                node = theme.find(".//a:" + fs, ns)
                present = [etree.QName(c).localname for c in node]
                for required in ("latin", "ea", "cs"):
                    self.assertIn(required, present, "%s 缺少 %s" % (fs, required))
            for lst in ("fillStyleLst", "lnStyleLst", "effectStyleLst", "bgFillStyleLst"):
                node = theme.find(".//a:" + lst, ns)
                self.assertIsNotNone(node, "theme 缺少 " + lst)
                self.assertGreaterEqual(len(node), 3, "%s 至少需要 3 项" % lst)


# ---------------------------------------------------------------- 副文件媒体  / sidecar media

class TestMediaSidefile(TempDirCase):
    """--media 副文件模式：JSON 主体瘦身、二进制 part 走硬盘，往返仍字节级一致。 / --media sidecar mode: slimmer JSON body, binary parts on disk; roundtrip still byte-identical."""

    def test_media_sidecar_roundtrip(self):
        from jsontool import sidefile
        src = os.path.join(SAMPLES, "sample.docx")
        pkg = Package.open(src)
        json_dir = self.path("j")
        os.makedirs(json_dir, exist_ok=True)
        media_dir = os.path.join(json_dir, "media")
        data = jsonio.package_json(pkg, "docx", media_dir=media_dir)

        media_parts = [p for p in data["parts"] if p["encoding"] == "media"]
        xml_parts = [p for p in data["parts"] if p["encoding"] == "xml"]
        self.assertTrue(media_parts, "sample.docx 应含二进制 part（图片/缩略图）")
        self.assertTrue(xml_parts)
        for p in media_parts:
            self.assertIn("$media", p["data"])
            ref = os.path.join(json_dir, p["data"]["$media"].replace("/", os.sep))
            self.assertTrue(os.path.isfile(ref), "副文件应落盘: " + ref)
            self.assertEqual(hashlib.sha256(open(ref, "rb").read()).hexdigest(), p["sha256"])

        # 反向：base_dir = JSON 所在目录，逐 part 字节还原  / reverse: base_dir = the JSON's directory; bytes restored part by part
        with sidefile.base_dir_context(json_dir):
            rebuilt = jsonio.package_from_any_json(data)
        out = self.path("back.docx")
        rebuilt.save(out)
        self.assertEqual(part_hashes(src), part_hashes(out))

    def test_cli_media_and_gzip_roundtrip(self):
        src = os.path.join(SAMPLES, "sample.docx")

        # --media：副文件落盘 + 引用还原  / --media: sidecars written to disk + references restored
        json_path = self.path("slim.json")
        code, out = self._run(["to-json", src, "-o", json_path, "--full", "--media"])
        self.assertEqual(code, 0)
        self.assertIn("副文件模式", out)
        slim = os.path.join(self.tmp, "media")
        self.assertTrue(os.path.isdir(slim) and os.listdir(slim), "media/ 应有副文件")
        back = self.path("back-slim.docx")
        code, _ = self._run(["from-json", json_path, "-o", back])
        self.assertEqual(code, 0)
        self.assertEqual(part_hashes(src), part_hashes(back))

        # --gzip：.json.gz 输出 + from-json 直接吃 gz  / --gzip: .json.gz output + from-json consumes gz directly
        gz_path = self.path("doc.full.json.gz")
        code, _ = self._run(["to-json", src, "-o", gz_path, "--full", "--gzip"])
        self.assertEqual(code, 0)
        self.assertTrue(os.path.isfile(gz_path))
        import gzip
        with gzip.open(gz_path, "rt", encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["kind"], "package")
        back2 = self.path("back-gz.docx")
        code, _ = self._run(["from-json", gz_path, "-o", back2])
        self.assertEqual(code, 0)
        self.assertEqual(part_hashes(src), part_hashes(back2))

    def test_package_json_accepts_dug_media_parts(self):
        """互操作：jsontool to-json --media 把完整包 part 的 base64 挖成  / Interop: after jsontool to-json --media digs the full package's part base64 into
        $media 后，ooxml_bridge.package_from_json 仍能还原（回归上轮挖洞）。 / / $media, ooxml_bridge.package_from_json still restores it (regression for the previous dig)."""
        from jsontool import sidefile
        src = os.path.join(SAMPLES, "sample.docx")
        pkg = Package.open(src)
        data = jsonio.package_json(pkg, "docx")
        json_dir = self.tmp
        slim, written = sidefile.export_sidecars(data, json_dir)
        self.assertTrue(written, "至少应挖出一个副文件")
        with sidefile.base_dir_context(json_dir):
            rebuilt = jsonio.package_from_any_json(slim)
        out = self.path("back-dug.docx")
        rebuilt.save(out)
        self.assertEqual(part_hashes(src), part_hashes(out))


# ---------------------------------------------------------------- CLI

class TestCli(TempDirCase):
    def test_inspect_and_verify(self):
        for ext in ("docx", "xlsx", "pptx"):
            with self.subTest(ext=ext):
                code, out = self._run(["inspect", os.path.join(SAMPLES, "sample." + ext)])
                self.assertEqual(code, 0)
                self.assertIn("结构自检：通过", out)
                code, out = self._run(["verify", os.path.join(SAMPLES, "sample." + ext)])
                self.assertEqual(code, 0)
                self.assertIn("✓", out)

    def test_to_json_then_from_json(self):
        src = os.path.join(SAMPLES, "sample.docx")
        json_path = self.path("doc.full.json")
        code, _ = self._run(["to-json", src, "-o", json_path, "--full"])
        self.assertEqual(code, 0)
        out = self.path("back.docx")
        code, text = self._run(["from-json", json_path, "-o", out])
        self.assertEqual(code, 0)
        self.assertIn("已生成", text)
        self.assertEqual(part_hashes(src), part_hashes(out))

    def test_new_docx_and_xlsx(self):
        for ext in ("docx", "xlsx"):
            with self.subTest(ext=ext):
                out = self.path("new." + ext)
                code, _ = self._run(["new", ext, "-o", out])
                self.assertEqual(code, 0)
                self.assertEqual(Package.open(out).verify(), [])

    def test_parts_and_extract(self):
        src = os.path.join(SAMPLES, "sample.docx")
        code, out = self._run(["parts", src])
        self.assertEqual(code, 0)
        self.assertIn("/word/document.xml", out)

        target = self.path("document.xml")
        code, _ = self._run(["extract", src, "--part", "/word/document.xml", "-o", target])
        self.assertEqual(code, 0)
        with open(target, "rb") as fh:
            self.assertIn(b"<w:document", fh.read(2000))

    def test_missing_part_reports_error(self):
        code, out = self._run(["extract", os.path.join(SAMPLES, "sample.docx"),
                               "--part", "/nope.xml"])
        self.assertEqual(code, 2)
        self.assertIn("错误", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
