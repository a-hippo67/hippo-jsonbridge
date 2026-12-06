"""命令行：ooxml-bridge。  / Command line: ooxml-bridge.  / Command line: ooxml-bridge.

    ooxml-bridge to-json a.docx -o a.json          # 语义对象（给人看）  / semantic object (human-readable)  / semantic object (human-readable)
    ooxml-bridge to-json a.docx -o a.full.json --full  # 完整包（无损往返用）  / full package (for lossless roundtrip)  / full package (for lossless roundtrip)
    ooxml-bridge to-json a.docx -o a.slim.json --full --media   # 二进制 part 走 media/ 副文件  / binary parts go to media/ sidecars  / binary parts go to media/ sidecars
    ooxml-bridge to-json a.docx -o a.json.gz --full --gzip      # gzip 压缩输出  / gzip-compressed output  / gzip-compressed output
    ooxml-bridge from-json a.full.json -o b.docx
    ooxml-bridge from-json a.slim.json             # 副文件媒体按 JSON 所在目录解析  / sidecar media resolved relative to the JSON's directory  / sidecar media resolved relative to the JSON's directory
    ooxml-bridge inspect a.xlsx
    ooxml-bridge verify a.pptx
    ooxml-bridge parts a.docx
    ooxml-bridge extract a.docx --part /word/document.xml -o document.xml
    ooxml-bridge new docx -o empty.docx
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any, Dict, List, Optional

from . import jsonio
from .codec import detect_format, open_document
from .docgen import build_sheet, build_word
from .errors import BridgeError
from .opc import CONTENT_TYPES_PART, Package


def _out(text: str = "") -> None:
    try:
        sys.stdout.write(text + "\n")
    except UnicodeEncodeError:  # 老控制台兜底 / fallback for legacy consoles
        sys.stdout.write(text.encode("gbk", "replace").decode("gbk") + "\n")


def _fmt_size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return "%.1f %s" % (n, unit) if unit != "B" else "%d B" % n
        n /= 1024.0
    return str(n)


def _short_type(ctype: str) -> str:
    tail = ctype.rsplit(".", 1)[-1].rsplit("+", 1)[0]
    return tail or ctype


def _kind_label(fmt: str) -> str:
    return {"docx": "Word 文档", "xlsx": "Excel 工作簿", "pptx": "PowerPoint 演示"}.get(fmt, fmt)


# ------------------------------------------------------------------ 命令  / commands  / commands

def cmd_to_json(args) -> int:
    doc = open_document(args.input)
    pkg = doc.package
    fmt = detect_format(pkg)
    if args.full:
        out = args.output
        media_dir = None
        if getattr(args, "media", False):
            if not out:
                raise BridgeError("--media 需要副文件目录，请用 -o 指定输出 JSON 路径")
            json_dir = os.path.dirname(os.path.abspath(out))
            media_dir = os.path.join(json_dir, "media")
        data = jsonio.package_json(pkg, fmt, media_dir=media_dir)
    else:
        data = jsonio.semantic_json(doc)

    out = args.output
    if getattr(args, "gzip", False) and out and not out.endswith(".gz"):
        base = out[:-5] if out.endswith(".json") else out
        out = base + ".json.gz"

    if out:
        os.makedirs(os.path.dirname(os.path.abspath(out)) or ".", exist_ok=True)
        if out.endswith(".gz"):
            import gzip
            opener = lambda p: gzip.open(p, "wt", encoding="utf-8", newline="\n")
        else:
            opener = lambda p: open(p, "w", encoding="utf-8", newline="\n")
        # 流式写出，不整块转字符串（低内存友好）  / stream out; never converts whole blocks to strings (low-memory friendly)  / stream out; never converts whole blocks to strings (low-memory friendly)
        with opener(out) as fh:
            json.dump(data, fh, ensure_ascii=False, indent=args.indent)
            fh.write("\n")
        size = os.path.getsize(out)
        n_media = sum(1 for p in data.get("parts", []) if p.get("encoding") == "media") if args.full else 0
        label = "完整包" if args.full else "语义对象"
        _out("已写出 %s（%s，%s）" % (out, label, _fmt_size(size)))
        if getattr(args, "gzip", False) and not args.output.endswith(".gz"):
            _out("  gzip 已启用（自动加 .json.gz 后缀）")
        if n_media:
            _out("  副文件模式：%d 个二进制 part 挖到 %s/，JSON 主体已瘦身"
                 % (n_media, os.path.join(os.path.dirname(os.path.abspath(out)), "media")))
    else:
        _out(jsonio.dumps(data, indent=args.indent))
    return 0


def cmd_from_json(args) -> int:
    from jsontool import sidefile  # 同仓库依赖；缺了在 jsonio 里会给出友好报错 / same-repo dependency; jsonio reports a friendly error if missing
    data = jsonio.load(args.input)
    out = args.output
    if not out:
        fmt = None
        if jsonio.is_package_json(data):
            fmt = data.get("format")
        fmt = fmt or {"word": "docx", "sheet": "xlsx", "slide": "pptx"}.get(data.get("kind"))
        if not fmt:
            raise BridgeError("无法推断输出格式，请用 -o 指定文件名")
        base = os.path.splitext(os.path.basename(args.input))[0]
        if base.endswith(".json"):
            base = base[:-5]
        out = base + "." + fmt
    # 副文件媒体：相对路径相对 JSON 所在目录解析；媒体在包构造时加载  / sidecar media: relative paths resolved against the JSON's directory; media loaded at package build time  / sidecar media: relative paths resolved against the JSON's directory; media loaded at package build time
    with sidefile.base_dir_context(os.path.dirname(os.path.abspath(args.input))):
        sidefile.set_allow_net(not getattr(args, "no_net", False))
        try:
            pkg = jsonio.package_from_any_json(data)
        finally:
            sidefile.set_allow_net(True)
    problems = pkg.verify()
    if problems:
        _out("警告：生成的包有 %d 处结构问题" % len(problems))
        for item in problems[:5]:
            _out("  - " + item)
    pkg.save(out)
    _out("已生成 %s（%s，%d 个部件）" % (out, _fmt_size(os.path.getsize(out)), len(pkg.parts)))
    return 0


def cmd_inspect(args) -> int:
    doc = open_document(args.input)
    pkg = doc.package
    fmt = detect_format(pkg)
    if args.json:
        data = doc.to_dict()
        _out(jsonio.dumps(data, indent=2))
        return 0

    total = sum(p.size for p in pkg.parts.values())
    _out("文件    %s" % args.input)
    _out("格式    %s（%s）" % (fmt, _kind_label(fmt)))
    _out("主文档  %s" % pkg.main_part().name)
    _out("部件    %d 个 / %s" % (len(pkg.parts), _fmt_size(total)))
    rels = len(list(pkg.rels))
    _out("根关系  %d 条" % rels)

    if fmt == "docx":
        paras, tables = doc.paragraphs, doc.tables
        _out("内容    %d 段 / %d 表 / %d 图" % (len(paras), len(tables), len(doc.images)))
        _out("")
        _out("前几段：")
        for p in paras[:6]:
            style = ("[%s] " % p.style) if p.style else ""
            text = p.text if len(p.text) <= 60 else p.text[:57] + "..."
            _out("  %s%s" % (style, text or "（空段）"))
    elif fmt == "xlsx":
        _out("工作表  %s" % ", ".join(doc.sheetnames))
        for ws in doc.sheets:
            _out("  - %-10s %d 行 × %d 列  (%s)" % (ws.title, ws.max_row, ws.max_column, ws.dimensions))
            for ref in ("A1", "B1", "A2"):
                if ws.cell(ref).value is not None:
                    _out("      %s = %r" % (ref, ws.cell(ref).value))
    elif fmt == "pptx":
        _out("画布    %.1f × %.1f 英寸" % (doc.size_inches["width"], doc.size_inches["height"]))
        _out("幻灯片  %d 页" % len(doc.slides))
        for s in doc.slides:
            _out("  - 第 %d 页 [%s] %s" % (s.index + 1, s.layout_name, s.title or "（无标题）"))
            for shape in s.shapes:
                label = getattr(shape, "name", "") or shape.kind
                text = getattr(shape, "text", "")
                brief = text.replace("\n", " / ")
                if len(brief) > 50:
                    brief = brief[:47] + "..."
                _out("      %-12s %s" % (shape.kind, brief or label))

    problems = pkg.verify()
    _out("")
    _out("结构自检：%s" % ("通过" if not problems else "%d 处问题" % len(problems)))
    for item in problems[:5]:
        _out("  - " + item)
    return 0


def cmd_verify(args) -> int:
    pkg = Package.open(args.input)
    problems = pkg.verify()
    if problems:
        _out("✗ %s：%d 处结构问题" % (args.input, len(problems)))
        for item in problems:
            _out("  - " + item)
        return 1
    _out("✓ %s：%d 个部件，结构与关系全部可达" % (args.input, len(pkg.parts)))
    return 0


def cmd_parts(args) -> int:
    pkg = Package.open(args.input)
    _out("%-42s %-22s %10s  %s" % ("PART", "TYPE", "SIZE", "STATE"))
    _out("-" * 86)
    for part in pkg.iter_parts():
        label = "content-types" if part.name == CONTENT_TYPES_PART else _short_type(part.content_type)
        _out("%-42s %-22s %10s  %s" % (
            part.name if len(part.name) <= 42 else "..." + part.name[-39:],
            label,
            _fmt_size(part.size),
            "dirty" if part.dirty else "",
        ))
    _out("-" * 86)
    _out("%d parts, %s" % (len(pkg.parts), _fmt_size(sum(p.size for p in pkg.parts.values()))))
    return 0


def cmd_extract(args) -> int:
    pkg = Package.open(args.input)
    part = pkg.part(args.part)
    blob = part.bytes
    if args.output:
        with open(args.output, "wb") as fh:
            fh.write(blob)
        _out("已导出 %s -> %s（%s）" % (part.name, args.output, _fmt_size(len(blob))))
    else:
        if part.is_xml:
            _out(blob.decode("utf-8", "replace"))
        else:
            _out("（二进制部件 %d 字节，用 -o 保存到文件）" % len(blob))
    return 0


def cmd_new(args) -> int:
    if args.format == "docx":
        data = {
            "kind": "word",
            "title": "未命名文档",
            "blocks": [
                {"type": "paragraph", "text": "新文档", "style": "Heading1"},
                {"type": "paragraph", "text": "由 ooxml-bridge 从对象生成。"},
            ],
        }
        pkg = build_word(data)
    elif args.format == "xlsx":
        data = {
            "kind": "sheet",
            "title": "未命名工作簿",
            "sheets": [
                {"name": "Sheet1", "rows": [["项目", "数值"], ["示例", 1]]},
            ],
        }
        pkg = build_sheet(data)
    else:
        raise BridgeError("new 仅支持 docx / xlsx；pptx 请用模板或 add_slide()")
    pkg.save(args.output)
    _out("已生成 %s（%s）" % (args.output, _fmt_size(os.path.getsize(args.output))))
    return 0


# ------------------------------------------------------------------ 入口  / entry  / entry

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ooxml-bridge",
        description="把 docx/xlsx/pptx 摊成对象（JSON），再压回文件。",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("to-json", help="文档 -> JSON 对象表示")
    p.add_argument("input")
    p.add_argument("-o", "--output")
    p.add_argument("--full", action="store_true", help="输出完整包（可无损还原）")
    p.add_argument("--media", action="store_true",
                   help="完整包模式下二进制 part 写成 media/ 副文件，JSON 引用（需 -o）")
    p.add_argument("--gzip", action="store_true",
                   help="输出 gzip 压缩（自动加 .json.gz 后缀）")
    p.add_argument("--indent", type=int, default=2)
    p.set_defaults(func=cmd_to_json)

    p = sub.add_parser("from-json", help="JSON -> 文档（反转换）")
    p.add_argument("input")
    p.add_argument("-o", "--output")
    p.add_argument("--no-net", action="store_true",
                   help="禁止下载 url 类副文件媒体")
    p.set_defaults(func=cmd_from_json)

    p = sub.add_parser("inspect", help="查看结构与内容摘要")
    p.add_argument("input")
    p.add_argument("--json", action="store_true", help="直接输出语义 JSON")
    p.set_defaults(func=cmd_inspect)

    p = sub.add_parser("verify", help="结构自检（内容类型/关系可达性/XML 合法性）")
    p.add_argument("input")
    p.set_defaults(func=cmd_verify)

    p = sub.add_parser("parts", help="列出所有部件")
    p.add_argument("input")
    p.set_defaults(func=cmd_parts)

    p = sub.add_parser("extract", help="导出某个部件")
    p.add_argument("input")
    p.add_argument("--part", required=True, help="例如 /word/document.xml")
    p.add_argument("-o", "--output")
    p.set_defaults(func=cmd_extract)

    p = sub.add_parser("new", help="从零生成空文档")
    p.add_argument("format", choices=["docx", "xlsx"])
    p.add_argument("-o", "--output", required=True)
    p.set_defaults(func=cmd_new)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            pass
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except BridgeError as exc:
        _out("错误：%s" % exc)
        return 2
    except FileNotFoundError as exc:
        _out("文件不存在：%s" % exc.filename)
        return 2
    except Exception as exc:  # 不给用户抛 traceback，除非要看细节 / no traceback for users unless they ask for details
        if os.environ.get("OOXML_BRIDGE_DEBUG"):
            raise
        _out("失败：%s: %s" % (type(exc).__name__, exc))
        return 2


if __name__ == "__main__":
    sys.exit(main())
