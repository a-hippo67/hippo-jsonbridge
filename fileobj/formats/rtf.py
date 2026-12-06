"""RTF 富文本 格式转换器（单一格式模块）。  / RTF rich text format converter (single-format module).  / RTF rich text format converter (single-format module).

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

class RtfHandler(Handler):
    """rtf：原文（RTF 是文本格式，天然可逆）+ 提取的纯文本。 / rtf: raw text (RTF is a text format, naturally reversible) + extracted plain text. / rtf: raw text (RTF is a text format, naturally reversible) + extracted plain text."""

    kind = "markup"
    name = "rtf"
    extensions = ("rtf",)
    lossless = True
    description = "富文本：原文无损，plain_text 是去控制字的近似"

    def parse(self, path: str, ctx: Context) -> dict:
        with open(path, "rb") as fh:
            raw = fh.read()
        text, encoding = decode_text(raw)
        version = re.search(r"\\rtf1\\?(ansi|mac|pcd|pc|pca)?", text)
        plain = re.sub(r"\\[a-z]+-?\d* ?", "", text)
        plain = re.sub(r"[{}]", "", plain)
        return {
            "kind": "markup",
            "lossless": True,
            "meta": {"version": "rtf1" if version else None,
                     "plain_text": plain.strip()[:2000]},
            "content": {"text": text, "encoding": encoding},
        }

    build = staticmethod(build_markup)


def register_format() -> None:
    register(RtfHandler())
