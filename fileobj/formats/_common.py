"""格式转换器的共享工具函数。  / Shared utility functions for format converters.  / Shared utility functions for format converters.

这里只放**通用工具**（文本编码、XML 树对象化、归档条目递归等），  / only **generic utilities** live here (text encoding, XML-tree objectification, archive-entry recursion, etc.);  / only **generic utilities** live here (text encoding, XML-tree objectification, archive-entry recursion, etc.);
不放任何具体格式的处理逻辑 —— 每种格式都有自己独立的 .py 文件。  / no format-specific logic — every format has its own standalone .py file.  / no format-specific logic — every format has its own standalone .py file.
"""
from __future__ import annotations

import email
import email.policy
import hashlib
import io
import json
import os
import re
import struct
import tarfile
import zipfile
from typing import List, Optional, Tuple

from ..blob import blob, sha256, unblob
from ..deps import has_pillow
from ..probe import sniff
from ..registry import Handler, Context, register

# ---------------------------------------------------------------- 文本编码  / text encoding  / text encoding


def decode_text(raw: bytes) -> Tuple[str, str]:
    """尽力猜编码。返回 (text, encoding)。GBK 兜底照顾中文环境。 / Best-effort encoding guess. Returns (text, encoding); GBK fallback for Chinese environments. / Best-effort encoding guess. Returns (text, encoding); GBK fallback for Chinese environments."""
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8"), "utf-8-sig"
    if raw.startswith(b"\xff\xfe"):
        return raw[2:].decode("utf-16-le"), "utf-16-le"
    if raw.startswith(b"\xfe\xff"):
        return raw[2:].decode("utf-16-be"), "utf-16-be"
    try:
        return raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        pass
    try:
        return raw.decode("gbk"), "gbk"
    except UnicodeDecodeError:
        pass
    return raw.decode("latin-1"), "latin-1"


def encode_text(text: str, encoding: str) -> bytes:
    return text.encode(encoding)


# ---------------------------------------------------------------- reg 转义  / reg escaping  / reg escaping

_REG_ESCAPES = {"\\\\": "\\", '\\"': '"', "\\n": "\n", "\\r": "\r", "\\t": "\t"}


def reg_unescape(text: str) -> str:
    out, i = [], 0
    while i < len(text):
        ch = text[i]
        if ch == "\\" and i + 1 < len(text):
            pair = text[i:i + 2]
            if pair in _REG_ESCAPES:
                out.append(_REG_ESCAPES[pair])
                i += 2
                continue
        out.append(ch)
        i += 1
    return "".join(out)


def reg_escape(text: str) -> str:
    return (text.replace("\\", "\\\\").replace('"', '\\"')
            .replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t"))


# ---------------------------------------------------------------- XML 树  / XML tree  / XML tree


def clark_to_prefixed(clark: str, nsmap: dict) -> str:
    if not clark.startswith("{"):
        return clark
    uri, local = clark[1:].split("}", 1)
    for prefix, puri in (nsmap or {}).items():
        if puri == uri:
            return "%s:%s" % (prefix, local) if prefix else local
    return clark


def prefixed_to_clark(name: str, nsmap: dict) -> str:
    if name.startswith("{") or ":" not in name:
        return name
    prefix, local = name.split(":", 1)
    uri = nsmap.get(prefix)
    return "{%s}%s" % (uri, local) if uri else name


def element_to_obj(el, root_nsmap=None) -> dict:
    if root_nsmap is None:
        root_nsmap = dict(el.nsmap)
    obj = {
        "tag": clark_to_prefixed(el.tag, root_nsmap),
        "attrs": {k: v for k, v in el.attrib.items()},
        "children": [element_to_obj(child, root_nsmap) for child in el],
    }
    obj["attrs"] = {clark_to_prefixed(k, root_nsmap): v for k, v in obj["attrs"].items()}
    if el.text and el.text.strip():
        obj["text"] = el.text.strip()
    return obj


def document_to_obj(root_el) -> dict:
    return {"nsmap": {k or "": v for k, v in root_el.nsmap.items()},
            "tree": element_to_obj(root_el)}


def obj_to_element(obj, root_nsmap=None):
    from lxml import etree
    nsmap = root_nsmap if root_nsmap is not None else obj.get("nsmap") or {}
    clean = {k: v for k, v in nsmap.items() if k} or None
    tag = obj["tag"]
    if tag.startswith("{"):
        clark = tag
    elif ":" in tag and clean:
        clark = prefixed_to_clark(tag, nsmap)
    elif clean and nsmap.get("") and ":" not in tag:
        clark = "{%s}%s" % (nsmap[""], tag)
    else:
        clark = tag
    el = etree.Element(clark, nsmap=clean)
    for key, value in (obj.get("attrs") or {}).items():
        el.set(prefixed_to_clark(key, nsmap), value)
    if obj.get("text"):
        el.text = obj["text"]
    for child in obj.get("children") or []:
        el.append(obj_to_element(child, nsmap))
    return el


# ---------------------------------------------------------------- 归档条目  / archive entries  / archive entries


def load_sub_bytes(data: bytes, name: str, depth_left: int, flat: bool) -> Optional[dict]:
    if flat or depth_left <= 0:
        return None
    from ..core import load_bytes
    return load_bytes(data, name, depth=depth_left, flat=flat)


def wrap_entry(data: bytes, name: str, depth_left: int, flat: bool) -> dict:
    sub = load_sub_bytes(data, name, depth_left, flat)
    if sub is not None and sub.get("kind") == "binary":
        return {"data": {"encoding": "base64", "data": sub["content"]["data"], "size": len(data)}}
    if sub is not None:
        return {"object": sub}
    return {"data": blob(data)}


def entry_bytes(entry: dict) -> bytes:
    content = entry.get("content") or entry
    if "object" in content:
        from ..core import build_bytes
        return build_bytes(content["object"])
    if "data" in content:
        return unblob(content["data"])
    raise ValueError("条目 %r 既没有 data 也没有 object" % entry.get("name"))


# ---------------------------------------------------------------- ISO-BMFF box


def walk_boxes(data: bytes) -> List[dict]:
    boxes: List[dict] = []
    pos, total = 0, len(data)
    while pos + 8 <= total:
        size = struct.unpack(">I", data[pos:pos + 4])[0]
        btype = data[pos + 4:pos + 8].decode("latin-1")
        header = 8
        if size == 1:
            size = struct.unpack(">Q", data[pos + 8:pos + 16])[0]
            header = 16
        elif size == 0:
            size = total - pos
        boxes.append({"type": btype, "size": size, "header": header})
        if size <= 0:
            break
        pos += size
    return boxes


# ---------------------------------------------------------------- 透传对象  / passthrough object  / passthrough object


def binary_obj(fmt: str, raw: bytes, extra: Optional[dict] = None) -> dict:
    content = {"encoding": "base64", "data": blob(raw)["data"], "size": len(raw)}
    if extra:
        content.update(extra)
    return {"kind": "binary", "format": fmt, "lossless": True, "content": content}


def build_markup(obj: dict, path: str) -> None:
    """markup 家族（html/rtf/mhtml）共用的 build：原文优先，tree 兜底。 / Shared build for the markup family (html/rtf/mhtml): raw text first, tree as fallback. / Shared build for the markup family (html/rtf/mhtml): raw text first, tree as fallback."""
    content = obj["content"]
    if content.get("text") is not None:
        data = encode_text(content["text"], content.get("encoding", "utf-8"))
    elif content.get("tree") is not None:
        from lxml import etree
        data = etree.tostring(obj_to_element(content["tree"], content.get("nsmap")),
                              pretty_print=True, xml_declaration=True, encoding="UTF-8")
    else:
        raise ValueError("markup 对象既没有 text 也没有 tree")
    with open(path, "wb") as fh:
        fh.write(data)


# 透传处理器供降级路径复用（docx-family 缺 ooxml-bridge 时用）  / passthrough handlers reused by the degradation path (docx family without ooxml-bridge)  / passthrough handlers reused by the degradation path (docx family without ooxml-bridge)
from .misc import BinaryHandler  # noqa: E402

PILLO = None
if has_pillow():
    from PIL import Image  # noqa: E402
    PILLO = Image
