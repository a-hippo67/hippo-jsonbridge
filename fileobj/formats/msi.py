"""Windows Installer 包 格式转换器（单一格式模块）。  / Windows Installer package format converter (single-format module).  / Windows Installer package format converter (single-format module).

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

class BinaryHandler(Handler):
    """透传兜底：元数据 + base64 原文。往返字节级一致。 / Passthrough fallback: metadata + base64 raw bytes. Byte-identical roundtrip. / Passthrough fallback: metadata + base64 raw bytes. Byte-identical roundtrip."""

    kind = "binary"
    lossless = True
    description = "原字节 base64 透传 + 魔数元数据"

    def __init__(self, name: str = "binary", extensions: Tuple[str, ...] = (),
                 magic: Optional[bytes] = None, description: str = "",
                 fmt: Optional[str] = None):
        self.name = name
        self.extensions = extensions
        self.kind = "binary"
        self.magic = magic
        self.lossless = True
        self.description = description or self.description
        self._fmt = fmt

    def probe(self, head: bytes, ext: str) -> bool:
        if ext in self.extensions:
            if self.magic is None or head[:len(self.magic)] == self.magic:
                return True
            return False
        if self.magic is not None and head[:len(self.magic)] == self.magic:
            return True
        return False

    def parse(self, path: str, ctx: Context) -> dict:
        with open(path, "rb") as fh:
            raw = fh.read()
        fmt = self._fmt or os.path.splitext(path)[1].lstrip(".").lower()
        extra = {"magic": sniff(raw[:512])}
        return binary_obj(fmt, raw, extra)

    def build(self, obj: dict, path: str) -> None:
        data = unblob(obj["content"])
        with open(path, "wb") as fh:
            fh.write(data)


def register_format() -> None:
    register(BinaryHandler(name='msi', extensions=('msi',), magic=b'\xd0\xcf\x11\xe0', description='Windows Installer 包'))
