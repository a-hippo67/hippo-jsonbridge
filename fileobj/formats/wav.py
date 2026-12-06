"""WAV PCM 音频 格式转换器（单一格式模块）。  / WAV PCM audio format converter (single-format module).  / WAV PCM audio format converter (single-format module).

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

class WavHandler(Handler):
    kind = "audio-pcm"
    name = "wav"
    extensions = ("wav",)
    lossless = True
    description = "WAV：声道/采样率/位深 + PCM 采样数组（采样级无损）"

    def probe(self, head: bytes, ext: str) -> bool:
        return ext in self.extensions and head[:4] == b"RIFF" and head[8:12] == b"WAVE"

    def parse(self, path: str, ctx: Context) -> dict:
        with wave.open(path, "rb") as w:
            params = {
                "channels": w.getnchannels(),
                "sample_rate": w.getframerate(),
                "bits": w.getsampwidth() * 8,
                "codec": "pcm_s%dle" % (w.getsampwidth() * 8),
                "compression": w.getcomptype(),
            }
            frames = w.readframes(w.getnframes())
        content = dict(params)
        content["data"] = blob(frames)
        content["duration_seconds"] = round(
            len(frames) / (params["channels"] * params["sample_rate"] * params["bits"] // 8), 3)
        return {"kind": "audio-pcm", "lossless": True, "content": content}

    def build(self, obj: dict, path: str) -> None:
        c = obj["content"]
        with wave.open(path, "wb") as w:
            w.setnchannels(int(c["channels"]))
            w.setframerate(int(c["sample_rate"]))
            w.setsampwidth(int(c["bits"]) // 8)
            w.setcomptype(c.get("compression", "NONE"), "not compressed")
            w.writeframes(unblob(c["data"]))


def register_format() -> None:
    register(WavHandler())
