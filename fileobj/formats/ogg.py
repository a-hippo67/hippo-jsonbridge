"""Ogg 音频容器 格式转换器（单一格式模块）。  / Ogg audio container format converter (single-format module).  / Ogg audio container format converter (single-format module).

页级结构：OggS 头 + 段表 + payload。build 时按页重组并重算 CRC  / page-level structure: OggS header + segment table + payload. build reassembles pages and recomputes CRC  / page-level structure: OggS header + segment table + payload. build reassembles pages and recomputes CRC
（polynomial 0x04c11db7，不反射）——未改动的页字节级一致，改过  / (polynomial 0x04c11db7, not reflected) — untouched pages are byte-identical, and pages with  / (polynomial 0x04c11db7, not reflected) — untouched pages are byte-identical, and pages with
payload 的页 CRC 也会被正确重算。  / modified payload get their CRC correctly recomputed.  / modified payload get their CRC correctly recomputed.
"""
from __future__ import annotations

import base64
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

_CRC_TABLE = []
for _i in range(256):
    _r = _i << 24
    for _ in range(8):
        _r = ((_r << 1) ^ 0x04C11DB7) & 0xFFFFFFFF if (_r & 0x80000000) else (_r << 1) & 0xFFFFFFFF
    _CRC_TABLE.append(_r)


def ogg_crc(data: bytes) -> int:
    crc = 0
    for b in data:
        crc = ((crc << 8) & 0xFFFFFFFF) ^ _CRC_TABLE[((crc >> 24) & 0xFF) ^ b]
    return crc


def _split_pages(raw: bytes) -> Tuple[List[dict], bool]:
    pages = []
    pos = 0
    while pos + 27 <= len(raw):
        if raw[pos:pos + 4] != b"OggS":
            break
        version = raw[pos + 4]
        header_type = raw[pos + 5]
        granule = struct.unpack_from("<q", raw, pos + 6)[0]
        serial = struct.unpack_from("<I", raw, pos + 14)[0]
        seq = struct.unpack_from("<I", raw, pos + 18)[0]
        crc = struct.unpack_from("<I", raw, pos + 22)[0]
        nseg = raw[pos + 26]
        seg_table = raw[pos + 27:pos + 27 + nseg]
        body = pos + 27 + nseg
        size = sum(seg_table)
        payload = raw[body:body + size]
        pages.append({
            "header_type": header_type, "granule": granule,
            "serial": serial, "seq": seq, "segments": list(seg_table),
            "data": payload,
        })
        pos = body + size
    return pages, (pos == len(raw))


def _codec_of(payload: bytes) -> Tuple[str, dict]:
    if payload[:7] == b"\x01vorbis":
        ch = payload[11]
        rate = struct.unpack_from("<I", payload, 12)[0]
        return "vorbis", {"channels": ch, "rate": rate}
    if payload[:8] == b"OpusHead":
        ch = payload[9]
        return "opus", {"channels": ch, "rate": 48000}
    if payload[:5] == b"\x7fFLAC":
        return "flac", {}
    if payload[:8] == b"fishead\0" or payload[:6] == b"Theora":
        return "theora", {}
    return "unknown", {}


class OggHandler(Handler):
    kind = "ogg-pages"
    name = "ogg"
    extensions = ("ogg", "oga", "opus", "ogv")
    lossless = True
    description = "Ogg 容器：页结构（granule/serial/seq/段表），payload 透传，CRC 重算"

    def probe(self, head: bytes, ext: str) -> bool:
        return ext in self.extensions and head[:4] == b"OggS"

    def parse(self, path: str, ctx: Context) -> dict:
        with open(path, "rb") as fh:
            raw = fh.read()
        pages, complete = _split_pages(raw)
        codec, cinfo = ("unknown", {})
        if pages:
            codec, cinfo = _codec_of(pages[0]["data"])
        out_pages = []
        for p in pages:
            out_pages.append({
                "header_type": p["header_type"], "granule": p["granule"],
                "serial": p["serial"], "seq": p["seq"],
                "segments": p["segments"],
                "data": {"encoding": "base64",
                         "data": base64.b64encode(p["data"]).decode("ascii")},
            })
        return {
            "kind": self.kind, "lossless": True,
            "meta": {
                "codec": codec, "complete": complete,
                "pages": len(pages), **cinfo,
            },
            "content": {"pages": out_pages},
        }

    def build(self, obj: dict, path: str) -> None:
        out = bytearray()
        for p in obj["content"]["pages"]:
            payload = base64.b64decode(p["data"]["data"]) if isinstance(p["data"], dict) else p["data"]
            segs = bytes(p["segments"])
            nseg = len(segs)
            head = bytearray(b"OggS")
            head += bytes([0, p.get("header_type", 0)])
            head += struct.pack("<qII", p.get("granule", -1),
                                p.get("serial", 0), p.get("seq", 0))
            head += b"\0\0\0\0"            # CRC 占位 / CRC placeholder
            head += bytes([nseg]) + segs
            crc = ogg_crc(bytes(head) + payload)
            struct.pack_into("<I", head, 22, crc)
            out += head + payload
        with open(path, "wb") as fh:
            fh.write(bytes(out))


def register_format() -> None:
    register(OggHandler())
