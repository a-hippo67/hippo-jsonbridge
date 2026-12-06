"""SVG 矢量图 格式转换器（单一格式模块）。  / SVG vector image format converter (single-format module).  / SVG vector image format converter (single-format module).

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

class MarkupHandler(Handler):
    """xml / svg：原文 + 元素树。 / xml / svg: raw text + element tree. / xml / svg: raw text + element tree."""

    kind = "markup"
    lossless = True
    description = "原文为真相（无损往返），tree 是附加的对象视图"

    def __init__(self, name: str, extensions: Tuple[str, ...], description: str = "",
                 with_tree: bool = False):
        self.name = name
        self.extensions = extensions
        self.with_tree = with_tree
        self.description = description or self.description

    def parse(self, path: str, ctx: Context) -> dict:
        with open(path, "rb") as fh:
            raw = fh.read()
        text, encoding = decode_text(raw)
        content = {"text": text, "encoding": encoding}
        meta: dict = {}
        if self.with_tree:
            try:
                from lxml import etree
                root = etree.fromstring(raw)
                doc = document_to_obj(root)
                content["tree"] = doc["tree"]
                content["nsmap"] = doc["nsmap"]
                content["use_tree"] = False
                meta["root"] = content["tree"]["tag"]
            except Exception as exc:
                content["tree_error"] = str(exc)
        return {"kind": "markup", "lossless": True, "content": content, "meta": meta}

    def build(self, obj: dict, path: str) -> None:
        content = obj["content"]
        if content.get("text") is not None:
            data = encode_text(content["text"], content.get("encoding", "utf-8"))
        elif content.get("tree") is not None:
            from lxml import etree
            data = etree.tostring(
                obj_to_element(content["tree"], content.get("nsmap")),
                pretty_print=True, xml_declaration=True, encoding="UTF-8")
        else:
            raise ValueError("markup 对象既没有 text 也没有 tree")
        with open(path, "wb") as fh:
            fh.write(data)


def register_format() -> None:
    register(MarkupHandler("svg", ("svg",), "矢量图（XML 方言）", with_tree=True))
