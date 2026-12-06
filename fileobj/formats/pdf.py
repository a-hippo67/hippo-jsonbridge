"""PDF 文档 格式转换器（单一格式模块）。  / PDF document format converter (single-format module).  / PDF document format converter (single-format module).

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

class PdfHandler(Handler):
    kind = "pdf"
    name = "pdf"
    extensions = ("pdf",)
    lossless = True
    description = "PDF：版本/页数等轻量元数据，原文透传（结构不重排）"

    def probe(self, head: bytes, ext: str) -> bool:
        return ext in self.extensions and head[:5] == b"%PDF-"

    def parse(self, path: str, ctx: Context) -> dict:
        with open(path, "rb") as fh:
            raw = fh.read()
        version = None
        match = re.match(rb"%PDF-(\d\.\d)", raw)
        if match:
            version = match.group(1).decode("ascii")
        pages = len(re.findall(rb"/Type\s*/Page[\s>/\]]", raw))
        has_text = b"/Font" in raw
        has_images = b"/Image" in raw
        meta = {
            "pdf_version": version,
            "pages": pages,
            "has_fonts": has_text,
            "has_images": has_images,
            "linearized": b"/Linearized" in raw,
        }
        return {"kind": "pdf", "lossless": True, "meta": meta,
                "content": {"data": blob(raw)}}

    def build(self, obj: dict, path: str) -> None:
        with open(path, "wb") as fh:
            fh.write(unblob(obj["content"]["data"]))


def register_format() -> None:
    register(PdfHandler())
