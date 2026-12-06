"""jsonbridge.exe 入口（PyInstaller / cx_Freeze 共用）。  / jsonbridge.exe entry (shared by PyInstaller / cx_Freeze).  / jsonbridge.exe entry (shared by PyInstaller / cx_Freeze).

职责：  / Responsibilities:  / Responsibilities:
1. 冻结环境下把 exe 旁的 extend/ 注册为扩展目录（fileobj.formats 会优先从这里  / 1. In frozen environments, register the extend/ next to the exe as the extension directory (fileobj.formats loads  / 1. In frozen environments, register the extend/ next to the exe as the extension directory (fileobj.formats loads
   加载格式处理器，改 .py 即改行为，不用重新打包）。  / format handlers from there first — edit the .py to change behavior, no repackaging needed).  / format handlers from there first — edit the .py to change behavior, no repackaging needed).
2. 无参数 → 直接启动图形界面（左树右页 + 内嵌 CLI + Web 服务控制台）。  / 2. No arguments -> start the GUI directly (left tree + right page, embedded CLI, Web service console).  / 2. No arguments -> start the GUI directly (left tree + right page, embedded CLI, Web service console).
3. 带参数 → 透传给 jsontool.cli.main（CLI 共用同一入口）。  / 3. With arguments -> pass through to jsontool.cli.main (the CLI shares this entry).  / 3. With arguments -> pass through to jsontool.cli.main (the CLI shares this entry).
"""
import os
import sys

if getattr(sys, "frozen", False):
    base = os.path.dirname(os.path.abspath(sys.executable))
    ext = os.path.join(base, "extend")
    if os.path.isdir(ext):
        os.environ.setdefault("JSONBRIDGE_EXTEND", ext)
    # ffmpeg.exe 随包解压在 _MEIPASS（exe 旁也找一份，便于手动换版本）  / ffmpeg.exe unpacks to _MEIPASS (also looked up beside the exe, for easy manual upgrades)  / ffmpeg.exe unpacks to _MEIPASS (also looked up beside the exe, for easy manual upgrades)
    meipass = getattr(sys, "_MEIPASS", None)
    cands = ([os.path.join(meipass, "ffmpeg.exe")] if meipass else []) + \
            [os.path.join(base, "ffmpeg.exe")]
    for cand in cands:
        if os.path.isfile(cand):
            os.environ.setdefault("IMAGEIO_FFMPEG_EXE", cand)
            break

if __name__ == "__main__":
    if len(sys.argv) == 1:
        from qtgui.app import main as gui_main  # noqa: E402
        sys.exit(gui_main())
    from jsontool.cli import main  # noqa: E402
    sys.exit(main())
