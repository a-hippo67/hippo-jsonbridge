"""Windows 注册表脚本 格式转换器（单一格式模块）。  / Windows registry script format converter (single-format module).  / Windows registry script format converter (single-format module).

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

class RegHandler(Handler):
    """reg：Windows 注册表导出脚本（UTF-16LE + BOM + CRLF）。 / reg: Windows registry export script (UTF-16LE + BOM + CRLF). / reg: Windows registry export script (UTF-16LE + BOM + CRLF)."""

    kind = "registry"
    name = "reg"
    extensions = ("reg",)
    lossless = True
    description = "注册表脚本：键路径 + 值（string/dword/hex...），重建"

    def _read(self, path: str) -> str:
        with open(path, "rb") as fh:
            raw = fh.read()
        if raw.startswith(b"\xff\xfe"):
            return raw[2:].decode("utf-16-le")
        if raw.startswith(b"\xef\xbb\xbf"):
            return raw[3:].decode("utf-8")
        return decode_text(raw)[0]

    def parse(self, path: str, ctx: Context) -> dict:
        text = self._read(path)
        lines = text.split("\r\n")
        header = lines[0] if lines and lines[0].strip().startswith("Windows Registry") else ""
        start = 1 if header else 0
        sections: List[dict] = []
        current = None
        for line in lines[start:]:
            stripped = line.strip()
            if stripped.startswith("[") and stripped.endswith("]"):
                current = {"key": stripped[1:-1], "values": []}
                sections.append(current)
            elif "=" in stripped and current is not None:
                left, raw_value = stripped.split("=", 1)
                if left == "@":
                    item = {"name": "", "type": "string", "value": reg_unescape(raw_value[1:-1] if raw_value.startswith('"') else raw_value)}
                elif raw_value.startswith('"'):
                    item = {"name": reg_unescape(left[1:-1]), "type": "string",
                            "value": reg_unescape(raw_value[1:-1])}
                elif raw_value.startswith("dword:"):
                    item = {"name": reg_unescape(left[1:-1]), "type": "dword",
                            "value": int(raw_value[6:], 16)}
                elif raw_value.startswith("qword:"):
                    item = {"name": reg_unescape(left[1:-1]), "type": "qword",
                            "value": int(raw_value[6:], 16)}
                elif raw_value.startswith("hex"):
                    body = raw_value[3:]
                    sub = ""
                    if body.startswith("("):
                        close = body.index(")")
                        sub = body[1:close]
                        body = body[close + 1:]
                    hexstr = body.lstrip(":").replace(",", "").replace(" ", "")
                    data = bytes.fromhex(hexstr) if hexstr else b""
                    item = {"name": reg_unescape(left[1:-1]), "type": "hex",
                            "hex_type": sub, "data": data.hex()}
                else:
                    item = {"name": reg_unescape(left[1:-1]), "type": "unknown", "raw": raw_value}
                current["values"].append(item)
        return {
            "kind": "registry",
            "lossless": True,
            "content": {"header": header or "Windows Registry Editor Version 5.00",
                        "sections": sections},
        }

    def build(self, obj: dict, path: str) -> None:
        content = obj["content"]
        out: List[str] = [content.get("header") or "Windows Registry Editor Version 5.00", ""]
        for sec in content.get("sections") or []:
            out.append("[%s]" % sec["key"])
            for item in sec.get("values") or []:
                name = item.get("name", "")
                left = "@" if name == "" else '"%s"' % reg_escape(name)
                vtype = item.get("type", "string")
                if vtype == "string":
                    out.append('%s="%s"' % (left, reg_escape(item.get("value", ""))))
                elif vtype == "dword":
                    out.append("%s=dword:%08x" % (left, int(item.get("value", 0))))
                elif vtype == "qword":
                    out.append("%s=qword:%016x" % (left, int(item.get("value", 0))))
                elif vtype == "hex":
                    data = bytes.fromhex(item.get("data", ""))
                    sub = "(%s)" % item["hex_type"] if item.get("hex_type") else ""
                    hexstr = ",".join("%02x" % b for b in data)
                    out.append("%s=hex%s:%s" % (left, sub, hexstr))
                else:
                    out.append("%s=%s" % (left, item.get("raw", "")))
            out.append("")
        # reg 导出格式每个段之后都有一个空行（含文件结尾）  / the reg export format has a blank line after every section (including at EOF)  / the reg export format has a blank line after every section (including at EOF)
        with open(path, "wb") as fh:
            fh.write(b"\xff\xfe" + ("\r\n".join(out) + "\r\n").encode("utf-16-le"))


# ---------------------------------------------------------------- 标记语言  / markup languages  / markup languages


def register_format() -> None:
    register(RegHandler())
