"""cx_Freeze setup：生成 jsonbridge MSI 安装包。  / cx_Freeze setup: builds the jsonbridge MSI installer.  / cx_Freeze setup: builds the jsonbridge MSI installer.

build:  python packaging/setup_cxfreeze.py bdist_msi
产物:   dist/jsonbridge-<ver>-win64.msi  / Artifact: dist/jsonbridge-<ver>-win64.msi  / Artifact: dist/jsonbridge-<ver>-win64.msi
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIB = os.path.dirname(ROOT)
sys.path.insert(0, ROOT)
sys.path.insert(1, SIB)

import jsontool  # noqa: E402

FMT_MODULES = """
    fileobj.formats.txt fileobj.formats.md fileobj.formats.tex
    fileobj.formats.json fileobj.formats.url fileobj.formats.reg
    fileobj.formats.xml fileobj.formats.svg fileobj.formats.html
    fileobj.formats.rtf fileobj.formats.mhtml fileobj.formats.zip
    fileobj.formats.sb3 fileobj.formats.tar fileobj.formats.gz
    fileobj.formats.tgz fileobj.formats.docx fileobj.formats.xlsx
    fileobj.formats.pptx fileobj.formats.png fileobj.formats.jpeg
    fileobj.formats.gif fileobj.formats.bmp fileobj.formats.webp
    fileobj.formats.tiff fileobj.formats.ico fileobj.formats.wav
    fileobj.formats.mp3 fileobj.formats.midi fileobj.formats.ogg
    fileobj.formats.mp4 fileobj.formats.mov fileobj.formats.pdf
    fileobj.formats.obj fileobj.formats.stl fileobj.formats.glb
    fileobj.formats.ply fileobj.formats.off fileobj.formats.3mf
    fileobj.formats.rle fileobj.formats.mc fileobj.formats.psd
    fileobj.formats.dpx fileobj.formats.msi fileobj.formats.lnk
    fileobj.formats.ldb fileobj.formats.mp fileobj.formats.flac
    fileobj.formats.aac fileobj.formats.mkv fileobj.formats.webm
    fileobj.formats.avi fileobj.formats.flv fileobj.formats.fbx
    fileobj.formats.3d fileobj.formats.7z fileobj.formats.rar
""".split()

from cx_Freeze import Executable, setup  # noqa: E402

include_files = [
    ("docs", "docs"),
    ("README.md", "README.md"),
]

# 根目录 pyproject.toml 的 [project] 元数据会覆盖 setup() 关键字  / the root pyproject.toml [project] metadata overrides setup() keywords  / the root pyproject.toml [project] metadata overrides setup() keywords
# （setuptools 行为），MSI 名字会错成 fileobj-bridge-1.0.0。构建期间移开。  / (setuptools behavior), misnaming the MSI as fileobj-bridge-1.0.0. Moved aside during the build.  / (setuptools behavior), misnaming the MSI as fileobj-bridge-1.0.0. Moved aside during the build.
_pyproject = "pyproject.toml"
_hidden = "_pyproject.toml.msi-build"
_moved = False
if os.path.isfile(_pyproject):
    os.rename(_pyproject, _hidden)
    _moved = True
try:
    setup(
        name="jsonbridge",
    version=jsontool.__version__,
    description="任意文件 <-> JSON 双向转换工作台（CLI / GUI / Web 三模式）",
    executables=[
        Executable(os.path.join("packaging", "entry.py"),
                   base="Console", target_name="jsonbridge")
    ],
    options={
        "build_exe": {
            "includes": [
                "jsontool", "jsontool.anim", "jsontool.anim3d",
                "jsontool.animrender", "jsontool.tts", "jsontool.spill",
                "jsontool.sidefile", "jsontool.external",
                "web", "web.service", "web.server",
                "qtgui", "qtgui.app", "qtgui.tools", "qtgui.workbench",
                "qtgui.toolbrowser", "qtgui.filepreview", "qtgui.inspect",
                "ooxml_bridge", "notesbridge",
                "pyttsx3", "pyttsx3.drivers", "pyttsx3.drivers.sapi5",
                "comtypes",
            ] + FMT_MODULES,
            "path": [ROOT, os.path.join(SIB, "ooxml-bridge"),
                     os.path.join(SIB, "note-encode")] + sys.path,
            "excludes": ["tkinter", "matplotlib", "IPython", "pytest"],
            "silent": True,
        },
        "bdist_msi": {
            "upgrade_code": "{9b9dbb0c-b704-489d-8d82-dbd23e65a2a5}",
            "add_to_path": True,
        },
    },
)
finally:
    if _moved:
        os.rename(_hidden, _pyproject)
