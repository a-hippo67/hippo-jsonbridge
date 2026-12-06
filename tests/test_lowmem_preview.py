"""低内存模式 + 通用预览器的无头回归（不启 GUI 窗口）。 / Headless regression for low-memory mode + the generic previewer (no GUI window). / Headless regression for low-memory mode + the generic previewer (no GUI window)."""
from __future__ import annotations

import gzip
import json
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from fileobj.blob import equal_files, sha256, sha256_file
from jsontool import spill
from qtgui.filepreview import analyze, hexdump, waveform_png

FIX = os.path.join(ROOT, "tests", "fixtures")


class TestLowMemory(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="lowmem2-")
        self.addCleanup(shutil.rmtree, self.d, True)

    def test_streaming_hash_matches_in_memory(self):
        p = os.path.join(self.d, "blob.bin")
        raw = os.urandom(300000)
        with open(p, "wb") as fh:
            fh.write(raw)
        self.assertEqual(sha256_file(p, chunk=997), sha256(raw))
        self.assertTrue(equal_files(p, p))
        q = os.path.join(self.d, "other.bin")
        with open(q, "wb") as fh:
            fh.write(raw + b"x")
        self.assertFalse(equal_files(p, q))

    def test_global_flag_and_context(self):
        old = spill.low_mem_enabled()
        try:
            spill.set_low_mem(True)
            self.assertTrue(spill.low_mem_enabled())
            with spill.low_mem_context(False):
                self.assertFalse(spill.low_mem_enabled())
            self.assertTrue(spill.low_mem_enabled())
        finally:
            spill.set_low_mem(old)

    def test_low_mem_convert_matches_normal(self):
        src = os.path.join(self.d, "in.json")
        with open(src, "w", encoding="utf-8") as fh:
            json.dump({"kind": "word", "title": "低内存", "blocks": [
                {"type": "paragraph", "text": "落盘再读回，产物一致"}]}, fh)
        a = os.path.join(self.d, "normal.docx")
        b = os.path.join(self.d, "low.docx")
        import jsontool
        obj = json.load(open(src, encoding="utf-8"))
        jsontool._find("docx").tran(obj, a)
        rep = spill.low_mem_convert(src, b)
        self.assertTrue(zip_ok(a) and zip_ok(b))
        self.assertTrue(equal_files(a, b))
        self.assertGreaterEqual(rep["peak_mb"], 0.0)

    def test_low_mem_to_json_and_roundtrip(self):
        src = os.path.join(ROOT, "tests", "samples", "sample.docx")
        out = os.path.join(self.d, "back.json")
        rep = spill.low_mem_to_json(src, out)
        self.assertTrue(os.path.isfile(out))
        with open(out, encoding="utf-8") as fh:
            self.assertIn(json.load(fh)["kind"], ("word", "ooxml-package"))
        self.assertIn("peak_mb", rep)
        r = spill.low_mem_roundtrip(src)
        self.assertIn(r["verdict"], ("byte-identical", "content-level", "rebuilt"))
        self.assertIn("source_sha256", r)


class TestFilePreview(unittest.TestCase):
    def test_analyze_all_kinds(self):
        cases = [
            ("solid.png", "image"), ("note.txt", "text"), ("tone.wav", "audio"),
            ("clip.mp4", "video"), ("mesh.ply", "mesh"), ("tone.ogg", "audio"),
            ("stage.sb3", "archive"), ("app.ico", "image"),
        ]
        for name, kind in cases:
            p = os.path.join(FIX, name)
            if not os.path.exists(p):
                continue
            self.assertEqual(analyze(p)["kind"], kind, name)

    def test_waveform_and_hex(self):
        p = os.path.join(FIX, "tone.wav")
        png = waveform_png(p)
        self.assertTrue(png and png.startswith(b"\x89PNG"))
        h = hexdump(p, limit=64)
        self.assertIn("00000000", h)
        self.assertEqual(len(h.splitlines()), 4)


def zip_ok(path: str) -> bool:
    import zipfile
    with zipfile.ZipFile(path) as z:
        return z.testzip() is None


if __name__ == "__main__":
    unittest.main(verbosity=2)
