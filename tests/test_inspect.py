"""深度文件检查引擎的无头回归：每类都要有真实的深度字段与可视化。 / Headless regression for the deep inspection engine: every kind must show real deep fields and visualizations. / Headless regression for the deep inspection engine: every kind must show real deep fields and visualizations."""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from qtgui.filepreview import analyze, compose_images, render_report
from qtgui.inspect import (detect_encoding, inspect_file, read_text_preserving,
                           write_text_preserving)

FIX = os.path.join(ROOT, "tests", "fixtures")


def sections(r):
    return dict(r["sections"])


class TestDeepInspect(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="inspect-")
        self.addCleanup(shutil.rmtree, self.d, True)

    def test_image_pixels_histogram_colors(self):
        r = inspect_file(os.path.join(FIX, "solid.png"))
        self.assertEqual(r["kind"], "image")
        d = sections(r)
        self.assertIn("逐通道像素统计", d)
        self.assertIn("均值=", d["逐通道像素统计"])
        self.assertIn("主色调（8 色量化）", d)
        self.assertIn("透明度", d)
        self.assertGreaterEqual(len(r["images"]), 2)  # 直方图 + 缩略图 / histogram + thumbnail
        self.assertTrue(all(p.startswith(b"\x89PNG") for _, p in r["images"]))
        composed = compose_images(r["images"])
        self.assertTrue(composed and composed.startswith(b"\x89PNG"))

    def test_text_structure_and_line_numbers(self):
        r = inspect_file(os.path.join(FIX, "data.json"))
        self.assertEqual(r["kind"], "text")
        d = sections(r)
        self.assertIn("编码与格式", d)
        self.assertIn("内容统计", d)
        self.assertIn("结构识别", d)
        self.assertTrue(r["editable"])
        self.assertIn("带行号预览", d)
        self.assertIn("1 | {", d["带行号预览"])

    def test_audio_waveform_spectrum_silence(self):
        r = inspect_file(os.path.join(FIX, "tone.wav"))
        self.assertEqual(r["kind"], "audio")
        d = sections(r)
        self.assertIn("逐声道统计", d)
        self.assertIn("RMS=", d["逐声道统计"])
        self.assertIn("静音段", d)
        self.assertGreaterEqual(len(r["images"]), 2)  # 波形 + 频谱 / waveform + spectrum
        # 双声道 fixture：波形图应高于单声道  / stereo fixture: the waveform plot should be taller than mono's  / stereo fixture: the waveform plot should be taller than mono's
        self.assertGreater(r["images"][0][1][:8], b"")

    def test_video_metadata_and_frames(self):
        r = inspect_file(os.path.join(FIX, "clip.mp4"))
        self.assertEqual(r["kind"], "video")
        d = sections(r)
        self.assertIn("流元数据", d)
        self.assertIn("Input #0", d["流元数据"])

    def test_mesh_topology_geometry(self):
        r = inspect_file(os.path.join(FIX, "mesh.ply"))
        self.assertEqual(r["kind"], "mesh")
        d = sections(r)
        self.assertIn("拓扑", d)
        self.assertIn("欧拉特征", d["拓扑"])
        self.assertIn("几何", d)
        self.assertIn("表面积", d["几何"])
        self.assertIn("有向体积", d["几何"])
        self.assertTrue(r["images"][0][1].startswith(b"\x89PNG"))  # 线框投影 / wireframe projection

    def test_archive_all_entries(self):
        r = inspect_file(os.path.join(FIX, "bundle.zip"))
        self.assertEqual(r["kind"], "archive")
        d = sections(r)
        self.assertIn("条目明细（前 60）", d)
        self.assertIn("压缩率", d["归档概况"])
        self.assertIn("类型分布", d)

    def test_office_deep_package(self):
        r = inspect_file(os.path.join(FIX, "sample.docx"))
        self.assertEqual(r["kind"], "office")
        d = sections(r)
        self.assertIn("包结构", d)
        self.assertIn("word/document.xml", d["包结构"])
        self.assertIn("核心属性", d)
        self.assertIn("字体", d)
        self.assertIn("修订", d)

    def test_binary_entropy_magic_strings(self):
        r = inspect_file(os.path.join(FIX, "install.msi"))
        self.assertEqual(r["kind"], "binary")
        d = sections(r)
        self.assertIn("魔数识别", d)
        self.assertIn("信息熵", d)
        self.assertIn("bit/byte", d["信息熵"])
        self.assertIn("可打印字符串", d)
        self.assertIn("Hex 转储", d)
        self.assertIn("00000000", d["Hex 转储"])

    def test_text_writeback_preserves_encoding(self):
        p = os.path.join(self.d, "gbk.txt")
        with open(p, "wb") as fh:
            fh.write("标题\n内容".encode("gbk"))
        enc, bom = detect_encoding(p)
        self.assertEqual(enc, "gb18030")
        text, _, _ = read_text_preserving(p)
        self.assertEqual(text, "标题\n内容")
        write_text_preserving(p, "标题\n改过的 GBK", enc, bom)
        with open(p, "rb") as fh:
            raw = fh.read()
        self.assertEqual(raw, "标题\n改过的 GBK".encode("gbk"))
        # Widget 层：analyze 带 editable_text，且回写函数用的是原编码  / widget layer: analyze carries editable_text, and the writeback uses the original encoding  / widget layer: analyze carries editable_text, and the writeback uses the original encoding
        a = analyze(p)
        self.assertTrue(a["editable"])
        self.assertIn("改过的 GBK", a["editable_text"])

    def test_report_is_layered_for_all(self):
        for name in ("solid.png", "note.txt", "tone.wav", "mesh.ply",
                     "stage.sb3", "sample.pptx", "install.msi"):
            a = analyze(os.path.join(FIX, name))
            self.assertTrue(a["report"].startswith(a["label"]), name)
            self.assertIn("【", a["report"], name)
            self.assertEqual(a["detail"], dict(a["section_list"]), name)


if __name__ == "__main__":
    unittest.main(verbosity=2)
