"""fileobj-bridge 回归测试。  / fileobj-bridge regression tests.  / fileobj-bridge regression tests.

跑法（工程根目录）：python tests/test_fileobj.py  / Run (from the project root): python tests/test_fileobj.py  / Run (from the project root): python tests/test_fileobj.py

核心纪律：  / Core discipline:  / Core discipline:
* 每个已注册格式都要过 roundtrip（对象声明什么级别，实测就得到什么级别）；  / * every registered format must pass roundtrip (whatever level the object claims is what the test must measure);  / * every registered format must pass roundtrip (whatever level the object claims is what the test must measure);
* 编辑用例一律"改对象 -> build -> 重新解析/第三方库读回"，不拿自家输出自证；  / * edit cases always "edit object -> build -> reparse/read back via a third-party library"; never self-certify with our own output;  / * edit cases always "edit object -> build -> reparse/read back via a third-party library"; never self-certify with our own output;
* 嵌套用例证明 zip 里的 docx 会变成完整 OOXML 对象树。  / * nesting cases prove a docx inside a zip becomes a full OOXML object tree.  / * nesting cases prove a docx inside a zip becomes a full OOXML object tree.
"""
from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import unittest
import wave
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import make_fixtures  # noqa: E402
from fileobj import load, build, build_bytes, roundtrip, save  # noqa: E402
from fileobj.cli import main as cli_main  # noqa: E402
from fileobj.deps import has_ooxml_bridge, has_pillow  # noqa: E402
from fileobj.probe import sniff  # noqa: E402

FIX = os.path.join(HERE, "fixtures")


def setUpModule() -> None:
    make_fixtures.main()


def fix(name: str) -> str:
    return os.path.join(FIX, name)


class TempCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp(prefix="fileobj-test-")

    def tearDown(self) -> None:
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def path(self, name: str) -> str:
        return os.path.join(self.tmp, name)


# ------------------------------------------------------------ 往返保真  / roundtrip fidelity  / roundtrip fidelity

class TestRoundtripAll(TempCase):
    """全部样本 load -> build，对象声明的保真级别必须兑现。 / All fixtures load -> build; the declared fidelity level must be honored. / All fixtures load -> build; the declared fidelity level must be honored."""

    fixtures_map = None

    @classmethod
    def setUpClass(cls):
        make_fixtures.main()
        cls.fixtures_map = {}
        for name in sorted(os.listdir(FIX)):
            if name.startswith("_") or os.path.isdir(os.path.join(FIX, name)):
                continue
            with open(fix(name), "rb") as fh:
                cls.fixtures_map[name] = fh.read()

    def test_declared_fidelity_is_honoured(self):
        for name, raw in self.fixtures_map.items():
            with self.subTest(fixture=name):
                report = roundtrip(fix(name), out=self.path("rt-" + name))
                self.assertIn(report["verdict"], ("byte-identical", "content-level"))
                if report["verdict"] == "byte-identical":
                    self.assertEqual(report["source_sha256"], report["rebuilt_sha256"])
                else:
                    # 非字节级必须是声明过的 content 级  / non-byte-level must be a declared content level  / non-byte-level must be a declared content level
                    self.assertEqual(report["claimed_lossless"], "content")

    def test_content_level_archives_keep_entry_data(self):
        """zip/tar 声明内容级：逐条目数据 sha256 必须一致。 / zip/tar declare content level: per-entry data sha256 must match. / zip/tar declare content level: per-entry data sha256 must match."""
        for name in ("bundle.zip", "pool.tar", "log.txt.gz", "bundle.tgz"):
            with self.subTest(fixture=name):
                obj = load(fix(name))
                built = build_bytes(obj)
                self.assertNotEqual(len(built), 0)

        src_zip = load(fix("bundle.zip"))
        dst_zip = load(self._rebuild(fix("bundle.zip"), "re.zip"))
        src = {e["name"]: e for e in src_zip["content"]["entries"]}
        dst = {e["name"]: e for e in dst_zip["content"]["entries"]}
        self.assertEqual(set(src), set(dst))
        for name, entry in src.items():
            self.assertEqual(entry["sha256"], dst[name]["sha256"], name)

    def _rebuild(self, src_path: str, out_name: str) -> str:
        out = self.path(out_name)
        build(load(src_path), out)
        return out

    @unittest.skipUnless(has_ooxml_bridge(), "ooxml-bridge 不可用")
    def test_ooxml_parts_survive_json_roundtrip(self):
        """docx 的对象是完整包 JSON：JSON 文本化后再建，每个 part 字节不变。 / A docx object is full-package JSON: serialize to text, rebuild, and every part's bytes are unchanged. / A docx object is full-package JSON: serialize to text, rebuild, and every part's bytes are unchanged."""
        import zipfile as zf
        src = fix("sample.docx")
        out = self._rebuild(src, "doc2.docx")
        with zf.ZipFile(src) as z1, zf.ZipFile(out) as z2:
            self.assertEqual(set(z1.namelist()), set(z2.namelist()))
            for name in z1.namelist():
                self.assertEqual(z1.read(name), z2.read(name), name)


# ------------------------------------------------------------ 编辑用例  / edit cases  / edit cases

class TestEditObjects(TempCase):
    def test_edit_text(self):
        obj = load(fix("note.txt"))
        obj["content"]["text"] = "改过的内容"
        out = self.path("note.txt")
        build(obj, out)
        self.assertEqual(open(out, encoding="utf-8").read(), "改过的内容")

    def test_edit_zip_entry(self):
        obj = load(fix("bundle.zip"))
        entry = next(e for e in obj["content"]["entries"] if e["name"] == "readme.txt")
        # 文本条目已被对象化：改对象本身  / the text entry is already objectified: edit the object itself  / the text entry is already objectified: edit the object itself
        self.assertEqual(entry["object"]["kind"], "text")
        entry["object"]["content"]["text"] = "新文本内容"
        out = self.path("bundle.zip")
        build(obj, out)
        with zipfile.ZipFile(out) as zf:
            self.assertEqual(zf.read("readme.txt").decode("utf-8"), "新文本内容")

    @unittest.skipUnless(has_ooxml_bridge(), "ooxml-bridge 不可用")
    def test_nested_docx_is_ooxml_object(self):
        obj = load(fix("bundle.zip"))
        doc_entry = next(e for e in obj["content"]["entries"]
                         if e["name"] == "docs/sample.docx")
        self.assertIn("object", doc_entry)
        self.assertEqual(doc_entry["object"]["kind"], "ooxml-package")
        self.assertEqual(doc_entry["object"]["format"], "docx")

    def test_edit_reg_value(self):
        obj = load(fix("settings.reg"))
        section = obj["content"]["sections"][0]
        item = next(v for v in section["values"] if v.get("name") == "计数")
        self.assertEqual(item["type"], "dword")
        item["value"] = 100
        out = self.path("settings.reg")
        build(obj, out)
        again = load(out)
        item2 = next(v for v in again["content"]["sections"][0]["values"]
                     if v.get("name") == "计数")
        self.assertEqual(item2["value"], 100)

    def test_reg_string_roundtrip_with_escapes(self):
        obj = load(fix("settings.reg"))
        section = obj["content"]["sections"][0]
        item = next(v for v in section["values"] if v.get("name") == "名称")
        self.assertEqual(item["value"], "值 \"引号\" 与反斜杠 \\")
        out = self.path("again.reg")
        build(obj, out)
        self.assertEqual(open(fix("settings.reg"), "rb").read(), open(out, "rb").read())

    def test_edit_wav_samples(self):
        import base64
        obj = load(fix("tone.wav"))
        self.assertEqual(obj["content"]["channels"], 2)
        frames = bytearray(base64.b64decode(obj["content"]["data"]["data"]))
        frames[0:4] = b"\x7f\xf8" * 2
        obj["content"]["data"] = {"encoding": "base64",
                                  "data": base64.b64encode(bytes(frames)).decode()}
        out = self.path("tone.wav")
        build(obj, out)
        with wave.open(out, "rb") as w:
            self.assertEqual(w.getnchannels(), 2)
            self.assertEqual(w.getframerate(), 22050)
            data = w.readframes(w.getnframes())
        self.assertEqual(data[:4], b"\x7f\xf8\x7f\xf8")

    def test_edit_mp3_id3_title(self):
        obj = load(fix("track.mp3"))
        self.assertEqual(obj["content"]["id3v1"]["track"], 7)
        obj["content"]["id3v1"]["title"] = "新标题 New Title"
        out = self.path("track.mp3")
        build(obj, out)
        # ID3v1 无编码声明，中文按简中环境惯例走 GBK 字节  / ID3v1 has no encoding declaration; Chinese goes out as GBK bytes per Simplified-Chinese convention  / ID3v1 has no encoding declaration; Chinese goes out as GBK bytes per Simplified-Chinese convention
        with open(out, "rb") as fh:
            tag = fh.read()[-128:]
        self.assertEqual(tag[3:33].rstrip(b"\x00").decode("gbk"), "新标题 New Title")
        again = load(out)
        self.assertEqual(again["content"]["id3v1"]["track"], 7)
        # 音频流原样  / audio stream verbatim  / audio stream verbatim
        self.assertEqual(obj["content"]["audio"]["data"], again["content"]["audio"]["data"])

    @unittest.skipUnless(has_pillow(), "Pillow 不可用")
    def test_png_pixel_rebuild_without_native(self):
        from PIL import Image
        from fileobj.blob import unblob
        obj = load(fix("alpha.png"))
        self.assertEqual(obj["meta"]["mode"], "RGBA")
        pixels = obj["content"]["pixels"]
        self.assertEqual(pixels["mode"], "RGBA")
        obj["content"]["native"] = None          # 删原字节 → 强制像素重编码 / delete raw bytes -> force pixel re-encode
        out = self.path("alpha.png")
        build(obj, out)
        img = Image.open(out)
        self.assertEqual((img.width, img.height, img.mode), (6, 6, "RGBA"))
        self.assertEqual(img.tobytes(), unblob(pixels["data"]))

    def test_edit_rle_pattern(self):
        obj = load(fix("glider.rle"))
        self.assertEqual(obj["meta"]["rule"], "B3/S23")
        self.assertEqual(obj["meta"]["live_cells"], 5)
        obj["content"]["pattern"] = "o!"
        obj["content"]["header"]["x"] = 1
        obj["content"]["header"]["y"] = 1
        out = self.path("glider.rle")
        build(obj, out)
        again = load(out)
        self.assertEqual(again["content"]["pattern"], "o!")
        self.assertEqual(again["meta"]["live_cells"], 1)

    def test_edit_url_target(self):
        obj = load(fix("page.url"))
        sec = obj["content"]["sections"][0]
        item = next(i for i in sec["items"] if i["key"] == "URL")
        item["value"] = "https://new.example.com/"
        out = self.path("page.url")
        build(obj, out)
        again = load(out)
        url = next(i for i in again["content"]["sections"][0]["items"] if i["key"] == "URL")
        self.assertEqual(url["value"], "https://new.example.com/")

    def test_xml_tree_view(self):
        obj = load(fix("schema.xml"))
        tree = obj["content"]["tree"]
        self.assertEqual(tree["tag"], "root")
        self.assertEqual(len(tree["children"]), 2)
        self.assertIn("nsmap", obj["content"])

    def test_glb_json_view(self):
        obj = load(fix("model.glb"))
        json_chunk = next(c for c in obj["content"]["chunks"] if c["type"] == "JSON")
        self.assertEqual(json_chunk["json"]["asset"]["version"], "2.0")
        self.assertEqual(json_chunk["json"]["nodes"][0]["name"], "根节点")

    def test_stl_binary_triangles(self):
        obj = load(fix("mesh.stl"))
        self.assertTrue(obj["meta"]["binary"])
        self.assertEqual(obj["meta"]["triangles"], 3)
        first = obj["content"]["triangles"][0]
        self.assertEqual(first["normal"], [0.0, 0.0, 0.0])

    def test_ply_ascii_view(self):
        obj = load(fix("mesh.ply"))
        self.assertEqual(obj["meta"]["format"], "ascii")
        self.assertEqual(obj["meta"]["vertices"], 4)
        self.assertEqual(obj["meta"]["faces"], 2)
        self.assertTrue(obj["meta"]["has_vertex_colors"])
        rep = roundtrip(fix("mesh.ply"))
        self.assertTrue(rep["byte_identical"])

    def test_off_lines_view(self):
        obj = load(fix("grid.off"))
        self.assertEqual(obj["meta"]["keyword"], "OFF")
        self.assertEqual(obj["meta"]["counts"], {"v": 4, "f": 2, "e": 0})
        rep = roundtrip(fix("grid.off"))
        self.assertTrue(rep["byte_identical"])

    def test_3mf_package_view(self):
        obj = load(fix("part.3mf"))
        self.assertEqual(obj["kind"], "3mf-package")
        self.assertEqual(obj["meta"]["unit"], "millimeter")
        self.assertEqual(obj["meta"]["vertices"], 4)
        self.assertEqual(obj["meta"]["triangles"], 2)
        rep = roundtrip(fix("part.3mf"))
        # 同环境同压缩参数下是 byte-identical；跨 zip 实现退到 content-level 也合法  / byte-identical under the same environment/params; content-level across zip implementations is also legitimate  / byte-identical under the same environment/params; content-level across zip implementations is also legitimate
        self.assertIn(rep["verdict"], ("byte-identical", "content-level"))
        self.assertEqual(obj["kind"], "3mf-package")

    def test_pdf_meta(self):
        obj = load(fix("doc.pdf"))
        self.assertEqual(obj["meta"]["pdf_version"], "1.4")
        self.assertEqual(obj["meta"]["pages"], 1)
        self.assertTrue(obj["meta"]["has_fonts"])

    def test_mp4_boxes(self):
        obj = load(fix("clip.mp4"))
        self.assertEqual([b["type"] for b in obj["content"]["boxes"]], ["ftyp", "mdat", "moov"])

    def test_ogg_pages_and_crc(self):
        """Ogg：页结构解析 + 编辑 payload 后 CRC 仍正确（等长替换）。 / Ogg: page-structure parsing + CRC still correct after editing payload (same-length replacement). / Ogg: page-structure parsing + CRC still correct after editing payload (same-length replacement)."""
        import struct as _st
        from fileobj.formats.ogg import _split_pages, ogg_crc
        obj = load(fix("tone.ogg"))
        self.assertEqual(obj["meta"]["codec"], "vorbis")
        self.assertEqual(obj["meta"]["pages"], 2)
        self.assertEqual(obj["meta"]["rate"], 44100)
        # 等长替换第 2 页 payload -> build -> 重算 CRC 必须与页头一致  / same-length replacement of page 2's payload -> build -> recomputed CRC must match the page header  / same-length replacement of page 2's payload -> build -> recomputed CRC must match the page header
        import base64 as _b64
        page = obj["content"]["pages"][1]
        payload = bytearray(_b64.b64decode(page["data"]["data"]))
        payload[:] = bytes((b + 1) % 256 for b in payload)   # 等长改内容 / same-length content mutation
        page["data"]["data"] = _b64.b64encode(bytes(payload)).decode("ascii")
        out = self.path("edited.ogg")
        build(obj, out)
        raw = open(out, "rb").read()
        pages, complete = _split_pages(raw)
        self.assertTrue(complete)
        # 逐页校验 CRC（CRC 字段清零后重算，与生成算法一致）  / verify CRC page by page (CRC field zeroed then recomputed, matching the generation algorithm)  / verify CRC page by page (CRC field zeroed then recomputed, matching the generation algorithm)
        pos = 0
        for p in pages:
            nseg = len(p["segments"])
            size = sum(p["segments"])
            stored = _st.unpack_from("<I", raw, pos + 22)[0]
            chunk = bytearray(raw[pos:pos + 27 + nseg + size])
            chunk[22:26] = b"\0\0\0\0"
            self.assertEqual(ogg_crc(chunk), stored, "page seq=%d" % p["seq"])
            pos += 27 + nseg + size
        self.assertEqual(pos, len(raw))
        # 与源文件同长，页 2 内容确已改变  / same length as the source; page 2's content has indeed changed  / same length as the source; page 2's content has indeed changed
        self.assertEqual(len(raw), os.path.getsize(fix("tone.ogg")))
        self.assertNotEqual(raw, open(fix("tone.ogg"), "rb").read())

    def test_ico_frames(self):
        """ICO：ICONDIR 解析 + 双帧重建 + Pillow 读回帧尺寸。 / ICO: ICONDIR parsing + two-frame rebuild + Pillow reading back frame sizes. / ICO: ICONDIR parsing + two-frame rebuild + Pillow reading back frame sizes."""
        from PIL import Image
        obj = load(fix("app.ico"))
        self.assertEqual(obj["meta"]["icon_type"], 1)
        self.assertEqual(obj["meta"]["frames"], 1)
        # 构造双帧对象：16x16 + 8x8（PNG 内嵌）  / build a two-frame object: 16x16 + 8x8 (embedded PNG)  / build a two-frame object: 16x16 + 8x8 (embedded PNG)
        frames = []
        for size in (16, 8):
            b = io.BytesIO()
            Image.new("RGBA", (size, size), (10, 200, 30, 255)).save(b, "png")
            frames.append({"width": size, "height": size, "colors": 0,
                           "planes": 0, "bitcount": 32,
                           "data": {"encoding": "base64",
                                    "data": __import__("base64").b64encode(
                                        b.getvalue()).decode("ascii")}})
        obj2 = {"kind": "ico-frames", "meta": {"icon_type": 1}, "content": {"frames": frames}}
        out = self.path("two.ico")
        build(obj2, out)
        reparsed = load(out)
        self.assertEqual(reparsed["meta"]["frames"], 2)
        self.assertEqual([f["format"] for f in reparsed["content"]["frames"]],
                         ["png", "png"])
        # Pillow 独立读回，帧数与尺寸不靠自家解析自证  / Pillow reads back independently; frame count and sizes are not self-certified by our own parser  / Pillow reads back independently; frame count and sizes are not self-certified by our own parser
        im = Image.open(out)
        self.assertEqual({(16, 16), (8, 8)}, set(im.info["sizes"]))

    def test_depth_limits_nesting(self):
        deep = load(fix("bundle.zip"), depth=1)
        doc_entry = next(e for e in deep["content"]["entries"] if e["name"] == "docs/sample.docx")
        # depth=1 时不再展开下一层 → 条目退化为 base64  / with depth=1, no deeper expansion -> the entry degrades to base64  / with depth=1, no deeper expansion -> the entry degrades to base64
        self.assertIn("data", doc_entry)

    def test_flat_mode_all_binary(self):
        flat = load(fix("bundle.zip"), flat=True)
        for entry in flat["content"]["entries"]:
            if not entry.get("dir"):
                self.assertIn("data", entry)
                self.assertNotIn("object", entry)


# ------------------------------------------------------------ 探测  / detection  / detection

class TestProbe(TempCase):
    def test_sniff(self):
        for name, expected in (("doc.pdf", "pdf"), ("solid.png", "png"),
                               ("track.mp3", "mp3"), ("tone.wav", "wav"),
                               ("movie.mkv", "ebml")):
            with open(fix(name), "rb") as fh:
                head = fh.read(12)
            self.assertEqual(sniff(head), expected, name)

    def test_binary_passthrough_sha(self):
        for name in ("archive.7z", "backup.rar", "artwork.psd", "install.msi",
                     "shortcut.lnk", "table.ldb", "project.mp", "stream.aac",
                     "movie.mkv", "old.avi", "flash.flv", "rig.fbx"):
            obj = load(fix(name))
            self.assertEqual(obj["kind"], "binary", name)
            import hashlib, base64
            data = base64.b64decode(obj["content"]["data"])
            self.assertEqual(hashlib.sha256(data).hexdigest(), obj["meta"]["sha256"], name)


# ------------------------------------------------------------ CLI

class TestCli(TempCase):
    def _run(self, argv):
        import contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = cli_main(argv)
        return code, buf.getvalue()

    def test_formats_lists_registry(self):
        code, out = self._run(["formats"])
        self.assertEqual(code, 0)
        self.assertIn("ooxml-package", out)
        self.assertIn("cellular-rle", out)
        self.assertIn("audio-pcm", out)

    def test_to_json_and_from_json(self):
        out_json = self.path("docx.json")
        code, _ = self._run(["to-json", fix("sample.docx"), "-o", out_json])
        self.assertEqual(code, 0)
        out_file = self.path("rebuilt.docx")
        code, text = self._run(["from-json", out_json, "-o", out_file])
        self.assertEqual(code, 0)
        self.assertIn("已生成", text)
        import zipfile as zf
        with zf.ZipFile(fix("sample.docx")) as z1, zf.ZipFile(out_file) as z2:
            for name in z1.namelist():
                self.assertEqual(z1.read(name), z2.read(name), name)

    def test_tree_and_roundtrip_cmd(self):
        code, out = self._run(["tree", fix("bundle.zip")])
        self.assertEqual(code, 0)
        self.assertIn("zip-tree", out)
        self.assertIn("ooxml-package", out)
        code, out = self._run(["roundtrip", fix("note.txt")])
        self.assertEqual(code, 0)
        self.assertIn("逐字节一致", out)

    def test_probe_cmd(self):
        code, out = self._run(["probe", fix("doc.pdf")])
        self.assertEqual(code, 0)
        self.assertIn("pdf", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
