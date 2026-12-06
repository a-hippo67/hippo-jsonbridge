"""扩充能力回归：三级工具树新节点 + 3D 视频 + PDF/Office/笔记 + Web anim3d。 / Extended-capability regression: new three-level tree nodes + 3D video + PDF/Office/notes + Web anim3d. / Extended-capability regression: new three-level tree nodes + 3D video + PDF/Office/notes + Web anim3d."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
SAMPLES = os.path.join(os.path.dirname(ROOT), "ooxml-bridge", "samples")

from qtgui import tools  # noqa: E402
from qtgui.toolbrowser import TOOL_TREE, flatten_tools  # noqa: E402


class TestToolTree(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])
        from qtgui.app import MainWindow
        cls.win = MainWindow()

    def test_first_level_nodes(self):
        cats = [c for c, _, _ in TOOL_TREE]
        self.assertEqual(cats, ["图片工具", "文档工具", "3D工具",
                                "视频音频工具", "笔记", "扩展工具"])
        self.assertNotIn("其他工具", cats)

    def test_all_keys_open(self):
        items = flatten_tools()
        keys = [i["key"] for i in items]
        self.assertEqual(len(keys), len(set(keys)), "工具 key 有重复")
        for key in keys:
            self.assertIn(key, self.win.FACTORIES, "缺工厂：%s" % key)
        for key in keys:
            page = self.win.open_tool(key)
            self.assertIsNotNone(page, "打不开：%s" % key)
        self.assertIs(self.win.stack.currentWidget(), self.win.pages[keys[-1]])

    def test_image_formats_and_office_split(self):
        keys = {i["key"] for i in flatten_tools()}
        for ext in ("png", "jpg", "jpeg", "webp", "bmp", "gif", "tiff", "ico"):
            self.assertIn("image_to_%s" % ext, keys)
        for kind in ("docx", "xlsx", "pptx"):
            self.assertIn("json_to_%s" % kind, keys)
            self.assertIn("%s_to_json" % kind, keys)
            self.assertIn("office_merge_%s" % kind, keys)
            self.assertIn("office_split_%s" % kind, keys)
        for key in ("pdf_info", "pdf_merge", "pdf_split", "pdf_render", "pdf_from_img",
                    "note_info", "note_convert", "preview_run", "editor",
                    "cli_embed", "webmode", "anim3d"):
            self.assertIn(key, keys)


class TestPdfTools(unittest.TestCase):
    def setUp(self):
        import pymupdf
        self.d = tempfile.mkdtemp(prefix="pdf -")
        self.src = os.path.join(self.d, "a.pdf")
        doc = pymupdf.open()
        for i in range(2):
            p = doc.new_page()
            p.insert_text((40, 40), "Page %d" % (i + 1))
        doc.save(self.src)
        doc.close()

    def test_read_merge_split_render(self):
        info = tools.pdf_read(self.src)
        self.assertEqual(info["pages"], 2)
        self.assertEqual(len(info["page_sizes"]), 2)
        merged = tools.pdf_merge([self.src, self.src], os.path.join(self.d, "m.pdf"))
        self.assertEqual(merged["pages"], 4)
        parts = tools.pdf_split(self.src, self.d)
        self.assertEqual(len(parts["parts"]), 2)
        ranges = tools.pdf_split(self.src, self.d, mode="ranges", ranges="1-2")
        self.assertEqual(len(ranges["parts"]), 1)
        imgs = tools.pdf_render(self.src, self.d, dpi=60)
        self.assertEqual(len(imgs["rendered"]), 2)
        back = tools.images_to_pdf(
            [os.path.join(self.d, f) for f in imgs["rendered"]],
            os.path.join(self.d, "back.pdf"))
        self.assertEqual(back["pages"], 2)


class TestOfficeCombine(unittest.TestCase):
    def test_merge_split_all_kinds(self):
        for kind in ("docx", "xlsx", "pptx"):
            with self.subTest(kind=kind):
                src = os.path.join(SAMPLES, "sample." + kind)
                if not os.path.isfile(src):
                    self.skipTest("缺样例 %s" % src)
                d = tempfile.mkdtemp(prefix="office -")
                merged = tools.office_merge([src, src], os.path.join(d, "m." + kind))
                self.assertEqual(merged["inputs"], 2)
                self.assertGreater(merged["bytes"], 0)
                parts = tools.office_split(os.path.join(d, "m." + kind), d)
                self.assertGreater(len(parts["parts"]), 0)


class TestNotes(unittest.TestCase):
    def test_read_convert(self):
        src = os.path.join(os.path.dirname(ROOT), "note-encode", "hinote",
                           "docs", "Example.hinote")
        if not os.path.isfile(src):
            self.skipTest("缺 .hinote 样例")
        info = tools.notes_read(src)
        self.assertEqual(info["source"], "hinote")
        self.assertGreater(info["pages"], 0)
        out = os.path.join(tempfile.mkdtemp(prefix="notes -"), "ex.json")
        rep = tools.notes_convert(src, "json", out)
        self.assertTrue(os.path.isfile(out))
        self.assertIn("decisions", rep)


class TestAnim3D(unittest.TestCase):
    def setUp(self):
        from jsontool import anim3d
        self.a = anim3d
        self.scene = anim3d.sample_scene("solar")
        self.d = tempfile.mkdtemp(prefix="anim3d -")

    def test_validate_scene(self):
        self.a.validate_scene(self.scene)
        bad = {"kind": "anim3d", "objects": [{"id": "x", "shape": "wat"}]}
        with self.assertRaises(ValueError):
            self.a.validate_scene(bad)
        bad2 = {"kind": "anim", "objects": []}
        with self.assertRaises(ValueError):
            self.a.validate_scene(bad2)

    def test_all_shapes_render(self):
        from PIL import Image
        for shape in self.a.SHAPES:
            with self.subTest(shape=shape):
                sc = {"kind": "anim3d",
                      "objects": [{"id": "o", "shape": shape, "color": "#ff0000"}],
                      "camera": {"position": [0, 0, 5]}}
                im = self.a.render_frame(sc, 0, (120, 90))
                self.assertIsInstance(im, Image.Image)
                self.assertEqual(im.size, (120, 90))

    def test_eval_camera_moves(self):
        st0 = self.a.eval_at(self.scene, 0.0)
        st3 = self.a.eval_at(self.scene, 3.0)
        self.assertNotEqual(st0["camera"]["position"], st3["camera"]["position"])
        self.assertNotEqual(st0["objects"]["ball"]["position"],
                            st3["objects"]["ball"]["position"])

    def test_outputs(self):
        gif = self.a.render_gif(self.scene, os.path.join(self.d, "a.gif"),
                                fps=6, scale=0.4)
        self.assertGreater(gif["frames"], 2)
        html = self.a.anim3d_to_html(self.scene, os.path.join(self.d, "a.html"),
                                     fps=6, scale=0.4)
        with open(html["dst"], "r", encoding="utf-8") as fh:
            self.assertIn("data:image/png;base64,", fh.read())
        mp4 = self.a.anim3d_to_mp4(self.scene, os.path.join(self.d, "a.mp4"),
                                   fps=8, scale=0.4, use_tts=False)
        with open(mp4["dst"], "rb") as fh:
            self.assertIn(b"ftyp", fh.read(16))

    def test_2d_untouched(self):
        from jsontool import anim
        scene = anim.sample_scene("math")
        self.assertEqual(scene["kind"], "anim")
        self.assertIn("sprites", scene)
        self.a.validate_scene(self.scene)  # 3D 与 2D 共存不冲突 / 3D and 2D coexist without conflict


class TestWebAnim3D(unittest.TestCase):
    def test_service_anim3d(self):
        from web.service import Service
        d = tempfile.mkdtemp(prefix="web3d -")
        s = Service(d)
        scene = __import__("jsontool.anim3d", fromlist=["sample_scene"]).sample_scene("solar")
        rep = s.put(scene, name="scene3d")
        self.assertTrue(rep["ok"])
        did = rep["data"]["id"]
        got = s.anim3d(did, fmt="gif", fps=6, scale=0.3)
        self.assertTrue(got["ok"], got.get("error"))
        self.assertTrue(got["data"]["files"])


if __name__ == "__main__":
    unittest.main()
