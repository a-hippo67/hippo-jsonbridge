"""jsontool 命令行入口。  / jsontool command-line entry.

    python -m jsontool groups# 列出命名空间 / list namespaces
    python -m jsontool to-json a.docx -o a.json# 文件 -> JSON / file -> JSON
    python -m jsontool tran a.json -o b.docx# JSON -> 文件 / JSON -> file
    python -m jsontool roundtrip a.wav# 往返自证 / self-verifying roundtrip
    python -m jsontool word to-json a.docx# 带命名空间限定 / namespace-qualified
    python -m jsontool anim-sample math -o s.json# 导出示例动画场景 / export a sample animation scene
    python -m jsontool anim s.json -o demo.html# 动画 -> 自包含 HTML（带朗读声） / animation -> self-contained HTML (with speech)
    python -m jsontool anim s.json --gif preview.gif# 动画 -> GIF 预览 / animation -> GIF preview
    python -m jsontool anim s.json --mp4 demo.mp4 --fps 24# 动画 -> MP4（含旁白音轨） / animation -> MP4 (with narration track)
    python -m jsontool tts "你好" -o hello.wav# 文字朗读存 WAV / synthesize text to WAV
    python -m jsontool gui# 图形界面（PySide6 网页门户，缺省回退 Tkinter） / GUI (PySide6 web portal; falls back to Tkinter)
    python -m jsontool gui-tk# 强制启动老 Tkinter 界面（零依赖） / force the legacy Tkinter GUI (zero deps)
"""
from __future__ import annotations

import argparse
import json
import os
import sys

from . import __version__, groups, open_flow


def _out(text: str = "") -> None:
    sys.stdout.write(text + "\n")


def _load_json_file(path: str) -> dict:
    """读 JSON（.json.gz 自动按 gzip 解）。 / Read JSON (.json.gz auto-decompressed via gzip)."""
    if path.endswith(".gz"):
        import gzip
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            return json.load(fh)
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def cmd_groups(_args) -> int:
    for name, exts in groups().items():
        _out("%-9s %s" % (name, " ".join(exts)))
    return 0


def _nullcontext():
    import contextlib
    return contextlib.nullcontext()


def cmd_to_json(args) -> int:
    import gc as _gc
    import gzip as _gzip
    from . import spill as _spill
    low = getattr(args, "low_mem", False) or _spill.low_mem_enabled()
    if low:
        _spill.set_low_mem(True)
    watch = _spill.MemoryWatch() if low else None
    meta_size = None
    fmt = lossless = None
    with (watch or _nullcontext()):
        flow = open_flow(args.input, depth=args.depth, flat=args.flat)
        obj = flow.json()
        out = args.output or os.path.splitext(args.input)[0] + ".json"
        sidecars: list = []
        if getattr(args, "media", False):
            from .sidefile import export_sidecars
            obj, sidecars = export_sidecars(obj, os.path.dirname(os.path.abspath(out)))
        if getattr(args, "gzip", False) and not out.endswith(".gz"):
            base = out[:-5] if out.endswith(".json") else out
            out = base + ".json.gz"
        opener = _gzip.open if out.endswith(".gz") else open
        meta = flow.obj["meta"]
        meta_size = meta.get("size") if isinstance(meta, dict) else None
        fmt = obj["format"]
        lossless = obj.get("lossless")
        with opener(out, "wt", encoding="utf-8", newline="\n") as fh:
            json.dump(obj, fh, ensure_ascii=False, indent=args.indent)  # 流式，不整块转字符串 / streamed; never converts whole blocks to strings
            fh.write("\n")
        del obj
        _gc.collect()
    _out("已导出 %s（%s，format=%s lossless=%s）"
         % (out, meta_size, fmt, lossless))
    for p in sidecars:
        _out("  副文件: %s" % p)
    if sidecars:
        _out("  共 %d 个副文件，JSON 主体已瘦身" % len(sidecars))
    if watch is not None:
        _out("  低内存: 峰值 %.2f MB（tracemalloc）" % watch.peak_mb)
    return 0


def cmd_tran(args) -> int:
    import gc as _gc
    from . import sidefile
    from . import spill as _spill
    low = getattr(args, "low_mem", False) or _spill.low_mem_enabled()
    if low:
        _spill.set_low_mem(True)
        rep = _spill.low_mem_convert(
            args.input, args.output, group=getattr(args, "group", None),
            no_net=getattr(args, "no_net", False))
        _out("已生成 %s（%d 字节）" % (rep["output"], rep["size"]))
        _out("  低内存: 峰值 %.2f MB（tracemalloc）" % rep.get("peak_mb", 0.0))
        return 0
    obj = _load_json_file(args.input)
    ns = None
    if args.group:
        import jsontool
        ns = getattr(jsontool, args.group)
    else:
        ext = os.path.splitext(args.output)[1].lstrip(".").lower()
        ns = _ns_for_ext(ext)
    # 副文件基准目录 = 输入 JSON 所在目录；网络媒体默认允许  / sidecar base dir = folder of the input JSON; network media allowed by default
    sidefile.set_base_dir(os.path.dirname(os.path.abspath(args.input)))
    sidefile.set_allow_net(not getattr(args, "no_net", False))
    flow = ns.tran(obj, args.output)
    rep = flow.done()
    del obj
    _gc.collect()
    _out("已生成 %s（%d 字节）" % (rep["output"], rep["size"]))
    return 0


def _ns_for_ext(ext: str):
    from . import _find
    try:
        return _find(ext)
    except Exception:
        raise SystemExit("不认识扩展名 .%s —— 先跑 `jsontool groups`" % ext)


def cmd_external(args) -> int:
    import gc as _gc
    from . import external
    from . import spill as _spill
    obj = _load_json_file(args.input)
    low = getattr(args, "low_mem", False) or _spill.low_mem_enabled()
    with _spill.MemoryWatch() if low else _nullcontext():
        if low:
            stage = _spill.spill(obj, gzip_on=True)
            del obj
            _gc.collect()
            obj = _spill.unspill(stage)
            os.remove(stage)
        paths = external.export_external(
            obj, args.output, base_dir=os.path.dirname(os.path.abspath(args.input)),
            allow_net=not getattr(args, "no_net", False))
        del obj
        _gc.collect()
    _out("已装配 %d 个外接文件 -> %s" % (len(paths), args.output))
    for p in paths:
        _out("  " + p)
    return 0


def cmd_roundtrip(args) -> int:
    from . import spill as _sp
    if getattr(args, "low_mem", False) or _sp.low_mem_enabled():
        from .spill import low_mem_roundtrip
        rep = low_mem_roundtrip(args.input)
        _out("%-14s verdict=%-14s byte_identical=%s claimed=%s peak=%.2fMB"
             % (os.path.basename(args.input), rep["verdict"],
                rep["byte_identical"], rep["claimed_lossless"],
                rep.get("peak_mb", 0.0)))
        return 0 if rep["verdict"] in ("byte-identical", "content-level") else 2
    flow = open_flow(args.input)
    flow.roundtrip(args.input)
    rep = flow.done()
    _out("%-14s verdict=%-14s byte_identical=%s claimed=%s"
         % (os.path.basename(args.input), rep["verdict"],
            rep["byte_identical"], rep["claimed_lossless"]))
    return 0 if rep["verdict"] in ("byte-identical", "content-level") else 2


def cmd_gui(_args) -> int:
    """默认图形界面：优先 PySide6 网页门户，依赖缺失时回退 Tkinter。 / Default GUI: PySide6 portal first, Tkinter fallback when deps are missing."""
    try:
        from qtgui.app import main
    except Exception as exc:  # PySide6 / QtWebEngine 不可用
        _out("PySide6 门户不可用（%s），回退到 Tkinter 界面" % exc)
        from .gui import main
        main()
        return 0
    return main()


def cmd_gui_tk(_args) -> int:
    """强制启动零依赖的 Tkinter 界面（旧入口）。 / Force the zero-dependency Tkinter UI (legacy entry)."""
    from .gui import main
    main()
    return 0


def cmd_anim_sample(args) -> int:
    from . import anim
    scene = anim.sample_scene(args.name)
    out = args.output or (args.name + ".scene.json")
    anim.dumps(scene, out)
    _out("示例场景已写出 %s（%d 个元素，%d 个动作）"
         % (out, len(scene["sprites"]), len(scene["timeline"])))
    return 0


def cmd_anim(args) -> int:
    from . import anim, animrender
    try:
        scene = _load_json_file(args.input)
        anim.validate_scene(scene)
    except ValueError as exc:
        _out("场景不合法：%s" % exc)
        return 2
    except Exception as exc:
        _out("读不了场景（%s: %s）" % (type(exc).__name__, exc))
        return 2
    info = anim.scene_info(scene)
    _out("场景：%d 元素 / %d 动作 / %d 旁白，预计 %.1fs（TTS %s）"
         % (info["sprites"], info["actions"], info["narrations"],
            info["duration_estimate"], "可用" if info["tts_available"] else "不可用（合成音退化）"))
    code = 0
    if args.gif:
        rep = animrender.render_gif(scene, args.gif, fps=args.fps,
                                    scale=args.scale, use_tts=not args.no_tts)
        _out("GIF  -> %s（%d 帧，%.1fKB）" % (rep["dst"], rep["frames"], rep["size"] / 1024))
    if args.mp4:
        try:
            rep = animrender.anim_to_mp4(scene, args.mp4, fps=args.fps,
                                         scale=args.scale, use_tts=not args.no_tts)
        except RuntimeError as exc:
            _out("MP4  失败：%s" % exc)
            code = 2
        else:
            _out("MP4  -> %s（%d 帧 @%dfps，时长 %.1fs，声音=%s，%.0fKB）"
                 % (rep["dst"], rep["frames"], rep["fps"], rep["duration"],
                    "有" if rep["audio"] else "无", rep["size"] / 1024))
    out_html = args.output
    if not out_html and not args.gif and not args.mp4:
        out_html = os.path.splitext(args.input)[0] + ".html"
    if out_html:
        rep = animrender.anim_to_html(scene, out_html, use_tts=not args.no_tts)
        _out("HTML -> %s（时长 %.1fs，%d 段旁白，%.0fKB，声音=%s）"
             % (rep["dst"], rep["duration"], rep["narrations"], rep["size"] / 1024,
                "真朗读" if rep["tts"] else "合成音"))
        code = 2 if not rep["tts"] and not args.no_tts else 0
    return code


def cmd_anim3d_sample(args) -> int:
    from . import anim3d
    try:
        scene = anim3d.sample_scene(args.name)
    except ValueError as exc:
        _out("失败：%s" % exc)
        return 2
    out = args.output or (args.name + ".anim3d.json")
    anim3d.dumps(scene, out)
    info = anim3d.scene_info(scene)
    _out("已写出 %s（%d 物体 / %d 动作 / %d 形状，预计 %.1fs）"
         % (out, info["objects"], info["actions"], len(info["shapes"]),
            info["duration"]))
    return 0


def cmd_anim3d(args) -> int:
    from . import anim3d
    try:
        scene = _load_json_file(args.input)
        anim3d.validate_scene(scene)
    except Exception as exc:
        _out("读不了 3D 场景（%s: %s）" % (type(exc).__name__, exc))
        return 2
    info = anim3d.scene_info(scene)
    _out("3D 场景：%d 物体 / %d 动作 / %d 旁白，预计 %.1fs，形状 %s"
         % (info["objects"], info["actions"], info["narrations"],
            info["duration"], "/".join(info["shapes"])))
    code = 0
    if args.gif:
        rep = anim3d.render_gif(scene, args.gif, fps=args.fps, scale=args.scale)
        _out("GIF  -> %s（%d 帧，%.1fKB）"
             % (rep["dst"], rep["frames"], rep["size"] / 1024))
    if args.mp4:
        try:
            rep = anim3d.anim3d_to_mp4(scene, args.mp4, fps=max(args.fps, 12),
                                       scale=args.scale, use_tts=not args.no_tts)
        except RuntimeError as exc:
            _out("MP4  失败：%s" % exc)
            code = 2
        else:
            _out("MP4  -> %s（%d 帧 @%dfps，%.1fs，声音=%s，%.0fKB）"
                 % (rep["dst"], rep["frames"], rep["fps"], rep["duration"],
                    "有" if rep["audio"] else "无", rep["size"] / 1024))
    out_html = args.output
    if not out_html and not args.gif and not args.mp4:
        out_html = os.path.splitext(args.input)[0] + ".html"
    if out_html:
        rep = anim3d.anim3d_to_html(scene, out_html, fps=args.fps, scale=args.scale)
        _out("HTML -> %s（%d 帧，%.0fKB，声音=%s）"
             % (rep["dst"], rep["frames"], rep["size"] / 1024,
                "有" if rep["audio"] else "无"))
    return code


def cmd_tts(args) -> int:
    from . import tts
    rep = tts.speak(args.text, args.output, rate=args.rate, lang=args.lang)
    _out("%s -> %s（%.2fs，引擎=%s%s）"
         % (args.text[:20], rep["wav"], rep["duration"], rep["engine"],
            "" if not rep["synth"] else "，pyttsx3 缺失，退化为合成音"))
    return 0 if not rep["synth"] else 2


def cmd_qt(_args) -> int:
    from qtgui.app import main
    return main()


def cmd_web(args) -> int:
    """启动本地 Web 工作台（CLI/GUI/Web 共用 web.service）。 / Start the local web workbench (CLI/GUI/Web share web.service)."""
    from web.server import serve
    serve(args.host, args.port, args.root)
    return 0


def cmd_doc(args) -> int:
    """从 CLI 操作共享工作区的对象（与 Web/GUI 互通）。 / Operate shared-workspace objects from the CLI (interops with Web/GUI)."""
    from web.service import Service
    s = Service(args.root)
    act = args.action
    if act == "list":
        rep = s.list()
        for d in rep["data"].get("docs", []):
            _out("%s  %-24s %s" % (d["id"], d.get("name", ""), d.get("format") or ""))
    elif act == "get":
        rep = s.get(args.id)
        if rep["ok"]:
            _out(json.dumps(rep["data"]["object"], ensure_ascii=False, indent=2))
    elif act == "put":
        with open(args.input, "r", encoding="utf-8") as fh:
            obj = json.load(fh)
        rep = s.put(obj, doc_id=args.id, name=args.name)
        if rep["ok"]:
            _out("已写入共享对象 %s" % rep["data"]["id"])
    elif act == "delete":
        rep = s.delete(args.id)
    elif act == "export":
        rep = s.export(args.id, args.output, group=args.group)
        if rep["ok"]:
            _out("已导出 %s（%d 字节）" % (rep["data"]["file"], rep["data"]["bytes"]))
    elif act == "preview":
        rep = s.preview_doc(args.id) if args.id else s.preview(args.input)
        if rep["ok"]:
            _out(rep["data"]["report"])
    else:
        return 2
    if not rep["ok"]:
        _out("失败: %s" % rep["error"])
        return 2
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="jsontool", description=__doc__.splitlines()[0])
    ap.add_argument("--version", action="version", version="jsontool " + __version__)
    ap.add_argument("-M", "--lowmem", action="store_true",
                    help="全局低内存模式：能写盘就不留内存（所有子命令生效，稍慢）")
    sub = ap.add_subparsers(dest="cmd")

    p = sub.add_parser("groups", help="列出命名空间与扩展名")
    p.set_defaults(func=cmd_groups)

    p = sub.add_parser("to-json", help="文件 -> JSON 对象")
    p.add_argument("input")
    p.add_argument("-o", "--output")
    p.add_argument("--depth", type=int, default=3)
    p.add_argument("--flat", action="store_true", help="不递归对象化嵌套容器")
    p.add_argument("--indent", type=int, default=2)
    p.add_argument("--media", action="store_true",
                   help="把内联 base64/dataURI 媒体挖成副文件（<名>.media/），JSON 引用")
    p.add_argument("--low-mem", action="store_true",
                   help="低内存模式：流式落盘 + gc 释放，报告峰值内存（稍慢）")
    p.add_argument("--gzip", action="store_true",
                   help="输出 gzip 压缩（自动加 .json.gz 后缀）")
    p.set_defaults(func=cmd_to_json)

    p = sub.add_parser("tran", help="JSON -> 文件（反转换）")
    p.add_argument("input")
    p.add_argument("-o", "--output", required=True)
    p.add_argument("-g", "--group", choices=sorted(groups()), help="强制命名空间")
    p.add_argument("--no-net", action="store_true",
                   help="禁止下载 url 类副文件媒体")
    p.add_argument("--low-mem", action="store_true",
                   help="低内存模式：中间 JSON 落盘压缩后释放再转换（稍慢）")
    p.set_defaults(func=cmd_tran)

    p = sub.add_parser("external", help="把 JSON 里的外接文件装配成目录或 zip")
    p.add_argument("input", help="含 path/type/data 外接节点的 JSON")
    p.add_argument("-o", "--output", required=True, help="目标目录或 .zip")
    p.add_argument("--no-net", action="store_true", help="禁止 type=web 下载")
    p.add_argument("--low-mem", action="store_true",
                   help="低内存模式：中间 JSON 落盘压缩后释放再装配（稍慢）")
    p.set_defaults(func=cmd_external)

    p = sub.add_parser("roundtrip", help="load -> build -> 比对，报保真级别")
    p.add_argument("input")
    p.add_argument("--low-mem", action="store_true",
                   help="低内存模式：写 json 压缩落盘 -> 释放 -> 再读 json -> build")
    p.set_defaults(func=cmd_roundtrip)

    p = sub.add_parser("gui", help="图形化工作台（默认 PySide6 网页门户，缺失回退 Tkinter）")
    p.set_defaults(func=cmd_gui)

    p = sub.add_parser("anim-sample", help="导出内置示例动画场景（math=加法课堂）")
    p.add_argument("name", nargs="?", default="math")
    p.add_argument("-o", "--output")
    p.set_defaults(func=cmd_anim_sample)

    p = sub.add_parser("anim", help="动画场景 JSON -> 自包含 HTML（带朗读声）/ GIF 预览")
    p.add_argument("input", help="场景 JSON（先用 anim-sample 生成示例看看结构）")
    p.add_argument("-o", "--output", help="输出 HTML 路径")
    p.add_argument("--gif", help="同时渲染 GIF 预览（无声）")
    p.add_argument("--mp4", help="渲染 H.264 MP4（含 TTS 旁白音轨，需 imageio-ffmpeg 或系统 ffmpeg）")
    p.add_argument("--fps", type=int, default=12, help="GIF/MP4 帧率（默认 12，MP4 建议 24）")
    p.add_argument("--scale", type=float, default=1.0, help="GIF 缩放（默认 1.0）")
    p.add_argument("--no-tts", action="store_true", help="不生成朗读（退化合成音）")
    p.set_defaults(func=cmd_anim)

    p = sub.add_parser("anim3d-sample", help="导出内置 3D 示例场景（solar=几何体环绕）")
    p.add_argument("name", nargs="?", default="solar")
    p.add_argument("-o", "--output")
    p.set_defaults(func=cmd_anim3d_sample)

    p = sub.add_parser("anim3d", help="3D 场景 JSON -> MP4 / GIF / 自包含 HTML（形状/移动/相机）")
    p.add_argument("input", help="3D 场景 JSON（先用 anim3d-sample 生成示例）")
    p.add_argument("-o", "--output", help="输出 HTML 路径")
    p.add_argument("--gif", help="同时渲染 GIF 预览（无声）")
    p.add_argument("--mp4", help="渲染 H.264 MP4（可含 TTS 旁白）")
    p.add_argument("--fps", type=int, default=12, help="帧率（默认 12）")
    p.add_argument("--scale", type=float, default=0.6, help="缩放（默认 0.6）")
    p.add_argument("--no-tts", action="store_true", help="不生成朗读")
    p.set_defaults(func=cmd_anim3d)

    p = sub.add_parser("tts", help="文字朗读存 WAV（Windows SAPI5，离线）")
    p.add_argument("text")
    p.add_argument("-o", "--output", required=True)
    p.add_argument("--rate", type=int, default=0, help="语速偏移（负数更慢）")
    p.add_argument("--lang", default="zh", help="音色语言（zh/en）")
    p.set_defaults(func=cmd_tts)

    p = sub.add_parser("gui-tk", help="强制 Tkinter 界面（零依赖，旧入口）")
    p.set_defaults(func=cmd_gui_tk)

    p = sub.add_parser("qt", help="PySide6 网页门户工作台（文档/图片/3D/HTML/MD 工具）")
    p.set_defaults(func=cmd_qt)

    p = sub.add_parser("web", help="启动本地 Web 工作台（零依赖，浏览器打开）")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8050)
    p.add_argument("--root", help="共享工作区目录（CLI/GUI/Web 共用）")
    p.set_defaults(func=cmd_web)

    p = sub.add_parser("doc", help="从 CLI 操作共享工作区（与 Web/GUI 互通）")
    p.add_argument("action", choices=("list", "get", "put", "delete", "export", "preview"))
    p.add_argument("id", nargs="?", default=None)
    p.add_argument("--input", help="put 用：JSON 文件；preview 用：任意文件")
    p.add_argument("--name")
    p.add_argument("--output", help="export 输出文件名")
    p.add_argument("-g", "--group", choices=sorted(groups()), help="强制命名空间")
    p.add_argument("--root", help="共享工作区目录")
    p.set_defaults(func=cmd_doc)
    return ap


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if getattr(args, "lowmem", False):
        from .spill import set_low_mem
        set_low_mem(True)
    if not getattr(args, "func", None):
        build_parser().print_help()
        return 1
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
