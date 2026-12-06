"""兜底与"元数据"级格式。  / Fallback and "metadata"-tier formats.  / Fallback and "metadata"-tier formats.

对图片/音视频这类"本质是一段压缩比特流"的格式，把像素/帧数据摊成 JSON  / for formats whose essence is a compressed bitstream (images, audio/video), spreading pixel/frame data into JSON  / for formats whose essence is a compressed bitstream (images, audio/video), spreading pixel/frame data into JSON
既不现实也不诚实 —— 所以对象表示 = 元数据 + base64 原文，往返字节级一致。  / is neither practical nor honest — so the object = metadata + base64 raw bytes, byte-identical roundtrip.  / is neither practical nor honest — so the object = metadata + base64 raw bytes, byte-identical roundtrip.
需要像素级/采样级对象化的格式（PNG、WAV 等）在各自模块里单独做。  / formats needing pixel/sample-level objectification (PNG, WAV, etc.) are handled in their own modules.  / formats needing pixel/sample-level objectification (PNG, WAV, etc.) are handled in their own modules.
"""
from __future__ import annotations

import os
from typing import List, Optional, Tuple

from ..blob import blob, sha256, unblob
from ..probe import sniff
from ..registry import Handler, Context, register


def binary_obj(fmt: str, raw: bytes, extra: Optional[dict] = None) -> dict:
    content = {"encoding": "base64", "data": blob(raw)["data"], "size": len(raw)}
    if extra:
        content.update(extra)
    return {"kind": "binary", "format": fmt, "lossless": True, "content": content}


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


def register_all() -> None:
    """注册所有透传级格式。 / Registers all passthrough-tier formats. / Registers all passthrough-tier formats."""
    binary = [
        # (扩展名元组, 魔数或 None, 说明)  / (extension tuple, magic or None, description)  / (extension tuple, magic or None, description)
        (("psd",), b"8BPS", "Photoshop 文档：图层/蒙版等编辑信息，二进制透传"),
        (("dpx",), None, "数字电影交换格式，单帧图像，透传"),
        (("msi",), b"\xd0\xcf\x11\xe0", "Windows Installer 包（OLE 复合文档），透传"),
        (("lnk",), b"4C\x00\x00\x00\x00", "Windows 快捷方式，透传"),
        (("ldb",), None, "LevelDB 排序表文件，透传"),
        (("mp",), None, "Mind+ 项目文件（zip 容器，但为保留私有结构按透传处理）"),
        (("flac",), b"fLaC", "无损音频，透传（采样级对象化暂不支持）"),
        (("aac",), None, "AAC 音频流，透传"),
        (("mkv",), b"\x1aE\xdf\xa3", "Matroska 容器（EBML），透传"),
        (("webm",), b"\x1aE\xdf\xa3", "WebM 容器（EBML），透传"),
        (("avi",), b"RIFF", "AVI 容器（RIFF），透传"),
        (("flv",), b"FLV\x01", "Flash Video，透传"),
        (("fbx",), None, "Autodesk FBX 3D 模型，透传"),
        (("7z",), b"7z\xbc\xaf\x27\x1c", "7-Zip 压缩包，透传（压缩流不展开）"),
        (("rar",), b"Rar!", "RAR 压缩包，透传"),
    ]
    for exts, magic, desc in binary:
        register(BinaryHandler(name=exts[0], extensions=exts, magic=magic, description=desc))
