"""MHTML 网页归档 格式转换器（单一格式模块）。  / MHTML web archive format converter (single-format module).  / MHTML web archive format converter (single-format module).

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

class MhtmlHandler(Handler):
    """mhtml：MIME 归档。原文无损 + MIME 部件清单。 / mhtml: MIME archive. Lossless raw text + MIME part inventory. / mhtml: MIME archive. Lossless raw text + MIME part inventory."""

    kind = "markup"
    name = "mhtml"
    extensions = ("mhtml", "mht")
    lossless = True
    description = "MIME 归档：原文无损，parts 是部件清单"

    def parse(self, path: str, ctx: Context) -> dict:
        with open(path, "rb") as fh:
            raw = fh.read()
        text, encoding = decode_text(raw)
        parts = []
        try:
            msg = email.message_from_bytes(raw, policy=email.policy.default)
            for part in msg.walk():
                payload = part.get_payload(decode=True) or b""
                parts.append({
                    "content_type": part.get_content_type(),
                    "location": part.get("Content-Location", ""),
                    "size": len(payload),
                    "sha256": __import__("hashlib").sha256(payload).hexdigest(),
                    "inline": part.get_content_disposition() in (None, "inline"),
                })
        except Exception as exc:
            parts = [{"error": str(exc)}]
        return {
            "kind": "markup",
            "lossless": True,
            "meta": {"parts": parts},
            "content": {"text": text, "encoding": encoding},
        }

    build = staticmethod(build_markup)


def register_format() -> None:
    register(MhtmlHandler())
