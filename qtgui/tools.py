"""qtgui 能力层：Office 摘要 / 图片转换 / 3D 互转 / HTML→docx。  / qtgui capability layer: Office summary / image conversion / 3D interconversion / HTML->docx.

纯 Python，无 Qt 依赖，可无头单测。每个函数返回 dict 报告，失败抛异常，  / pure Python, no Qt dependency, headless-testable. Every function returns a dict report and raises on failure;
GUI 层只负责把报告显示出来——能力层不碰任何控件。  / the GUI layer only displays the report — the capability layer touches no widgets.
"""
from __future__ import annotations

from .i18n import tr

import base64
import html as html_mod
import io
import os
import re
import struct
import sys
import zipfile
from html.parser import HTMLParser
from typing import Any, Dict, List, Optional, Tuple

Vec = Tuple[float, float, float]
Tri = Tuple[int, int, int]


# ---------------------------------------------------------------- Office 摘要  / Office summary

def office_summary(path: str) -> Dict[str, Any]:
    """读 Office/PDF 文档，返回结构化摘要（不修改源文件）。 / Reads an Office/PDF document and returns a structured summary (source file untouched)."""
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    info: Dict[str, Any] = {"path": os.path.abspath(path), "kind": ext,
                            "size": os.path.getsize(path)}
    if ext in ("docx", "dotx"):
        from docx import Document
        doc = Document(path)
        paras = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        headings = [p.text.strip() for p in doc.paragraphs
                    if p.style.name.startswith("Heading") and p.text.strip()]
        info.update(paragraphs=len(paras), headings=headings[:20],
                    tables=len(doc.tables),
                    table_rows=sum(len(t.rows) for t in doc.tables),
                    inline_shapes=len(doc.inline_shapes),
                    preview=paras[:5])
    elif ext in ("xlsx", "xlsm"):
        import openpyxl
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        info.update(sheets=wb.sheetnames, sheet_count=len(wb.sheetnames))
        counts = {}
        for ws in wb.worksheets:
            counts[ws.title] = {"rows": ws.max_row, "cols": ws.max_column}
        info["dimensions"] = counts
        wb.close()
    elif ext in ("pptx", "potx"):
        from pptx import Presentation
        prs = Presentation(path)
        slides = []
        for i, slide in enumerate(prs.slides, 1):
            texts = [sh.text_frame.text.strip() for sh in slide.shapes
                     if sh.has_text_frame and sh.text_frame.text.strip()]
            slides.append({"no": i, "shapes": len(slide.shapes),
                           "title": texts[0] if texts else "", "texts": texts[:4]})
        info.update(slides=len(prs.slides), slide_list=slides[:30],
                    size_inches=[round(prs.slide_width / 914400, 2),
                                 round(prs.slide_height / 914400, 2)])
    else:
        raise ValueError(tr("office_summary 只支持 docx/xlsx/pptx，收到 .%s") % ext)
    return info


def office_to_json(src: str, dst: str, *, full: bool = False, media: bool = False,
                   gzip_out: bool = False, indent: int = 2) -> Dict[str, Any]:
    """Office 文档 -> JSON（ooxml-bridge）。  / Office document -> JSON (ooxml-bridge).

    ``full``  完整包视图（可无损还原）；否则语义视图。  / ``full``  full-package view (losslessly restorable); otherwise the semantic view.
    ``media`` 完整包模式下二进制 part 写成 <json目录>/media/ 副文件，JSON 引用。  / ``media`` in full-package mode, binary parts become <json dir>/media/ sidecars referenced from the JSON.
    ``gzip_out`` 输出 .json.gz（自动加后缀）。  / ``gzip_out`` outputs .json.gz (suffix added automatically).
    """
    import json
    from ooxml_bridge import jsonio
    from ooxml_bridge.codec import detect_format, open_document

    doc = open_document(src)
    pkg = doc.package
    fmt = detect_format(pkg)
    media_dir = None
    if full and media:
        json_dir = os.path.dirname(os.path.abspath(dst))
        media_dir = os.path.join(json_dir, "media")
    data = (jsonio.package_json(pkg, fmt, media_dir=media_dir) if full
            else jsonio.semantic_json(doc))

    out = dst
    if gzip_out and not out.endswith(".gz"):
        base = out[:-5] if out.endswith(".json") else out
        out = base + ".json.gz"
    if out.endswith(".gz"):
        import gzip
        fh = gzip.open(out, "wt", encoding="utf-8", newline="\n")
    else:
        parent = os.path.dirname(os.path.abspath(out))
        if parent:
            os.makedirs(parent, exist_ok=True)
        fh = open(out, "w", encoding="utf-8", newline="\n")
    with fh:  # 流式写出，不整块转字符串 / stream out; no whole-block string conversion
        json.dump(data, fh, ensure_ascii=False, indent=indent)
        fh.write("\n")
    n_media = sum(1 for p in data.get("parts", []) if p.get("encoding") == "media")
    return {"output": os.path.abspath(out), "size": os.path.getsize(out),
            "format": fmt, "mode": "full" if full else "semantic",
            "media_sidecars": n_media}


# ---------------------------------------------------------------- 图片工具  / image tools

def image_convert(src: str, dst: str, max_size: Optional[Tuple[int, int]] = None,
                  quality: int = 90) -> Dict[str, Any]:
    """用 Pillow 转换图片格式并可选等比缩放。返回尺寸/格式报告。 / Converts image format with Pillow, optional proportional scaling. Returns a size/format report."""
    from PIL import Image
    with Image.open(src) as im:
        original = im.size
        mode = im.mode
        if max_size:
            im.thumbnail(max_size, Image.LANCZOS)
        fmt = os.path.splitext(dst)[1].lower().lstrip(".")
        if fmt in ("jpg", "jpeg"):
            if im.mode in ("RGBA", "LA", "P"):
                bg = Image.new("RGB", im.size, "white")
                if im.mode == "P":
                    im = im.convert("RGBA")
                bg.paste(im, mask=im.getchannel("A") if "A" in im.getbands() else None)
                im = bg
            elif im.mode != "RGB":
                im = im.convert("RGB")
            im.save(dst, "JPEG", quality=quality)
        elif fmt == "png":
            im.save(dst, "PNG")
        elif fmt == "webp":
            im.save(dst, "WEBP", quality=quality)
        elif fmt == "bmp":
            im.convert("RGB").save(dst, "BMP")
        elif fmt == "gif":
            im.convert("P", palette=Image.ADAPTIVE).save(dst, "GIF")
        elif fmt == "tiff":
            im.save(dst, "TIFF")
        else:
            raise ValueError(tr("不支持的图片输出格式: .%s") % fmt)
        return {"src": os.path.abspath(src), "dst": os.path.abspath(dst),
                "original_size": list(original), "output_size": list(im.size),
                "source_mode": mode, "output_format": fmt,
                "bytes": os.path.getsize(dst)}


def image_info(path: str) -> Dict[str, Any]:
    """读图片元数据。 / Reads image metadata."""
    from PIL import Image
    with Image.open(path) as im:
        return {"path": os.path.abspath(path), "size": list(im.size),
                "mode": im.mode, "format": im.format,
                "bytes": os.path.getsize(path)}


def image_compress(src: str, dst: str,
                   target_kb: Optional[float] = None,
                   max_size: Optional[Tuple[int, int]] = None,
                   quality: int = 85) -> Dict[str, Any]:
    """压缩图片：JPEG/WebP 逐级降质直到 <= target_kb；PNG 量化减色。  / Compresses images: JPEG/WebP quality stepped down until <= target_kb; PNG quantized.

    ``target_kb`` 为 None 时按 ``quality`` 单次压缩。返回前后字节、压缩比。  / with ``target_kb`` None, a single compress at ``quality``. Returns before/after bytes and ratio.
    与 image_convert 的分工：convert 主打格式转换，compress 主打体积控制。  / division of labor with image_convert: convert handles format conversion, compress handles size control.
    """
    from PIL import Image
    original_bytes = os.path.getsize(src)
    with Image.open(src) as im:
        im.load()
        original_size = im.size
        source_mode = im.mode
        if max_size:
            im.thumbnail(max_size, Image.LANCZOS)
        fmt = os.path.splitext(dst)[1].lower().lstrip(".")
        if fmt in ("jpg", "jpeg"):
            work = im.convert("RGB") if im.mode not in ("RGB", "L") else im.copy()
            if target_kb is None:
                work.save(dst, "JPEG", quality=quality, optimize=True)
            else:
                _save_to_target(work, dst, "JPEG", target_kb, quality)
        elif fmt == "webp":
            work = im.convert("RGBA") if "A" in im.getbands() else im.copy()
            if target_kb is None:
                work.save(dst, "WEBP", quality=quality, method=6)
            else:
                _save_to_target(work, dst, "WEBP", target_kb, quality)
        elif fmt == "png":
            work = im.copy()
            if target_kb is not None:
                # PNG 无损：减色到 256 色 + 优化，仍超则降采样  / PNG lossless: quantize to 256 colors + optimize; downsample if still over
                work = work.quantize(colors=256, method=Image.MEDIANCUT) if work.mode != "P" else work
            work.save(dst, "PNG", optimize=True)
        else:
            raise ValueError(tr("压缩仅支持 jpg/jpeg/webp/png，收到 .%s") % fmt)
    out_bytes = os.path.getsize(dst)
    return {
        "src": os.path.abspath(src), "dst": os.path.abspath(dst),
        "original_size": list(original_size), "output_size": list(work.size),
        "source_mode": source_mode, "output_format": fmt,
        "original_bytes": original_bytes, "bytes": out_bytes,
        "ratio": round(out_bytes / original_bytes, 4) if original_bytes else 0,
        "target_kb": target_kb,
    }


def _save_to_target(im, dst: str, fmt: str, target_kb: float, quality: int) -> None:
    """二分降质直到文件 <= target_kb（KB）。quality 从给定值往下探到 20。 / Binary-search quality down until the file is <= target_kb (KB). quality probes from the given value down to 20."""
    target = target_kb * 1024
    best = max(10, min(95, quality))
    # 先按目标质量试一次  / try the target quality once first
    im.save(dst, fmt, quality=best, optimize=True)
    if os.path.getsize(dst) <= target:
        return
    lo, hi = 10, best
    ok_quality = None
    for _ in range(12):
        mid = (lo + hi) // 2
        im.save(dst, fmt, quality=mid, optimize=True)
        if os.path.getsize(dst) <= target:
            ok_quality = mid
            lo = mid + 1
        else:
            hi = mid - 1
    if ok_quality is None:
        # 最低质量仍超标：返回最低质量结果，不抛错（报告里 ratio 会如实反映）  / even the lowest quality is over: return that result without raising (the report's ratio tells the truth)
        im.save(dst, fmt, quality=10, optimize=True)


# ---------------------------------------------------------------- 3D 网格  / 3D mesh

class Mesh:
    """内部三角网格：顶点 + 三角形面索引（可选逐顶点 RGB 0-1）。所有 3D 格式先转它再互转。 / Internal triangle mesh: vertices + triangle face indices (optional per-vertex RGB 0-1). All 3D formats convert to it before interconverting."""

    def __init__(self, vertices: List[Vec], faces: List[Tri], name: str = "mesh",
                 colors: Optional[List[Tuple[float, float, float]]] = None):
        self.vertices = list(vertices)
        self.faces = list(faces)
        self.name = name
        self.colors = list(colors) if colors else None

    def info(self) -> Dict[str, Any]:
        if not self.vertices:
            return {"vertices": 0, "faces": 0}
        xs = [v[0] for v in self.vertices]
        ys = [v[1] for v in self.vertices]
        zs = [v[2] for v in self.vertices]
        return {"name": self.name, "vertices": len(self.vertices),
                "faces": len(self.faces),
                "vertex_colors": bool(self.colors) and len(self.colors) == len(self.vertices),
                "bbox": [[round(min(xs), 4), round(min(ys), 4), round(min(zs), 4)],
                         [round(max(xs), 4), round(max(ys), 4), round(max(zs), 4)]]}

    def normalized(self) -> "Mesh":
        """居中并等比缩放至最大边为 2，方便查看器统一取景（顶点色随行）。 / Centers and proportionally scales so the longest edge is 2, for uniform viewer framing (vertex colors follow)."""
        if not self.vertices:
            return Mesh([], [], self.name)
        info = self.info()
        (x0, y0, z0), (x1, y1, z1) = info["bbox"]
        cx, cy, cz = (x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2
        scale = max(x1 - x0, y1 - y0, z1 - z0, 1e-9)
        k = 2.0 / scale
        verts = [((x - cx) * k, (y - cy) * k, (z - cz) * k)
                 for x, y, z in self.vertices]
        colors = self.colors if (self.colors and len(self.colors) == len(verts)) else None
        return Mesh(verts, self.faces, self.name, colors)


def read_obj(path: str) -> Mesh:
    """解析 Wavefront OBJ（支持负索引、v/vt/vn、多边形扇形三角化）。 / Parses Wavefront OBJ (negative indices, v/vt/vn, polygon fan triangulation)."""
    verts: List[Vec] = []
    faces: List[Tri] = []
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            if parts[0] == "v" and len(parts) >= 4:
                verts.append((float(parts[1]), float(parts[2]), float(parts[3])))
            elif parts[0] == "f" and len(parts) >= 4:
                idx = []
                for tok in parts[1:]:
                    raw = tok.split("/")[0]
                    if not raw:
                        continue
                    n = int(raw)
                    idx.append(n - 1 if n > 0 else len(verts) + n)
                for j in range(1, len(idx) - 1):
                    faces.append((idx[0], idx[j], idx[j + 1]))
    return Mesh(verts, faces, os.path.splitext(os.path.basename(path))[0])


def read_stl(path: str) -> Mesh:
    """解析 STL：自动识别二进制与 ASCII 两种。 / Parses STL: auto-detects binary vs ASCII."""
    with open(path, "rb") as fh:
        head = fh.read(84)
    if head[:5].lower() == b"solid" and b"facet" not in head:
        return _read_stl_ascii(path)
    return _read_stl_binary(path)


def _read_stl_binary(path: str) -> Mesh:
    verts: List[Vec] = []
    faces: List[Tri] = []
    with open(path, "rb") as fh:
        fh.read(80)
        count = struct.unpack("<I", fh.read(4))[0]
        for _ in range(count):
            data = fh.read(50)
            if len(data) < 50:
                break
            vals = struct.unpack("<12fH", data)
            base = len(verts)
            for j in range(3):
                verts.append((vals[3 + j * 3], vals[4 + j * 3], vals[5 + j * 3]))
            faces.append((base, base + 1, base + 2))
    return Mesh(verts, faces, os.path.splitext(os.path.basename(path))[0])


def _read_stl_ascii(path: str) -> Mesh:
    verts: List[Vec] = []
    faces: List[Tri] = []
    with open(path, "r", encoding="ascii", errors="replace") as fh:
        tri: List[int] = []
        for line in fh:
            line = line.strip()
            if line.startswith("vertex"):
                p = line.split()
                verts.append((float(p[1]), float(p[2]), float(p[3])))
                tri.append(len(verts) - 1)
            elif line.startswith("endloop") and len(tri) == 3:
                faces.append((tri[0], tri[1], tri[2]))
                tri = []
    return Mesh(verts, faces, os.path.splitext(os.path.basename(path))[0])


# ------------------------------------------------- glTF 2.0 / GLB 共用机制  / glTF 2.0 / GLB shared machinery

_COMPONENT_FMT = {5120: "b", 5121: "B", 5122: "h", 5123: "H", 5125: "I", 5126: "f"}
_COMPONENT_SIZE = {5120: 1, 5121: 1, 5122: 2, 5123: 2, 5125: 4, 5126: 4}
_NCOMP = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def _gltf_accessor(gltf: Dict[str, Any], binary: bytes, i: int) -> List[Any]:
    """按 glTF accessor 规范解出元素列表（含 bufferView byteStride 处理）。 / Decodes an element list per the glTF accessor spec (including bufferView byteStride handling)."""
    acc = gltf["accessors"][i]
    view = gltf["bufferViews"][acc["bufferView"]]
    base = view.get("byteOffset", 0) + acc.get("byteOffset", 0)
    n = acc["count"]
    comp = acc["componentType"]
    ncomp = _NCOMP[acc["type"]]
    fmt = _COMPONENT_FMT[comp]
    size = _COMPONENT_SIZE[comp]
    stride = view.get("byteStride") or ncomp * size
    out: List[Any] = []
    for k in range(n):
        off = base + k * stride
        vals = struct.unpack_from("<" + fmt * ncomp, binary, off)
        out.append(vals if ncomp > 1 else vals[0])
    return out


def _quat_to_mat(x: float, y: float, z: float, w: float) -> List[float]:
    """单位四元数 -> 3x3 行主序旋转矩阵。 / Unit quaternion -> 3x3 row-major rotation matrix."""
    return [
        1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w),
        2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w),
        2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y),
    ]


def _node_matrix(node: Dict[str, Any]) -> Optional[List[List[float]]]:
    """节点局部变换 -> 3x4 行主序仿射矩阵（行 = 变换后基向量 + 平移）。 / Node local transform -> 3x4 row-major affine matrix (rows = transformed basis vectors + translation)."""
    if "matrix" in node:
        m = node["matrix"]  # glTF 列主序 16 元 / glTF column-major 16 floats
        return [[m[0], m[4], m[8], m[12]],
                [m[1], m[5], m[9], m[13]],
                [m[2], m[6], m[10], m[14]]]
    t = node.get("translation", (0.0, 0.0, 0.0))
    s = node.get("scale", (1.0, 1.0, 1.0))
    if "rotation" in node:
        r = _quat_to_mat(*node["rotation"])
        rot = [[r[0] * s[0], r[1] * s[1], r[2] * s[2]],
               [r[3] * s[0], r[4] * s[1], r[5] * s[2]],
               [r[6] * s[0], r[7] * s[1], r[8] * s[2]]]
    else:
        rot = [[s[0], 0.0, 0.0], [0.0, s[1], 0.0], [0.0, 0.0, s[2]]]
    return [row + [t[i]] for i, row in enumerate(rot)]


def _mat_mul(a: List[List[float]], b: List[List[float]]) -> List[List[float]]:
    """3x4 x 3x4 仿射矩阵乘（都是 [3 行][4 列]，末列平移）。 / 3x4 x 3x4 affine matrix multiply (both [3 rows][4 cols], last column translation)."""
    out = []
    for i in range(3):
        row = []
        for j in range(4):
            row.append(sum(a[i][k] * b[k][j] for k in range(3)) +
                       (a[i][3] if j == 3 else 0.0))
        out.append(row)
    return out


def _mat_apply(m: Optional[List[List[float]]], v: Vec) -> Vec:
    if m is None:
        return v
    x, y, z = v
    return (m[0][0] * x + m[0][1] * y + m[0][2] * z + m[0][3],
            m[1][0] * x + m[1][1] * y + m[1][2] * z + m[1][3],
            m[2][0] * x + m[2][1] * y + m[2][2] * z + m[2][3])


def _mesh_from_gltf(gltf: Dict[str, Any], binary: bytes, name: str) -> Mesh:
    """遍历场景图，合并所有 mesh primitive（应用节点变换，读 COLOR_0）。 / Walks the scene graph merging all mesh primitives (applies node transforms, reads COLOR_0)."""
    verts: List[Vec] = []
    faces: List[Tri] = []
    colors: List[Tuple[float, float, float]] = []
    saw_color = False

    def visit(node: Dict[str, Any], parent: Optional[List[List[float]]]) -> None:
        nonlocal verts, faces, colors, saw_color
        local = _node_matrix(node)
        world = _mat_mul(parent, local) if (parent and local) else (parent or local)
        if "mesh" in node:
            for prim in gltf["meshes"][node["mesh"]].get("primitives", []):
                if prim.get("mode", 4) != 4 or "POSITION" not in prim.get("attributes", {}):
                    continue  # 非 TRANGLES（点/线/LINES）跳过 / skip non-TRIANGLES (points/lines/LINES)
                pverts = _gltf_accessor(gltf, binary, prim["attributes"]["POSITION"])
                if "indices" in prim:
                    idx = [int(x) for x in _gltf_accessor(gltf, binary, prim["indices"])]
                else:
                    idx = list(range(len(pverts)))
                pcolor = None
                pcolor_norm = False
                c0 = prim["attributes"].get("COLOR_0")
                if c0 is not None:
                    pcolor = _gltf_accessor(gltf, binary, c0)
                    # glTF 规范：COLOR_n 整型一律按规范化理解  / glTF spec: integer COLOR_n is always interpreted as normalized
                    pcolor_norm = (bool(gltf["accessors"][c0].get("normalized"))
                                   or gltf["accessors"][c0]["componentType"] != 5126)
                    saw_color = True
                base = len(verts)
                for k, v in enumerate(pverts):
                    verts.append(_mat_apply(world, (float(v[0]), float(v[1]), float(v[2]))))
                    if saw_color:
                        c = pcolor[k] if pcolor and k < len(pcolor) else (1.0, 1.0, 1.0)
                        rgb = list(c[:3])
                        if pcolor_norm or (isinstance(rgb[0], int) and max(rgb) > 1):
                            rgb = [x / 255.0 for x in rgb]
                        colors.append((min(1.0, max(0.0, rgb[0])),
                                       min(1.0, max(0.0, rgb[1])),
                                       min(1.0, max(0.0, rgb[2]))))
                for k in range(0, len(idx) - 2, 3):
                    a, b, c = idx[k], idx[k + 1], idx[k + 2]
                    if max(a, b, c) < len(pverts):
                        faces.append((base + a, base + b, base + c))
        for child_i in node.get("children", []):
            visit(gltf["nodes"][child_i], world)

    scene = gltf.get("scenes", [{}])[gltf.get("scene", 0)] if gltf.get("scenes") else {}
    roots = scene.get("nodes") or [n_i for n_i, n in enumerate(gltf.get("nodes", []))
                                   if "mesh" in n or "children" in n]
    for root_i in roots:
        visit(gltf["nodes"][root_i], None)
    return Mesh([(v[0], v[1], v[2]) for v in verts], faces, name,
                colors if (saw_color and len(colors) == len(verts)) else None)


def read_glb(path: str) -> Mesh:
    """解析 glTF 2.0 二进制容器（GLB）：遍历场景图合并全部三角网。 / Parses the glTF 2.0 binary container (GLB): walks the scene graph merging all triangle meshes."""
    with open(path, "rb") as fh:
        blob_bytes = fh.read()
    if len(blob_bytes) < 20:
        raise ValueError(tr("GLB 文件太短"))
    magic, version, _total = struct.unpack_from("<III", blob_bytes, 0)
    if magic != 0x46546C67 or version != 2:
        raise ValueError(tr("不是 glTF 2.0 GLB（magic=%#x version=%d）") % (magic, version))
    pos = 12
    chunks: Dict[int, bytes] = {}
    while pos + 8 <= len(blob_bytes):
        length, ctype = struct.unpack_from("<II", blob_bytes, pos)
        pos += 8
        chunks[ctype] = blob_bytes[pos:pos + length]
        pos += length
    import json as _json
    gltf = _json.loads(chunks[0x4E4F534A].decode("utf-8").strip())
    binary = chunks.get(0x004E4942, b"")
    return _mesh_from_gltf(gltf, binary, os.path.splitext(os.path.basename(path))[0])


def read_gltf(path: str) -> Mesh:
    """解析 glTF 文本版（.gltf）：buffer 支持 data URI 与同目录外部 .bin。 / Parses textual glTF (.gltf): buffers may be data URIs or external .bin files alongside."""
    import base64 as _b64
    import json as _json
    with open(path, "r", encoding="utf-8") as fh:
        gltf = _json.load(fh)
    binary_parts: List[bytes] = []
    folder = os.path.dirname(os.path.abspath(path))
    for buf in gltf.get("buffers", []):
        uri = buf.get("uri")
        if uri and uri.startswith("data:"):
            head, payload = uri.split(",", 1)
            if ";base64" in head:
                binary_parts.append(_b64.b64decode(payload))
            else:
                binary_parts.append(_b64.urlsafe_b64decode(payload + "=="))
        elif uri:
            with open(os.path.join(folder, uri), "rb") as fh:
                binary_parts.append(fh.read())
        else:
            binary_parts.append(b"")
    return _mesh_from_gltf(gltf, b"".join(binary_parts),
                           os.path.splitext(os.path.basename(path))[0])


def write_obj(mesh: Mesh, path: str) -> Dict[str, Any]:
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("# generated by qtgui.tools\n")
        for x, y, z in mesh.vertices:
            fh.write("v %.6f %.6f %.6f\n" % (x, y, z))
        for a, b, c in mesh.faces:
            fh.write("f %d %d %d\n" % (a + 1, b + 1, c + 1))
    return {"dst": os.path.abspath(path), **mesh.info()}


def write_stl(mesh: Mesh, path: str) -> Dict[str, Any]:
    with open(path, "wb") as fh:
        fh.write(b"qtgui.tools binary STL".ljust(80, b"\0"))
        fh.write(struct.pack("<I", len(mesh.faces)))
        for a, b, c in mesh.faces:
            if max(a, b, c) >= len(mesh.vertices):
                continue
            va, vb, vc = mesh.vertices[a], mesh.vertices[b], mesh.vertices[c]
            ux, uy, uz = (vb[0]-va[0], vb[1]-va[1], vb[2]-va[2])
            wx, wy, wz = (vc[0]-va[0], vc[1]-va[1], vc[2]-va[2])
            nx, ny, nz = (uy*wz-uz*wy, uz*wx-ux*wz, ux*wy-uy*wx)
            norm = (nx*nx + ny*ny + nz*nz) ** 0.5 or 1.0
            fh.write(struct.pack("<12fH", nx/norm, ny/norm, nz/norm,
                                 *va, *vb, *vc, 0))
    return {"dst": os.path.abspath(path), **mesh.info()}


def write_glb(mesh: Mesh, path: str) -> Dict[str, Any]:
    """写 glTF 2.0 GLB（POSITION float32 + indices uint16 + 可选 COLOR_0）。 / Writes glTF 2.0 GLB (POSITION float32 + indices uint16 + optional COLOR_0)."""
    import json as _json
    verts = mesh.vertices
    faces = [f for f in mesh.faces if max(f) < len(verts)]
    has_color = bool(mesh.colors) and len(mesh.colors) == len(verts)
    pos_bytes = b"".join(struct.pack("<3f", *v) for v in verts)
    col_bytes = b"".join(struct.pack("<3f", *c) for c in mesh.colors) if has_color else b""
    idx_bytes = b"".join(struct.pack("<3H", *f) for f in faces)
    # 4 字节对齐  / 4-byte alignment
    while len(pos_bytes) % 4:
        pos_bytes += b"\0"
    while len(col_bytes) % 4:
        col_bytes += b"\0"
    while len(idx_bytes) % 4:
        idx_bytes += b"\0"
    col_off = len(pos_bytes)
    idx_off = col_off + len(col_bytes)
    binary = pos_bytes + col_bytes + idx_bytes
    mins = [min(v[i] for v in verts) for i in range(3)] if verts else [0, 0, 0]
    maxs = [max(v[i] for v in verts) for i in range(3)] if verts else [0, 0, 0]
    attributes: Dict[str, Any] = {"POSITION": 0}
    accessors: List[Dict[str, Any]] = [
        {"bufferView": 0, "componentType": 5126, "count": len(verts),
         "type": "VEC3", "min": mins, "max": maxs},
        {"bufferView": 1, "componentType": 5123,
         "count": len(faces) * 3, "type": "SCALAR"}]
    buffer_views = [
        {"buffer": 0, "byteOffset": 0, "byteLength": len(pos_bytes), "target": 34962},
        {"buffer": 0, "byteOffset": idx_off, "byteLength": len(idx_bytes), "target": 34963}]
    if has_color:
        attributes["COLOR_0"] = 2
        accessors.append({"bufferView": 2, "componentType": 5126,
                          "count": len(verts), "type": "VEC3"})
        buffer_views.append({"buffer": 0, "byteOffset": col_off,
                             "byteLength": len(col_bytes), "target": 34962})
    gltf: Dict[str, Any] = {
        "asset": {"version": "2.0", "generator": "qtgui.tools"},
        "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}],
        "meshes": [{"name": mesh.name, "primitives": [{
            "attributes": attributes, "indices": 1, "mode": 4}]}],
        "buffers": [{"byteLength": len(binary)}],
        "bufferViews": buffer_views,
        "accessors": accessors,
    }
    json_bytes = _json.dumps(gltf, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    json_bytes += b" " * ((4 - len(json_bytes) % 4) % 4)
    total = 12 + 8 + len(json_bytes) + 8 + len(binary)
    with open(path, "wb") as fh:
        fh.write(struct.pack("<III", 0x46546C67, 2, total))
        fh.write(struct.pack("<II", len(json_bytes), 0x4E4F534A))
        fh.write(json_bytes)
        fh.write(struct.pack("<II", len(binary), 0x004E4942))
        fh.write(binary)
    return {"dst": os.path.abspath(path), **mesh.info()}


# ------------------------------------------------- PLY（Stanford 三角形格式）  / PLY (Stanford triangle format)

def _ply_colors_to_01(colors_255: List[Tuple[int, int, int]]) -> List[Tuple[float, float, float]]:
    return [(min(255, max(0, r)) / 255.0, min(255, max(0, g)) / 255.0,
             min(255, max(0, b)) / 255.0) for r, g, b in colors_255]


def read_ply(path: str) -> Mesh:
    """解析 Stanford PLY：ascii 与 binary_little/big_endian，顶点色（red/green/blue）。 / Parses Stanford PLY: ascii and binary_little/big_endian, vertex colors (red/green/blue)."""
    with open(path, "rb") as fh:
        raw = fh.read()
    if not raw.startswith(b"ply"):
        raise ValueError(tr("不是 PLY 文件（缺 ply 头）"))
    head_end = raw.index(b"endheader") + len(b"endheader")
    # 头后紧跟换行（\n 或 \r\n），体从换行后开始  / a newline (\n or \r\n) immediately follows the header; the body starts after it
    body_off = head_end
    if raw[body_off:body_off + 2] == b"\r\n":
        body_off += 2
    elif raw[body_off:body_off + 1] == b"\n":
        body_off += 1

    header_text = raw[:head_end].decode("ascii", "replace")
    fmt_line = next(l for l in header_text.splitlines() if l.startswith("format"))
    fmt = fmt_line.split()[1]           # ascii / binary_little_endian / binary_big_endian
    # (name, count, props)；props 元素 ("类型", "名") 或 ("list:计数类型:索引类型", "名")  / (name, count, props); props items are ("type", "name") or ("list:count-type:index-type", "name")
    elements: List[Tuple[str, int, List[Tuple[str, str]]]] = []
    for line in header_text.splitlines():
        t = line.split()
        if not t:
            continue
        if t[0] == "element":
            elements.append((t[1], int(t[2]), []))
        elif t[0] == "property" and elements:
            if t[1] == "list":
                elements[-1][2].append(("list:" + t[2] + ":" + t[3], t[4]))
            else:
                elements[-1][2].append((t[1], t[2]))

    if fmt == "ascii":
        body = raw[body_off:].decode("ascii", "replace").splitlines()
        verts: List[Vec] = []
        colors: List[Tuple[int, int, int]] = []
        faces: List[Tri] = []
        pos = 0
        for name, count, props in elements:
            if name == "vertex":
                cols = [p[1] for p in props if not p[0].startswith("list:")]
                has_rgb = all(c in cols for c in ("red", "green", "blue"))
                for _ in range(count):
                    t = body[pos].split(); pos += 1
                    verts.append((float(t[cols.index("x")]),
                                  float(t[cols.index("y")]),
                                  float(t[cols.index("z")])))
                    if has_rgb:
                        colors.append((int(float(t[cols.index("red")])),
                                       int(float(t[cols.index("green")])),
                                       int(float(t[cols.index("blue")]))))
            elif name == "face":
                for _ in range(count):
                    t = body[pos].split(); pos += 1
                    m = int(t[0])
                    iv = [int(x) for x in t[1:1 + m]]
                    for j in range(1, len(iv) - 1):
                        faces.append((iv[0], iv[j], iv[j + 1]))
            else:
                pos += count  # edge/material 等未知元素整行跳过（ascii 每元素一行） / skip unknown elements whole-line in ascii
        return Mesh(verts, faces, os.path.splitext(os.path.basename(path))[0],
                    _ply_colors_to_01(colors) if colors else None)

    # binary
    endian = "<" if "little" in fmt else ">"
    scalar = {"char": "b", "uchar": "B", "int8": "b", "uint8": "B",
              "short": "h", "ushort": "H", "int": "i", "uint": "I",
              "float": "f", "double": "d"}
    data = raw[body_off:]
    off = 0
    verts, colors, faces = [], [], []
    for name, count, props in elements:
        if name == "vertex":
            for _ in range(count):
                vals = {}
                for ptype, pname in props:
                    f = scalar[ptype]
                    vals[pname] = struct.unpack_from(endian + f, data, off)[0]
                    off += struct.calcsize(f)
                verts.append((float(vals["x"]), float(vals["y"]), float(vals["z"])))
                if all(c in vals for c in ("red", "green", "blue")):
                    colors.append((int(vals["red"]), int(vals["green"]), int(vals["blue"])))
        elif name == "face":
            key = next(p for p in props if p[0].startswith("list:"))[0]
            cnt_type, idx_type = key.split(":")[1:3]
            for _ in range(count):
                n = struct.unpack_from(endian + scalar[cnt_type], data, off)[0]
                off += struct.calcsize(scalar[cnt_type])
                f = scalar[idx_type]
                iv = struct.unpack_from(endian + f * n, data, off)
                off += struct.calcsize(f) * n
                for j in range(1, n - 1):
                    faces.append((iv[0], iv[j], iv[j + 1]))
        else:
            # 未知元素：按属性尺寸跳过  / unknown element: skip by property sizes
            for _ in range(count):
                for ptype, _p in props:
                    if ptype.startswith("list:"):
                        _ct, _it = ptype.split(":")[1:3]
                        n = struct.unpack_from(endian + scalar[_ct], data, off)[0]
                        off += struct.calcsize(scalar[_ct]) + struct.calcsize(scalar[_it]) * n
                    else:
                        off += struct.calcsize(scalar[ptype])
    return Mesh(verts, faces, os.path.splitext(os.path.basename(path))[0],
                _ply_colors_to_01(colors) if colors else None)


def _prop_index(props: List[Tuple[str, str]], name: str) -> int:
    cols = [p[1] for p in props if not p[0].startswith("list:")]
    return cols.index(name) if name in cols else -1


def write_ply(mesh: Mesh, path: str, binary: bool = True) -> Dict[str, Any]:
    """写 PLY（默认 binary_little_endian；有顶点色则写 red/green/blue uchar）。 / Writes PLY (binary_little_endian by default; red/green/blue uchar when vertex colors exist)."""
    has_color = bool(mesh.colors) and len(mesh.colors) == len(mesh.vertices)
    props_v = ["property float x", "property float y", "property float z"]
    if has_color:
        props_v += ["property uchar red", "property uchar green", "property uchar blue"]
    header = ["ply", "comment generated by qtgui.tools",
              "format binary_little_endian 1.0" if binary else "format ascii 1.0",
              "element vertex %d" % len(mesh.vertices)] + props_v + \
             ["element face %d" % len(mesh.faces),
              "property list uchar int vertex_indices", "endheader"]
    if binary:
        body = bytearray()
        for k, v in enumerate(mesh.vertices):
            body += struct.pack("<3f", *v)
            if has_color:
                r, g, b = mesh.colors[k]
                body += struct.pack("<3B", int(r * 255 + 0.5), int(g * 255 + 0.5),
                                    int(b * 255 + 0.5))
        for a, b_, c in mesh.faces:
            if max(a, b_, c) >= len(mesh.vertices):
                continue
            body += struct.pack("<B3i", 3, a, b_, c)
        with open(path, "wb") as fh:
            fh.write(("\n".join(header) + "\n").encode("ascii"))
            fh.write(bytes(body))
    else:
        lines = list(header)
        for k, v in enumerate(mesh.vertices):
            row = "%.6f %.6f %.6f" % v
            if has_color:
                r, g, b = mesh.colors[k]
                row += " %d %d %d" % (int(r * 255 + 0.5), int(g * 255 + 0.5),
                                      int(b * 255 + 0.5))
            lines.append(row)
        for a, b_, c in mesh.faces:
            if max(a, b_, c) >= len(mesh.vertices):
                continue
            lines.append("3 %d %d %d" % (a, b_, c))
        with open(path, "w", encoding="ascii", newline="\n") as fh:
            fh.write("\n".join(lines) + "\n")
    return {"dst": os.path.abspath(path), **mesh.info()}


# ------------------------------------------------- OFF（Princeton 网格格式）  / OFF (Princeton mesh format)

def read_off(path: str) -> Mesh:
    """解析 OFF/COFF：顶点行 + 面行（多边形扇形三角化；COFF/4 分量顶点带颜色）。 / Parses OFF/COFF: vertex lines + face lines (polygon fan triangulation; COFF/4-component vertices carry colors)."""
    with open(path, "r", encoding="ascii", errors="replace") as fh:
        lines = [l.strip() for l in fh if l.strip() and not l.startswith("#")]
    keyword = lines[0].split()[0].upper()
    has_color = keyword == "COFF"
    tokens = []
    for line in lines[1:]:
        tokens.append(line.split())
    header = tokens[0]
    nv, nf = int(header[0]), int(header[1])
    verts: List[Vec] = []
    colors: List[Tuple[int, int, int]] = []
    per = 3 + (1 if has_color else 0)
    for t in tokens[1:1 + nv]:
        verts.append((float(t[0]), float(t[1]), float(t[2])))
        if has_color and len(t) >= 4:
            colors.append((int(float(t[3])), int(float(t[4])), int(float(t[5]))))
    faces: List[Tri] = []
    for t in tokens[1 + nv:1 + nv + nf]:
        m = int(t[0])
        iv = [int(x) for x in t[1:1 + m]]
        for j in range(1, len(iv) - 1):
            faces.append((iv[0], iv[j], iv[j + 1]))
    return Mesh(verts, faces, os.path.splitext(os.path.basename(path))[0],
                _ply_colors_to_01(colors) if colors else None)


def write_off(mesh: Mesh, path: str) -> Dict[str, Any]:
    has_color = bool(mesh.colors) and len(mesh.colors) == len(mesh.vertices)
    with open(path, "w", encoding="ascii", newline="\n") as fh:
        fh.write(("COFF" if has_color else "OFF") + "\n")
        fh.write("%d %d 0\n" % (len(mesh.vertices), len(mesh.faces)))
        for k, v in enumerate(mesh.vertices):
            row = "%.6f %.6f %.6f" % v
            if has_color:
                r, g, b = mesh.colors[k]
                row += " %d %d %d" % (int(r * 255 + 0.5), int(g * 255 + 0.5),
                                      int(b * 255 + 0.5))
            fh.write(row + "\n")
        for a, b_, c in mesh.faces:
            if max(a, b_, c) >= len(mesh.vertices):
                continue
            fh.write("3 %d %d %d\n" % (a, b_, c))
    return {"dst": os.path.abspath(path), **mesh.info()}


# ------------------------------------------------- 3MF（3D 制造格式，zip+XML）  / 3MF (3D manufacturing format, zip+XML)

_3MF_NS = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"


def read_3mf(path: str) -> Mesh:
    """解析 3MF 包：合并全部 build 内对象的 mesh（含组件引用，应用变换）。 / Parses a 3MF package: merges the meshes of all build objects (component references included, transforms applied)."""
    import xml.etree.ElementTree as ET
    ns = {"m": _3MF_NS}
    with zipfile.ZipFile(path) as zf:
        model_name = next(n for n in zf.namelist() if n.lower().endswith(".model"))
        root = ET.fromstring(zf.read(model_name))
    unit = root.get("unit", "millimeter")
    unit_scale = {"micron": 1e-3, "millimeter": 1.0, "centimeter": 10.0,
                  "inch": 25.4, "foot": 304.8, "meter": 1000.0}.get(unit, 1.0)

    def parse_matrix(t: ET.Element) -> List[List[float]]:
        # 3MF transform: 12 值 = 3x4 行主序（前 3 列线性，第 4 列平移）  / 3MF transform: 12 values = 3x4 row-major (first 3 columns linear, 4th translation)
        v = [float(x) for x in (t.get("transform", "")).split()]
        if len(v) != 12:
            return [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0]]
        return [[v[0], v[1], v[2], v[3]], [v[4], v[5], v[6], v[7]],
                [v[8], v[9], v[10], v[11]]]

    # ElementTree 的 ".//a/b" 深路径不匹配，全部用直接路径  / ElementTree's ".//a/b" deep paths do not match; use direct paths throughout
    objects = {o.get("id"): o for o in root.findall("m:resources/m:object", ns)}
    verts: List[Vec] = []
    faces: List[Tri] = []

    def emit_object(obj: ET.Element, world: Optional[List[List[float]]]) -> None:
        mesh = obj.find("m:mesh", ns)
        if mesh is not None:
            base = len(verts)
            ov = mesh.findall("m:vertices/m:vertex", ns)
            for v in ov:
                p = (float(v.get("x")) * unit_scale, float(v.get("y")) * unit_scale,
                     float(v.get("z")) * unit_scale)
                verts.append(_mat_apply(world, p))
            for tri in mesh.findall("m:triangles/m:triangle", ns):
                a, b_, c = (int(tri.get("v1")), int(tri.get("v2")), int(tri.get("v3")))
                if max(a, b_, c) < len(ov):
                    faces.append((base + a, base + b_, base + c))
        for comp in obj.findall("m:components/m:component", ns):
            child = objects.get(comp.get("objectid"))
            if child is not None:
                local = parse_matrix(comp)
                world2 = _mat_mul(world, local) if world else local
                emit_object(child, world2)

    for item in root.findall("m:build/m:item", ns):
        obj = objects.get(item.get("objectid"))
        if obj is not None:
            emit_object(obj, parse_matrix(item))
    return Mesh([(v[0], v[1], v[2]) for v in verts], faces,
                os.path.splitext(os.path.basename(path))[0])


def write_3mf(mesh: Mesh, path: str, unit: str = "millimeter") -> Dict[str, Any]:
    """写最小合法 3MF 包（Content_Types + rels + 3D/3dmodel.model）。 / Writes a minimal valid 3MF package (Content_Types + rels + 3D/3dmodel.model)."""
    import xml.etree.ElementTree as ET
    ns = _3MF_NS
    def q(tag: str) -> str:
        return "{%s}%s" % (ns, tag)
    ET.register_namespace("", ns)
    model = ET.Element(q("model"), {"unit": unit})
    resources = ET.SubElement(model, q("resources"))
    obj = ET.SubElement(resources, q("object"), {"id": "1", "type": "model"})
    mesh_el = ET.SubElement(obj, q("mesh"))
    verts_el = ET.SubElement(mesh_el, q("vertices"))
    for v in mesh.vertices:
        ET.SubElement(verts_el, q("vertex"), {"x": "%.6f" % v[0], "y": "%.6f" % v[1],
                                              "z": "%.6f" % v[2]})
    tris_el = ET.SubElement(mesh_el, q("triangles"))
    faces = [f for f in mesh.faces if max(f) < len(mesh.vertices)]
    for a, b_, c in faces:
        ET.SubElement(tris_el, q("triangle"), {"v1": str(a), "v2": str(b_), "v3": str(c)})
    build = ET.SubElement(model, q("build"))
    ET.SubElement(build, q("item"), {"objectid": "1"})

    content_types = ('<?xml version="1.0" encoding="UTF-8"?>'
                     '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                     '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                     '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
                     '</Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Target="/3D/3dmodel.model" Id="rel0" '
            'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>'
            '</Relationships>')
    model_xml = ('<?xml version="1.0" encoding="UTF-8"?>'
                 + ET.tostring(model, encoding="unicode"))
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("3D/3dmodel.model", model_xml)
    return {"dst": os.path.abspath(path), **mesh.info(), "unit": unit}


# ------------------------------------------------- 调度  / dispatch

READERS = {
    "obj": read_obj, "stl": read_stl, "ast": read_stl,
    "ply": read_ply, "off": read_off,
    "glb": read_glb, "gltf": read_gltf, "3mf": read_3mf,
}

WRITERS = {
    "obj": write_obj, "stl": write_stl, "ply": write_ply,
    "off": write_off, "glb": write_glb, "3mf": write_3mf,
}


def read_model(path: str) -> Mesh:
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    reader = READERS.get(ext)
    if reader is None:
        raise ValueError(tr("不支持的 3D 格式: .%s（支持 %s）")
                         % (ext, "/".join(sorted(READERS))))
    return reader(path)


def model_convert(src: str, dst: str) -> Dict[str, Any]:
    """obj / stl / ply / off / glb / gltf / 3mf 任意互转。 / Converts freely among obj / stl / ply / off / glb / gltf / 3mf."""
    mesh = read_model(src)
    ext = os.path.splitext(dst)[1].lower().lstrip(".")
    writer = WRITERS.get(ext)
    if writer is None:
        raise ValueError(tr("不支持的 3D 输出格式: .%s（支持 %s）")
                         % (ext, "/".join(sorted(WRITERS))))
    return writer(mesh, dst)


# ---------------------------------------------------------------- HTML → docx

class _HtmlCollector(HTMLParser):
    """把 HTML 收集成轻量块列表：标题/段落/列表/表格/图片/链接。 / Collects HTML into a lightweight block list: headings/paragraphs/lists/tables/images/links."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: List[Dict[str, Any]] = []
        self._stack: List[str] = []
        self._buf: List[str] = []
        self._cell: Optional[List[str]] = None
        self._row: Optional[List[List[str]]] = None
        self._skip = 0  # title/style/script 等非正文标签深度 / depth of non-body tags (title/style/script)

    def _flush(self) -> None:
        text = re.sub(r"\s+", " ", "".join(self._buf)).strip()
        self._buf = []
        if not text:
            return
        tag = self._stack[-1] if self._stack else "p"
        if self._cell is not None:
            self._cell.append(text)
        else:
            self.blocks.append({"type": "text", "tag": tag, "text": text})

    def handle_starttag(self, tag: str, attrs) -> None:
        attrs = dict(attrs)
        if tag in ("title", "style", "script"):
            self._skip += 1
            return
        if self._skip:
            return
        if tag in ("p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "li", "blockquote"):
            self._flush()
            self._stack.append(tag)
        elif tag == "br":
            self._buf.append("\n")
        elif tag == "img":
            self._flush()
            self.blocks.append({"type": "image", "src": attrs.get("src", ""),
                                "alt": attrs.get("alt", "")})
        elif tag == "table":
            self._flush()
            self.blocks.append({"type": "table_start"})
            self._row = []
        elif tag == "tr":
            self._row = []
        elif tag == "td" or tag == "th":
            self._flush()
            self._cell = []
        elif tag == "a" and attrs.get("href"):
            self._buf.append("[%s] " % attrs["href"])

    def handle_endtag(self, tag: str) -> None:
        if tag in ("title", "style", "script"):
            self._skip = max(0, self._skip - 1)
            return
        if self._skip:
            return
        if tag == "td" or tag == "th":
            self._flush()
            if self._cell is not None and self._row is not None:
                self._row.append("".join(self._cell))
            self._cell = None
        elif tag == "tr":
            self._flush()
            if self._row is not None:
                self.blocks.append({"type": "row", "cells": self._row})
            self._row = None
        elif tag == "table":
            self._flush()
            self.blocks.append({"type": "table_end"})
            self._row = None
        elif self._stack and tag == self._stack[-1]:
            self._flush()
            self._stack.pop()

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self._buf.append(data)

    def finish(self) -> List[Dict[str, Any]]:
        self._flush()
        return self.blocks


def parse_html(source: str, is_file: bool = False) -> List[Dict[str, Any]]:
    if is_file:
        with open(source, "r", encoding="utf-8", errors="replace") as fh:
            source = fh.read()
    c = _HtmlCollector()
    c.feed(source)
    return c.finish()


def html_to_docx(source: str, dst: str, is_file: bool = False,
                 image_dir: Optional[str] = None) -> Dict[str, Any]:
    """HTML → docx：标题/段落/列表/表格/图片（本地路径或 data URI）。 / HTML -> docx: headings/paragraphs/lists/tables/images (local paths or data URIs)."""
    from docx import Document
    from docx.shared import Inches
    blocks = parse_html(source, is_file)
    doc = Document()
    counts = {"paragraph": 0, "table": 0, "image": 0, "skipped_image": 0}
    rows: List[List[str]] = []
    heading_map = {"h1": 1, "h2": 2, "h3": 3, "h4": 4, "h5": 5, "h6": 6}
    for b in blocks:
        if b["type"] == "text":
            tag = b["tag"]
            text = b["text"]
            if tag in heading_map:
                doc.add_heading(text, level=heading_map[tag])
            elif tag == "li":
                doc.add_paragraph(text, style="List Bullet")
            elif tag == "blockquote":
                doc.add_paragraph(text, style="Quote")
            else:
                doc.add_paragraph(text)
            counts["paragraph"] += 1
        elif b["type"] == "table_start":
            rows = []
        elif b["type"] == "row":
            rows.append(b["cells"])
        elif b["type"] == "table_end":
            if rows:
                cols = max(len(r) for r in rows)
                table = doc.add_table(rows=len(rows), cols=cols)
                table.style = "Table Grid"
                for i, row in enumerate(rows):
                    for j, val in enumerate(row):
                        table.cell(i, j).text = val
                counts["table"] += 1
            rows = []
        elif b["type"] == "image":
            blob = _resolve_image(b["src"], is_file and source, image_dir)
            if blob:
                name = "img%d.png" % counts["image"]
                tmp = os.path.join(os.path.dirname(os.path.abspath(dst)), name)
                with open(tmp, "wb") as fh:
                    fh.write(blob)
                try:
                    doc.add_picture(tmp, width=Inches(4.5))
                    counts["image"] += 1
                finally:
                    try:
                        os.remove(tmp)
                    except OSError:
                        pass
            else:
                counts["skipped_image"] += 1
                if b["alt"]:
                    doc.add_paragraph(tr("[图片: %s]") % b["alt"])
    doc.save(dst)
    return {"src": source, "dst": os.path.abspath(dst),
            "bytes": os.path.getsize(dst), **counts}


def _resolve_image(src: str, html_path: Optional[str], image_dir: Optional[str]) -> Optional[bytes]:
    if not src:
        return None
    if src.startswith("data:"):
        try:
            return base64.b64decode(src.split(",", 1)[1])
        except Exception:
            return None
    candidates = [src]
    if html_path:
        candidates.insert(0, os.path.join(os.path.dirname(html_path), src))
    if image_dir:
        candidates.append(os.path.join(image_dir, src))
    for p in candidates:
        if os.path.isfile(p):
            with open(p, "rb") as fh:
                return fh.read()
    # 网络图片（http/https）：经 sidefile 协议下载（带缓存与大小上限）  / web images (http/https): downloaded via the sidefile protocol (cached, size-capped)
    if src.startswith(("http://", "https://")):
        try:
            from jsontool.sidefile import load_media
            return load_media({"$media": src, "kind": "url"}).data
        except Exception:
            return None
    return None


def html_plain_text(source: str, is_file: bool = False) -> str:
    """供预览面板用的纯文本抽取。 / Plain-text extraction for the preview panel."""
    blocks = parse_html(source, is_file)
    out = []
    for b in blocks:
        if b["type"] == "text":
            prefix = "# " if b["tag"].startswith("h") else ("- " if b["tag"] == "li" else "")
            out.append(prefix + b["text"])
        elif b["type"] == "image":
            out.append(tr("[图片] ") + b.get("alt", ""))
    return "\n".join(out)


# ---------------------------------------------------------------- Markdown 工具  / Markdown tools

#: markdown 库扩展：表格 / 代码块 / 删除线 / 任务列表  / markdown library extensions: tables / code blocks / strikethrough / task lists
_MD_EXTENSIONS = ["tables", "fenced_code", "sane_lists", "nl2br"]


def md_to_html(source: str, is_file: bool = False, full: bool = False) -> str:
    """Markdown → HTML。full=True 返回带样式的完整 HTML（供 WebEngine 预览/打印）。 / Markdown -> HTML. full=True returns a styled full HTML (for WebEngine preview/print)."""
    import markdown as _md
    if is_file:
        with open(source, "r", encoding="utf-8", errors="replace") as fh:
            source = fh.read()
    body = _md.markdown(source or "", extensions=_MD_EXTENSIONS)
    if not full:
        return body
    return (
        "<!DOCTYPE html><html><head><meta charset='utf-8'>"
        "<style>body{font-family:'Microsoft YaHei',sans-serif;line-height:1.6;"
        "max-width:900px;margin:32px auto;padding:0 20px;color:#222}"
        "h1,h2,h3{color:#1a3a6b}pre{background:#f4f6fa;padding:12px;border-radius:6px}"
        "code{font-family:Consolas,monospace}table{border-collapse:collapse}"
        "th,td{border:1px solid #ccc;padding:6px 12px}blockquote{color:#666;"
        "border-left:3px solid #5b9bd5;padding-left:12px;margin-left:0}</style>"
        "</head><body>%s</body></html>" % body
    )


def md_to_docx(source: str, dst: str, is_file: bool = False) -> Dict[str, Any]:
    """Markdown → docx：先转 HTML，再复用 html_to_docx 的块解析器。 / Markdown -> docx: convert to HTML first, then reuse html_to_docx's block parser."""
    html = md_to_html(source, is_file=is_file, full=False)
    rep = html_to_docx(html, dst, is_file=False, image_dir=None)
    rep["source_kind"] = "markdown"
    return rep


def html_to_md(source: str, is_file: bool = False) -> str:
    """HTML → Markdown：复用 parse_html 的块结构，输出轻量 md。 / HTML -> Markdown: reuses parse_html's block structure, outputs lightweight md."""
    blocks = parse_html(source, is_file)
    out: List[str] = []
    heading = {"h1": 1, "h2": 2, "h3": 3, "h4": 4, "h5": 5, "h6": 6}
    i = 0
    while i < len(blocks):
        b = blocks[i]
        if b["type"] == "text":
            tag = b["tag"]
            text = b["text"]
            if tag in heading:
                out.append("#" * heading[tag] + " " + text)
            elif tag == "li":
                out.append("- " + text)
            elif tag == "blockquote":
                out.append("> " + text)
            else:
                out.append(text)
            out.append("")
        elif b["type"] == "image":
            out.append("![%s](%s)" % (b.get("alt", ""), b.get("src", "")))
            out.append("")
        elif b["type"] == "table_start":
            rows: List[List[str]] = []
            i += 1
            while i < len(blocks) and blocks[i]["type"] == "row":
                rows.append(blocks[i]["cells"])
                i += 1
            if rows:
                cols = max(len(r) for r in rows)
                rows = [r + [""] * (cols - len(r)) for r in rows]
                out.append("| " + " | ".join(rows[0]) + " |")
                out.append("| " + " | ".join(["---"] * cols) + " |")
                for r in rows[1:]:
                    out.append("| " + " | ".join(r) + " |")
                out.append("")
            i -= 1
        i += 1
    return "\n".join(out).rstrip() + "\n"


def docx_to_md(path: str) -> str:
    """docx → Markdown：标题/段落/列表/表格/图片。 / docx -> Markdown: headings/paragraphs/lists/tables/images."""
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    doc = Document(path)
    out: List[str] = []
    heading = {"Heading 1": 1, "Heading 2": 2, "Heading 3": 3,
               "Heading 4": 4, "Heading 5": 5, "Heading 6": 6}
    img_i = 0
    for child in doc.element.body.iterchildren():
        if child.tag.endswith("}p"):
            p = Paragraph(child, doc)
            text = p.text.strip()
            if not text:
                continue
            style = p.style.name if p.style else "Normal"
            if style in heading:
                out.append("#" * heading[style] + " " + text)
            elif "List" in style:
                out.append("- " + text)
            elif "Quote" in style:
                out.append("> " + text)
            else:
                out.append(text)
            out.append("")
        elif child.tag.endswith("}tbl"):
            t = Table(child, doc)
            if t.rows:
                cols = len(t.columns)
                out.append("| " + " | ".join(c.text.strip() for c in t.rows[0].cells) + " |")
                out.append("| " + " | ".join(["---"] * cols) + " |")
                for r in t.rows[1:]:
                    out.append("| " + " | ".join(c.text.strip() for c in r.cells) + " |")
                out.append("")
    # 图片（python-docx 顺序无关，追加到末尾）  / images (python-docx is order-agnostic; appended at the end)
    for rel in doc.part.rels.values():
        if "image" in rel.reltype:
            img_i += 1
            out.append(tr("![图片%d](%s)") % (img_i, rel.target_ref))
    return "\n".join(out).rstrip() + "\n"


def md_plain_text(source: str, is_file: bool = False) -> str:
    """Markdown 纯文本（去掉 markdown 标记），供预览/摘要用。 / Markdown plain text (markup stripped), for preview/summary."""
    html = md_to_html(source, is_file=is_file, full=False)
    return html_plain_text(html)


# ---------------------------------------------------------------- 图片百宝箱  / image toolbox

def image_resize(src: str, dst: str, width: Optional[int] = None,
                 height: Optional[int] = None) -> Dict[str, Any]:
    """调整大小；只给一边则等比缩放。 / Resizes; with only one side given, scales proportionally."""
    from PIL import Image
    with Image.open(src) as im:
        w, h = im.size
        if width and height:
            size = (width, height)
        elif width:
            size = (width, max(1, round(h * width / w)))
        elif height:
            size = (max(1, round(w * height / h)), height)
        else:
            raise ValueError(tr("宽高至少给一个"))
        im.resize(size, Image.LANCZOS).save(dst)
    return {"src": src, "dst": os.path.abspath(dst), "size": list(size),
            "bytes": os.path.getsize(dst)}


def image_rotate(src: str, dst: str, degrees: float = 90,
                 hflip: bool = False, vflip: bool = False) -> Dict[str, Any]:
    """旋转（逆时针度数）与水平/垂直镜像，可组合。 / Rotate (degrees, counterclockwise) and horizontal/vertical mirror; composable."""
    from PIL import Image
    with Image.open(src) as im:
        out = im
        if degrees:
            out = out.rotate(degrees, expand=True)
        if hflip:
            out = out.transpose(Image.FLIP_LEFT_RIGHT)
        if vflip:
            out = out.transpose(Image.FLIP_TOP_BOTTOM)
        out.save(dst)
    return {"src": src, "dst": os.path.abspath(dst),
            "size": list(out.size), "bytes": os.path.getsize(dst)}


def image_crop(src: str, dst: str, left: int, top: int,
               right: int, bottom: int) -> Dict[str, Any]:
    """按 (left, top, right, bottom) 像素框裁切。 / Crops by a (left, top, right, bottom) pixel box."""
    from PIL import Image
    with Image.open(src) as im:
        box = (max(0, left), max(0, top), min(im.width, right), min(im.height, bottom))
        if box[2] <= box[0] or box[3] <= box[1]:
            raise ValueError(tr("裁切框为空: %r") % (box,))
        im.crop(box).save(dst)
    return {"src": src, "dst": os.path.abspath(dst), "box": list(box),
            "bytes": os.path.getsize(dst)}


def image_watermark(src: str, dst: str, text: str, *, opacity: int = 128,
                    font_size: int = 36, position: str = "br",
                    margin: int = 16, color=(255, 255, 255)) -> Dict[str, Any]:
    """文字水印。position: tl/tc/tr/ml/mc/mr/bl/bc/br。 / Text watermark. position: tl/tc/tr/ml/mc/mr/bl/bc/br."""
    from PIL import Image, ImageDraw, ImageFont
    if not text:
        raise ValueError(tr("水印文字不能为空"))
    with Image.open(src) as im:
        layer = Image.new("RGBA", im.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(layer)
        try:
            font = ImageFont.truetype("msyh.ttc", font_size)      # Windows 微软雅黑 / Windows Microsoft YaHei
        except Exception:
            try:
                font = ImageFont.truetype("simhei.ttf", font_size)
            except Exception:
                font = ImageFont.load_default()
        bbox = draw.textbbox((0, 0), text, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        pos_map = {
            "tl": (margin, margin), "tc": ((im.width - tw) // 2, margin),
            "tr": (im.width - tw - margin, margin),
            "ml": (margin, (im.height - th) // 2), "mc": ((im.width - tw) // 2, (im.height - th) // 2),
            "mr": (im.width - tw - margin, (im.height - th) // 2),
            "bl": (margin, im.height - th - margin), "bc": ((im.width - tw) // 2, im.height - th - margin),
            "br": (im.width - tw - margin, im.height - th - margin),
        }
        xy = pos_map.get(position, pos_map["br"])
        draw.text(xy, text, font=font, fill=color + (max(0, min(255, opacity)),))
        out = im.convert("RGBA")
        out.alpha_composite(layer)
        out.save(dst)
    return {"src": src, "dst": os.path.abspath(dst), "text": text,
            "position": position, "bytes": os.path.getsize(dst)}


def image_to_ico(src: str, dst: str,
                 sizes: Optional[List[int]] = None) -> Dict[str, Any]:
    """生成多尺寸 Windows 图标（默认 16/32/48/64/128/256）。 / Generates a multi-size Windows icon (default 16/32/48/64/128/256)."""
    from PIL import Image
    sizes = sizes or [16, 32, 48, 64, 128, 256]
    with Image.open(src) as im:
        im.save(dst, format="ICO", sizes=[(s, s) for s in sizes])
    return {"src": src, "dst": os.path.abspath(dst), "sizes": sizes,
            "bytes": os.path.getsize(dst)}


def image_to_base64(src: str, mime: Optional[str] = None) -> str:
    """图片 -> data URI（可直接贴进 HTML/CSS）。 / Image -> data URI (paste straight into HTML/CSS)."""
    import base64 as _b64
    if not mime:
        ext = os.path.splitext(src)[1].lstrip(".").lower() or "png"
        mime = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "svg": "image/svg+xml",
                "tif": "image/tiff"}.get(ext, "image/" + ext)
    with open(src, "rb") as fh:
        return "data:%s;base64,%s" % (mime, _b64.b64encode(fh.read()).decode("ascii"))


def base64_to_image(data_uri: str, dst: str) -> Dict[str, Any]:
    """data URI / 裸 base64 -> 图片文件。 / data URI / bare base64 -> image file."""
    import base64 as _b64
    raw = data_uri.split(",", 1)[1] if data_uri.startswith("data:") else data_uri
    data = _b64.b64decode(re.sub(r"\s+", "", raw))
    with open(dst, "wb") as fh:
        fh.write(data)
    from PIL import Image
    with Image.open(dst) as im:
        info = {"dst": os.path.abspath(dst), "size": list(im.size),
                "format": im.format, "bytes": os.path.getsize(dst)}
    return info


# ---------------------------------------------------------------- 编码 / 哈希 / 时间 / ID  / encoding / hash / time / ID

def b64_text(text: str, encode: bool = True) -> str:
    """文本 Base64 编/解码（UTF-8）。 / Text Base64 encode/decode (UTF-8)."""
    import base64 as _b64
    if encode:
        return _b64.b64encode(text.encode("utf-8")).decode("ascii")
    pad = text + "=" * (-len(text) % 4)
    return _b64.b64decode(pad).decode("utf-8", errors="replace")


def url_text(text: str, encode: bool = True) -> str:
    """URL 编/解码。 / URL encode/decode."""
    import urllib.parse as _up
    return _up.quote(text, safe="") if encode else _up.unquote(text)


def hash_text(text: str, algo: str = "md5") -> str:
    """md5 / sha1 / sha256 / sha512。"""
    import hashlib
    algo = algo.lower().replace("-", "")
    h = hashlib.new(algo)
    h.update(text.encode("utf-8"))
    return h.hexdigest()


def hash_file(path: str, algo: str = "md5") -> str:
    """大文件流式哈希。 / Streaming hash for large files."""
    import hashlib
    h = hashlib.new(algo.lower().replace("-", ""))
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def unicode_text(text: str, encode: bool = True) -> str:
    """文本 <-> \\uXXXX 转义。 / Text <-> \\uXXXX escaping."""
    if encode:
        return text.encode("unicode_escape").decode("ascii")
    return text.encode("ascii").decode("unicode_escape")


def radix_convert(value: str, from_base: int, to_base: int) -> str:
    """2/8/10/16 进制互转。 / Converts among base 2/8/10/16."""
    if from_base not in (2, 8, 10, 16) or to_base not in (2, 8, 10, 16):
        raise ValueError(tr("仅支持 2/8/10/16 进制"))
    n = int(value.strip(), from_base)
    spec = {2: "b", 8: "o", 10: "d", 16: "x"}[to_base]
    return format(n, spec)


def timestamp_convert(value: str, to_ts: bool = False) -> str:
    """Unix 时间戳 <-> 本地时间。to_ts=True 时把 'YYYY-MM-DD HH:MM:SS' 转时间戳。 / Unix timestamp <-> local time. With to_ts=True, 'YYYY-MM-DD HH:MM:SS' becomes a timestamp."""
    import datetime as _dt
    if to_ts:
        s = value.strip()
        fmt = "%Y-%m-%d %H:%M:%S" if len(s) > 10 else "%Y-%m-%d"
        return str(int(_dt.datetime.strptime(s, fmt).timestamp()))
    ts = float(value.strip())
    return _dt.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")


def uuid_gen(count: int = 1, upper: bool = False) -> List[str]:
    """生成 UUID4。 / Generates a UUID4."""
    import uuid as _uuid
    out = [str(_uuid.uuid4()) for _ in range(max(1, min(count, 1000)))]
    return [u.upper() for u in out] if upper else out


def password_gen(length: int = 16, upper: bool = True, digits: bool = True,
                 symbols: bool = True, count: int = 5) -> List[str]:
    """随机密码。 / Random password."""
    import random
    import string
    pool = string.ascii_lowercase
    if upper:
        pool += string.ascii_uppercase
    if digits:
        pool += string.digits
    if symbols:
        pool += "!@#$%^&*-_+="
    return ["".join(random.SystemRandom().choice(pool)
                    for _ in range(max(6, min(length, 128))))
            for _ in range(max(1, min(count, 50)))]


def json_format(text: str, indent: int = 2, compact: bool = False) -> str:
    """JSON 格式化 / 压缩；非法 JSON 抛 ValueError。 / JSON pretty-print / minify; invalid JSON raises ValueError."""
    import json as _json
    obj = _json.loads(text)
    if compact:
        return _json.dumps(obj, ensure_ascii=False,
                           separators=(",", ":"), sort_keys=False)
    return _json.dumps(obj, ensure_ascii=False, indent=max(0, indent))


# ---------------------------------------------------------------- 文本工具  / text tools

def text_dedupe(text: str, keep_order: bool = True) -> str:
    """删除重复行。 / Removes duplicate lines."""
    lines = text.splitlines()
    seen = set()
    out = []
    for ln in lines:
        key = ln
        if key not in seen:
            seen.add(key)
            out.append(ln)
    if keep_order:
        return "\n".join(out)
    return "\n".join(sorted(seen))


def text_sort_lines(text: str, reverse: bool = False,
                    numeric: bool = False) -> str:
    """行排序；numeric=True 时按行首数字排序。 / Sorts lines; with numeric=True, sorts by leading number."""
    lines = text.splitlines()
    if numeric:
        def key(ln):
            import re as _re
            m = _re.match(r"\s*[-+]?\d+(\.\d+)?", ln)
            return float(m.group()) if m else float("inf")
        lines.sort(key=key, reverse=reverse)
    else:
        lines.sort(reverse=reverse)
    return "\n".join(lines)


def text_remove_blank_lines(text: str) -> str:
    """删除空行（含纯空白行）。 / Removes empty lines (whitespace-only included)."""
    return "\n".join(ln for ln in text.splitlines() if ln.strip())


def text_extract(text: str, what: str = "url") -> str:
    """提取 URL / 邮箱 / 数字（每行一个）。 / Extracts URLs / emails / numbers (one per line)."""
    import re as _re
    patterns = {
        "url": r"https?://[^\s\"'<>()\[\]{}]+",
        "email": r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
        "number": r"[-+]?\d+(?:\.\d+)?",
    }
    pat = patterns.get(what)
    if not pat:
        raise ValueError(tr("what 仅支持 url/email/number"))
    found = _re.findall(pat, text)
    seen, out = set(), []
    for f in found:
        if f not in seen:
            seen.add(f)
            out.append(f)
    return "\n".join(out)


def text_stats(text: str) -> Dict[str, Any]:
    """字数统计：总字符/汉字/字母/数字/标点/行数/词数。 / Text stats: total chars/CJK chars/letters/digits/punctuation/lines/words."""
    import re as _re
    return {
        "chars": len(text),
        "han": len(_re.findall(r"[\u4e00-\u9fff]", text)),
        "letters": len(_re.findall(r"[A-Za-z]", text)),
        "digits": len(_re.findall(r"\d", text)),
        "punct": len(_re.findall(r"[^\w\s\u4e00-\u9fff]", text)),
        "lines": len(text.splitlines()),
        "words": len(text.split()),
        "nonblank_lines": len([ln for ln in text.splitlines() if ln.strip()]),
    }


def text_case(text: str, mode: str = "upper") -> str:
    """大小写：upper/lower/title/capitalize/swapcase。 / Case: upper/lower/title/capitalize/swapcase."""
    fn = {"upper": str.upper, "lower": str.lower, "title": str.title,
          "capitalize": str.capitalize, "swapcase": str.swapcase}.get(mode)
    if fn is None:
        raise ValueError(tr("mode 仅支持 upper/lower/title/capitalize/swapcase"))
    return fn(text)


def text_replace(text: str, old: str, new: str, regex: bool = False) -> Dict[str, Any]:
    """查找替换；regex=True 时 old 为正则。 / Find & replace; with regex=True, old is a regular expression."""
    import re as _re
    if regex:
        pattern = _re.compile(old)
        out, n = pattern.subn(new, text)
    else:
        n = text.count(old)
        out = text.replace(old, new)
    return {"text": out, "replacements": n}


def text_reverse(text: str) -> str:
    """文本反转（按字符）。 / Reverses text (per character)."""
    return text[::-1]


# ---------------------------------------------------------------- PDF 工具  / PDF tools

def pdf_read(path: str) -> Dict[str, Any]:
    """PDF 元数据 + 每页尺寸 + 字体/图片统计（pypdf，纯读）。 / PDF metadata + per-page sizes + font/image stats (pypdf, read-only)."""
    from pypdf import PdfReader
    reader = PdfReader(path)
    pages = []
    for i, page in enumerate(reader.pages):
        box = page.mediabox
        pages.append({"page": i + 1,
                      "width": round(float(box.width), 2),
                      "height": round(float(box.height), 2),
                      "rotation": getattr(page, "rotation", 0)})
    meta = {}
    try:
        meta = {k: str(v) for k, v in (reader.metadata or {}).items()
                if v is not None}
    except Exception:
        pass
    return {"pages": len(pages), "page_sizes": pages[:60],
            "metadata": meta, "encrypted": bool(reader.is_encrypted),
            "outline": len(reader.outline) if not reader.is_encrypted else 0,
            "bytes": os.path.getsize(path)}


def pdf_merge(paths: List[str], out: str) -> Dict[str, Any]:
    """多份 PDF 按顺序合并成一份。 / Merges multiple PDFs in order into one."""
    from pypdf import PdfWriter
    writer = PdfWriter()
    total = 0
    for path in paths:
        from pypdf import PdfReader
        r = PdfReader(path)
        for page in r.pages:
            writer.add_page(page)
            total += 1
    parent = os.path.dirname(os.path.abspath(out))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(out, "wb") as fh:
        writer.write(fh)
    return {"output": os.path.abspath(out), "inputs": len(paths),
            "pages": total, "bytes": os.path.getsize(out)}


def pdf_split(path: str, out_dir: str, *, mode: str = "every",
              ranges: str = "", chunk: int = 1) -> Dict[str, Any]:
    """PDF 切割：every=每页一份 / ranges=按页码范围 / chunk=每 N 页一份。 / PDF split: every=one per page / ranges=by page ranges / chunk=one per N pages."""
    from pypdf import PdfReader, PdfWriter
    reader = PdfReader(path)
    n = len(reader.pages)
    if mode == "ranges":
        groups = []
        for part in ranges.replace("，", ",").split(","):
            part = part.strip()
            if not part:
                continue
            a, _, b = part.partition("-")
            lo = int(a) - 1
            hi = int(b) if b else lo + 1
            groups.append((lo, hi))
    elif mode == "chunk":
        step = max(1, int(chunk))
        groups = [(i, min(i + step, n)) for i in range(0, n, step)]
    else:
        groups = [(i, i + 1) for i in range(n)]
    os.makedirs(out_dir, exist_ok=True)
    stem = os.path.splitext(os.path.basename(path))[0]
    written = []
    for idx, (lo, hi) in enumerate(groups, 1):
        lo, hi = max(0, lo), min(n, hi)
        if lo >= hi:
            continue
        writer = PdfWriter()
        for p in range(lo, hi):
            writer.add_page(reader.pages[p])
        dst = os.path.join(out_dir, "%s_%02d_%d-%d.pdf" % (stem, idx, lo + 1, hi))
        with open(dst, "wb") as fh:
            writer.write(fh)
        written.append({"file": os.path.basename(dst), "pages": hi - lo,
                        "bytes": os.path.getsize(dst)})
    return {"output_dir": os.path.abspath(out_dir), "source_pages": n,
            "mode": mode, "parts": written}


def pdf_render(path: str, out_dir: str, *, fmt: str = "png",
               dpi: int = 110, first: int = 1, last: int = 0) -> Dict[str, Any]:
    """PDF 页 → 图片（PyMuPDF），first/last 为 1 基页码，last=0 表示末页。 / PDF page -> image (PyMuPDF); first/last are 1-based page numbers, last=0 means the final page."""
    import pymupdf
    doc = pymupdf.open(path)
    n = len(doc)
    last = min(n, last or n)
    os.makedirs(out_dir, exist_ok=True)
    stem = os.path.splitext(os.path.basename(path))[0]
    written = []
    matrix = pymupdf.Matrix(dpi / 72.0, dpi / 72.0)
    for p in range(max(0, first - 1), last):
        pix = doc[p].get_pixmap(matrix=matrix, alpha=False)
        dst = os.path.join(out_dir, "%s_p%03d.%s" % (stem, p + 1, fmt))
        pix.save(dst)
        written.append(os.path.basename(dst))
    return {"output_dir": os.path.abspath(out_dir), "pages": n,
            "rendered": written, "fmt": fmt, "dpi": dpi}


def images_to_pdf(paths: List[str], out: str, *, page: str = "a4") -> Dict[str, Any]:
    """多张图片 → 一份 PDF（PyMuPDF）。page=a4|fit（fit=按图片尺寸）。 / Multiple images -> one PDF (PyMuPDF). page=a4|fit (fit = image size)."""
    import pymupdf
    doc = pymupdf.open()
    sizes = {"a4": (595, 842)}
    for path in paths:
        img = pymupdf.open(path)
        if img.page_count < 1:
            continue
        w, h = (img[0].rect.width, img[0].rect.height)
        pw, ph = sizes.get(page, (w, h))
        pg = doc.new_page(width=pw, height=ph)
        rect = pymupdf.Rect(0, 0, pw, ph)
        scale = min(pw / w, ph / h)
        rw, rh = w * scale, h * scale
        rect = pymupdf.Rect((pw - rw) / 2, (ph - rh) / 2,
                            (pw + rw) / 2, (ph + rh) / 2)
        pg.insert_image(rect, filename=path)
    parent = os.path.dirname(os.path.abspath(out))
    if parent:
        os.makedirs(parent, exist_ok=True)
    doc.save(out)
    doc.close()
    return {"output": os.path.abspath(out), "images": len(paths),
            "pages": len(paths), "bytes": os.path.getsize(out)}


# ---------------------------------------------------------------- Office 合成 / 切割  / Office merge / split

def _ooxml_doc(path: str):
    from ooxml_bridge.codec import open_document
    return open_document(path)


def office_merge(paths: List[str], out: str, *, mode: str = "semantic") -> Dict[str, Any]:
    """把多份同类型 Office 合一份。  / Merges multiple same-kind Office files into one.

    semantic: docx 串接 blocks、xlsx 合并 sheets、pptx 串接 slides；  / semantic: docx concatenates blocks, xlsx merges sheets, pptx concatenates slides;
    package:  只做包级 part 并置（同名 part 后者覆盖，适合搬运资源）。  / package: package-level part juxtaposition only (same-name parts: later wins; good for moving assets).
    """
    from ooxml_bridge import jsonio
    if not paths:
        raise ValueError(tr("没有输入文件"))
    first = _ooxml_doc(paths[0]).to_dict()
    kind = first.get("kind")
    ext = os.path.splitext(out)[1].lower().lstrip(".")
    if mode == "package":
        parts = {}
        for path in paths:
            doc = _ooxml_doc(path)
            data = jsonio.package_json(doc.package)
            for spec in data.get("parts", []):
                parts[spec["name"]] = spec
        merged = {"schema": 1, "kind": "package", "format": ext,
                  "defaults": {}, "overrides": {}, "parts": list(parts.values())}
        for path in paths:
            data = jsonio.package_json(_ooxml_doc(path).package)
            merged["defaults"].update(data.get("defaults", {}))
            merged["overrides"].update(data.get("overrides", {}))
        pkg = jsonio.package_from_json(merged)
    else:
        key = {"word": "blocks", "sheet": "sheets", "slide": "slides"}.get(kind)
        if not key:
            raise ValueError(tr("未知 Office 类型：%s") % kind)
        items = []
        used = set()
        for path in paths:
            data = _ooxml_doc(path).to_dict()
            for item in data.get(key, []):
                row = dict(item)
                if key == "sheets":
                    name = row.get("name") or "Sheet"
                    base = name
                    i = 2
                    while name in used:
                        name = "%s_%d" % (base, i)
                        i += 1
                    row["name"] = name
                    used.add(name)
                if key in ("sheets", "slides"):
                    row["index"] = len(items)
                items.append(row)
        first[key] = items
        from ooxml_bridge.docgen import build_from_semantic
        pkg = build_from_semantic(first)
    parent = os.path.dirname(os.path.abspath(out))
    if parent:
        os.makedirs(parent, exist_ok=True)
    pkg.save(out)
    return {"output": os.path.abspath(out), "inputs": len(paths),
            "kind": kind, "mode": mode, "bytes": os.path.getsize(out),
            "parts": len(pkg.parts)}


def office_split(path: str, out_dir: str, *, by: str = "auto") -> Dict[str, Any]:
    """Office 切割：docx 按 blocks 分段 / xlsx 按 sheet / pptx 按 slide。  / Office split: docx by blocks / xlsx by sheet / pptx by slide.

    by=int N 时表示每段最多 N 个 block（仅 docx）；sheet/slide 永远一份一个。  / with by=int N, each segment holds at most N blocks (docx only); sheet/slide are always one per piece.
    """
    from ooxml_bridge.docgen import build_from_semantic
    doc = _ooxml_doc(path)
    data = doc.to_dict()
    kind = data.get("kind")
    ext = data.get("format") or os.path.splitext(path)[1].lower().lstrip(".")
    stem = os.path.splitext(os.path.basename(path))[0]
    os.makedirs(out_dir, exist_ok=True)
    written = []
    if kind == "sheet":
        groups = [[s] for s in data.get("sheets", [])]
        unit = "sheet"
    elif kind == "slide":
        groups = [[s] for s in data.get("slides", [])]
        unit = "slide"
    elif kind == "word":
        blocks = data.get("blocks", [])
        try:
            step = max(1, int(by))
        except (TypeError, ValueError):
            step = 1
        groups = [blocks[i:i + step] for i in range(0, len(blocks), step)]
        unit = "blocks"
    else:
        raise ValueError(tr("未知 Office 类型：%s") % kind)
    for idx, group in enumerate(groups, 1):
        part = dict(data)
        if kind == "sheet":
            part["sheets"] = [dict(group[0], index=0)]
        elif kind == "slide":
            part["slides"] = [dict(group[0], index=0)]
        else:
            part["blocks"] = group
        pkg = build_from_semantic(part)
        dst = os.path.join(out_dir, "%s_%02d.%s" % (stem, idx, ext))
        pkg.save(dst)
        written.append({"file": os.path.basename(dst), "unit": unit,
                        "count": len(group), "bytes": os.path.getsize(dst)})
    return {"output_dir": os.path.abspath(out_dir), "kind": kind,
            "by": by, "parts": written}


# ---------------------------------------------------------------- 笔记桥  / notes bridge

def _nb_module():
    """按需注入 note-encode 目录（notesbridge 在项目根的兄弟包）。 / Injects the note-encode directory on demand (notesbridge is a sibling package of the project root)."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sibling = os.path.join(os.path.dirname(root), "note-encode")
    if os.path.isdir(sibling) and sibling not in sys.path:
        sys.path.insert(0, sibling)
    from notesbridge import convert
    return convert, root


def notes_read(path: str) -> Dict[str, Any]:
    """笔记文件 -> 统一模型摘要（不转换）。 / Note file -> unified-model summary (no conversion)."""
    nb, _ = _nb_module()
    from notesbridge import model
    data = nb.read_any(path)
    return {"source": nb.detect(path), "title": data.get("title"),
            "pages": len(data.get("pages", [])),
            "elements": sum(len(p.get("elements", [])) for p in data.get("pages", [])),
            "assets": sorted(data.get("assets", {})),
            "layers": len(data.get("layers", [])),
            "features": sorted(model.features_in_use(data))}


def notes_convert(path: str, target: str, out: str, *,
                  assume_yes: bool = True) -> Dict[str, Any]:
    """笔记格式互转。target ∈ hinote/goodnotes/one/json。 / Note format interconversion. target ∈ hinote/goodnotes/one/json."""
    nb, _ = _nb_module()
    data = nb.read_any(path)
    rep = nb.convert(data, target, out, assume_yes=assume_yes)
    rep["output"] = os.path.abspath(out)
    rep["bytes"] = os.path.getsize(out)
    return rep
