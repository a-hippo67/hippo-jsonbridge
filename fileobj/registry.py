"""格式处理器注册表。  / Format handler registry.  / Format handler registry.

协议很简单：每个 handler 实现  / the protocol is simple: every handler implements  / the protocol is simple: every handler implements

* ``probe(head, ext)`` —— 用魔数/扩展名判断能不能吃  / * ``probe(head, ext)`` — decide via magic number/extension whether it can take the file  / * ``probe(head, ext)`` — decide via magic number/extension whether it can take the file
* ``parse(path, ctx)`` —— 文件 -> JSON 对象  / * ``parse(path, ctx)`` — file -> JSON object  / * ``parse(path, ctx)`` — file -> JSON object
* ``build(obj, path)`` —— JSON 对象 -> 文件  / * ``build(obj, path)`` — JSON object -> file  / * ``build(obj, path)`` — JSON object -> file

新增格式 = 写一个 handler + ``register()``，其余交给框架。  / adding a format = write a handler + ``register()``; the rest is framework work.  / adding a format = write a handler + ``register()``; the rest is framework work.
"""
from __future__ import annotations

import os
from typing import Dict, List, Optional, Set

from .errors import UnknownFormat
from .blob import sha256


class Context:
    """解析过程的上下文：递归深度、是否拍平、子文件加载回调。 / Parsing context: recursion depth, flatten switch, sub-file loading callback. / Parsing context: recursion depth, flatten switch, sub-file loading callback."""

    def __init__(self, depth: int = 3, flat: bool = False, loader=None):
        self.depth = depth
        self.flat = flat
        self._loader = loader

    def load_sub(self, data: bytes, name: str, depth_left: int) -> Optional[dict]:
        """把一段字节当作文件继续对象化（zip 套 docx 之类的嵌套）。 / Treats a byte string as a file and keeps objectifying it (nesting like zip containing docx). / Treats a byte string as a file and keeps objectifying it (nesting like zip containing docx)."""
        if self.flat or depth_left <= 0 or self._loader is None:
            return None
        return self._loader(data, name, depth_left)


class Handler:
    name = "binary"
    kind = "binary"
    extensions: tuple = ()
    lossless = True          # True / "content" / False
    description = ""

    def probe(self, head: bytes, ext: str) -> bool:
        """魔数或扩展名命中即认领。默认只认扩展名。 / Claims on a magic-number or extension hit. By default only the extension counts. / Claims on a magic-number or extension hit. By default only the extension counts."""
        return ext in self.extensions

    def parse(self, path: str, ctx: Context) -> dict:
        raise NotImplementedError

    def build(self, obj: dict, path: str) -> None:
        raise NotImplementedError

    def __repr__(self) -> str:
        return "<Handler %s %s>" % (self.name, ",".join(self.extensions))


_HANDLERS: List[Handler] = []
_BY_KIND: Dict[str, Handler] = {}


def register(handler: Handler) -> Handler:
    _HANDLERS.append(handler)
    _BY_KIND[handler.kind] = handler
    return handler


def all_handlers() -> List[Handler]:
    return list(_HANDLERS)


def get_handler(ext: str, head: bytes = b"") -> Handler:
    """扩展名优先，魔数校验；不匹配则按魔数全表搜索；最后兜底透传。 / Extension first with magic-number validation; on mismatch, search the whole table by magic; passthrough as last resort. / Extension first with magic-number validation; on mismatch, search the whole table by magic; passthrough as last resort."""
    ext = ext.lower()
    for handler in _HANDLERS:
        if ext in handler.extensions and handler.probe(head, ext):
            return handler
    for handler in _HANDLERS:
        if handler.probe(head, ext) and ext not in handler.extensions:
            # 扩展名与内容打架时，信内容（改错后缀的文件）  / when extension and content disagree, trust the content (files with a wrong suffix)  / when extension and content disagree, trust the content (files with a wrong suffix)
            return handler
    from .formats.misc import BinaryHandler
    return BinaryHandler()


def handler_for_kind(kind: str) -> Handler:
    try:
        return _BY_KIND[kind]
    except KeyError:
        raise UnknownFormat("没有能构建 kind=%r 的处理器" % kind) from None


def handlers_for_ext(ext: str) -> List[Handler]:
    ext = ext.lower()
    return [h for h in _HANDLERS if ext in h.extensions]


def all_extensions() -> Set[str]:
    out: Set[str] = set()
    for h in _HANDLERS:
        out.update(h.extensions)
    return out


ALL_EXTENSIONS = None  # 在 __init__ 里延迟填充 / filled lazily in __init__


def _norm_ext(ext: str) -> str:
    return ext.lower().lstrip(".")
