"""MP3 音频 格式转换器（单一格式模块）。  / MP3 audio format converter (single-format module).  / MP3 audio format converter (single-format module).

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

class Mp3Handler(Handler):
    """MP3：音频流透传 + ID3v1/v1.1 标签解析（latin-1 双射解码，保证字节可逆）。 / MP3: audio stream passthrough + ID3v1/v1.1 tag parsing (bijective latin-1 decoding, byte-reversible). / MP3: audio stream passthrough + ID3v1/v1.1 tag parsing (bijective latin-1 decoding, byte-reversible)."""

    kind = "audio-stream"
    name = "mp3"
    extensions = ("mp3",)
    lossless = True
    description = "MP3：ID3v1/v1.1 标签对象化，音频帧透传"

    def probe(self, head: bytes, ext: str) -> bool:
        return ext in self.extensions and (head[:3] == b"ID3" or head[:2] in (b"\xff\xfb", b"\xff\xfa", b"\xff\xf3", b"\xff\xf2"))

    def parse(self, path: str, ctx: Context) -> dict:
        with open(path, "rb") as fh:
            raw = fh.read()
        content = {}
        meta: dict = {}
        if raw[:3] == b"ID3":
            size = ((raw[6] & 0x7F) << 21) | ((raw[7] & 0x7F) << 14) | \
                   ((raw[8] & 0x7F) << 7) | (raw[9] & 0x7F)
            meta["id3v2_size"] = 10 + size
            content["id3v2"] = blob(raw[:10 + size])
            audio = raw[10 + size:]
        else:
            audio = raw
        if len(audio) >= 128 and audio[-128:-125] == b"TAG":
            tag = audio[-128:]
            audio = audio[:-128]
            comment = tag[97:127]
            track = None
            if comment[28] == 0 and comment[29] != 0:   # ID3v1.1 轨道号 / ID3v1.1 track number
                track = comment[29]
                comment = comment[:28] + b"\x00"
            # 只剥 \x00 不剥空格：ID3v1 里尾部空格与 \0 是不同的字节，剥空格会破坏往返  / strip only \x00, not spaces: in ID3v1 a trailing space and \0 are different bytes; stripping spaces breaks the roundtrip  / strip only \x00, not spaces: in ID3v1 a trailing space and \0 are different bytes; stripping spaces breaks the roundtrip
            content["id3v1"] = {
                "title": tag[3:33].rstrip(b"\x00").decode("latin-1"),
                "artist": tag[33:63].rstrip(b"\x00").decode("latin-1"),
                "album": tag[63:93].rstrip(b"\x00").decode("latin-1"),
                "year": tag[93:97].rstrip(b"\x00").decode("latin-1"),
                "comment": comment.rstrip(b"\x00").decode("latin-1"),
                "track": track,
                "genre": tag[127],
            }
            meta["id3v1"] = True
        else:
            content["id3v1"] = None
            meta["id3v1"] = False
        content["audio"] = blob(audio)
        meta["magic"] = sniff(raw[:512])
        return {"kind": "audio-stream", "lossless": True, "meta": meta, "content": content}

    def build(self, obj: dict, path: str) -> None:
        c = obj["content"]
        out = bytearray()
        if c.get("id3v2"):
            out += unblob(c["id3v2"])
        out += unblob(c["audio"])
        tag = c.get("id3v1")
        if tag:
            def field(text: str, size: int) -> bytes:
                """ID3v1 没有编码声明：latin-1 写不下时按简中环境惯例走 GBK 字节。 / ID3v1 has no encoding declaration: bytes that do not fit latin-1 are written as GBK, per Simplified-Chinese convention. / ID3v1 has no encoding declaration: bytes that do not fit latin-1 are written as GBK, per Simplified-Chinese convention."""
                try:
                    raw = text.encode("latin-1")
                except UnicodeEncodeError:
                    raw = text.encode("gbk")
                return raw[:size].ljust(size, b"\x00")

            body = b"TAG" + field(tag.get("title", ""), 30) + field(tag.get("artist", ""), 30) \
                + field(tag.get("album", ""), 30) + field(tag.get("year", ""), 4)
            track = tag.get("track")
            comment = tag.get("comment", "").encode("latin-1", "replace")[:28]
            if track is not None:
                # ID3v1.1 布局：comment(28) + \0 + track(1)，共 30 字节，genre 另算  / ID3v1.1 layout: comment(28) + \0 + track(1), 30 bytes total; genre is separate  / ID3v1.1 layout: comment(28) + \0 + track(1), 30 bytes total; genre is separate
                body += comment.ljust(28, b"\x00") + b"\x00" + bytes([int(track) & 0xFF])
            else:
                body += tag.get("comment", "").encode("latin-1", "replace").ljust(30, b"\x00")[:30]
            body += bytes([int(tag.get("genre", 255)) & 0xFF])
            out += body[:128]
        with open(path, "wb") as fh:
            fh.write(bytes(out))


def register_format() -> None:
    register(Mp3Handler())
