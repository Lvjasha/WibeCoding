r"""Сборка одного exe: python build.py (нужен pyinstaller).

Результат - dist/TimeTracker.exe: один файл, который можно перенести на другой
компьютер и запустить двойным кликом, без Python и без папки с проектом.
База и настройки при этом лежат в %APPDATA%\TimeTracker.

Режимы:
  python build.py                -- onefile (один файл, распакуется во временную папку)
  python build.py --onedir       -- папка dist\TimeTracker\TimeTracker.exe
                                   (ничего не распаковывает: надёжнее перенос
                                   на чужой ПК, если антивирус или временная
                                   папка мешают однофайловой версии)

После сборки файл проверяется: считывается его внутренний архив и печатается
SHA-256 рядом лежащим SHA256SUMS.txt -- так видно, что exe не обрезан при
переносе на другой компьютер.
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EXE_NAME = "TimeTracker"


def digest(path: Path) -> str:
    """SHA-256 файла, посчитанный блоками (exe весит десятки мегабайт)."""
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def verify(path: Path) -> bool:
    """Проверяет, что собранный exe читается как архив PyInstaller."""
    if not path.exists():
        print(f"Нет файла: {path}")
        return False
    sha = digest(path)
    (path.parent / "SHA256SUMS.txt").write_text(f"{sha}  {path.name}\n",
                                                encoding="ascii")
    print()
    print(f"{path.name}: {path.stat().st_size / 1024 / 1024:.1f} МБ")
    print(f"SHA-256: {sha}")
    print(f"Контрольная сумма: {path.parent / 'SHA256SUMS.txt'}")
    try:
        from PyInstaller.archive.readers import CArchiveReader
    except ImportError:
        return True
    try:
        reader = CArchiveReader(str(path))
        entries = len(reader.toc)
    except Exception as exc:
        print(f"Внимание: архив exe не читается ({exc}) - файл пересоберите.")
        return False
    print(f"Архив в порядке: {entries} записей.")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Сборка приложения")
    parser.add_argument("--onedir", action="store_true",
                        help="собрать папкой: без распаковки во временную папку")
    args = parser.parse_args()

    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("Установите pyinstaller: python -m pip install --user pyinstaller")
        return 1

    build = ROOT / ("build_onedir" if args.onedir else "build")
    dist = ROOT / ("dist_onedir" if args.onedir else "dist")
    for folder in (build, dist):
        if folder.exists():
            shutil.rmtree(folder)

    py_args = [
        sys.executable, "-m", PyInstaller.__name__,
        "--noconfirm", "--clean",
        # Пути задаём явно: без них PyInstaller всегда пишет в dist/, и
        # portable-сборка стёрла бы однофайловую.
        "--distpath", str(dist),
        "--workpath", str(build),
        "--specpath", str(build),
        "--onedir" if args.onedir else "--onefile",
        "--name", EXE_NAME,
        "--windowed",
        "--icon", str(ROOT / "assets" / "app.ico"),
        "--add-data", f"{ROOT / 'assets'}{';'}assets",
        "--paths", str(ROOT / "src"),
        # Свои модули подключаются из src по пути; --paths этого достаточно,
        # но hidden-import защищает от «мёртвого» кода в анализаторе.
        "--hidden-import", "win32api",
        "--hidden-import", "psutil",
        # Исключаем только заведомо ненужное: браузерный движок, 3D, QML/Quick,
        # мультимедиа и графики. QtCore/Gui/Widgets остаются как есть.
        "--exclude-module", "PySide6.QtWebEngineCore",
        "--exclude-module", "PySide6.QtWebEngineWidgets",
        "--exclude-module", "PySide6.QtWebEngineQuick",
        "--exclude-module", "PySide6.Qt3DCore",
        "--exclude-module", "PySide6.Qt3DRender",
        "--exclude-module", "PySide6.QtMultimedia",
        "--exclude-module", "PySide6.QtMultimediaWidgets",
        "--exclude-module", "PySide6.QtQuick",
        "--exclude-module", "PySide6.QtQuick3D",
        "--exclude-module", "PySide6.QtQuickWidgets",
        "--exclude-module", "PySide6.QtQml",
        "--exclude-module", "PySide6.QtQuickControls2",
        "--exclude-module", "PySide6.QtCharts",
        "--exclude-module", "PySide6.QtDataVisualization",
        "--exclude-module", "PySide6.QtVirtualKeyboard",
        "--exclude-module", "tkinter",
        "--exclude-module", "unittest",
        "--exclude-module", "pydoc",
        str(ROOT / "src" / "main.py"),
    ]
    print(" ".join(py_args))
    result = subprocess.run(py_args, cwd=ROOT)
    if result.returncode == 0:
        if args.onedir:
            exe = dist / EXE_NAME / f"{EXE_NAME}.exe"
        else:
            exe = dist / f"{EXE_NAME}.exe"
        verify(exe)
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
