"""Пользовательские настройки в JSON."""

from __future__ import annotations

import json
from typing import Any

from config import settings_path

DEFAULTS: dict[str, Any] = {
    # Пауза после стольких секунд без ввода мыши и клавиатуры.
    "idle_threshold": 120,
    # "active" — считаем окно в фокусе, "all" — все открытые окна.
    "track_mode": "active",
    "autostart": False,
    "indicator_visible": True,
    "indicator_pos": None,
    "paused": False,
    # Папка для сохранения логов и отчётов; пусто — сохранение выключено.
    "export_dir": "",
    # Автоматически обновлять файлы за сегодня при каждом изменении.
    "export_auto": False,
    # Формат файлов: "csv" — таблица для Excel, "xlsx" — книга Excel.
    "export_format": "csv",
    # Сохранять лог и отчёт при выходе из программы.
    "export_on_exit": True,
}


class Settings:
    def __init__(self) -> None:
        self.path = settings_path()
        self._data: dict[str, Any] = dict(DEFAULTS)
        self.load()

    def load(self) -> None:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if isinstance(raw, dict):
            for key in DEFAULTS:
                if key in raw:
                    self._data[key] = raw[key]

    def save(self) -> None:
        try:
            self.path.write_text(
                json.dumps(self._data, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass

    def get(self, key: str, default: Any = None) -> Any:
        return self._data.get(key, DEFAULTS.get(key, default))

    def set(self, key: str, value: Any) -> None:
        self._data[key] = value
        self.save()
