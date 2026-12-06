"""顶层入口：load（文件->对象）、build（对象->文件）、roundtrip（自证）。  / Top-level entries: load (file->object), build (object->file), roundtrip (self-check).  / Top-level entries: load (file->object), build (object->file), roundtrip (self-check).

``format`` 字段是规范名（``jpg`` 统一写成 ``jpeg``）；  / The ``format`` field is the canonical name (``jpg`` is unified to ``jpeg``);  / The ``format`` field is the canonical name (``jpg`` is unified to ``jpeg``);
``meta`` 里永远带 ``size`` 与 ``sha256``，透传类靠它们自证。  / ``meta`` always carries ``size`` and ``sha256``; passthrough handlers rely on them for self-verification.  / ``meta`` always carries ``size`` and ``sha256``; passthrough handlers rely on them for self-verification.
"""
from __future__ import annotations

import json
import os
import tempfile
from typing import Optional

from .blob import sha256
from .errors import BuildError
from .probe import sniff
from .registry import Context, get_handler, handler_for_kind

#: 扩展名 -> 规范格式名（同义词归一）  / extension -> canonical format name (synonyms normalized)  / extension -> canonical format name (synonyms normalized)
SYNONYMS = {
    "jpg": "jpeg", "tif": "tiff", "htm": "html", "mid": "midi",
    "tgz": "tar+gzip", "3d": "3d",
}


def canonical_format(ext: str) -> str:
    ext = ext.lower().lstrip(".")
    return SYNONYMS.get(ext, ext)


def detect(path: str):
    """返回 (handler, 规范格式名)。 / Returns (handler, canonical format name). / Returns (handler, canonical format name)."""
    ext = os.path.splitext(path)[1]
    with open(path, "rb") as fh:
        head = fh.read(512)
    handler = get_handler(ext.lstrip("."), head)
    return handler, canonical_format(ext.lstrip("."))


def _finish(obj: dict, handler, fmt: str, raw: bytes) -> dict:
    obj.setdefault("schema", 1)
    obj.setdefault("kind", handler.kind)
    obj.setdefault("format", fmt)
    obj.setdefault("lossless", handler.lossless)
    meta = obj.setdefault("meta", {})
    meta.setdefault("size", len(raw))
    meta.setdefault("sha256", sha256(raw))
    meta["magic"] = sniff(raw[:512])
    return obj


def load_bytes(data: bytes, name: str, depth: int = 3, flat: bool = False) -> dict:
    """字节 -> 对象（zip 条目、gz 内层都走这里）。 / bytes -> object (zip entries and gz inner layers both go through here). / bytes -> object (zip entries and gz inner layers both go through here)."""
    ext = os.path.splitext(name)[1].lstrip(".")
    fmt = canonical_format(ext or "bin")
    fd, tmp = tempfile.mkstemp(suffix="." + (ext or "bin"), prefix="fileobj-")
    os.close(fd)
    try:
        with open(tmp, "wb") as fh:
            fh.write(data)
        handler, fmt2 = detect(tmp)
        fmt = fmt2 if handler.kind != "binary" else fmt
        obj = handler.parse(tmp, Context(depth, flat, _sub_loader))
        return _finish(obj, handler, fmt, data)
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


def _sub_loader(data: bytes, name: str, depth_left: int) -> Optional[dict]:
    if depth_left <= 0:
        return None
    return load_bytes(data, name, depth=depth_left)


def load(path: str, depth: int = 3, flat: bool = False) -> dict:
    """文件 -> JSON 对象。``depth`` 控制嵌套对象化的层数（zip 套 docx 等）。 / file -> JSON object. ``depth`` controls nesting levels of sub-objectification (zip containing docx, etc.). / file -> JSON object. ``depth`` controls nesting levels of sub-objectification (zip containing docx, etc.)."""
    with open(path, "rb") as fh:
        raw = fh.read()
    return load_bytes(raw, os.path.basename(path), depth=depth, flat=flat)


def build(obj: dict, path: str) -> None:
    """JSON 对象 -> 文件。``kind`` 决定用哪个处理器。 / JSON object -> file. ``kind`` decides which handler to use. / JSON object -> file. ``kind`` decides which handler to use."""
    kind = obj.get("kind")
    if not kind:
        raise BuildError("对象缺少 kind 字段，无法构建")
    handler = handler_for_kind(kind)
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    handler.build(obj, path)


def build_bytes(obj: dict) -> bytes:
    """对象 -> 字节（嵌套重建用）。 / object -> bytes (for nested rebuilds). / object -> bytes (for nested rebuilds)."""
    fd, tmp = tempfile.mkstemp(prefix="fileobj-build-")
    os.close(fd)
    try:
        build(obj, tmp)
        with open(tmp, "rb") as fh:
            return fh.read()
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


def save(obj: dict, path: str, indent: int = 2) -> None:
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=indent)
        fh.write("\n")


def roundtrip(path: str, out: Optional[str] = None, depth: int = 3) -> dict:
    """load -> build -> 比对。返回报告，不替你吹保真级别。 / load -> build -> compare. Returns a report; no fidelity hype on your behalf. / load -> build -> compare. Returns a report; no fidelity hype on your behalf."""
    obj = load(path, depth=depth)
    ext = os.path.splitext(path)[1] or ".out"
    if out is None:
        out = os.path.join(tempfile.gettempdir(), "fileobj-roundtrip-" + os.path.basename(path))
    if os.path.abspath(out) == os.path.abspath(path):
        out = out + ".new"
    build(obj, out)

    with open(path, "rb") as fh:
        src = fh.read()
    with open(out, "rb") as fh:
        dst = fh.read()
    claimed = obj.get("lossless")
    if src == dst:
        verdict = "byte-identical"
    elif claimed == "content":
        verdict = "content-level"
    else:
        verdict = "rebuilt"
    return {
        "source": path,
        "rebuilt": out,
        "source_sha256": sha256(src),
        "rebuilt_sha256": sha256(dst),
        "byte_identical": src == dst,
        "claimed_lossless": claimed,
        "verdict": verdict,
        "format": obj.get("format"),
        "kind": obj.get("kind"),
    }


# 注册所有格式处理器（放在末尾避免循环导入）  / register all format handlers (at the end to avoid circular imports)  / register all format handlers (at the end to avoid circular imports)
from . import formats  # noqa: E402,F401

