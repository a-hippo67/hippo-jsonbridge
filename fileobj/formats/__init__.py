"""格式注册总入口：一格式一模块。  / Format registration root: one module per format.  / Format registration root: one module per format.

每个 .py 只负责一种格式，模块里的 ``register_format()`` 完成注册。  / each .py handles exactly one format; its ``register_format()`` performs registration.  / each .py handles exactly one format; its ``register_format()`` performs registration.
注册顺序 = 语义优先、透传兜底；魔数兜底搜索时不会被透传抢先认领。  / registration order = semantic first, passthrough fallback; the magic-number fallback search is never hijacked by passthrough handlers.  / registration order = semantic first, passthrough fallback; the magic-number fallback search is never hijacked by passthrough handlers.
"""
from __future__ import annotations

# 语义级（结构化/采样/像素/包）——顺序与原家族文件一致  / semantic tier (structured/sampled/pixel/package) — order matches the original family files  / semantic tier (structured/sampled/pixel/package) — order matches the original family files
_SEMANTIC = [
    "txt", "md", "tex", "json", "url", "reg", "xml", "svg",
    "html", "rtf", "mhtml",
    "zip", "sb3", "tar", "gz", "tgz",
    "docx", "xlsx", "pptx",
    "png", "jpeg", "gif", "bmp", "webp", "tiff", "ico",
    "wav", "mp3", "midi", "ogg",
    "mp4", "mov",
    "pdf",
    "obj", "stl", "glb", "ply", "off", "3mf",
    "rle", "mc",
]

# 透传级（元数据 + base64）  / passthrough tier (metadata + base64)  / passthrough tier (metadata + base64)
_BINARY = [
    "psd", "dpx", "msi", "lnk", "ldb", "mp", "flac", "aac",
    "mkv", "webm", "avi", "flv", "fbx", "3d", "7z", "rar",
]

import importlib as _il
import os as _os
import sys as _sys

from ..registry import all_extensions as _all_ext  # noqa: E402


def _extend_dir():
    """扩展目录：环境变量优先；冻结 exe 旁的 extend/ 自动生效。 / Extension directory: the env var wins; extend/ beside a frozen exe activates automatically. / Extension directory: the env var wins; extend/ beside a frozen exe activates automatically."""
    env = _os.environ.get("JSONBRIDGE_EXTEND")
    if env:
        return env
    if getattr(_sys, "frozen", False):
        cand = _os.path.join(_os.path.dirname(_sys.executable), "extend")
        if _os.path.isdir(cand):
            return cand
    return None


def _load_module(name: str):
    """优先从 extend/ 目录加载同名 .py（可热改格式处理器），否则用打包内置。 / Prefer loading same-named .py files from the extend/ directory (hot-editable format handlers); otherwise use the packaged builtin. / Prefer loading same-named .py files from the extend/ directory (hot-editable format handlers); otherwise use the packaged builtin."""
    ext = _extend_dir()
    if ext:
        candidate = _os.path.join(ext, name + ".py")
        if _os.path.isfile(candidate):
            import importlib.util as _ilu
            spec = _ilu.spec_from_file_location(__name__ + "." + name, candidate)
            mod = _ilu.module_from_spec(spec)
            _il.sys.modules[spec.name] = mod
            spec.loader.exec_module(mod)
            return mod
    return _il.import_module(__name__ + "." + name)


for _name in _SEMANTIC + _BINARY:
    _load_module(_name).register_format()

ALL_EXTENSIONS = _all_ext()
