"""ICO 图标 格式转换器（单一格式模块）。  / ICO icon format converter (single-format module).  / ICO icon format converter (single-format module).

ICONDIR + N 个 ICONDIRENTRY + 图像数据（BMP 或内嵌 PNG）。  / ICONDIR + N ICONDIRENTRY entries + image data (BMP or embedded PNG).  / ICONDIR + N ICONDIRENTRY entries + image data (BMP or embedded PNG).
build 重算图像偏移：未改动条目字节级一致；替换/增删图像也能落对位。  / build recomputes image offsets: untouched entries stay byte-identical; replaced/added/removed images still land correctly.  / build recomputes image offsets: untouched entries stay byte-identical; replaced/added/removed images still land correctly.
有 Pillow 时附每帧尺寸与真实格式。  / with Pillow, per-frame size and real format are included.  / with Pillow, per-frame size and real format are included.
"""
from __future__ import annotations

import base64
import os
import json
import gzip
import io
import re
import struct
import wave
import tarfile
import zipfile
import email
import email.policy
from typing import List, Optional, Tuple

from ..blob import blob, sha256, unblob
from ..deps import has_ooxml_bridge
from ..probe import sniff
from ..registry import Handler, Context, register
from ._common import (
    decode_text, encode_text, reg_unescape, reg_escape,
    clark_to_prefixed, prefixed_to_clark, element_to_obj, document_to_obj,
    obj_to_element, load_sub_bytes, wrap_entry, entry_bytes, walk_boxes,
    binary_obj, build_markup, BinaryHandler, PILLO,
)


class IcoHandler(Handler):
    kind = "ico-frames"
    name = "ico"
    extensions = ("ico", "cur")
    lossless = True
    description = "ICO 图标：ICONDIR + 条目 + 图像数据（BMP/PNG），偏移重算"

    def probe(self, head: bytes, ext: str) -> bool:
        if ext not in self.extensions:
            return False
        t = struct.unpack_from("<H", head, 2)[0] if len(head) >= 4 else 0
        return head[:2] == b"\0\0" and t in (1, 2)

    def parse(self, path: str, ctx: Context) -> dict:
        with open(path, "rb") as fh:
            raw = fh.read()
        icon_type = struct.unpack_from("<H", raw, 2)[0]
        count = struct.unpack_from("<H", raw, 4)[0]
        frames = []
        for i in range(count):
            e = raw[6 + 16 * i: 6 + 16 * i + 16]
            w, h, colors, _res = e[0], e[1], e[2], e[3]
            planes, bitcount = struct.unpack_from("<HH", e, 4)
            size, off = struct.unpack_from("<II", e, 8)
            img = raw[off:off + size]
            frame = {
                "width": 256 if w == 0 else w,
                "height": 256 if h == 0 else h,
                "colors": colors, "planes": planes, "bitcount": bitcount,
                "format": "png" if img[:8] == b"\x89PNG\r\n\x1a\n" else "bmp",
                "data": {"encoding": "base64",
                         "data": base64.b64encode(img).decode("ascii")},
            }
            if PILLO is not None:
                try:
                    from io import BytesIO
                    im = PILLO.open(BytesIO(img))
                    frame["real_size"] = list(im.size)
                except Exception:
                    pass
            frames.append(frame)
        return {
            "kind": self.kind, "lossless": True,
            "meta": {"icon_type": icon_type, "frames": count},
            "content": {"frames": frames},
        }

    def build(self, obj: dict, path: str) -> None:
        frames = obj["content"]["frames"]
        out = bytearray(b"\0\0")
        out += struct.pack("<HH", obj["meta"].get("icon_type", 1), len(frames))
        off = 6 + 16 * len(frames)
        for f in frames:
            img = base64.b64decode(f["data"]["data"])
            w = 0 if f["width"] >= 256 else f["width"]
            h = 0 if f["height"] >= 256 else f["height"]
            out += bytes([w, h, f.get("colors", 0), 0])
            out += struct.pack("<HHII", f.get("planes", 0), f.get("bitcount", 32),
                               len(img), off)
            off += len(img)
        for f in frames:
            out += base64.b64decode(f["data"]["data"])
        with open(path, "wb") as fh:
            fh.write(bytes(out))


def register_format() -> None:
    register(IcoHandler())
