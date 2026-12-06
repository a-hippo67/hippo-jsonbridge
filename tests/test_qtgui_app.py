"""qtgui 主界面无头回归：真建 QApplication、真建 5 标签、真跑各能力动作。  / qtgui main-window headless regression: really builds QApplication, really builds 5 tabs, really runs the capability actions.  / qtgui main-window headless regression: really builds QApplication, really builds 5 tabs, really runs the capability actions.

跑法：python tests/test_qtgui_app.py（自动设 QT_QPA_PLATFORM=offscreen，不弹窗）  / Run: python tests/test_qtgui_app.py (sets QT_QPA_PLATFORM=offscreen automatically; no dialogs)  / Run: python tests/test_qtgui_app.py (sets QT_QPA_PLATFORM=offscreen automatically; no dialogs)
"""
from __future__ import annotations

import base64
import json
import math
import os
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")

from PySide6.QtWidgets import QApplication, QStackedWidget  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
import make_fixtures  # noqa: E402
SAMPLES = os.path.join(os.path.dirname(ROOT), "ooxml-bridge", "samples")

app = QApplication.instance() or QApplication([])

from qtgui.app import MainWindow  # noqa: E402
from qtgui.viewer3d import Viewer3D  # noqa: E402
from qtgui import tools  # noqa: E402


class TestMainWindow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.win = MainWindow()

    def test_tabs(self):
        """三级工具树首页 + 旧栈接口仍可用。 / Three-level tool tree home + legacy stack interfaces still work. / Three-level tool tree home + legacy stack interfaces still work."""
        stack = self.win.findChild(QStackedWidget)
        self.assertIsNotNone(stack)
        from qtgui.toolbrowser import TOOL_TREE, flatten_tools
        keys = {x["key"] for x in flatten_tools()}
        self.assertIn("image_convert", keys)
        self.assertIn("image_restore", keys)
        self.assertIn("long_image", keys)
        self.assertIn("filepreview", keys)
        self.assertEqual(len(keys), len(flatten_tools()))  # 无重复 key / no duplicate keys
        self.assertEqual(self.win.home.tree.topLevelItemCount(), len(TOOL_TREE))
        self.win.show_page("md")
        self.assertIs(self.win.stack.currentWidget(), self.win.pages["md"])
        self.win.show_home()
        self.assertIs(self.win.stack.currentWidget(), self.win.pages["json"])

    def test_split_layout_switches_page(self):
        """左树右页：点三级节点 -> 右侧切页，不弹窗；左栏可隐藏恢复。 / Left tree + right page: clicking a third-level node switches pages, no dialog; the left pane hides/restores. / Left tree + right page: clicking a third-level node switches pages, no dialog; the left pane hides/restores."""
        page = self.win.open_tool("long_image")
        self.assertIsNotNone(page)
        self.assertIs(self.win.stack.currentWidget(), page)
        self.assertIs(page, self.win.pages["long_image"])
        self.win.open_tool("filepreview")
        self.assertIs(self.win.stack.currentWidget(), self.win.pages["filepreview"])
        self.win.show_home()
        self.assertIs(self.win.stack.currentWidget(), self.win.pages["json"])
        self.assertTrue(self.win.tree_visible)
        self.win.toggle_tree()
        self.assertFalse(self.win.tree_visible)
        self.assertFalse(self.win.splitter.widget(0).isVisible())
        self.win.toggle_tree()
        self.assertTrue(self.win.tree_visible)

    def test_web_service_start_stop(self):
        """WebModeTool 进程内服务：真监听、真 HTTP 响应、真停止。 / WebModeTool in-process service: really listens, really answers HTTP, really stops. / WebModeTool in-process service: really listens, really answers HTTP, really stops."""
        import socket as _socket
        import urllib.request
        tab = self.win.webmode_tab
        with _socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            free_port = probe.getsockname()[1]
        tab.host_combo.setCurrentIndex(0)  # 仅本机 / local only
        tab.port_spin.setValue(free_port)
        tab.on_web()
        self.assertIsNotNone(tab.httpd)
        try:
            with urllib.request.urlopen(
                    "http://127.0.0.1:%d/" % free_port, timeout=10) as resp:
                self.assertEqual(resp.status, 200)
                self.assertIn(b"text/html", resp.headers.get("Content-Type", "").encode())
            self.assertIn("已启动", tab.report_box.toPlainText())
        finally:
            tab.on_web_stop()
        self.assertIsNone(tab.httpd)
        self.assertFalse(tab.b_stop.isEnabled())

    def test_low_mem_switch(self):
        from jsontool import spill
        old = spill.low_mem_enabled()
        try:
            self.win.low_mem_action.setChecked(True)
            self.assertTrue(spill.low_mem_enabled())
            self.win.low_mem_action.setChecked(False)
            self.assertFalse(spill.low_mem_enabled())
        finally:
            spill.set_low_mem(old)

    def test_json_workbench_load_docx(self):
        flow = self.win.json_tab.load_path(os.path.join(SAMPLES, "sample.docx"))
        self.assertIsNotNone(flow.json())
        self.assertGreater(self.win.json_tab.tree.topLevelItemCount(), 0)
        self.assertIn("kind", self.win.json_tab.editor.toPlainText())
        self.assertIn("已打开", self.win.json_tab.report_box.toPlainText())

    def test_json_workbench_apply_edit(self):
        self.win.json_tab.load_path(os.path.join(SAMPLES, "sample.docx"))
        obj = __import__("json").loads(self.win.json_tab.editor.toPlainText())
        obj["_gui_test_marker"] = 123
        self.win.json_tab.editor.setPlainText(__import__("json").dumps(obj))
        self.win.json_tab.on_apply()
        self.assertIn("applied", self.win.json_tab.report_box.toPlainText())
        self.assertIsNotNone(self.win.json_tab.flow.obj.get("_gui_test_marker"))

    # ---------------------------------------------------- 工作台新能力  / workbench new capabilities  / workbench new capabilities
    FIXTURES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "tests", "fixtures")

    def _load_txt(self):
        path = os.path.join(self.FIXTURES, "note.txt")
        make_fixtures.main()
        return self.win.json_tab.load_path(path)

    def test_json_workbench_graph_view(self):
        """图形化标签：打开文件即出节点图，层数 >= 2，双击编辑回写 JSON。 / Graph tab: opening a file yields a node graph with >= 2 levels; double-click edits write back to JSON. / Graph tab: opening a file yields a node graph with >= 2 levels; double-click edits write back to JSON."""
        from qtgui.graphview import layout_graph
        tab = self.win.json_tab
        self._load_txt()
        self.assertEqual(tab.tabs.count(), 3)
        nodes = tab.graph._graph["nodes"]
        self.assertGreater(len(nodes), 3)
        self.assertGreaterEqual(tab.graph._graph["levels"], 2)
        # 双击编辑入口（绕开输入框，直接调信号槽逻辑）  / double-click edit entry (bypassing the input dialog, calling the signal-slot logic directly)  / double-click edit entry (bypassing the input dialog, calling the signal-slot logic directly)
        tab._on_graph_edit("$.content.lines", "42")
        self.assertIn("42", tab.editor.toPlainText())
        # 回写后图同步刷新  / the graph refreshes in sync after writeback  / the graph refreshes in sync after writeback
        self.assertIn("42", json.dumps(
            [n["label"] for n in tab.graph._graph["nodes"]], ensure_ascii=False))

    def test_json_workbench_spill_unspill(self):
        """压缩（gzip 落盘）-> 还原，kind 不丢。 / Compress (gzip to disk) -> restore; kind is preserved. / Compress (gzip to disk) -> restore; kind is preserved."""
        tab = self.win.json_tab
        self._load_txt()
        with tempfile.TemporaryDirectory() as d:
            gz = os.path.join(d, "note.json.gz")
            rep = tab.spill_json(gz)
            self.assertTrue(os.path.isfile(gz))
            self.assertLess(rep["gz_size"], rep["plain_size"])
            self.assertEqual(tab.last_output, os.path.abspath(gz))
            tab.editor.setPlainText("{}")   # 破坏现场，验证还原真的从盘上读 / dirty the scene; verify restore really re-reads from disk
            obj = tab.unspill_path(gz)
            self.assertEqual(obj["kind"], "text")
            self.assertIn('"text"', tab.editor.toPlainText())

    def test_json_workbench_convert(self):
        """转换为格式：txt -> md，文本内容保真。 / Convert to format: txt -> md, text content preserved. / Convert to format: txt -> md, text content preserved."""
        tab = self.win.json_tab
        self._load_txt()
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "note.md")
            rep = tab.convert_to(out)
            self.assertTrue(os.path.isfile(out))
            obj = json.loads(json.dumps(tab.flow.json()))
            src_text = json.loads(
                self.win.json_tab.editor.toPlainText())["content"]["text"]
            import jsontool as jt
            rebuilt = jt.open_flow(out).json()
            self.assertEqual(rebuilt["content"]["text"], src_text)

    def test_json_workbench_preview(self):
        """通用预览：图像/文本/视频/音频/3D/二进制各自识别。 / Generic preview: image/text/video/audio/3D/binary each detected. / Generic preview: image/text/video/audio/3D/binary each detected."""
        tab = self.win.json_tab
        make_fixtures.main()
        self.assertEqual(tab._preview_file(os.path.join(self.FIXTURES, "solid.png"))
                         ["preview"], "image")
        self.assertEqual(tab._preview_file(os.path.join(self.FIXTURES, "note.txt"))
                         ["preview"], "text")
        self.assertEqual(tab._preview_file(os.path.join(self.FIXTURES, "clip.mp4"))
                         ["preview"], "video")
        # 深度报告已贯通到 JsonWorkbench 预览页（流元数据来自 ffmpeg）  / the deep report reaches the JsonWorkbench preview page (stream metadata from ffmpeg)  / the deep report reaches the JsonWorkbench preview page (stream metadata from ffmpeg)
        self.assertIn("【流元数据】", tab.preview_text.toPlainText())
        self.assertEqual(tab._preview_file(os.path.join(self.FIXTURES, "tone.wav"))
                         ["preview"], "audio")
        self.assertIn("【逐声道统计】", tab.preview_text.toPlainText())
        self.assertEqual(tab._preview_file(os.path.join(self.FIXTURES, "mesh.ply"))
                         ["preview"], "mesh")
        self.assertIn("【拓扑】", tab.preview_text.toPlainText())

    def test_graphview_pure_functions(self):
        """布局与回写纯函数：同输入同输出、路径含列表下标、坏路径抛 KeyError。 / Layout & writeback pure functions: same input same output, paths with list indices, bad paths raise KeyError. / Layout & writeback pure functions: same input same output, paths with list indices, bad paths raise KeyError."""
        from qtgui.graphview import layout_graph, apply_edit, parse_scalar
        obj = {"a": {"b": 1}, "c": [10, 20], "d": None}
        g1 = layout_graph(obj, max_nodes=3)
        g2 = layout_graph(obj, max_nodes=3)
        self.assertEqual([n["path"] for n in g1["nodes"]],
                         [n["path"] for n in g2["nodes"]])
        self.assertTrue(g1["truncated"])   # 3 节点上限触底 / hit the 3-node cap
        full = layout_graph(obj)
        self.assertFalse(full["truncated"])
        leaf_x = [round(n["x"]) for n in full["nodes"] if n["leaf"]]
        self.assertEqual(len(leaf_x), len(set(leaf_x)))
        apply_edit(obj, "$.c[1]", 99)
        self.assertEqual(obj["c"][1], 99)
        with self.assertRaises(KeyError):
            apply_edit(obj, "$.nope.x", 1)
        self.assertEqual(parse_scalar("42"), 42)
        self.assertEqual(parse_scalar("3.5"), 3.5)
        self.assertIsNone(parse_scalar("null"))
        self.assertIs(parse_scalar("true"), True)
        self.assertEqual(parse_scalar('"hi"'), "hi")
        self.assertEqual(parse_scalar("你好"), "你好")   # 非标量保持原字符串 / non-scalar keeps the original string

    def test_doc_summary_action(self):
        tab = self.win.doc_tab
        tab.path_edit.setText(os.path.join(SAMPLES, "sample.xlsx"))
        tab.on_summary()
        self.assertGreater(tab.tree.topLevelItemCount(), 2)
        labels = [tab.tree.topLevelItem(i).text(0) for i in range(tab.tree.topLevelItemCount())]
        self.assertIn("sheets", labels)

    def test_image_action(self):
        tab = self.win.image_tab
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "in.png")
            with open(src, "wb") as fh:
                fh.write(base64.b64decode(
                    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGP4z8DwHwAFAAH/iZk9HQAAAABJRU5ErkJggg=="))
            tab.src.setText(src)
            tab.dst.setText(os.path.join(d, "out.jpg"))
            tab.on_convert()
            self.assertTrue(os.path.isfile(tab.dst.text()))
            self.assertIn("output_format", tab.report_box.toPlainText())

    def test_html_to_docx_action(self):
        tab = self.win.html_tab
        tab.src.clear()
        tab.code.setPlainText("<h1>界面测试</h1><p>正文</p><table><tr><td>X</td></tr></table>")
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "page.docx")
            # 绕开文件对话框：直接调能力层 + 校验报告区写入  / bypass the file dialog: call the capability layer directly + verify the report area was written  / bypass the file dialog: call the capability layer directly + verify the report area was written
            rep = tab._guard(tab.report_box,
                             lambda: tools.html_to_docx(tab.code.toPlainText(), out))
            self.assertEqual(rep["table"], 1)
            self.assertTrue(os.path.isfile(out))
            self.assertIn("界面测试", tab.report_box.toPlainText())

    def test_preview_html(self):
        tab = self.win.html_tab
        tab.src.clear()
        tab.code.setPlainText("<h2>预览标题</h2>")
        tab.on_preview()
        self.assertIn("已渲染预览", tab.report_box.toPlainText())

    def test_image_compress_action(self):
        tab = self.win.compress_tab
        with tempfile.TemporaryDirectory() as d:
            from PIL import Image
            src = os.path.join(d, "in.png")
            im = Image.new("RGB", (120, 80), (30, 60, 90))
            im.save(src)
            tab.src.setText(src)
            tab.dst.setText(os.path.join(d, "small.jpg"))
            tab.target_kb.setValue(0)
            tab.on_compress()
            self.assertTrue(os.path.isfile(tab.dst.text()))
            self.assertIn("output_format", tab.report_box.toPlainText())

    def test_json_to_office_action(self):
        tab = self.win.json2office_tab
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "data.json")
            with open(src, "w", encoding="utf-8") as fh:
                fh.write(json.dumps({"kind": "word", "blocks": [
                    {"type": "paragraph", "text": "界面测试"}]}))
            out = os.path.join(d, "data.docx")
            tab.src.setText(src)
            tab.dst.setText(out)
            tab.fmt.setCurrentText("docx")
            tab.on_convert()
            self.assertTrue(os.path.isfile(out))
            from docx import Document
            self.assertIn("界面测试", " ".join(p.text for p in Document(out).paragraphs))

    def test_md_action(self):
        tab = self.win.md_tab
        tab.src.clear()
        tab.code.setPlainText("# 标题\n\n正文 **粗体**")
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "md.docx")
            rep = tab._guard(tab.report_box,
                             lambda: tools.md_to_docx(tab.code.toPlainText(), out))
            self.assertEqual(rep["source_kind"], "markdown")
            from docx import Document
            self.assertIn("标题", " ".join(p.text for p in Document(out).paragraphs))
        # 反向：docx → md 写回编辑区  / reverse: docx -> md written into the editor  / reverse: docx -> md written into the editor
        tab.on_docx_to_md if False else None  # 文件对话框无法无头点击，能力层已在 tools 测试覆盖 / file dialogs can't be clicked headless; capability covered by tools tests

    def test_md_preview_action(self):
        tab = self.win.md_tab
        tab.src.clear()
        tab.code.setPlainText("## 预览标题")
        tab.on_preview()
        self.assertIn("已渲染 Markdown 预览", tab.report_box.toPlainText())

    def test_webengine_real_pdf_and_png(self):
        """无头 WebEngine 真渲染：PDF 头正确 + PNG 抓图非空。 / Headless WebEngine really renders: correct PDF header + non-empty PNG grab. / Headless WebEngine really renders: correct PDF header + non-empty PNG grab."""
        from PySide6.QtCore import QUrl, QEventLoop, QTimer
        tab = self.win.html_tab
        if not tab._web_ok():
            self.skipTest("QtWebEngine 不可用")
        tab.src.clear()
        tab.code.setPlainText("<h1>真渲染测试</h1><p>Hello</p>")
        tab.web.setHtml(tab.code.toPlainText(), QUrl("file:///"))
        loop = QEventLoop(); QTimer.singleShot(1200, loop.quit); loop.exec()
        with tempfile.TemporaryDirectory() as d:
            pdf = os.path.join(d, "t.pdf")
            done = []
            tab.web.page().printToPdf(lambda data: done.append(bytes(data)))
            loop2 = QEventLoop(); QTimer.singleShot(15000, loop2.quit)
            chk = QTimer(); chk.timeout.connect(lambda: (done and loop2.quit())); chk.start(100)
            loop2.exec(); chk.stop()
            self.assertTrue(done, "printToPdf 超时")
            self.assertEqual(done[0][:5], b"%PDF-")
            with open(pdf, "wb") as fh:
                fh.write(done[0])
            png = os.path.join(d, "t.png")
            pix = tab.web.grab()
            self.assertGreater(pix.width(), 0)
            self.assertTrue(pix.save(png, "PNG"))
            self.assertGreater(os.path.getsize(png), 0)


class TestViewer3D(unittest.TestCase):
    @staticmethod
    def make_cube():
        return tools.Mesh(
            [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0),
             (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)],
            [(0, 1, 2), (0, 2, 3), (4, 5, 6), (4, 6, 7),
             (0, 1, 5), (0, 5, 4), (1, 2, 6), (1, 6, 5),
             (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7)])

    def test_render_and_interact(self):
        v = Viewer3D()
        v.resize(400, 300)
        v.set_mesh(self.make_cube())
        self.assertIsNotNone(v.mesh)
        self.assertEqual(v.mesh.info()["faces"], 12)
        v.reset_view()
        self.assertEqual((v.ax, v.ay, v.zoom), (-0.5, 0.6, 1.0))
        # 真渲染一帧（离屏 QPixmap 触发 paintEvent）  / really render a frame (offscreen QPixmap triggers paintEvent)  / really render a frame (offscreen QPixmap triggers paintEvent)
        from PySide6.QtGui import QPixmap
        pix = QPixmap(400, 300)
        pix.fill()
        v.render(pix)
        self.assertFalse(pix.isNull())
        v.clear()
        self.assertIsNone(v.mesh)

    def test_orbit_clamps_pitch(self):
        """俯仰截断在 ±89°，偏航不限制（turntable 可无限转）。 / Pitch clamped to ±89°, yaw unlimited (turntable may spin forever). / Pitch clamped to ±89°, yaw unlimited (turntable may spin forever)."""
        v = Viewer3D()
        v.orbit(0.0, 99.0)
        self.assertLessEqual(v.ax, math.radians(89.0) + 1e-9)
        v.orbit(0.0, -99.0)
        self.assertGreaterEqual(v.ax, -math.radians(89.0) - 1e-9)
        ay0 = v.ay
        v.orbit(2.5, 0.0)
        self.assertAlmostEqual(v.ay, ay0 + 2.5)

    def test_view_presets(self):
        v = Viewer3D()
        v.orbit(1.0, 0.8)
        v.set_view("front")
        self.assertAlmostEqual(v.ax, 0.0)
        self.assertAlmostEqual(v.ay, 0.0)
        v.set_view("right")
        self.assertAlmostEqual(v.ay, math.pi / 2)
        v.set_view("top")
        self.assertAlmostEqual(v.ax, -math.pi / 2, places=2)
        v.set_view("iso")
        self.assertEqual((v.ax, v.ay), (-0.5, 0.6))
        # 预设同时复位 pan/zoom  / presets also reset pan/zoom  / presets also reset pan/zoom
        v.pan_by(50, -30)
        v.zoom_by(2.0)
        v.set_view("front")
        self.assertEqual(v.pan, [0.0, 0.0])
        self.assertEqual(v.zoom, 1.0)

    def test_pan_and_zoom_bounds(self):
        v = Viewer3D()
        v.pan_by(30, -20)
        v.pan_by(-10, 5)
        self.assertEqual(v.pan, [20.0, -15.0])
        for _ in range(60):
            v.zoom_out()
        self.assertEqual(v.zoom, Viewer3D.ZOOM_MIN)
        for _ in range(80):
            v.zoom_in()
        self.assertEqual(v.zoom, Viewer3D.ZOOM_MAX)

    def test_wireframe_and_turntable_toggle(self):
        v = Viewer3D()
        self.assertFalse(v.wireframe)
        self.assertTrue(v.toggle_wireframe())
        self.assertFalse(v.toggle_wireframe())
        self.assertFalse(v.turntable)
        self.assertTrue(v.toggle_turntable())
        ay0 = v.ay
        v._tick()          # 手动推一帧，不依赖真实定时器 / manually tick one frame; no real timer needed
        self.assertNotEqual(v.ay, ay0)
        self.assertFalse(v.toggle_turntable())

    def test_rotate_point_pure_math(self):
        from qtgui.viewer3d import rotate_point, clamp_pitch
        # 前视图（ax=ay=0）下 +x 仍指向 +x  / in the front view (ax=ay=0), +x still points to +x  / in the front view (ax=ay=0), +x still points to +x
        self.assertAlmostEqual(rotate_point((1, 0, 0), 0.0, 0.0)[0], 1.0)
        # 偏航 90° 把 +x 转到 -z  / yaw 90° rotates +x onto -z  / yaw 90° rotates +x onto -z
        x, y, z = rotate_point((1, 0, 0), 0.0, math.pi / 2)
        self.assertAlmostEqual(x, 0.0, places=6)
        self.assertAlmostEqual(z, -1.0, places=6)
        self.assertEqual(clamp_pitch(10.0), math.radians(89.0))
        self.assertEqual(clamp_pitch(-10.0), -math.radians(89.0))


if __name__ == "__main__":
    unittest.main(verbosity=2)
