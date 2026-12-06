"""语义对象模型的公共基类与小工具。  / Common base classes and utilities for the semantic object model.  / Common base classes and utilities for the semantic object model.

模型层不复制 XML，而是**持有元素引用**：改对象 = 改 DOM，回写时只需把脏 part  / the model layer does not copy XML; it **holds element references**: editing an object = editing the DOM, and writeback only needs the dirty part  / the model layer does not copy XML; it **holds element references**: editing an object = editing the DOM, and writeback only needs the dirty part
重新序列化。这样"对象表示"和"文件表示"永远只有一份真相。  / re-serialized. This way "object representation" and "file representation" always have a single source of truth.  / re-serialized. This way "object representation" and "file representation" always have a single source of truth.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional

from lxml import etree

from ..ns import nstag, qn


class Node:
    """所有模型对象的基类。 / Base class of all model objects. / Base class of all model objects."""

    kind = "node"

    def __init__(self, element: etree._Element, parent: Optional["Node"] = None,
                 part=None):
        self._el = element
        self.parent = parent
        self._part = part if part is not None else getattr(parent, "_part", None)

    # 子类覆盖  / overridden by subclasses  / overridden by subclasses
    def to_dict(self) -> Dict[str, Any]:  # pragma: no cover - abstract
        raise NotImplementedError

    @property
    def element(self) -> etree._Element:
        return self._el

    def _touch(self) -> None:
        """把"这个 part 被改过"沿父链传上去。 / Propagates "this part was modified" up the parent chain. / Propagates "this part was modified" up the parent chain."""
        node: Optional[Node] = self
        while node is not None:
            part = getattr(node, "_part", None)
            if part is not None:
                part.mark_dirty()
                return
            node = node.parent

    def __repr__(self) -> str:
        return "<%s %s>" % (type(self).__name__, nstag(self._el.tag))


# ---------------------------------------------------------------- XML 小工具  / XML utilities  / XML utilities

def child(el: etree._Element, tag: str) -> Optional[etree._Element]:
    return el.find(tag)


def children(el: etree._Element, tag: str) -> List[etree._Element]:
    return el.findall(tag)


def ensure_child(el: etree._Element, tag: str, index: Optional[int] = None) -> etree._Element:
    found = el.find(tag)
    if found is not None:
        return found
    found = etree.SubElement(el, tag)
    if index is not None and index < len(el) - 1:
        el.remove(found)
        el.insert(index, found)
    return found


def remove_all(el: etree._Element, tag: str) -> None:
    for item in el.findall(tag):
        el.remove(item)


def text_of(el: Optional[etree._Element]) -> str:
    if el is None:
        return ""
    return "".join(el.itertext())


def val_attr(el: Optional[etree._Element], attr: str = "val") -> Optional[str]:
    """取 ``w:val`` 这类带前缀的属性。 / Reads prefixed attributes like ``w:val``. / Reads prefixed attributes like ``w:val``."""
    if el is None:
        return None
    return el.get(qn("w", attr)) or el.get(attr)


def find_deep(el: etree._Element, tag: str) -> Optional[etree._Element]:
    return el.find(".//" + tag)


def set_val(el: etree._Element, value: Any, attr_ns: str = "w") -> None:
    el.set(qn(attr_ns, "val"), str(value))


def bool_attr(el: Optional[etree._Element]) -> bool:
    """OOXML 的开关属性：存在且不等于 false/0/off 即为真。 / OOXML on/off attribute: true when present and not false/0/off. / OOXML on/off attribute: true when present and not false/0/off."""
    if el is None:
        return False
    v = el.get(qn("w", "val"))
    if v is None:
        return True
    return v.lower() not in ("0", "false", "off")


def make(tag: str, **attrs: str) -> etree._Element:
    """快速造元素：``make("w:p")``；属性名里带 ``__`` 表示命名空间前缀。 / Quick element factory: ``make("w:p")``; ``__`` in an attribute name means a namespace prefix. / Quick element factory: ``make("w:p")``; ``__`` in an attribute name means a namespace prefix."""
    el = etree.Element(tag)
    for key, value in attrs.items():
        if "__" in key:
            prefix, local = key.split("__", 1)
            el.set(qn(prefix, local), value)
        else:
            el.set(key, value)
    return el


def indent_like(el: etree._Element) -> None:
    """给新建的 XML 片段补上缩进，避免生成一整行（不影响语义，但好读）。 / Indents freshly built XML fragments so they are not one long line (semantics unchanged, readability better). / Indents freshly built XML fragments so they are not one long line (semantics unchanged, readability better)."""
    try:
        etree.indent(el, space="  ")
    except AttributeError:  # lxml < 4.5
        pass
