"""tiff 图片 格式转换器（单一格式模块）。  / tiff image format converter (single-format module).  / tiff image format converter (single-format module).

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

class ImageHandler(Handler):
    kind = "image"
    lossless = True       # 有 native 时字节级；删 native 走像素重编码（jpeg/webp 有损） / byte-level with native; deleting native re-encodes pixels (lossy for jpeg/webp)
    description = "native=原文件字节（无损），pixels=解码像素数组"

    def __init__(self, name: str, extensions: Tuple[str, ...], pil_format: str):
        self.name = name
        self.extensions = extensions
        self._pil_format = pil_format

    def probe(self, head: bytes, ext: str) -> bool:
        return ext in self.extensions

    def parse(self, path: str, ctx: Context) -> dict:
        with open(path, "rb") as fh:
            raw = fh.read()
        content = {"native": {"encoding": "base64", "data": blob(raw)["data"], "size": len(raw)}}
        meta: dict = {}
        if PILLO is not None:
            try:
                img = PILLO.open(io.BytesIO(raw))
                content["pixels"] = {
                    "width": img.width,
                    "height": img.height,
                    "mode": img.mode,
                    "data": blob(img.tobytes()),
                }
                meta.update({
                    "width": img.width,
                    "height": img.height,
                    "mode": img.mode,
                    "pil_format": img.format,
                    "animated": getattr(img, "n_frames", 1) > 1,
                    "frames": getattr(img, "n_frames", 1),
                })
                if img.mode == "P" and img.getpalette():
                    meta["palette_colors"] = len(img.getpalette()) // 3
                if self.name == "gif":
                    meta["max_colors"] = 256
            except Exception as exc:
                meta["pixels_error"] = str(exc)
        else:
            meta["note"] = "Pillow 未安装，仅提供原字节透传"
        return {"kind": "image", "lossless": True, "meta": meta, "content": content}

    def build(self, obj: dict, path: str) -> None:
        content = obj["content"]
        if content.get("native"):
            data = unblob(content["native"])
            with open(path, "wb") as fh:
                fh.write(data)
            return
        pixels = content.get("pixels")
        if not pixels or PILLO is None:
            raise ValueError("没有 native 且无法用像素重建（缺 Pillow 或像素数据）")
        img = PILLO.frombytes(pixels["mode"], (pixels["width"], pixels["height"]),
                              unblob(pixels["data"]))
        img.save(path, format=self._pil_format)


def register_format() -> None:
    register(ImageHandler("tiff", ("tiff", "tif"), "TIFF"))
