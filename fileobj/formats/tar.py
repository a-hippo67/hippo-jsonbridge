"""TAR 归档 格式转换器（单一格式模块）。  / TAR archive format converter (single-format module).  / TAR archive format converter (single-format module).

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

class TarHandler(Handler):
    kind = "tar-tree"
    name = "tar"
    extensions = ("tar",)
    lossless = "content"
    description = "tar 归档：成员元数据 + 递归对象化"

    def parse(self, path: str, ctx: Context) -> dict:
        entries: List[dict] = []
        with tarfile.open(path, "r:*") as tf:
            for member in tf.getmembers():
                if not member.isfile():
                    entries.append({"name": member.name, "type": member.type.decode() if isinstance(member.type, bytes) else str(member.type),
                                    "mode": member.mode, "size": member.size})
                    continue
                fh = tf.extractfile(member)
                data = fh.read() if fh else b""
                entry = {
                    "name": member.name,
                    "size": member.size,
                    "mode": member.mode,
                    "uid": member.uid, "gid": member.gid,
                    "mtime": member.mtime,
                    "uname": member.uname, "gname": member.gname,
                    "sha256": sha256(data),
                }
                entry.update(wrap_entry(data, member.name, ctx.depth - 1, ctx.flat))
                entries.append(entry)
        return {"kind": "tar-tree", "lossless": self.lossless,
                "content": {"entries": entries}}

    def build(self, obj: dict, path: str) -> None:
        with tarfile.open(path, "w", format=tarfile.GNU_FORMAT) as tf:
            for entry in obj["content"]["entries"]:
                if entry.get("type") and entry.get("type") != "0" and "data" not in entry and "object" not in entry:
                    info = tarfile.TarInfo(entry["name"])
                    info.type = entry["type"] if isinstance(entry["type"], bytes) else bytes(entry["type"], "ascii")
                    info.mode = entry.get("mode", 0o644)
                    info.size = entry.get("size", 0)
                    tf.addfile(info)
                    continue
                data = entry_bytes(entry)
                info = tarfile.TarInfo(entry["name"])
                info.size = len(data)
                info.mode = entry.get("mode", 0o644)
                info.uid = entry.get("uid", 0)
                info.gid = entry.get("gid", 0)
                info.mtime = entry.get("mtime", 0)
                info.uname = entry.get("uname", "") or ""
                info.gname = entry.get("gname", "") or ""
                tf.addfile(info, io.BytesIO(data))


def register_format() -> None:
    register(TarHandler())
