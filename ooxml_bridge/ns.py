"""OOXML 命名空间与关系类型常量。  / OOXML namespace and relationship-type constants.  / OOXML namespace and relationship-type constants.

三套命名空间容易混，这里一次说清：  / three namespaces, easy to confuse — clarified once here:  / three namespaces, easy to confuse — clarified once here:

* ``package/2006/content-types``  —— ``[Content_Types].xml`` 用的  / * ``package/2006/content-types``  — used by ``[Content_Types].xml``  / * ``package/2006/content-types``  — used by ``[Content_Types].xml``
* ``package/2006/relationships``  —— 所有 ``.rels`` 文件用的  / * ``package/2006/relationships``  — used by all ``.rels`` files  / * ``package/2006/relationships``  — used by all ``.rels`` files
* ``officeDocument/2006/relationships`` —— 文档 *内部* 引用关系 ID 时用的（``r:id``）  / * ``officeDocument/2006/relationships`` — used *inside* documents when referencing relationship IDs (``r:id``)  / * ``officeDocument/2006/relationships`` — used *inside* documents when referencing relationship IDs (``r:id``)

前两个是"包"层面的，第三个是"文档"层面的。混用是 OOXML 新手最常见的翻车点。  / the first two are package-level; the third is document-level. Mixing them is the most common OOXML newcomer pitfall.  / the first two are package-level; the third is document-level. Mixing them is the most common OOXML newcomer pitfall.
"""
from __future__ import annotations

NS = {
    # --- 包层 ---  / package layer  / package layer
    "ct": "http://schemas.openxmlformats.org/package/2006/content-types",
    "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
    # --- 文档层通用 ---  / document layer, shared  / document layer, shared
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "mc": "http://schemas.openxmlformats.org/markup-compatibility/2006",
    "xml": "http://www.w3.org/XML/1998/namespace",
    # --- WordprocessingML ---
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "w14": "http://schemas.microsoft.com/office/word/2010/wordml",
    "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
    # --- SpreadsheetML ---
    "x": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    # --- PresentationML / DrawingML ---
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "pic": "http://schemas.openxmlformats.org/drawingml/2006/picture",
    # --- Office Math（OMML，Word 与 PPT 公式共用）---  / Office Math (OMML, shared by Word and PPT formulas)  / Office Math (OMML, shared by Word and PPT formulas)
    "m": "http://schemas.openxmlformats.org/officeDocument/2006/math",
    # --- Office 2010 Drawing 扩展（PPT 公式 a14:m 所在）---  / Office 2010 Drawing extension (home of the PPT formula a14:m)  / Office 2010 Drawing extension (home of the PPT formula a14:m)
    "a14": "http://schemas.microsoft.com/office/drawing/2010/main",
}


def qn(prefix: str, tag: str) -> str:
    """把 ``w:p`` 变成 Clark 记法的 ``{uri}p``。 / Turns ``w:p`` into Clark notation ``{uri}p``. / Turns ``w:p`` into Clark notation ``{uri}p``."""
    return "{%s}%s" % (NS[prefix], tag)


def nstag(clark: str) -> str:
    """反向：``{uri}p`` -> ``w:p``，用于日志和 JSON。 / Reverse: ``{uri}p`` -> ``w:p``, for logs and JSON. / Reverse: ``{uri}p`` -> ``w:p``, for logs and JSON."""
    for prefix, uri in NS.items():
        if clark.startswith("{%s}" % uri):
            return "%s:%s" % (prefix, clark[len(uri) + 2:])
    return clark


# --- 常用关系类型（文档层） ---  / common relationship types (document layer)  / common relationship types (document layer)
RT = {
    "officeDocument": NS["r"] + "/officeDocument",
    "extendedProperties": NS["r"] + "/extended-properties",
    "coreProperties": "http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties",
    "worksheet": NS["r"] + "/worksheet",
    "sharedStrings": NS["r"] + "/sharedStrings",
    "styles": NS["r"] + "/styles",
    "theme": NS["r"] + "/theme",
    "numbering": NS["r"] + "/numbering",
    "settings": NS["r"] + "/settings",
    "fontTable": NS["r"] + "/fontTable",
    "webSettings": NS["r"] + "/webSettings",
    "header": NS["r"] + "/header",
    "footer": NS["r"] + "/footer",
    "image": NS["r"] + "/image",
    "hyperlink": NS["r"] + "/hyperlink",
    "slide": NS["r"] + "/slide",
    "slideLayout": NS["r"] + "/slideLayout",
    "slideMaster": NS["r"] + "/slideMaster",
    "notesSlide": NS["r"] + "/notesSlide",
    "presProps": NS["r"] + "/presProps",
    "viewProps": NS["r"] + "/viewProps",
    "tableStyles": NS["r"] + "/tableStyles",
    "comments": NS["r"] + "/comments",
}

# --- 内容类型 ---  / content types  / content types
CT = {
    "rels": "application/vnd.openxmlformats-package.relationships+xml",
    "xml": "application/xml",
    "docx.main": "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml",
    "docx.template.main": "application/vnd.openxmlformats-officedocument.wordprocessingml.template.main+xml",
    "xlsx.main": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml",
    "xlsx.template.main": "application/vnd.openxmlformats-officedocument.spreadsheetml.template.main+xml",
    "pptx.main": "application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml",
    "pptx.template.main": "application/vnd.openxmlformats-officedocument.presentationml.template.main+xml",
    "pptx.slideshow.main": "application/vnd.openxmlformats-officedocument.presentationml.slideshow.main+xml",
    "worksheet": "application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml",
    "sharedStrings": "application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml",
    "styles": "application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml",
    "w.styles": "application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml",
    "slide": "application/vnd.openxmlformats-officedocument.presentationml.slide+xml",
    "slideLayout": "application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml",
    "slideMaster": "application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml",
    "theme": "application/vnd.openxmlformats-officedocument.theme+xml",
    "core": "application/vnd.openxmlformats-package.core-properties+xml",
    "app": "application/vnd.openxmlformats-officedocument.extended-properties+xml",
    "numbering": "application/vnd.openxmlformats-officedocument.wordprocessingml.numbering+xml",
    "settings": "application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml",
    "fontTable": "application/vnd.openxmlformats-officedocument.wordprocessingml.fontTable+xml",
}

# 扩展名 -> 默认内容类型（生成 [Content_Types].xml 时用）  / extension -> default content type (used when generating [Content_Types].xml)  / extension -> default content type (used when generating [Content_Types].xml)
DEFAULT_TYPES = {
    "rels": CT["rels"],
    "xml": CT["xml"],
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "gif": "image/gif",
    "bmp": "image/bmp",
    "tif": "image/tiff",
    "tiff": "image/tiff",
    "emf": "image/x-emf",
    "wmf": "image/x-wmf",
    "svg": "image/svg+xml",
    "bin": "application/vnd.openxmlformats-officedocument.oleObject",
}
