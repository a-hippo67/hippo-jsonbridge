"""WordprocessingML 语义对象：Word / Paragraph / Run / Table / Cell。  / WordprocessingML semantic objects: Word / Paragraph / Run / Table / Cell.  / WordprocessingML semantic objects: Word / Paragraph / Run / Table / Cell.

对象直接包住 ``w:`` 元素。改 ``paragraph.text``，删掉的只是 run，段落属性  / objects wrap ``w:`` elements directly. Editing ``paragraph.text`` only deletes runs; the paragraph properties  / objects wrap ``w:`` elements directly. Editing ``paragraph.text`` only deletes runs; the paragraph properties
（pPr）和第一个 run 的字符属性（rPr）会被留下来当模板 —— 这样"改文字不掉格式"。  / (pPr) and the first run's character properties (rPr) are kept as a template — "edit text without losing formatting".  / (pPr) and the first run's character properties (rPr) are kept as a template — "edit text without losing formatting".
"""
from __future__ import annotations

import copy
from typing import Any, Dict, Iterator, List, Optional

from lxml import etree

from ..ns import NS, RT, qn
from ..opc import Part
from .base import Node, bool_attr, child, ensure_child, text_of

W_P = qn("w", "p")
W_R = qn("w", "r")
W_T = qn("w", "t")
W_TBL = qn("w", "tbl")
W_TR = qn("w", "tr")
W_TC = qn("w", "tc")
W_BODY = qn("w", "body")
W_PPR = qn("w", "pPr")
W_RPR = qn("w", "rPr")
W_TEXPR = qn("w", "t")

#: CT_RPr 子元素顺序（ECMA-376 §17.3.2.28，xsd:sequence）。  / CT_RPr child-element order (ECMA-376 §17.3.2.28, xsd:sequence).  / CT_RPr child-element order (ECMA-376 §17.3.2.28, xsd:sequence).
#: 编辑 API 按任意顺序设置属性时，必须把元素插到正确位置，否则 PowerPoint /  / when edit APIs set properties in any order, elements must be inserted at the correct position, or strict  / when edit APIs set properties in any order, elements must be inserted at the correct position, or strict
#: Word 严格校验会判"文件损坏可修复"（与 pptx 的 a:rPr 顺序坑同源）。  / Office validation flags "the file is corrupt and repairable" (same root as the pptx a:rPr ordering trap).  / Office validation flags "the file is corrupt and repairable" (same root as the pptx a:rPr ordering trap).
_RPR_ORDER = (
    "rStyle", "rFonts", "b", "bCs", "i", "iCs", "caps", "smallCaps", "strike",
    "dstrike", "outline", "shadow", "emboss", "imprint", "noProof", "snapToGrid",
    "vanish", "webHidden", "color", "spacing", "w", "kern", "position", "sz",
    "szCs", "highlight", "u", "effect", "bdr", "shd", "fitText", "vertAlign",
    "rtl", "cs", "em", "lang", "eastAsianLayout", "specVanish", "oMath",
)


def _rpr_child(rpr: etree._Element, tag: str) -> etree._Element:
    """取得/创建 rPr 子元素，并按 CT_RPr 顺序插入（不追加到末尾）。 / Gets/creates rPr children and inserts them in CT_RPr order (never appended at the end). / Gets/creates rPr children and inserts them in CT_RPr order (never appended at the end)."""
    el = rpr.find(tag)
    if el is not None:
        return el
    el = etree.Element(tag)
    order = _RPR_ORDER.index(etree.QName(tag).localname)
    for i, existing in enumerate(rpr):
        name = etree.QName(existing).localname
        if name in _RPR_ORDER and _RPR_ORDER.index(name) > order:
            rpr.insert(i, el)
            return el
    rpr.append(el)
    return el


def _run_text(run: etree._Element) -> str:
    out: List[str] = []
    for item in run:
        tag = item.tag
        if tag == W_T or tag == qn("w", "delText"):
            out.append(item.text or "")
        elif tag == qn("w", "tab"):
            out.append("\t")
        elif tag in (qn("w", "br"), qn("w", "cr")):
            out.append("\n")
        elif tag == qn("w", "noBreakHyphen"):
            out.append("-")
    return "".join(out)


def _set_run_text(run: etree._Element, text: str) -> None:
    for item in list(run):
        if item.tag in (W_T, qn("w", "tab"), qn("w", "br"), qn("w", "cr")):
            run.remove(item)
    t = etree.SubElement(run, W_T)
    t.text = text
    t.set(qn("xml", "space"), "preserve")


class Run(Node):
    kind = "run"

    @property
    def text(self) -> str:
        return _run_text(self._el)

    @text.setter
    def text(self, value: str) -> None:
        _set_run_text(self._el, value or "")
        self._touch()

    @property
    def bold(self) -> Optional[bool]:
        el = self._el.find(qn("w", "rPr") + "/" + qn("w", "b"))
        if el is None:
            return None
        return bool_attr(el)

    @bold.setter
    def bold(self, value: bool) -> None:
        rpr = ensure_child(self._el, W_RPR, 0)
        el = rpr.find(qn("w", "b"))
        if value:
            if el is None:
                el = _rpr_child(rpr, qn("w", "b"))
            el.attrib.pop(qn("w", "val"), None)
        elif el is not None:
            rpr.remove(el)
        self._touch()

    @property
    def italic(self) -> Optional[bool]:
        el = self._el.find(qn("w", "rPr") + "/" + qn("w", "i"))
        if el is None:
            return None
        return bool_attr(el)

    @italic.setter
    def italic(self, value: bool) -> None:
        rpr = ensure_child(self._el, W_RPR, 0)
        el = rpr.find(qn("w", "i"))
        if value:
            if el is None:
                _rpr_child(rpr, qn("w", "i"))
        elif el is not None:
            rpr.remove(el)
        self._touch()

    @property
    def font_size_pt(self) -> Optional[float]:
        el = self._el.find(qn("w", "rPr") + "/" + qn("w", "sz"))
        if el is None:
            return None
        try:
            return int(el.get(qn("w", "val"))) / 2.0
        except (TypeError, ValueError):
            return None

    @font_size_pt.setter
    def font_size_pt(self, value: float) -> None:
        rpr = ensure_child(self._el, W_RPR, 0)
        el = _rpr_child(rpr, qn("w", "sz"))
        el.set(qn("w", "val"), str(int(round(value * 2))))
        self._touch()

    @property
    def font_name(self) -> Optional[str]:
        el = self._el.find(qn("w", "rPr") + "/" + qn("w", "rFonts"))
        if el is None:
            return None
        return el.get(qn("w", "ascii")) or el.get(qn("w", "hAnsi"))

    @font_name.setter
    def font_name(self, value: str) -> None:
        rpr = ensure_child(self._el, W_RPR, 0)
        el = _rpr_child(rpr, qn("w", "rFonts"))
        for attr in ("ascii", "hAnsi", "eastAsia", "cs"):
            el.set(qn("w", attr), value)
        self._touch()

    def to_dict(self) -> Dict[str, Any]:
        return {"type": "run", "text": self.text, "bold": self.bold,
                "italic": self.italic, "size": self.font_size_pt}

    def __repr__(self) -> str:
        return "<Run %r>" % self.text


class Paragraph(Node):
    kind = "paragraph"

    @property
    def runs(self) -> List[Run]:
        return [Run(r, self) for r in self._el.iter(W_R)]

    @property
    def text(self) -> str:
        return "".join(_run_text(r) for r in self._el.iter(W_R))

    @text.setter
    def text(self, value: str) -> None:
        ppr = self._el.find(W_PPR)
        template = None
        first = self._el.find(".//" + W_R)
        if first is not None:
            rpr = first.find(W_RPR)
            if rpr is not None:
                template = copy.deepcopy(rpr)
        for item in list(self._el):
            if item is not ppr:
                self._el.remove(item)
        if value:
            run = etree.SubElement(self._el, W_R)
            if template is not None:
                run.append(template)
            _set_run_text(run, value)
        self._touch()

    @property
    def style(self) -> Optional[str]:
        el = self._el.find(W_PPR + "/" + qn("w", "pStyle"))
        if el is None:
            return None
        return el.get(qn("w", "val"))

    @style.setter
    def style(self, value: Optional[str]) -> None:
        ppr = ensure_child(self._el, W_PPR, 0)
        el = ppr.find(qn("w", "pStyle"))
        if value is None:
            if el is not None:
                ppr.remove(el)
        else:
            if el is None:
                el = etree.SubElement(ppr, qn("w", "pStyle"))
            el.set(qn("w", "val"), value)
        self._touch()

    @property
    def alignment(self) -> Optional[str]:
        el = self._el.find(W_PPR + "/" + qn("w", "jc"))
        return el.get(qn("w", "val")) if el is not None else None

    @alignment.setter
    def alignment(self, value: Optional[str]) -> None:
        ppr = ensure_child(self._el, W_PPR, 0)
        el = ppr.find(qn("w", "jc"))
        if value is None:
            if el is not None:
                ppr.remove(el)
        else:
            if el is None:
                el = etree.SubElement(ppr, qn("w", "jc"))
            el.set(qn("w", "val"), value)
        self._touch()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "type": "paragraph",
            "text": self.text,
            "style": self.style,
            "alignment": self.alignment,
            "runs": [r.to_dict() for r in self.runs if r.text or r.bold],
        }

    def __repr__(self) -> str:
        return "<Paragraph %r>" % (self.text[:40])


class Cell(Node):
    kind = "cell"

    @property
    def paragraphs(self) -> List[Paragraph]:
        return [Paragraph(p, self) for p in self._el.findall(W_P)]

    @property
    def text(self) -> str:
        return "\n".join(p.text for p in self.paragraphs)

    @text.setter
    def text(self, value: str) -> None:
        paras = self._el.findall(W_P)
        if not paras:
            paras = [etree.SubElement(self._el, W_P)]
        first = paras[0]
        for extra in paras[1:]:
            self._el.remove(extra)
        for item in list(first):
            if item.tag != W_PPR:
                first.remove(item)
        if value:
            run = etree.SubElement(first, W_R)
            _set_run_text(run, value)
        self._touch()

    def to_dict(self) -> Dict[str, Any]:
        return {"text": self.text, "paragraphs": [p.to_dict() for p in self.paragraphs]}


class TableRow(Node):
    kind = "row"

    @property
    def cells(self) -> List[Cell]:
        return [Cell(tc, self) for tc in self._el.findall(W_TC)]

    def to_dict(self) -> Dict[str, Any]:
        return {"cells": [c.to_dict() for c in self.cells]}


class Table(Node):
    kind = "table"

    @property
    def rows(self) -> List[TableRow]:
        return [TableRow(tr, self) for tr in self._el.findall(W_TR)]

    def cell(self, row: int, col: int) -> Cell:
        return self.rows[row].cells[col]

    def row_count(self) -> int:
        return len(self._el.findall(W_TR))

    def add_row(self, values: Optional[List[str]] = None) -> TableRow:
        trs = self._el.findall(W_TR)
        ncols = len(trs[-1].findall(W_TC)) if trs else 1
        tr = etree.SubElement(self._el, W_TR)
        for i in range(ncols):
            tc = etree.SubElement(tr, W_TC)
            p = etree.SubElement(tc, W_P)
            if values and i < len(values) and values[i]:
                run = etree.SubElement(p, W_R)
                _set_run_text(run, values[i])
        self._touch()
        return TableRow(tr, self)

    def to_dict(self) -> Dict[str, Any]:
        return {"type": "table", "rows": [[c.text for c in r.cells] for r in self.rows]}

    def __repr__(self) -> str:
        return "<Table %dx%d>" % (self.row_count(), len(self.rows[0].cells) if self.rows else 0)


class Word:
    """一份 .docx 的对象视图。 / An object view of a .docx. / An object view of a .docx."""

    kind = "word"

    def __init__(self, package):
        self.package = package
        self.part: Part = package.main_part()
        body = self.part.root.find(W_BODY)
        if body is None:
            body = self.part.root.find(".//" + W_BODY)
        if body is None:
            raise ValueError("document.xml 里没有 w:body")
        self._body = body

    @classmethod
    def open(cls, src) -> "Word":
        from ..codec import open_document
        return open_document(src, "docx")

    # ---------- 结构 ----------  / structure  / structure

    @property
    def paragraphs(self) -> List[Paragraph]:
        return [Paragraph(p, None, self.part) for p in self._body.findall(W_P)]

    @property
    def tables(self) -> List[Table]:
        return [Table(t, None, self.part) for t in self._body.findall(W_TBL)]

    @property
    def blocks(self) -> List[Node]:
        out: List[Node] = []
        for el in self._body:
            if el.tag == W_P:
                out.append(Paragraph(el, None, self.part))
            elif el.tag == W_TBL:
                out.append(Table(el, None, self.part))
        return out

    @property
    def text(self) -> str:
        chunks: List[str] = []
        for block in self.blocks:
            if isinstance(block, Paragraph):
                chunks.append(block.text)
            else:
                for row in block.rows:
                    chunks.append("\t".join(c.text for c in row.cells))
        return "\n".join(chunks)

    @property
    def images(self) -> List[Dict[str, Any]]:
        out = []
        for rel in self.part.rels.by_type(RT["image"]):
            name = rel.target.lstrip("/")
            out.append({"id": rel.rid, "target": rel.target, "name": name})
        return out

    @property
    def core_properties(self) -> Dict[str, str]:
        out: Dict[str, str] = {}
        for part in self.package.parts_by_type(RT["coreProperties"]):
            for el in part.root:
                if isinstance(el.tag, str) and el.text:
                    out[etree.QName(el).localname] = el.text
        return out

    # ---------- 编辑 ----------  / edit  / edit

    def _insert_index(self) -> int:
        """新块插在最后，但永远排在 sectPr 之前。 / New blocks go last but always before sectPr. / New blocks go last but always before sectPr."""
        sect = self._body.find(qn("w", "sectPr"))
        if sect is not None:
            return list(self._body).index(sect)
        return len(self._body)

    def add_paragraph(self, text: Optional[str] = None,
                      style: Optional[str] = None) -> Paragraph:
        p = etree.Element(W_P)
        self._body.insert(self._insert_index(), p)
        para = Paragraph(p, None, self.part)
        if style:
            para.style = style
        if text is not None:
            para.text = text
        self.part.mark_dirty()
        return para

    def add_heading(self, text: str, level: int = 1) -> Paragraph:
        return self.add_paragraph(text, style="Heading%d" % level)

    def add_picture(self, source, width_pt: float = 288,
                    height_pt=None, name: str = "Picture") -> dict:
        """追加一张图片（路径/bytes/base64/data URI），返回关系信息。 / Appends an image (path/bytes/base64/data URI), returning relationship info. / Appends an image (path/bytes/base64/data URI), returning relationship info."""
        from ..word_rich import add_picture
        return add_picture(self, source, width_pt, height_pt, name)

    def add_math(self, expr: str):
        """追加一段 OMML 公式（frac/sqrt/上下标/普通文本）。 / Appends an OMML formula (frac/sqrt/scripts/plain text). / Appends an OMML formula (frac/sqrt/scripts/plain text)."""
        from ..word_rich import add_math
        return add_math(self, expr)

    def add_table(self, rows: int, cols: int, style: Optional[str] = None) -> Table:
        tbl = etree.Element(W_TBL)
        tblpr = etree.SubElement(tbl, qn("w", "tblPr"))
        width = etree.SubElement(tblpr, qn("w", "tblW"))
        width.set(qn("w", "w"), "0")
        width.set(qn("w", "type"), "auto")
        if style:
            tstyle = etree.SubElement(tblpr, qn("w", "tblStyle"))
            tstyle.set(qn("w", "val"), style)
        else:
            borders = etree.SubElement(tblpr, qn("w", "tblBorders"))
            for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
                el = etree.SubElement(borders, qn("w", edge))
                el.set(qn("w", "val"), "single")
                el.set(qn("w", "sz"), "4")
                el.set(qn("w", "space"), "0")
                el.set(qn("w", "color"), "auto")
        grid = etree.SubElement(tbl, qn("w", "tblGrid"))
        for _ in range(cols):
            col = etree.SubElement(grid, qn("w", "gridCol"))
            col.set(qn("w", "w"), "2400")
        for _ in range(rows):
            tr = etree.SubElement(tbl, W_TR)
            for _ in range(cols):
                tc = etree.SubElement(tr, W_TC)
                tcpr = etree.SubElement(tc, qn("w", "tcPr"))
                tcw = etree.SubElement(tcpr, qn("w", "tcW"))
                tcw.set(qn("w", "w"), "2400")
                tcw.set(qn("w", "type"), "dxa")
                etree.SubElement(tc, W_P)
        self._body.insert(self._insert_index(), tbl)
        self.part.mark_dirty()
        return Table(tbl, None, self.part)

    # ---------- 输出 ----------  / output  / output

    def to_dict(self) -> Dict[str, Any]:
        return {
            "kind": "word",
            "format": "docx",
            "main_part": self.part.name,
            "core_properties": self.core_properties,
            "blocks": [b.to_dict() for b in self.blocks],
            "images": self.images,
            "part_count": len(self.package.parts),
        }

    def save(self, path) -> None:
        self.package.save(path)

    def __repr__(self) -> str:
        return "<Word %d blocks, %d parts>" % (len(self.blocks), len(self.package.parts))
