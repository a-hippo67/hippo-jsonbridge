"""STL 网格模型 格式转换器（单一格式模块）。  / STL mesh model format converter (single-format module).  / STL mesh model format converter (single-format module).

由 _common 提供共享工具；本文件只包含本格式的 Handler 实现与注册。  / shared utilities come from _common; this file only holds this format's Handler implementation and registration.  / shared utilities come from _common; this file only holds this format's Handler implementation and registration.
"""
from __future__ import annotations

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

class StlHandler(Handler):
    """STL：binary 解析成三角数组（float32 精确往返）；ASCII 存文本。 / STL: binary parsed into triangle arrays (exact float32 roundtrip); ASCII stores text. / STL: binary parsed into triangle arrays (exact float32 roundtrip); ASCII stores text."""

    kind = "mesh-stl"
    name = "stl"
    extensions = ("stl",)
    lossless = True
    description = "STL：二进制三角数组 / ASCII 文本，可逆"

    def probe(self, head: bytes, ext: str) -> bool:
        return ext in self.extensions

    @staticmethod
    def _is_ascii(head: bytes) -> bool:
        try:
            text = head[:512].decode("ascii")
        except UnicodeDecodeError:
            return False
        return text.lstrip().lower().startswith("solid") and b"facet" in head

    def parse(self, path: str, ctx: Context) -> dict:
        with open(path, "rb") as fh:
            raw = fh.read()
        if self._is_ascii(raw):
            return {"kind": "mesh-stl", "lossless": True, "meta": {"binary": False},
                    "content": {"text": raw.decode("utf-8", "replace")}}
        header = raw[:80]
        count = struct.unpack("<I", raw[80:84])[0]
        triangles: List[dict] = []
        pos = 84
        for _ in range(count):
            values = struct.unpack("<12fH", raw[pos:pos + 50])
            triangles.append({
                "normal": list(values[0:3]),
                "vertices": [list(values[3:6]), list(values[6:9]), list(values[9:12])],
                "attr": values[12],
            })
            pos += 50
        return {"kind": "mesh-stl", "lossless": True,
                "meta": {"binary": True, "triangles": count},
                "content": {"header": blob(header), "triangles": triangles}}

    def build(self, obj: dict, path: str) -> None:
        content = obj["content"]
        if content.get("text") is not None:
            with open(path, "wb") as fh:
                fh.write(content["text"].encode("utf-8"))
            return
        header = unblob(content["header"])[:80].ljust(80, b"\x00")
        tris = content["triangles"]
        out = bytearray(header + struct.pack("<I", len(tris)))
        for tri in tris:
            floats = list(tri["normal"]) + [v for vertex in tri["vertices"] for v in vertex]
            out += struct.pack("<12fH", *floats, int(tri.get("attr", 0)))
        with open(path, "wb") as fh:
            fh.write(bytes(out))


def register_format() -> None:
    register(StlHandler())
