"""glTF-Binary 模型 格式转换器（单一格式模块）。  / glTF-Binary model format converter (single-format module).  / glTF-Binary model format converter (single-format module).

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

class GlbHandler(Handler):
    """glTF-Binary：12 字节头 + JSON chunk + BIN chunk，全部结构化。 / glTF-Binary: 12-byte header + JSON chunk + BIN chunk, fully structured. / glTF-Binary: 12-byte header + JSON chunk + BIN chunk, fully structured."""

    kind = "gltf-binary"
    name = "glb"
    extensions = ("glb",)
    lossless = True
    description = "glTF-Binary：JSON 场景对象化 + BIN 块透传"

    def probe(self, head: bytes, ext: str) -> bool:
        return ext in self.extensions and head[:4] == b"glTF"

    def parse(self, path: str, ctx: Context) -> dict:
        with open(path, "rb") as fh:
            raw = fh.read()
        version, length = struct.unpack("<II", raw[4:12])
        chunks: List[dict] = []
        pos = 12
        while pos + 8 <= min(length, len(raw)):
            clen, ctype = struct.unpack("<I4s", raw[pos:pos + 8])
            body = raw[pos + 8:pos + 8 + clen]
            chunk = {"type": ctype.decode("latin-1").rstrip("\x00"), "size": clen}
            if chunk["type"] == "JSON":
                # 原字节为真相（可逆），json 是解析视图；编辑 json 后删掉 data 走重建  / raw bytes are the truth (reversible); json is the parsed view — after editing json, delete data to trigger rebuild  / raw bytes are the truth (reversible); json is the parsed view — after editing json, delete data to trigger rebuild
                chunk["data"] = blob(body)
                try:
                    chunk["json"] = json.loads(body.decode("utf-8"))
                except json.JSONDecodeError as exc:
                    chunk["json_error"] = str(exc)
            else:
                chunk["data"] = blob(body)
            chunks.append(chunk)
            pos += 8 + clen
        return {"kind": "gltf-binary", "lossless": True,
                "meta": {"version": version, "declared_length": length, "chunks": len(chunks)},
                "content": {"chunks": chunks}}

    def build(self, obj: dict, path: str) -> None:
        out = bytearray()
        chunks_out: List[Tuple[str, bytes]] = []
        for chunk in obj["content"]["chunks"]:
            ctype = chunk["type"]
            if "data" in chunk:
                body = unblob(chunk["data"])
            elif "json" in chunk:   # 用户只留了 json 视图 → 重新序列化 / user kept only the json view -> re-serialize
                body = json.dumps(chunk["json"], ensure_ascii=False,
                                  separators=(",", ":")).encode("utf-8")
                if len(body) % 4:
                    body += b"\x20" * (4 - len(body) % 4)   # 规范要求空格填充到 4 字节 / spec requires space padding to 4 bytes
            else:
                raise ValueError("chunk %r 缺少 json/data" % ctype)
            if ctype != "JSON" and len(body) % 4:
                body += b"\x00" * (4 - len(body) % 4)
            chunks_out.append((ctype, body))
        total = 12 + sum(8 + len(body) for _, body in chunks_out)
        out += struct.pack("<4sII", b"glTF", obj["meta"].get("version", 2), total)
        for ctype, body in chunks_out:
            out += struct.pack("<I4s", len(body), ctype.encode("latin-1").ljust(4, b"\x00"))
            out += body
        with open(path, "wb") as fh:
            fh.write(bytes(out))


def register_format() -> None:
    register(GlbHandler())
