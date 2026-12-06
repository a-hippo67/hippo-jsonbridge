"""jsontool（链式门面 + GUI）回归测试。  / jsontool (chained facade + GUI) regression tests.  / jsontool (chained facade + GUI) regression tests.

跑法：python tests/test_jsontool.py  / Run: python tests/test_jsontool.py  / Run: python tests/test_jsontool.py
约定：测试红了就是没做完，不许删断言变绿。  / Rule: a red test means the work is not done; deleting assertions to go green is forbidden.  / Rule: a red test means the work is not done; deleting assertions to go green is forbidden.
"""
from __future__ import annotations

import base64
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

SAMPLES = os.path.join(ROOT, "tests", "samples")  # 合并后 ooxml 样例在 tests/samples/ / merged ooxml samples live in tests/samples/
FIX = os.path.join(ROOT, "tests", "fixtures")
OUT = os.path.join(ROOT, "out")

import jsontool  # noqa: E402


def tmp(name: str) -> str:
    os.makedirs(OUT, exist_ok=True)
    return os.path.join(OUT, name)


class TestNamespaceLookup(unittest.TestCase):
    def test_groups_cover_exts(self):
        g = jsontool.groups()
        for ext in ("docx", "xlsx", "pptx", "png", "wav", "zip", "txt", "pdf", "stl"):
            self.assertIn(ext, g[jsontool._find(ext).name])

    def test_unknown_ext_raises(self):
        with self.assertRaises(jsontool.UnknownFormat):
            jsontool._find("zzz")

    def test_namespace_path_check(self):
        with self.assertRaises(jsontool.BuildError):
            jsontool.word.json("tests/fixtures/solid.png")
        with self.assertRaises(jsontool.BuildError):
            jsontool.image.tran({"kind": "text"}, "x.docx")


class TestWordChain(unittest.TestCase):
    def test_json_and_tran_roundtrip(self):
        obj = jsontool.word.json(os.path.join(SAMPLES, "sample.docx"))
        self.assertEqual(obj["kind"], "ooxml-package")
        out = tmp("jt_word.docx")
        flow = jsontool.word.tran(obj, out).verify()
        self.assertIn(flow.done()["verdict"], ("byte-identical", "content-level"))
        from docx import Document
        Document(out)          # 第三方库能读开 / a third-party lib can open it

    def test_semantic_json_builds_docx(self):
        semantic = {
            "kind": "word",
            "blocks": [
                {"type": "paragraph", "style": "Heading 1", "text": "链式生成的文档"},
                {"type": "paragraph", "text": "jsontool.word.tran({}, path)"},
                {"type": "paragraph", "runs": [
                    {"text": "粗体", "bold": True}, {"text": " 与普通文本"}]},
            ],
        }
        out = tmp("jt_semantic.docx")
        jsontool.word.tran(semantic, out)
        from docx import Document
        d = Document(out)
        texts = [p.text for p in d.paragraphs]
        self.assertIn("链式生成的文档", texts)
        self.assertIn("粗体 与普通文本", texts)
        self.assertTrue(d.paragraphs[2].runs[0].bold)

    def test_open_edit_tran_verify(self):
        flow = jsontool.word.open(os.path.join(SAMPLES, "sample.docx"))
        pkg = flow.json()["content"]["package"]
        n_before = len(pkg["parts"])
        # 约定：编辑包对象后要删 native，否则 build 走原字节、编辑被无视  / rule: after editing a package object, delete native, or build uses the raw bytes and the edit is ignored  / rule: after editing a package object, delete native, or build uses the raw bytes and the edit is ignored
        flow.json()["content"]["native"] = None
        flow.edit(lambda o: o["content"]["package"]["parts"].append(
            {"name": "/docProps/custom-marker.xml",
             "content_type": "application/xml",
             "data": {"encoding": "base64",
                      "data": base64.b64encode(b"<marker/>").decode()}}))
        flow.tran(tmp("jt_edit2.docx")).verify()
        back = jsontool.word.json(tmp("jt_edit2.docx"))
        self.assertEqual(len(back["content"]["package"]["parts"]), n_before + 1)
        self.assertIn("/docProps/custom-marker.xml",
                      [p["name"] for p in back["content"]["package"]["parts"]])

    def test_excel_semantic_chain(self):
        semantic = {
            "kind": "sheet",
            "sheets": [{"name": "链式", "rows": [
                [{"ref": "A1", "value": "项目"}, {"ref": "B1", "value": 42}],
                [{"ref": "A2", "value": "率"}, {"ref": "B2", "value": 0.25}],
            ]}],
        }
        out = tmp("jt_sem.xlsx")
        jsontool.excel.tran(semantic, out)
        import openpyxl
        wb = openpyxl.load_workbook(out)
        self.assertEqual(wb["链式"]["B1"].value, 42)
        self.assertEqual(wb["链式"]["B2"].value, 0.25)


class TestPptRich(unittest.TestCase):
    def test_semantic_pptx_builds_with_rich_shapes(self):
        """语义 JSON 现在能生成 pptx（含图片/公式/表格/形状），并由 python-pptx 读回。 / Semantic JSON can now generate a pptx (images/formulas/tables/shapes included), read back by python-pptx. / Semantic JSON can now generate a pptx (images/formulas/tables/shapes included), read back by python-pptx."""
        png = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFAAH/q842iQAAAABJRU5ErkJggg==")
        semantic = {
            "kind": "slide", "size": {"width": 13.33, "height": 7.5},
            "slides": [{"title": "富能力", "shapes": [
                {"type": "textbox", "text": "文字", "x": 1, "y": 1.5},
                {"type": "shape", "kind": "rect", "text": "形状", "x": 4, "y": 1.5},
                {"type": "picture", "data": base64.b64encode(png).decode(),
                 "ext": "png", "x": 7, "y": 1.5},
                {"type": "math", "expr": "frac(a,b)", "x": 1, "y": 3},
                {"type": "table", "rows": [["A", "B"], ["1", "2"]], "x": 4, "y": 3},
            ]}],
        }
        out = tmp("jt_sem_rich.pptx")
        jsontool.ppt.tran(semantic, out).verify()
        from pptx import Presentation
        prs = Presentation(out)
        self.assertEqual(len(prs.slides), 1)
        names = [sh.name for sh in prs.slides[0].shapes]
        self.assertTrue(any("Picture" in n for n in names), names)
        import zipfile
        s = zipfile.ZipFile(out).read("ppt/slides/slide1.xml").decode("utf-8")
        self.assertIn('Requires="a14"', s)      # 公式的 MC Choice / MC Choice for formulas
        self.assertIn("a14:m", s)               # DrawingML 上下文里的 OMML 容器 / OMML container in DrawingML context
        self.assertIn("m:f", s)                 # OMML 分式（a14:m 内直接放 OMML） / OMML fraction (OMML placed directly inside a14:m)
        self.assertIn("a:blip", s)              # 图片 / picture
        self.assertIn("a:tbl", s)               # 表格 / table

    def test_full_json_pptx_roundtrips(self):
        obj = jsontool.ppt.json(os.path.join(SAMPLES, "sample.pptx"))
        out = tmp("jt_ppt.pptx")
        jsontool.ppt.tran(obj, out).verify()
        self.assertEqual(jsontool.ppt.json(out)["kind"], "ooxml-package")


class TestOtherNamespaces(unittest.TestCase):
    def test_image_pixel_only_chain(self):
        obj = jsontool.image.json(os.path.join(FIX, "alpha.png"))
        obj["content"]["native"] = None          # 强制像素重编码 / force pixel re-encode
        out = tmp("jt_pixel.png")
        jsontool.image.tran(obj, out)
        from PIL import Image
        img = Image.open(out)
        self.assertEqual((img.width, img.height, img.mode), (6, 6, "RGBA"))

    def test_audio_edit_chain(self):
        flow = jsontool.audio.open(os.path.join(FIX, "track.mp3"))
        flow.set("content", "id3v1", "title", value="链式改的标题")
        out = tmp("jt_track.mp3")
        flow.tran(out)
        again = jsontool.audio.json(out)
        # ID3v1 无编码声明：中文按简中惯例以 GBK 字节写回，读回是 latin-1 视图  / ID3v1 has no encoding declaration: Chinese is written back as GBK bytes per Simplified-Chinese convention; reading back yields a latin-1 view  / ID3v1 has no encoding declaration: Chinese is written back as GBK bytes per Simplified-Chinese convention; reading back yields a latin-1 view
        title_gbk = again["content"]["id3v1"]["title"].encode("latin-1").decode("gbk")
        self.assertEqual(title_gbk, "链式改的标题")

    def test_archive_nested_docx(self):
        obj = jsontool.archive.json(os.path.join(FIX, "bundle.zip"))
        entry = next(e for e in obj["content"]["entries"] if e["name"] == "docs/sample.docx")
        self.assertEqual(entry["object"]["kind"], "ooxml-package")
        out = tmp("jt_bundle.zip")
        jsontool.archive.tran(obj, out).verify()
        import zipfile
        with zipfile.ZipFile(out) as zf:
            self.assertIn("docs/sample.docx", zf.namelist())

    def test_wav_roundtrip_byte_identical(self):
        flow = jsontool.audio.open(os.path.join(FIX, "tone.wav"))
        self.assertEqual(flow.json()["kind"], "audio-pcm")
        flow.roundtrip()
        self.assertEqual(flow.done()["verdict"], "byte-identical")


class TestFlowBasics(unittest.TestCase):
    def test_set_dotted_and_edit(self):
        flow = jsontool.audio.open(os.path.join(FIX, "track.mp3"))
        flow.set("content.id3v1.album", value="点分路径")
        self.assertEqual(flow.json()["content"]["id3v1"]["album"], "点分路径")
        flow.edit(lambda o: o["content"]["id3v1"].update(year="1999"))
        self.assertEqual(flow.json()["content"]["id3v1"]["year"], "1999")

    def test_edit_kind_loss_raises(self):
        flow = jsontool.text.open(os.path.join(FIX, "note.txt"))
        with self.assertRaises(jsontool.BuildError):
            flow.edit(lambda o: o.pop("kind"))

    def test_done_requires_report(self):
        flow = jsontool.word.open(os.path.join(SAMPLES, "sample.docx"))
        with self.assertRaises(jsontool.BuildError):
            flow.done()


class TestGuiSmoke(unittest.TestCase):
    """无头 GUI：不开 mainloop，直接驱动方法。 / Headless GUI: no mainloop; methods driven directly. / Headless GUI: no mainloop; methods driven directly."""

    @classmethod
    def setUpClass(cls):
        import tkinter as tk
        try:
            cls.root = tk.Tk()
        except tk.TclError:
            raise unittest.SkipTest("无显示环境")
        cls.root.withdraw()
        from jsontool.gui import JsonToolApp
        cls.app = JsonToolApp(cls.root)
        cls.root.update()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def test_01_view_docx(self):
        self.app.load_path(os.path.join(SAMPLES, "sample.docx"))
        text = self.app.editor.get("1.0", "end-1c")
        self.assertIn("ooxml-package", text)
        self.assertTrue(self.app.tree.get_children(""))
        self.assertIn("docx", self.app.status.get())

    def test_02_tran_from_editor(self):
        rep = self.app.tran_to(tmp("jt_gui.docx"))
        self.assertTrue(os.path.exists(rep["output"]))
        from docx import Document
        Document(rep["output"])          # 第三方库能读开 / a third-party lib can open it

    def test_03_edit_and_rebuild(self):
        obj = json.loads(self.app.editor.get("1.0", "end-1c"))
        obj["meta"]["sha256"] = obj["meta"]["sha256"]      # 原样；只验证可再应用 / unchanged; only verify it can be re-applied
        self.app.editor.delete("1.0", "end")
        self.app.editor.insert("1.0", json.dumps(obj, ensure_ascii=False, indent=2))
        applied = self.app.apply_editor()
        self.assertEqual(applied["kind"], "ooxml-package")
        rep = self.app.tran_to(tmp("jt_gui2.docx"))
        from docx import Document
        Document(rep["output"])

    def test_04_bad_json_rejected(self):
        self.app.editor.delete("1.0", "end")
        self.app.editor.insert("1.0", "{not json")
        with self.assertRaises(ValueError):
            self.app.apply_editor()

    def test_05_roundtrip_reports(self):
        self.app.load_path(os.path.join(FIX, "tone.wav"))
        rep = self.app.roundtrip()
        self.assertEqual(rep["verdict"], "byte-identical")
        self.assertIn("byte-identical", self.app.report.get("1.0", "end"))


class TestSemanticPptCompatibility(unittest.TestCase):
    """真实语义 JSON 的字段兼容：EMU 坐标 / shape 别名 / font / 多行 / 背景。 / Field compatibility of a real semantic JSON: EMU coords / shape aliases / font / multiline / background. / Field compatibility of a real semantic JSON: EMU coords / shape aliases / font / multiline / background."""

    def test_emu_coords_font_multiline_background_and_shapes(self):
        import zipfile
        data = {
            "kind": "slide",
            "slides": [{
                "background": "#F0F4FF",
                "shapes": [
                    {"type": "shape", "shape": "rightArrow", "fill": "#0066FF",
                     "line": "none", "x": 800000, "y": 1400000,
                     "w": 1000000, "h": 500000},
                    {"type": "shape", "shape": "roundRect", "fill": "#F5F5F5",
                     "line": "#E0E0E0", "x": 6200000, "y": 1400000,
                     "w": 4000000, "h": 2500000},
                    {"type": "textbox", "text": "第一行\n第二行",
                     "font": {"name": "Microsoft YaHei", "size": 28,
                              "bold": True, "italic": True, "color": "#0066FF"},
                     "x": 800000, "y": 3000000, "w": 5000000, "h": 1500000},
                ]}],
        }
        out = tmp("jt_emu_compat.pptx")
        flow = jsontool.ppt.tran(data, out).verify()
        self.assertEqual(flow.done()["verdict"], "byte-identical")
        from pptx import Presentation
        prs = Presentation(out)
        self.assertEqual(len(prs.slides), 1)
        slide = prs.slides[0]
        # 坐标按 EMU 解析（0.87 英寸），不是乘 914400 跑飞  / coords parsed as EMU (0.87 inch), not runaway-multiplied by 914400  / coords parsed as EMU (0.87 inch), not runaway-multiplied by 914400
        sh = [s for s in slide.shapes if s.has_text_frame and "第一行" in s.text_frame.text][0]
        self.assertAlmostEqual(sh.left / 914400, 800000 / 914400, places=2)
        self.assertEqual(len(sh.text_frame.paragraphs), 2)  # \n -> 2 paragraphs
        run = sh.text_frame.paragraphs[0].runs[0]
        self.assertEqual(run.font.name, "Microsoft YaHei")
        self.assertTrue(run.font.bold)
        self.assertTrue(run.font.italic)
        s = zipfile.ZipFile(out).read("ppt/slides/slide1.xml").decode("utf-8")
        self.assertIn("rightArrow", s)
        self.assertIn("roundRect", s)
        self.assertIn("<p:bg>", s)
        self.assertIn("sz=\"2800\"", s)       # 28pt -> hundredths of a point
        self.assertIn("noFill", s)            # line:"none"


class TestSidefile(unittest.TestCase):
    """副文件五模式（binary/text/local/url/base64）+ 导出 + 端到端。 / Five sidecar modes (binary/text/local/url/base64) + export + end-to-end. / Five sidecar modes (binary/text/local/url/base64) + export + end-to-end."""

    def setUp(self):
        import io
        import shutil
        import tempfile
        from PIL import Image
        self.sf = jsontool.sidefile
        self.d = tempfile.mkdtemp(prefix="sidefile-")
        self.addCleanup(shutil.rmtree, self.d, True)
        buf = io.BytesIO()
        Image.new("RGB", (6, 4), (200, 30, 30)).save(buf, "PNG")
        self.png = buf.getvalue()

    def _write(self, name: str, data) -> str:
        p = os.path.join(self.d, name)
        mode = "wb" if isinstance(data, bytes) else "w"
        with open(p, mode, encoding=None if mode == "wb" else "utf-8") as fh:
            fh.write(data)
        return p

    def test_base64_dict_and_shorthand(self):
        b64 = base64.b64encode(self.png).decode()
        m1 = self.sf.load_media({"$media": b64, "kind": "base64"})
        m2 = self.sf.load_media("data:image/png;base64," + b64)
        self.assertEqual(m1.data, self.png)
        self.assertEqual(m2.data, self.png)
        self.assertEqual(m2.ext, "png")

    def test_binary_sidecar_relative_to_base_dir(self):
        self._write("img1.png", self.png)
        with self.sf.base_dir_context(self.d):
            m = self.sf.load_media({"$media": "img1.png", "kind": "binary"})
        self.assertEqual(m.data, self.png)

    def test_text_kind(self):
        self._write("note.txt", "你好，副文件")
        with self.sf.base_dir_context(self.d):
            m = self.sf.load_media({"$media": "note.txt", "kind": "text"})
        self.assertEqual(m.data, "你好，副文件".encode("utf-8"))

    def test_local_absolute_path(self):
        p = self._write("abs.png", self.png)
        m = self.sf.load_media({"$media": p, "kind": "local"})
        self.assertEqual(m.data, self.png)

    def test_url_download_and_cache(self):
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        payload = self.png

        class H(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *a):
                pass

        srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        url = "http://127.0.0.1:%d/img.png" % srv.server_address[1]
        m1 = self.sf.load_media({"$media": url, "kind": "url"})
        self.assertEqual(m1.data, self.png)
        self.assertTrue(m1.cached_path and os.path.isfile(m1.cached_path))
        # 关掉服务器再读一次 -> 命中缓存  / stop the server, read again -> cache hit  / stop the server, read again -> cache hit
        srv.shutdown()
        m2 = self.sf.load_media({"$media": url, "kind": "url"})
        self.assertEqual(m2.data, self.png)

    def test_url_disabled(self):
        self.sf.set_allow_net(False)
        try:
            with self.assertRaises(self.sf.SidefileError):
                self.sf.load_media({"$media": "https://example.com/a.png", "kind": "url"})
        finally:
            self.sf.set_allow_net(True)

    def test_export_sidecars_and_equivalence(self):
        b64 = base64.b64encode(self.png).decode()
        obj = {"kind": "word", "blocks": [
            {"type": "picture", "data": "data:image/png;base64," + b64},
            {"type": "picture", "data": b64, "ext": "png"},
        ]}
        out, files = self.sf.export_sidecars(obj, self.d, min_len=64)
        self.assertEqual(len(files), 2)
        # 新协议：path 是包内路径，type=file，data 指向副文件；不再产出 $media  / new protocol: path is the in-package path, type=file, data points at the sidecar; $media no longer produced  / new protocol: path is the in-package path, type=file, data points at the sidecar; $media no longer produced
        self.assertEqual(out["blocks"][0]["data"]["type"], "file")
        self.assertTrue(out["blocks"][0]["data"]["path"].startswith("files/blob-1."))
        self.assertTrue(out["blocks"][1]["data"]["path"].startswith("files/blob-2."))
        # 短字符串不受影响  / short strings unaffected  / short strings unaffected
        obj2 = {"note": "short", "list": [1, "ok"]}
        out2, f2 = self.sf.export_sidecars(obj2, self.d)
        self.assertEqual((out2, f2), (obj2, []))
        # 引用可解析回同样的字节  / the reference resolves back to the same bytes  / the reference resolves back to the same bytes
        with self.sf.base_dir_context(self.d):
            for blk in out["blocks"]:
                self.assertEqual(self.sf.load_media(blk["data"]).data, self.png)
        # 端到端：内联版与副文件版转出的 docx 媒体一致  / end-to-end: docx media identical between the inline and sidecar versions  / end-to-end: docx media identical between the inline and sidecar versions
        inline = {"kind": "word", "title": "t", "blocks": [
            {"type": "picture", "data": "data:image/png;base64," + b64, "width": 72}]}
        sidecar = {"kind": "word", "title": "t", "blocks": [
            dict(out["blocks"][0], type="picture", width=72)]}
        a = tmp("sf_inline.docx"); b = tmp("sf_side.docx")
        with self.sf.base_dir_context(self.d):
            jsontool.word.tran(sidecar, b).done()
        jsontool.word.tran(inline, a).done()
        import zipfile
        za = zipfile.ZipFile(a); zb = zipfile.ZipFile(b)
        ma = [n for n in za.namelist() if n.startswith("word/media/")]
        mb = [n for n in zb.namelist() if n.startswith("word/media/")]
        self.assertEqual(ma, mb)
        self.assertEqual(za.read(ma[0]), zb.read(mb[0]))


class TestLowMemory(unittest.TestCase):
    """低内存模式：spill 落盘、峰值统计、往返自证、gzip 输入。 / Low-memory mode: spill to disk, peak stats, roundtrip self-check, gzip input. / Low-memory mode: spill to disk, peak stats, roundtrip self-check, gzip input."""

    def setUp(self):
        import shutil
        import tempfile
        self.spill = jsontool.spill
        self.d = tempfile.mkdtemp(prefix="lowmem-")
        self.addCleanup(shutil.rmtree, self.d, True)

    def test_spill_unspill_gzip_and_plain(self):
        import json as _json
        obj = {"中文": "测试", "list": list(range(500)), "nested": {"a": {"b": 1}}}
        p1 = self.spill.spill(obj, os.path.join(self.d, "a.json"), gzip_on=True)
        self.assertTrue(p1.endswith(".json.gz"))
        self.assertEqual(self.spill.unspill(p1), obj)
        p2 = self.spill.spill(obj, os.path.join(self.d, "b.json"), gzip_on=False)
        self.assertEqual(self.spill.unspill(p2), obj)
        # 落盘文件确实是合法 gzip  / the written file really is valid gzip  / the written file really is valid gzip
        import gzip
        with gzip.open(p1, "rt", encoding="utf-8") as fh:
            self.assertEqual(_json.load(fh), obj)

    def test_memory_watch_peak_positive(self):
        with self.spill.MemoryWatch() as w:
            _ = "y" * (2 * 1024 * 1024)          # 新分配 ~2MB（新字符串） / fresh ~2MB allocation (new string)
            del _
        self.assertGreater(w.peak_mb, 1.0)
        self.assertIn("peak_mb", w.report())

    def test_low_mem_roundtrip_docx(self):
        rep = self.spill.low_mem_roundtrip(os.path.join(SAMPLES, "sample.docx"))
        self.assertIn(rep["verdict"], ("byte-identical", "content-level", "rebuilt"))
        self.assertGreater(rep["peak_mb"], 0.0)
        self.assertIn("source_sha256", rep)

    def test_tran_from_gz_json(self):
        import argparse
        import zipfile
        from jsontool import cli
        obj = {"kind": "word", "title": "低内存", "blocks": [
            {"type": "paragraph", "text": "从 .json.gz 转换"}]}
        gz = self.spill.spill(obj, os.path.join(self.d, "in.json"), gzip_on=True)
        out = os.path.join(self.d, "out.docx")
        args = argparse.Namespace(input=gz, output=out, group=None,
                                  no_net=False, low_mem=True)
        rc = cli.cmd_tran(args)
        self.assertEqual(rc, 0)
        self.assertTrue(zipfile.ZipFile(out).testzip() is None)
        import docx as _docx
        doc = _docx.Document(out)
        self.assertIn("从 .json.gz 转换", doc.paragraphs[0].text)
        self.assertIn("低内存", doc.core_properties.title)


if __name__ == "__main__":
    unittest.main(verbosity=2)
