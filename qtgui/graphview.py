"""JSON 图形化视图：对象树 -> 节点图（布局是纯函数，可无头测试）。  / JSON graph view: object tree -> node graph (layout is a pure function, headless-testable).

layout_graph(obj) 返回：  / layout_graph(obj) returns:

    {
      "nodes": [{"i", "path", "label", "kind", "x", "y", "w", "h", "leaf"}, ...],
      "edges": [[父i, 子i], ...],  / "edges": [[parent_i, child_i], ...],
      "levels": 层数,  / "levels": number of levels,
      "truncated": 是否因 max_nodes 截断,  / "truncated": whether cut off by max_nodes,
    }

坐标向右向下增长（x 横向、y 按层）。GraphView 用 QPainter 画出来，  / coordinates grow rightward and downward (x horizontal, y by level). GraphView draws with QPainter;
双击叶子节点弹输入框改值（也提供编程入口 edit_value(path, value)）。  / double-clicking a leaf pops an input to edit its value (a programmatic edit_value(path, value) is also provided).

编辑回写由工作台完成：apply_edit(path, value) 按 "$.a.b[0]" 路径  / edit writeback is done by the workbench: apply_edit(path, value) follows "$.a.b[0]" paths
就地改对象。布局、回写两个纯函数都不依赖 Qt。  / to mutate the object in place. Both pure functions (layout, writeback) are Qt-free.
"""
from __future__ import annotations
from .i18n import tr  # noqa: E402

from typing import Any, List, Optional, Tuple

NODE_W = 150
NODE_H = 34
LEVEL_H = 74
GAP_X = 14

__all__ = ["layout_graph", "apply_edit", "parse_scalar", "GraphView"]


def parse_scalar(text: str) -> Any:
    """把图上输入框的文本尽量还原成标量：int/float/bool/null/JSON/字符串。 / Best-effort scalar recovery from the node input text: int/float/bool/null/JSON/string."""
    s = text.strip()
    if s == "null" or s == "None":
        return None
    if s in ("true", "True"):
        return True
    if s in ("false", "False"):
        return False
    try:
        return int(s)
    except ValueError:
        pass
    try:
        return float(s)
    except ValueError:
        pass
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'":
        return s[1:-1]
    if s and s[0] in "[{":
        try:
            import json as _json
            return _json.loads(s)
        except ValueError:
            pass
    return text


def _label(value: Any, limit: int = 26) -> str:
    if isinstance(value, dict):
        return tr("{%d 键}") % len(value)
    if isinstance(value, list):
        return tr("[%d 项]") % len(value)
    s = str(value).replace("\n", "\\n")
    return s if len(s) <= limit else s[:limit] + "…"


def layout_graph(obj: Any, max_nodes: int = 96) -> dict:
    """对象树 -> 横向叶子计数布局。纯函数：同输入同输出。 / Object tree -> horizontal leaf-count layout. Pure function: same input, same output."""
    nodes: List[dict] = []
    edges: List[List[int]] = []
    truncated = [False]

    def kind_of(v: Any) -> str:
        return {dict: "dict", list: "list", str: "str", bool: "bool",
                int: "int", float: "float", type(None): "null"}.get(type(v), "value")

    def walk(value: Any, path: str, parent: Optional[int]) -> int:
        if len(nodes) >= max_nodes:
            truncated[0] = True
            return -1
        leaf = not isinstance(value, (dict, list))
        idx = len(nodes)
        nodes.append({"i": idx, "path": path, "label": _label(value),
                      "kind": kind_of(value), "leaf": leaf})
        if parent is not None:
            edges.append([parent, idx])
        if isinstance(value, dict):
            for k, v in value.items():
                walk(v, "%s.%s" % (path, k), idx)
        elif isinstance(value, list):
            for n, v in enumerate(value):
                walk(v, "%s[%d]" % (path, n), idx)
        return idx

    root = walk(obj, "$", None)
    if root < 0:
        return {"nodes": [], "edges": [], "levels": 0, "truncated": True}

    # 后序：叶子占一格宽，父节点 = 孩子区间的中心  / post-order: leaves take one cell wide; a parent sits at the center of its children's span
    order: List[int] = []

    def measure(i: int) -> Tuple[float, float]:
        children = [c[1] for c in edges if c[0] == i]
        if not children or nodes[i]["leaf"]:
            order.append(i)
            slot = len(order) - 1
            nodes[i]["x"] = slot * (NODE_W + GAP_X)
            return nodes[i]["x"], nodes[i]["x"] + NODE_W
        spans = [measure(c) for c in children]
        x0 = min(s[0] for s in spans)
        x1 = max(s[1] for s in spans)
        nodes[i]["x"] = (x0 + x1) / 2 - NODE_W / 2
        return x0, x1

    # 递归深度保护：算层数  / recursion-depth guard: count levels
    def depth(i: int) -> int:
        children = [c[1] for c in edges if c[0] == i]
        return 1 + (max(depth(c) for c in children) if children else 0)

    measure(root)
    levels = depth(root)

    def level_of(i: int, lv: int = 0, path: str = "$") -> None:
        nodes[i]["y"] = lv * LEVEL_H
        children = [c[1] for c in edges if c[0] == i]
        for c in children:
            level_of(c, lv + 1)

    level_of(root)
    for n in nodes:
        n.setdefault("y", 0)
        n["w"], n["h"] = NODE_W, NODE_H
    return {"nodes": nodes, "edges": edges, "levels": levels,
            "truncated": truncated[0]}


def apply_edit(obj: Any, path: str, value: Any) -> Any:
    """按 "$.a.b[0]" 路径就地改叶子值；返回同一对象。找不到路径抛 KeyError。 / Edits a leaf value in place via "$.a.b[0]" paths; returns the same object. Unknown path raises KeyError."""
    if not path.startswith("$"):
        raise KeyError(tr("路径必须以 $ 开头：%s") % path)
    keys: list = []
    buf = ""
    i = 1
    while i < len(path):
        ch = path[i]
        if ch == ".":
            if buf:
                keys.append(buf)
            buf = ""
        elif ch == "[":
            if buf:
                keys.append(buf)
                buf = ""
            j = path.index("]", i)
            keys.append(int(path[i + 1:j]))
            i = j
        else:
            buf += ch
        i += 1
    if buf:
        keys.append(buf)
    node = obj
    for k in keys[:-1]:
        node = node[k]
    if not isinstance(node, (dict, list)):
        raise KeyError(tr("路径 %s 的父层不是容器") % path)
    node[keys[-1]] = value
    return obj


try:
    from PySide6.QtCore import Qt, Signal
    from PySide6.QtGui import QColor, QPainter, QPen, QBrush, QFont
    from PySide6.QtWidgets import QWidget, QInputDialog

    _NODE_COLORS = {
        "dict": "#2e7dd1", "list": "#7d3fc4",
        "str": "#2b8a5f", "int": "#b06a1f", "float": "#b06a1f",
        "bool": "#a83438", "null": "#6b6b6b", "value": "#555555",
    }

    class GraphView(QWidget):
        """节点图画布。双击叶子节点 -> valueEdited(path, text)。 / Node-graph canvas. Double-click a leaf -> valueEdited(path, text)."""

        valueEdited = Signal(str, str)

        def __init__(self, parent: Optional[QWidget] = None):
            super().__init__(parent)
            self._graph: dict = {"nodes": [], "edges": [], "levels": 0,
                                 "truncated": False}
            self.setMinimumHeight(200)

        def set_graph(self, graph: dict) -> None:
            self._graph = graph
            w = max((n["x"] + n["w"] for n in graph["nodes"]), default=200)
            h = max((n["y"] + n["h"] for n in graph["nodes"]),
                    default=LEVEL_H) + LEVEL_H
            self.setMinimumSize(int(w) + 20, int(h) + 20)
            self.update()

        def node_at(self, pos) -> Optional[dict]:
            for n in self._graph["nodes"]:
                if (n["x"] <= pos.x() <= n["x"] + n["w"]
                        and n["y"] <= pos.y() <= n["y"] + n["h"]):
                    return n
            return None

        def paintEvent(self, event) -> None:  # noqa: N802 (Qt naming)
            painter = QPainter(self)
            painter.setRenderHint(QPainter.Antialiasing)
            for a, b in self._graph["edges"]:
                na, nb = self._graph["nodes"][a], self._graph["nodes"][b]
                x1 = na["x"] + na["w"] / 2
                y1 = na["y"] + na["h"]
                x2 = nb["x"] + nb["w"] / 2
                y2 = nb["y"]
                painter.setPen(QPen(QColor(150, 150, 150)))
                painter.drawLine(int(x1), int(y1), int(x2), int(y2))
            font = QFont("Microsoft YaHei", 9)
            painter.setFont(font)
            for n in self._graph["nodes"]:
                color = QColor(_NODE_COLORS.get(n["kind"], "#555555"))
                painter.setBrush(QBrush(color.lighter(170)))
                painter.setPen(QPen(color, 1.4))
                painter.drawRoundedRect(int(n["x"]), int(n["y"]),
                                        NODE_W, NODE_H, 6, 6)
                painter.setPen(QPen(QColor(20, 20, 20)))
                painter.drawText(int(n["x"]) + 8, int(n["y"]) + 22,
                                 n["label"][:24])

        def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
            node = self.node_at(event.position())
            if node is None or not node.get("leaf"):
                return
            text, ok = QInputDialog.getText(
                self, tr("编辑节点"), tr("路径 %s 的值：") % node["path"],
                text=node["label"])
            if ok:
                self.valueEdited.emit(node["path"], text)
except ImportError:  # 无 Qt 环境（纯函数测试）时只暴露布局与回写 / without Qt (pure-function tests) only layout & writeback are exposed
    GraphView = None  # type: ignore[assignment]
