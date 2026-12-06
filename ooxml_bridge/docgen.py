"""从语义 JSON 生成全新的 .docx / .xlsx。  / Generate brand-new .docx / .xlsx from semantic JSON.  / Generate brand-new .docx / .xlsx from semantic JSON.

这是"反转换"的语义分支：手里只有一份描述（标题、段落、表格、单元格），  / this is the semantic branch of "reverse conversion": with nothing but a description (titles, paragraphs, tables, cells),  / this is the semantic branch of "reverse conversion": with nothing but a description (titles, paragraphs, tables, cells),
没有任何模板，也能产出一个结构完整、Office 打得开的包。  / and no template at all, it produces a well-structured package Office can open.  / and no template at all, it produces a well-structured package Office can open.

骨架里的 styles.xml 是手写的精简版 —— Word 只要求样式表合法，不要求它长得像  / the skeleton's styles.xml is a hand-written minimal version — Word only requires a valid stylesheet, not one resembling  / the skeleton's styles.xml is a hand-written minimal version — Word only requires a valid stylesheet, not one resembling
微软模板。Excel 同理，但 schema 顺序极严（fonts/fills/borders/cellXfs ...），  / Microsoft's template. Same for Excel, but its schema order is strict (fonts/fills/borders/cellXfs ...);  / Microsoft's template. Same for Excel, but its schema order is strict (fonts/fills/borders/cellXfs ...);
顺序错了 openpyxl 直接拒读。  / a wrong order makes openpyxl refuse to read it outright.  / a wrong order makes openpyxl refuse to read it outright.
"""
from __future__ import annotations

import base64
from typing import Any, Dict, List, Optional

from lxml import etree

from .errors import JsonSchemaError, UnsupportedFormat
from .ns import CT, NS, RT, qn
from .opc import CONTENT_TYPES_PART, Part, Package

A = lambda tag: qn("a", tag)
P = lambda tag: qn("p", tag)
W = lambda tag: qn("w", tag)
X = lambda tag: qn("x", tag)


def _new_package() -> Package:
    pkg = Package()
    pkg.defaults.update({"rels": CT["rels"], "xml": CT["xml"],
                         "png": "image/png", "jpeg": "image/jpeg", "jpg": "image/jpeg"})
    pkg._ct_dirty = True
    return pkg


def _xml(root: etree._Element) -> bytes:
    from .opc import XML_DECL
    return XML_DECL + etree.tostring(root, encoding="UTF-8", xml_declaration=False)


def _add_doc_props(pkg: Package, title: str = "", creator: str = "ooxml-bridge") -> None:
    core = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\r\n'
        '<cp:coreProperties '
        'xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:dcterms="http://purl.org/dc/terms/" '
        'xmlns:dcmitype="http://purl.org/dc/dcmitype/" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        "<dc:creator>%s</dc:creator><dc:title>%s</dc:title>"
        '<cp:lastModifiedBy>%s</cp:lastModifiedBy>'
        "</cp:coreProperties>"
    ) % (_esc(creator), _esc(title), _esc(creator))
    pkg.add_part("/docProps/core.xml", CT["core"], core.encode("utf-8"))
    app = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\r\n'
        '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
        "<Application>ooxml-bridge</Application></Properties>"
    )
    pkg.add_part("/docProps/app.xml", CT["app"], app.encode("utf-8"))
    pkg.rels.add(RT["coreProperties"], "docProps/core.xml")
    pkg.rels.add(RT["extendedProperties"], "docProps/app.xml")


def _esc(text: str) -> str:
    return (str(text).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


# ------------------------------------------------------------------ Word

_W_STYLES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:docDefaults>
    <w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:eastAsia="宋体" w:cs="Times New Roman"/>
      <w:sz w:val="22"/><w:szCs w:val="22"/></w:rPr></w:rPrDefault>
    <w:pPrDefault><w:pPr><w:spacing w:after="160" w:line="259" w:lineRule="auto"/></w:pPr></w:pPrDefault>
  </w:docDefaults>
  <w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>
  <w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/>
    <w:next w:val="Normal"/><w:qFormat/><w:pPr><w:keepNext/><w:spacing w:before="240" w:after="120"/><w:outlineLvl w:val="0"/></w:pPr>
    <w:rPr><w:b/><w:sz w:val="40"/><w:szCs w:val="40"/></w:rPr></w:style>
  <w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/><w:basedOn w:val="Normal"/>
    <w:next w:val="Normal"/><w:qFormat/><w:pPr><w:keepNext/><w:spacing w:before="200" w:after="100"/><w:outlineLvl w:val="1"/></w:pPr>
    <w:rPr><w:b/><w:sz w:val="32"/><w:szCs w:val="32"/></w:rPr></w:style>
  <w:style w:type="paragraph" w:styleId="Heading3"><w:name w:val="heading 3"/><w:basedOn w:val="Normal"/>
    <w:next w:val="Normal"/><w:qFormat/><w:pPr><w:keepNext/><w:spacing w:before="160" w:after="80"/><w:outlineLvl w:val="2"/></w:pPr>
    <w:rPr><w:b/><w:sz w:val="26"/><w:szCs w:val="26"/></w:rPr></w:style>
  <w:style w:type="paragraph" w:styleId="ListBullet"><w:name w:val="List Bullet"/><w:basedOn w:val="Normal"/>
    <w:qFormat/><w:pPr><w:numPr><w:numId w:val="1"/></w:numPr><w:ind w:left="720"/></w:pPr></w:style>
  <w:style w:type="table" w:styleId="TableGrid"><w:name w:val="Table Grid"/>
    <w:tblPr><w:tblBorders>
      <w:top w:val="single" w:sz="4" w:space="0" w:color="auto"/>
      <w:left w:val="single" w:sz="4" w:space="0" w:color="auto"/>
      <w:bottom w:val="single" w:sz="4" w:space="0" w:color="auto"/>
      <w:right w:val="single" w:sz="4" w:space="0" w:color="auto"/>
      <w:insideH w:val="single" w:sz="4" w:space="0" w:color="auto"/>
      <w:insideV w:val="single" w:sz="4" w:space="0" w:color="auto"/>
    </w:tblBorders></w:tblPr></w:style>
</w:styles>
"""

_W_NUMBERING = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:numbering xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:abstractNum w:abstractNumId="0">
    <w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:lvlText w:val="•"/>
      <w:lvlJc w:val="left"/><w:pPr><w:ind w:left="720" w:hanging="360"/></w:pPr></w:lvl>
  </w:abstractNum>
  <w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>
</w:numbering>
"""

_W_SECTPR = (
    '<w:sectPr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
    '<w:pgSz w:w="11906" w:h="16838"/>'
    '<w:pgMar w:top="1440" w:right="1800" w:bottom="1440" w:left="1800" '
    'w:header="851" w:footer="992" w:gutter="0"/></w:sectPr>'
)


def _w_run(parent: etree._Element, spec: Dict[str, Any]) -> None:
    r = etree.SubElement(parent, W("r"))
    rpr = None
    if spec.get("bold") or spec.get("italic") or spec.get("size") or spec.get("font"):
        rpr = etree.SubElement(r, W("rPr"))
        if spec.get("font"):
            fonts = etree.SubElement(rpr, W("rFonts"))
            for attr in ("ascii", "hAnsi", "eastAsia", "cs"):
                fonts.set(W(attr), spec["font"])
        if spec.get("bold"):
            etree.SubElement(rpr, W("b"))
        if spec.get("italic"):
            etree.SubElement(rpr, W("i"))
        if spec.get("size"):
            sz = etree.SubElement(rpr, W("sz"))
            sz.set(W("val"), str(int(round(float(spec["size"]) * 2))))
    text = spec.get("text", "")
    first = True
    for line in str(text).split("\n"):
        if not first:
            etree.SubElement(r, W("br"))
        first = False
        t = etree.SubElement(r, W("t"))
        t.text = line
        t.set(qn("xml", "space"), "preserve")


#: docgen 内置样式表的 styleId 集合；"Heading 1" 这类带空格写法归一到 "Heading1"  / styleId set of docgen's builtin stylesheet; "Heading 1"-style spellings normalize to "Heading1"  / styleId set of docgen's builtin stylesheet; "Heading 1"-style spellings normalize to "Heading1"
_KNOWN_STYLE_IDS = frozenset(("Normal", "Heading1", "Heading2", "Heading3",
                              "ListBullet", "TableGrid"))


def _norm_style_id(style: str) -> str:
    if style in _KNOWN_STYLE_IDS:
        return style
    collapsed = style.replace(" ", "")
    if collapsed in _KNOWN_STYLE_IDS:
        return collapsed
    return style


def _w_paragraph(parent: etree._Element, spec: Dict[str, Any]) -> None:
    p = etree.SubElement(parent, W("p"))
    if spec.get("style") or spec.get("alignment"):
        ppr = etree.SubElement(p, W("pPr"))
        if spec.get("style"):
            st = etree.SubElement(ppr, W("pStyle"))
            st.set(W("val"), _norm_style_id(spec["style"]))
        if spec.get("alignment"):
            jc = etree.SubElement(ppr, W("jc"))
            jc.set(W("val"), spec["alignment"])
    runs = spec.get("runs")
    if runs:
        for run_spec in runs:
            _w_run(p, run_spec)
    elif spec.get("text") is not None:
        _w_run(p, {"text": spec["text"]})


def _w_table(parent: etree._Element, spec: Dict[str, Any]) -> None:
    rows: List[List[str]] = spec.get("rows") or []
    ncols = max((len(r) for r in rows), default=1)
    tbl = etree.SubElement(parent, W("tbl"))
    tblpr = etree.SubElement(tbl, W("tblPr"))
    width = etree.SubElement(tblpr, W("tblW"))
    width.set(W("w"), "0")
    width.set(W("type"), "auto")
    borders = etree.SubElement(tblpr, W("tblBorders"))
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = etree.SubElement(borders, W(edge))
        el.set(W("val"), "single")
        el.set(W("sz"), "4")
        el.set(W("space"), "0")
        el.set(W("color"), "auto")
    grid = etree.SubElement(tbl, W("tblGrid"))
    for _ in range(ncols):
        col = etree.SubElement(grid, W("gridCol"))
        col.set(W("w"), "2400")
    for row in rows:
        tr = etree.SubElement(tbl, W("tr"))
        for i in range(ncols):
            tc = etree.SubElement(tr, W("tc"))
            tcpr = etree.SubElement(tc, W("tcPr"))
            tcw = etree.SubElement(tcpr, W("tcW"))
            tcw.set(W("w"), "2400")
            tcw.set(W("type"), "dxa")
            value = row[i] if i < len(row) else ""
            if isinstance(value, dict):
                value = value.get("text", "")
            _w_paragraph(tc, {"text": value})


def build_word(data: Dict[str, Any]) -> Package:
    blocks = data.get("blocks")
    if blocks is None:
        raise JsonSchemaError("word JSON 缺少 blocks")
    pkg = _new_package()

    root = etree.Element(W("document"), nsmap={"w": NS["w"], "r": NS["r"]})
    body = etree.SubElement(root, W("body"))
    # 先建主文档 part：图片块要在循环里挂关系，必须在 add_part 之后才有 rels  / create the main document part first: image blocks attach relationships in the loop, and rels only exist after add_part  / create the main document part first: image blocks attach relationships in the loop, and rels only exist after add_part
    main_part = pkg.add_part("/word/document.xml", CT["docx.main"], b"")
    for spec in blocks:
        kind = spec.get("type")
        if kind in ("paragraph", None):
            _w_paragraph(body, spec)
        elif kind == "table":
            _w_table(body, spec)
        elif kind in ("picture", "image"):
            from .word_rich import insert_picture
            insert_picture(pkg, body, spec, main_part=main_part)
        elif kind in ("math", "formula"):
            from .word_rich import build_omath
            p = etree.SubElement(body, W("p"))
            p.append(build_omath(spec.get("expr") or spec.get("text", "")))
        else:
            raise JsonSchemaError("不认识的块类型: %r" % kind)
    body.append(etree.fromstring(_W_SECTPR))

    main_part.set_bytes(_xml(root))
    pkg.add_part("/word/styles.xml", CT["w.styles"], _W_STYLES.encode("utf-8"))
    pkg.add_part("/word/numbering.xml", CT["numbering"], _W_NUMBERING.encode("utf-8"))

    rels = pkg.part("/word/document.xml").rels
    rels.add(RT["styles"], "styles.xml")
    rels.add(RT["numbering"], "numbering.xml")

    pkg.rels.add(RT["officeDocument"], "word/document.xml")
    _add_doc_props(pkg, data.get("title", ""))
    return pkg


# ------------------------------------------------------------------ Excel

_X_STYLES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <fonts count="1"><font><sz val="11"/><name val="Calibri"/><family val="2"/></font></fonts>
  <fills count="2">
    <fill><patternFill patternType="none"/></fill>
    <fill><patternFill patternType="gray125"/></fill>
  </fills>
  <borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>
  <cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
  <cellXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/></cellXfs>
  <cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
</styleSheet>
"""


def _col_letters(n: int) -> str:
    out = ""
    while n > 0:
        n, rem = divmod(n - 1, 26)
        out = chr(65 + rem) + out
    return out


def _cell_values(row: Any) -> List[Any]:
    if isinstance(row, dict):
        row = row.get("cells") or row.get("values") or []
    values = []
    for item in row:
        if isinstance(item, dict):
            values.append(item.get("value"))
        else:
            values.append(item)
    return values


def build_sheet(data: Dict[str, Any]) -> Package:
    sheets_spec = data.get("sheets")
    if not sheets_spec:
        raise JsonSchemaError("xlsx JSON 缺少 sheets")

    pkg = _new_package()
    sst: List[str] = []
    sst_index: Dict[str, int] = {}
    sheet_parts: List[str] = []

    def ss_index(text: str) -> int:
        if text not in sst_index:
            sst_index[text] = len(sst)
            sst.append(text)
        return sst_index[text]

    for idx, spec in enumerate(sheets_spec, start=1):
        name = spec.get("name") or "Sheet%d" % idx
        partname = "/xl/worksheets/sheet%d.xml" % idx
        root = etree.Element(X("worksheet"), nsmap={None: NS["x"]})
        rows_spec = spec.get("rows") or []
        max_col = max((len(_cell_values(r)) for r in rows_spec), default=1)
        dim = etree.SubElement(root, X("dimension"))
        dim.set("ref", "A1:%s%d" % (_col_letters(max(1, max_col)), max(1, len(rows_spec))))
        sheet_data = etree.SubElement(root, X("sheetData"))
        for r_idx, row in enumerate(rows_spec, start=1):
            values = _cell_values(row)
            if not any(v is not None for v in values):
                continue
            row_el = etree.SubElement(sheet_data, X("row"))
            row_el.set("r", str(r_idx))
            for c_idx, value in enumerate(values, start=1):
                if value is None:
                    continue
                c = etree.SubElement(row_el, X("c"))
                c.set("r", "%s%d" % (_col_letters(c_idx), r_idx))
                if isinstance(value, bool):
                    c.set("t", "b")
                    etree.SubElement(c, X("v")).text = "1" if value else "0"
                elif isinstance(value, (int, float)):
                    etree.SubElement(c, X("v")).text = repr(value)
                elif isinstance(value, str) and value.startswith("="):
                    f = etree.SubElement(c, X("f"))
                    f.text = value[1:]
                else:
                    c.set("t", "s")
                    etree.SubElement(c, X("v")).text = str(ss_index(str(value)))
        pkg.add_part(partname, CT["worksheet"], _xml(root))
        sheet_parts.append(partname)

    # workbook.xml
    wb = etree.Element(X("workbook"), nsmap={None: NS["x"], "r": NS["r"]})
    sheets_el = etree.SubElement(wb, X("sheets"))
    for i, (spec, partname) in enumerate(zip(sheets_spec, sheet_parts), start=1):
        el = etree.SubElement(sheets_el, X("sheet"))
        el.set("name", spec.get("name") or "Sheet%d" % i)
        el.set("sheetId", str(i))
        el.set(qn("r", "id"), "rId%d" % i)
    pkg.add_part("/xl/workbook.xml", CT["xlsx.main"], _xml(wb))

    wb_rels = pkg.part("/xl/workbook.xml").rels
    for i, partname in enumerate(sheet_parts, start=1):
        wb_rels.add(RT["worksheet"], "worksheets/" + partname.rsplit("/", 1)[-1],
                    rid="rId%d" % i)
    wb_rels.add(RT["styles"], "styles.xml")
    wb_rels.add(RT["sharedStrings"], "sharedStrings.xml")

    pkg.add_part("/xl/styles.xml", CT["styles"], _X_STYLES.encode("utf-8"))

    sst_root = etree.Element(X("sst"), nsmap={None: NS["x"]})
    sst_root.set("count", str(len(sst)))
    sst_root.set("uniqueCount", str(len(sst)))
    for text in sst:
        si = etree.SubElement(sst_root, X("si"))
        t = etree.SubElement(si, X("t"))
        t.text = text
        if text != text.strip():
            t.set(qn("xml", "space"), "preserve")
    pkg.add_part("/xl/sharedStrings.xml", CT["sharedStrings"], _xml(sst_root))

    pkg.rels.add(RT["officeDocument"], "xl/workbook.xml")
    _add_doc_props(pkg, data.get("title", ""))
    return pkg


# ------------------------------------------------------------------ 入口  / entry  / entry

def build_from_semantic(data: Dict[str, Any]) -> Package:
    kind = data.get("kind") or data.get("format")
    if kind in ("word", "docx"):
        return build_word(data)
    if kind in ("sheet", "xlsx", "workbook"):
        return build_sheet(data)
    if kind in ("slide", "pptx"):
        from .pptx_rich import build_from_semantic as build_pptx
        return build_pptx(data)
    raise JsonSchemaError("JSON 里没有可识别的 kind: %r" % kind)
