"""qtgui 能力层回归：Office 摘要 / 图片 / 3D 互转 / HTML→docx。  / qtgui capability-layer regression: Office summary / images / 3D interconversion / HTML->docx.  / qtgui capability-layer regression: Office summary / images / 3D interconversion / HTML->docx.

跑法：python tests/test_qtgui_tools.py（无需显示器、无需 Qt）  / Run: python tests/test_qtgui_tools.py (no display, no Qt needed)  / Run: python tests/test_qtgui_tools.py (no display, no Qt needed)
"""
from __future__ import annotations

import base64
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
SAMPLES = os.path.join(ROOT, "tests", "samples")

from qtgui import tools  # noqa: E402

PNG_1PX = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGP4z8DwHwAFAAH/iZk9HQAAAABJRU5ErkJggg==")


class TempCase(unittest.TestCase):
    def setUp(self):
        self._d = tempfile.TemporaryDirectory()
        self.tmp = self._d.name

    def tearDown(self):
        self._d.cleanup()

    def p(self, name):
        return os.path.join(self.tmp, name)


class TestOfficeSummary(TempCase):
    def test_docx(self):
        s = tools.office_summary(os.path.join(SAMPLES, "sample.docx"))
        self.assertEqual(s["kind"], "docx")
        self.assertGreater(s["size"], 0)
        self.assertIn("paragraphs", s)
        self.assertIsInstance(s["headings"], list)

    def test_xlsx(self):
        s = tools.office_summary(os.path.join(SAMPLES, "sample.xlsx"))
        self.assertEqual(s["kind"], "xlsx")
        self.assertTrue(s["sheets"])
        self.assertIn(s["sheets"][0], s["dimensions"])

    def test_pptx(self):
        s = tools.office_summary(os.path.join(SAMPLES, "sample.pptx"))
        self.assertEqual(s["kind"], "pptx")
        self.assertGreater(s["slides"], 0)
        self.assertEqual(len(s["slide_list"][0]["texts"]) <= 4, True)

    def test_office_to_json_semantic_and_media_gzip(self):
        """office→json 三种模式：语义 / 完整包+副文件 / gzip。 / office->json three modes: semantic / full-package+sidecars / gzip. / office->json three modes: semantic / full-package+sidecars / gzip."""
        import gzip as gz
        import hashlib
        import json as json_mod
        import zipfile
        src = os.path.join(SAMPLES, "sample.docx")
        with zipfile.ZipFile(src) as zf:
            expect = {n: hashlib.sha256(zf.read(n)).hexdigest() for n in zf.namelist()}

        # 语义视图  / semantic view  / semantic view
        rep = tools.office_to_json(src, os.path.join(self.tmp, "sem.json"))
        self.assertEqual(rep["mode"], "semantic")
        self.assertEqual(rep["media_sidecars"], 0)
        with open(rep["output"], "r", encoding="utf-8") as fh:
            self.assertEqual(json_mod.load(fh)["kind"], "word")

        # 完整包 + 副文件  / full package + sidecars  / full package + sidecars
        rep = tools.office_to_json(src, os.path.join(self.tmp, "full.json"),
                                   full=True, media=True)
        self.assertGreater(rep["media_sidecars"], 0)
        self.assertTrue(os.path.isdir(os.path.join(self.tmp, "media")))
        # 反向还原：逐 part 字节一致（走同一能力层依赖的 jsonio）  / reverse restore: byte-identical per part (via the same jsonio the capability layer depends on)  / reverse restore: byte-identical per part (via the same jsonio the capability layer depends on)
        from ooxml_bridge import jsonio as oj
        from jsontool import sidefile
        with open(rep["output"], "r", encoding="utf-8") as fh:
            data = json_mod.load(fh)
        with sidefile.base_dir_context(self.tmp):
            pkg = oj.package_from_any_json(data)
        out = os.path.join(self.tmp, "back.docx")
        pkg.save(out)
        with zipfile.ZipFile(out) as zf:
            got = {n: hashlib.sha256(zf.read(n)).hexdigest() for n in zf.namelist()}
        self.assertEqual(expect, got)

        # gzip 输出  / gzip output  / gzip output
        rep = tools.office_to_json(src, os.path.join(self.tmp, "g.json"),
                                   full=True, gzip_out=True)
        self.assertTrue(rep["output"].endswith(".json.gz"))
        with gz.open(rep["output"], "rt", encoding="utf-8") as fh:
            self.assertEqual(json_mod.load(fh)["kind"], "package")


class TestImageTools(TempCase):
    def test_convert_resize_and_metadata(self):
        src = self.p("in.png")
        with open(src, "wb") as fh:
            fh.write(PNG_1PX)
        jpg = self.p("out.jpg")
        rep = tools.image_convert(src, jpg, max_size=(8, 8), quality=85)
        self.assertEqual(rep["output_format"], "jpg")
        self.assertEqual(rep["original_size"], [1, 1])
        from PIL import Image
        with Image.open(jpg) as im:
            self.assertEqual(im.format, "JPEG")
        info = tools.image_info(src)
        self.assertEqual(info["size"], [1, 1])

    def test_unsupported_format(self):
        src = self.p("in.png")
        with open(src, "wb") as fh:
            fh.write(PNG_1PX)
        with self.assertRaises(ValueError):
            tools.image_convert(src, self.p("out.xyz"))


class Test3D(TempCase):
    @staticmethod
    def cube():
        v = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0),
             (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
        f = [(0, 1, 2), (0, 2, 3), (4, 5, 6), (4, 6, 7),
             (0, 1, 5), (0, 5, 4), (1, 2, 6), (1, 6, 5),
             (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7)]
        return tools.Mesh(v, f, "cube")

    def test_obj_roundtrip(self):
        src = self.p("cube.obj")
        tools.write_obj(self.cube(), src)
        mesh = tools.read_obj(src)
        self.assertEqual(len(mesh.vertices), 8)
        self.assertEqual(len(mesh.faces), 12)
        self.assertEqual(mesh.info()["bbox"], [[0.0, 0.0, 0.0], [1.0, 1.0, 1.0]])

    def test_obj_negative_index_and_vt_vn(self):
        src = self.p("neg.obj")
        with open(src, "w", encoding="utf-8") as fh:
            fh.write("v 0 0 0\nv 1 0 0\nv 0 1 0\nvt 0 0\nvn 0 0 1\n"
                     "f -3/1/1 -2/1/1 -1/1/1\n")
        mesh = tools.read_obj(src)
        self.assertEqual(mesh.faces, [(0, 1, 2)])

    def test_stl_binary_roundtrip(self):
        src = self.p("cube.stl")
        tools.write_stl(self.cube(), src)
        mesh = tools.read_model(src)
        self.assertEqual(len(mesh.faces), 12)
        self.assertEqual(len(mesh.vertices), 36)  # STL 每三角独立顶点 / STL has independent vertices per triangle

    def test_glb_roundtrip(self):
        src = self.p("cube.glb")
        rep = tools.write_glb(self.cube(), src)
        self.assertEqual(rep["vertices"], 8)
        self.assertEqual(rep["faces"], 12)
        mesh = tools.read_model(src)
        self.assertEqual(len(mesh.vertices), 8)
        self.assertEqual(len(mesh.faces), 12)
        self.assertEqual(mesh.vertices[1], (1.0, 0.0, 0.0))

    def test_cross_convert_obj_to_glb_to_stl(self):
        obj = self.p("a.obj")
        glb = self.p("b.glb")
        stl = self.p("c.stl")
        tools.write_obj(self.cube(), obj)
        tools.model_convert(obj, glb)
        tools.model_convert(glb, stl)
        mesh = tools.read_model(stl)
        self.assertEqual(len(mesh.faces), 12)
        self.assertEqual(mesh.info()["bbox"], [[0.0, 0.0, 0.0], [1.0, 1.0, 1.0]])

    def test_normalize(self):
        m = self.cube().normalized()
        self.assertEqual(m.info()["bbox"], [[-1.0, -1.0, -1.0], [1.0, 1.0, 1.0]])

    def test_unsupported(self):
        with self.assertRaises(ValueError):
            tools.model_convert(self.p("x.xyz"), self.p("y.obj"))

    # ---- 新格式：PLY / OFF / 3MF / GLTF ----  / new formats: PLY / OFF / 3MF / GLTF  / new formats: PLY / OFF / 3MF / GLTF

    @staticmethod
    def colored_cube():
        m = Test3D.cube()
        m.colors = [(1.0, 0.0, 0.0)] * len(m.vertices)
        return m

    def test_ply_binary_and_ascii_roundtrip(self):
        for binary in (True, False):
            with self.subTest(binary=binary):
                src = self.p("cube_bin.ply" if binary else "cube_asc.ply")
                tools.write_ply(self.cube(), src, binary=binary)
                mesh = tools.read_model(src)
                self.assertEqual(len(mesh.vertices), 8)
                self.assertEqual(len(mesh.faces), 12)
                self.assertAlmostEqual(mesh.vertices[2][0], 1.0, places=5)

    def test_ply_vertex_colors_survive(self):
        src = self.p("colored.ply")
        tools.write_ply(self.colored_cube(), src)
        mesh = tools.read_ply(src)
        self.assertTrue(mesh.info()["vertex_colors"])
        self.assertAlmostEqual(mesh.colors[0][0], 1.0, places=2)
        self.assertAlmostEqual(mesh.colors[0][2], 0.0, places=2)

    def test_off_roundtrip_with_color(self):
        src = self.p("cube.off")
        tools.write_off(self.colored_cube(), src)
        mesh = tools.read_off(src)
        self.assertEqual(len(mesh.faces), 12)
        self.assertTrue(mesh.info()["vertex_colors"])
        # 无色 OFF 也能读  / colorless OFF still parses  / colorless OFF still parses
        plain = self.p("plain.off")
        tools.write_off(self.cube(), plain)
        m2 = tools.read_off(plain)
        self.assertIsNone(m2.colors)

    def test_3mf_roundtrip(self):
        src = self.p("cube.3mf")
        rep = tools.write_3mf(self.cube(), src)
        self.assertEqual(rep["unit"], "millimeter")
        import zipfile
        with zipfile.ZipFile(src) as zf:
            self.assertIn("3D/3dmodel.model", zf.namelist())
            self.assertIn("[Content_Types].xml", zf.namelist())
        mesh = tools.read_3mf(src)
        self.assertEqual(len(mesh.vertices), 8)
        self.assertEqual(len(mesh.faces), 12)
        self.assertAlmostEqual(mesh.vertices[7][2], 1.0, places=5)

    def test_3mf_unit_conversion(self):
        src = self.p("meter.3mf")
        tools.write_3mf(self.cube(), src, unit="meter")
        mesh = tools.read_3mf(src)   # 米 -> 毫米，坐标 x1000 / m -> mm, coords x1000
        self.assertAlmostEqual(mesh.vertices[1][0], 1000.0, places=4)

    def test_glb_color_0_roundtrip(self):
        src = self.p("colored.glb")
        tools.write_glb(self.colored_cube(), src)
        mesh = tools.read_glb(src)
        self.assertTrue(mesh.info()["vertex_colors"])
        self.assertEqual(mesh.colors[0], (1.0, 0.0, 0.0))

    def test_gltf_datauri_read(self):
        """glTF 文本版：buffer 走 data URI 也能读（write_glb 产出转 .gltf）。 / Textual glTF: buffers as data URIs also parse (write_glb output converted to .gltf). / Textual glTF: buffers as data URIs also parse (write_glb output converted to .gltf)."""
        import json as json_mod
        import struct as st
        src = self.p("cube.glb")
        tools.write_glb(self.cube(), src)
        with open(src, "rb") as fh:
            blob = fh.read()
        pos, chunks = 12, {}
        while pos + 8 <= len(blob):
            ln, ct = st.unpack_from("<II", blob, pos)
            pos += 8
            chunks[ct] = blob[pos:pos + ln]
            pos += ln
        gltf = json_mod.loads(chunks[0x4E4F534A].decode())
        gltf["buffers"][0]["uri"] = ("data:application/octet-stream;base64,"
                                     + base64.b64encode(chunks[0x004E4942]).decode())
        gsrc = self.p("cube.gltf")
        with open(gsrc, "w", encoding="utf-8") as fh:
            json_mod.dump(gltf, fh)
        mesh = tools.read_gltf(gsrc)
        self.assertEqual(len(mesh.vertices), 8)
        self.assertEqual(len(mesh.faces), 12)

    def test_full_conversion_chain(self):
        """obj→3mf→ply→off→stl→glb→ply 长链互转不断（面数守恒）。 / obj->3mf->ply->off->stl->glb->ply long chain keeps working (face count conserved). / obj->3mf->ply->off->stl->glb->ply long chain keeps working (face count conserved)."""
        tmp = self.tmp
        src = self.p("chain.obj")
        tools.write_obj(self.cube(), src)
        for chain in ("3mf", "ply", "off", "stl", "glb", "ply"):
            dst = os.path.join(tmp, "chain." + chain)
            tools.model_convert(src, dst)
            mesh = tools.read_model(dst)
            src = dst
        self.assertEqual(len(mesh.faces), 12)


class TestHtmlToDocx(TempCase):
    HTML = """<!doctype html><html><head><title>t</title></head><body>
      <h1>标题一</h1><p>第一段 <b>正文</b>。</p>
      <h2>小标题</h2><ul><li>项目 A</li><li>项目 B</li></ul>
      <table><tr><td>A</td><td>B</td></tr><tr><td>1</td><td>2</td></tr></table>
      <p><img alt="点" src="data:image/png;base64,%s"></p>
      <p>结尾</p></body></html>""" % base64.b64encode(PNG_1PX).decode()

    def test_parse_blocks(self):
        blocks = tools.parse_html(self.HTML)
        self.assertEqual(blocks[0], {"type": "text", "tag": "h1", "text": "标题一"})
        self.assertIn({"type": "image", "src": self.HTML.split('src="')[1].split('"')[0],
                       "alt": "点"}, blocks)
        self.assertTrue(any(b["type"] == "table_end" for b in blocks))

    def test_html_to_docx(self):
        out = self.p("page.docx")
        rep = tools.html_to_docx(self.HTML, out)
        self.assertEqual(rep["paragraph"], 6)   # h1,p,h2,li,li,p
        self.assertEqual(rep["table"], 1)
        self.assertEqual(rep["image"], 1)
        from docx import Document
        d = Document(out)
        texts = [p.text for p in d.paragraphs]
        self.assertIn("标题一", texts)
        self.assertIn("第一段 正文。", texts)
        self.assertEqual(len(d.tables), 1)
        self.assertEqual(d.tables[0].cell(0, 0).text, "A")
        self.assertEqual(len(d.inline_shapes), 1)

    def test_html_from_file_with_relative_image(self):
        img = self.p("pic.png")
        with open(img, "wb") as fh:
            fh.write(PNG_1PX)
        html_file = self.p("page.html")
        with open(html_file, "w", encoding="utf-8") as fh:
            fh.write('<p>图</p><img src="pic.png" alt="x">')
        out = self.p("file.docx")
        rep = tools.html_to_docx(html_file, out, is_file=True)
        self.assertEqual(rep["image"], 1)

    def test_plain_text(self):
        t = tools.html_plain_text("<h1>H</h1><p>P</p><li>L</li>")
        self.assertIn("# H", t)
        self.assertIn("- L", t)


class TestImageCompress(TempCase):
    def _noisy_png(self, path):
        from PIL import Image
        im = Image.new("RGB", (240, 160))
        for x in range(240):
            for y in range(160):
                im.putpixel((x, y), ((x * 11) % 256, (y * 17) % 256,
                                     ((x + y) * 7) % 256))
        im.save(path)

    def test_compress_to_target_kb(self):
        src = self.p("in.png")
        self._noisy_png(src)
        src_kb = os.path.getsize(src) / 1024
        dst = self.p("out.jpg")
        rep = tools.image_compress(src, dst, target_kb=30)
        self.assertTrue(os.path.isfile(dst))
        self.assertEqual(rep["output_format"], "jpg")
        self.assertLessEqual(rep["bytes"] / 1024, 31)  # 允许 1KB 误差
        self.assertIn("ratio", rep)

    def test_compress_png_and_quality_only(self):
        src = self.p("in.png")
        self._noisy_png(src)
        dst = self.p("lossy.png")
        rep = tools.image_compress(src, dst, quality=60)
        self.assertEqual(rep["output_format"], "png")
        self.assertTrue(os.path.getsize(dst) > 0)

    def test_compress_unsupported(self):
        src = self.p("in.png")
        self._noisy_png(src)
        with self.assertRaises(ValueError):
            tools.image_compress(src, self.p("out.gif"))


class TestMarkdown(TempCase):
    MD = ("# 标题\n\n正文 **粗体** 与 `代码`。\n\n"
          "| 列A | 列B |\n| --- | --- |\n| 1 | 2 |\n\n"
          "- 项目一\n- 项目二\n\n```python\nprint('hi')\n```\n")

    def test_md_to_html(self):
        html = tools.md_to_html(self.MD)
        self.assertIn("<h1>", html)
        self.assertIn("<table>", html)
        self.assertIn("<strong>", html)
        full = tools.md_to_html(self.MD, full=True)
        self.assertIn("<!DOCTYPE html>", full)
        self.assertIn("charset", full)

    def test_md_to_docx_roundtrip(self):
        out = self.p("md.docx")
        rep = tools.md_to_docx(self.MD, out)
        self.assertEqual(rep["source_kind"], "markdown")
        from docx import Document
        d = Document(out)
        texts = [p.text for p in d.paragraphs if p.text.strip()]
        self.assertIn("标题", texts)
        self.assertTrue(any("粗体" in t for t in texts))
        self.assertEqual(len(d.tables), 1)

    def test_docx_to_md(self):
        out = self.p("src.docx")
        tools.md_to_docx(self.MD, out)
        md = tools.docx_to_md(out)
        self.assertIn("# 标题", md)
        self.assertIn("| 列A | 列B |", md)
        self.assertIn("项目一", md)

    def test_html_to_md(self):
        html = "<h2>小标题</h2><p>段落</p><ul><li>条目</li></ul>"
        md = tools.html_to_md(html)
        self.assertIn("## 小标题", md)
        self.assertIn("- 条目", md)

    def test_md_from_file(self):
        src = self.p("in.md")
        with open(src, "w", encoding="utf-8") as fh:
            fh.write(self.MD)
        html = tools.md_to_html(src, is_file=True)
        self.assertIn("<h1>", html)
        text = tools.md_plain_text(src, is_file=True)
        self.assertNotIn("**", text)


class TestToolbox(unittest.TestCase):
    """百宝箱：图片处理 + 编码/哈希/文本工具。 / Toolbox: image processing + encoding/hash/text tools. / Toolbox: image processing + encoding/hash/text tools."""

    @classmethod
    def setUpClass(cls):
        import tempfile
        from PIL import Image
        cls.d = tempfile.mkdtemp(prefix="toolbox-")
        cls.src = os.path.join(cls.d, "in.png")
        Image.new("RGB", (200, 120), (100, 150, 200)).save(cls.src)

    def test_image_resize_keeps_ratio(self):
        rep = tools.image_resize(self.src, os.path.join(self.d, "r.png"), width=100)
        self.assertEqual(rep["size"], [100, 60])
        rep2 = tools.image_resize(self.src, os.path.join(self.d, "r2.png"), height=60)
        self.assertEqual(rep2["size"], [100, 60])
        with self.assertRaises(ValueError):
            tools.image_resize(self.src, os.path.join(self.d, "x.png"))

    def test_image_rotate_and_crop(self):
        rep = tools.image_rotate(self.src, os.path.join(self.d, "rot.png"), 90, hflip=True)
        self.assertEqual(rep["size"], [120, 200])
        rep = tools.image_crop(self.src, os.path.join(self.d, "c.png"), 10, 10, 150, 100)
        self.assertEqual(rep["box"], [10, 10, 150, 100])
        with self.assertRaises(ValueError):
            tools.image_crop(self.src, os.path.join(self.d, "x.png"), 5, 5, 3, 1)

    def test_image_watermark_and_ico(self):
        rep = tools.image_watermark(self.src, os.path.join(self.d, "w.png"), "水印",
                                    position="mc")
        self.assertEqual(rep["position"], "mc")
        rep = tools.image_to_ico(self.src, os.path.join(self.d, "i.ico"))
        self.assertIn(16, rep["sizes"])
        with open(os.path.join(self.d, "i.ico"), "rb") as fh:
            self.assertEqual(fh.read(4), b"\x00\x00\x01\x00")   # ICO 魔数 / ICO magic

    def test_image_base64_roundtrip(self):
        du = tools.image_to_base64(self.src)
        self.assertTrue(du.startswith("data:image/png;base64,"))
        back = tools.base64_to_image(du, os.path.join(self.d, "back.png"))
        self.assertEqual(back["size"], [200, 120])

    def test_encode_and_hash(self):
        import hashlib
        self.assertEqual(tools.b64_text("你好", True), "5L2g5aW9")
        self.assertEqual(tools.b64_text("5L2g5aW9", False), "你好")
        self.assertEqual(tools.hash_text("abc"), hashlib.md5(b"abc").hexdigest())
        self.assertEqual(tools.hash_text("abc", "sha256")[:16], "ba7816bf8f01cfea")
        with open(self.src, "rb") as fh:
            self.assertEqual(tools.hash_file(self.src),
                             hashlib.md5(fh.read()).hexdigest())
        self.assertEqual(tools.url_text("a b&c"), "a%20b%26c")
        self.assertEqual(tools.url_text("a%20b", False), "a b")
        self.assertEqual(tools.unicode_text("汉"), "\\u6c49")
        self.assertEqual(tools.unicode_text("\\u6c49", False), "汉")
        self.assertEqual(tools.radix_convert("ff", 16, 10), "255")
        self.assertEqual(tools.radix_convert("255", 10, 2), "11111111")
        with self.assertRaises(ValueError):
            tools.radix_convert("z", 16, 10)

    def test_timestamp_uuid_password_json(self):
        import datetime
        ts = tools.timestamp_convert("2026-11-29 09:00:00", True)
        self.assertTrue(ts.isdigit())
        self.assertIn("2026-11-29", tools.timestamp_convert(ts))
        u = tools.uuid_gen(3)
        self.assertEqual(len(u), 3)
        self.assertEqual(len(set(u)), 3)
        pw = tools.password_gen(16, symbols=False, count=2)
        self.assertEqual(len(pw), 2)
        self.assertTrue(all(len(p) == 16 for p in pw))
        self.assertEqual(tools.json_format('{"b":1,"a":2}', indent=2),
                         '{\n  "b": 1,\n  "a": 2\n}')
        self.assertEqual(tools.json_format('{"a": 1}', compact=True), '{"a":1}')
        with self.assertRaises(ValueError):
            tools.json_format("not json")

    def test_text_tools(self):
        self.assertEqual(tools.text_dedupe("a\nb\na\nc"), "a\nb\nc")
        self.assertEqual(tools.text_sort_lines("3\n1\n20", numeric=True), "1\n3\n20")
        self.assertEqual(tools.text_remove_blank_lines("a\n\nb\n  \nc"), "a\nb\nc")
        self.assertEqual(tools.text_extract("go https://a.io x b@x.cn 42", "url"),
                         "https://a.io")
        self.assertEqual(tools.text_extract("mail b@x.cn", "email"), "b@x.cn")
        st = tools.text_stats("你好 world 123!")
        self.assertEqual((st["han"], st["letters"], st["digits"], st["words"]),
                         (2, 5, 3, 3))
        self.assertEqual(tools.text_case("hello world", "title"), "Hello World")
        rep = tools.text_replace("aXbXc", "X", "-")
        self.assertEqual((rep["text"], rep["replacements"]), ("a-b-c", 2))
        rep = tools.text_replace("a1b22c", r"\d+", "#", regex=True)
        self.assertEqual((rep["text"], rep["replacements"]), ("a#b#c", 2))
        self.assertEqual(tools.text_reverse("abc"), "cba")



if __name__ == "__main__":
    unittest.main(verbosity=2)
