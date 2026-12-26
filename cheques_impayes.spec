# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec pour Gestion Chèques Impayés (compatible Velopack onedir).
"""
from PyInstaller.utils.hooks import collect_submodules

hidden_imports = [
    "PySide6.QtCharts",
    "PySide6.QtPrintSupport",
    "PySide6.QtSvg",
    "velopack",
    "openpyxl",
    "fitz",
    "reportlab.graphics.barcode",
] + collect_submodules("reportlab")

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=[],
    datas=[
        ("assets", "assets"),
    ],
    hiddenimports=hidden_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "scipy", "notebook"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="ChequesImpayes",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="ChequesImpayes",
)
