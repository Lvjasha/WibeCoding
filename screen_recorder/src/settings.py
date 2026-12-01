"""Сохранение настроек в %APPDATA%/ScreenRecorder/settings.json."""

import json
from pathlib import Path
from typing import Any, Dict, Optional

from config import APP_NAME, DEFAULT_FPS, DEFAULT_VIDEO_BITRATE, get_default_save_dir

SETTINGS_PATH = Path.home() / "AppData" / "Roaming" / APP_NAME / "settings.json"

DEFAULTS: Dict[str, Any] = {
    "output_dir": str(get_default_save_dir()),
    "fps": DEFAULT_FPS,
    "video_bitrate": DEFAULT_VIDEO_BITRATE,
    "audio_enabled": True,
    "record_system_sound": True,
    "record_microphone": False,
    "microphone_id": None,
    "microphone_name": None,
    "capture_cursor": True,
    "countdown_seconds": 3,
    "hotkey_start": "F9",
    "hotkey_stop": "F10",
    "hotkey_screenshot": "F11",
    "minimize_to_tray": True,
    "last_region": None,
    # Режим захвата: "full" | "region" | "window" + выбранные окно/область.
    "capture_mode": "full",
    "last_window_hwnd": 0,
    "last_window_title": None,
    # Спрашивать область, если она ещё не выбрана, при нажатии «Начать запись».
    "ask_region": True,
}


def load_settings() -> Dict[str, Any]:
    data = dict(DEFAULTS)
    try:
        raw = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            data.update(raw)
    except Exception:
        pass
    if not data.get("output_dir"):
        data["output_dir"] = str(get_default_save_dir())
    return data


def save_settings(data: Dict[str, Any]) -> Optional[str]:
    try:
        SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
        SETTINGS_PATH.write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return None
    except Exception as exc:
        return str(exc)
