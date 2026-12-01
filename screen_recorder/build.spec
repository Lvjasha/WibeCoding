# -*- mode: python ; coding: utf-8 -*-
"""Сборка ScreenRecorder (one-dir: exe + ffmpeg.exe рядом)."""

import sys
from pathlib import Path

src = str(Path(SPECPATH).resolve() / "src")

a = Analysis(
    [str(Path(src) / "main.py")],
    pathex=[src],
    binaries=[],
    datas=[(str(Path(SPECPATH).resolve() / "assets" / "app.ico"), ".")],
    hiddenimports=[
        "pyaudiowpatch", "mss", "numpy", "PIL",
        "PySide6.QtWidgets", "PySide6.QtGui", "PySide6.QtCore",
    ],
    excludes=[
        "scipy",
        "scipy.*",
        "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets",
        "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQmlModels",
        "PySide6.QtNetwork", "PySide6.QtNetworkAuth", "PySide6.QtPdf",
        "PySide6.QtPdfWidgets", "PySide6.QtCharts", "PySide6.QtDataVis",
        "PySide6.Qt3DCore", "PySide6.QtBluetooth", "PySide6.QtNfc",
        "PySide6.QtPositioning", "PySide6.QtLocation", "PySide6.QtSensors",
        "PySide6.QtSerialPort", "PySide6.QtTest", "PySide6.QtDesigner",
        "PySide6.QtHelp", "PySide6.QtMultimedia", "PySide6.QtSql",
        "PySide6.QtSvgWidgets", "tkinter", "matplotlib", "scipy",
        "imageio_ffmpeg", "sounddevice",
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
)
pyz = PYZ(a.pure, a.zipped_data)

exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="ScreenRecorder",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=str(Path(SPECPATH).resolve() / "assets" / "app.ico"),
)

coll = COLLECT(
    exe, a.binaries, a.zipfiles, a.datas,
    strip=False, upx=False, name="ScreenRecorder",
)
