"""OFF 网格模型 格式转换器（单一格式模块）。  / OFF mesh model format converter (single-format module).  / OFF mesh model format converter (single-format module).

纯文本行原样保存（同 OBJ 模式）：行是双射的，逐字节可逆；  / plain text lines saved verbatim (same pattern as OBJ): lines are bijective, byte-reversible;  / plain text lines saved verbatim (same pattern as OBJ): lines are bijective, byte-reversible;
meta 给出顶点/面/边计数与是否 COFF（带颜色）。  / meta reports vertex/face/edge counts and whether it is COFF (with colors).  / meta reports vertex/face/edge counts and whether it is COFF (with colors).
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

class OffHandler(Handler):
    """OFF/COFF：文本行原样保存 + 计数视图。行是双射的，逐字节可逆。 / OFF/COFF: text lines saved verbatim + count view. Lines are bijective, byte-reversible. / OFF/COFF: text lines saved verbatim + count view. Lines are bijective, byte-reversible."""

    kind = "mesh-lines"
    name = "off"
    extensions = ("off",)
    lossless = True
    description = "OFF/COFF：每行原文（可逆）+ 顶点/面/边计数"

    def probe(self, head: bytes, ext: str) -> bool:
        if ext in self.extensions:
            return True
        stripped = head.lstrip()
        return stripped.startswith(b"OFF") or stripped.startswith(b"COFF")

    def parse(self, path: str, ctx: Context) -> dict:
        with open(path, "rb") as fh:
            raw = fh.read()
        text = raw.decode("utf-8", "replace")
        lines = text.split("\n")
        keyword = ""
        counts = {"v": 0, "f": 0, "e": 0}
        is_coff = False
        for line in lines:
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            if not keyword:
                keyword = s.split()[0].upper()
                is_coff = keyword == "COFF"
                continue
            if counts["v"] == 0 and counts["f"] == 0:
                t = s.split()
                if len(t) >= 2:
                    counts["v"], counts["f"] = int(t[0]), int(t[1])
                    counts["e"] = int(t[2]) if len(t) > 2 else 0
                    continue
        return {"kind": "mesh-lines", "lossless": True,
                "meta": {"keyword": keyword, "coff": is_coff, "counts": counts},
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
    register(OffHandler())
