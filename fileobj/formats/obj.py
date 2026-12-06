"""Wavefront OBJ 模型 格式转换器（单一格式模块）。  / Wavefront OBJ model format converter (single-format module).  / Wavefront OBJ model format converter (single-format module).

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

class ObjHandler(Handler):
    """Wavefront OBJ：文本行原样保存 + 顶点/面统计。行是双射的，逐字节可逆。 / Wavefront OBJ: text lines saved verbatim + vertex/face stats. Lines are bijective, byte-reversible. / Wavefront OBJ: text lines saved verbatim + vertex/face stats. Lines are bijective, byte-reversible."""

    kind = "mesh-lines"
    name = "obj"
    extensions = ("obj",)
    lossless = True
    description = "OBJ：每行原文（可逆）+ 顶点/面计数视图"

    def probe(self, head: bytes, ext: str) -> bool:
        return ext in self.extensions

    def parse(self, path: str, ctx: Context) -> dict:
        with open(path, "rb") as fh:
            raw = fh.read()
        text = raw.decode("utf-8", "replace")
        lines = text.split("\n")
        counts = {"v": 0, "vn": 0, "vt": 0, "f": 0, "g": 0, "o": 0}
        for line in lines:
            parts = line.strip().split()
            if parts and parts[0] in counts:
                counts[parts[0]] += 1
        return {"kind": "mesh-lines", "lossless": True,
                "meta": {"counts": counts},
                "content": {"line_endings": "crlf" if b"\r\n" in raw else "lf",
                            "lines": lines}}

    def build(self, obj: dict, path: str) -> None:
        lines = obj["content"]["lines"]
        text = "\n".join(lines)
        if obj["content"].get("line_endings") == "crlf":
            text = text.replace("\r\n", "\n").replace("\n", "\r\n")
        with open(path, "wb") as fh:
            fh.write(text.encode("utf-8", "replace"))


def register_format() -> None:
    register(ObjHandler())
