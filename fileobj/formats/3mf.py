"""3MF 3D 制造包 格式转换器（单一格式模块）。  / 3MF 3D manufacturing package format converter (single-format module).  / 3MF 3D manufacturing package format converter (single-format module).

3MF = zip 包（[Content_Types].xml + _rels/.rels + 3D/3dmodel.model）。  / 3MF = a zip package ([Content_Types].xml + _rels/.rels + 3D/3dmodel.model).  / 3MF = a zip package ([Content_Types].xml + _rels/.rels + 3D/3dmodel.model).
条目字节原样保留（content 级无损），meta 解析 model XML 给出  / entry bytes are kept verbatim (content-level lossless); meta parses the model XML to give  / entry bytes are kept verbatim (content-level lossless); meta parses the model XML to give
单位/对象数/顶点数/三角形数视图。  / a view of units / object count / vertex count / triangle count.  / a view of units / object count / vertex count / triangle count.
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

_3MF_NS = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"

class ThreeMfHandler(Handler):
    """3MF：zip 条目原样保留 + model XML 摘要。条目数据一致（content 级无损）。 / 3MF: zip entries kept verbatim + model XML summary. Entry data identical (content-level lossless). / 3MF: zip entries kept verbatim + model XML summary. Entry data identical (content-level lossless)."""

    kind = "3mf-package"
    name = "3mf"
    extensions = ("3mf",)
    lossless = "content"
    description = "3MF 包：zip 条目树 + 3dmodel.xml 摘要（单位/对象/顶点/三角形）"

    def probe(self, head: bytes, ext: str) -> bool:
        if ext in self.extensions:
            return head[:2] == b"PK"
        return False

    def parse(self, path: str, ctx: Context) -> dict:
        import xml.etree.ElementTree as ET
        ns = {"m": _3MF_NS}
        entries: List[dict] = []
        meta: dict = {}
        with zipfile.ZipFile(path) as zf:
            for info in zf.infolist():
                if info.is_dir():
                    entries.append({"name": info.filename, "dir": True})
                    continue
                data = zf.read(info)
                entry = {"name": info.filename, "size": len(data),
                         "sha256": sha256(data)}
                entry.update(wrap_entry(data, info.filename, ctx.depth - 1, ctx.flat))
                entries.append(entry)
                if info.filename.lower().endswith(".model"):
                    root = ET.fromstring(data)
                    meta["unit"] = root.get("unit", "millimeter")
                    objects = root.findall("m:resources/m:object", ns)
                    meta["objects"] = len(objects)
                    nv = nf = 0
                    for o in objects:
                        mesh = o.find("m:mesh", ns)
                        if mesh is None:
                            continue
                        nv += len(mesh.findall("m:vertices/m:vertex", ns))
                        nf += len(mesh.findall("m:triangles/m:triangle", ns))
                    meta["vertices"] = nv
                    meta["triangles"] = nf
        return {"kind": "3mf-package", "lossless": self.lossless,
                "meta": meta, "content": {"entries": entries}}

    def build(self, obj: dict, path: str) -> None:
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
            for entry in obj["content"]["entries"]:
                if entry.get("dir"):
                    zf.writestr(entry["name"].rstrip("/") + "/", b"")
                    continue
                zf.writestr(entry["name"], entry_bytes(entry))


def register_format() -> None:
    register(ThreeMfHandler())
