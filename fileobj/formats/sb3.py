"""Scratch 3.0 项目（zip 容器） 格式转换器（单一格式模块）。  / Scratch 3.0 project (zip container) format converter (single-format module).  / Scratch 3.0 project (zip container) format converter (single-format module).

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

class ZipHandler(Handler):
    kind = "zip-tree"
    name = "zip"
    extensions = ("sb3",)
    lossless = "content"     # 条目数据一致；压缩参数/时间戳不保证逐字节 / entry data identical; compression params/timestamps not byte-guaranteed
    description = "zip 条目树：文本/已知格式条目继续对象化，其余 base64"

    def parse(self, path: str, ctx: Context) -> dict:
        entries: List[dict] = []
        with zipfile.ZipFile(path) as zf:
            for info in zf.infolist():
                if info.is_dir():
                    entries.append({"name": info.filename, "dir": True})
                    continue
                data = zf.read(info)
                entry = {
                    "name": info.filename,
                    "size": len(data),
                    "compressed_size": info.compress_size,
                    "compress_type": {0: "store", 8: "deflate"}.get(info.compress_type, str(info.compress_type)),
                    "date_time": list(info.date_time),
                    "crc32": "%08x" % (info.CRC & 0xFFFFFFFF),
                    "sha256": sha256(data),
                }
                entry.update(wrap_entry(data, info.filename, ctx.depth - 1, ctx.flat))
                entries.append(entry)
        return {"kind": "zip-tree", "lossless": self.lossless,
                "content": {"entries": entries}}

    def build(self, obj: dict, path: str) -> None:
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
            for entry in obj["content"]["entries"]:
                if entry.get("dir"):
                    zi = zipfile.ZipInfo(entry["name"].rstrip("/") + "/",
                                         date_time=tuple(entry.get("date_time") or (1980, 1, 1, 0, 0, 0)))
                    zi.external_attr = 0o40755 << 16
                    zf.writestr(zi, b"")
                    continue
                data = entry_bytes(entry)
                date = tuple(entry.get("date_time") or (1980, 1, 1, 0, 0, 0))
                if len(date) != 6:
                    date = (1980, 1, 1, 0, 0, 0)
                info = zipfile.ZipInfo(entry["name"], date_time=date)
                info.compress_type = zipfile.ZIP_DEFLATED
                if entry.get("compress_type") == "store" and "date_time" in entry:
                    info.compress_type = zipfile.ZIP_STORED
                zf.writestr(info, data)


def register_format() -> None:
    register(ZipHandler())
