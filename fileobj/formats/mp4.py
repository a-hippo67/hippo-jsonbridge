"""MP4 视频 格式转换器（单一格式模块）。  / MP4 video format converter (single-format module).  / MP4 video format converter (single-format module).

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

class Mp4FamilyHandler(Handler):
    kind = "container-boxes"
    name = "mp4"
    extensions = ("mp4",)
    lossless = True
    description = "ISO-BMFF 容器：顶层 box 结构（ftyp/moov/mdat...），数据透传"

    def probe(self, head: bytes, ext: str) -> bool:
        if ext not in self.extensions:
            return False
        if head[4:8] == b"ftyp":
            return True
        if head[4:8] == b"moov" or head[4:8] == b"mdat" or head[4:8] == b"wide":
            return True
        return False

    def parse(self, path: str, ctx: Context) -> dict:
        with open(path, "rb") as fh:
            raw = fh.read()
        boxes = walk_boxes(raw)
        meta: dict = {}
        if len(raw) >= 12 and raw[4:8] == b"ftyp":
            meta["brand"] = raw[8:12].decode("latin-1").strip()
        meta["boxes"] = [b["type"] for b in boxes]
        meta["largest_box"] = max(boxes, key=lambda b: b["size"])["type"] if boxes else None
        return {"kind": "container-boxes", "lossless": True, "meta": meta,
                "content": {"boxes": boxes, "data": blob(raw)}}

    def build(self, obj: dict, path: str) -> None:
        with open(path, "wb") as fh:
            fh.write(unblob(obj["content"]["data"]))


def register_format() -> None:
    register(Mp4FamilyHandler())
