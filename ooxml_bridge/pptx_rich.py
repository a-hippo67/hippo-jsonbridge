"""PresentationML 富能力扩展：图片、公式、形状、语义 JSON 生成。  / PresentationML rich-capability extension: images, formulas, shapes, semantic JSON generation.  / PresentationML rich-capability extension: images, formulas, shapes, semantic JSON generation.

依据 Microsoft 官方文档（ISO/IEC 29500 / MS-ODRAWXML）：  / based on Microsoft's official documentation (ISO/IEC 29500 / MS-ODRAWXML):  / based on Microsoft's official documentation (ISO/IEC 29500 / MS-ODRAWXML):

* ``p:pic`` = ``nvPicPr`` + ``blipFill(a:blip r:embed)`` + ``spPr(a:xfrm)``；
  图片字节放 ``ppt/media/*``，靠 slide 的关系 ``RT["image"]`` 关联（§19.3.1.37）。  / image bytes live in ``ppt/media/*``, linked via the slide's ``RT["image"]`` relationship (§19.3.1.37).  / image bytes live in ``ppt/media/*``, linked via the slide's ``RT["image"]`` relationship (§19.3.1.37).
* PPT 公式必须包在 ``mc:AlternateContent`` 里：``mc:Choice Requires="a14"``  / * PPT formulas must be wrapped in ``mc:AlternateContent``: ``mc:Choice Requires="a14"``  / * PPT formulas must be wrapped in ``mc:AlternateContent``: ``mc:Choice Requires="a14"``
  含 ``a14:m``（内部 OMML ``m:oMath`` / ``m:oMathPara``），``mc:Fallback``  / contains ``a14:m`` (internally OMML ``m:oMath`` / ``m:oMathPara``), and ``mc:Fallback``  / contains ``a14:m`` (internally OMML ``m:oMath`` / ``m:oMathPara``), and ``mc:Fallback``
  含一个普通形状承载纯文本（MS-ODRAWXML §2.2.5 / §3.5）。  / contains a plain shape carrying the text (MS-ODRAWXML §2.2.5 / §3.5).  / contains a plain shape carrying the text (MS-ODRAWXML §2.2.5 / §3.5).
  DrawingML 里 OMML 的 ``m:r`` 用 ``a:rPr`` / ``a:t``，不是 WordprocessingML 的 w 前缀。  / in DrawingML, OMML's ``m:r`` uses ``a:rPr`` / ``a:t``, not the WordprocessingML w prefix.  / in DrawingML, OMML's ``m:r`` uses ``a:rPr`` / ``a:t``, not the WordprocessingML w prefix.

本模块不依赖 python-pptx —— 全部直接写 OOXML，保持与 ooxml-bridge 同一口径。  / this module does not depend on python-pptx — everything is written as raw OOXML, consistent with ooxml-bridge.  / this module does not depend on python-pptx — everything is written as raw OOXML, consistent with ooxml-bridge.
"""
from __future__ import annotations

import base64
import os
from typing import Any, Dict, List, Optional, Tuple

from lxml import etree

from .ns import CT, DEFAULT_TYPES, NS, RT, qn
from .opc import CONTENT_TYPES_PART, Part, Package

A = lambda t: qn("a", t)
P = lambda t: qn("p", t)
M = lambda t: qn("m", t)
A14 = lambda t: qn("a14", t)
MC = lambda t: qn("mc", t)
R = lambda t: qn("r", t)

EMU = 914400  # 1 英寸 / 1 inch


# ------------------------------------------------------------------ 工具  / utilities  / utilities

def _next_cnv_id(container: etree._Element) -> int:
    ids = []
    for cnv in container.iter(P("cNvPr")):
        try:
            ids.append(int(cnv.get("id") or 0))
        except ValueError:
            pass
    return max(ids + [1]) + 1


def _set_xfrm(sppr: etree._Element, x: int, y: int, cx: int, cy: int) -> None:
    xfrm = sppr.find(A("xfrm"))
    if xfrm is None:
        xfrm = etree.SubElement(sppr, A("xfrm"))
    for tag, attrs in (("off", {"x": str(x), "y": str(y)}),
                       ("ext", {"cx": str(cx), "cy": str(cy)})):
        el = xfrm.find(A(tag))
        if el is None:
            el = etree.SubElement(xfrm, A(tag))
        for k, v in attrs.items():
            el.set(k, v)


def _style_rpr(rpr: etree._Element, font: Optional[Dict[str, Any]] = None) -> None:
    """按 DrawingML 规范把 font 字典写进 a:rPr / a:defRPr。  / Writes a font dict into a:rPr / a:defRPr per the DrawingML spec.  / Writes a font dict into a:rPr / a:defRPr per the DrawingML spec.

    支持 name / size(磅) / bold / italic / underline / color(#RRGGBB)。  / supports name / size(pt) / bold / italic / underline / color(#RRGGBB).  / supports name / size(pt) / bold / italic / underline / color(#RRGGBB).
    """
    rpr.set("lang", "zh-CN")
    if not font:
        return
    if font.get("bold"):
        rpr.set("b", "1")
    if font.get("italic"):
        rpr.set("i", "1")
    if font.get("underline"):
        rpr.set("u", "sng")
    if font.get("size") is not None:
        rpr.set("sz", str(int(float(font["size"]) * 100)))  # 百分之一磅 / hundredths of a point
    # 关键：CT_TextCharacterProperties 的子元素顺序由 xsd:sequence 严格约束：  / key: CT_TextCharacterProperties child order is strictly constrained by xsd:sequence:  / key: CT_TextCharacterProperties child order is strictly constrained by xsd:sequence:
    #   ln → fill(solidFill/…) → effect → highlight → underline → latin → ea → cs → …
    # solidFill 必须在 latin/ea 之前，否则 PowerPoint 打开时提示"发现问题，可修复"  / solidFill must come before latin/ea, or PowerPoint reports "found a problem, repairable"  / solidFill must come before latin/ea, or PowerPoint reports "found a problem, repairable"
    # （python-pptx 校验宽松所以读回无感，Office 严格校验才暴露）。  / (python-pptx validates loosely so it reads back fine; only strict Office validation exposes it).  / (python-pptx validates loosely so it reads back fine; only strict Office validation exposes it).
    if font.get("color"):
        solid = etree.SubElement(rpr, A("solidFill"))
        clr = etree.SubElement(solid, A("srgbClr"))
        clr.set("val", str(font["color"]).lstrip("#"))
    if font.get("name"):
        latin = etree.SubElement(rpr, A("latin"))
        latin.set("typeface", str(font["name"]))
        ea = etree.SubElement(rpr, A("ea"))       # 中日韩字体 / East Asian font
        ea.set("typeface", str(font["name"]))


def _add_text(body: etree._Element, text: str,
              font: Optional[Dict[str, Any]] = None) -> None:
    """给 txBody 追加段落（保留已有段落）。\\n 拆成多段 a:p。  / Appends paragraphs to txBody (keeping existing ones). \n splits into multiple a:p.  / Appends paragraphs to txBody (keeping existing ones). \n splits into multiple a:p.

    每段都设 a:pPr/a:defRPr，使空段落与后续追加文本也继承字体。  / every paragraph gets a:pPr/a:defRPr so empty paragraphs and later text inherit the font too.  / every paragraph gets a:pPr/a:defRPr so empty paragraphs and later text inherit the font too.
    """
    lines = str(text).split("\n") if text else [""]
    for line in lines:
        p = etree.SubElement(body, A("p"))
        ppr = etree.SubElement(p, A("pPr"))
        _style_rpr(etree.SubElement(ppr, A("defRPr")), font)
        if line:
            run = etree.SubElement(p, A("r"))
            _style_rpr(etree.SubElement(run, A("rPr")), font)
            t = etree.SubElement(run, A("t"))
            t.text = line
            if line != line.strip():
                t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        end = etree.SubElement(p, A("endParaRPr"))
        _style_rpr(end, font)


# ------------------------------------------------------------------ 图片  / images  / images

def add_picture(page, source, name: str = "Picture", left: int = EMU, top: int = EMU,
                width: int = 3 * EMU, height: int = 2 * EMU,
                descr: str = "") -> Dict[str, Any]:
    """给 SlidePage 插入一张图片，返回 ``{"rid", "part", "name"}``。  / Inserts an image into a SlidePage, returning ``{"rid", "part", "name"}``.  / Inserts an image into a SlidePage, returning ``{"rid", "part", "name"}``.

    ``source`` 可以是路径、bytes、base64 data URI、URL、副文件节点  / ``source`` may be a path, bytes, base64 data URI, URL, sidecar node  / ``source`` may be a path, bytes, base64 data URI, URL, sidecar node
    （``{"$media": ...}`` 五模式）或 ``{"data": "<base64>"}`` 对象。  / (``{"$media": ...}`` five modes) or a ``{"data": "<base64>"}`` object.  / (``{"$media": ...}`` five modes) or a ``{"data": "<base64>"}`` object.
    按 §19.3.1.37 生成 p:pic，并把图片字节存进 ppt/media。  / generates p:pic per §19.3.1.37 and stores the image bytes in ppt/media.  / generates p:pic per §19.3.1.37 and stores the image bytes in ppt/media.
    """
    from .media import resolve_source
    pkg = page.presentation.package
    resolved = resolve_source(source)
    if resolved is not source:
        source = resolved                  # 副文件五模式已转 data URI（mime 正确） / sidecar five modes already converted to data URI (correct mime)
    if isinstance(source, str) and source.startswith("data:"):
        raw = base64.b64decode(source.split(",", 1)[1])
        head = source[5:].split(";", 1)[0]
        ext = head.split("/", 1)[1] if "/" in head else "png"
    elif isinstance(source, str):
        with open(source, "rb") as fh:
            raw = fh.read()
        ext = os.path.splitext(source)[1].lstrip(".").lower() or "png"
    elif isinstance(source, (bytes, bytearray)):
        raw = bytes(source)
        ext = "png"
    elif isinstance(source, dict) and "data" in source:
        raw = base64.b64decode(source["data"])
        ext = source.get("ext", "png")
    else:
        raise TypeError("不支持的图片源: %r" % type(source))
    if ext == "jpg":
        ext = "jpeg"
    ctype = DEFAULT_TYPES.get(ext, "application/octet-stream")

    # 选一个不重名的 media part  / pick a media part with a unique name  / pick a media part with a unique name
    n = 1
    while True:
        partname = "/ppt/media/image%d.%s" % (n, ext)
        if pkg.get(partname) is None:
            break
        n += 1
    part = pkg.add_part(partname, ctype, raw)
    import posixpath
    rel_target = posixpath.relpath(partname.lstrip("/"),
                                   posixpath.dirname(page.part.name.lstrip("/")) or ".")
    rid = page.part.rels.add(RT["image"], rel_target).rid

    tree = page.sp_tree
    cnv_id = _next_cnv_id(tree)
    pic = etree.SubElement(tree, P("pic"))

    nv = etree.SubElement(pic, P("nvPicPr"))
    cnv = etree.SubElement(nv, P("cNvPr"))
    cnv.set("id", str(cnv_id))
    cnv.set("name", name)
    if descr:
        cnv.set("descr", descr)
    nvpic = etree.SubElement(nv, P("cNvPicPr"))
    locks = etree.SubElement(nvpic, A("picLocks"))
    locks.set("noChangeAspect", "1")
    etree.SubElement(nv, P("nvPr"))

    blipfill = etree.SubElement(pic, P("blipFill"))
    blip = etree.SubElement(blipfill, A("blip"))
    blip.set(R("embed"), rid)
    stretch = etree.SubElement(blipfill, A("stretch"))
    etree.SubElement(stretch, A("fillRect"))

    sppr = etree.SubElement(pic, P("spPr"))
    _set_xfrm(sppr, left, top, width, height)
    geom = etree.SubElement(sppr, A("prstGeom"))
    geom.set("prst", "rect")
    etree.SubElement(geom, A("avLst"))

    page.part.mark_dirty()
    return {"rid": rid, "part": partname, "name": name, "id": cnv_id}


# ------------------------------------------------------------------ 公式  / formulas  / formulas

def omml_run(text: str, italic: bool = False) -> etree._Element:
    """构造一个 OMML ``m:r``（DrawingML 上下文：a:rPr + a:t）。 / Builds an OMML ``m:r`` (DrawingML context: a:rPr + a:t). / Builds an OMML ``m:r`` (DrawingML context: a:rPr + a:t)."""
    run = etree.Element(M("r"))
    rpr = etree.SubElement(run, A("rPr"))
    if italic:
        rpr.set("i", "1")
    t = etree.SubElement(run, A("t"))
    t.text = text
    return run


def build_omath(expr: str) -> etree._Element:
    """把类 LaTeX 的极简表达式转成 OMML ``m:oMath``。  / Converts a minimal LaTeX-like expression into OMML ``m:oMath``.  / Converts a minimal LaTeX-like expression into OMML ``m:oMath``.

    支持：``frac(a,b)``、``sqrt(x)``、``x^2``、``x_1``、``a/b``、普通文本。  / supports ``frac(a,b)``, ``sqrt(x)``, ``x^2``, ``x_1``, ``a/b``, plain text.  / supports ``frac(a,b)``, ``sqrt(x)``, ``x^2``, ``x_1``, ``a/b``, plain text.
    这不是完整 LaTeX 解析器，只覆盖常见情形；复杂公式请用 m:oMath 原始 XML。  / not a full LaTeX parser — common cases only; for complex formulas use raw m:oMath XML.  / not a full LaTeX parser — common cases only; for complex formulas use raw m:oMath XML.
    """
    import re
    omath = etree.Element(M("oMath"))
    pos = 0
    pattern = re.compile(r"(frac\(([^,]+),([^)]+)\))|(sqrt\(([^)]+)\))|([A-Za-z0-9]+)([\^_])\{?([A-Za-z0-9]+)\}?")
    for m in pattern.finditer(expr):
        if m.start() > pos:
            omath.append(omml_run(expr[pos:m.start()]))
        if m.group(1):
            f = etree.SubElement(omath, M("f"))
            num = etree.SubElement(f, M("num"))
            num.append(omml_run(m.group(2)))
            den = etree.SubElement(f, M("den"))
            den.append(omml_run(m.group(3)))
        elif m.group(4):
            rad = etree.SubElement(omath, M("rad"))
            deg = etree.SubElement(rad, M("deg"))
            etree.SubElement(deg, M("t")).text = "2"
            e = etree.SubElement(rad, M("e"))
            e.append(omml_run(m.group(4)))
        elif m.group(5):
            base, op, sup = m.group(5), m.group(6), m.group(7)
            omath.append(omml_run(base))
            target = etree.SubElement(omath, M("sSup" if op == "^" else "sSub"))
            etree.SubElement(target, M("e")).append(omml_run(""))
            etree.SubElement(target, M("sup" if op == "^" else "sub")).append(omml_run(sup))
        pos = m.end()
    if pos < len(expr):
        omath.append(omml_run(expr[pos:]))
    if len(omath) == 0:
        omath.append(omml_run(expr))
    return omath


def add_math(page, expr: str, left: int = EMU, top: int = EMU,
             width: int = 5 * EMU, height: int = EMU,
             display: bool = False) -> etree._Element:
    """给 SlidePage 插入公式（a14:m + mc:AlternateContent + Fallback）。  / Inserts a formula into a SlidePage (a14:m + mc:AlternateContent + Fallback).  / Inserts a formula into a SlidePage (a14:m + mc:AlternateContent + Fallback).

    按 MS-ODRAWXML §2.2.5：``mc:Choice Requires="a14"`` 里放 ``a14:m``，  / per MS-ODRAWXML §2.2.5: ``a14:m`` goes inside ``mc:Choice Requires="a14"``,  / per MS-ODRAWXML §2.2.5: ``a14:m`` goes inside ``mc:Choice Requires="a14"``,
    ``mc:Fallback`` 里放一个普通 ``p:sp`` 承载纯文本，供老版本 Office 显示。  / and a plain ``p:sp`` carrying the text goes inside ``mc:Fallback`` for older Office versions.  / and a plain ``p:sp`` carrying the text goes inside ``mc:Fallback`` for older Office versions.
    """
    tree = page.sp_tree
    cnv_id = _next_cnv_id(tree)
    # 关键：mc:Choice Requires="a14" 里的前缀必须在作用域内声明，  / key: prefixes used inside mc:Choice Requires="a14" must be declared in scope,  / key: prefixes used inside mc:Choice Requires="a14" must be declared in scope,
    # 否则 Office 会忽略整个 Choice（lxml 默认生成 ns0/ns1 前缀 → 公式丢失）。  / or Office ignores the whole Choice (lxml's default ns0/ns1 prefixes -> formula lost).  / or Office ignores the whole Choice (lxml's default ns0/ns1 prefixes -> formula lost).
    alt = etree.SubElement(tree, MC("AlternateContent"),
                           nsmap={"mc": NS["mc"], "a14": NS["a14"], "m": NS["m"]})
    choice = etree.SubElement(alt, MC("Choice"))
    choice.set("Requires", "a14")

    math = etree.SubElement(choice, A14("m"))
    if display:
        para = etree.SubElement(math, M("oMathPara"))
        omath = etree.SubElement(para, M("oMath"))
    else:
        omath = math
    # 把 build_omath 的子元素搬进来  / move build_omath's children in  / move build_omath's children in
    for child in list(build_omath(expr)):
        omath.append(child)

    fallback = etree.SubElement(alt, MC("Fallback"))
    sp = etree.SubElement(fallback, P("sp"))
    nv = etree.SubElement(sp, P("nvSpPr"))
    cnv = etree.SubElement(nv, P("cNvPr"))
    cnv.set("id", str(cnv_id))
    cnv.set("name", "Equation")
    etree.SubElement(nv, P("cNvSpPr"))
    etree.SubElement(nv, P("nvPr"))
    sppr = etree.SubElement(sp, P("spPr"))
    _set_xfrm(sppr, left, top, width, height)
    geom = etree.SubElement(sppr, A("prstGeom"))
    geom.set("prst", "rect")
    etree.SubElement(geom, A("avLst"))
    body = etree.SubElement(sp, P("txBody"))
    bpr = etree.SubElement(body, A("bodyPr"))
    bpr.set("wrap", "square")
    etree.SubElement(body, A("lstStyle"))
    _add_text(body, expr)

    page.part.mark_dirty()
    return alt


# ------------------------------------------------------------------ 形状  / shapes  / shapes

_PRESET = {"rect": "rect", "rounded": "roundRect", "ellipse": "ellipse",
           "triangle": "triangle", "diamond": "diamond", "arrow": "rightArrow",
           "star": "star5", "hexagon": "hexagon", "line": "line",
           # 常见别名（PowerPoint / python-pptx / 直觉写法）  / common aliases (PowerPoint / python-pptx / intuitive spellings)  / common aliases (PowerPoint / python-pptx / intuitive spellings)
           "roundrect": "roundRect", "round_rect": "roundRect",
           "circle": "ellipse", "oval": "ellipse",
           "rightarrow": "rightArrow", "right_arrow": "rightArrow",
           "leftarrow": "leftArrow", "uparrow": "upArrow", "downarrow": "downArrow",
           "star5": "star5", "hex": "hexagon"}


def add_shape(page, kind: str = "rect", text: str = "", left: int = EMU, top: int = EMU,
              width: int = 2 * EMU, height: int = EMU,
              fill: Optional[str] = None, line: Optional[str] = None,
              font: Optional[Dict[str, Any]] = None) -> etree._Element:
    """加一个自选图形（p:sp + a:prstGeom），支持填充/线条颜色（6 位 hex）。 / Adds a preset shape (p:sp + a:prstGeom) with fill/line colors (6-digit hex). / Adds a preset shape (p:sp + a:prstGeom) with fill/line colors (6-digit hex)."""
    tree = page.sp_tree
    cnv_id = _next_cnv_id(tree)
    sp = etree.SubElement(tree, P("sp"))
    nv = etree.SubElement(sp, P("nvSpPr"))
    cnv = etree.SubElement(nv, P("cNvPr"))
    cnv.set("id", str(cnv_id))
    cnv.set("name", "%s %d" % (kind.capitalize(), cnv_id))
    etree.SubElement(nv, P("cNvSpPr"))
    etree.SubElement(nv, P("nvPr"))
    sppr = etree.SubElement(sp, P("spPr"))
    _set_xfrm(sppr, left, top, width, height)
    geom = etree.SubElement(sppr, A("prstGeom"))
    geom.set("prst", _PRESET.get(str(kind).lower(), _PRESET.get(kind, "rect")))
    etree.SubElement(geom, A("avLst"))
    if fill:
        solid = etree.SubElement(sppr, A("solidFill"))
        clr = etree.SubElement(solid, A("srgbClr"))
        clr.set("val", fill.lstrip("#"))
    if line:
        ln = etree.SubElement(sppr, A("ln"))
        if str(line).lower() in ("none", "false", "transparent", "0"):
            etree.SubElement(ln, A("noFill"))
        else:
            solid = etree.SubElement(ln, A("solidFill"))
            clr = etree.SubElement(solid, A("srgbClr"))
            clr.set("val", str(line).lstrip("#")[:6])
    body = etree.SubElement(sp, P("txBody"))
    bpr = etree.SubElement(body, A("bodyPr"))
    bpr.set("wrap", "square")
    etree.SubElement(body, A("lstStyle"))
    _add_text(body, text, font)
    page.part.mark_dirty()
    return sp


# ------------------------------------------------------------------ 语义 JSON -> pptx  / semantic JSON -> pptx  / semantic JSON -> pptx

_SKELETON = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:presentation xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst><p:sldIdLst/><p:sldSz cx="12192000" cy="6858000"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>"""

_SLIDE_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr></p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>"""

_MASTER_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sldMaster xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr></p:spTree></p:cSld><p:clrMap accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink" bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2"/><p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst><p:txStyles><p:titleStyle/><p:bodyStyle/><p:otherStyle/></p:txStyles></p:sldMaster>"""

_LAYOUT_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sldLayout xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" type="blank" preserve="1"><p:cSld name="Blank"><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr></p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>"""

def _load_theme() -> bytes:
    """读取合规的完整主题模板（fontScheme 含 ea/cs、fmtScheme 四列表各 3 项）。  / Loads a compliant full theme template (fontScheme with ea/cs; fmtScheme with 3 items in each of its four lists).  / Loads a compliant full theme template (fontScheme with ea/cs; fmtScheme with 3 items in each of its four lists).

    之前硬编码的极简主题 fmtScheme 四个列表为空、fontScheme 缺 ea/cs，  / the previously hardcoded minimal theme had empty fmtScheme lists and a fontScheme missing ea/cs;  / the previously hardcoded minimal theme had empty fmtScheme lists and a fontScheme missing ea/cs;
    PowerPoint 打开时判定为损坏并提示"可修复"。改用随包附带的完整主题。  / PowerPoint judged it corrupt with a "repairable" hint. Switched to the full theme shipped with the package.  / PowerPoint judged it corrupt with a "repairable" hint. Switched to the full theme shipped with the package.
    """
    import os
    path = os.path.join(os.path.dirname(__file__), "theme_default.xml")
    with open(path, "rb") as fh:
        return fh.read()


def build_presentation_skeleton(pkg: Package) -> None:
    """向空包写入最小可用的 theme/master/layout/presentation 骨架。 / Writes a minimal working theme/master/layout/presentation skeleton into an empty package. / Writes a minimal working theme/master/layout/presentation skeleton into an empty package."""
    pkg.defaults.update({"rels": CT["rels"], "xml": CT["xml"],
                         "png": DEFAULT_TYPES["png"], "jpeg": DEFAULT_TYPES["jpeg"],
                         "jpg": DEFAULT_TYPES["jpg"]})
    pkg.add_part("/ppt/presentation.xml", CT["pptx.main"], _SKELETON.encode("utf-8"))
    master = pkg.add_part("/ppt/slideMasters/slideMaster1.xml",
                          CT["slideMaster"], _MASTER_XML.encode("utf-8"))
    layout = pkg.add_part("/ppt/slideLayouts/slideLayout1.xml",
                          CT["slideLayout"], _LAYOUT_XML.encode("utf-8"))
    pkg.add_part("/ppt/theme/theme1.xml", CT["theme"], _load_theme())
    pres = pkg.part("/ppt/presentation.xml")
    pres.rels.add(RT["slideMaster"], "slideMasters/slideMaster1.xml")
    master.rels.add(RT["slideLayout"], "../slideLayouts/slideLayout1.xml")
    master.rels.add(RT["theme"], "../theme/theme1.xml")
    layout.rels.add(RT["slideMaster"], "../slideMasters/slideMaster1.xml")
    pkg.rels.add(RT["officeDocument"], "ppt/presentation.xml")
    pkg.add_part("/docProps/core.xml", CT["core"],
                 b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                 b'<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
                 b'xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:creator>jsontool</dc:creator></cp:coreProperties>')
    pkg.add_part("/docProps/app.xml", CT["app"],
                 b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                 b'<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"><Application>jsontool</Application></Properties>')
    pkg.rels.add(RT["coreProperties"], "docProps/core.xml")
    pkg.rels.add(RT["extendedProperties"], "docProps/app.xml")


def build_from_semantic(data: Dict[str, Any]) -> Package:
    """从语义 JSON 生成一份 pptx 包（不再拒绝！）。  / Generates a pptx package from semantic JSON (no more refusing!).  / Generates a pptx package from semantic JSON (no more refusing!).

    语义格式::  / Semantic format::  / Semantic format::

        {"kind": "slide", "size": {"width": 13.33, "height": 7.5},
         "slides": [
           {"title": "...",
            "shapes": [
              {"type": "textbox", "text": "...", "x": 1, "y": 1, "w": 4, "h": 1},
              {"type": "shape", "kind": "rect", "text": "...", "fill": "5B9BD5"},
              {"type": "picture", "data": "<base64>", "ext": "png", "x":..},
              {"type": "math", "expr": "frac(a,b)", "x":..}
            ]}
         ]}
    """
    from .model.slide import Slide as SlideModel
    pkg = Package()
    build_presentation_skeleton(pkg)
    from .opc import XML_DECL
    pres = pkg.part("/ppt/presentation.xml")
    size = data.get("size") or {}
    if size.get("width"):
        sz = pres.root.find(P("sldSz"))
        if sz is not None:
            sz.set("cx", str(int(float(size["width"]) * EMU)))
    if size.get("height"):
        sz = pres.root.find(P("sldSz"))
        if sz is not None:
            sz.set("cy", str(int(float(size["height"]) * EMU)))
    pres.mark_dirty()

    def _emu(value, default: float) -> int:
        """坐标单位自适应：>=1000 视为 EMU（原生单位），否则按英寸。  / Coordinate-unit auto-detection: >=1000 means EMU (native units), otherwise inches.  / Coordinate-unit auto-detection: >=1000 means EMU (native units), otherwise inches.

        1 英寸 = 914400 EMU；13.33 英寸 = 12192000 EMU。  / 1 inch = 914400 EMU; 13.33 inches = 12192000 EMU.  / 1 inch = 914400 EMU; 13.33 inches = 12192000 EMU.
        超过 1000 的数值不可能是合理的英寸位置，故判为 EMU。  / a value over 1000 cannot be a sensible inch position, hence EMU.  / a value over 1000 cannot be a sensible inch position, hence EMU.
        """
        v = float(value if value is not None else default)
        return int(v) if abs(v) >= 1000 else int(v * EMU)

    model = SlideModel(pkg)
    for spec in data.get("slides") or []:
        page = model.add_slide(blank=True)
        bg = spec.get("background")
        if bg:
            c_sld = page.part.root.find(P("cSld"))
            bg_el = etree.Element(P("bg"))
            bg_pr = etree.SubElement(bg_el, P("bgPr"))
            solid = etree.SubElement(bg_pr, A("solidFill"))
            etree.SubElement(solid, A("srgbClr")).set(
                "val", str(bg).lstrip("#")[:6])
            etree.SubElement(bg_pr, A("effectLst"))
            c_sld.insert(0, bg_el)          # p:bg 必须早于 p:spTree / p:bg must precede p:spTree
            page.part.mark_dirty()
        title = spec.get("title")
        if title:
            page.add_textbox(title, left=EMU, top=EMU // 2,
                             width=11 * EMU, height=EMU)

        for sh in spec.get("shapes") or []:
            typ = sh.get("type", "textbox")
            x = _emu(sh.get("x"), 1)
            y = _emu(sh.get("y"), 1)
            w = _emu(sh.get("w"), 3)
            h = _emu(sh.get("h"), 1)
            font = sh.get("font")
            if typ == "textbox":
                page.add_textbox(sh.get("text", ""), x, y, w, h, font=font)
            elif typ == "shape":
                # 同时兼容 kind / shape 两种字段名  / accept both field names kind / shape  / accept both field names kind / shape
                kind = sh.get("kind") or sh.get("shape") or "rect"
                add_shape(page, kind, sh.get("text", ""), x, y, w, h,
                          sh.get("fill"), sh.get("line"), font=font)
            elif typ == "picture":
                add_picture(page, sh, name=sh.get("name", "Picture"),
                            left=x, top=y, width=w, height=h)
            elif typ == "math":
                add_math(page, sh.get("expr", ""), x, y, w, h,
                         display=bool(sh.get("display")))
            elif typ == "table":
                rows = sh.get("rows") or []
                if rows:
                    ncols = max(len(r) for r in rows)
                    page.add_table(len(rows), ncols, rows, x, y, w, h)
            else:
                raise ValueError("不认识的 shape 类型 %r" % typ)
    return pkg
