"""OPC（Open Packaging Conventions）层。  / The OPC (Open Packaging Conventions) layer.  / The OPC (Open Packaging Conventions) layer.

把一个 ``.docx/.xlsx/.pptx`` 拆成"部件（Part）+ 关系（Relationship）+ 内容类型"  / splits a ``.docx/.xlsx/.pptx`` into the trio "parts (Part) + relationships (Relationship) + content types",  / splits a ``.docx/.xlsx/.pptx`` into the trio "parts (Part) + relationships (Relationship) + content types",
三件套，每件都是活对象；反过来也能把对象重新压成一个合法包。  / each a live object; in reverse, the objects can be packed back into a valid package.  / each a live object; in reverse, the objects can be packed back into a valid package.

设计上刻意不丢东西：  / deliberately designed to lose nothing:  / deliberately designed to lose nothing:

* 没被碰过的 part，回写时**原字节透传**（不重新序列化，避免任何格式漂移）；  / * untouched parts pass through **verbatim bytes** on writeback (no re-serialization, zero format drift);  / * untouched parts pass through **verbatim bytes** on writeback (no re-serialization, zero format drift);
* 认不出的 part（自定义 XML、嵌入对象、缩略图）一律当二进制带着走；  / * unrecognized parts (custom XML, embedded objects, thumbnails) are all carried along as binary;  / * unrecognized parts (custom XML, embedded objects, thumbnails) are all carried along as binary;
* 关系表、内容类型表都是可读写的对象，不是只读解析结果。  / * relationship and content-type tables are readable/writable objects, not read-only parse results.  / * relationship and content-type tables are readable/writable objects, not read-only parse results.

这就是"反转换"能做到字节级保真的原因。  / that is why "reverse conversion" achieves byte-level fidelity.  / that is why "reverse conversion" achieves byte-level fidelity.
"""
from __future__ import annotations

import io
import posixpath
import zipfile
from typing import Dict, Iterable, Iterator, List, Optional, Sequence

from lxml import etree

from .errors import PackageError, PartNotFound
from .ns import CT, DEFAULT_TYPES, NS, RT

CONTENT_TYPES_PART = "/[Content_Types].xml"
PACKAGE_RELS_PART = "/_rels/.rels"

#: 统一的 XML 声明。Word 就是这么写的，单引号版本在某些老工具里会挑刺。  / the canonical XML declaration. This is how Word writes it; the single-quoted variant trips up some old tools.  / the canonical XML declaration. This is how Word writes it; the single-quoted variant trips up some old tools.
XML_DECL = b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\r\n'

#: 固定 zip 时间戳，保证同一个包重复保存字节一致（便于哈希比对和 diff）。  / fixed zip timestamp so repeated saves of the same package are byte-identical (handy for hash comparison and diff).  / fixed zip timestamp so repeated saves of the same package are byte-identical (handy for hash comparison and diff).
_ZIP_DATE = (1980, 1, 1, 0, 0, 0)

_PARSER = etree.XMLParser(
    remove_blank_text=False,      # 必须保留空白：w:t 的 xml:space="preserve" 靠它 / keep blank text: w:t relies on xml:space="preserve"
    resolve_entities=False,        # 不解析外部实体（XXE 防线） / no external entity resolution (XXE defense)
    strip_cdata=False,
    huge_tree=True,
)


def _norm(name: str) -> str:
    """zip 条目名 -> 规范 part 名（前导斜杠、正斜杠）。 / Zip entry name -> canonical part name (leading slash, forward slashes). / Zip entry name -> canonical part name (leading slash, forward slashes)."""
    name = name.replace("\\", "/").lstrip("/")
    return "/" + name


def rels_part_name(source: Optional[str]) -> str:
    """``/word/document.xml`` -> ``/word/_rels/document.xml.rels``。 / Part-to-relationships mapping."""
    if not source or source == "/":
        return PACKAGE_RELS_PART
    head, tail = posixpath.split(source)
    return posixpath.join(head, "_rels", tail + ".rels")


def resolve_target(source: str, target: str) -> str:
    """把关系里的相对 Target 解成绝对 part 名。 / Resolves a relationship's relative Target into an absolute part name. / Resolves a relationship's relative Target into an absolute part name."""
    if target.startswith("/"):
        return _norm(target)
    base = posixpath.dirname(source) if source else ""
    return _norm(posixpath.normpath(posixpath.join(base, target)))


def _split_ext(name: str) -> str:
    base = posixpath.basename(name)
    if "." not in base:
        return ""
    return base.rsplit(".", 1)[-1].lower()


class Relationship:
    __slots__ = ("rid", "rtype", "target", "target_mode")

    def __init__(self, rid: str, rtype: str, target: str, target_mode: str = "Internal"):
        self.rid = rid
        self.rtype = rtype
        self.target = target
        self.target_mode = target_mode

    @property
    def is_external(self) -> bool:
        return self.target_mode == "External"

    def to_dict(self) -> dict:
        return {"id": self.rid, "type": self.rtype, "target": self.target,
                "mode": self.target_mode}

    def __repr__(self) -> str:
        return "<Relationship %s %s -> %s>" % (self.rid, self.rtype.rsplit("/", 1)[-1], self.target)


class Part:
    """包里的一个部件。XML 部件惰性解析；二进制部件原样持有。 / One part in the package. XML parts parse lazily; binary parts are held verbatim. / One part in the package. XML parts parse lazily; binary parts are held verbatim."""

    def __init__(self, package: "Package", name: str, content_type: str, blob: bytes):
        self.package = package
        self.name = _norm(name)
        self.content_type = content_type
        self._original: Optional[bytes] = blob
        self._root: Optional[etree._Element] = None
        self._dirty = False

    # ---------- 类型判定 ----------  / type detection  / type detection

    @property
    def is_xml(self) -> bool:
        if self.content_type.endswith("+xml") or self.content_type in (CT["xml"],):
            return True
        return _split_ext(self.name) in ("xml", "rels")

    @property
    def is_rels(self) -> bool:
        return self.name.endswith(".rels")

    # ---------- 内容 ----------  / content  / content

    @property
    def root(self) -> etree._Element:
        if not self.is_xml:
            raise PackageError("%s 不是 XML 部件，没有 DOM" % self.name)
        if self._root is None:
            if self._original is None:
                raise PackageError("%s 没有内容" % self.name)
            try:
                self._root = etree.fromstring(self._original, _PARSER)
            except etree.XMLSyntaxError as exc:
                raise PackageError("%s XML 解析失败: %s" % (self.name, exc)) from exc
        return self._root

    @property
    def text(self) -> str:
        return self.bytes.decode("utf-8", "replace")

    @property
    def bytes(self) -> bytes:
        if not self._dirty and self._original is not None:
            return self._original
        return self._serialize()

    @property
    def size(self) -> int:
        return len(self.bytes)

    @property
    def dirty(self) -> bool:
        return self._dirty

    def mark_dirty(self) -> "Part":
        self._dirty = True
        return self

    def set_bytes(self, blob: bytes) -> "Part":
        self._original = blob
        self._root = None
        self._dirty = False
        return self

    def edit(self) -> "_EditContext":
        """``with part.edit():`` —— 改完自动标脏。 / ``with part.edit():`` — marks the part dirty automatically on exit. / ``with part.edit():`` — marks the part dirty automatically on exit."""
        return _EditContext(self)

    def _serialize(self) -> bytes:
        if not self.is_xml:
            if self._original is None:
                return b""
            return self._original
        if self._root is None:
            return self._original or b""
        body = etree.tostring(self._root, encoding="UTF-8", xml_declaration=False)
        if body.startswith(b"<?xml"):
            return body
        return XML_DECL + body

    # ---------- 关系 ----------  / relationships  / relationships

    @property
    def rels(self) -> "Relationships":
        return self.package.relationships(self.name)

    def related(self, rtype: str) -> List["Part"]:
        out: List[Part] = []
        for rel in self.rels.by_type(rtype):
            if rel.is_external:
                continue
            part = self.package.parts.get(resolve_target(self.name, rel.target))
            if part is not None:
                out.append(part)
        return out

    def __repr__(self) -> str:
        return "<Part %s (%s, %d B)>" % (self.name, self.content_type.rsplit("/", 1)[-1], self.size)


class _EditContext:
    def __init__(self, part: Part):
        self.part = part

    def __enter__(self) -> Part:
        return self.part

    def __exit__(self, exc_type, exc, tb) -> bool:
        if exc_type is None:
            self.part.mark_dirty()
        return False


class Relationships:
    """一个 part（或包根）的关系表，可迭代、可改。 / A relationship table of one part (or the package root); iterable and mutable. / A relationship table of one part (or the package root); iterable and mutable."""

    def __init__(self, package: "Package", source: Optional[str]):
        self.package = package
        self.source = source or ""
        self.partname = rels_part_name(source)
        self._items: Optional[Dict[str, Relationship]] = None

    # ---------- 读写 ----------  / read/write  / read/write

    def _load(self) -> Dict[str, Relationship]:
        if self._items is not None:
            return self._items
        items: Dict[str, Relationship] = {}
        part = self.package.parts.get(self.partname)
        if part is not None and part.is_xml:
            for el in part.root:
                if not isinstance(el.tag, str) or not el.tag.endswith("Relationship"):
                    continue
                rid = el.get("Id")
                if rid:
                    items[rid] = Relationship(
                        rid, el.get("Type", ""), el.get("Target", ""),
                        el.get("TargetMode", "Internal"),
                    )
        self._items = items
        return items

    def __iter__(self) -> Iterator[Relationship]:
        return iter(list(self._load().values()))

    def __len__(self) -> int:
        return len(self._load())

    def __contains__(self, rid: str) -> bool:
        return rid in self._load()

    def get(self, rid: str) -> Optional[Relationship]:
        return self._load().get(rid)

    def by_type(self, rtype: str) -> List[Relationship]:
        return [r for r in self._load().values() if r.rtype == rtype]

    def first(self, rtype: str, default: Optional[Relationship] = None) -> Optional[Relationship]:
        for r in self._load().values():
            if r.rtype == rtype:
                return r
        return default

    def add(self, rtype: str, target: str, external: bool = False,
            rid: Optional[str] = None) -> Relationship:
        items = self._load()
        if rid is None:
            n = 1
            while "rId%d" % n in items:
                n += 1
            rid = "rId%d" % n
        rel = Relationship(rid, rtype, target, "External" if external else "Internal")
        items[rid] = rel
        self._flush()
        return rel

    def remove(self, rid: str) -> None:
        items = self._load()
        if rid in items:
            del items[rid]
            self._flush()

    def _flush(self) -> None:
        """把关系表写回对应的 .rels part（没有就新建）。 / Writes the relationship table back to its .rels part (created if missing). / Writes the relationship table back to its .rels part (created if missing)."""
        root = etree.Element("{%s}Relationships" % NS["rel"], nsmap={None: NS["rel"]})
        for rel in self._load().values():
            el = etree.SubElement(root, "{%s}Relationship" % NS["rel"])
            el.set("Id", rel.rid)
            el.set("Type", rel.rtype)
            el.set("Target", rel.target)
            if rel.target_mode != "Internal":
                el.set("TargetMode", rel.target_mode)

        part = self.package.parts.get(self.partname)
        if part is None:
            part = self.package.add_part(self.partname, CT["rels"], b"", create_rels=False)
        part._root = root
        part.mark_dirty()

    def to_list(self) -> List[dict]:
        return [r.to_dict() for r in self]


class Package:
    """一个 OPC 包。 / An OPC package. / An OPC package."""

    def __init__(self) -> None:
        self.parts: Dict[str, Part] = {}
        self.defaults: Dict[str, str] = {}
        self.overrides: Dict[str, str] = {}
        self._order: List[str] = []
        self._rels_cache: Dict[str, Relationships] = {}
        self._ct_dirty = False

    # ---------- 打开 ----------  / open  / open

    @classmethod
    def open(cls, src) -> "Package":
        if isinstance(src, (bytes, bytearray, memoryview)):
            data = bytes(src)
        else:
            with open(src, "rb") as fh:
                data = fh.read()
        try:
            zf = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile as exc:
            raise PackageError("不是合法的 zip/OOXML 包: %s" % exc) from exc

        pkg = cls()
        with zf:
            infos = zf.infolist()
            for info in infos:
                if info.is_dir():
                    continue
                name = _norm(info.filename)
                pkg._order.append(name)
                pkg.parts[name] = Part(pkg, name, "", zf.read(info))  # 类型稍后回填 / content type backfilled later

        ct_part = pkg.parts.get(CONTENT_TYPES_PART)
        if ct_part is None:
            raise PackageError("缺少 [Content_Types].xml，不是 OOXML 包")
        pkg._read_content_types(ct_part.root)
        for name, part in pkg.parts.items():
            if part.content_type == "":
                part.content_type = pkg.content_type_for(name)
        return pkg

    def _read_content_types(self, root: etree._Element) -> None:
        for el in root:
            if not isinstance(el.tag, str):
                continue
            local = etree.QName(el).localname
            if local == "Default":
                ext = (el.get("Extension") or "").lower()
                if ext:
                    self.defaults[ext] = el.get("ContentType", "")
            elif local == "Override":
                name = _norm(el.get("PartName", ""))
                self.overrides[name] = el.get("ContentType", "")

    # ---------- 内容类型 ----------  / content types  / content types

    def content_type_for(self, partname: str) -> str:
        partname = _norm(partname)
        if partname in self.overrides:
            return self.overrides[partname]
        ext = _split_ext(partname)
        return self.defaults.get(ext) or DEFAULT_TYPES.get(ext) or "application/octet-stream"

    def set_content_type(self, partname: str, ctype: str) -> None:
        self.overrides[_norm(partname)] = ctype
        self._ct_dirty = True

    def content_types_xml(self) -> bytes:
        root = etree.Element("{%s}Types" % NS["ct"], nsmap={None: NS["ct"]})
        defaults = dict(self.defaults)
        defaults.setdefault("rels", CT["rels"])
        for ext in sorted(defaults):
            el = etree.SubElement(root, "{%s}Default" % NS["ct"])
            el.set("Extension", ext)
            el.set("ContentType", defaults[ext])
        for name in sorted(self.overrides):
            el = etree.SubElement(root, "{%s}Override" % NS["ct"])
            el.set("PartName", name)
            el.set("ContentType", self.overrides[name])
        body = etree.tostring(root, encoding="UTF-8", xml_declaration=False)
        return XML_DECL + body

    # ---------- part 管理 ----------  / part management  / part management

    def part(self, name: str) -> Part:
        name = _norm(name)
        try:
            return self.parts[name]
        except KeyError:
            raise PartNotFound("包里没有 %s" % name) from None

    def get(self, name: str) -> Optional[Part]:
        return self.parts.get(_norm(name))

    def add_part(self, name: str, content_type: str, blob: bytes = b"",
                 create_rels: bool = True) -> Part:
        name = _norm(name)
        if name in self.parts:
            return self.parts[name]
        part = Part(self, name, content_type, blob)
        self.parts[name] = part
        self._order.append(name)
        if name not in self.overrides and self.defaults.get(_split_ext(name)) != content_type:
            self.overrides[name] = content_type
            self._ct_dirty = True
        if create_rels:
            self._rels_cache.pop(name, None)
        return part

    def remove_part(self, name: str) -> None:
        name = _norm(name)
        self.parts.pop(name, None)
        self.overrides.pop(name, None)
        self._order = [n for n in self._order if n != name]
        self._ct_dirty = True
        rels_name = rels_part_name(name)
        if rels_name in self.parts:
            self.parts.pop(rels_name, None)
            self._order = [n for n in self._order if n != rels_name]

    def iter_parts(self) -> Iterable[Part]:
        for name in self._order:
            part = self.parts.get(name)
            if part is not None:
                yield part

    def parts_by_type(self, rtype: str) -> List[Part]:
        return self.related_from(None, rtype)

    # ---------- 关系 ----------  / relationships  / relationships

    def relationships(self, source: Optional[str]) -> Relationships:
        key = _norm(source) if source else ""
        if key not in self._rels_cache:
            self._rels_cache[key] = Relationships(self, key or None)
        return self._rels_cache[key]

    @property
    def rels(self) -> Relationships:
        return self.relationships(None)

    def related_from(self, source: Optional[str], rtype: str) -> List[Part]:
        out = []
        for rel in self.relationships(source).by_type(rtype):
            if rel.is_external:
                continue
            name = resolve_target(source or "", rel.target)
            part = self.parts.get(name)
            if part is not None:
                out.append(part)
        return out

    def resolve(self, source: Optional[str], rid: str) -> Optional[Part]:
        rel = self.relationships(source).get(rid)
        if rel is None or rel.is_external:
            return None
        return self.parts.get(resolve_target(source or "", rel.target))

    def rel_target(self, source: Optional[str], rid: str) -> Optional[Relationship]:
        return self.relationships(source).get(rid)

    # ---------- 主文档 ----------  / main document  / main document

    def main_part(self) -> Part:
        for rel in self.rels.by_type(RT["officeDocument"]):
            part = self.parts.get(resolve_target("", rel.target))
            if part is not None:
                return part
        for name, ctype in self.overrides.items():
            if "officedocument" in ctype and ctype.endswith(".main+xml"):
                return self.part(name)
        raise PackageError("找不到主文档部件（officeDocument 关系缺失）")

    # ---------- 保存 ----------  / save  / save

    def _content_types_bytes(self) -> bytes:
        """没改内容类型表就原样透传，避免无意义的格式漂移。 / If the content-type table is unchanged, pass through verbatim to avoid pointless format drift. / If the content-type table is unchanged, pass through verbatim to avoid pointless format drift."""
        if not self._ct_dirty:
            part = self.parts.get(CONTENT_TYPES_PART)
            if part is not None and part._original is not None:
                return part._original
        return self.content_types_xml()

    def to_zip_bytes(self) -> bytes:
        self.ensure_content_types()
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            written = set()
            if CONTENT_TYPES_PART not in self.parts:
                # 从零构造的包：内容类型表放在最前面（规范推荐）  / package built from scratch: content-type table goes first (as the spec recommends)  / package built from scratch: content-type table goes first (as the spec recommends)
                zf.writestr(self._zipinfo(CONTENT_TYPES_PART), self._content_types_bytes())
                written.add(CONTENT_TYPES_PART)
            for name in self._order:
                part = self.parts.get(name)
                if part is None:
                    continue
                data = self._content_types_bytes() if name == CONTENT_TYPES_PART else part.bytes
                zf.writestr(self._zipinfo(name), data)
                written.add(name)
            for name, part in self.parts.items():
                if name in written:
                    continue
                data = self._content_types_bytes() if name == CONTENT_TYPES_PART else part.bytes
                zf.writestr(self._zipinfo(name), data)
        return buf.getvalue()

    @staticmethod
    def _zipinfo(name: str) -> zipfile.ZipInfo:
        info = zipfile.ZipInfo(name.lstrip("/"), date_time=_ZIP_DATE)
        info.compress_type = zipfile.ZIP_DEFLATED
        info.external_attr = 0o600 << 16
        return info

    def ensure_content_types(self) -> Part:
        """确保 ``[Content_Types].xml`` 是 parts 里真实存在的一个部件。  / Ensures ``[Content_Types].xml`` really exists as one of the parts.  / Ensures ``[Content_Types].xml`` really exists as one of the parts.

        从零构造的包在保存前只有一张"待生成"的表；这里把它实体化，后续  / a package built from scratch only has a "to-be-generated" table before saving; this materializes it so later  / a package built from scratch only has a "to-be-generated" table before saving; this materializes it so later
        ``verify()`` / ``parts`` 看到的就和磁盘上一致。  / ``verify()`` / ``parts`` see exactly what the disk will see.  / ``verify()`` / ``parts`` see exactly what the disk will see.
        """
        part = self.parts.get(CONTENT_TYPES_PART)
        if part is not None and not self._ct_dirty and part._original is not None:
            return part
        data = self.content_types_xml()
        if part is None:
            part = Part(self, CONTENT_TYPES_PART, "application/xml", data)
            self.parts[CONTENT_TYPES_PART] = part
            self._order.insert(0, CONTENT_TYPES_PART)
        else:
            part.set_bytes(data)
        self._ct_dirty = False
        return part

    def save(self, path) -> None:
        data = self.to_zip_bytes()
        with open(path, "wb") as fh:
            fh.write(data)

    # ---------- 校验 ----------  / validation  / validation

    def verify(self) -> List[str]:
        """结构自检，返回问题列表（空表示健康）。 / Structural self-check; returns a list of problems (empty means healthy). / Structural self-check; returns a list of problems (empty means healthy)."""
        self.ensure_content_types()
        problems: List[str] = []
        if CONTENT_TYPES_PART not in self.parts:
            problems.append("缺少 [Content_Types].xml")
        for name, part in self.parts.items():
            if name == CONTENT_TYPES_PART:
                continue
            if self.content_type_for(name) == "application/octet-stream":
                problems.append("内容类型未声明: %s" % name)
            if part.is_xml:
                try:
                    part.root
                except PackageError as exc:
                    problems.append(str(exc))
            # 关系目标可达性  / relationship target reachability  / relationship target reachability
            for rel in self.relationships(name):
                if rel.is_external:
                    continue
                target = resolve_target(name, rel.target)
                if target not in self.parts:
                    problems.append("%s 的关系 %s 指向不存在的 %s" % (name, rel.rid, target))
        try:
            self.main_part()
        except PackageError as exc:
            problems.append(str(exc))
        return problems

    def summary(self) -> dict:
        main = None
        try:
            main = self.main_part().name
        except PackageError:
            pass
        return {
            "parts": len(self.parts),
            "size": sum(p.size for p in self.parts.values()),
            "main": main,
            "by_type": self._count_types(),
        }

    def _count_types(self) -> Dict[str, int]:
        out: Dict[str, int] = {}
        for p in self.parts.values():
            key = p.content_type.rsplit(".", 1)[-1] if p.content_type else "?"
            out[key] = out.get(key, 0) + 1
        return dict(sorted(out.items(), key=lambda kv: -kv[1]))

    def __repr__(self) -> str:
        return "<Package %d parts, %d B>" % (len(self.parts), sum(p.size for p in self.parts.values()))
