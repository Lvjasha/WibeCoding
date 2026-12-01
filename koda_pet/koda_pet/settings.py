"""Настройки приложения в JSON."""

from __future__ import annotations

import copy
import json
import logging
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from .config import MAX_SCALE, MIN_SCALE, SETTINGS_PATH
from .schedule import ScheduleConfig, default_schedule
from .species import SPECIES

log = logging.getLogger(__name__)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _as_int(value, default: int, low: int, high: int) -> int:
    try:
        return int(_clamp(int(value), low, high))
    except (TypeError, ValueError):
        return default


def _as_float(value, default: float, low: float, high: float) -> float:
    try:
        return round(_clamp(float(value), low, high), 2)
    except (TypeError, ValueError):
        return default


@dataclass
class Settings:
    species: str = "cat"
    name: str = "Koda"
    scale: float = 1.0
    pos: list[int] | None = None

    always_on_top: bool = True
    sounds: bool = True
    volume: int = 70
    remind_volume: int = 90      # напоминания слышнее остальных звуков
    audio_device: str = ""       # пусто — системное устройство вывода по умолчанию
    bubbles: bool = True
    show_timer: bool = True

    autostart: bool = False
    idle_countdown: bool = True
    idle_after_min: int = 10
    idle_countdown_sec: int = 90

    # Локальный ИИ: выключен по умолчанию, без модели питомец живёт на шаблонах.
    ai_enabled: bool = False
    ai_backend: str = "ollama"
    ai_host: str = "http://localhost:11434"
    ai_model: str = "qwen2.5:1.5b"
    ai_free: bool = False        # свободная генерация вместо пересказа шаблона
    ai_max_chars: int = 70

    schedule: ScheduleConfig = field(default_factory=default_schedule)

    def sanitized(self) -> "Settings":
        data = asdict(self)
        if data.get("species") not in SPECIES:
            data["species"] = "cat"
        name = str(data.get("name") or "").strip()
        data["name"] = (name or "Koda")[:18]
        data["scale"] = _as_float(data.get("scale"), 1.0, MIN_SCALE, MAX_SCALE)
        data["volume"] = _as_int(data.get("volume"), 70, 0, 100)
        data["remind_volume"] = _as_int(data.get("remind_volume"), 90, 0, 100)
        data["audio_device"] = str(data.get("audio_device") or "")[:200]
        data["idle_after_min"] = _as_int(data.get("idle_after_min"), 10, 1, 240)
        data["idle_countdown_sec"] = _as_int(data.get("idle_countdown_sec"), 90, 10, 3600)
        pos = data.get("pos")
        if not (isinstance(pos, list) and len(pos) == 2 and all(isinstance(v, int) for v in pos)):
            data["pos"] = None
        data["ai_backend"] = data.get("ai_backend") if data.get("ai_backend") in ("ollama",) else "ollama"
        host = str(data.get("ai_host") or "").strip()
        data["ai_host"] = host[:120] or "http://localhost:11434"
        model = str(data.get("ai_model") or "").strip()
        data["ai_model"] = model[:60] or "qwen2.5:1.5b"
        data["ai_max_chars"] = _as_int(data.get("ai_max_chars"), 70, 24, 160)
        data["schedule"] = ScheduleConfig.from_dict(data.get("schedule")).sanitized()
        return Settings(**data)

    def to_json(self) -> dict:
        data = asdict(self)
        data["schedule"] = self.schedule.sanitized().to_dict()
        return data

    def copy(self) -> "Settings":
        clone = copy.deepcopy(self)
        return clone

    def save(self, path: Path | None = None) -> None:
        target = Path(path or SETTINGS_PATH)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(".tmp")
        try:
            tmp.write_text(
                json.dumps(self.sanitized().to_json(), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            tmp.replace(target)
        except OSError:
            log.exception("Не удалось сохранить настройки")

    @classmethod
    def load(cls, path: Path | None = None) -> "Settings":
        target = Path(path or SETTINGS_PATH)
        if not target.exists():
            return cls()
        try:
            raw = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            log.exception("Не удалось прочитать настройки")
            return cls()
        if not isinstance(raw, dict):
            return cls()
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in raw.items() if k in known}).sanitized()
