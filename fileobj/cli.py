"""命令行。  / Command line.  / Command line.

    fileobj to-json a.docx -o a.json           # 文件 -> 对象  / file -> object  / file -> object
    fileobj to-json a.png -o a.json --no-native # 只要像素对象（不要原字节）  / pixel object only (no raw bytes)  / pixel object only (no raw bytes)
    fileobj from-json a.json -o b.docx          # 对象 -> 文件  / object -> file  / object -> file
    fileobj roundtrip a.mp3                     # 自证往返保真级别  / self-verify the roundtrip fidelity level  / self-verify the roundtrip fidelity level
    fileobj probe a.bin                         # 魔数识别  / magic-number detection  / magic-number detection
    fileobj formats                             # 支持清单  / supported formats  / supported formats
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Optional

from . import __version__, load, build, save, roundtrip
from .errors import FileObjError
from .probe import sniff
from .registry import all_handlers, all_extensions


def _out(text: str = "") -> None:
    try:
        sys.stdout.write(text + "\n")
    except UnicodeEncodeError:
        sys.stdout.write(text.encode("gbk", "replace").decode("gbk") + "\n")


def _fmt_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return "%d %s" % (n, unit) if unit == "B" else "%.1f %s" % (n, unit)
        n /= 1024.0
    return str(n)


def _strip_native(obj):
    """递归去掉 native 字段（图片像素级演示用）。 / Recursively strip ``native`` fields (for pixel-level image demos). / Recursively strip ``native`` fields (for pixel-level image demos)."""
    if isinstance(obj, dict):
        return {k: (None if k == "native" else _strip_native(v)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_strip_native(v) for v in obj]
    return obj


def cmd_to_json(args) -> int:
    obj = load(args.input, depth=args.depth, flat=args.flat)
    if args.no_native:
        obj = _strip_native(obj)
    text = json.dumps(obj, ensure_ascii=False, indent=args.indent)
    if args.output:
        with open(args.output, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text + "\n")
        _out("已写出 %s（%s，%s）" % (args.output, obj.get("format"),
                                    _fmt_size(len(text.encode("utf-8")))))
    else:
        _out(text)
    return 0


def cmd_from_json(args) -> int:
    with open(args.input, "r", encoding="utf-8") as fh:
        text = fh.read()
    obj = json.loads(text)
    out = args.output
    if not out:
        ext = obj.get("format", "bin")
        syn = {"jpeg": "jpg", "tiff": "tif", "tar+gzip": "tgz", "ooxml": "docx"}
        out = os.path.splitext(args.input)[0] + "." + syn.get(ext, ext)
    build(obj, out)
    _out("已生成 %s（%s，%s）" % (out, obj.get("format"), _fmt_size(os.path.getsize(out))))
    return 0


def cmd_probe(args) -> int:
    with open(args.input, "rb") as fh:
        head = fh.read(512)
    size = os.path.getsize(args.input)
    _out("文件    %s" % args.input)
    _out("大小    %s" % _fmt_size(size))
    _out("魔数    %s" % sniff(head))
    _out("扩展名  %s" % os.path.splitext(args.input)[1].lstrip(".").lower() or "(无)")
    return 0


def _summarize(obj: dict, indent: int = 0) -> None:
    pad = "  " * indent
    kind = obj.get("kind", "?")
    fmt = obj.get("format", "")
    meta = obj.get("meta") or {}
    bits = ["%s%s (%s)" % (pad, kind, fmt)]
    for key in ("size", "sha256"):
        if key in meta:
            bits[-1] += " %s=%s" % (key, meta[key][:16] + "..." if key == "sha256" else meta[key])
    _out(bits[-1])
    content = obj.get("content") or {}
    if kind == "zip-tree":
        for entry in content.get("entries") or []:
            if entry.get("dir"):
                _out("%s  %s/ (dir)" % (pad, entry["name"]))
                continue
            if "object" in entry:
                _out("%s  %s" % (pad, entry["name"]))
                _summarize(entry["object"], indent + 2)
            else:
                _out("%s  %s  %s B  sha=%s..." % (pad, entry["name"],
                                                  entry.get("size"), entry.get("sha256", "")[:8]))
    elif kind in ("text", "json", "markup"):
        text = content.get("text", "")
        head = text[:60].replace("\n", "\\n")
        _out("%s  %d chars: %s%s" % (pad, len(text), head, "..." if len(text) > 60 else ""))
    elif kind == "tar-tree":
        for entry in content.get("entries") or []:
            _out("%s  %s  %s B" % (pad, entry["name"], entry.get("size")))
    elif kind == "ooxml-package":
        pkg = content.get("package") or {}
        _out("%s  native=%s parts=%d" % (pad, "yes" if content.get("native") else "no",
                                         len(pkg.get("parts") or [])))
    elif kind == "image":
        _out("%s  %sx%s %s  native=%s pixels=%s" % (
            pad, meta.get("width"), meta.get("height"), meta.get("mode"),
            "yes" if content.get("native") else "no",
            "yes" if content.get("pixels") else "no"))
    elif kind == "audio-pcm":
        _out("%s  %sch %sHz %sbit %ss" % (pad, content.get("channels"),
                                          content.get("sample_rate"), content.get("bits"),
                                          content.get("duration_seconds")))
    elif kind == "binary":
        _out("%s  base64 %s B" % (pad, content.get("size")))


def cmd_tree(args) -> int:
    obj = load(args.input, depth=args.depth, flat=args.flat)
    _summarize(obj)
    return 0


def cmd_roundtrip(args) -> int:
    report = roundtrip(args.input, depth=args.depth)
    mark = {"byte-identical": "✓ 逐字节一致", "content-level": "≈ 内容级一致",
            "rebuilt": "↻ 已重建"}[report["verdict"]]
    _out("%-46s %-6s %s" % (os.path.basename(args.input), report["format"], mark))
    _out("  对象声明的保真: %s | 实测: %s" % (report["claimed_lossless"], report["verdict"]))
    if not report["byte_identical"]:
        _out("  源   sha256: %s" % report["source_sha256"])
        _out("  重建 sha256: %s" % report["rebuilt_sha256"])
    return 0 if report["byte_identical"] or report["verdict"] == "content-level" else 1


def cmd_formats(args) -> int:
    _out("%-18s %-22s %-8s %s" % ("KIND", "扩展名", "往返", "说明"))
    _out("-" * 100)
    for handler in sorted(all_handlers(), key=lambda h: (h.kind, h.name)):
        exts = ",".join(handler.extensions) or "(*)"
        loss = {True: "字节级", "content": "内容级", False: "有损"}.get(handler.lossless, "?")
        _out("%-18s %-22s %-8s %s" % (handler.kind, exts, loss, handler.description[:48]))
    _out("-" * 100)
    _out("共 %d 个处理器，覆盖扩展名 %d 个" % (len(all_handlers()), len(all_extensions())))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="fileobj", description="文件 <-> JSON 对象双向转换")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("to-json", help="文件 -> JSON 对象")
    p.add_argument("input")
    p.add_argument("-o", "--output")
    p.add_argument("--depth", type=int, default=3, help="嵌套对象化层数")
    p.add_argument("--flat", action="store_true", help="不递归，全部 base64")
    p.add_argument("--no-native", action="store_true", help="去掉原字节（纯像素/结构对象）")
    p.add_argument("--indent", type=int, default=2)
    p.set_defaults(func=cmd_to_json)

    p = sub.add_parser("from-json", help="JSON 对象 -> 文件")
    p.add_argument("input")
    p.add_argument("-o", "--output")
    p.set_defaults(func=cmd_from_json)

    p = sub.add_parser("probe", help="魔数识别")
    p.add_argument("input")
    p.set_defaults(func=cmd_probe)

    p = sub.add_parser("tree", help="打印对象树摘要")
    p.add_argument("input")
    p.add_argument("--depth", type=int, default=3)
    p.add_argument("--flat", action="store_true")
    p.set_defaults(func=cmd_tree)

    p = sub.add_parser("roundtrip", help="往返自证")
    p.add_argument("input")
    p.add_argument("--depth", type=int, default=3)
    p.set_defaults(func=cmd_roundtrip)

    p = sub.add_parser("formats", help="支持的格式清单")
    p.set_defaults(func=cmd_formats)
    return parser


def main(argv: Optional[list] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            pass
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except FileObjError as exc:
        _out("错误：%s" % exc)
        return 2
    except FileNotFoundError as exc:
        _out("文件不存在：%s" % exc.filename)
        return 2
    except Exception as exc:
        if os.environ.get("FILEOBJ_DEBUG"):
            raise
        _out("失败：%s: %s" % (type(exc).__name__, exc))
        return 2


if __name__ == "__main__":
    sys.exit(main())
