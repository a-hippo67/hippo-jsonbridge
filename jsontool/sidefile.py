"""副文件（sidecar）媒体协议 —— JSON 用五种方式表达媒体。  / Sidecar media protocol — JSON expresses media in five ways.

JSON 节点可以是：  / A JSON node can be:

    {"$media": "img1.png",  "kind": "binary"}# 同目录副文件（原始字节，相对 JSON） / sidecar in same dir (raw bytes, relative to JSON)
    {"$media": "notes.txt", "kind": "text"}# 副文件（UTF-8 文本） / sidecar (UTF-8 text)
    {"$media": "D:/pic/a.png", "kind": "local"}# 本地路径（转换时复制嵌入） / local path (copied in at conversion)
    {"$media": "https://host/a.png", "kind": "url"}# 网络路径（转换时下载） / URL (downloaded at conversion)
    {"$media": "iVBORw0...", "kind": "base64"}# 内联 base64 / inline base64

字符串简写（kind 自动推断）：  / String shorthand (kind inferred):

    "data:image/png;base64,...."    -> base64
    "https://..." / "http://..."    -> url
    "C:/a.png" / "/a.png" / "a.png" -> local / binary（按是否存在 base_dir 下文件）  / "C:/a.png" / "/a.png" / "a.png" → local / binary (by file existence under base_dir)
    "iVBORw0..."（长纯 base64）     -> base64  / "iVBORw0..." (long pure base64) → base64

可选字段：``mime``（如 image/png）、``name``（产物内部件名提示）。  / Optional fields: ``mime`` (e.g. image/png), ``name`` (part-name hint in the product).

反向导出：``export_sidecars(obj, base_dir)`` 把 JSON 里内联的长 base64 /  / Reverse export: ``export_sidecars(obj, base_dir)`` digs long inline base64 / data URIs into
data URI 挖成 ``<base>.media/blob-N.<ext>`` 副文件并替换成 ``$media`` 引用，  / ``<base>.media/blob-N.<ext>`` sidecars, replacing them with ``$media`` refs —
实现“JSON 主体瘦身、媒体走硬盘”。  / "slim JSON body, media on disk".

转换入口（docgen / html 工具）在遇到媒体节点时统一调 ``load_media``。  / Conversion entries (docgen / html tools) all call ``load_media`` on media nodes.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import os
import re
import tempfile
import urllib.request
from dataclasses import dataclass, field
from typing import Any, List, Optional, Tuple

from . import external as _external

# 供 ooxml_bridge 等下游判断新协议节点（老 $media 仍只读兼容）  / lets ooxml_bridge and other downstreams detect new-protocol nodes (legacy $media still read-only)
is_external = _external.is_external

__all__ = [
    "KINDS", "MediaRef", "Media", "SidefileError",
    "is_media", "is_external", "parse", "load_media", "looks_like_base64",
    "export_sidecars", "set_base_dir", "set_allow_net", "base_dir_context",
]

#: 五种表达方式  / the five expression forms
KINDS = ("binary", "text", "local", "url", "base64")

#: URL 下载上限（100 MB），防意外大文件  / URL download cap (100 MB), guards against accidental huge files
_URL_MAX_BYTES = 100 * 1024 * 1024
_URL_TIMEOUT = 30

_MEDIA_KEY = "$media"

#: 纯 base64 判定（≥100 字符、无空白、合法字符集）  / pure base64 test (>=100 chars, no whitespace, valid charset)
_B64_RE = re.compile(r"[A-Za-z0-9+/]{100,}={0,2}")
_DATA_URI_RE = re.compile(r"^data:([\w.+-]+/[\w.+-]+)?;base64,", re.I)


class SidefileError(ValueError):
    """副文件引用无法解析。 / Sidecar reference cannot be resolved."""


@dataclass
class MediaRef:
    """解析后的引用描述。 / Parsed reference descriptor."""
    kind: str                 # binary / text / local / url / base64
    source: str               # 路径 / URL / base64 本体
    mime: Optional[str] = None
    name: Optional[str] = None

    @property
    def ext(self) -> str:
        """从 mime 或 source 推断扩展名（不含点）。 / Guess extension from mime or source (no dot)."""
        if self.mime and "/" in self.mime:
            sub = self.mime.split("/", 1)[1].split(";")[0].lower()
            if sub == "jpeg":
                return "jpg"
            if sub and len(sub) <= 5:
                return sub
        guess = os.path.basename(str(self.source).split("?")[0])
        return os.path.splitext(guess)[1].lstrip(".").lower() or "bin"


@dataclass
class Media:
    """加载结果。 / Load result."""
    data: bytes
    kind: str
    source: str
    mime: Optional[str] = None
    ext: str = "bin"
    cached_path: Optional[str] = field(default=None, repr=False)


# ---------------------------------------------------------------- 解析  / parsing

def is_media(node: Any) -> bool:
    """节点是否是媒体表达（新外接节点 / 老 $media / 简写字符串）。  / Is this node a media expression (new external node / legacy $media / shorthand string).

    老 ``$media`` 只读兼容；新节点优先，由 ``parse`` 委托 external 解析。  / Legacy ``$media`` is read-compatible; new nodes win, parse delegates to external.
    """
    if isinstance(node, dict):
        from . import external
        return _MEDIA_KEY in node or external.is_external(node)
    if isinstance(node, str):
        return _classify_str(node) is not None
    return False


def _classify_str(s: str) -> Optional[str]:
    if _DATA_URI_RE.match(s):
        return "base64"
    if s.startswith(("http://", "https://")):
        return "url"
    if s.startswith("file://"):
        return "local"
    if looks_like_base64(s):
        return "base64"
    return None


def looks_like_base64(s: str) -> bool:
    """长度 ≥100 的连续纯 base64（整段校验，可含换行）。 / Continuous pure base64 of length >=100 (whole-run validated, newlines allowed)."""
    if len(s) < 100 or "\n" in s.rstrip():
        compact = s.replace("\n", "").replace("\r", "")
        if len(compact) < 100:
            return False
        s = compact
    if not _B64_RE.fullmatch(s):
        return False
    try:
        base64.b64decode(s[:256], validate=True)
        return True
    except (binascii.Error, ValueError):
        return False


def parse(node: Any, base_dir: Optional[str] = None) -> MediaRef:
    """把媒体节点归一化成 ``MediaRef``。 / Normalize a media node into a ``MediaRef``."""
    base_dir = base_dir or _current_base_dir()
    if isinstance(node, dict):
        src = node.get(_MEDIA_KEY)
        if not isinstance(src, str) or not src:
            raise SidefileError("$media 必须是非空字符串")
        kind = str(node.get("kind") or "").lower()
        if kind == "path":            # 常见笔误兼容 / tolerate a common typo
            kind = "local"
        if kind not in KINDS:
            inferred = _classify_str(src)
            # 相对路径 + 有 base_dir：优先视为 binary 副文件  / relative path + base_dir present: prefer binary sidecar
            if inferred is None:
                kind = "binary" if base_dir else "local"
            elif inferred == "local" and base_dir:
                kind = "binary" if os.path.isfile(os.path.join(base_dir, src)) else "local"
            else:
                kind = inferred
        return MediaRef(kind=kind, source=src,
                        mime=node.get("mime"), name=node.get("name"))
    if isinstance(node, str):
        inferred = _classify_str(node)
        if inferred is None:
            kind = "binary" if base_dir else "local"
        elif inferred == "local" and base_dir and os.path.isfile(os.path.join(base_dir, node)):
            kind = "binary"
        else:
            kind = inferred
        ref = MediaRef(kind=kind, source=node)
        if kind == "base64" and _DATA_URI_RE.match(node):
            ref.mime = node[5:].split(";", 1)[0] or None
        return ref
    raise SidefileError("不支持的媒体节点类型: %r" % type(node))


# ---------------------------------------------------------------- 加载  / loading

def load_media(node: Any, base_dir: Optional[str] = None, *,
               allow_net: Optional[bool] = None, timeout: int = _URL_TIMEOUT,
               cache_dir: Optional[str] = None) -> Media:
    """把媒体节点解析成字节。  / Resolve a media node into bytes.

    ``allow_net=None`` 时读全局开关（``set_allow_net``），显式传参可临时覆盖。  / ``allow_net=None`` reads the global switch (``set_allow_net``); explicit args override temporarily.
    新协议节点（path/type/data）走 ``jsontool.external``。  / New-protocol nodes (path/type/data) go through ``jsontool.external``.
    """
    from . import external
    if external.is_external(node):
        ef = external.resolve(node, base_dir=base_dir or _current_base_dir(),
                              allow_net=_net_allowed(allow_net), timeout=timeout)
        return Media(data=ef.data, kind=ef.type, source=ef.source,
                     mime=ef.mime, ext=os.path.splitext(ef.path)[1].lstrip(".") or "bin")
    ref = parse(node, base_dir)
    base_dir = base_dir or _current_base_dir()
    if ref.kind == "url":
        if not _net_allowed(allow_net):
            raise SidefileError("网络媒体已禁用（allow_net=False）: %s" % ref.source)
        return _download(ref, timeout, cache_dir)
    if ref.kind == "base64":
        raw = ref.source.split(",", 1)[1] if _DATA_URI_RE.match(ref.source) else ref.source
        try:
            data = base64.b64decode(re.sub(r"\s+", "", raw), validate=True)
        except (binascii.Error, ValueError) as exc:
            raise SidefileError("base64 解码失败: %s" % exc) from exc
        return _pack(data, ref)
    # binary / text / local 都落在本机文件  / binary / text / local all resolve to local files
    path = ref.source
    if ref.kind in ("binary", "text") and base_dir and not os.path.isabs(path):
        path = os.path.join(base_dir, path)
    if ref.kind == "text":
        with open(path, "r", encoding="utf-8", errors="strict") as fh:
            data = fh.read().encode("utf-8")
        if not ref.mime:
            ref.mime = "text/plain"
        return _pack(data, ref)
    if not os.path.isfile(path):
        raise SidefileError("副文件不存在: %s" % path)
    with open(path, "rb") as fh:
        data = fh.read()
    return _pack(data, ref)


def _download(ref: MediaRef, timeout: int, cache_dir: Optional[str]) -> Media:
    cache_dir = cache_dir or os.path.join(tempfile.gettempdir(), "jsontool-media")
    key = hashlib.sha1(ref.source.encode("utf-8")).hexdigest()[:16]
    cached = os.path.join(cache_dir, key + "." + ref.ext)
    if os.path.isfile(cached) and os.path.getsize(cached) > 0:
        with open(cached, "rb") as fh:
            data = fh.read()
        return _pack(data, ref, cached_path=cached)
    req = urllib.request.Request(ref.source, headers={"User-Agent": "jsontool-sidefile/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            ctype = (resp.headers.get("Content-Type") or "").split(";")[0].strip() or None
            data = resp.read(_URL_MAX_BYTES + 1)
    except Exception as exc:
        raise SidefileError("下载失败 %s: %s" % (ref.source, exc)) from exc
    if len(data) > _URL_MAX_BYTES:
        raise SidefileError("网络媒体超过 %d MB 上限" % (_URL_MAX_BYTES // 1024 // 1024))
    if ctype and not ref.mime:
        ref.mime = ctype
    os.makedirs(cache_dir, exist_ok=True)
    with open(cached, "wb") as fh:
        fh.write(data)
    return _pack(data, ref, cached_path=cached)


def _pack(data: bytes, ref: MediaRef, cached_path: Optional[str] = None) -> Media:
    return Media(data=data, kind=ref.kind, source=ref.source,
                 mime=ref.mime, ext=ref.ext, cached_path=cached_path)


# ---------------------------------------------------------------- 导出  / export

def export_sidecars(obj: Any, base_dir: str, *,
                    min_len: int = 512, subdir: Optional[str] = None
                    ) -> Tuple[Any, List[str]]:
    """遍历 JSON，把内联长 base64 / data URI 换成外接文件节点（新协议）。  / Walk the JSON, replacing long inline base64 / data URIs with external file nodes (new protocol).

    产出 ``{"path": "files/blob-N.ext", "type": "file", "data": "media/blob-N.ext"}``：  / Produces {"path": "files/blob-N.ext", "type": "file", "data": "media/blob-N.ext"}:
    path 是包内路径，data 是相对 JSON 的副文件路径。老 ``$media`` 只读兼容。  / path is the in-package path, data the sidecar path relative to the JSON. Legacy ``$media`` read-only.
    返回 ``(新对象, [写出的副文件绝对路径...])``。``base_dir`` 是副文件  / Returns (new object, [absolute sidecar paths written...]). ``base_dir`` is the sidecar
    根目录（一般是输出 JSON 所在目录）；副文件落在 ``<subdir 或  / root (usually the output JSON's folder); sidecars land under ``<subdir or
    <json主名>.media/>`` 下。  / <json-main-name>.media/>``.
    """
    media_root = os.path.join(base_dir, subdir) if subdir else os.path.join(base_dir, "media")
    os.makedirs(media_root, exist_ok=True)
    written: List[str] = []
    counter = {"n": 0}

    def new_file(raw: bytes, mime: Optional[str], ext: str) -> str:
        counter["n"] += 1
        fname = "blob-%d.%s" % (counter["n"], ext)
        path = os.path.join(media_root, fname)
        with open(path, "wb") as fh:
            fh.write(raw)
        written.append(path)
        # 引用必须是相对 base_dir 的路径（副文件在 media/ 子目录里）  / the ref must be a path relative to base_dir (sidecars live in the media/ subfolder)
        return os.path.relpath(path, base_dir).replace(os.sep, "/")

    def node_for(rel: str) -> dict:
        return {"path": "files/" + os.path.basename(rel).replace("\\", "/"),
                "type": "file", "data": rel}

    def walk(node: Any) -> Any:
        if isinstance(node, dict):
            return {k: walk(v) for k, v in node.items()}
        if isinstance(node, list):
            return [walk(v) for v in node]
        if isinstance(node, str) and len(node) >= min_len:
            if _DATA_URI_RE.match(node):
                head, b64 = node.split(",", 1)
                mime = head[5:].split(";")[0] or None
                raw = base64.b64decode(re.sub(r"\s+", "", b64))
                return node_for(new_file(raw, mime, _ext_of(mime)))
            if looks_like_base64(node):
                raw = base64.b64decode(re.sub(r"\s+", "", node))
                return node_for(new_file(raw, None, "bin"))
        return node

    out = walk(obj)
    return out, written


def _ext_of(mime: Optional[str]) -> str:
    if not mime or "/" not in mime:
        return "bin"
    ext = mime.split("/", 1)[1].split(";")[0].lower()
    return {"jpeg": "jpg", "svg+xml": "svg"}.get(ext, ext)


# ---------------------------------------------------------------- base_dir 上下文  / base_dir context

_BASE_DIR: Optional[str] = None
_ALLOW_NET: bool = True


def set_base_dir(path: Optional[str]) -> None:
    """设置当前转换的基准目录（JSON 所在目录），供相对副文件解析。 / Set the base directory (JSON's folder) for resolving relative sidecars."""
    global _BASE_DIR
    _BASE_DIR = path


def set_allow_net(flag: bool) -> None:
    """全局开关：转换时是否允许下载 url 类媒体（默认允许）。 / Global switch: whether url-type media may download during conversion (default allowed)."""
    global _ALLOW_NET
    _ALLOW_NET = bool(flag)


def _net_allowed(explicit: Optional[bool]) -> bool:
    return _ALLOW_NET if explicit is None else explicit


def _current_base_dir() -> Optional[str]:
    return _BASE_DIR


class base_dir_context:
    """临时切换基准目录的上下文管理器。 / Context manager temporarily switching the base directory."""

    def __init__(self, path: Optional[str]):
        self._new = path
        self._old = None

    def __enter__(self):
        global _BASE_DIR
        self._old = _BASE_DIR
        _BASE_DIR = self._new
        return self

    def __exit__(self, *exc):
        global _BASE_DIR
        _BASE_DIR = self._old
        return False
