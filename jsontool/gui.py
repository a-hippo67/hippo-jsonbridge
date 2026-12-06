"""jsontool 图形界面：view / edit / transform。  / jsontool GUI: view / edit / transform.

布局（Tkinter，零第三方依赖）：  / Layout (Tkinter, zero third-party deps):

    [打开文件] [保存JSON] [应用编辑] [tran构建] [往返验证] | 状态: ...  # buttons: Open file / Save JSON / Apply edits / tran build / Roundtrip check | status: ...
    +------------------------+---------------------------+
    |  JSON 对象树 (Tree)     |  JSON 文本编辑器 (Text)    |  # left: JSON object tree / right: JSON text editor
    |  每行显示 路径 = 值      |  Pretty JSON，可改        |  # left: path = value per line / right: pretty JSON, editable
    +------------------------+---------------------------+
    |  报告区（verdict / 产物路径）                           |
    +-------------------------------------------------------+

三个动作与库的对应关系：  / How the three actions map to the library:

* view   —— ``jsontool.open_flow(path)``：树 + 编辑器双向看  / view — jsontool.open_flow(path): tree + editor, two-way view
* edit   —— 编辑器改 JSON → "应用编辑" 解析回对象 → 更新树  / edit — edit JSON in the editor → Apply edit parses back → tree updates
* transform —— "tran构建" 把当前对象反转换成原格式文件；  / transform — 'Build (tran)' reverse-converts the current object to its format;
               "往返验证" 对源文件跑 load->build->比对并如实报级别  / 'Roundtrip check' runs load→build→compare on the source and reports the level honestly

无头测试可全程绕开对话框：``load_path`` / ``apply_editor`` /  / Headless tests bypass dialogs entirely: load_path / apply_editor /
``tran_to`` / ``roundtrip`` 都接受显式参数。  / tran_to / roundtrip all accept explicit arguments.
"""
from __future__ import annotations

import json
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Optional

from . import __version__, groups, open_flow
from .flow import Flow


def _short(text: str, limit: int = 64) -> str:
    text = text.replace("\n", "\\n")
    return text if len(text) <= limit else text[:limit] + "…"


class JsonToolApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("jsontool %s — 文件对象 view / edit / transform" % __version__)
        self.flow: Optional[Flow] = None
        self._build_ui()

    # ---------------------------------------------------------------- UI
    def _build_ui(self) -> None:
        top = ttk.Frame(self.root, padding=4)
        top.pack(fill="x")
        for text, cmd in (
            ("打开文件", self.on_open),
            ("保存 JSON", self.on_save_json),
            ("应用编辑", self.on_apply),
            ("tran 构建", self.on_tran),
            ("往返验证", self.on_roundtrip),
        ):
            ttk.Button(top, text=text, command=cmd).pack(side="left", padx=3)

        self.status = tk.StringVar(value="打开一个文件开始（任何 fileobj 认识的格式）")
        ttk.Label(self.root, textvariable=self.status, padding=(6, 2),
                  anchor="w").pack(fill="x", side="bottom")

        self.report = tk.Text(self.root, height=6, state="disabled",
                              font=("Consolas", 9))
        self.report.pack(fill="x", side="bottom")

        pane = ttk.Panedwindow(self.root, orient="horizontal")
        pane.pack(fill="both", expand=True)

        # 左：对象树  / left: object tree
        left = ttk.Frame(pane)
        self.tree = ttk.Treeview(left, columns=("value",), show="tree headings")
        self.tree.heading("#0", text="路径")
        self.tree.heading("value", text="值")
        ysb = ttk.Scrollbar(left, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=ysb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        ysb.pack(side="right", fill="y")
        pane.add(left, weight=1)

        # 右：JSON 编辑器  / right: JSON editor
        right = ttk.Frame(pane)
        self.editor = tk.Text(right, font=("Consolas", 10), undo=True)
        esb = ttk.Scrollbar(right, orient="vertical", command=self.editor.yview)
        self.editor.configure(yscrollcommand=esb.set)
        esb.pack(side="right", fill="y")
        self.editor.pack(side="left", fill="both", expand=True)
        pane.add(right, weight=2)

    # ------------------------------------------------------------- 状态区  / status area
    def _set_status(self, text: str) -> None:
        self.status.set(text)

    def _append_report(self, text: str) -> None:
        self.report.configure(state="normal")
        self.report.insert("1.0", text + "\n")
        self.report.configure(state="disabled")

    # --------------------------------------------------------------- view
    def load_path(self, path: str) -> Flow:
        flow = open_flow(path)
        self.flow = flow
        self.root.title("jsontool — %s" % os.path.basename(path))
        obj = flow.json()
        self._show_json(obj)
        self._fill_tree(obj)
        meta = obj.get("meta", {})
        self._set_status("%s  |  format=%s  lossless=%s  size=%d B"
                         % (os.path.basename(path), obj.get("format"),
                            obj.get("lossless"), meta.get("size", 0)))
        return flow

    def _show_json(self, obj: dict) -> None:
        self.editor.delete("1.0", "end")
        self.editor.insert("1.0", json.dumps(obj, ensure_ascii=False, indent=2))

    def _fill_tree(self, obj, parent: str = "", path: str = "$") -> None:
        if parent == "":
            self.tree.delete(*self.tree.get_children(""))   # 重建前清空，防 iid 冲突 / clear before rebuild to avoid iid clashes
        if isinstance(obj, dict):
            self.tree.insert(parent, "end", iid=path or "$",
                             text=path, values=("{…%d 键}" % len(obj),))
            for key, value in obj.items():
                self._fill_tree(value, path, "%s.%s" % (path, key))
        elif isinstance(obj, list):
            self.tree.insert(parent, "end", iid=path,
                             text=path, values=("[…%d 项]" % len(obj),))
            for i, value in enumerate(obj[:200]):     # 大列表只展开前 200 项 / expand only the first 200 items of big lists
                self._fill_tree(value, path, "%s[%d]" % (path, i))
        else:
            self.tree.insert(parent, "end", iid=path, text=path,
                             values=(_short(repr(obj)),))

    # --------------------------------------------------------------- edit
    def apply_editor(self) -> dict:
        """编辑器文本 -> 对象（校验 JSON 与 kind），更新树。 / Editor text → object (validates JSON and kind), updates the tree."""
        text = self.editor.get("1.0", "end-1c")
        try:
            obj = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError("JSON 不合法：%s（行 %d 列 %d）"
                             % (exc.msg, exc.lineno, exc.colno)) from None
        if not isinstance(obj, dict) or "kind" not in obj:
            raise ValueError("顶层必须是带 kind 字段的对象")
        if self.flow is not None:
            self.flow._obj = obj
        self._fill_tree(obj)
        return obj

    # ---------------------------------------------------------- transform
    def tran_to(self, path: str) -> dict:
        """当前对象 -> 原格式文件。返回报告。 / Current object → original-format file. Returns a report."""
        obj = self.apply_editor()
        ext = os.path.splitext(path)[1].lower().lstrip(".")
        from . import _find
        ns = _find(ext)
        flow = ns.tran(obj, path)
        rep = flow.done()
        self._append_report("tran  →  %s  (%d 字节)" % (rep["output"], rep["size"]))
        self._set_status("已构建 %s（对象 kind=%s）" % (os.path.basename(path), obj["kind"]))
        return rep

    def roundtrip(self) -> dict:
        """对源文件做往返自证，报告写进报告区。 / Roundtrip self-check of the source file, report into the report area."""
        if self.flow is None or not self.flow.source:
            raise ValueError("先打开一个源文件")
        self.flow.roundtrip()
        rep = self.flow.done()
        self._append_report("roundtrip  %s  verdict=%s  byte_identical=%s  claimed=%s"
                            % (os.path.basename(rep["source"]), rep["verdict"],
                               rep["byte_identical"], rep["claimed_lossless"]))
        self._set_status("往返完成：%s" % rep["verdict"])
        return rep

    def save_json(self, path: str) -> str:
        self.apply_editor()
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(self.flow.json(), fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        self._append_report("save  →  %s" % path)
        return path

    # ------------------------------------------------------- 对话框包装  / dialog wrappers
    def on_open(self) -> None:
        exts = " ".join("*.%s" % e for es in groups().values() for e in es)
        path = filedialog.askopenfilename(title="打开文件",
                                          filetypes=[("认识的格式", exts), ("所有文件", "*.*")])
        if path:
            try:
                self.load_path(path)
            except Exception as exc:
                messagebox.showerror("打开失败", str(exc))

    def on_save_json(self) -> None:
        if self.flow is None:
            return
        path = filedialog.asksaveasfilename(defaultextension=".json",
                                            initialfile=os.path.splitext(
                                                os.path.basename(self.flow.source))[0] + ".json")
        if path:
            try:
                self.save_json(path)
            except Exception as exc:
                messagebox.showerror("保存失败", str(exc))

    def on_apply(self) -> None:
        try:
            self.apply_editor()
            self._set_status("编辑已应用，对象树已刷新")
        except ValueError as exc:
            messagebox.showerror("编辑未应用", str(exc))

    def on_tran(self) -> None:
        if self.flow is None:
            return
        src_ext = os.path.splitext(self.flow.source)[1]
        path = filedialog.asksaveasfilename(defaultextension=src_ext,
                                            initialfile=os.path.basename(self.flow.source))
        if path:
            try:
                self.tran_to(path)
            except Exception as exc:
                messagebox.showerror("构建失败", str(exc))

    def on_roundtrip(self) -> None:
        try:
            self.roundtrip()
        except Exception as exc:
            messagebox.showerror("往返失败", str(exc))


def main() -> None:
    root = tk.Tk()
    root.geometry("1000x640")
    JsonToolApp(root)
    root.mainloop()
