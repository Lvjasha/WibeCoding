"""Глобальная конфигурация TimeTracker."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "TimeTracker"
APP_TITLE = "Учёт времени"
APP_VERSION = "1.0.0"

# Как часто опрашиваем активное окно и список открытых окон.
POLL_INTERVAL_MS = 800
# Как часто обновляем «хвост» текущего интервала в базе (защита от падения).
TOUCH_INTERVAL_S = 2.0


def _portable_base() -> Path | None:
    """Портативный режим: папка «data» рядом с exe или файл-маркер portable.txt.

    Нужен, чтобы переносить программу вместе с историей: скопировали exe и
    папку data на флешку — на другом компьютере записи уже на месте.
    """
    if not getattr(sys, "frozen", False):
        return None
    base = Path(sys.executable).resolve().parent
    if (base / "portable.txt").exists() or (base / "data").is_dir():
        return base / "data"
    return None


def data_dir() -> Path:
    """Папка с базой и настройками: рядом с проектом в dev-режиме, в %APPDATA% для exe."""
    portable = _portable_base()
    if portable is not None:
        base = portable
    elif getattr(sys, "frozen", False):
        base = Path(os.environ.get("APPDATA", str(Path.home()))) / APP_NAME
    else:
        base = Path(__file__).resolve().parent.parent / "data"
    base.mkdir(parents=True, exist_ok=True)
    return base


def db_path() -> Path:
    return data_dir() / "timetracker.db"


def settings_path() -> Path:
    return data_dir() / "settings.json"


def resource_path(relative: str) -> str:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return str(base / relative)
