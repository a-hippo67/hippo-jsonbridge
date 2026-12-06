"""低内存转换的落盘工具。  / Disk-spill utilities for low-memory conversion.

思路（用户口诀：“写 json 再读 json”、“写 xml 再压缩”）：  / Idea (the user's mantra: "write json then read json", "write xml then compress"):

- ``spill(obj, path, gzip=True)``  把中间 JSON 流式写盘（可 gzip 压缩），  / ``spill(obj, path, gzip=True)`` streams the intermediate JSON to disk (gzip optional);
  调用方随后 ``del obj`` + ``gc.collect()`` 释放内存；  / the caller then ``del obj`` + ``gc.collect()`` to free memory;
- ``unspill(path)``                按需读回；  / ``unspill(path)`` reads it back on demand;
- ``MemoryWatch``                  tracemalloc 峰值统计（开启有开销，只在  / ``MemoryWatch`` tracemalloc peak stats (overhead-prone, enabled only
  低内存模式下启用），让“省了多少”有数字可查。  / in low-memory mode) so "how much was saved" has a number.

略慢（多一次磁盘 IO + 压缩），换更低的峰值内存 —— 可在 CLI/GUI 用  / Slightly slower (extra disk IO + compression) for a lower peak — opt in via
``--low-mem`` / 复选框选择。  / ``--low-mem`` / checkbox in CLI/GUI.
"""
from __future__ import annotations

import gc
import gzip
import json
import os
import tempfile
import tracemalloc
from typing import Any, Optional

__all__ = [
    "spill", "unspill", "MemoryWatch", "spilled_temp", "low_mem_roundtrip",
    "set_low_mem", "low_mem_enabled", "low_mem_context",
    "low_mem_to_json", "low_mem_convert", "stream_copy",
]

#: 全局低内存开关的环境变量。CLI/GUI 共用，设一次全程生效。  / env var for the global low-memory switch. Shared by CLI/GUI; set once, effective everywhere.
_FLAG_ENV = "JSONTOOL_LOW_MEM"


def set_low_mem(on: bool) -> None:
    """打开/关闭全局低内存模式（进程内通过环境变量传递，CLI/GUI 通用）。 / Turn the global low-memory mode on/off (passed via env var; CLI/GUI shared)."""
    os.environ[_FLAG_ENV] = "1" if on else "0"


def low_mem_enabled() -> bool:
    return os.environ.get(_FLAG_ENV, "0") not in ("", "0", "false", "False")


def low_mem_context(on: bool = True):
    """临时切低内存模式，退出恢复原值。 / Temporarily switch low-memory mode; restored on exit."""
    from contextlib import contextmanager

    @contextmanager
    def _ctx():
        old = os.environ.get(_FLAG_ENV)
        set_low_mem(on)
        try:
            yield
        finally:
            if old is None:
                os.environ.pop(_FLAG_ENV, None)
            else:
                os.environ[_FLAG_ENV] = old

    return _ctx()


def stream_copy(src: str, dst: str, chunk: int = 1024 * 1024) -> int:
    """定长缓冲拷贝（不读整块）。返回拷贝字节数。 / Fixed-size buffered copy (never reads whole blocks). Returns bytes copied."""
    parent = os.path.dirname(os.path.abspath(dst))
    if parent:
        os.makedirs(parent, exist_ok=True)
    n = 0
    with open(src, "rb") as fi, open(dst, "wb") as fo:
        while True:
            block = fi.read(chunk)
            if not block:
                break
            fo.write(block)
            n += len(block)
    return n


def _read_json(path: str):
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8") as fh:
        return json.load(fh)


def spill(obj: Any, path: Optional[str] = None, *, gzip_on: bool = True,
          indent: Optional[int] = None) -> str:
    """把对象流式写盘（不整块转字符串），返回落盘路径。  / Stream an object to disk (never the whole string in memory); returns the path.

    ``path=None`` 时写临时文件；``gzip_on=True`` 自动加 ``.json.gz`` 后缀。  / ``path=None`` writes a temp file; ``gzip_on=True`` appends ``.json.gz``.
    """
    if path is None:
        fd, path = tempfile.mkstemp(prefix="jsontool-spill-", suffix=".json")
        os.close(fd)
    if gzip_on and not path.endswith(".gz"):
        path += ".json.gz"
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "wt", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=indent)
    return path


def unspill(path: str) -> Any:
    """读回落盘的 JSON。gzip 由扩展名自动识别。 / Read spilled JSON back. gzip detected by extension."""
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8") as fh:
        return json.load(fh)


def spilled_temp(suffix: str = ".json.gz") -> str:
    """给调用方一个受管临时路径（不自动创建文件）。 / A managed temp path for callers (file not auto-created)."""
    fd, path = tempfile.mkstemp(prefix="jsontool-spill-", suffix=suffix)
    os.close(fd)
    return path


class MemoryWatch:
    """tracemalloc 峰值统计。``report()`` 产出 {"peak_mb": ...}。  / tracemalloc peak stats. ``report()`` yields {"peak_mb": ...}.

    注意：tracemalloc 只统计 Python 层分配，且自身有开销（约 2 倍慢），  / Note: tracemalloc counts Python allocations only and costs ~2x slowdown itself,
    所以只在低内存模式下开启。  / so it is enabled only in low-memory mode.
    """

    def __init__(self) -> None:
        self._peak = 0

    def __enter__(self) -> "MemoryWatch":
        gc.collect()
        tracemalloc.start()
        return self

    def __exit__(self, *exc) -> None:
        _, peak = tracemalloc.get_traced_memory()
        self._peak = peak
        tracemalloc.stop()
        gc.collect()

    @property
    def peak_mb(self) -> float:
        return round(self._peak / 1024 / 1024, 2)

    def report(self) -> dict:
        return {"peak_mb": self.peak_mb}


def low_mem_to_json(src: str, dst: str, *, depth: int = 3, flat: bool = False,
                    gzip_on: bool = None, indent: Optional[int] = 2) -> dict:
    """文件 -> JSON，低内存版：边解析边写盘，阶段边界显式 ``gc``。  / File → JSON, low-memory: parse and write to disk in one pass, explicit ``gc`` at stage boundaries.

    ``gzip_on=None`` 时按 ``dst`` 后缀（``.gz``）自动判定。  / ``gzip_on=None`` decides by the ``dst`` suffix (``.gz``).
    比直接 ``json.dumps`` 多一次磁盘 IO，但不在内存里攒整块字符串。  / One extra disk IO vs plain ``json.dumps``, but no giant string in memory.
    """
    from jsontool import open_flow
    if gzip_on is None:
        gzip_on = dst.endswith(".gz")
    with MemoryWatch() as watch:
        flow = open_flow(src, depth=depth, flat=flat)
        obj = flow.json()
        opener = gzip.open if gzip_on else open
        with opener(dst, "wt", encoding="utf-8", newline="\n") as fh:
            json.dump(obj, fh, ensure_ascii=False, indent=indent)
            fh.write("\n")
        del obj
        del flow
        gc.collect()
    return {"output": dst, "size": os.path.getsize(dst),
            "source": src, **watch.report()}


def low_mem_convert(src_json: str, dst: str, *, group: str = None,
                    no_net: bool = False) -> dict:
    """JSON -> 文件，低内存版。  / JSON → file, low-memory.

    顺序：读 JSON → spill 压缩落盘 → **释放对象** → unspill 读回 → build →  / Order: read JSON → spill (write+compress) → **free object** → unspill → build →
    释放。两段之间不保留解析缓冲的冗余引用；峰值内存有数字可查。  / free. No lingering parse buffers between stages; the peak is measurable.
    """
    from jsontool import sidefile, _find
    obj = _read_json(src_json)
    if group:
        import jsontool
        ns = getattr(jsontool, group)
    else:
        ext = os.path.splitext(dst)[1].lstrip(".").lower()
        try:
            ns = _find(ext)
        except Exception as exc:
            raise ValueError("不认识扩展名 .%s —— 先跑 `jsontool groups`" % ext) from exc
    sidefile.set_base_dir(os.path.dirname(os.path.abspath(src_json)))
    sidefile.set_allow_net(not no_net)
    with MemoryWatch() as watch:
        stage = spill(obj, gzip_on=True)
        del obj
        gc.collect()
        obj = unspill(stage)
        os.remove(stage)
        flow = ns.tran(obj, dst)
        rep = flow.done()
        del obj
        del flow
        gc.collect()
    return {**rep, "source": src_json, **watch.report()}


def low_mem_roundtrip(path: str, out: Optional[str] = None, depth: int = 3,
                      gzip_on: bool = True) -> dict:
    """分阶段落盘的往返自证（``--low-mem`` 的核心实现）。  / Staged disk-spill roundtrip self-check (the core of ``--low-mem``).

    阶段边界显式释放：load → spill(写 json+压缩) → 释放 → unspill(再读 json)  / Explicit frees at stage boundaries: load → spill(write json+compress) → free → unspill(read again)
    → build → 释放 → **流式**字节比对（不整块读文件）。比常驻版略慢，  / → build → free → **streaming** byte comparison (never whole-file reads). Slightly slower
    但对象树与产物不再同时全量常驻。  / than the resident version, but object tree and product never co-reside fully.
    """
    from fileobj.blob import sha256_file, equal_files
    from fileobj.core import build as _build, load as _load

    if out is None:
        out = os.path.join(tempfile.gettempdir(),
                           "fileobj-roundtrip-" + os.path.basename(path))
    if os.path.abspath(out) == os.path.abspath(path):
        out = out + ".new"
    with MemoryWatch() as watch:
        obj = _load(path, depth=depth)
        claimed = obj.get("lossless")
        fmt = obj.get("format")
        kind = obj.get("kind")
        stage = spill(obj, gzip_on=gzip_on)       # 写 json（可压缩） / write json (gzip optional)
        del obj
        gc.collect()
        obj = unspill(stage)                       # 再读 json / then read json back
        _build(obj, out)
        del obj
        gc.collect()
        os.remove(stage)
        same = equal_files(path, out)
    if same:
        verdict = "byte-identical"
    elif claimed == "content":
        verdict = "content-level"
    else:
        verdict = "rebuilt"
    return {
        "source": path,
        "rebuilt": out,
        "source_sha256": sha256_file(path),
        "rebuilt_sha256": sha256_file(out),
        "byte_identical": same,
        "claimed_lossless": claimed,
        "verdict": verdict,
        "format": fmt,
        "kind": kind,
        **watch.report(),
    }
