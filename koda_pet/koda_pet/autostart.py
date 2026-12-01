"""Автозапуск при входе в Windows через ветку реестра HKCU."""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

log = logging.getLogger(__name__)

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "KodaPet"


def _command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{Path(sys.executable).resolve()}"'
    root = Path(__file__).resolve().parent.parent
    entry = root / "main.py"
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    exe = pythonw if pythonw.exists() else Path(sys.executable)
    return f'"{exe}" "{entry}"'


def current_value() -> str:
    """Что сейчас записано в HKCU\\...\\Run для KodaPet (пусто, если записи нет)."""
    if sys.platform != "win32":
        return ""
    try:
        import winreg
    except ImportError:
        return ""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            value, _ = winreg.QueryValueEx(key, VALUE_NAME)
            return str(value)
    except OSError:
        return ""


def is_enabled() -> bool:
    return bool(current_value())


def set_enabled(enabled: bool) -> bool:
    if sys.platform != "win32":
        return False
    try:
        import winreg
    except ImportError:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, _command())
            else:
                try:
                    winreg.DeleteValue(key, VALUE_NAME)
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        log.exception("Не удалось изменить автозапуск")
        return False


def apply(enabled: bool) -> None:
    """Приводит автозапуск в соответствие с настройкой.

    Заодно обновляет путь, если папку проекта перенесли на другое место или
    поставили Python в другой каталог, иначе после переноса ничего не стартует.
    """
    if os.environ.get("KODA_PET_NO_AUTOSTART") == "1":
        return
    if not enabled:
        if is_enabled():
            set_enabled(False)
        return
    if current_value() != _command():
        set_enabled(True)
