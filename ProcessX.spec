# PyInstaller spec - build with:  pyinstaller ProcessX.spec --noconfirm
import os
from PyInstaller.utils.hooks import collect_submodules

hidden = collect_submodules("pyqtgraph") + collect_submodules("reportlab") + [
    "PySide6.QtSvg", "algorithms", "core", "database", "reports", "ui"]
datas = [("data", "data")]
if os.path.isdir("assets"):
    datas.append(("assets", "assets"))
icon = "assets/icons/processx.ico" if os.path.exists("assets/icons/processx.ico") else None

a = Analysis(["main.py"], pathex=["."], datas=datas, hiddenimports=hidden, excludes=["tkinter", "unittest"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="ProcessX", console=False, icon=icon)
coll = COLLECT(exe, a.binaries, a.datas, name="ProcessX")
