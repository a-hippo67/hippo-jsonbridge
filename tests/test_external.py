"""外接文件协议 v2 回归：path/type/data + add 通用端口。  / External file protocol v2 regression: path/type/data + the universal add port.  / External file protocol v2 regression: path/type/data + the universal add port.

跑法：python tests/test_external.py  / Run: python tests/test_external.py  / Run: python tests/test_external.py
"""
from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from jsontool import external, sidefile  # noqa: E402
from fileobj.blob import unblob  # noqa: E402
from jsontool.cli import main as cli_main  # noqa: E402


class Resp(io.BytesIO):
    def __init__(self, data, ctype="image/jpeg"):
        super().__init__(data)
        self.headers = {"Content-Type": ctype}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


def jpeg_bytes():
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (8, 4), (200, 30, 40)).save(buf, "jpeg")
    return buf.getvalue()


class TestExternal(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="external-test-")

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ---------------------------------------------------------- 基础类型  / basic types  / basic types
    def test_is_external_and_parse(self):
        self.assertFalse(external.is_external({"$media": "a.png", "kind": "binary"}))
        self.assertFalse(external.is_external({"path": "a.txt", "type": "txt"}))
        node = {"path": r"files\a.txt", "type": "TXT", "data": "hi", "add": None}
        self.assertTrue(external.is_external(node))
        ref = external.parse(node)
        self.assertEqual((ref.path, ref.type), (r"files\a.txt", "txt"))

    def test_dex_bits(self):
        ef = external.resolve({"path": "files/a.bin", "type": "dex",
                               "data": "01100010111010110011011010001011"})
        self.assertEqual(ef.data, bytes.fromhex("62eb368b"))
        self.assertEqual(ef.path, "files/a.bin")
        # 不足 8 位尾部补 0  / pad short tails (< 8 chars) with 0  / pad short tails (< 8 chars) with 0
        ef2 = external.resolve({"path": "a.bin", "type": "dex", "data": "1 0000"})
        self.assertEqual(ef2.data, b"\x80")

    def test_txt_utf8(self):
        ef = external.resolve({"path": "files/a.txt", "type": "txt",
                               "data": "this is example 中文"})
        self.assertEqual(ef.data, "this is example 中文".encode("utf-8"))

    def test_file_local(self):
        src = os.path.join(self.tmp, "src.txt")
        with open(src, "w", encoding="utf-8") as fh:
            fh.write("本地内容")
        ef = external.resolve({"path": "files/a.txt", "type": "file",
                               "data": "src.txt"}, base_dir=self.tmp)
        self.assertEqual(ef.data, "本地内容".encode("utf-8"))

    def test_web_and_net_flag(self):
        node = {"path": "files/a.jpg", "type": "web",
                "data": "https://example.com/a.jpg"}
        with patch("urllib.request.urlopen",
                   lambda *a, **kw: Resp(jpeg_bytes())):
            ef = external.resolve(node)
        self.assertEqual(ef.data, jpeg_bytes())
        with self.assertRaises(external.ExternalError):
            external.resolve(node, allow_net=False)

    # ------------------------------------------------------------ 转换端口  / conversion ports  / conversion ports
    def test_add_json_docx_string(self):
        """前者：type=txt + add=json-docx，data 是 JSON 字符串。 / Former form: type=txt + add=json-docx, data is a JSON string. / Former form: type=txt + add=json-docx, data is a JSON string."""
        scene = {"kind": "word", "title": "t",
                 "blocks": [{"type": "paragraph", "text": "外接端口"}]}
        ef = external.resolve({"path": "files/a.docx", "type": "txt",
                               "add": "json-docx", "data": json.dumps(scene, ensure_ascii=False)})
        with zipfile.ZipFile(io.BytesIO(ef.data)) as zf:
            doc = zf.read("word/document.xml").decode("utf-8")
        self.assertIn("外接端口", doc)

    def test_type_json_docx_object(self):
        """后者：type=json-docx，data 是对象。 / Latter form: type=json-docx, data is an object. / Latter form: type=json-docx, data is an object."""
        scene = {"kind": "word", "title": "t",
                 "blocks": [{"type": "paragraph", "text": "直接写对象"}]}
        ef = external.resolve({"path": "files/a.docx", "type": "json-docx",
                               "data": scene})
        with zipfile.ZipFile(io.BytesIO(ef.data)) as zf:
            self.assertIn("直接写对象", zf.read("word/document.xml").decode("utf-8"))

    def test_add_image_port_from_web(self):
        """add 不限于 json-*：web 下载 jpg -> jpg-png。 / add is not limited to json-*: web downloads jpg -> jpg-png. / add is not limited to json-*: web downloads jpg -> jpg-png."""
        node = {"path": r"files\a.png", "type": "web", "add": "jpg-png",
                "data": "https://example.com/a.jpg"}
        with patch("urllib.request.urlopen",
                   lambda *a, **kw: Resp(jpeg_bytes())):
            ef = external.resolve(node)
        from PIL import Image
        with Image.open(io.BytesIO(ef.data)) as im:
            self.assertEqual(im.format, "PNG")
            self.assertEqual(im.size, (8, 4))
        self.assertIn("jpg-png", ef.source)

    def test_add_image_port_from_file(self):
        src = os.path.join(self.tmp, "in.jpg")
        with open(src, "wb") as fh:
            fh.write(jpeg_bytes())
        ef = external.resolve({"path": "files/a.png", "type": "file",
                               "add": "jpg-png", "data": src})
        self.assertEqual(ef.data[:8], b"\x89PNG\r\n\x1a\n")

    def test_add_generic_fileobj_port(self):
        """非图像端口走 fileobj：txt -> md。 / Non-image ports go through fileobj: txt -> md. / Non-image ports go through fileobj: txt -> md."""
        src = os.path.join(self.tmp, "in.txt")
        with open(src, "w", encoding="utf-8") as fh:
            fh.write("从 txt 转 md")
        ef = external.resolve({"path": "files/a.md", "type": "file",
                               "add": "txt-md", "data": src})
        self.assertIn("从 txt 转 md", ef.data.decode("utf-8"))

    # -------------------------------------------------------- 收集与装配  / collection & assembly  / collection & assembly
    def test_resolve_all_nested_and_safe_path(self):
        obj = {"parts": [{"path": "../../escape/a.txt", "type": "txt", "data": "x"},
                         {"deep": {"path": r"C:\files\b.txt", "type": "txt", "data": "y"}}]}
        files = external.resolve_all(obj)
        self.assertEqual([f.path for f in files], ["escape/a.txt", "files/b.txt"])

    def test_export_dir_and_zip(self):
        obj = {"a": {"path": r"files\a.txt", "type": "txt", "data": "one"},
               "b": {"path": "files/sub/b.txt", "type": "txt", "data": "two"}}
        d = os.path.join(self.tmp, "out")
        paths = external.export_external(obj, d)
        self.assertEqual(len(paths), 2)
        with open(os.path.join(d, "files", "sub", "b.txt"), "r", encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "two")
        z = os.path.join(self.tmp, "out.zip")
        external.export_external(obj, z)
        with zipfile.ZipFile(z) as zf:
            self.assertEqual(sorted(zf.namelist()), ["files/a.txt", "files/sub/b.txt"])

    # ------------------------------------------------------------ 消费端  / consumer side  / consumer side
    def test_sidefile_and_unblob_bridge(self):
        node = {"path": "files/a.txt", "type": "txt", "data": "桥接"}
        self.assertTrue(sidefile.is_media(node))
        self.assertEqual(sidefile.load_media(node).data, "桥接".encode("utf-8"))
        self.assertEqual(unblob({"encoding": "base64", "data": node}),
                         "桥接".encode("utf-8"))

    def test_export_sidecars_uses_new_protocol(self):
        b64 = __import__("base64").b64encode(jpeg_bytes()).decode("ascii")
        obj, files = sidefile.export_sidecars(
            {"blocks": [{"data": "data:image/jpeg;base64," + b64}]},
            self.tmp, min_len=64)
        node = obj["blocks"][0]["data"]
        self.assertEqual(node["type"], "file")
        self.assertTrue(node["path"].startswith("files/blob-1."))
        with sidefile.base_dir_context(self.tmp):
            self.assertEqual(sidefile.load_media(node).data, jpeg_bytes())

    def test_cli_external(self):
        src = os.path.join(self.tmp, "scene.json")
        with open(src, "w", encoding="utf-8") as fh:
            json.dump({"nodes": [{"path": "files/a.txt", "type": "txt",
                                  "data": "命令行装配"}]}, fh)
        out = os.path.join(self.tmp, "bundle.zip")
        with patch.object(sys, "stdout", io.StringIO()):
            rc = cli_main(["external", src, "-o", out])
        self.assertEqual(rc, 0)
        with zipfile.ZipFile(out) as zf:
            self.assertEqual(zf.read("files/a.txt").decode("utf-8"), "命令行装配")


if __name__ == "__main__":
    unittest.main(verbosity=2)
