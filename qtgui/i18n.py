"""qtgui 双语界面层：翻译、语言记忆与首次启动选择。 / Bilingual UI layer: translation, language memory and first-run chooser.

语言优先级：QSettings("Yan", "jsonbridge")/ui/lang > 环境变量 JSONBRIDGE_LANG > "zh"。
Language priority: QSettings("Yan", "jsonbridge")/ui/lang > JSONBRIDGE_LANG > "zh".
切换语言后需重启生效；控件文本在构建时固定。 / Restart after switching; widget text is fixed at construction.
"""
from __future__ import annotations

import os

try:
    from .i18n_en import EN
except ImportError:  # frozen/direct-exec fallback
    EN = {}

_LANG = None


def get_lang() -> str:
    global _LANG
    if _LANG is None:
        lang = "zh"
        try:
            from PySide6.QtCore import QSettings
            value = QSettings("Yan", "jsonbridge").value("ui/lang")
            if value in ("zh", "en"):
                lang = value
        except Exception:
            pass
        if os.environ.get("JSONBRIDGE_LANG") in ("zh", "en"):
            lang = os.environ["JSONBRIDGE_LANG"]
        _LANG = lang
    return _LANG


def set_lang(lang: str) -> None:
    """写盘记忆语言。 / Persist the language choice."""
    global _LANG
    _LANG = lang
    try:
        from PySide6.QtCore import QSettings
        QSettings("Yan", "jsonbridge").setValue("ui/lang", lang)
    except Exception:
        pass


def tr(text: str) -> str:
    """中文查英文表，未命中则原样返回。 / Look up English, returning the source on a miss."""
    if get_lang() != "en":
        return text
    return EN.get(text, text)


def ensure_lang() -> None:
    """首次启动弹语言选择（选过一次就不再弹）。 / First-launch chooser, shown only once."""
    try:
        from PySide6.QtCore import QSettings
    except Exception:
        return
    settings = QSettings("Yan", "jsonbridge")
    if settings.contains("ui/lang"):
        return
    try:
        from PySide6.QtWidgets import QMessageBox
        box = QMessageBox()
        box.setWindowTitle("语言 / Language")
        box.setText("请选择界面语言 / Choose the UI language:")
        zh = box.addButton("中文 (Chinese)", QMessageBox.YesRole)
        en = box.addButton("English", QMessageBox.NoRole)
        box.exec()
        set_lang("zh" if box.clickedButton() is zh else "en")
    except Exception:
        set_lang("zh")
