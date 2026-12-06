"""生成全部测试样本：文本手写、二进制按格式规范手工构造、图片用 Pillow。  / Generates all test fixtures: text handwritten, binaries hand-built per format specs, images via Pillow.  / Generates all test fixtures: text handwritten, binaries hand-built per format specs, images via Pillow.

原则：样本必须包含真实结构的"坑"（UTF-16 BOM、ID3v1.1、多 chunk、嵌套 zip），  / principle: fixtures must include real-structure traps (UTF-16 BOM, ID3v1.1, multiple chunks, nested zip);  / principle: fixtures must include real-structure traps (UTF-16 BOM, ID3v1.1, multiple chunks, nested zip);
不然往返测试就是在测空转。  / otherwise the roundtrip tests are just spinning wheels.  / otherwise the roundtrip tests are just spinning wheels.
"""
from __future__ import annotations

import gzip
import io
import json
import os
import struct
import sys
import tarfile
import wave
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FIX = os.path.join(HERE, "fixtures")
OOXML_SAMPLES = os.path.join(os.path.dirname(ROOT), "ooxml-bridge", "samples")
sys.path.insert(0, ROOT)


def make_text_fixtures() -> None:
    write("note.txt", "第一行：中文与 ASCII 混排。\r\n第二行 trailing spaces   \r\n", "utf-8")
    write("readme.md", "# 标题\n\n- 项目一\n- **加粗** 项目二\n\n```python\nprint('hi')\n```\n")
    write("paper.tex", "\\documentclass{article}\n\\begin{document}\nHello $x^2$ 世界。\n\\end{document}\n")
    write("data.json", json.dumps({"name": "对象桥", "tags": ["zip", "xml"], "n": 3}, ensure_ascii=False, indent=2))
    write("page.html", "<!DOCTYPE html>\n<html><head><title>测试页</title></head>"
                       "<body><a href=\"http://a.b\">外链</a><script>1</script></body></html>\n")
    write("graphic.svg", '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">'
                         '<circle cx="5" cy="5" r="4" fill="red"/></svg>')
    write("schema.xml", '<?xml version="1.0" encoding="UTF-8"?>\n'
                        '<root xmlns:a="urn:a" xmlns="urn:default"><a:item id="1">值</a:item>'
                        '<item a:flag="yes"/></root>')
    write("doc.rtf", r"{\rtf1\ansi 这是 {\b 粗体} 与普通文本。\par}")

    url = "[InternetShortcut]\r\nURL=https://example.com/doc?a=1&b=2\r\nIconIndex=0\r\n\r\n"
    write("page.url", url)

    # .reg：UTF-16LE + BOM + CRLF，覆盖 string/dword/hex/默认值/中文键名  / .reg: UTF-16LE + BOM + CRLF, covering string/dword/hex/default values/Chinese key names  / .reg: UTF-16LE + BOM + CRLF, covering string/dword/hex/default values/Chinese key names
    reg_body = (
        "Windows Registry Editor Version 5.00\r\n"
        "\r\n"
        "[HKEY_CURRENT_USER\\Software\\对象桥]\r\n"
        '@="默认值"\r\n'
        '"名称"="值 \\"引号\\" 与反斜杠 \\\\"\r\n'
        '"计数"=dword:0000002a\r\n'
        '"大数"=qword:00000000000000ff\r\n'
        '"二进制"=hex:de,ad,be,ef\r\n'
        '"带类型"=hex(7):61,00,00,00\r\n'
        "\r\n"
        "[HKEY_LOCAL_MACHINE\\SYSTEM\\Test]\r\n"
        '"empty"=""\r\n'
        "\r\n"
    )
    with open(os.path.join(FIX, "settings.reg"), "wb") as fh:
        fh.write(b"\xff\xfe" + reg_body.encode("utf-16-le"))

    # mhtml
    mhtml = (
        "From: <saved-by-fileobj>\r\n"
        "MIME-Version: 1.0\r\n"
        'Content-Type: multipart/related; boundary="----=_Boundary_B"\r\n'
        "\r\n"
        "------=_Boundary_B\r\n"
        "Content-Location: http://example.com/index.html\r\n"
        "Content-Type: text/html; charset=utf-8\r\n"
        "\r\n"
        "<html><body>归档页</body></html>\r\n"
        "------=_Boundary_B\r\n"
        "Content-Location: http://example.com/pixel.png\r\n"
        "Content-Type: image/png\r\n"
        "Content-Transfer-Encoding: base64\r\n"
        "\r\n"
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==\r\n"
        "------=_Boundary_B--\r\n"
    )
    write("archive.mhtml", mhtml)

    # Golly RLE：注释 + 规则头 + 图案  / Golly RLE: comments + rule header + pattern  / Golly RLE: comments + rule header + pattern
    rle = ("#N glider gun sample\r\n"
           "#C 测试注释\r\n"
           "x = 5, y = 4, rule = B3/S23\r\n"
           "2bo$3bo$bo2bo$o4b!\r\n")
    write("glider.rle", rle)
    mc = ("#R B3/S23\n"
          "#M 静态方块\n"
          "8 = 1\n"
          "5 1 = 1 1\n"
          "1 = 1\n")
    write("block.mc", mc)

    obj = ("# 注释行\n"
           "o cube\n"
           "v 0.0 0.0 0.0\n"
           "v 1.0 0.5 -1.25\n"
           "vn 0 1 0\n"
           "vt 0.25 0.75\n"
           "f 1/1/1 2/1/1 3/1/1\n")
    write("cube.obj", obj)

    write("mesh.ply",
          "ply\n"
          "format ascii 1.0\n"
          "element vertex 4\n"
          "property float x\nproperty float y\nproperty float z\n"
          "property uchar red\nproperty uchar green\nproperty uchar blue\n"
          "element face 2\n"
          "property list uchar int vertex_indices\n"
          "endheader\n"
          "0 0 0 255 0 0\n1 0 0 0 255 0\n1 1 0 0 0 255\n0 1 0 255 255 0\n"
          "3 0 1 2\n3 0 2 3\n")
    write("grid.off",
          "OFF\n"
          "4 2 0\n"
          "0 0 0\n1 0 0\n1 1 0\n0 1 0\n"
          "3 0 1 2\n3 0 2 3\n")

    write_3mf_fixture()


def write_3mf_fixture() -> None:
    """合成最小 3MF 包（同 qtgui.tools.write_3mf 的结构）。 / Builds a minimal 3MF package (same structure as qtgui.tools.write_3mf). / Builds a minimal 3MF package (same structure as qtgui.tools.write_3mf)."""
    model = ('<?xml version="1.0" encoding="UTF-8"?>'
             '<model xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" unit="millimeter">'
             '<resources><object id="1" type="model"><mesh>'
             '<vertices>'
             '<vertex x="0" y="0" z="0"/><vertex x="10" y="0" z="0"/>'
             '<vertex x="10" y="10" z="0"/><vertex x="0" y="10" z="0"/>'
             '</vertices>'
             '<triangles>'
             '<triangle v1="0" v2="1" v3="2"/><triangle v1="0" v2="2" v3="3"/>'
             '</triangles>'
             '</mesh></object></resources>'
             '<build><item objectid="1"/></build></model>')
    content_types = ('<?xml version="1.0" encoding="UTF-8"?>'
                     '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                     '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                     '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
                     '</Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Target="/3D/3dmodel.model" Id="rel0" '
            'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>'
            '</Relationships>')
    with zipfile.ZipFile(os.path.join(FIX, "part.3mf"), "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("3D/3dmodel.model", model)


def write(name: str, text: str, encoding: str = "utf-8") -> None:
    with open(os.path.join(FIX, name), "wb") as fh:
        fh.write(text.encode(encoding))


# ---------------------------------------------------------------- 二进制合成  / binary synthesis  / binary synthesis

def make_wav() -> None:
    path = os.path.join(FIX, "tone.wav")
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(22050)
        frames = bytearray()
        for i in range(1000):
            value = int(8000 * ((i % 40) / 40 * 2 - 1))
            frames += struct.pack("<hh", value, -value)
        w.writeframes(bytes(frames))


def make_mp3() -> None:
    # ID3v2 头（声明 size=0 的最小壳）+ 假 MPEG 帧 + ID3v1.1（含轨道号）  / ID3v2 header (minimal shell declaring size=0) + fake MPEG frame + ID3v1.1 (with track number)  / ID3v2 header (minimal shell declaring size=0) + fake MPEG frame + ID3v1.1 (with track number)
    id3v2 = b"ID3\x03\x00\x00\x00\x00\x00\x00" + b"\x00" * 40
    frames = b"\xff\xfb\x90\x44" + bytes(range(200))
    tag = bytearray(b"TAG")
    tag += b"Song Title  ".ljust(30, b"\x00")[:30]
    tag += "歌手Name".encode("gbk", "replace")[:30].ljust(30, b"\x00")
    tag += b"The Album".ljust(30, b"\x00")[:30]
    tag += b"2026"
    tag += b"comment here".ljust(28, b"\x00")[:28]
    tag += b"\x00" + bytes([7])       # ID3v1.1 轨道号 / ID3v1.1 track number
    tag += bytes([80])                # genre
    with open(os.path.join(FIX, "track.mp3"), "wb") as fh:
        fh.write(id3v2 + frames + bytes(tag))


def make_midi() -> None:
    header = b"MThd" + struct.pack(">IHHH", 6, 0, 1, 480)
    events = bytes([0, 0x90, 60, 96, 60, 0x80, 60, 0])   # delta-time + note on/off
    track = b"MTrk" + struct.pack(">I", len(events)) + events
    with open(os.path.join(FIX, "song.mid"), "wb") as fh:
        fh.write(header + track)


def make_mp4() -> None:
    ftyp_body = b"isom" + struct.pack(">I", 512) + b"isomiso2"
    ftyp = struct.pack(">I4s", 8 + len(ftyp_body), b"ftyp") + ftyp_body
    payload = bytes(range(256)) * 4
    mdat = struct.pack(">I4s", 8 + len(payload), b"mdat") + payload
    moov_body = struct.pack(">I4s", 8, b"mvhd") + bytes(100)
    moov = struct.pack(">I4s", 8 + len(moov_body), b"moov") + moov_body
    with open(os.path.join(FIX, "clip.mp4"), "wb") as fh:
        fh.write(ftyp + mdat + moov)


def make_stl() -> None:
    triangles = []
    for i in range(3):
        triangles.append({
            "normal": [0.0, 0.0, float(i)],
            "vertices": [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, float(i)]],
            "attr": 0,
        })
    out = bytearray(b"fileobj binary stl fixture".ljust(80, b"\x00"))
    out += struct.pack("<I", len(triangles))
    for tri in triangles:
        floats = tri["normal"] + [v for v in tri["vertices"] for v in v]
        out += struct.pack("<12fH", *floats, tri["attr"])
    with open(os.path.join(FIX, "mesh.stl"), "wb") as fh:
        fh.write(bytes(out))

    ascii_stl = ("solid fixture\n"
                 "facet normal 0 0 1\n"
                 "  outer loop\n"
                 "    vertex 0 0 0\n    vertex 1 0 0\n    vertex 0 1 0\n"
                 "  endloop\nendfacet\nendsolid fixture\n")
    write("plate.stl", ascii_stl)


def make_glb() -> None:
    scene = json.dumps({
        "asset": {"version": "2.0"},
        "nodes": [{"name": "根节点"}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}],
    }, ensure_ascii=False).encode("utf-8")
    if len(scene) % 4:
        scene += b"\x20" * (4 - len(scene) % 4)
    bin_data = struct.pack("<3f", 1.5, -2.5, 3.25)
    if len(bin_data) % 4:
        bin_data += b"\x00" * (4 - len(bin_data) % 4)
    total = 12 + 8 + len(scene) + 8 + len(bin_data)
    with open(os.path.join(FIX, "model.glb"), "wb") as fh:
        fh.write(struct.pack("<4sII", b"glTF", 2, total))
        fh.write(struct.pack("<I4s", len(scene), b"JSON") + scene)
        fh.write(struct.pack("<I4s", len(bin_data), b"BIN\x00") + bin_data)


def make_pdf() -> None:
    pdf = (b"%PDF-1.4\n"
           b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
           b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n"
           b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Font 4 0 R >> endobj\n"
           b"4 0 obj << /Type /Font /Subtype /Type1 >> endobj\n"
           b"trailer << /Root 1 0 R /Size 5 >>\n"
           b"%%EOF\n")
    with open(os.path.join(FIX, "doc.pdf"), "wb") as fh:
        fh.write(pdf)


def make_images() -> None:
    from PIL import Image
    Image.new("RGB", (8, 5), (200, 30, 40)).save(os.path.join(FIX, "solid.png"))
    Image.new("RGBA", (6, 6), (10, 200, 30, 128)).save(os.path.join(FIX, "alpha.png"))
    Image.new("RGB", (4, 4), (255, 128, 0)).save(os.path.join(FIX, "photo.jpg"))
    Image.new("P", (4, 4)).save(os.path.join(FIX, "indexed.gif"))
    Image.new("RGB", (4, 4), (0, 100, 200)).save(os.path.join(FIX, "win.bmp"))
    Image.new("RGB", (4, 4), (90, 90, 90)).save(os.path.join(FIX, "pic.webp"))
    Image.new("RGB", (5, 7), (10, 10, 200)).save(os.path.join(FIX, "scan.tiff"))
    Image.new("RGBA", (16, 16), (200, 10, 10, 255)).save(os.path.join(FIX, "app.ico"))
    # Ogg：手写两页（BOS 的 vorbis 标识页 + 一页 payload），CRC 用真实算法预填  / Ogg: two handwritten pages (the BOS vorbis identification page + one payload page), CRC precomputed with the real algorithm  / Ogg: two handwritten pages (the BOS vorbis identification page + one payload page), CRC precomputed with the real algorithm
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from fileobj.formats.ogg import ogg_crc

    def _ogg_page(htype, granule, serial, seq, payload):
        nseg = (len(payload) + 254) // 255 or 1
        segs = bytearray([255] * (nseg - 1) + [len(payload) - 255 * (nseg - 1)])
        head = bytearray(b"OggS\0") + bytes([htype]) + struct.pack("<qII", granule, serial, seq) + b"\0\0\0\0"
        head += bytes([nseg]) + bytes(segs)
        crc = ogg_crc(bytes(head) + payload)
        struct.pack_into("<I", head, 22, crc)
        return bytes(head) + payload
    ident = b"\x01vorbis" + struct.pack("<IBIIII", 0, 2, 44100, 128000, 64000, 0) + b"\x80\x01\x01"
    comment = b"\x03vorbis" + struct.pack("<I", 0) + b"\x01"
    payload = comment
    pages = [_ogg_page(2, 0, 0x1234, 0, ident), _ogg_page(0, 1024, 0x1234, 1, payload)]
    with open(os.path.join(FIX, "tone.ogg"), "wb") as fh:
        fh.write(b"".join(pages))


def make_archives() -> None:
    # zip：文本条目 + 嵌套 docx + png（测递归对象化）  / zip: text entry + nested docx + png (recursive objectification test)  / zip: text entry + nested docx + png (recursive objectification test)
    with zipfile.ZipFile(os.path.join(FIX, "bundle.zip"), "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("readme.txt", "压缩包里的文本，含中文。")
        zf.writestr("meta.json", json.dumps({"ver": 1}))
        if os.path.isdir(OOXML_SAMPLES):
            with open(os.path.join(OOXML_SAMPLES, "sample.docx"), "rb") as fh:
                zf.writestr("docs/sample.docx", fh.read())
        else:
            zf.writestr("docs/sample.docx", b"PK\x03\x04stub")
        with open(os.path.join(FIX, "solid.png"), "rb") as fh:
            zf.writestr("img/logo.png", fh.read())
        zf.writestr("raw/blob.bin", bytes(range(256)))

    with tarfile.open(os.path.join(FIX, "pool.tar"), "w", format=tarfile.GNU_FORMAT) as tf:
        add = lambda name, data: tf.addfile(_tarinfo(name, data), io.BytesIO(data))
        add("a/first.txt", "tar 里的文本".encode("utf-8"))
        add("b/c/data.bin", bytes(range(128)))

    with gzip.open(os.path.join(FIX, "log.txt.gz"), "wb") as fh:
        fh.write(("被 gzip 的日志\n" * 20).encode("utf-8"))

    # sb3（Scratch 3 工程 = zip 容器 + project.json）  / sb3 (Scratch 3 project = zip container + project.json)  / sb3 (Scratch 3 project = zip container + project.json)
    with zipfile.ZipFile(os.path.join(FIX, "stage.sb3"), "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("project.json", json.dumps({
            "targets": [{"isStage": True, "name": "Stage",
                         "blocks": {}, "variables": {"`jEk@4,T|@": ["变量", 0]}}],
            "monitors": [], "extensions": [], "meta": {"semver": "3.0.0"},
        }))
        zf.writestr("1.svg", "<svg xmlns='http://www.w3.org/2000/svg'/>")

    with tarfile.open(os.path.join(FIX, "pool.tar"), "r") as src:
        raw = open(os.path.join(FIX, "pool.tar"), "rb").read()
    with open(os.path.join(FIX, "bundle.tgz"), "wb") as fh:
        with gzip.GzipFile(filename="pool.tar", fileobj=fh, mtime=0) as gz:
            gz.write(raw)


def _tarinfo(name, data):
    info = tarfile.TarInfo(name)
    info.size = len(data)
    return info


def make_passthrough_fixtures() -> None:
    """透传级格式：只要魔数正确、内容非平凡即可。 / Passthrough-tier formats: correct magic and non-trivial content suffice. / Passthrough-tier formats: correct magic and non-trivial content suffice."""
    samples = {
        "archive.7z": b"7z\xbc\xaf\x27\x1c" + bytes(range(200)),
        "backup.rar": b"Rar!\x1a\x07\x01\x00" + bytes(range(150)),
        "install.msi": b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + bytes(180),
        "artwork.psd": b"8BPS\x00\x01" + bytes(range(120)),
        "frame.dpx": b"XPDS" + bytes(64),          # DPX 有大端/小端两种魔数 / DPX has both big/little-endian magics
        "movie.mkv": b"\x1aE\xdf\xa3" + bytes(range(160)),
        "clip.webm": b"\x1aE\xdf\xa3" + bytes(range(120)),
        "old.avi": b"RIFF" + struct.pack("<I", 200) + b"AVI LIST" + bytes(180),
        "flash.flv": b"FLV\x01\x05\x00\x00\x00\x09" + bytes(100),
        "rig.fbx": b"Kaydara FBX Binary  \x00" + bytes(140),
        "project.mp": b"PK\x03\x04" + bytes(range(90)),   # Mind+ 是 zip 容器，按扩展名透传 / Mind+ is a zip container; passthrough by extension
        "shortcut.lnk": b"4C\x00\x00\x00\x00\x01\x14\x02" + bytes(120),
        "table.ldb": b"\x00\x01\x02\x03ldb-v1" + bytes(90),
        "stream.aac": b"\xff\xf1\x50\x80" + bytes(range(100)),
    }
    for name, data in samples.items():
        with open(os.path.join(FIX, name), "wb") as fh:
            fh.write(data)


def make_ooxml() -> None:
    if os.path.isdir(OOXML_SAMPLES):
        for name in ("sample.docx", "sample.xlsx", "sample.pptx"):
            src = os.path.join(OOXML_SAMPLES, name)
            if os.path.exists(src):
                with open(src, "rb") as fh:
                    write(name, fh.read().decode("latin-1"), "latin-1")


def main() -> int:
    os.makedirs(FIX, exist_ok=True)
    make_text_fixtures()
    make_wav()
    make_mp3()
    make_midi()
    make_mp4()
    make_stl()
    make_glb()
    make_pdf()
    make_images()
    make_archives()
    make_passthrough_fixtures()
    make_ooxml()
    count = len([f for f in os.listdir(FIX) if not f.startswith("_")])
    print("fixtures: %d 个样本 -> %s" % (count, FIX))
    return 0


if __name__ == "__main__":
    sys.exit(main())
