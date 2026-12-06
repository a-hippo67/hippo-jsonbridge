"""把 cx_Freeze 生成的英文 MSI 变成多语言安装包：默认英文，内嵌 zh-CN 变换。 / Make a cx_Freeze MSI multi-language: English base with an embedded zh-CN transform.

产物仍是单个 .msi：双击时按系统区域自动选中文/英文；也可用
``msiexec /i jsonbridge-<ver>-win64.msi TRANSFORMS=:2052`` 强制中文。
用法: python packaging/localize_msi.py <path-to-msi>
"""
import os
import shutil
import sys
import tempfile

import msilib
import win32com.client as win32

# zh-CN -> 2052, en-US -> 1033.
BASE_LANG = "1033"
ZH_LANG = "2052"

ZH_STRINGS = {
    # Dialog.Title
    "[ProductName] Setup": "[ProductName] 安装程序",
    # Control.Text
    "Completing the [ProductName] installer": "正在完成 [ProductName] 安装",
    "[ProductName] installer ended prematurely": "[ProductName] 安装提前结束",
    "[ProductName] installer was interrupted": "[ProductName] 安装被中断",
    "Welcome to the [ProductName] installer": "欢迎使用 [ProductName] 安装程序",
    "Welcome to the [ProductName] Setup Wizard": "欢迎使用 [ProductName] 安装向导",
    "Select destination directory": "选择安装目录",
    "Click the Finish button to exit the installer.": "点击“完成”退出安装程序。",
    "[ProductName] setup ended prematurely because of an error. Your system has not been modified. To install this program at a later time, please run the installation again.": "[ProductName] 安装因错误提前结束。系统未被修改。如需稍后安装，请重新运行安装程序。",
    "[ProductName] setup was interrupted. Your system has not been modified. To install this program at a later time, please run the installation again.": "[ProductName] 安装被中断。系统未被修改。如需稍后安装，请重新运行安装程序。",
    "Please wait while the installer prepares to guide you through the installation.": "请稍候，安装程序正在准备安装。",
    "Pondering...": "请稍候...",
    "Please wait while the installer [Progress2] [ProductName].": "请稍候，正在 [Progress2] [ProductName]。",
    "Select whether you want to repair or remove [ProductName].": "请选择修复还是卸载 [ProductName]。",
    "&Repair [ProductName]": "修复 [ProductName]",
    "Re&move [ProductName]": "卸载 [ProductName]",
    "Please wait while the installer finishes determining your disk space requirements.": "请稍候，安装程序正在计算磁盘空间需求。",
    "Are you sure you want to cancel [ProductName] installation?": "确定要取消 [ProductName] 的安装吗？",
    "Some files that need to be updated are currently in use.": "有些需要更新的文件正在使用中。",
    "The following applications are using files that need to be updated by this setup. Close these applications and then click Retry to continue the installation or Cancel to exit it.": "以下程序正在使用本安装需要更新的文件。请关闭这些程序，然后点“重试”继续安装，或点“取消”退出。",
    "Files in Use": "文件正在使用",
    "Cancel": "取消",
    "Finish": "完成",
    "< Back": "< 上一步",
    "Back": "上一步",
    "Next": "下一步",
    "Next >": "下一步 >",
    "Yes": "是",
    "No": "否",
    "Abort": "中止",
    "Ignore": "忽略",
    "Ok": "确定",
    "Retry": "重试",
    "Exit": "退出",
    "Return": "返回",
    "Up": "上一级",
    "New": "新建",
    "Status:": "状态：",
}

# 产品名在中文界面里带上中文说明；英文包仍叫 jsonbridge。
ZH_PRODUCT_NAME = "jsonbridge 文件工作台"


def sql_quote(value):
    return "'" + str(value).replace("'", "''") + "'"


def import_codepage(installer, msi_path, folder, codepage=936):
    """用 _ForceCodepage 伪表把副本数据库切到中文代码页。 / Switch the copy's DB codepage via _ForceCodepage."""
    idt = os.path.join(folder, "_ForceCodepage.idt")
    with open(idt, "w", encoding="ascii") as f:
        f.write("\n\n%d\t_ForceCodepage\n" % codepage)
    db = installer.OpenDatabase(msi_path, 1)
    db.Import(folder, "_ForceCodepage.idt")
    db.Commit()


def run_update(db, sql):
    view = db.OpenView(sql)
    view.Execute(None)
    view.Close()


def localize_zh_copy(msi_path):
    """把英文副本改成中文 UI 变体。 / Turn the English copy into the zh-CN UI variant."""
    db = msilib.OpenDatabase(msi_path, msilib.MSIDBOPEN_DIRECT)
    run_update(db, "UPDATE `Property` SET `Value`=%s WHERE `Property`='ProductName'" % sql_quote(ZH_PRODUCT_NAME))
    run_update(db, "UPDATE `Property` SET `Value`=%s WHERE `Property`='ProductLanguage'" % sql_quote(ZH_LANG))
    run_update(db, "UPDATE `Property` SET `Value`=%s WHERE `Property`='Progress1'" % sql_quote("正在安装"))
    run_update(db, "UPDATE `Property` SET `Value`=%s WHERE `Property`='Progress2'" % sql_quote("安装"))
    for table, col in (("Dialog", "Title"), ("Control", "Text")):
        rows = []
        view = db.OpenView("SELECT `%s` FROM `%s`" % (col, table))
        view.Execute(None)
        while True:
            rec = view.Fetch()
            if rec is None:
                break
            try:
                rows.append(rec.GetString(1))
            except Exception:
                rows.append(None)
        view.Close()
        for old in rows:
            if old in ZH_STRINGS:
                run_update(db, "UPDATE `%s` SET `%s`=%s WHERE `%s`=%s" % (
                    table, col, sql_quote(ZH_STRINGS[old]), col, sql_quote(old)))
    # cx_Freeze 在没给 license 文件时也会塞这条 UI 序列，但不会生成对应对话框，会报错。
    run_update(db, "DELETE FROM `InstallUISequence` WHERE `Action`='LicenseAgreementDlg'")
    db.Commit()


def remove_broken_license_sequence(msi_path):
    """英文基包同样去掉无效的 license UI 序列。 / Drop the broken license UI row from the base too."""
    db = msilib.OpenDatabase(msi_path, msilib.MSIDBOPEN_DIRECT)
    run_update(db, "DELETE FROM `InstallUISequence` WHERE `Action`='LicenseAgreementDlg'")
    db.Commit()


def make_transform(installer, base_path, zh_path, transform_path):
    """生成 base -> zh 的变换文件。 / Generate the base -> zh transform file."""
    base = installer.OpenDatabase(base_path, 0)
    zh = installer.OpenDatabase(zh_path, 0)
    zh.GenerateTransform(base, transform_path)
    zh.CreateTransformSummaryInfo(base, transform_path, 0, 0)


def embed_transform_and_set_languages(base_path, transform_path):
    """把 2052 变换嵌进 _Storages，并在 Summary Template 里声明两种语言。 / Embed 2052 and declare languages."""
    db = msilib.OpenDatabase(base_path, msilib.MSIDBOPEN_DIRECT)
    view = db.OpenView("SELECT `Name`,`Data` FROM `_Storages`")
    rec = msilib.CreateRecord(2)
    rec.SetString(1, ZH_LANG)
    rec.SetStream(2, transform_path)
    view.Execute(None)
    view.Modify(3, rec)
    view.Close()

    si = db.GetSummaryInformation(5)
    si.SetProperty(msilib.PID_TEMPLATE, "x64;%s,%s" % (BASE_LANG, ZH_LANG))
    si.Persist()
    db.Commit()


def set_package_code(msi_path):
    """改包就算没签名也要换 PackageCode。 / Any package content change requires a new PackageCode."""
    db = msilib.OpenDatabase(msi_path, msilib.MSIDBOPEN_DIRECT)
    si = db.GetSummaryInformation(5)
    si.SetProperty(msilib.PID_REVNUMBER, msilib.UuidCreate())
    si.Persist()
    db.Commit()


def main():
    if len(sys.argv) != 2:
        sys.exit("用法: python packaging/localize_msi.py <msi>")
    msi_path = os.path.abspath(sys.argv[1])
    if not os.path.isfile(msi_path):
        sys.exit("MSI 不存在: %s" % msi_path)

    installer = win32.Dispatch("WindowsInstaller.Installer")
    with tempfile.TemporaryDirectory(prefix="jsonbridge-msi-") as tmp:
        zh_path = os.path.join(tmp, "zh.msi")
        transform_path = os.path.join(tmp, "2052.mst")
        shutil.copy2(msi_path, zh_path)
        remove_broken_license_sequence(msi_path)
        import_codepage(installer, zh_path, tmp, codepage=936)
        localize_zh_copy(zh_path)
        make_transform(installer, msi_path, zh_path, transform_path)
        embed_transform_and_set_languages(msi_path, transform_path)
        set_package_code(msi_path)
    print("multi-language MSI:", msi_path, flush=True)


if __name__ == "__main__":
    main()
