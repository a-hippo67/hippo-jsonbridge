"""tex TeX 排版源文件 格式转换器（单一格式模块）。  / tex TeX typesetting source format converter (single-format module).  / tex TeX typesetting source format converter (single-format module).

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

class TextHandler(Handler):
    """txt / md / tex：对象即文本。 / txt / md / tex: the object is the text. / txt / md / tex: the object is the text."""

    kind = "text"
    lossless = True
    description = "纯文本对象，逐字节可逆"

    def __init__(self, name: str, extensions: Tuple[str, ...], description: str = ""):
        self.name = name
        self.extensions = extensions
        self.description = description or self.description

    def parse(self, path: str, ctx: Context) -> dict:
        with open(path, "rb") as fh:
            raw = fh.read()
        text, encoding = decode_text(raw)
        return {
            "kind": "text",
            "lossless": True,
            "content": {
                "text": text,
                "encoding": encoding,
                "line_endings": "crlf" if b"\r\n" in raw else "lf",
                "lines": text.count("\n") + (0 if text.endswith("\n") or not text else 1),
            },
        }

    def build(self, obj: dict, path: str) -> None:
        content = obj["content"]
        encoding = content.get("encoding", "utf-8")
        text = content["text"]
        if content.get("line_endings") == "crlf":
            text = text.replace("\r\n", "\n").replace("\n", "\r\n")
        with open(path, "wb") as fh:
            fh.write(encode_text(text, encoding))


def register_format() -> None:
    register(TextHandler("tex", ("tex",), "TeX 排版源文件"))
