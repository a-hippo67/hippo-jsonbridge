"""格式识别与顶层打开/保存入口。 / Format detection and top-level open/save entries. / Format detection and top-level open/save entries."""
from __future__ import annotations

from typing import Optional, Union

from .errors import UnsupportedFormat
from .opc import Package

FORMATS = ("docx", "xlsx", "pptx")


def detect_format(pkg: Package) -> str:
    main = pkg.main_part()
    ctype = (main.content_type or "").lower()
    if "wordprocessingml" in ctype:
        return "docx"
    if "spreadsheetml" in ctype:
        return "xlsx"
    if "presentationml" in ctype:
        return "pptx"
    raise UnsupportedFormat("无法识别的主文档类型: %s (%s)" % (main.name, main.content_type))


def open_package(src: Union[str, bytes]) -> Package:
    return Package.open(src)


def open_document(src: Union[str, bytes], fmt: Optional[str] = None):
    """``src`` 可以是路径或字节。返回对应的语义文档对象。 / ``src`` may be a path or bytes. Returns the matching semantic document object. / ``src`` may be a path or bytes. Returns the matching semantic document object."""
    pkg = Package.open(src)
    kind = fmt or detect_format(pkg)
    if kind == "docx":
        from .model.word import Word
        return Word(pkg)
    if kind == "xlsx":
        from .model.sheet import Sheet
        return Sheet(pkg)
    if kind == "pptx":
        from .model.slide import Slide
        return Slide(pkg)
    raise UnsupportedFormat("不支持的格式: %s" % kind)


def save_document(doc, path) -> None:
    doc.package.save(path)
