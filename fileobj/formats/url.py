"""Internet 快捷方式 格式转换器（单一格式模块）。  / Internet shortcut format converter (single-format module).  / Internet shortcut format converter (single-format module).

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

class UrlHandler(Handler):
    """url：INI 风格快捷方式，键值对象，重建。 / url: INI-style shortcut, key-value object, rebuilt. / url: INI-style shortcut, key-value object, rebuilt."""

    kind = "shortcut"
    name = "url"
    extensions = ("url",)
    lossless = True
    description = "Internet 快捷方式：段 + 键值对"

    def parse(self, path: str, ctx: Context) -> dict:
        with open(path, "rb") as fh:
            raw = fh.read()
        text, encoding = decode_text(raw)
        sections: List[dict] = []
        current = None
        prologue: List[str] = []
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("[") and stripped.endswith("]"):
                current = {"name": stripped[1:-1], "items": []}
                sections.append(current)
            elif "=" in stripped and current is not None:
                key, value = stripped.split("=", 1)
                current["items"].append({"key": key, "value": value})
            elif stripped and current is None:
                prologue.append(line)
        url = ""
        for sec in sections:
            for item in sec["items"]:
                if item["key"].lower() == "url":
                    url = item["value"]
        return {
            "kind": "shortcut",
            "lossless": True,
            "content": {"sections": sections, "prologue": prologue, "url": url},
        }

    def build(self, obj: dict, path: str) -> None:
        content = obj["content"]
        lines = list(content.get("prologue") or [])
        for sec in content.get("sections") or []:
            lines.append("[%s]" % sec["name"])
            for item in sec.get("items") or []:
                lines.append("%s=%s" % (item["key"], item["value"]))
            lines.append("")
        lines.append("")   # 文件末尾的空行（与常见导出格式一致） / blank line at EOF (matches common export format)
        text = "\r\n".join(lines)
        with open(path, "wb") as fh:
            fh.write(encode_text(text, "utf-8"))


# ---------------------------------------------------------------- 注册表脚本  / registry scripts  / registry scripts

_REG_ESCAPES = {"\\\\": "\\", '\\"': '"', "\\n": "\n", "\\r": "\r", "\\t": "\t"}


def register_format() -> None:
    register(UrlHandler())
