"""一键打包 release 目录 + MSI。  / One-shot packaging of the release directory + MSI.  / One-shot packaging of the release directory + MSI.

用法: python packaging/build_release.py [--skip-msi]  / Usage: python packaging/build_release.py [--skip-msi]  / Usage: python packaging/build_release.py [--skip-msi]

产物（release/ 下）:  / Artifacts (under release/):  / Artifacts (under release/):
  jsonbridge-v<ver>/            发布目录  / release directory  / release directory
    jsonbridge.exe              PyInstaller 单文件入口（含 GUI/Web/CLI 全部功能）  / PyInstaller single-file entry (GUI/Web/CLI all included)  / PyInstaller single-file entry (GUI/Web/CLI all included)
    extend/                     格式处理器 .py（改这里即改行为，exe 热加载）  / format handler .py files (edit to change behavior; exe hot-reloads)  / format handler .py files (edit to change behavior; exe hot-reloads)
    gui/                        GUI 源码参考  / GUI source reference  / GUI source reference
    web/                        Web 服务源码参考  / Web service source reference  / Web service source reference
    docs/                       JSON 写法手册  / JSON authoring manual  / JSON authoring manual
    README.md
  jsonbridge-v<ver>.zip         上目录的压缩包  / zip of the directory above  / zip of the directory above
  jsonbridge-<ver>-win64.msi    cx_Freeze 生成的 MSI 安装包  / MSI installer built by cx_Freeze  / MSI installer built by cx_Freeze
"""
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable
os.chdir(ROOT)
sys.path.insert(0, ROOT)

import jsontool  # noqa: E402

VER = jsontool.__version__
REL = os.path.join(ROOT, "release")
APP = os.path.join(REL, "jsonbridge-v%s" % VER)
SKIP_MSI = "--skip-msi" in sys.argv


def run(cmd, **kw):
    print("+", " ".join(cmd), flush=True)
    r = subprocess.run(cmd, cwd=ROOT, **kw)
    if r.returncode:
        sys.exit("命令失败: %s" % " ".join(cmd))


def copytree(src, dst, ignore_shutil=True):
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(src, dst,
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".git")
                    if ignore_shutil else None)


def main():
    os.makedirs(REL, exist_ok=True)

    # ---- 1. PyInstaller: 单文件 exe --------------------------------------  / 1. PyInstaller: single-file exe  / 1. PyInstaller: single-file exe
    run([PY, "-m", "PyInstaller", "packaging/jsonbridge.spec", "--noconfirm",
         "--distpath", os.path.join(ROOT, "build", "dist"),
         "--workpath", os.path.join(ROOT, "build", "work")])
    exe = os.path.join(ROOT, "build", "dist", "jsonbridge.exe")
    if not os.path.isfile(exe):
        sys.exit("PyInstaller 未产出 jsonbridge.exe")

    # ---- 2. 组装发布目录 --------------------------------------------------  / 2. assemble the release directory  / 2. assemble the release directory
    if os.path.isdir(APP):
        shutil.rmtree(APP)
    os.makedirs(APP)
    shutil.copy2(exe, os.path.join(APP, "jsonbridge.exe"))
    copytree(os.path.join(ROOT, "fileobj", "formats"),
             os.path.join(APP, "extend"))
    # extend 只留格式处理器；helpers 已内置，重复会误导  / extend keeps only format handlers; helpers are builtin, duplicates would mislead  / extend keeps only format handlers; helpers are builtin, duplicates would mislead
    for f in ("__init__.py",):
        p = os.path.join(APP, "extend", f)
        os.path.isfile(p) and os.remove(p)
    copytree(os.path.join(ROOT, "qtgui"), os.path.join(APP, "gui"))
    copytree(os.path.join(ROOT, "web"), os.path.join(APP, "web"))
    copytree(os.path.join(ROOT, "docs"), os.path.join(APP, "docs"))
    shutil.copy2(os.path.join(ROOT, "README.md"),
                 os.path.join(APP, "README.md"))

    # ---- 3. zip -----------------------------------------------------------
    zip_path = os.path.join(REL, "jsonbridge-v%s.zip" % VER)
    if os.path.isfile(zip_path):
        os.remove(zip_path)
    shutil.make_archive(zip_path[:-4], "zip", APP)
    print("zip:", zip_path, flush=True)

    # ---- 4. MSI（cx_Freeze） ---------------------------------------------- / MSI (cx_Freeze)
    if not SKIP_MSI:
        run([PY, os.path.join("packaging", "setup_cxfreeze.py"), "bdist_msi"])
        msi_src = None
        for f in os.listdir(os.path.join(ROOT, "dist")):
            if f.endswith(".msi"):
                msi_src = os.path.join(ROOT, "dist", f)
        if not msi_src:
            sys.exit("cx_Freeze 未产出 MSI")
        msi_dst = os.path.join(REL, "jsonbridge-%s-win64.msi" % VER)
        shutil.copy2(msi_src, msi_dst)
        # 单个 MSI 支持双语安装：默认英文，内嵌 zh-CN 变换，按系统区域自动切换。
        run([PY, os.path.join("packaging", "localize_msi.py"), msi_dst])
        print("msi:", msi_dst, flush=True)

    print("DONE ->", APP, flush=True)


if __name__ == "__main__":
    main()
