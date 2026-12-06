"""docx Office 文档 格式转换器（单一格式模块）。  / docx Office document format converter (single-format module).  / docx Office document format converter (single-format module).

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

class OoxmlHandler(Handler):
    kind = "ooxml-package"
    name = "ooxml"
    extensions = ("docx", "xlsx", "pptx")
    # 与 image/markup 同一模式：native 原字节优先（无损）；package 是完整包对象，  / same pattern as image/markup: native raw bytes win (lossless); package is the full package object,  / same pattern as image/markup: native raw bytes win (lossless); package is the full package object,
    # 编辑 parts 后删掉 native，build 会从对象重建（逐 part 字节级）。  / after editing parts, delete native and build rebuilds from the object (byte-level per part).  / after editing parts, delete native and build rebuilds from the object (byte-level per part).
    lossless = "content"
    description = "Open XML 文档：native 原字节 + 完整包对象（ooxml-bridge）"

    def parse(self, path: str, ctx: Context) -> dict:
        from ooxml_bridge import Package
        from ooxml_bridge.codec import detect_format
        from ooxml_bridge import jsonio
        pkg = Package.open(path)
        fmt = detect_format(pkg)
        inner = jsonio.package_json(pkg, fmt)
        inner.pop("schema", None)
        with open(path, "rb") as fh:
            raw = fh.read()
        return {"kind": "ooxml-package", "lossless": "content", "format": fmt,
                "content": {"native": {"encoding": "base64", "data": blob(raw)["data"],
                                       "size": len(raw)},
                            "package": inner}}

    def build(self, obj: dict, path: str) -> None:
        from ooxml_bridge import jsonio
        content = obj["content"]
        if content.get("native"):
            with open(path, "wb") as fh:
                fh.write(unblob(content["native"]))
            return
        pkg = jsonio.package_from_any_json(content.get("package") or {})
        pkg.save(path)

class _FallbackOoxml(OoxmlHandler):
    def parse(self, path: str, ctx: Context) -> dict:
        with open(path, "rb") as fh:
            raw = fh.read()
        from ._common import binary_obj
        return binary_obj("docx-family", raw, {"note": "ooxml-bridge 不可用，降级为透传"})

    def build(self, obj: dict, path: str) -> None:
        from ._common import BinaryHandler
        BinaryHandler().build(obj, path)


def register_format() -> None:
    register(OoxmlHandler() if has_ooxml_bridge() else _FallbackOoxml())
