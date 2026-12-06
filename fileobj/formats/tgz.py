"""tgz gzip 流 格式转换器（单一格式模块）。  / tgz gzip stream format converter (single-format module).  / tgz gzip stream format converter (single-format module).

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

class GzipHandler(Handler):
    kind = "gzip"
    name = "gzip"
    extensions = ("gz", "tgz")
    lossless = "content"
    description = "gzip 单文件：解压后的内容继续对象化（tgz 解出 tar 树）"

    def parse(self, path: str, ctx: Context) -> dict:
        with gzip.open(path, "rb") as fh:
            inner = fh.read()
        base = os.path.basename(path)
        for suf in (".gz", ".tgz"):
            if base.lower().endswith(suf):
                base = base[: -len(suf)]
                break
        if base.lower().endswith(".tar"):
            inner_name = base
        else:
            inner_name = base + (".tar" if path.lower().endswith("tgz") else "")
        inner_obj = load_sub_bytes(inner, inner_name or "inner", ctx.depth - 1, ctx.flat)
        content = {"method": "gzip", "size": len(inner)}
        if inner_obj is not None and inner_obj.get("kind") != "binary":
            content["inner"] = inner_obj
        else:
            content["data"] = blob(inner)
        return {"kind": "gzip", "lossless": self.lossless, "content": content}

    def build(self, obj: dict, path: str) -> None:
        content = obj["content"]
        if "inner" in content:
            from ..core import build_bytes
            inner = build_bytes(content["inner"])
        else:
            inner = unblob(content["data"])
        with open(path, "wb") as fh:
            with gzip.GzipFile(fileobj=fh, mode="wb", mtime=0) as gz:
                gz.write(inner)


def register_format() -> None:
    register(GzipHandler())
