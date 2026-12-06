"""PresentationML 语义对象：Slide(演示文稿) / SlidePage / Shape / TableFrame。  / PresentationML semantic objects: Slide (presentation) / SlidePage / Shape / TableFrame.  / PresentationML semantic objects: Slide (presentation) / SlidePage / Shape / TableFrame.

幻灯片文本藏在 ``p:sp/p:txBody/a:p/a:r/a:t`` 四层里，改文字时保留第一段的  / slide text hides four levels deep in ``p:sp/p:txBody/a:p/a:r/a:t``; when editing text we keep the first paragraph's  / slide text hides four levels deep in ``p:sp/p:txBody/a:p/a:r/a:t``; when editing text we keep the first paragraph's
``a:pPr`` 和第一个 run 的 ``a:rPr``，字号/颜色/字体才不会掉。  / ``a:pPr`` and the first run's ``a:rPr`` so font size/color/family survive.  / ``a:pPr`` and the first run's ``a:rPr`` so font size/color/family survive.
"""
from __future__ import annotations

import copy
from typing import Any, Dict, Iterator, List, Optional

from lxml import etree

from ..ns import CT, NS, RT, qn
from ..opc import Part
from .base import Node

A = lambda tag: qn("a", tag)
P = lambda tag: qn("p", tag)


def _paragraph_text(p: etree._Element) -> str:
    out: List[str] = []
    for child in p:
        if child.tag == A("r"):
            t = child.find(A("t"))
            if t is not None and t.text:
                out.append(t.text)
        elif child.tag == A("br"):
            out.append("\n")
        elif child.tag == A("fld"):
            t = child.find(A("t"))
            if t is not None and t.text:
                out.append(t.text)
    return "".join(out)


def _set_paragraph_text(p: etree._Element, text: str) -> None:
    ppr = p.find(A("pPr"))
    template = None
    for r in p.findall(A("r")):
        rpr = r.find(A("rPr"))
        if rpr is not None:
            template = copy.deepcopy(rpr)
        break
    for child in list(p):
        if child is not ppr:
            p.remove(child)
    if text:
        run = etree.SubElement(p, A("r"))
        if template is not None:
            run.append(template)
        t = etree.SubElement(run, A("t"))
        t.text = text
    if p.find(A("endParaRPr")) is None:
        end = etree.SubElement(p, A("endParaRPr"))
        end.set("lang", "zh-CN")


def _text_frame_text(tx_body: etree._Element) -> str:
    return "\n".join(_paragraph_text(p) for p in tx_body.findall(A("p")))


def _set_text_frame_text(tx_body: etree._Element, value: str) -> None:
    paras = tx_body.findall(A("p"))
    if not paras:
        paras = [etree.SubElement(tx_body, A("p"))]
    first = paras[0]
    ppr_tpl = first.find(A("pPr"))
    rpr_tpl = None
    for r in first.findall(A("r")):
        rpr = r.find(A("rPr"))
        if rpr is not None:
            rpr_tpl = copy.deepcopy(rpr)
        break

    for extra in paras[1:]:
        tx_body.remove(extra)
    for child in list(first):
        if child is not ppr_tpl and child.tag != A("endParaRPr"):
            first.remove(child)

    lines = value.split("\n") if value else [""]
    for i, line in enumerate(lines):
        p = first
        if i > 0:
            p = etree.SubElement(tx_body, A("p"))
            if ppr_tpl is not None:
                p.append(copy.deepcopy(ppr_tpl))
        if line:
            run = etree.SubElement(p, A("r"))
            if rpr_tpl is not None:
                run.append(copy.deepcopy(rpr_tpl))
            t = etree.SubElement(run, A("t"))
            t.text = line
        if p.find(A("endParaRPr")) is None:
            end = etree.SubElement(p, A("endParaRPr"))
            end.set("lang", "zh-CN")


class Shape(Node):
    """文本框 / 占位符 / 自选图形。 / Text box / placeholder / preset shape. / Text box / placeholder / preset shape."""

    kind = "shape"

    @property
    def _cnv(self) -> Optional[etree._Element]:
        return self._el.find(P("nvSpPr") + "/" + P("cNvPr"))

    @property
    def id(self) -> Optional[str]:
        cnv = self._cnv
        return cnv.get("id") if cnv is not None else None

    @property
    def name(self) -> str:
        cnv = self._cnv
        return cnv.get("name") if cnv is not None else ""

    @property
    def placeholder(self) -> Optional[str]:
        ph = self._el.find(P("nvSpPr") + "/" + P("nvPr") + "/" + P("ph"))
        if ph is None:
            return None
        return ph.get("type") or "body"

    @property
    def is_placeholder(self) -> bool:
        return self.placeholder is not None

    @property
    def tx_body(self) -> Optional[etree._Element]:
        return self._el.find(P("txBody"))

    @property
    def text(self) -> str:
        body = self.tx_body
        return _text_frame_text(body) if body is not None else ""

    @text.setter
    def text(self, value: str) -> None:
        body = self.tx_body
        if body is None:
            raise ValueError("形状 %r 没有文本主体" % self.name)
        _set_text_frame_text(body, value or "")
        self._touch()

    @property
    def paragraphs(self) -> List[str]:
        body = self.tx_body
        if body is None:
            return []
        return [_paragraph_text(p) for p in body.findall(A("p"))]

    def to_dict(self) -> Dict[str, Any]:
        return {"type": "shape", "id": self.id, "name": self.name,
                "placeholder": self.placeholder, "text": self.text,
                "paragraphs": self.paragraphs}

    def __repr__(self) -> str:
        return "<Shape %r %r>" % (self.name, self.text[:30])


class Picture(Node):
    kind = "picture"

    @property
    def _cnv(self) -> Optional[etree._Element]:
        return self._el.find(P("nvPicPr") + "/" + P("cNvPr"))

    @property
    def name(self) -> str:
        cnv = self._cnv
        return cnv.get("name") if cnv is not None else ""

    @property
    def embed_id(self) -> Optional[str]:
        blip = self._el.find(".//" + A("blip"))
        if blip is None:
            return None
        return blip.get(qn("r", "embed"))

    def to_dict(self) -> Dict[str, Any]:
        return {"type": "picture", "name": self.name, "embed": self.embed_id}


class TableFrame(Node):
    """``p:graphicFrame`` 里包着的表格。 / A table wrapped in ``p:graphicFrame``. / A table wrapped in ``p:graphicFrame``."""

    kind = "table"

    @property
    def table(self) -> Optional[etree._Element]:
        return self._el.find(".//" + A("tbl"))

    @property
    def name(self) -> str:
        cnv = self._el.find(P("nvGraphicFramePr") + "/" + P("cNvPr"))
        return cnv.get("name") if cnv is not None else ""

    @property
    def text(self) -> str:
        return "\n".join("\t".join(row) for row in self.rows)

    @property
    def rows(self) -> List[List[str]]:
        tbl = self.table
        if tbl is None:
            return []
        out = []
        for tr in tbl.findall(A("tr")):
            row = []
            for tc in tr.findall(A("tc")):
                body = tc.find(A("txBody"))
                row.append(_text_frame_text(body) if body is not None else "")
            out.append(row)
        return out

    def to_dict(self) -> Dict[str, Any]:
        return {"type": "table", "rows": self.rows}


class GroupShape(Node):
    kind = "group"

    @property
    def shapes(self) -> List[Node]:
        return _shapes_of(self, self._el)

    def to_dict(self) -> Dict[str, Any]:
        return {"type": "group", "shapes": [s.to_dict() for s in self.shapes]}


def _shapes_of(parent: Node, container: etree._Element) -> List[Node]:
    out: List[Node] = []
    for el in container:
        tag = el.tag
        if tag in (P("sp"),):
            out.append(Shape(el, parent))
        elif tag == P("pic"):
            out.append(Picture(el, parent))
        elif tag == P("graphicFrame"):
            out.append(TableFrame(el, parent))
        elif tag == P("grpSp"):
            out.append(GroupShape(el, parent))
    return out


class SlidePage(Node):
    """一页幻灯片。 / One slide. / One slide."""

    kind = "slide"

    def __init__(self, presentation: "Slide", part: Part, index: int, element=None):
        super().__init__(part.root, None, part)
        self.presentation = presentation
        self.part = part
        self.index = index
        self._root = part.root

    @property
    def sp_tree(self) -> etree._Element:
        tree = self._root.find(".//" + P("spTree"))
        if tree is None:
            tree = self._root.find(P("cSld") + "/" + P("spTree"))
        if tree is None:
            raise ValueError("slide %d 缺少 p:spTree" % self.index)
        return tree

    @property
    def shapes(self) -> List[Node]:
        return _shapes_of(self, self.sp_tree)

    @property
    def title(self) -> str:
        for shape in self.shapes:
            if isinstance(shape, Shape) and shape.placeholder in ("title", "ctrTitle"):
                return shape.text
        return ""

    @property
    def text(self) -> str:
        chunks = []
        for shape in self.shapes:
            if isinstance(shape, Shape):
                chunks.append(shape.text)
            elif isinstance(shape, TableFrame):
                chunks.extend("\t".join(r) for r in shape.rows)
            elif isinstance(shape, Picture):
                chunks.append("[picture: %s]" % shape.name)
        return "\n".join(c for c in chunks if c)

    @property
    def layout_name(self) -> str:
        for rel in self.part.rels.by_type(RT["slideLayout"]):
            part = self.presentation.package.resolve(self.part.name, rel.rid)
            if part is not None:
                return part.name.rsplit("/", 1)[-1].rsplit(".", 1)[0]
        return ""

    # ---------- 编辑 ----------  / edit  / edit

    def add_textbox(self, text: str, left: int = 914400, top: int = 914400,
                    width: int = 5486400, height: int = 914400,
                    font: Optional[Dict[str, Any]] = None) -> Shape:
        """单位 EMU（1 英寸 = 914400）。font 可含 name/size/bold/italic/color。 / Units are EMU (1 inch = 914400). font may include name/size/bold/italic/color. / Units are EMU (1 inch = 914400). font may include name/size/bold/italic/color."""
        max_id = 1
        for cnv in self.sp_tree.iter(P("cNvPr")):
            try:
                max_id = max(max_id, int(cnv.get("id") or 0))
            except ValueError:
                pass
        sp = etree.SubElement(self.sp_tree, P("sp"))
        nv = etree.SubElement(sp, P("nvSpPr"))
        cnvpr = etree.SubElement(nv, P("cNvPr"))
        cnvpr.set("id", str(max_id + 1))
        cnvpr.set("name", "TextBox %d" % (max_id + 1))
        etree.SubElement(nv, P("cNvSpPr"))
        etree.SubElement(nv, P("nvPr"))

        sppr = etree.SubElement(sp, P("spPr"))
        xfrm = etree.SubElement(sppr, A("xfrm"))
        off = etree.SubElement(xfrm, A("off"))
        off.set("x", str(left))
        off.set("y", str(top))
        ext = etree.SubElement(xfrm, A("ext"))
        ext.set("cx", str(width))
        ext.set("cy", str(height))
        geom = etree.SubElement(sppr, A("prstGeom"))
        geom.set("prst", "rect")
        etree.SubElement(geom, A("avLst"))

        body = etree.SubElement(sp, P("txBody"))
        bpr = etree.SubElement(body, A("bodyPr"))
        bpr.set("wrap", "square")
        etree.SubElement(body, A("lstStyle"))
        text = str(text)
        for line in text.split("\n") if text else [""]:
            para = etree.SubElement(body, A("p"))
            ppr = etree.SubElement(para, A("pPr"))
            if font:
                from ..pptx_rich import _style_rpr
                _style_rpr(etree.SubElement(ppr, A("defRPr")), font)
            if line:
                run = etree.SubElement(para, A("r"))
                rpr = etree.SubElement(run, A("rPr"))
                if font:
                    from ..pptx_rich import _style_rpr
                    _style_rpr(rpr, font)
                else:
                    rpr.set("lang", "zh-CN")
                t = etree.SubElement(run, A("t"))
                t.text = line
                if line != line.strip():
                    t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
            end = etree.SubElement(para, A("endParaRPr"))
            end.set("lang", "zh-CN")

        self.part.mark_dirty()
        return Shape(sp, self)

    def add_picture(self, source, name: str = "Picture", left: int = 914400,
                    top: int = 914400, width: int = 2743200, height: int = 1828800,
                    descr: str = "") -> Dict[str, Any]:
        """插入图片：字节存 ppt/media，靠 RT['image'] 关系关联（见 pptx_rich）。 / Inserts an image: bytes stored in ppt/media, linked via the RT['image'] relationship (see pptx_rich). / Inserts an image: bytes stored in ppt/media, linked via the RT['image'] relationship (see pptx_rich)."""
        from ..pptx_rich import add_picture
        return add_picture(self, source, name, left, top, width, height, descr)

    def add_math(self, expr: str, left: int = 914400, top: int = 914400,
                 width: int = 4572000, height: int = 914400,
                 display: bool = False) -> etree._Element:
        """插入公式（mc:AlternateContent + a14:m + OMML + Fallback）。 / Inserts a formula (mc:AlternateContent + a14:m + OMML + Fallback). / Inserts a formula (mc:AlternateContent + a14:m + OMML + Fallback)."""
        from ..pptx_rich import add_math
        return add_math(self, expr, left, top, width, height, display)

    def add_shape(self, kind: str = "rect", text: str = "", left: int = 914400,
                  top: int = 914400, width: int = 1828800, height: int = 914400,
                  fill: Optional[str] = None, line: Optional[str] = None) -> etree._Element:
        """插入自选图形（矩形/圆/箭头等），支持填充和线条颜色。 / Inserts a preset shape (rectangle/circle/arrow, etc.) with fill and line colors. / Inserts a preset shape (rectangle/circle/arrow, etc.) with fill and line colors."""
        from ..pptx_rich import add_shape
        return add_shape(self, kind, text, left, top, width, height, fill, line)

    def add_table(self, rows: int, cols: int, values=None,
                  left: int = 914400, top: int = 914400,
                  width: int = 5486400, height: int = 1828800) -> TableFrame:
        """插入表格（p:graphicFrame + a:tbl），按 §19.3.1.21。 / Inserts a table (p:graphicFrame + a:tbl), per §19.3.1.21. / Inserts a table (p:graphicFrame + a:tbl), per §19.3.1.21."""
        values = values or []
        max_id = 1
        for cnv in self.sp_tree.iter(P("cNvPr")):
            try:
                max_id = max(max_id, int(cnv.get("id") or 0))
            except ValueError:
                pass
        frame = etree.SubElement(self.sp_tree, P("graphicFrame"))
        nv = etree.SubElement(frame, P("nvGraphicFramePr"))
        cnv = etree.SubElement(nv, P("cNvPr"))
        cnv.set("id", str(max_id + 1))
        cnv.set("name", "Table %d" % (max_id + 1))
        etree.SubElement(nv, P("cNvGraphicFramePr"))
        etree.SubElement(nv, P("nvPr"))
        xfrm = etree.SubElement(frame, P("xfrm"))
        off = etree.SubElement(xfrm, A("off"))
        off.set("x", str(left)); off.set("y", str(top))
        ext = etree.SubElement(xfrm, A("ext"))
        ext.set("cx", str(width)); ext.set("cy", str(height))
        etree.SubElement(frame, qn("a", "graphic"))
        graphic = frame.find(A("graphic"))
        data = etree.SubElement(graphic, A("graphicData"))
        data.set("uri", "http://schemas.openxmlformats.org/drawingml/2006/table")
        tbl = etree.SubElement(data, A("tbl"))
        tblpr = etree.SubElement(tbl, A("tblPr"))
        etree.SubElement(tblpr, A("tableStyleId")).text = "{5C22544A-7EE6-4342-B048-85BDC9FD1C3A}"
        grid = etree.SubElement(tbl, A("tblGrid"))
        colw = width // max(cols, 1)
        for _ in range(cols):
            etree.SubElement(grid, A("gridCol")).set("w", str(colw))
        rowh = height // max(rows, 1)
        for r in range(rows):
            tr = etree.SubElement(tbl, A("tr"))
            tr.set("h", str(rowh))
            for c in range(cols):
                tc = etree.SubElement(tr, A("tc"))
                body = etree.SubElement(tc, A("txBody"))
                etree.SubElement(body, A("bodyPr"))
                etree.SubElement(body, A("lstStyle"))
                p = etree.SubElement(body, A("p"))
                val = values[r][c] if r < len(values) and c < len(values[r]) else ""
                if val is not None and str(val):
                    run = etree.SubElement(p, A("r"))
                    rpr = etree.SubElement(run, A("rPr"))
                    rpr.set("lang", "zh-CN")
                    t = etree.SubElement(run, A("t"))
                    t.text = str(val)
                etree.SubElement(p, A("endParaRPr")).set("lang", "zh-CN")
        self.part.mark_dirty()
        return TableFrame(frame, self)

    def to_dict(self) -> Dict[str, Any]:
        return {"index": self.index, "layout": self.layout_name, "title": self.title,
                "shapes": [s.to_dict() for s in self.shapes]}

    def __repr__(self) -> str:
        return "<SlidePage %d %r>" % (self.index, self.title)


class Slide:
    """一份 .pptx 的对象视图。 / An object view of a .pptx. / An object view of a .pptx."""

    kind = "slide"
    EMU_PER_INCH = 914400

    def __init__(self, package):
        self.package = package
        self.part: Part = package.main_part()  # ppt/presentation.xml
        self._slides: Optional[List[SlidePage]] = None

    @classmethod
    def open(cls, src) -> "Slide":
        from ..codec import open_document
        return open_document(src, "pptx")

    # ---------- 结构 ----------  / structure  / structure

    @property
    def slides(self) -> List[SlidePage]:
        if self._slides is None:
            self._slides = self._load_slides()
        return self._slides

    def _load_slides(self) -> List[SlidePage]:
        out: List[SlidePage] = []
        lst = self.part.root.find(P("sldIdLst"))
        if lst is None:
            return out
        for idx, el in enumerate(lst.findall(P("sldId"))):
            rid = el.get(qn("r", "id"))
            part = self.package.resolve(self.part.name, rid) if rid else None
            if part is not None:
                out.append(SlidePage(self, part, idx))
        return out

    @property
    def slide_width(self) -> int:
        sz = self.part.root.find(P("sldSz"))
        return int(sz.get("cx")) if sz is not None else 12192000

    @property
    def slide_height(self) -> int:
        sz = self.part.root.find(P("sldSz"))
        return int(sz.get("cy")) if sz is not None else 6858000

    @property
    def size_inches(self) -> Dict[str, float]:
        return {"width": round(self.slide_width / self.EMU_PER_INCH, 2),
                "height": round(self.slide_height / self.EMU_PER_INCH, 2)}

    @property
    def text(self) -> str:
        return "\n".join("=== slide %d ===\n%s" % (s.index + 1, s.text) for s in self.slides)

    # ---------- 编辑 ----------  / edit  / edit

    def add_slide(self, blank: bool = True) -> SlidePage:
        """追加一页。blank=True 时用版式里最"空"的那个（通常是 blank）。 / Appends a slide. With blank=True uses the "emptiest" layout (usually blank). / Appends a slide. With blank=True uses the "emptiest" layout (usually blank)."""
        layout_part = self._pick_layout(blank)
        # 新 slide part  / new slide part  / new slide part
        n = 1
        partname = "/ppt/slides/slide%d.xml" % n
        while self.package.get(partname) is not None:
            n += 1
            partname = "/ppt/slides/slide%d.xml" % n
        xml = (
            b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\r\n'
            b'<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
            b'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
            b'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
            b'<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
            b'<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
            b'<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
            b'</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>'
        )
        part = self.package.add_part(partname, CT["slide"], xml)
        rel = part.rels.add(RT["slideLayout"],
                            self.package_rel_target(part, layout_part))
        # presentation 的关系 + sldIdLst  / presentation relationships + sldIdLst  / presentation relationships + sldIdLst
        pres_rel = self.part.rels.add(RT["slide"], "slides/" + partname.rsplit("/", 1)[-1])
        lst = self.part.root.find(P("sldIdLst"))
        if lst is None:
            # schema 里 sldIdLst 必须排在 sldSz 之前  / schema requires sldIdLst before sldSz  / schema requires sldIdLst before sldSz
            lst = etree.Element(P("sldIdLst"))
            anchor = self.part.root.find(P("sldSz"))
            if anchor is not None:
                anchor.addprevious(lst)
            else:
                self.part.root.append(lst)
        ids = [int(e.get("id") or 0) for e in lst.findall(P("sldId"))]
        el = etree.SubElement(lst, P("sldId"))
        el.set("id", str(max(ids + [255]) + 1))
        el.set(qn("r", "id"), pres_rel.rid)
        self.part.mark_dirty()
        self._slides = None
        return self.slides[-1]

    def _pick_layout(self, blank: bool) -> Optional[Part]:
        master = None
        for rel in self.part.rels.by_type(RT["slideMaster"]):
            master = self.package.resolve(self.part.name, rel.rid)
            break
        if master is None:
            return None
        layouts = master.related(RT["slideLayout"])
        if not layouts:
            return None
        if blank:
            # 版式名里带 blank 的优先，否则取最后一个（通常是空白版式）  / layouts with "blank" in the name win; otherwise take the last one (usually the blank layout)  / layouts with "blank" in the name win; otherwise take the last one (usually the blank layout)
            for part in layouts:
                if "blank" in part.name.lower():
                    return part
            return layouts[-1]
        return layouts[0]

    @staticmethod
    def package_rel_target(source_part: Part, target_part: Optional[Part]) -> str:
        if target_part is None:
            return ""
        import posixpath
        return posixpath.relpath(target_part.name.lstrip("/"),
                                 posixpath.dirname(source_part.name.lstrip("/")) or ".")

    # ---------- 输出 ----------  / output  / output

    def to_dict(self) -> Dict[str, Any]:
        return {
            "kind": "slide",
            "format": "pptx",
            "main_part": self.part.name,
            "size": self.size_inches,
            "slides": [s.to_dict() for s in self.slides],
            "part_count": len(self.package.parts),
        }

    def save(self, path) -> None:
        self.package.save(path)

    def __repr__(self) -> str:
        return "<Slide %d slides, %dx%d>" % (len(self.slides), self.slide_width, self.slide_height)
