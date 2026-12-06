"""HTML 网页 格式转换器（单一格式模块）。  / HTML web page format converter (single-format module).  / HTML web page format converter (single-format module).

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

class HtmlHandler(Handler):
    """html / htm：原文 + 提取的 title/链接等 meta。 / html / htm: raw text + extracted meta (title/links, etc.). / html / htm: raw text + extracted meta (title/links, etc.)."""

    kind = "markup"
    name = "html"
    extensions = ("html", "htm")
    lossless = True
    description = "网页原文无损往返，meta 提供 title/链接/脚本统计"

    def parse(self, path: str, ctx: Context) -> dict:
        with open(path, "rb") as fh:
            raw = fh.read()
        text, encoding = decode_text(raw)
        title = re.search(r"<title[^>]*>(.*?)</title>", text, re.S | re.I)
        links = re.findall(r'<a\s[^>]*href=["\']([^"\']+)', text, re.I)
        scripts = len(re.findall(r"<script\b", text, re.I))
        return {
            "kind": "markup",
            "lossless": True,
            "meta": {"title": title.group(1).strip() if title else "",
                     "links": links, "script_count": scripts},
            "content": {"text": text, "encoding": encoding},
        }

    build = staticmethod(build_markup)


def register_format() -> None:
    register(HtmlHandler())
