"""Пути, размеры сцены и общие константы."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "KodaPet"
APP_TITLE = "Koda — питомец на экране"
VERSION = "1.0.0"

# Логическая сцена: в ней рисуются пузырь и питомец, окно масштабируется целиком.
SCENE_W = 300
SCENE_H = 352

MIN_SCALE = 0.6
MAX_SCALE = 1.8
SCALE_STEP = 0.1

TICK_MS = 1000
FRAME_MS = 40


def _data_dir() -> Path:
    override = os.environ.get("KODA_PET_HOME")
    if override:
        path = Path(override)
    elif getattr(sys, "frozen", False):
        root = Path(sys.executable).resolve().parent
        path = root / "data" if (root / "portable.txt").exists() else Path(
            os.environ.get("APPDATA") or root
        ) / APP_NAME
    else:
        path = Path(__file__).resolve().parent.parent / "data"
    path.mkdir(parents=True, exist_ok=True)
    return path


DATA_DIR = _data_dir()
SETTINGS_PATH = DATA_DIR / "settings.json"
STATE_PATH = DATA_DIR / "state.json"
SOUND_DIR = DATA_DIR / "sounds"
LOG_PATH = DATA_DIR / "koda.log"


def app_icon_path() -> Path:
    return DATA_DIR / "icon.png"
