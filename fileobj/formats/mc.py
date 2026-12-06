"""Golly Macrocell 图案 格式转换器（单一格式模块）。  / Golly MacroCell pattern format converter (single-format module).  / Golly MacroCell pattern format converter (single-format module).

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

class McHandler(Handler):
    """Golly MacroCell：树编码文本。原样保存保证可逆，附规则元数据。 / Golly MacroCell: tree-encoded text. Saved verbatim for reversibility, with rule metadata. / Golly MacroCell: tree-encoded text. Saved verbatim for reversibility, with rule metadata."""

    kind = "cellular-mc"

    def __init__(self):
        self.name = "mc"
        self.extensions = ("mc",)
        self._text = __import__("fileobj.formats.txt", fromlist=["TextHandler"]).TextHandler("mc", ("mc",), "")

    def parse(self, path: str, ctx: Context) -> dict:
        obj = self._text.parse(path, ctx)
        text = obj["content"]["text"]
        rule = None
        for line in text.splitlines():
            if line.startswith("#R"):
                rule = line[2:].strip()
            elif line.startswith("#r"):
                rule = line[2:].strip()
        obj["meta"] = {"rule": rule}
        return obj

    def build(self, obj: dict, path: str) -> None:
        self._text.build(obj, path)


def register_format() -> None:
    register(McHandler())
