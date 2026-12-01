"""Сборка ScreenRecorder: PyInstaller + очистка + ffmpeg рядом с exe."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV_PY = ROOT / ".venv" / "Scripts" / "python.exe"

# Файлы и папки, которые не нужны рантайму (тянет hook PySide6).
DROP_PATTERNS = [
    "PySide6/opengl32sw.dll",
    "PySide6/Qt6Quick.dll",
    "PySide6/Qt6Qml.dll",
    "PySide6/Qt6QmlModels.dll",
    "PySide6/Qt6QmlIntegration.dll",
    "PySide6/Qt6Pdf.dll",
    "PySide6/Qt6PdfWidgets.dll",
    "PySide6/Qt6Network.dll",
    "PySide6/Qt6Charts*",
    "PySide6/Qt6Designer.dll",
    "PySide6/Qt6Help.dll",
    "PySide6/Qt6Test.dll",
    "PySide6/plugins/platforms/qdirect2d.dll",
    "PySide6/plugins/platforms/qoffscreen.dll",
    "PySide6/plugins/platforms/qminimal.dll",
    "PySide6/plugins/imageformats/qpdf.dll",
    "PySide6/plugins/imageformats/qsvg.dll",
    "PySide6/plugins/imageformats/qtga.dll",
    "PySide6/plugins/imageformats/qwbmp.dll",
    "PySide6/plugins/imageformats/qwebp.dll",
    "PySide6/plugins/styles/qmodernwindowsstyle.dll",
    "PIL/_avif*.pyd",
    "PIL/_webp*.pyd",
    "PIL/_imagingtk*.pyd",
    "PySide6/qml",
    "PySide6/translations",
]


def run(cmd) -> int:
    print("+", " ".join(str(c) for c in cmd), flush=True)
    return subprocess.run(cmd).returncode


def main() -> int:
    if run([str(VENV_PY), "-m", "PyInstaller", "build.spec", "--noconfirm",
            "--distpath", "dist", "--workpath", "build"]) != 0:
        print("PyInstaller FAILED")
        return 1

    app_dir = ROOT / "dist" / "ScreenRecorder"
    internal = app_dir / "_internal"

    removed = 0
    for pattern in DROP_PATTERNS:
        for target in internal.glob(pattern):
            try:
                if target.is_dir():
                    shutil.rmtree(target, ignore_errors=True)
                else:
                    target.unlink()
                removed += 1
            except Exception as exc:
                print("skip", target, exc)
    print("dropped entries:", removed)

    ffmpeg = ROOT / "binaries" / "ffmpeg.exe"
    if ffmpeg.exists():
        shutil.copy2(ffmpeg, app_dir / "ffmpeg.exe")
    else:
        print("WARNING: binaries/ffmpeg.exe not found")

    # UCRT (python312.dll требует ucrtbase.dll + api-ms-win-*.dll).
    # PyInstaller системные DLL не включает; на свежих Win10/11 они есть
    # в системе, но для гарантии кладём полный redist-набор в _internal.
    internal.mkdir(exist_ok=True)
    sysroot = Path(os.environ.get("SystemRoot", "C:" + os.sep + "Windows"))
    redist = Path("C:" + os.sep + "Program Files (x86)" + os.sep + "Windows Kits")
    ucrt_src = None
    for cand in sorted(redist.glob("*/ucrt/DLLs/x64"), reverse=True):
        if cand.is_dir():
            ucrt_src = cand
            break
    if ucrt_src is None and (sysroot / "System32" / "downlevel").is_dir():
        ucrt_src = sysroot / "System32" / "downlevel"
    copied = 0
    if ucrt_src is not None:
        for dll in sorted(ucrt_src.glob("api-ms-win-*.dll")):
            try:
                shutil.copy2(dll, internal / dll.name)
                copied += 1
            except Exception as exc:
                print("skip", dll, exc)
    for ucrt in (internal / "ucrtbase.dll", sysroot / "System32" / "ucrtbase.dll"):
        if ucrt.is_file():
            shutil.copy2(ucrt, internal / "ucrtbase.dll")
            copied += 1
            break
    print("ucrt dlls copied:", copied, "src:", ucrt_src)

    total = sum(f.stat().st_size for f in app_dir.rglob("*") if f.is_file())
    print(f"dist size: {total / 1024 / 1024:.1f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
