"""JSON 文档 格式转换器（单一格式模块）。  / JSON document format converter (single-format module).  / JSON document format converter (single-format module).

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

class JsonHandler(Handler):
    """json：原文 + 解析后的值，双份。改 value 请同时删掉 text。 / json: raw text + parsed value, both kept. If you edit value, delete text too. / json: raw text + parsed value, both kept. If you edit value, delete text too."""

    kind = "json"
    lossless = True
    description = "JSON 文档：原文保证无损，value 是解析结果"

    def __init__(self):
        self.name = "json"
        self.extensions = ("json", "gltf", "mcproject")

    def parse(self, path: str, ctx: Context) -> dict:
        with open(path, "rb") as fh:
            raw = fh.read()
        text, encoding = decode_text(raw)
        try:
            value = json.loads(text)
        except json.JSONDecodeError as exc:
            value = None
            error = str(exc)
        else:
            error = None
        content = {"text": text, "encoding": encoding, "value": value}
        if error:
            content["parse_error"] = error
        return {"kind": "json", "lossless": True, "content": content}

    def build(self, obj: dict, path: str) -> None:
        content = obj["content"]
        if content.get("text") is not None:
            data = encode_text(content["text"], content.get("encoding", "utf-8"))
        else:
            data = json.dumps(content.get("value"), ensure_ascii=False, indent=2).encode("utf-8")
        with open(path, "wb") as fh:
            fh.write(data)


# ---------------------------------------------------------------- URL 快捷方式  / URL shortcuts  / URL shortcuts


def register_format() -> None:
    register(JsonHandler())
