"""ooxml-bridge —— 把 .docx / .xlsx / .pptx 变成可读写的对象，再压回文件。  / ooxml-bridge — turns .docx / .xlsx / .pptx into readable/writable objects, then packs them back to a file.  / ooxml-bridge — turns .docx / .xlsx / .pptx into readable/writable objects, then packs them back to a file.

三层结构：  / Three layers:  / Three layers:

* ``opc``   —— 包层：zip 部件、关系、内容类型（字节级保真）  / * ``opc``   — package layer: zip parts, relationships, content types (byte-level fidelity)  / * ``opc``   — package layer: zip parts, relationships, content types (byte-level fidelity)
* ``model`` —— 语义层：Word/Sheet/Slide 及其子对象  / * ``model`` — semantic layer: Word/Sheet/Slide and their sub-objects  / * ``model`` — semantic layer: Word/Sheet/Slide and their sub-objects
* ``codec`` —— 识别格式、打开、保存  / * ``codec`` — detect format, open, save  / * ``codec`` — detect format, open, save

最常用的入口::  / The most common entry point::  / The most common entry point::

    from ooxml_bridge import open_document, Word, Sheet, Slide

    doc = Word.open("a.docx")
    doc.paragraphs[0].text = "新标题"  / doc.paragraphs[0].text = "New title"  / doc.paragraphs[0].text = "New title"
    doc.save("b.docx")
"""
from .codec import detect_format, open_document, open_package, save_document
from .errors import (BridgeError, JsonSchemaError, ModelError, PackageError,
                     PartNotFound, UnsupportedFormat)
from .model.sheet import Cell, Sheet, Worksheet
from .model.slide import Picture, Shape, Slide, SlidePage, TableFrame
from .model.word import Paragraph, Run, Table, Word
from .opc import Package, Part, Relationship

__version__ = "1.0.0"

__all__ = [
    "open_document", "open_package", "save_document", "detect_format",
    "Package", "Part", "Relationship",
    "Word", "Paragraph", "Run", "Table",
    "Sheet", "Worksheet", "Cell",
    "Slide", "SlidePage", "Shape", "Picture", "TableFrame",
    "BridgeError", "PackageError", "PartNotFound", "UnsupportedFormat",
    "ModelError", "JsonSchemaError",
]
