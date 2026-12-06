"""WordprocessingML 富能力扩展：插入图片与 OMML 公式。  / WordprocessingML rich-capability extension: image insertion and OMML formulas.  / WordprocessingML rich-capability extension: image insertion and OMML formulas.

依据 ISO/IEC 29500：  / based on ISO/IEC 29500:  / based on ISO/IEC 29500:

* 行内图片 = ``w:drawing/wp:inline/a:graphic/a:graphicData/pic:pic``，  / * inline image = ``w:drawing/wp:inline/a:graphic/a:graphicData/pic:pic``;  / * inline image = ``w:drawing/wp:inline/a:graphic/a:graphicData/pic:pic``;
  图片字节存 ``word/media/*``，靠文档关系 ``RT['image']`` 关联。  / image bytes live in ``word/media/*``, linked via the document relationship ``RT['image']``.  / image bytes live in ``word/media/*``, linked via the document relationship ``RT['image']``.
* 公式 = ``m:oMath``（可直接出现在 w:p 中），run 用 ``m:r/m:t``，  / * formula = ``m:oMath`` (may appear directly inside w:p); runs use ``m:r/m:t``,  / * formula = ``m:oMath`` (may appear directly inside w:p); runs use ``m:r/m:t``,
  上下标用 ``m:sSup/m:sSub``，分式用 ``m:f/m:num/m:den``，根式用 ``m:rad``。  / scripts use ``m:sSup/m:sSub``, fractions ``m:f/m:num/m:den``, radicals ``m:rad``.  / scripts use ``m:sSup/m:sSub``, fractions ``m:f/m:num/m:den``, radicals ``m:rad``.
"""
from __future__ import annotations

import base64
import os
from typing import Any, Dict, Optional

from lxml import etree

from .ns import DEFAULT_TYPES, NS, RT, qn
from .opc import Package

W = lambda t: qn("w", t)
M = lambda t: qn("m", t)
WP = lambda t: qn("wp", t)
A = lambda t: qn("a", t)
PIC = lambda t: qn("pic", t)
R = lambda t: qn("r", t)

EMU = 914400
EMU_PER_PT = 12700


def _size_from_image(raw: bytes) -> Optional[tuple]:
    """尽量用 Pillow 读像素尺寸，返回 (cx, cy) EMU。 / Reads pixel size via Pillow when possible; returns (cx, cy) EMU. / Reads pixel size via Pillow when possible; returns (cx, cy) EMU."""
    try:
        import io
        from PIL import Image
        img = Image.open(io.BytesIO(raw))
        # 96 dpi: 1 px = 9525 EMU
        return (int(img.width * 9525), int(img.height * 9525))
    except Exception:
        return None


def insert_picture(pkg: Package, body: etree._Element, spec: Dict[str, Any],
                   main_part=None) -> Dict[str, Any]:
    """给给定包/正文插入图片（供 docgen 的语义块使用）。  / Inserts an image into the given package/body (used by docgen's semantic blocks).  / Inserts an image into the given package/body (used by docgen's semantic blocks).

    图片源支持副文件五模式：``{"$media": ...}`` 节点 / 本地路径 / URL /  / image sources support the five sidecar modes: ``{"$media": ...}`` node / local path / URL /  / image sources support the five sidecar modes: ``{"$media": ...}`` node / local path / URL /
    data URI / 裸 base64。  / data URI / bare base64.  / data URI / bare base64.
    """
    from .media import resolve_spec_picture
    source = resolve_spec_picture(spec)
    # 语义 JSON 里常直接写裸 base64（无 data: 前缀），包成 data URI 再交给通用逻辑  / semantic JSON often carries bare base64 (no data: prefix); wrap it into a data URI then hand off to the common logic  / semantic JSON often carries bare base64 (no data: prefix); wrap it into a data URI then hand off to the common logic
    if isinstance(source, str) and not source.startswith(("data:", "/", "\\",
                                                           "http://", "https://")) \
            and len(source) > 64 and " " not in source:
        import re as _re
        if _re.fullmatch(r"[A-Za-z0-9+/=\r\n]+", source):
            source = "data:image/%s;base64,%s" % (spec.get("ext", "png"), source)
    return _insert_picture(pkg, body, source,
                           width_pt=float(spec.get("width", 288)),
                           height_pt=spec.get("height"),
                           name=spec.get("name", "Picture"), main_part=main_part)


def add_picture(doc, source, width_pt: float = 288, height_pt: Optional[float] = None,
                name: str = "Picture") -> Dict[str, Any]:
    """给 Word 文档追加一段带图片的段落，返回关系与部件信息。 / Appends a paragraph with an image to a Word document; returns relationship and part info. / Appends a paragraph with an image to a Word document; returns relationship and part info."""
    pkg = doc.package
    body = doc.part.root.find(W("body"))
    return _insert_picture(pkg, body, source, width_pt, height_pt, name)


def _insert_picture(pkg: Package, body: etree._Element, source, width_pt: float = 288,
                    height_pt: Optional[float] = None, name: str = "Picture",
                    main_part=None) -> Dict[str, Any]:
    from .media import resolve_source
    source = resolve_source(source)         # 副文件五模式 -> data URI（其余原样） / sidecar five modes -> data URI (others verbatim)
    if isinstance(source, str) and source.startswith("data:"):
        raw = base64.b64decode(source.split(",", 1)[1]); ext = "png"
    elif isinstance(source, str):
        with open(source, "rb") as fh:
            raw = fh.read()
        ext = os.path.splitext(source)[1].lstrip(".").lower() or "png"
    elif isinstance(source, (bytes, bytearray)):
        raw = bytes(source); ext = "png"
    elif isinstance(source, dict) and "data" in source:
        raw = base64.b64decode(source["data"]); ext = source.get("ext", "png")
    else:
        raise TypeError("不支持的图片源: %r" % type(source))
    if ext == "jpg":
        ext = "jpeg"
    ctype = DEFAULT_TYPES.get(ext, "application/octet-stream")

    n = 1
    while True:
        partname = "/word/media/image%d.%s" % (n, ext)
        if pkg.get(partname) is None:
            break
        n += 1
    pkg.add_part(partname, ctype, raw)
    main = main_part or pkg.main_part()
    rid = main.rels.add(RT["image"], "media/" + os.path.basename(partname)).rid

    # 尺寸：优先图片真实像素，按比例缩放到 width_pt  / size: prefer the image's real pixels, scaled proportionally to width_pt  / size: prefer the image's real pixels, scaled proportionally to width_pt
    dims = _size_from_image(raw)
    if dims:
        cx, cy = dims
        if height_pt is None:
            scale = (width_pt * EMU_PER_PT) / cx
            cx, cy = int(cx * scale), int(cy * scale)
        else:
            cx, cy = int(width_pt * EMU_PER_PT), int(height_pt * EMU_PER_PT)
    else:
        cx, cy = int(width_pt * EMU_PER_PT), int((height_pt or width_pt) * EMU_PER_PT)

    docid = 1
    # 从 body 往上拿 root，避免访问尚未 set_bytes 的 Part.root  / walk from body up to root, avoiding Part.root before set_bytes has run  / walk from body up to root, avoiding Part.root before set_bytes has run
    root = body.getroottree().getroot()
    for el in root.iter(W("docPr")):
        try:
            docid = max(docid, int(el.get("id") or 0))
        except ValueError:
            pass
    docid += 1

    p = etree.Element(W("p"))
    sect = body.find(W("sectPr"))
    body.insert(list(body).index(sect) if sect is not None else len(body), p)
    # OOXML schema: w:drawing 必须是 w:r 的子元素，python-docx 亦按  / OOXML schema: w:drawing must be a child of w:r; python-docx likewise matches  / OOXML schema: w:drawing must be a child of w:r; python-docx likewise matches
    # //w:p/w:r/w:drawing/wp:inline 识别；直接挂在 w:p 下不合法。  / //w:p/w:r/w:drawing/wp:inline; hanging it directly under w:p is invalid.  / //w:p/w:r/w:drawing/wp:inline; hanging it directly under w:p is invalid.
    run = etree.SubElement(p, W("r"))
    drawing = etree.SubElement(run, W("drawing"))
    inline = etree.SubElement(drawing, WP("inline"), nsmap={
        "wp": NS["wp"], "a": NS["a"], "pic": NS["pic"], "r": NS["r"]})
    inline.set("distT", "0"); inline.set("distB", "0")
    inline.set("distL", "0"); inline.set("distR", "0")
    extent = etree.SubElement(inline, WP("extent"))
    extent.set("cx", str(cx)); extent.set("cy", str(cy))
    effect = etree.SubElement(inline, WP("effectExtent"))
    for k in ("l", "t", "r", "b"):
        effect.set(k, "0")
    docpr = etree.SubElement(inline, WP("docPr"))
    docpr.set("id", str(docid)); docpr.set("name", name)
    cNvGraphicFramePr = etree.SubElement(inline, WP("cNvGraphicFramePr"))
    etree.SubElement(cNvGraphicFramePr, A("graphicFrameLocks")).set("noChangeAspect", "1")
    graphic = etree.SubElement(inline, A("graphic"))
    graphic_data = etree.SubElement(graphic, A("graphicData"))
    graphic_data.set("uri", NS["pic"])
    pic = etree.SubElement(graphic_data, PIC("pic"))
    nvpic = etree.SubElement(pic, PIC("nvPicPr"))
    cnv = etree.SubElement(nvpic, PIC("cNvPr"))
    cnv.set("id", str(docid)); cnv.set("name", name)
    etree.SubElement(nvpic, PIC("cNvPicPr"))
    etree.SubElement(nvpic, PIC("nvPr"))
    blipfill = etree.SubElement(pic, PIC("blipFill"))
    blip = etree.SubElement(blipfill, A("blip"))
    blip.set(R("embed"), rid)
    stretch = etree.SubElement(blipfill, A("stretch"))
    etree.SubElement(stretch, A("fillRect"))
    sppr = etree.SubElement(pic, PIC("spPr"))
    xfrm = etree.SubElement(sppr, A("xfrm"))
    off = etree.SubElement(xfrm, A("off")); off.set("x", "0"); off.set("y", "0")
    ext = etree.SubElement(xfrm, A("ext")); ext.set("cx", str(cx)); ext.set("cy", str(cy))
    geom = etree.SubElement(sppr, A("prstGeom")); geom.set("prst", "rect")
    etree.SubElement(geom, A("avLst"))
    main.mark_dirty()
    return {"rid": rid, "part": partname, "name": name, "width": cx, "height": cy}


def build_omath(expr: str) -> etree._Element:
    """把极简表达式转成 OMML m:oMath（Word 上下文：m:r/m:t）。 / Converts a minimal expression into OMML m:oMath (Word context: m:r/m:t). / Converts a minimal expression into OMML m:oMath (Word context: m:r/m:t)."""
    import re
    omath = etree.Element(M("oMath"), nsmap={"m": NS["m"]})
    pos = 0
    pat = re.compile(r"(frac\(([^,]+),([^)]+)\))|(sqrt\(([^)]+)\))|([A-Za-z0-9]+)([\^_])\{?([A-Za-z0-9]+)\}?")
    for m in pat.finditer(expr):
        if m.start() > pos:
            etree.SubElement(omath, M("r")).append(_mtext(expr[pos:m.start()]))
        if m.group(1):
            f = etree.SubElement(omath, M("f"))
            etree.SubElement(etree.SubElement(f, M("num")), M("r")).append(_mtext(m.group(2)))
            etree.SubElement(etree.SubElement(f, M("den")), M("r")).append(_mtext(m.group(3)))
        elif m.group(4):
            rad = etree.SubElement(omath, M("rad"))
            etree.SubElement(etree.SubElement(rad, M("deg")), M("r")).append(_mtext("2"))
            etree.SubElement(etree.SubElement(rad, M("e")), M("r")).append(_mtext(m.group(4)))
        elif m.group(5):
            etree.SubElement(omath, M("r")).append(_mtext(m.group(5)))
            target = etree.SubElement(omath, M("sSup" if m.group(6) == "^" else "sSub"))
            etree.SubElement(etree.SubElement(target, M("e")), M("r")).append(_mtext(""))
            etree.SubElement(etree.SubElement(target, M("sup" if m.group(6) == "^" else "sub")), M("r")).append(_mtext(m.group(7)))
        pos = m.end()
    if pos < len(expr) or not len(omath):
        etree.SubElement(omath, M("r")).append(_mtext(expr[pos:]))
    return omath


def _mtext(text: str) -> etree._Element:
    t = etree.Element(M("t"))
    t.text = text
    return t


def add_math(doc, expr: str) -> etree._Element:
    """给 Word 文档追加一段 OMML 公式。 / Appends an OMML formula to a Word document. / Appends an OMML formula to a Word document."""
    body = doc.part.root.find(W("body"))
    p = etree.Element(W("p"))
    sect = body.find(W("sectPr"))
    body.insert(list(body).index(sect) if sect is not None else len(body), p)
    p.append(build_omath(expr))
    doc.part.mark_dirty()
    return p
