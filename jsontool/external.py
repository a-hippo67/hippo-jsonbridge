"""外接文件协议 v2：JSON 节点描述「包内路径 + 类型 + 数据」。  / External file protocol v2: JSON nodes describe "in-package path + type + data".

节点形态（``path`` 是产物包内路径，``data`` 是载荷）：  / Node shape (``path`` is the in-package path, ``data`` the payload):

    {"path": "files/a.bin", "type": "dex",  "data": "01100010..."}# 位串 -> 字节 / bit string -> bytes
    {"path": "files/a.txt", "type": "txt",  "data": "this is example"}# UTF-8 文本 / UTF-8 text
    {"path": "files/a.txt", "type": "file", "data": "D:/a.txt"}# 本地文件 / local file
    {"path": "files/a.jpg", "type": "web",  "data": "https://..."}# 网络下载 / downloaded from URL

转换写法（外接端口）：  / Conversion form (external ports):

    {"path": "files/a.docx", "type": "txt", "add": "json-docx",
     "data": "{\\"kind\\":\\"word\\",...}"}# data 是 JSON 字符串 / data is a JSON string
    {"path": "files/a.docx", "type": "json-docx",
     "data": {"kind": "word", ...}}# data 是对象（仅 json-* 端口） / data is an object (json-* ports only)

``add`` 是通用二次端口：先把 type 的载荷取成字节，再做转换。  / ``add`` is a universal second-stage port: fetch type payload to bytes first, then convert.
不限于 JSON，例如 ``{"path":"files/a.png","type":"web","add":"jpg-png",  / Not JSON-only, e.g. {"path":"files/a.png","type":"web","add":"jpg-png",
"data":"https://...jpg"}`` 是「下载 jpg -> 转 png」；``path`` 是**产物**  / "data":"https://...jpg"} means "download jpg → convert to png"; ``path`` is the
包内路径，写目标扩展名（png），工具不自动改名。  / OUTPUT in-package path — write the target extension (png); no auto-renaming.
``json-<ext>`` 端口：docx/xlsx/pptx 走 ooxml-bridge 语义包，其余  / ``json-<ext>`` port: docx/xlsx/pptx via ooxml-bridge semantic packages, all other
扩展名走 jsontool 命名空间 ``tran``（按 kind 反建原格式）。  / extensions via jsontool namespace ``tran`` (rebuild by kind).
``<src>-<dst>`` 端口：先用 Pillow（栅格图）转换，其余走 fileobj 通用转换。  / ``<src>-<dst>`` port: Pillow for raster images, fileobj generic conversion otherwise.

与旧 ``$media`` 协议：老节点仍**读取兼容**，不再作为新的产出形式。  / vs the old ``$media`` protocol: legacy nodes stay read-compatible, no longer produced.
"""
from __future__ import annotations

import base64
import json
import os
import re
import tempfile
import urllib.request
from dataclasses import dataclass, field
from typing import Any, List, Optional, Tuple

__all__ = [
    "ExternalError", "ExternalRef", "ExternalFile", "is_external",
    "parse", "resolve", "resolve_all", "export_external", "load_external_bytes",
]

_URL_MAX_BYTES = 100 * 1024 * 1024
_URL_TIMEOUT = 30


class ExternalError(ValueError):
    """外接文件节点无法解析。 / External file node cannot be resolved."""


@dataclass
class ExternalRef:
    path: str
    type: str
    data: Any
    add: Optional[str] = None
    mime: Optional[str] = None


@dataclass
class ExternalFile:
    path: str
    data: bytes
    type: str
    source: str = ""
    mime: Optional[str] = None


def is_external(node: Any) -> bool:
    """是不是新协议节点：dict 且同时有 path / type / data 三键。 / Is this a new-protocol node: dict with path / type / data all present."""
    return (isinstance(node, dict)
            and isinstance(node.get("path"), str)
            and isinstance(node.get("type"), str)
            and "data" in node)


def parse(node: Any) -> ExternalRef:
    if not is_external(node):
        raise ExternalError("不是外接文件节点：%r" % (type(node),))
    typ = node["type"].strip().lower()
    add = node.get("add")
    if add is not None:
        add = str(add).strip().lower()
    return ExternalRef(path=str(node["path"]), type=typ, data=node["data"],
                       add=add, mime=node.get("mime"))


def _safe_rel(path: str) -> str:
    """把 Windows 路径规范化成包内相对路径（挡住 ../ 与盘符逃逸）。 / Normalize a Windows path into an in-package relative path (blocks ../ and drive escapes)."""
    p = str(path).replace("\\", "/").strip()
    p = re.sub(r"^[A-Za-z]:", "", p).lstrip("/")
    parts = [s for s in p.split("/") if s not in ("", ".", "..")]
    return "/".join(parts) or "file.bin"


def _bits_to_bytes(text: str) -> bytes:
    s = re.sub(r"\s+", "", text)
    if not s or set(s) - {"0", "1"}:
        raise ExternalError("type=dex 的 data 必须是 0/1 位串")
    s += "0" * ((8 - len(s) % 8) % 8)  # 尾部不足 8 位补 0 / pad tail with 0 bits to a multiple of 8
    return bytes(int(s[i:i + 8], 2) for i in range(0, len(s), 8))


def _convert_json(port: str, payload: Any) -> bytes:
    """json-<ext> 端口：JSON 对象或字符串 -> 目标格式字节。 / json-<ext> port: JSON object or string → target format bytes."""
    if not port.startswith("json-"):
        raise ExternalError("未知转换端口 %r（应为 json-<ext>）" % port)
    ext = port[5:].lower().lstrip(".")
    if not ext:
        raise ExternalError("转换端口缺少扩展名：%s" % port)
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except (ValueError, TypeError) as exc:
            raise ExternalError("转换端口 %s 的 data 不是合法 JSON 字符串：%s"
                                % (port, exc)) from exc
    if not isinstance(payload, dict):
        raise ExternalError("转换端口 %s 的 data 必须是 JSON 对象" % port)
    fd, tmp = tempfile.mkstemp(suffix="." + ext, prefix="jsontool-port-")
    os.close(fd)
    try:
        if ext in ("docx", "xlsx", "pptx"):
            from ooxml_bridge.jsonio import package_from_any_json
            pkg = package_from_any_json(payload)
            pkg.save(tmp)
        else:
            import jsontool
            jsontool._find(ext).tran(payload, tmp)
        with open(tmp, "rb") as fh:
            return fh.read()
    finally:
        if os.path.isfile(tmp):
            os.remove(tmp)


def _convert_bytes(port: str, raw: bytes) -> bytes:
    """<src>-<dst> 端口：字节 -> 字节（图像走 Pillow，其余走 fileobj）。 / <src>-<dst> port: bytes → bytes (images via Pillow, rest via fileobj)."""
    if "-" not in port:
        raise ExternalError("转换端口 %r 应为 <src>-<dst> 或 json-<ext>" % port)
    src, dst = port.split("-", 1)
    src, dst = src.lower().lstrip("."), dst.lower().lstrip(".")
    if not src or not dst:
        raise ExternalError("转换端口缺少源/目标扩展名：%s" % port)
    images = {"png", "jpg", "jpeg", "gif", "bmp", "webp", "tiff", "tif", "ico"}
    if src in images and dst in images:
        try:
            from io import BytesIO
            from PIL import Image
            with Image.open(BytesIO(raw)) as im:
                buf = BytesIO()
                fmt = {"jpg": "JPEG", "tif": "TIFF"}.get(dst, dst.upper())
                if fmt == "JPEG" and im.mode in ("RGBA", "P", "LA"):
                    im = im.convert("RGB")
                im.save(buf, fmt)
                return buf.getvalue()
        except ImportError:
            pass
        except Exception as exc:
            raise ExternalError("图像转换 %s 失败：%s" % (port, exc)) from exc
    # 通用路径：按源扩展名落临时文件 -> fileobj.load/build  / generic path: temp file by source extension → fileobj.load/build
    from fileobj import load as _load, build as _build
    fd, src_path = tempfile.mkstemp(suffix="." + src, prefix="jsontool-port-")
    dst_path = src_path + "." + dst
    os.close(fd)
    try:
        with open(src_path, "wb") as fh:
            fh.write(raw)
        _build(_load(src_path), dst_path)
        with open(dst_path, "rb") as fh:
            return fh.read()
    finally:
        for p in (src_path, dst_path):
            if os.path.isfile(p):
                os.remove(p)


def _download(url: str, timeout: int = _URL_TIMEOUT) -> Tuple[bytes, Optional[str]]:
    if not url.startswith(("http://", "https://")):
        raise ExternalError("type=web 的 data 必须是 http(s) URL：%s" % url)
    req = urllib.request.Request(url, headers={"User-Agent": "jsontool-external/2.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            mime = (resp.headers.get("Content-Type") or "").split(";")[0].strip() or None
            data = resp.read(_URL_MAX_BYTES + 1)
    except Exception as exc:
        raise ExternalError("下载失败 %s: %s" % (url, exc)) from exc
    if len(data) > _URL_MAX_BYTES:
        raise ExternalError("网络文件超过 %d MB 上限" % (_URL_MAX_BYTES // 1024 // 1024))
    return data, mime


def resolve(node: Any, *, base_dir: Optional[str] = None,
            allow_net: bool = True, timeout: int = _URL_TIMEOUT) -> ExternalFile:
    """外接节点 -> 实际字节。先按 type 取载荷，再过 add 端口（若有）。 / External node → actual bytes: fetch payload by type, then pass through add port (if any)."""
    ref = parse(node)
    path = _safe_rel(ref.path)
    typ = ref.type

    # 后一种写法：type 本身就是 json-* 端口，data 必须是对象（或 JSON 字符串）  / the latter form: type itself is a json-* port, data must be an object (or JSON string)
    if typ.startswith("json-"):
        if ref.add:
            raise ExternalError("type=%s 已是 JSON 端口，不能再加 add=%s" % (typ, ref.add))
        return ExternalFile(path=path, data=_convert_json(typ, ref.data),
                            type=typ, source=typ)

    # 基础载荷  / base payload
    if typ == "dex":
        if not isinstance(ref.data, str):
            raise ExternalError("type=dex 的 data 必须是位串字符串")
        ef = ExternalFile(path=path, data=_bits_to_bytes(ref.data), type=typ,
                          source="inline-bits")
    elif typ in ("txt", "text"):
        text = ref.data if isinstance(ref.data, str) else str(ref.data)
        ef = ExternalFile(path=path, data=text.encode("utf-8"), type=typ,
                          source="inline-text", mime=ref.mime or "text/plain")
    elif typ == "file":
        src = str(ref.data)
        if base_dir and not os.path.isabs(src):
            src = os.path.join(base_dir, src)
        if not os.path.isfile(src):
            raise ExternalError("本地文件不存在：%s" % src)
        with open(src, "rb") as fh:
            ef = ExternalFile(path=path, data=fh.read(), type=typ, source=src)
    elif typ == "web":
        if not allow_net:
            raise ExternalError("网络文件已禁用：%s" % ref.data)
        data, mime = _download(str(ref.data), timeout)
        ef = ExternalFile(path=path, data=data, type=typ,
                          source=str(ref.data), mime=ref.mime or mime)
    elif typ in ("b64", "base64"):
        try:
            ef = ExternalFile(path=path, data=base64.b64decode(ref.data, validate=True),
                              type=typ, source="inline-base64")
        except Exception as exc:
            raise ExternalError("base64 解码失败：%s" % exc) from exc
    else:
        raise ExternalError("未知外接类型 %r（dex/txt/file/web/json-<ext>）" % typ)

    # 前一种写法：add 是通用二次端口，基础类型不受限  / the former form: add is a universal second-stage port, base type unrestricted
    if ref.add:
        port = ref.add
        if port.startswith("json-"):
            payload = (ref.data if isinstance(ref.data, dict)
                       else ef.data.decode("utf-8", "replace"))
            ef.data = _convert_json(port, payload)
        else:
            ef.data = _convert_bytes(port, ef.data)
        ef.source += " + " + port
    return ef


def resolve_all(obj: Any, *, base_dir: Optional[str] = None,
                allow_net: bool = True, timeout: int = _URL_TIMEOUT) -> List[ExternalFile]:
    """深度遍历对象，收集所有外接节点并解析（先递归子节点，再解析父节点）。 / Deep-walk the object, collecting and resolving all external nodes (children before parents)."""
    out: List[ExternalFile] = []

    def walk(node: Any) -> Any:
        if isinstance(node, dict):
            updated = {k: walk(v) for k, v in node.items()}
            if is_external(updated):
                out.append(resolve(updated, base_dir=base_dir,
                                   allow_net=allow_net, timeout=timeout))
            return updated
        if isinstance(node, list):
            return [walk(v) for v in node]
        return node

    walk(obj)
    return out


def export_external(obj: Any, target: str, *, base_dir: Optional[str] = None,
                    allow_net: bool = True, timeout: int = _URL_TIMEOUT) -> List[str]:
    """把 JSON 里的外接文件装配成目录或 zip。返回写出的路径。 / Assemble external files in the JSON into a folder or zip. Returns written paths."""
    files = resolve_all(obj, base_dir=base_dir, allow_net=allow_net, timeout=timeout)
    if not files:
        return []
    if target.lower().endswith(".zip"):
        import zipfile
        os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
            for f in files:
                zf.writestr(f.path, f.data)
        return [target]
    os.makedirs(target, exist_ok=True)
    written = []
    for f in files:
        dst = os.path.join(target, *f.path.split("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "wb") as fh:
            fh.write(f.data)
        written.append(dst)
    return written


def load_external_bytes(node: Any, *, base_dir: Optional[str] = None,
                        allow_net: bool = True) -> bytes:
    """给 sidefile / unblob / ooxml 用的单节点桥：直接拿字节。 / Single-node bridge for sidefile / unblob / ooxml: just get the bytes."""
    return resolve(node, base_dir=base_dir, allow_net=allow_net).data
