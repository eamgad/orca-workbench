# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the ORCA Workbench.

One file, no console window. Built on Windows in GitHub Actions:

    python -m PyInstaller --noconfirm --clean packaging/orca_workbench.spec

The same spec builds a working single-file binary on Linux, which is how it was
checked before the Windows build.
"""
from PyInstaller.utils.hooks import collect_submodules

hiddenimports = collect_submodules("orca_workbench")

a = Analysis(
    ["launcher.py"],
    pathex=[".."],
    binaries=[],
    datas=[],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets",
              "PySide6.QtQuick", "PySide6.QtQml", "PySide6.Qt3DCore",
              "PySide6.QtMultimedia", "PySide6.QtPdf", "PySide6.QtCharts",
              "PySide6.QtNetwork"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="ORCAWorkbench",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
