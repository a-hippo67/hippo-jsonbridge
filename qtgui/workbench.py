"""扩展工具窗：PDF / Office 合成切割 / 笔记 / CLI 内嵌 / 编辑器 / 运行预览。  / Extension tool windows: PDF / Office merge-split / notes / embedded CLI / editor / run preview.

所有 widget 复用 app.py 的轻量能力层（qtgui.tools，纯 Python），  / all widgets reuse app.py's lightweight capability layer (qtgui.tools, pure Python);
本身只负责控件与报告显示。被 app.MainWindow.FACTORIES 引用。  / they only handle widgets and report display. Referenced by app.MainWindow.FACTORIES.
"""
from __future__ import annotations
from .i18n import tr  # noqa: E402

import json
import os
import sys
import tempfile
from typing import List

from PySide6.QtCore import QUrl, Qt
from PySide6.QtGui import QFont, QTextCursor
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit, QPushButton,
    QSpinBox, QVBoxLayout, QWidget,
)

from . import tools

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


class _Base(QWidget):
    """最小报告骨架，不依赖 app.ReportMixin（避免循环导入）。 / Minimal report skeleton, independent of app.ReportMixin (avoids circular imports)."""

    def _report_box(self) -> QPlainTextEdit:
        box = QPlainTextEdit()
        box.setReadOnly(True)
        box.setMaximumBlockCount(400)
        box.setPlaceholderText(tr("执行报告会显示在这里"))
        return box

    def _say(self, box: QPlainTextEdit, text: str) -> None:
        box.appendPlainText(text)
        box.moveCursor(QTextCursor.End)

    def _run(self, box: QPlainTextEdit, fn) -> None:
        try:
            res = fn()
            self._say(box, json.dumps(res, ensure_ascii=False, indent=2)
                      if isinstance(res, (dict, list)) else str(res))
        except Exception as exc:
            self._say(box, "✗ %s: %s" % (type(exc).__name__, exc))

    def _browse(self, save: bool, pattern: str = "*.*") -> str:
        fn = QFileDialog.getSaveFileName if save else QFileDialog.getOpenFileName
        path, _ = fn(self, tr("保存") if save else tr("打开文件"), "", pattern)
        return path or ""

    def _multi(self, pattern: str = "*.*") -> List[str]:
        paths, _ = QFileDialog.getOpenFileNames(self, tr("选择文件（可多选）"), "", pattern)
        return list(paths)


# ---------------------------------------------------------------- PDF 工具  / PDF tools

class PdfTool(_Base):
    """PDF：元数据 / 合并 / 拆分 / 渲染 / 图片转 PDF。 / PDF: metadata / merge / split / render / images to PDF."""

    def __init__(self, mode: str = "info"):
        super().__init__()
        self.mode = mode
        self.src = QLineEdit(); self.src.setReadOnly(True)
        self.dst = QLineEdit()
        self.ranges = QLineEdit(); self.ranges.setPlaceholderText(tr("1-3,5,7-9（拆分用）"))
        self.chunk = QSpinBox(); self.chunk.setRange(1, 1000); self.chunk.setValue(1)
        self.dpi = QSpinBox(); self.dpi.setRange(36, 400); self.dpi.setValue(110)
        self.fmt = QComboBox(); self.fmt.addItems(["png", "jpg", "ppm"])
        self.boxes = self._report_box()
        self._build()

    def _build(self):
        form = QFormLayout()
        sr = QHBoxLayout(); sr.addWidget(self.src, 1)
        b1 = QPushButton(tr("选 PDF…")); b1.clicked.connect(self._pick); sr.addWidget(b1)
        form.addRow("PDF：", sr)
        if self.mode == "merge":
            b2 = QPushButton(tr("选多个 PDF…")); b2.clicked.connect(self._pick_multi)
            form.addRow(tr("源文件："), b2)
        dr = QHBoxLayout(); dr.addWidget(self.dst, 1)
        b3 = QPushButton(tr("保存到…")); b3.clicked.connect(self._dst); dr.addWidget(b3)
        form.addRow(tr("输出："), dr)
        if self.mode == "split":
            form.addRow(tr("页码范围："), self.ranges)
            form.addRow(tr("每 N 页一份："), self.chunk)
        if self.mode == "render":
            form.addRow("DPI：", self.dpi)
            form.addRow(tr("图片格式："), self.fmt)
        run = QPushButton(self._action_label()); run.clicked.connect(self._go)
        form.addRow("", run)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(QLabel(tr("报告：")))
        lay.addWidget(self.boxes, 1)

    def _action_label(self) -> str:
        return {"info": tr("读取元数据"), "merge": tr("合并"), "split": tr("拆分"),
                "render": tr("渲染为图片"), "fromimg": tr("图片转 PDF")}[self.mode]

    def _pick(self):
        if self.mode == "fromimg":
            self.src.setText(self._browse(False, tr("图片 (*.png *.jpg *.jpeg *.bmp *.gif);;所有文件 (*.*)")) or self.src.text())
        else:
            self.src.setText(self._browse(False, tr("PDF (*.pdf);;所有文件 (*.*)")) or self.src.text())

    def _pick_multi(self):
        paths = self._multi(tr("PDF (*.pdf);;所有文件 (*.*)"))
        if paths:
            self.src.setText(" | ".join(paths))

    def _dst(self):
        exts = {"merge": "*.pdf", "split": "", "render": "", "fromimg": "*.pdf"}
        pat = exts.get(self.mode, "*.*") + tr(";;所有文件 (*.*)")
        self.dst.setText(self._browse(True, pat) or self.dst.text())

    def _go(self):
        src = self.src.text().strip()
        if not src or (self.mode != "info" and not self.dst.text().strip()):
            self._say(self.boxes, tr("✗ 先选源文件%s") % ("" if self.mode == "info" else tr("和输出路径")))
            return
        mode = self.mode
        def work():
            if mode == "info":
                return tools.pdf_read(src)
            if mode == "merge":
                paths = [p.strip() for p in src.split("|") if p.strip()]
                if len(paths) < 2:
                    raise ValueError(tr("合并至少需要 2 个 PDF（用『选多个 PDF』）"))
                return tools.pdf_merge(paths, self.dst.text().strip())
            if mode == "split":
                if self.ranges.text().strip():
                    return tools.pdf_split(src, self.dst.text().strip(), mode="ranges",
                                           ranges=self.ranges.text().strip())
                return tools.pdf_split(src, self.dst.text().strip(), mode="chunk",
                                       chunk=self.chunk.value())
            if mode == "render":
                return tools.pdf_render(src, self.dst.text().strip(),
                                        fmt=self.fmt.currentText(), dpi=self.dpi.value())
            paths = [p.strip() for p in src.split("|") if p.strip()]
            if len(paths) < 1:
                raise ValueError(tr("选至少一张图片"))
            return tools.images_to_pdf(paths, self.dst.text().strip())
        self._run(self.boxes, work)


# ---------------------------------------------------------------- Office 合成 / 切割  / Office merge / split

class OfficeCombiner(_Base):
    """Office 合成 / 切割：docx / xlsx / pptx 各自独立入口。 / Office merge / split: separate entries for docx / xlsx / pptx."""

    def __init__(self, mode: str = "merge", kind: str = "docx"):
        super().__init__()
        self.mode, self.kind = mode, kind
        self.src = QLineEdit(); self.src.setReadOnly(True)
        self.dst = QLineEdit()
        self.package = QCheckBox(tr("包级合并（同名 part 后者覆盖，保资源）"))
        self.step = QSpinBox(); self.step.setRange(1, 1000); self.step.setValue(1)
        self.boxes = self._report_box()
        self._build()

    def _build(self):
        form = QFormLayout()
        sr = QHBoxLayout(); sr.addWidget(self.src, 1)
        b1 = QPushButton(tr("选文件…")); b1.clicked.connect(self._pick); sr.addWidget(b1)
        form.addRow(tr("Office 文件："), sr)
        dr = QHBoxLayout(); dr.addWidget(self.dst, 1)
        b2 = QPushButton(tr("保存到…")); b2.clicked.connect(self._dst); dr.addWidget(b2)
        form.addRow(tr("输出："), dr)
        if self.mode == "merge":
            form.addRow("", self.package)
        else:
            form.addRow(tr("每段 block 数（docx）："), self.step)
        run = QPushButton(tr("合并") if self.mode == "merge" else tr("切割"))
        run.clicked.connect(self._go)
        form.addRow("", run)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(QLabel(tr("报告：")))
        lay.addWidget(self.boxes, 1)

    def _pick(self):
        paths = self._multi(tr("Office (*.%s);;所有文件 (*.*)") % self.kind)
        if paths:
            self.src.setText(" | ".join(paths))

    def _dst(self):
        self.dst.setText(self._browse(True, "*." + self.kind) or self.dst.text())

    def _go(self):
        src = self.src.text().strip()
        if not src or not self.dst.text().strip():
            self._say(self.boxes, tr("✗ 先选源文件和输出路径"))
            return
        mode, kind = self.mode, self.kind
        def work():
            paths = [p.strip() for p in src.split("|") if p.strip()]
            if mode == "merge":
                return tools.office_merge(paths, self.dst.text().strip(),
                                          mode="package" if self.package.isChecked()
                                          else "semantic")
            return tools.office_split(paths[0], self.dst.text().strip(),
                                      by=str(self.step.value()))
        self._run(self.boxes, work)


# ---------------------------------------------------------------- 笔记桥  / notes bridge

class NoteTool(_Base):
    """笔记：探测 / 摘要 / 互转（hinote / goodnotes / one / json）。 / Notes: detect / summarize / interconvert (hinote / goodnotes / one / json)."""

    FORMATS = ["hinote", "goodnotes", "one", "json"]

    def __init__(self, mode: str = "convert"):
        super().__init__()
        self.mode = mode
        self.src = QLineEdit(); self.src.setReadOnly(True)
        self.dst = QLineEdit()
        self.target = QComboBox(); self.target.addItems(self.FORMATS)
        self.assume = QCheckBox(tr("特性冲突时自动舍弃（否则保留到 extras）"))
        self.assume.setChecked(True)
        self.boxes = self._report_box()
        self._build()

    def _build(self):
        form = QFormLayout()
        sr = QHBoxLayout(); sr.addWidget(self.src, 1)
        b1 = QPushButton(tr("选笔记…")); b1.clicked.connect(self._pick); sr.addWidget(b1)
        form.addRow(tr("笔记文件："), sr)
        if self.mode == "convert":
            self.target.setEditable(True)
            form.addRow(tr("目标格式："), self.target)
            dr = QHBoxLayout(); dr.addWidget(self.dst, 1)
            b2 = QPushButton(tr("保存到…")); b2.clicked.connect(self._dst); dr.addWidget(b2)
            form.addRow(tr("输出："), dr)
            form.addRow("", self.assume)
        run = QPushButton({"info": tr("读取摘要"), "convert": tr("转换")}[self.mode])
        run.clicked.connect(self._go)
        form.addRow("", run)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(QLabel(tr("报告：")))
        lay.addWidget(self.boxes, 1)

    def _pick(self):
        self.src.setText(self._browse(
            False, tr("笔记 (*.hinote *.goodnotes *.one *.json);;所有文件 (*.*)")) or self.src.text())

    def _dst(self):
        self.dst.setText(self._browse(True, "*.*") or self.dst.text())

    def _go(self):
        src = self.src.text().strip()
        if not src:
            self._say(self.boxes, tr("✗ 先选笔记文件"))
            return
        mode = self.mode
        def work():
            if mode == "info":
                return tools.notes_read(src)
            target = self.target.currentText().strip()
            out = self.dst.text().strip()
            if not out:
                out = os.path.splitext(src)[0] + "." + target
            return tools.notes_convert(src, target, out,
                                       assume_yes=self.assume.isChecked())
        self._run(self.boxes, work)


# ---------------------------------------------------------------- CLI 内嵌接口  / embedded CLI interface

class CliEmbed(_Base):
    """GUI 内嵌 CLI：直接调 jsontool.cli.main，捕获 stdout 显示。 / Embedded CLI: calls jsontool.cli.main directly, capturing stdout for display."""

    def __init__(self):
        super().__init__()
        self.cmd = QLineEdit()
        self.cmd.setPlaceholderText(tr("例如：groups  /  to-json tests/fixtures/sample.docx -o out.json"))
        self.out = QPlainTextEdit()
        self.out.setReadOnly(True)
        self.out.setFont(QFont("Consolas", 10))
        quick = QHBoxLayout()
        for label, text in ((tr("格式组"), "groups"), (tr("版本"), "--version"),
                            (tr("帮助"), "--help")):
            b = QPushButton(label)
            b.clicked.connect(lambda _=False, t=text: self._fill(t))
            quick.addWidget(b)
        run = QPushButton(tr("执行（回车）"))
        run.clicked.connect(self._go)
        self.cmd.returnPressed.connect(self._go)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(tr("命令（jsontool 子命令，不含前缀）：")))
        lay.addWidget(self.cmd)
        lay.addLayout(quick)
        lay.addWidget(run)
        lay.addWidget(QLabel(tr("输出：")))
        lay.addWidget(self.out, 1)

    def _fill(self, text: str):
        self.cmd.setText(text)

    def _go(self):
        import contextlib
        import io as _io
        from jsontool import cli
        raw = self.cmd.text().strip()
        if not raw:
            return
        buf = _io.StringIO()
        self.out.setPlainText("")
        try:
            import shlex
            argv = shlex.split(raw)
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                rc = cli.main(argv)
            self.out.setPlainText(buf.getvalue() + "\n[exit %d]" % rc)
        except SystemExit as exc:
            self.out.setPlainText(buf.getvalue() + "\n[exit %s]" % exc.code)
        except Exception as exc:
            self.out.setPlainText(buf.getvalue() + "\n✗ %s: %s" % (type(exc).__name__, exc))


# ---------------------------------------------------------------- 编辑器  / editor

class EditorTool(_Base):
    """文本 / JSON 编辑器：打开、编辑、保存（保留原编码）。 / Text / JSON editor: open, edit, save (original encoding kept)."""

    def __init__(self):
        super().__init__()
        self.path = QLineEdit(); self.path.setReadOnly(True)
        self.text = QPlainTextEdit()
        self.text.setFont(QFont("Consolas", 10))
        self.encoding = QLabel(tr("编码：—"))
        self.boxes = self._report_box()
        bar = QHBoxLayout()
        for label, fn in ((tr("打开…"), self._open), (tr("保存"), self._save),
                          (tr("JSON 格式化"), self._format), (tr("另存为…"), self._save_as)):
            b = QPushButton(label); b.clicked.connect(fn); bar.addWidget(b)
        lay = QVBoxLayout(self)
        lay.addWidget(self.path)
        lay.addLayout(bar)
        lay.addWidget(self.encoding)
        lay.addWidget(self.text, 1)
        lay.addWidget(QLabel(tr("报告：")))
        lay.addWidget(self.boxes, 1)

    def _open(self):
        p = self._browse(False, tr("文本 / JSON (*.json *.txt *.md *.xml *.html *.csv);;所有文件 (*.*)"))
        if not p:
            return
        from qtgui.inspect import read_text_preserving
        content, enc, bom = read_text_preserving(p)
        self._enc, self._bom = enc, bom
        self.path.setText(p)
        self.text.setPlainText(content)
        self.encoding.setText(tr("编码：%s%s") % (enc or "utf-8", " + BOM" if bom else ""))
        self._say(self.boxes, tr("已打开 %s（%s）") % (p, self.encoding.text()))

    def _save(self):
        self._write(self.path.text() or None)

    def _save_as(self):
        p = self._browse(True, tr("所有文件 (*.*)"))
        if p:
            self._write(p)

    def _write(self, target):
        if not target:
            self._say(self.boxes, tr("✗ 先用『另存为』指定路径"))
            return
        from qtgui.inspect import write_text_preserving
        try:
            if os.path.exists(target):
                write_text_preserving(target, self.text.toPlainText(),
                                      getattr(self, "_enc", "utf-8"),
                                      getattr(self, "_bom", False))
            else:
                with open(target, "w", encoding="utf-8") as fh:
                    fh.write(self.text.toPlainText())
            self.path.setText(target)
            self._say(self.boxes, tr("已保存 %s（%d 字节）") %
                      (target, os.path.getsize(target)))
        except Exception as exc:
            self._say(self.boxes, tr("✗ 保存失败：%s") % exc)

    def _format(self):
        try:
            obj = json.loads(self.text.toPlainText())
            self.text.setPlainText(json.dumps(obj, ensure_ascii=False, indent=2))
            self._say(self.boxes, tr("JSON 已格式化"))
        except Exception as exc:
            self._say(self.boxes, tr("✗ JSON 解析失败：%s") % exc)


# ---------------------------------------------------------------- 运行预览  / run preview

class RunPreview(_Base):
    """预览（运行）：HTML 在内置 WebEngine 渲染，其他文件走系统默认程序。 / Preview (run): HTML renders in the builtin WebEngine; other files open with the system default app."""

    def __init__(self):
        super().__init__()
        self.path = QLineEdit(); self.path.setReadOnly(True)
        self.boxes = self._report_box()
        self._has_web = False
        try:
            from PySide6.QtWebEngineWidgets import QWebEngineView
            self.web = QWebEngineView()
            self._has_web = True
        except Exception:
            self.web = QPlainTextEdit()
            self.web.setReadOnly(True)
            self.web.setPlainText(tr("QtWebEngine 不可用；HTML 预览走系统浏览器。"))
        bar = QHBoxLayout()
        for label, fn in ((tr("打开文件…"), self._open), (tr("渲染 / 运行"), self._run_file),
                          (tr("系统打开"), self._system)):
            b = QPushButton(label); b.clicked.connect(fn); bar.addWidget(b)
        lay = QVBoxLayout(self)
        lay.addWidget(self.path)
        lay.addLayout(bar)
        lay.addWidget(self.web, 1)
        lay.addWidget(QLabel(tr("报告：")))
        lay.addWidget(self.boxes, 1)

    def _open(self):
        p = self._browse(False, tr("HTML / SVG / MD / 文本 (*.html *.htm *.svg *.md *.txt);;所有文件 (*.*)"))
        if p:
            self.path.setText(p)
            self._say(self.boxes, tr("已选 %s") % p)

    def _run_file(self):
        p = self.path.text().strip()
        if not os.path.isfile(p):
            self._say(self.boxes, tr("✗ 先选一个存在的文件"))
            return
        ext = os.path.splitext(p)[1].lower()
        if ext in (".html", ".htm", ".svg") and self._has_web:
            self.web.setUrl(QUrl.fromLocalFile(os.path.abspath(p)))
            self._say(self.boxes, tr("已在内置浏览器渲染 %s") % p)
        elif ext in (".html", ".htm"):
            import webbrowser
            webbrowser.open("file:///" + os.path.abspath(p).replace("\\", "/"))
            self._say(self.boxes, tr("已在系统浏览器打开 %s") % p)
        else:
            from qtgui.filepreview import analyze
            rep = analyze(p)
            if self._has_web:
                self.web.setHtml("<pre>%s</pre>" %
                                 rep["report"].replace("&", "&amp;").replace("<", "&lt;"))
            else:
                self.web.setPlainText(rep["report"])
            self._say(self.boxes, tr("已分析 %s（%s）") % (p, rep["kind"]))

    def _system(self):
        p = self.path.text().strip()
        if not os.path.isfile(p):
            self._say(self.boxes, tr("✗ 先选一个存在的文件"))
            return
        try:
            if sys.platform == "win32":
                os.startfile(p)  # noqa: S606
            elif sys.platform == "darwin":
                import subprocess
                subprocess.run(["open", p], check=False)
            else:
                import subprocess
                subprocess.run(["xdg-open", p], check=False)
            self._say(self.boxes, tr("已用系统默认程序打开 %s") % p)
        except Exception as exc:
            self._say(self.boxes, tr("✗ 打开失败：%s") % exc)


# ---------------------------------------------------------------- 3D 视频生成  / 3D video generation

class Anim3DStudio(_Base):
    """3D 视频工坊：物体形状/移动 + 相机视角/位移动 → MP4/GIF/HTML。 / 3D video studio: object shapes/motion + camera view/dolly -> MP4/GIF/HTML."""

    def __init__(self):
        super().__init__()
        from PySide6.QtGui import QPixmap
        from PySide6.QtWidgets import QDoubleSpinBox
        self.scene_path = QLineEdit(); self.scene_path.setReadOnly(True)
        self.gif_path = QLineEdit()
        self.mp4_path = QLineEdit()
        self.fps = QSpinBox(); self.fps.setRange(2, 30); self.fps.setValue(12)
        self.scale = QDoubleSpinBox(); self.scale.setRange(0.1, 1.0)
        self.scale.setValue(0.6); self.scale.setSingleStep(0.1)
        self.no_tts = QCheckBox(tr("不用朗读"))
        self.boxes = self._report_box()
        self.preview = QLabel(tr("渲染一帧预览会显示在这里"))
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setMinimumSize(320, 180)
        self.preview.setStyleSheet("background:#0b1020;color:#cbd5e0;border-radius:8px;")
        self._pix = QPixmap()

        form = QFormLayout()
        sr = QHBoxLayout(); sr.addWidget(self.scene_path, 1)
        b0 = QPushButton(tr("生成示例…")); b0.clicked.connect(self._sample); sr.addWidget(b0)
        b1 = QPushButton(tr("选场景…")); b1.clicked.connect(self._pick); sr.addWidget(b1)
        form.addRow(tr("3D 场景："), sr)
        gr = QHBoxLayout(); gr.addWidget(self.gif_path, 1)
        b2 = QPushButton(tr("GIF 输出…")); b2.clicked.connect(self._gif_dst); gr.addWidget(b2)
        form.addRow("GIF：", gr)
        mr = QHBoxLayout(); mr.addWidget(self.mp4_path, 1)
        b3 = QPushButton(tr("MP4 输出…")); b3.clicked.connect(self._mp4_dst); mr.addWidget(b3)
        form.addRow("MP4：", mr)
        opt = QHBoxLayout()
        opt.addWidget(QLabel(tr("帧率"))); opt.addWidget(self.fps)
        opt.addSpacing(10); opt.addWidget(QLabel(tr("缩放"))); opt.addWidget(self.scale)
        opt.addSpacing(10); opt.addWidget(self.no_tts); opt.addStretch(1)
        form.addRow("", opt)
        acts = QHBoxLayout()
        for label, fn in ((tr("场景信息"), self._info), (tr("渲染一帧"), self._frame),
                          (tr("导出 HTML"), self._html), (tr("渲染 GIF"), self._gif),
                          (tr("渲染 MP4"), self._mp4)):
            b = QPushButton(label); b.clicked.connect(fn); acts.addWidget(b)
        acts.addStretch(1)
        form.addRow("", acts)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        row = QHBoxLayout()
        row.addWidget(self.preview, 1)
        right = QVBoxLayout()
        right.addWidget(QLabel(tr("报告：")))
        right.addWidget(self.boxes, 1)
        row.addLayout(right, 1)
        lay.addLayout(row, 1)

    def _scene(self):
        from jsontool import anim3d
        path = self.scene_path.text().strip()
        if not path or not os.path.isfile(path):
            raise ValueError(tr("先选一个 3D 场景 JSON（或生成示例）"))
        with open(path, "r", encoding="utf-8") as fh:
            scene = json.load(fh)
        anim3d.validate_scene(scene)
        return scene

    def _pick(self):
        self.scene_path.setText(self._browse(
            False, tr("3D 场景 (*.json);;所有文件 (*.*)")) or self.scene_path.text())

    def _sample(self):
        from jsontool import anim3d
        path = self._browse(True, tr("3D 场景 (*.json)"))
        if not path:
            return
        def work():
            scene = anim3d.sample_scene("solar")
            anim3d.dumps(scene, path)
            return anim3d.scene_info(scene)
        rep = self._run_ret(self.boxes, work)
        if rep is not None:
            self.scene_path.setText(path)

    def _run_ret(self, box, fn):
        try:
            res = fn()
            self._say(box, json.dumps(res, ensure_ascii=False, indent=2)
                      if isinstance(res, (dict, list)) else str(res))
            return res
        except Exception as exc:
            self._say(box, "✗ %s: %s" % (type(exc).__name__, exc))
            return None

    def _gif_dst(self):
        self.gif_path.setText(self._browse(True, "GIF (*.gif)") or self.gif_path.text())

    def _mp4_dst(self):
        self.mp4_path.setText(self._browse(True, "MP4 (*.mp4)") or self.mp4_path.text())

    def _info(self):
        from jsontool import anim3d
        self._run(self.boxes, lambda: anim3d.scene_info(self._scene()))

    def _frame(self):
        from jsontool import anim3d
        def work():
            scene = self._scene()
            img = anim3d.render_frame(scene, 1.0,
                                      (int(640 * self.scale.value()),
                                       int(360 * self.scale.value())))
            out = os.path.join(tempfile.gettempdir(), "anim3d_frame.png")
            img.save(out)
            self._pix.load(out)
            self.preview.setPixmap(self._pix.scaled(self.preview.size(),
                                                    Qt.KeepAspectRatio,
                                                    Qt.SmoothTransformation))
            return {"frame": out, "size": list(img.size)}
        self._run(self.boxes, work)

    def _html(self):
        from jsontool import anim3d
        def work():
            scene = self._scene()
            out = self._browse(True, "HTML (*.html)")
            if not out:
                return {"cancelled": True}
            return anim3d.anim3d_to_html(scene, out, fps=self.fps.value(),
                                         scale=self.scale.value())
        self._run(self.boxes, work)

    def _gif(self):
        from jsontool import anim3d
        def work():
            scene = self._scene()
            out = self.gif_path.text().strip() or self._browse(True, "GIF (*.gif)")
            if not out:
                return {"cancelled": True}
            self.gif_path.setText(out)
            return anim3d.render_gif(scene, out, fps=self.fps.value(),
                                     scale=self.scale.value())
        self._run(self.boxes, work)

    def _mp4(self):
        from jsontool import anim3d
        def work():
            scene = self._scene()
            out = self.mp4_path.text().strip() or self._browse(True, "MP4 (*.mp4)")
            if not out:
                return {"cancelled": True}
            self.mp4_path.setText(out)
            return anim3d.anim3d_to_mp4(scene, out, fps=max(self.fps.value(), 12),
                                        scale=self.scale.value(),
                                        use_tts=not self.no_tts.isChecked())
        self._run(self.boxes, work)


__all__ = ["PdfTool", "OfficeCombiner", "NoteTool", "CliEmbed",
           "EditorTool", "RunPreview", "Anim3DStudio"]
