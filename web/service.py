"""三模式共用服务门面（纯 Python，无 HTTP / Qt 依赖，可无头单测）。  / The shared service facade for all three modes (pure Python, no HTTP/Qt dependency, headless-testable).  / The shared service facade for all three modes (pure Python, no HTTP/Qt dependency, headless-testable).

CLI 的 ``jsontool web ...``、GUI 的 Web 工作台、HTTP API 全部调用这里，  / the CLI's ``jsontool web ...``, the GUI's Web workbench, and the HTTP API all call here,  / the CLI's ``jsontool web ...``, the GUI's Web workbench, and the HTTP API all call here,
保证「同一个 JSON 对象在三种模式下得到同一结果」。  / guaranteeing "the same JSON object yields the same result in all three modes".  / guaranteeing "the same JSON object yields the same result in all three modes".

统一返回结构::  / Unified return structure::  / Unified return structure::

    {"ok": bool, "data": {...}, "error": str | None}

服务可挂载在一个"共享目录"上：CLI 导出、GUI 编辑、Web 预览看到的  / the service can mount on a "shared directory": what CLI export, GUI editing, and Web preview see  / the service can mount on a "shared directory": what CLI export, GUI editing, and Web preview see
是同一批对象/产物，这就是多模式嵌合。  / is the same set of objects/artifacts — that is multi-mode integration.  / is the same set of objects/artifacts — that is multi-mode integration.
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
from typing import Any, Dict, List, Optional

__all__ = ["Service", "ok", "fail", "default_root"]

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def default_root() -> str:
    """共享目录默认位置：项目根/.web-workspace（可移植，不碰用户目录）。 / Default shared-directory location: project root/.web-workspace (portable, never touches the user's home). / Default shared-directory location: project root/.web-workspace (portable, never touches the user's home)."""
    return os.path.join(ROOT, ".web-workspace")


def ok(**data) -> Dict[str, Any]:
    return {"ok": True, "data": data, "error": None}


def fail(msg: str, **data) -> Dict[str, Any]:
    return {"ok": False, "data": data, "error": str(msg)}


class Service:
    """共享服务：对象集合 + 转换 + 预览 + 动画 + 笔记 + 外接协议。 / The shared service: object collection + convert + preview + animation + notes + external protocol. / The shared service: object collection + convert + preview + animation + notes + external protocol."""

    def __init__(self, root: Optional[str] = None):
        self.root = os.path.abspath(root or default_root())
        self.objects_dir = os.path.join(self.root, "objects")
        self.out_dir = os.path.join(self.root, "out")
        self.state_path = os.path.join(self.root, "state.json")
        os.makedirs(self.objects_dir, exist_ok=True)
        os.makedirs(self.out_dir, exist_ok=True)
        if not os.path.exists(self.state_path):
            self._save_state({"docs": {}})

    # ---------------------------------------------------------- 状态  / status  / status
    def _load_state(self) -> Dict[str, Any]:
        try:
            with open(self.state_path, "r", encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:
            return {"docs": {}}

    def _save_state(self, state: Dict[str, Any]) -> None:
        with open(self.state_path, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(state, fh, ensure_ascii=False, indent=2)

    def _doc_path(self, doc_id: str) -> str:
        if not doc_id or not all(c.isalnum() or c in "-_" for c in doc_id):
            raise ValueError("非法文档 id: %r" % doc_id)
        return os.path.join(self.objects_dir, doc_id + ".json")

    def _next_id(self) -> str:
        state = self._load_state()
        n = state.get("seq", 0) + 1
        state["seq"] = n
        self._save_state(state)
        return "d%04d" % n

    # ---------------------------------------------------------- 对象 CRUD  / object CRUD  / object CRUD
    def list(self) -> Dict[str, Any]:
        state = self._load_state()
        docs = []
        for doc_id, meta in sorted(state.get("docs", {}).items()):
            p = self._doc_path(doc_id)
            docs.append({**meta, "id": doc_id,
                         "exists": os.path.exists(p),
                         "bytes": os.path.getsize(p) if os.path.exists(p) else 0})
        return ok(docs=docs)

    def get(self, doc_id: str) -> Dict[str, Any]:
        try:
            with open(self._doc_path(doc_id), "r", encoding="utf-8") as fh:
                obj = json.load(fh)
            return ok(id=doc_id, object=obj)
        except Exception as exc:
            return fail(exc, id=doc_id)

    def put(self, obj: Dict[str, Any], doc_id: Optional[str] = None,
            name: Optional[str] = None) -> Dict[str, Any]:
        if not isinstance(obj, dict):
            return fail("对象必须是 JSON 对象")
        doc_id = doc_id or self._next_id()
        try:
            path = self._doc_path(doc_id)
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                json.dump(obj, fh, ensure_ascii=False, indent=2)
            state = self._load_state()
            state.setdefault("docs", {})[doc_id] = {
                "name": name or obj.get("format") or doc_id,
                "kind": obj.get("kind"), "format": obj.get("format"),
                "updated": __import__("time").strftime("%Y-%m-%d %H:%M:%S"),
            }
            self._save_state(state)
            return ok(id=doc_id, object=obj, path=path)
        except Exception as exc:
            return fail(exc)

    def delete(self, doc_id: str) -> Dict[str, Any]:
        try:
            os.remove(self._doc_path(doc_id))
            state = self._load_state()
            state.get("docs", {}).pop(doc_id, None)
            self._save_state(state)
            return ok(id=doc_id)
        except Exception as exc:
            return fail(exc, id=doc_id)

    # ---------------------------------------------------------- 转换  / convert  / convert
    def to_json(self, path: str, *, depth: int = 3, flat: bool = False,
                name: Optional[str] = None) -> Dict[str, Any]:
        """文件 -> JSON 对象并存入共享工作区。 / File -> JSON object, stored into the shared workspace. / File -> JSON object, stored into the shared workspace."""
        try:
            import jsontool
            obj = jsontool.open_flow(path, depth=depth, flat=flat).json()
            saved = self.put(obj, name=name or os.path.basename(path))
            if not saved["ok"]:
                return saved
            return ok(id=saved["data"]["id"], object=obj,
                      kind=obj.get("kind"), format=obj.get("format"),
                      lossless=obj.get("lossless"))
        except Exception as exc:
            return fail(exc, path=path)

    def export(self, doc_id: str, filename: str, *,
               group: Optional[str] = None, no_net: bool = False) -> Dict[str, Any]:
        """共享 JSON 对象 -> 文件，落到共享 out/ 目录，返回下载名。 / Shared JSON object -> file, landing in the shared out/ directory; returns the download name. / Shared JSON object -> file, landing in the shared out/ directory; returns the download name."""
        got = self.get(doc_id)
        if not got["ok"]:
            return got
        obj = got["data"]["object"]
        # 路径安全：只取文件名  / path safety: basename only  / path safety: basename only
        filename = os.path.basename(filename)
        ext = os.path.splitext(filename)[1].lstrip(".").lower()
        try:
            import jsontool
            from jsontool import sidefile
            ns = getattr(jsontool, group) if group else jsontool._find(ext)
            sidefile.set_base_dir(self.root)
            sidefile.set_allow_net(not no_net)
            out_path = os.path.join(self.out_dir, filename)
            ns.tran(obj, out_path).verify().done()
            return ok(file=filename, path=out_path,
                      bytes=os.path.getsize(out_path))
        except Exception as exc:
            return fail(exc, id=doc_id, file=filename)

    def roundtrip(self, path: str) -> Dict[str, Any]:
        try:
            import jsontool
            return ok(report=jsontool.roundtrip(path))
        except Exception as exc:
            return fail(exc, path=path)

    def external(self, doc_id: str, target: str, *, no_net: bool = False) -> Dict[str, Any]:
        """把 JSON 里的外接节点装配成目录或 zip，落到共享 out/。 / Assembles the JSON's external nodes into a directory or zip, landing in the shared out/. / Assembles the JSON's external nodes into a directory or zip, landing in the shared out/."""
        got = self.get(doc_id)
        if not got["ok"]:
            return got
        target = os.path.basename(target)
        if not target:
            return fail("target 不能为空")
        out = os.path.join(self.out_dir, target)
        try:
            from jsontool import external as ext
            ext.export_external(got["data"]["object"], out, base_dir=self.root,
                                allow_net=not no_net)
            size = (os.path.getsize(out) if os.path.isfile(out)
                    else sum(os.path.getsize(os.path.join(dp, f))
                             for dp, _, fs in os.walk(out) for f in fs))
            return ok(file=target, path=out, bytes=size)
        except Exception as exc:
            return fail(exc, id=doc_id, file=target)

    # ---------------------------------------------------------- 预览  / preview  / preview
    def preview(self, path: str) -> Dict[str, Any]:
        """深度预览：返回分层报告 + base64 PNG（Web/GUI 共用 inspect 引擎）。 / Deep preview: returns the layered report + base64 PNGs (Web/GUI share the inspect engine). / Deep preview: returns the layered report + base64 PNGs (Web/GUI share the inspect engine)."""
        try:
            from qtgui.filepreview import analyze
            import base64
            a = analyze(path)
            images = [{"title": t, "png_base64": base64.b64encode(png).decode("ascii")}
                      for t, png in a.get("images", [])]
            return ok(kind=a["kind"], label=a["label"], summary=a["summary"],
                      report=a["report"], images=images,
                      editable=a.get("editable", False), encoding=a.get("encoding", ""))
        except Exception as exc:
            return fail(exc, path=path)

    def preview_doc(self, doc_id: str) -> Dict[str, Any]:
        got = self.get(doc_id)
        if not got["ok"]:
            return got
        tmp = os.path.join(self.out_dir, "_preview_%s.json" % doc_id)
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(got["data"]["object"], fh, ensure_ascii=False)
        return self.preview(tmp)

    # ---------------------------------------------------------- 动画 / 朗读  / animation / narration  / animation / narration
    def anim(self, doc_id: str, *, fmt: str = "html", fps: int = 12,
             use_tts: bool = True) -> Dict[str, Any]:
        got = self.get(doc_id)
        if not got["ok"]:
            return got
        scene = got["data"]["object"]
        base = "anim_%s" % doc_id
        try:
            from jsontool import anim, animrender
            anim.validate_scene(scene)
            rep = {"scene": anim.scene_info(scene)}
            if fmt in ("html", "both"):
                rep["html"] = animrender.anim_to_html(
                    scene, os.path.join(self.out_dir, base + ".html"), use_tts=use_tts)
            if fmt in ("gif", "both"):
                rep["gif"] = animrender.render_gif(
                    scene, os.path.join(self.out_dir, base + ".gif"),
                    fps=fps, use_tts=use_tts)
            if fmt in ("mp4", "both"):
                rep["mp4"] = animrender.anim_to_mp4(
                    scene, os.path.join(self.out_dir, base + ".mp4"),
                    fps=fps, use_tts=use_tts)
            rep["files"] = [os.path.basename(v["dst"]) for k, v in rep.items()
                            if isinstance(v, dict) and "dst" in v]
            return ok(**rep)
        except Exception as exc:
            return fail(exc, id=doc_id, fmt=fmt)

    def anim3d(self, doc_id: str, *, fmt: str = "html", fps: int = 12,
               scale: float = 0.6, use_tts: bool = True) -> Dict[str, Any]:
        """3D 场景动画 -> MP4 / GIF / HTML（与 CLI/GUI 共用同一管线）。 / 3D scene animation -> MP4 / GIF / HTML (same pipeline as CLI/GUI). / 3D scene animation -> MP4 / GIF / HTML (same pipeline as CLI/GUI)."""
        got = self.get(doc_id)
        if not got["ok"]:
            return got
        scene = got["data"]["object"]
        base = "anim3d_%s" % doc_id
        try:
            from jsontool import anim3d
            anim3d.validate_scene(scene)
            rep = {"scene": anim3d.scene_info(scene)}
            if fmt in ("html", "both"):
                rep["html"] = anim3d.anim3d_to_html(
                    scene, os.path.join(self.out_dir, base + ".html"),
                    fps=fps, scale=scale)
            if fmt in ("gif", "both"):
                rep["gif"] = anim3d.render_gif(
                    scene, os.path.join(self.out_dir, base + ".gif"),
                    fps=fps, scale=scale)
            if fmt in ("mp4", "both"):
                rep["mp4"] = anim3d.anim3d_to_mp4(
                    scene, os.path.join(self.out_dir, base + ".mp4"),
                    fps=max(fps, 12), scale=scale, use_tts=use_tts)
            rep["files"] = [os.path.basename(v["dst"]) for k, v in rep.items()
                            if isinstance(v, dict) and "dst" in v]
            return ok(**rep)
        except Exception as exc:
            return fail(exc, id=doc_id, fmt=fmt)

    def tts(self, text: str, *, name: str = "voice.wav",
            rate: int = 0, lang: str = "zh") -> Dict[str, Any]:
        try:
            from jsontool import tts as _tts
            rep = _tts.speak(text, os.path.join(self.out_dir, os.path.basename(name)),
                             rate=rate, lang=lang)
            return ok(**rep, file=os.path.basename(rep["wav"]))
        except Exception as exc:
            return fail(exc, text=text[:40])

    # ---------------------------------------------------------- Office 合成/切割  / Office merge/split  / Office merge/split
    def office_merge(self, paths, out_name: str, *,
                     mode: str = "semantic") -> Dict[str, Any]:
        try:
            from qtgui import tools as qt_tools
            out = os.path.join(self.out_dir, os.path.basename(out_name))
            rep = qt_tools.office_merge([str(p) for p in paths], out, mode=mode)
            rep["file"] = os.path.basename(rep["output"])
            return ok(**rep)
        except Exception as exc:
            return fail(exc, paths=paths, mode=mode)

    def office_split(self, path: str, *, by: str = "auto") -> Dict[str, Any]:
        try:
            from qtgui import tools as qt_tools
            sub = os.path.join(self.out_dir, "split_%d" % int(__import__("time").time()))
            rep = qt_tools.office_split(str(path), sub, by=by)
            rep["files"] = [w["file"] for w in rep.get("parts", [])]
            return ok(**rep)
        except Exception as exc:
            return fail(exc, path=path, by=by)

    # ---------------------------------------------------------- 笔记桥  / notes bridge  / notes bridge
    def notes(self, path: str, target: str, *, assume_yes: bool = True,
              name: Optional[str] = None) -> Dict[str, Any]:
        try:
            from notesbridge import convert as nb_convert
            nb = nb_convert.read_any(path)
            filename = name or (os.path.splitext(os.path.basename(path))[0]
                                + "." + target)
            out = os.path.join(self.out_dir, os.path.basename(filename))
            rep = nb_convert.convert(nb, target, out, assume_yes=assume_yes)
            rep["file"] = os.path.basename(out)
            rep["bytes"] = os.path.getsize(out)
            return ok(**rep)
        except Exception as exc:
            return fail(exc, path=path, target=target)

    # ---------------------------------------------------------- 元数据  / metadata  / metadata
    def groups(self) -> Dict[str, Any]:
        import jsontool
        return ok(groups=jsontool.groups())

    def formats(self) -> Dict[str, Any]:
        try:
            from fileobj.registry import all_extensions
            return ok(formats=sorted(all_extensions()))
        except Exception:
            import jsontool
            exts = set()
            for items in jsontool.groups().values():
                exts.update(items)
            return ok(formats=sorted(exts))

    def health(self) -> Dict[str, Any]:
        return ok(root=self.root, docs=len(self._load_state().get("docs", {})),
                  version="1.0")
