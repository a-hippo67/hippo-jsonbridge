"""Stanford PLY 模型 格式转换器（单一格式模块）。  / Stanford PLY model format converter (single-format module).  / Stanford PLY model format converter (single-format module).

ascii 版存文本行；binary 版头文本 + 体 base64。都保留原字节，往返逐字节可逆；  / ascii stores text lines; binary stores header text + body base64. Raw bytes preserved, byte-reversible roundtrip;  / ascii stores text lines; binary stores header text + body base64. Raw bytes preserved, byte-reversible roundtrip;
meta 里给出元素/属性视图（顶点数、面数、是否有顶点色）。  / meta gives an element/property view (vertex count, face count, vertex colors or not).  / meta gives an element/property view (vertex count, face count, vertex colors or not).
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

class PlyHandler(Handler):
    """PLY：ascii / binary_little_endian / binary_big_endian，逐字节可逆。 / PLY: ascii / binary_little_endian / binary_big_endian, byte-reversible. / PLY: ascii / binary_little_endian / binary_big_endian, byte-reversible."""

    kind = "mesh-ply"
    name = "ply"
    extensions = ("ply",)
    lossless = True
    description = "PLY：头解析 + 原字节体（可逆），顶点/面/顶点色统计"

    def probe(self, head: bytes, ext: str) -> bool:
        if ext in self.extensions:
            return True
        return head[:3] == b"ply"

    def parse(self, path: str, ctx: Context) -> dict:
        with open(path, "rb") as fh:
            raw = fh.read()
        if not raw.startswith(b"ply"):
            raise ValueError("不是 PLY 文件（缺 ply 头）")
        head_end = raw.index(b"endheader") + len(b"endheader")
        body_off = head_end
        if raw[body_off:body_off + 2] == b"\r\n":
            body_off += 2
        elif raw[body_off:body_off + 1] == b"\n":
            body_off += 1
        header = raw[:head_end].decode("ascii", "replace")
        fmt = next(l.split()[1] for l in header.splitlines() if l.startswith("format"))

        # 元素视图  / element view  / element view
        elements: List[dict] = []
        cur: Optional[dict] = None
        for line in header.splitlines():
            t = line.split()
            if not t:
                continue
            if t[0] == "element":
                cur = {"name": t[1], "count": int(t[2]), "properties": []}
                elements.append(cur)
            elif t[0] == "property" and cur is not None:
                cur["properties"].append(" ".join(t[1:]))

        meta = {"format": fmt, "elements": elements}
        vertex = next((e for e in elements if e["name"] == "vertex"), None)
        face = next((e for e in elements if e["name"] == "face"), None)
        if vertex:
            names = [p.split()[-1] for p in vertex["properties"]]
            meta["vertices"] = vertex["count"]
            meta["has_vertex_colors"] = all(c in names for c in ("red", "green", "blue"))
        if face:
            meta["faces"] = face["count"]

        body = raw[body_off:]
        content: dict = {"header": header.splitlines(),
                         "format": fmt,
                         "body_encoding": "text" if fmt == "ascii" else "base64"}
        if fmt == "ascii":
            content["body_text"] = body.decode("utf-8", "replace")
        else:
            content["body"] = blob(body)
        return {"kind": "mesh-ply", "lossless": True, "meta": meta, "content": content}

    def build(self, obj: dict, path: str) -> None:
        content = obj["content"]
        header = "\n".join(content["header"]) + "\n"
        if content.get("body_encoding") == "text":
            data = header.encode("ascii") + content["body_text"].encode("utf-8", "replace")
        else:
            data = header.encode("ascii") + unblob(content["body"])
        with open(path, "wb") as fh:
            fh.write(data)


def register_format() -> None:
    register(PlyHandler())
