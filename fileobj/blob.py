"""字节 <-> JSON 的小工具。 / Small bytes <-> JSON utilities. / Small bytes <-> JSON utilities."""
from __future__ import annotations

import base64
import hashlib
import os


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: str, chunk: int = 1024 * 1024) -> str:
    """流式算文件 SHA-256：一次只吃 ``chunk`` 字节，不把整个文件读进内存。  / Stream a file's SHA-256: consumes ``chunk`` bytes at a time, never loading the whole file.  / Stream a file's SHA-256: consumes ``chunk`` bytes at a time, never loading the whole file.

    低内存模式专用。签名与 :func:`sha256` 一致（都是 hex 字符串）。  / Dedicated to low-memory mode. Same signature as :func:`sha256` (both return a hex string).  / Dedicated to low-memory mode. Same signature as :func:`sha256` (both return a hex string).
    """
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            block = fh.read(chunk)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def equal_files(a: str, b: str, chunk: int = 1024 * 1024) -> bool:
    """流式逐块比两个文件。先比 size，再比 hash，最后逐块比，避免整块载入。 / Stream-compares two files chunk by chunk: size first, then hash, then chunks — avoids loading whole blocks. / Stream-compares two files chunk by chunk: size first, then hash, then chunks — avoids loading whole blocks."""
    if os.path.getsize(a) != os.path.getsize(b):
        return False
    if sha256_file(a, chunk) != sha256_file(b, chunk):
        return False
    with open(a, "rb") as fa, open(b, "rb") as fb:
        while True:
            x, y = fa.read(chunk), fb.read(chunk)
            if x != y:
                return False
            if not x:
                return True


def b64e(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def b64d(text: str) -> bytes:
    return base64.b64decode(text)


def blob(data: bytes) -> dict:
    """二进制内容的 JSON 形态。 / The JSON form of binary content. / The JSON form of binary content."""
    return {"encoding": "base64", "data": b64e(data), "size": len(data)}


def unblob(item: dict) -> bytes:
    if item is None:
        return b""
    enc = item.get("encoding", "base64")
    if enc != "base64":
        raise ValueError("不支持的编码: %r" % enc)
    data = item["data"]
    if isinstance(data, dict):
        try:
            from jsontool import external as _ext
            if _ext.is_external(data):
                return _ext.load_external_bytes(data)
            from jsontool.sidefile import load_media
            if "$media" in data:
                return load_media(data).data
        except ImportError as exc:
            raise ValueError("外接文件引用需要 jsontool：pip install -e 后重试") from exc
        raise ValueError("blob.data 应为 base64 字符串或外接文件引用，得到 %r" % type(data))
    return b64d(data)


def is_blob(item) -> bool:
    return isinstance(item, dict) and item.get("encoding") == "base64" and "data" in item
