"""SpreadsheetML 语义对象：Sheet(工作簿) / Worksheet / Cell / SharedStrings。  / SpreadsheetML semantic objects: Sheet (workbook) / Worksheet / Cell / SharedStrings.  / SpreadsheetML semantic objects: Sheet (workbook) / Worksheet / Cell / SharedStrings.

Excel 有三处坑，这里都正面处理了：  / Excel has three traps; all handled head-on here:  / Excel has three traps; all handled head-on here:

1. 共享字符串 —— 单元格里存的常常不是文本，而是 ``sst`` 的下标；写文本时要维护  / 1. Shared strings — a cell often stores not text but an index into ``sst``; writing text must maintain  / 1. Shared strings — a cell often stores not text but an index into ``sst``; writing text must maintain
   索引池并更新 ``count/uniqueCount``，否则 Excel 会报"内容有问题"。  / the index pool and update ``count/uniqueCount``, or Excel complains "content has problems".  / the index pool and update ``count/uniqueCount``, or Excel complains "content has problems".
2. 行/列顺序 —— ``sheetData`` 必须按行列升序，随便 append 会生成非法 XML。  / 2. Row/column order — ``sheetData`` must be ascending by row/column; careless append produces invalid XML.  / 2. Row/column order — ``sheetData`` must be ascending by row/column; careless append produces invalid XML.
3. 日期 —— 日期就是个数字，得看单元格样式里的 numFmt 才能还原成年月日。  / 3. Dates — a date is just a number; only the cell style's numFmt tells how to render it as year-month-day.  / 3. Dates — a date is just a number; only the cell style's numFmt tells how to render it as year-month-day.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any, Dict, Iterable, Iterator, List, Optional, Tuple

from lxml import etree

from ..ns import CT, NS, RT, qn
from ..opc import Part
from .base import Node

X = lambda tag: qn("x", tag)

_REF_RE = re.compile(r"^\$?([A-Za-z]{1,3})\$?(\d+)$")

#: Excel 内置的日期/时间 numFmtId  / Excel builtin date/time numFmtIds  / Excel builtin date/time numFmtIds
_BUILTIN_DATE_IDS = set(range(14, 23)) | set(range(27, 37)) | set(range(45, 48)) | set(range(50, 59))


# ------------------------------------------------------------------ 行列换算  / row/column conversion  / row/column conversion

def col_to_num(letters: str) -> int:
    n = 0
    for ch in letters.upper():
        n = n * 26 + (ord(ch) - 64)
    return n


def num_to_col(n: int) -> str:
    out = ""
    while n > 0:
        n, rem = divmod(n - 1, 26)
        out = chr(65 + rem) + out
    return out


def parse_ref(ref: str) -> Tuple[int, int]:
    """``"B3"`` -> ``(3, 2)``（行, 列，均从 1 开始）。 / ``"B3"`` -> ``(3, 2)`` (row, column; both 1-based). / ``"B3"`` -> ``(3, 2)`` (row, column; both 1-based)."""
    match = _REF_RE.match(ref.strip())
    if not match:
        raise ValueError("非法单元格引用: %r" % ref)
    return int(match.group(2)), col_to_num(match.group(1))


def make_ref(row: int, col: int) -> str:
    return "%s%d" % (num_to_col(col), row)


def serial_to_datetime(value: float) -> datetime:
    """Excel 1900 日期系统序列号 -> datetime。  / Excel 1900 date-system serial number -> datetime.  / Excel 1900 date-system serial number -> datetime.

    先四舍五入到秒：序列号是浮点数，``09:30`` 这类整点时间直接乘会跑出  / round to seconds first: serials are floats, and whole times like ``09:30`` multiplied directly drift  / round to seconds first: serials are floats, and whole times like ``09:30`` multiplied directly drift
    1 微秒的尾巴（46319.395833333336 * 86400 = 4002299999.99...）。  / a 1-microsecond tail (46319.395833333336 * 86400 = 4002299999.99...).  / a 1-microsecond tail (46319.395833333336 * 86400 = 4002299999.99...).
    """
    base = datetime(1899, 12, 30)
    return base + timedelta(seconds=round(float(value) * 86400))


# ------------------------------------------------------------------ 共享字符串  / shared strings  / shared strings

class SharedStrings:
    """``xl/sharedStrings.xml`` 的读写门面。  / Read/write facade for ``xl/sharedStrings.xml``.  / Read/write facade for ``xl/sharedStrings.xml``.

    新增条目是**增量追加**，不重建整棵树 —— 原有富文本 run 因此不会被抹平。  / new entries are **appended incrementally**, never rebuilding the tree — existing rich-text runs therefore survive.  / new entries are **appended incrementally**, never rebuilding the tree — existing rich-text runs therefore survive.

    构造时 ``part`` 可以为 None（文件里还没有这个部件）。只有真正写字符串时  / ``part`` may be None at construction (the part does not exist in the file yet). Only when strings are actually written  / ``part`` may be None at construction (the part does not exist in the file yet). Only when strings are actually written
    才会通过 ``factory`` 建出部件，保证"只读不产生副作用"。  / is the part created through ``factory``, guaranteeing "read-only, no side effects".  / is the part created through ``factory``, guaranteeing "read-only, no side effects".
    """

    def __init__(self, part: Optional[Part], factory=None):
        self.part = part
        self._factory = factory
        self._texts: List[str] = []
        self._index: Dict[str, int] = {}
        self.root = None
        if part is not None:
            self.root = part.root
            self._parse()

    @staticmethod
    def _si_text(si: etree._Element) -> str:
        # 只取 t，跳过 rPh（拼音注音）  / take only t; skip rPh (phonetic annotations)  / take only t; skip rPh (phonetic annotations)
        parts: List[str] = []
        for el in si.iter(X("t")):
            if any(a.tag == X("rPh") for a in el.iterancestors()):
                continue
            parts.append(el.text or "")
        return "".join(parts)

    def _parse(self) -> None:
        for si in self.root.findall(X("si")):
            text = self._si_text(si)
            self._texts.append(text)
            if text not in self._index:
                self._index[text] = len(self._texts) - 1

    def __len__(self) -> int:
        return len(self._texts)

    def get(self, index: int) -> str:
        if 0 <= index < len(self._texts):
            return self._texts[index]
        return ""

    def ensure(self, text: str) -> int:
        if text in self._index:
            return self._index[text]
        if self.part is None:
            if self._factory is None:
                raise RuntimeError("sharedStrings 只读，无法写入")
            self.part = self._factory()
            self.root = self.part.root
        si = etree.SubElement(self.root, X("si"))
        t = etree.SubElement(si, X("t"))
        t.text = text
        if text != text.strip():
            t.set(qn("xml", "space"), "preserve")
        idx = len(self._texts)
        self._texts.append(text)
        self._index[text] = idx
        self.root.set("uniqueCount", str(len(self._texts)))
        try:
            self.root.set("count", str(int(self.root.get("count", len(self._texts))) + 1))
        except ValueError:
            self.root.set("count", str(len(self._texts)))
        self.part.mark_dirty()
        return idx


# ------------------------------------------------------------------ 单元格  / cells  / cells

class Cell:
    kind = "cell"

    def __init__(self, sheet: "Worksheet", element: etree._Element, row: int, col: int):
        self.sheet = sheet
        self._el = element
        self.row = row
        self.col = col

    @property
    def coordinate(self) -> str:
        return self._el.get("r") or make_ref(self.row, self.col)

    @property
    def raw(self) -> Optional[str]:
        v = self._el.find(X("v"))
        return v.text if v is not None else None

    @property
    def formula(self) -> Optional[str]:
        f = self._el.find(X("f"))
        if f is None:
            return None
        text = f.text or ""
        if f.get("t") == "shared" and not text:
            return "=" + (f.get("ref") or "")
        return "=" + text

    @property
    def data_type(self) -> str:
        t = self._el.get("t")
        if t:
            return {"s": "shared_string", "inlineStr": "string", "str": "formula_string",
                    "b": "boolean", "e": "error", "d": "date", "n": "number"}.get(t, t)
        if self.formula:
            return "number"
        return "number" if self.raw is not None else "empty"

    def _is_date_style(self) -> bool:
        style_idx = self._el.get("s")
        if style_idx is None:
            return False
        return self.sheet.workbook.is_date_style(int(style_idx))

    @property
    def value(self) -> Any:
        t = self._el.get("t")
        if t == "inlineStr":
            return "".join(el.text or "" for el in self._el.iter(X("t")))
        raw = self.raw
        if raw is None:
            return None
        if t == "s":
            try:
                return self.sheet.workbook.shared_strings.get(int(raw))
            except ValueError:
                return raw
        if t == "b":
            return raw not in ("0", "false", "FALSE")
        if t in ("str", "e", "d"):
            return raw
        # 数字：可能是日期  / number: may be a date  / number: may be a date
        try:
            num = float(raw)
        except ValueError:
            return raw
        if self._is_date_style():
            try:
                return serial_to_datetime(num).isoformat(sep=" ")
            except (OverflowError, ValueError):
                return num
        return int(num) if num.is_integer() else num

    @property
    def display(self) -> str:
        v = self.value
        return "" if v is None else str(v)

    @value.setter
    def value(self, new_value: Any) -> None:
        self.sheet.set_cell(self.coordinate, new_value)

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {"ref": self.coordinate, "value": self.value, "type": self.data_type}
        if self.formula:
            out["formula"] = self.formula
        return out

    def __repr__(self) -> str:
        return "<Cell %s=%r>" % (self.coordinate, self.value)


# ------------------------------------------------------------------ 工作表  / worksheet  / worksheet

class Worksheet:
    kind = "worksheet"

    def __init__(self, workbook: "Sheet", part: Part, title: str, index: int,
                 sheet_id: Optional[str] = None):
        self.workbook = workbook
        self.part = part
        self.title = title
        self.index = index
        self.sheet_id = sheet_id

    @property
    def root(self) -> etree._Element:
        return self.part.root

    @property
    def _sheet_data(self) -> etree._Element:
        sd = self.root.find(X("sheetData"))
        if sd is None:
            sd = etree.SubElement(self.root, X("sheetData"))
            self.part.mark_dirty()
        return sd

    # ---------- 读 ----------  / read  / read

    def rows(self) -> Iterator[Tuple[int, List[Cell]]]:
        for row_el in self._sheet_data.findall(X("row")):
            r = int(row_el.get("r")) if row_el.get("r") else 0
            cells: List[Cell] = []
            for c_el in row_el.findall(X("c")):
                ref = c_el.get("r")
                if ref:
                    _, col = parse_ref(ref)
                else:
                    col = len(cells) + 1
                cells.append(Cell(self, c_el, r, col))
            yield r, cells

    def iter_cells(self) -> Iterator[Cell]:
        for _, cells in self.rows():
            for cell in cells:
                yield cell

    def __getitem__(self, ref: str) -> Any:
        row, col = parse_ref(ref)
        el = self._find_cell(row, col)
        return Cell(self, el, row, col).value if el is not None else None

    def cell(self, ref: str) -> Cell:
        """拿单元格对象（含类型、公式、原始值）。查不到时返回一个空壳。 / Fetches a cell object (type, formula, raw value). Returns an empty shell when not found. / Fetches a cell object (type, formula, raw value). Returns an empty shell when not found."""
        row, col = parse_ref(ref)
        el = self._find_cell(row, col)
        if el is None:
            el = etree.Element(X("c"))
            el.set("r", make_ref(row, col))
        return Cell(self, el, row, col)

    def __contains__(self, ref: str) -> bool:
        row, col = parse_ref(ref)
        return self._find_cell(row, col) is not None

    @property
    def max_row(self) -> int:
        rows = [int(r.get("r")) for r in self._sheet_data.findall(X("row")) if r.get("r")]
        return max(rows) if rows else 0

    @property
    def max_column(self) -> int:
        best = 0
        for _, cells in self.rows():
            for cell in cells:
                best = max(best, cell.col)
        return best

    @property
    def dimensions(self) -> str:
        dim = self.root.find(X("dimension"))
        return dim.get("ref") if dim is not None else "A1"

    # ---------- 写 ----------  / write  / write

    def __setitem__(self, ref: str, value: Any) -> None:
        self.set_cell(ref, value)

    def set_cell(self, ref: str, value: Any) -> Optional[Cell]:
        row, col = parse_ref(ref)
        cell_el = self._find_cell(row, col)
        if cell_el is None and value is None:
            return None
        if cell_el is None:
            cell_el = self._create_cell(row, col)
        cell = Cell(self, cell_el, row, col)
        self._write_value(cell, value)
        self._update_dimension()
        return cell if value is not None else None

    def _write_value(self, cell: Cell, value: Any) -> None:
        el = cell._el
        for tag in ("v", "f", "is"):
            for item in el.findall(X(tag)):
                el.remove(item)
        el.attrib.pop("t", None)
        if value is None:
            el.getparent().remove(el)
            self.part.mark_dirty()
            return
        if isinstance(value, bool):
            el.set("t", "b")
            etree.SubElement(el, X("v")).text = "1" if value else "0"
        elif isinstance(value, (int, float)):
            etree.SubElement(el, X("v")).text = repr(value)
        elif isinstance(value, datetime):
            el.set("t", "d")
            etree.SubElement(el, X("v")).text = value.isoformat()
        elif isinstance(value, str) and value.startswith("="):
            f = etree.SubElement(el, X("f"))
            f.text = value[1:]
        else:
            text = str(value)
            idx = self.workbook.shared_strings.ensure(text)
            el.set("t", "s")
            etree.SubElement(el, X("v")).text = str(idx)
        self.part.mark_dirty()

    def append(self, values: Iterable[Any], start_row: Optional[int] = None) -> int:
        row = start_row or (self.max_row + 1)
        for i, value in enumerate(values, start=1):
            self.set_cell(make_ref(row, i), value)
        return row

    def _find_cell(self, row: int, col: int) -> Optional[etree._Element]:
        for row_el in self._sheet_data.findall(X("row")):
            r = int(row_el.get("r")) if row_el.get("r") else 0
            if r != row:
                continue
            for c_el in row_el.findall(X("c")):
                ref = c_el.get("r")
                if not ref:
                    continue
                _, c = parse_ref(ref)
                if c == col:
                    return c_el
        return None

    def _create_cell(self, row: int, col: int) -> etree._Element:
        row_el = None
        for candidate in self._sheet_data.findall(X("row")):
            r = int(candidate.get("r")) if candidate.get("r") else 0
            if r == row:
                row_el = candidate
                break
            if r > row:
                row_el = etree.Element(X("row"))
                row_el.set("r", str(row))
                candidate.addprevious(row_el)
                break
        if row_el is None:
            row_el = etree.SubElement(self._sheet_data, X("row"))
            row_el.set("r", str(row))

        cell = etree.Element(X("c"))
        cell.set("r", make_ref(row, col))
        inserted = False
        for existing in row_el.findall(X("c")):
            ref = existing.get("r")
            if ref:
                _, c = parse_ref(ref)
                if c > col:
                    existing.addprevious(cell)
                    inserted = True
                    break
        if not inserted:
            row_el.append(cell)
        self.part.mark_dirty()
        return cell

    def _update_dimension(self) -> None:
        dim = self.root.find(X("dimension"))
        if dim is None:
            return
        max_r, max_c = self.max_row, self.max_column
        if max_r and max_c:
            dim.set("ref", "A1:%s" % make_ref(max_r, max_c))

    # ---------- 输出 ----------  / output  / output

    def to_dict(self) -> Dict[str, Any]:
        rows = []
        for r, cells in self.rows():
            if not cells:
                continue
            rows.append([{"ref": c.coordinate, "value": c.value, "type": c.data_type,
                          **({"formula": c.formula} if c.formula else {})} for c in cells])
        return {"name": self.title, "index": self.index, "dimensions": self.dimensions,
                "rows": rows}

    def __repr__(self) -> str:
        return "<Worksheet %r %dx%d>" % (self.title, self.max_row, self.max_column)


# ------------------------------------------------------------------ 工作簿  / workbook  / workbook

class Sheet:
    """一份 .xlsx 的对象视图。 / An object view of a .xlsx. / An object view of a .xlsx."""

    kind = "sheet"

    def __init__(self, package):
        self.package = package
        self.part: Part = package.main_part()  # xl/workbook.xml
        self._sheets: Optional[List[Worksheet]] = None
        self._sst: Optional[SharedStrings] = None

    @classmethod
    def open(cls, src) -> "Sheet":
        from ..codec import open_document
        return open_document(src, "xlsx")

    # ---------- 结构 ----------  / structure  / structure

    @property
    def sheets(self) -> List[Worksheet]:
        if self._sheets is None:
            self._sheets = self._load_sheets()
        return self._sheets

    def _load_sheets(self) -> List[Worksheet]:
        out: List[Worksheet] = []
        lst = self.part.root.find(X("sheets"))
        if lst is None:
            return out
        for idx, el in enumerate(lst.findall(X("sheet"))):
            rid = el.get(qn("r", "id"))
            target = self.package.resolve(self.part.name, rid) if rid else None
            if target is None:
                continue
            out.append(Worksheet(self, target, el.get("name") or "Sheet%d" % (idx + 1),
                                 idx, el.get("sheetId")))
        return out

    def sheet(self, name_or_index) -> Worksheet:
        if isinstance(name_or_index, int):
            return self.sheets[name_or_index]
        for ws in self.sheets:
            if ws.title == name_or_index:
                return ws
        raise KeyError("没有工作表: %s" % name_or_index)

    def __getitem__(self, key) -> Worksheet:
        return self.sheet(key)

    @property
    def sheetnames(self) -> List[str]:
        return [ws.title for ws in self.sheets]

    # ---------- 共享字符串 ----------  / shared strings  / shared strings

    @property
    def shared_strings(self) -> SharedStrings:
        if self._sst is not None:
            return self._sst
        part = None
        for rel in self.part.rels.by_type(RT["sharedStrings"]):
            part = self.package.resolve(self.part.name, rel.rid)
            break
        self._sst = SharedStrings(part, self._create_shared_strings)
        return self._sst

    def _create_shared_strings(self) -> Part:
        part = self.package.add_part("/xl/sharedStrings.xml", CT["sharedStrings"],
                                     b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\r\n'
                                     b'<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="0" uniqueCount="0"/>')
        self.part.rels.add(RT["sharedStrings"], "sharedStrings.xml")
        return part

    # ---------- 样式（日期判定用） ----------  / styles (for date detection)  / styles (for date detection)

    def is_date_style(self, style_index: int) -> bool:
        if style_index < 0:
            return False
        styles = None
        for rel in self.part.rels.by_type(RT["styles"]):
            styles = self.package.resolve(self.part.name, rel.rid)
            break
        if styles is None:
            return False
        root = styles.root
        xfs = root.find(X("cellXfs"))
        if xfs is None:
            return False
        xf_list = xfs.findall(X("xf"))
        if style_index >= len(xf_list):
            return False
        fmt_id = xf_list[style_index].get("numFmtId")
        if fmt_id is None:
            return False
        try:
            fid = int(fmt_id)
        except ValueError:
            return False
        if fid in _BUILTIN_DATE_IDS:
            return True
        # 自定义格式  / custom format  / custom format
        for fmt in root.findall(X("numFmts") + "/" + X("numFmt")):
            if fmt.get("numFmtId") == str(fid):
                code = (fmt.get("formatCode") or "").lower()
                code = re.sub(r'"[^"]*"', "", code)
                code = re.sub(r"\[[^\]]*\]", "", code)
                return bool(re.search(r"[ymdhs]", code)) and "0.00" not in code
        return False

    # ---------- 编辑 ----------  / edit  / edit

    def add_sheet(self, title: str) -> Worksheet:
        existing = {ws.title for ws in self.sheets}
        if title in existing:
            raise ValueError("工作表已存在: %s" % title)
        n = len(self.sheets) + 1
        partname = "/xl/worksheets/sheet%d.xml" % n
        while self.package.get(partname) is not None:
            n += 1
            partname = "/xl/worksheets/sheet%d.xml" % n
        xml = (b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\r\n'
               b'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
               b'<dimension ref="A1"/><sheetData/></worksheet>')
        part = self.package.add_part(partname, CT["worksheet"], xml)
        rel = self.part.rels.add(RT["worksheet"], "worksheets/" + partname.rsplit("/", 1)[-1])

        sheets_el = self.part.root.find(X("sheets"))
        if sheets_el is None:
            sheets_el = etree.SubElement(self.part.root, X("sheets"))
        max_id = max([int(s.get("sheetId") or 0) for s in sheets_el.findall(X("sheet"))] or [0])
        el = etree.SubElement(sheets_el, X("sheet"))
        el.set("name", title)
        el.set("sheetId", str(max_id + 1))
        el.set(qn("r", "id"), rel.rid)
        self.part.mark_dirty()
        ws = Worksheet(self, part, title, len(self.sheets), str(max_id + 1))
        self._sheets = None
        return ws

    # ---------- 输出 ----------  / output  / output

    def to_dict(self) -> Dict[str, Any]:
        return {
            "kind": "sheet",
            "format": "xlsx",
            "main_part": self.part.name,
            "sheets": [ws.to_dict() for ws in self.sheets],
            "shared_strings": len(self.shared_strings),
            "part_count": len(self.package.parts),
        }

    def save(self, path) -> None:
        self.package.save(path)

    def __repr__(self) -> str:
        return "<Sheet %r %d sheets>" % (self.sheetnames, len(self.sheets))
