"""Глобальная конфигурация приложения ScreenRecorder."""

import os
import sys
from pathlib import Path

APP_NAME = "ScreenRecorder"
APP_VERSION = "1.0.0"
DEFAULT_FPS = 30
DEFAULT_VIDEO_BITRATE = "8M"
DEFAULT_AUDIO_BITRATE = "128k"
DEFAULT_AUDIO_RATE = 48000
DEFAULT_AUDIO_CHANNELS = 2
DEFAULT_VIDEO_CODEC = "libx264"
DEFAULT_AUDIO_CODEC = "aac"
DEFAULT_OUTPUT_FORMAT = "mp4"
RECORDINGS_SUBFOLDER = "recordings"
SCREENSHOTS_SUBFOLDER = "screenshots"

# Готовые пресеты качества: подпись + частота кадров + битрейт видео.
QUALITY_PRESETS = (
    {"name": "Базовое", "fps": 15, "bitrate": "4M"},
    {"name": "Стандартное", "fps": 30, "bitrate": "8M"},
    {"name": "Высокое", "fps": 30, "bitrate": "16M"},
    {"name": "Максимальное", "fps": 60, "bitrate": "50M"},
)


def preset_index(fps, bitrate: str) -> int:
    """Индекс пресета под текущие настройки; -1, если качество задано вручную."""
    try:
        fps = int(fps)
    except (TypeError, ValueError):
        return -1
    for i, p in enumerate(QUALITY_PRESETS):
        if p["fps"] == fps and str(p["bitrate"]) == str(bitrate):
            return i
    return -1


def preset_label(preset: dict) -> str:
    return f"{preset['name']} ({preset['fps']} fps, {preset['bitrate']})"


def resource_path(relative_path: str) -> str:
    """Получает абсолютный путь к ресурсу (работает и при разработке, и в .exe)."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return str(base / relative_path)


def get_default_save_dir() -> Path:
    """Возвращает папку по умолчанию для сохранений - Документы/ScreenRecorder."""
    try:
        import winreg
        path = winreg.QueryValueEx(
            winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                           r"Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders", 0,
                           winreg.KEY_READ),
            "Personal"
        )[0]
        return Path(path) / APP_NAME
    except Exception:
        return Path.home() / "Documents" / APP_NAME


def get_ffmpeg_exe() -> str:
    """Путь к ffmpeg.exe.

    Порядок поиска: рядом с программой (папка установки), внутри собранного
    приложения, затем из пакета imageio-ffmpeg (режим разработки).
    """
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).resolve().parent
        for candidate in (base / "ffmpeg.exe", base / "ffmpeg" / "ffmpeg.exe"):
            if candidate.exists():
                return str(candidate)
    bundled = Path(resource_path("ffmpeg.exe"))
    if bundled.exists():
        return str(bundled)
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()
