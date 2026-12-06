"""通用文件预览 / 编辑助手（走 qtgui.inspect 深度分析引擎）。  / Generic file preview / edit helper (powered by the qtgui.inspect deep-analysis engine).

``analyze(path)`` 是纯分析函数（不碰 Qt），返回 kind + 分层摘要 + 多张可视化；  / ``analyze(path)`` is a pure analysis function (no Qt), returning kind + layered summary + multiple visualizations;
``FilePreviewWidget`` 负责渲染；``preview_into`` 供旧 JsonWorkbench 预览页复用。  / ``FilePreviewWidget`` renders; ``preview_into`` is reused by the legacy JsonWorkbench preview page.

覆盖：图像逐像素/直方图/主色、文本编码与结构（可编辑回写）、音频逐声道波形+频谱、  / covers: per-pixel image stats/histogram/dominant colors, text encoding & structure (editable writeback), per-channel audio waveform+spectrum,
视频流元数据+多帧缩略图、3D 拓扑统计、归档全条目、Office 包结构、二进制熵/字符串/hex。  / video stream metadata+multi-frame thumbnails, 3D topology stats, full archive entries, Office package structure, binary entropy/strings/hex.
"""
from __future__ import annotations
from .i18n import tr  # noqa: E402

import io
import os
from typing import Any, Dict, List, Optional, Tuple

from PySide6.QtWidgets import QSplitter, QWidget

from .inspect import (IMG_EXT, TXT_EXT, AUD_EXT, VID_EXT, MESH_EXT, ARC_EXT,
                      OFFICE_EXT, inspect_file, write_text_preserving)

__all__ = ["analyze", "hexdump", "waveform_png", "first_frame_png",
           "render_report", "compose_images", "preview_into", "FilePreviewWidget"]


# -------------------------------------------------------- 兼容旧 API（保留给外部调用）  / legacy API compat (kept for external callers)

def hexdump(path: str, limit: int = 4096, width: int = 16) -> str:
    lines = []
    with open(path, "rb") as fh:
        for _ in range(0, limit, width):
            block = fh.read(width)
            if not block:
                break
            hx = " ".join("%02x" % b for b in block).ljust(width * 3 - 1)
            asc = "".join(chr(b) if 32 <= b < 127 else "." for b in block)
            lines.append("%08x  %s  |%s|" % (len(lines) * width, hx, asc))
    return "\n".join(lines)


def waveform_png(path: str, width: int = 720, height: int = 180) -> Optional[bytes]:
    """WAV 波形 PNG（保留旧签名；深度版见 inspect.audio_deep）。 / WAV waveform PNG (legacy signature kept; deep version in inspect.audio_deep)."""
    from .inspect import audio_deep
    r = audio_deep(path)
    for _title, png in r["images"]:
        if png.startswith(b"\x89PNG"):
            return png
    return None


def first_frame_png(path: str) -> Optional[bytes]:
    """视频抽帧 PNG（保留旧签名；深度版见 inspect.video_deep）。 / Video frame-strip PNG (legacy signature kept; deep version in inspect.video_deep)."""
    from .inspect import _extract_frames
    return _extract_frames(path, count=1)


# -------------------------------------------------------- 渲染辅助  / rendering helpers

def render_report(info: Dict[str, Any], max_chars: int = 60000) -> str:
    """把 inspect_file 的分层 sections 渲染成可读文本（JsonWorkbench 也用这套）。 / Renders inspect_file's layered sections into readable text (JsonWorkbench uses it too)."""
    parts: List[str] = ["%s · %s" % (info["label"], info["summary"])]
    for title, body in info.get("sections") or []:
        parts.append("")
        parts.append("【%s】" % title)
        parts.append(body if isinstance(body, str) else str(body))
    text = "\n".join(parts)
    return text[:max_chars] + (tr("\n... 报告已截断") if len(text) > max_chars else "")


def compose_images(images: List[Tuple[str, bytes]], max_width: int = 1280) -> Optional[bytes]:
    """把多张可视化（标题 + PNG）纵向拼成一张，供单一 QLabel 展示。 / Stacks multiple visualizations (title + PNG) vertically into one image for a single QLabel."""
    if not images:
        return None
    try:
        from PIL import Image, ImageDraw
        ims = []
        for title, png in images:
            im = Image.open(io.BytesIO(png)).convert("RGB")
            if im.width > max_width:
                h = int(im.height * max_width / im.width)
                im = im.resize((max_width, h))
            ims.append((title, im))
        w = max(i.width for _, i in ims)
        h = sum(i.height + 26 for _, i in ims)
        canvas = Image.new("RGB", (w, h), (246, 246, 249))
        d = ImageDraw.Draw(canvas)
        y = 0
        for title, im in ims:
            d.text((4, y + 5), title, fill=(40, 40, 48))
            y += 22
            canvas.paste(im, (0, y))
            y += im.height + 4
        buf = io.BytesIO()
        canvas.save(buf, "PNG")
        return buf.getvalue()
    except Exception:
        return images[0][1] if images else None


# -------------------------------------------------------- 分析入口  / analysis entries

def analyze(path: str, text_limit: int = 512 * 1024) -> Dict[str, Any]:
    """深度分析（纯函数），返回统一结构 + 兼容字段。  / Deep analysis (pure function), returning the unified structure + compat fields.

    新增字段：sections（分层报告）、images（多张可视化）、detail（同 sections 的 dict 视图）、  / new fields: sections (layered report), images (multiple visualizations), detail (dict view of sections),
    encoding / editable（文本回写）。旧字段 kind/label/summary/meta/text/hex 保持可用。  / encoding / editable (text writeback). Legacy fields kind/label/summary/meta/text/hex still work.
    """
    info = inspect_file(path, text_limit)
    raw = info.get("text")
    sections: List[Tuple[str, str]] = info.get("sections") or []
    report = render_report(info)
    # 文本类：text 保留正文原文（用于编辑回写），报告放 report 字段  / text-like: text keeps the body verbatim (for edit writeback); the report goes in the report field
    editable_text = raw if info.get("editable") and isinstance(raw, str) else None
    display_text = report if editable_text is None else report
    return {
        **info,
        "path": info["path"], "name": info["name"], "size": info["size"], "ext": info["ext"],
        "section_list": sections,
        "detail": {title: body for title, body in sections},
        "images": info.get("images") or [],
        "png": compose_images(info.get("images") or []),
        "report": report,
        "text": display_text,
        "editable_text": editable_text,
        "editable": bool(info.get("editable")),
        "encoding": info.get("encoding", ""),
        "bom": info.get("bom", False),
        "hex": "" if info["kind"] != "binary" else report,
    }


def preview_into(path: str, img_label, text_edit) -> str:
    """兼容旧 JsonWorkbench 预览页：深度报告进 text_edit，可视化进 img_label。 / Legacy JsonWorkbench preview page compat: deep report into text_edit, visualizations into img_label."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage, QPixmap
    a = analyze(path)
    img_label.setPixmap(QPixmap())
    composed = a.get("png")
    if a["kind"] == "image":
        pm = QPixmap(path)
        if not pm.isNull():
            img_label.setPixmap(pm.scaled(img_label.size(), Qt.KeepAspectRatio,
                                          Qt.SmoothTransformation))
    elif composed:
        im = QImage.fromData(composed)
        if not im.isNull():
            img_label.setPixmap(QPixmap.fromImage(im).scaled(
                img_label.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
    text_edit.setPlainText(a["report"])
    return a["kind"]


# -------------------------------------------------------- Widget

class FilePreviewWidget(QWidget):
    """通用深度预览 + 文本编辑回写：上方多图合成，下方分层报告；文本按原编码保存。 / Generic deep preview + text edit writeback: composite images on top, layered report below; text saved in its original encoding."""

    def __init__(self):
        super().__init__()
        from PySide6.QtCore import Qt as _Qt
        from PySide6.QtWidgets import (
            QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout,
        )
        self.path: Optional[str] = None
        self.info: Dict[str, Any] = {}
        self.img = QLabel(tr("预览区"))
        self.img.setAlignment(_Qt.AlignCenter)
        self.img.setMinimumHeight(200)
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setToolTip(tr("文本类可点『允许编辑』后修改并保存（保留原编码）"))
        self.btn_edit = QPushButton(tr("允许编辑"))
        self.btn_edit.setCheckable(True)
        self.btn_edit.toggled.connect(self._toggle_edit)
        self.btn_save = QPushButton(tr("保存修改"))
        self.btn_save.clicked.connect(self.save)
        self.btn_save.setEnabled(False)
        bar = QHBoxLayout()
        bar.addStretch(1)
        bar.addWidget(self.btn_edit)
        bar.addWidget(self.btn_save)
        split = QSplitter(_Qt.Vertical)
        split.addWidget(self.img)
        split.addWidget(self.text)
        split.setStretchFactor(0, 2)
        split.setStretchFactor(1, 1)
        lay = QVBoxLayout(self)
        lay.addLayout(bar)
        lay.addWidget(split, 1)

    def load(self, path: str) -> Dict[str, Any]:
        self.path = path
        self.info = analyze(path)
        preview_into(path, self.img, self.text)
        editable = bool(self.info.get("editable"))
        self.btn_edit.setEnabled(editable)
        self.btn_edit.setChecked(False)
        self.btn_save.setEnabled(False)
        return self.info

    def _toggle_edit(self, on: bool) -> None:
        if on and self.info.get("editable"):
            # 编辑态切到正文原文，保存时不会把报告写回文件  / switch to body text while editing so saving never writes the report back to the file
            self.text.setPlainText(self.info.get("editable_text") or "")
        elif not on:
            self.text.setPlainText(self.info.get("report") or "")
        self.text.setReadOnly(not on)
        self.btn_save.setEnabled(on)

    def save(self) -> bool:
        if not self.path or not self.info.get("editable"):
            return False
        write_text_preserving(self.path, self.text.toPlainText(),
                              self.info.get("encoding", "utf-8"),
                              bool(self.info.get("bom")))
        # 刷新报告（正文变了，统计/结构也要跟着变）  / refresh the report (body changed; stats/structure must follow)
        self.info = analyze(self.path)
        return True
