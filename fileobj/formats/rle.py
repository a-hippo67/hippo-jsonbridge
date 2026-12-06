"""Golly RLE 图案 格式转换器（单一格式模块）。  / Golly RLE pattern format converter (single-format module).  / Golly RLE pattern format converter (single-format module).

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

class RleHandler(Handler):
    """Golly RLE：header + pattern 字符串为真相（可逆），cells 是展开视图。 / Golly RLE: the header + pattern string is the truth (reversible); cells is the expanded view. / Golly RLE: the header + pattern string is the truth (reversible); cells is the expanded view."""

    kind = "cellular-rle"
    name = "rle"
    extensions = ("rle",)
    lossless = True
    description = "Golly RLE：规则/尺寸/图案串对象化；cells 是坐标展开"

    def probe(self, head: bytes, ext: str) -> bool:
        return ext in self.extensions

    def parse(self, path: str, ctx: Context) -> dict:
        with open(path, "rb") as fh:
            raw = fh.read()
        text, encoding = decode_text(raw)
        comments: List[str] = []
        header: dict = {}
        pattern_lines: List[str] = []
        in_pattern = False
        for line in text.split("\n"):
            stripped = line.strip()
            if not in_pattern and stripped.startswith("#"):
                comments.append(line)
                continue
            if not in_pattern and "=" in stripped and not stripped.startswith("#"):
                for key, value in re.findall(r"(\w+)\s*=\s*([^,]+)", stripped):
                    key = key.strip().lower()
                    value = value.strip()
                    if key in ("x", "y"):
                        header[key] = int(value)
                    else:
                        header[key] = value
                if re.search(r"\d+[bo$!]", stripped) or stripped.endswith("!"):
                    in_pattern = True
                    match = re.search(r"(?:x\s*=\s*\d+\s*,\s*y\s*=\s*\d+(?:,\s*rule\s*=\s*[^,]+)?)", stripped)
                    if match and stripped[match.end():].strip():
                        pattern_lines.append(stripped[match.end():].strip())
                continue
            if in_pattern or re.search(r"[\dbo$!]", stripped):
                in_pattern = True
                pattern_lines.append(stripped)

        pattern = "".join(pattern_lines)
        pattern = pattern[:pattern.index("!") + 1] if "!" in pattern else pattern
        trailing_newline = raw.endswith(b"\n")

        # 展开坐标（0 起）：b=死 o=活 $=换行  / expanded coordinates (0-based): b=dead o=alive $=newline  / expanded coordinates (0-based): b=dead o=alive $=newline
        cells: List[List[int]] = []
        x = y = 0
        count_str = ""
        for ch in pattern:
            if ch.isdigit():
                count_str += ch
                continue
            n = int(count_str) if count_str else 1
            count_str = ""
            if ch == "b":
                x += n
            elif ch == "o":
                cells.extend([[x + i, y] for i in range(n)])
                x += n
            elif ch == "$":
                y += n
                x = 0
            elif ch == "!":
                break
        return {
            "kind": "cellular-rle", "lossless": True,
            "content": {"comments": comments, "header": header,
                        "pattern": pattern, "cells": cells,
                        "trailing_newline": trailing_newline,
                        "line_endings": "crlf" if b"\r\n" in raw else "lf"},
            "meta": {"live_cells": len(cells),
                     "width": header.get("x"), "height": header.get("y"),
                     "rule": header.get("rule")},
        }

    def build(self, obj: dict, path: str) -> None:
        content = obj["content"]
        lines = list(content.get("comments") or [])
        header = content.get("header") or {}
        parts = []
        if header.get("x") is not None:
            parts.append("x = %d" % header["x"])
        if header.get("y") is not None:
            parts.append("y = %d" % header["y"])
        if header.get("rule"):
            parts.append("rule = %s" % header["rule"])
        lines.append(", ".join(parts))
        lines.append(content.get("pattern", ""))
        text = "\n".join(lines)
        if content.get("trailing_newline"):
            text += "\n"
        if content.get("line_endings") == "crlf":
            text = text.replace("\r\n", "\n").replace("\n", "\r\n")   # normalize first, avoid \r\r\n
        with open(path, "wb") as fh:
            fh.write(encode_text(text, "utf-8"))


def register_format() -> None:
    register(RleHandler())
