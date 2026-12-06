"""jsontool —— 链式文件对象工具库。  / jsontool — a chained file-object toolkit.

在 fileobj-bridge / ooxml-bridge 之上的一层"按格式族分命名空间"的门面：  / A facade layered on fileobj-bridge / ooxml-bridge, split into per-format-family namespaces:

    import jsontool

    obj = jsontool.word.json("a.docx")# docx -> JSON 对象 / docx -> JSON object
    jsontool.word.tran(obj, "b.docx")# JSON -> docx（反转换） / JSON -> docx (reverse conversion)
    jsontool.word.open("a.docx").edit(fn).tran("b.docx").verify()

每个命名空间都是一个 ``Namespace`` 实例：word / excel / ppt / image /
audio / video / archive / text / doc / mesh / cellular。所有方法返回
``Flow``，可以一路链下去；``.json()`` / ``.done()`` 是取值的终点。
"""
from __future__ import annotations

import os
import sys

# 保证 fileobj 可导入：jsontool 与 fileobj 同在 fileobj-bridge 根目录下  / Guarantee fileobj importability: jsontool and fileobj share the fileobj-bridge root
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from fileobj.core import build as _build, load as _load, roundtrip as _roundtrip, save as _save
from fileobj.errors import BuildError, FileObjError, UnknownFormat
from fileobj.registry import handlers_for_ext

__version__ = "1.3.1"

__all__ = [
    "word", "excel", "ppt", "image", "audio", "video", "archive",
    "text", "doc", "mesh", "cellular",
    "Flow", "Namespace", "groups", "open_flow",
    "load", "save", "build", "roundtrip",
    "sidefile", "external", "spill", "tts", "anim",
    "FileObjError", "BuildError", "UnknownFormat",
    "__version__",
]

from .flow import Flow, Namespace  # noqa: E402  (imported late to avoid circular imports)
from . import sidefile            # noqa: E402  legacy media protocol (read-only compat)
from . import external            # noqa: E402  external-file protocol v2 (path/type/data)
from . import spill               # noqa: E402  low-memory spill utilities
from . import tts, anim           # noqa: E402  speech & animation scenes (animrender lazy: depends on PIL)


def _ns(name: str, exts) -> Namespace:
    return Namespace(name, tuple(exts))


#: 命名空间 -> 覆盖的扩展名（与 fileobj 注册表对齐）  / namespace -> covered extensions (aligned with the fileobj registry)
word = _ns("word", ("docx",))
excel = _ns("excel", ("xlsx",))
ppt = _ns("ppt", ("pptx",))
image = _ns("image", ("png", "jpg", "jpeg", "gif", "bmp", "webp", "tiff", "tif",
                      "svg", "psd", "dpx", "ico", "cur"))
audio = _ns("audio", ("wav", "mp3", "flac", "aac", "midi", "mid",
                      "ogg", "oga", "opus", "ogv"))
video = _ns("video", ("mp4", "webm", "mov", "avi", "mkv", "flv"))
archive = _ns("archive", ("zip", "sb3", "7z", "rar", "tar", "gz", "tgz", "msi"))
text = _ns("text", ("txt", "md", "tex", "url", "reg", "html", "htm",
                    "xml", "rtf", "mhtml", "mht", "json", "mp"))
doc = _ns("doc", ("pdf", "lnk", "ldb"))
mesh = _ns("mesh", ("obj", "stl", "glb", "gltf", "fbx", "3d", "ply", "off", "3mf"))
cellular = _ns("cellular", ("rle", "mc"))

_ALL = (word, excel, ppt, image, audio, video, archive, text, doc, mesh, cellular)


def groups() -> dict:
    """{命名空间名: (扩展名...)}，给 CLI 和 GUI 做菜单用。 / {namespace: (extensions...)} for CLI and GUI menus."""
    return {ns.name: ns.extensions for ns in _ALL}


def _find(ext: str) -> Namespace:
    ext = ext.lower().lstrip(".")
    for ns in _ALL:
        if ext in ns.extensions:
            return ns
    raise UnknownFormat("没有命名空间认识扩展名 .%s" % ext)


def open_flow(path: str, depth: int = 3, flat: bool = False) -> Flow:
    """按扩展名自动选命名空间，打开一个链式流。 / Open a chained flow, namespace auto-picked by extension."""
    return _find(os.path.splitext(path)[1]).open(path, depth=depth, flat=flat)


def load(path: str, depth: int = 3, flat: bool = False) -> dict:
    return _load(path, depth=depth, flat=flat)


def save(obj: dict, path: str, indent: int = 2) -> None:
    _save(obj, path, indent=indent)


def build(obj: dict, path: str) -> None:
    _build(obj, path)


def roundtrip(path: str, out=None) -> dict:
    return _roundtrip(path, out=out)
