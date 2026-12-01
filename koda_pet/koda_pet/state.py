"""Состояние питомца: потребности, настроение, опыт и рост."""

from __future__ import annotations

import json
import logging
import math
import time
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from .config import STATE_PATH
from .species import STAGES, stage_for_level

log = logging.getLogger(__name__)

MAX_NEED = 100.0

# Скорость изменения потребностей за минуту.
DECAY = {
    "hunger": 0.55,
    "energy": 0.32,
    "fun": 0.46,
    "hygiene": 0.18,
    "affection": 0.36,
}
SLEEP_RECOVERY = 2.4
MAX_OFFLINE_MIN = 720.0


def clamp(value: float, low: float = 0.0, high: float = MAX_NEED) -> float:
    return max(low, min(high, value))


def xp_for_level(level: int) -> int:
    """Сколько суммарного опыта нужно, чтобы достичь уровня."""
    if level <= 1:
        return 0
    return int(round(30 * (level - 1) ** 1.45))


def level_from_xp(xp: int) -> int:
    level = 1
    while level < 99 and xp >= xp_for_level(level + 1):
        level += 1
    return level


@dataclass
class PetState:
    species: str = "cat"
    name: str = "Koda"
    hunger: float = 72.0
    energy: float = 78.0
    fun: float = 70.0
    hygiene: float = 82.0
    affection: float = 74.0
    xp: int = 0
    xp_partial: float = 0.0
    asleep: bool = False
    created_at: float = field(default_factory=time.time)
    last_saved: float = field(default_factory=time.time)
    total_fed: int = 0
    total_played: int = 0
    total_petted: int = 0
    care_streak: int = 0
    muted_until: float = 0.0

    # --- производные значения -------------------------------------------------
    @property
    def level(self) -> int:
        return level_from_xp(self.xp)

    @property
    def stage(self):
        return stage_for_level(self.level)

    @property
    def next_level_xp(self) -> int:
        return xp_for_level(self.level + 1)

    @property
    def prev_level_xp(self) -> int:
        return xp_for_level(self.level)

    @property
    def level_progress(self) -> float:
        span = max(1, self.next_level_xp - self.prev_level_xp)
        return clamp((self.xp - self.prev_level_xp) / span, 0.0, 1.0)

    @property
    def average(self) -> float:
        return (self.hunger + self.energy + self.fun + self.hygiene + self.affection) / 5

    def mood(self) -> str:
        """Базовое настроение по потребностям (без временных действий)."""
        if self.asleep:
            return "sleeping"
        if self.hunger < 24:
            return "hungry"
        if self.energy < 20:
            return "sleepy"
        if self.hygiene < 24:
            return "dirty"
        if self.fun < 24:
            return "bored"
        if self.affection < 24:
            return "sad"
        if self.average >= 82 and self.energy > 55:
            return "excited"
        if self.average >= 62:
            return "happy"
        return "content"

    def need_warning(self) -> str | None:
        """Самая срочная просьба для пузыря."""
        if self.asleep:
            return None
        checks = (
            (self.hunger, 34, "hungry"),
            (self.energy, 26, "sleepy"),
            (self.hygiene, 30, "dirty"),
            (self.fun, 30, "bored"),
            (self.affection, 30, "sad"),
        )
        worst = min(checks, key=lambda item: item[0])
        return worst[2] if worst[0] < worst[1] else None

    # --- действия -------------------------------------------------------------
    def feed(self) -> str:
        self.hunger = clamp(self.hunger + 34)
        self.hygiene = clamp(self.hygiene - 3)
        self.affection = clamp(self.affection + 4)
        self.total_fed += 1
        self.add_xp(9)
        return "eating"

    def play(self) -> str:
        self.fun = clamp(self.fun + 32)
        self.energy = clamp(self.energy - 9)
        self.hunger = clamp(self.hunger - 6)
        self.affection = clamp(self.affection + 6)
        self.total_played += 1
        self.add_xp(11)
        return "playing"

    def pet(self) -> str:
        self.affection = clamp(self.affection + 15)
        self.fun = clamp(self.fun + 4)
        self.total_petted += 1
        self.add_xp(5)
        return "petting"

    def wash(self) -> str:
        self.hygiene = clamp(self.hygiene + 46)
        self.affection = clamp(self.affection + 5)
        self.add_xp(6)
        return "washing"

    def sleep(self) -> bool:
        if self.asleep:
            return False
        self.asleep = True
        return True

    def wake(self) -> bool:
        if not self.asleep:
            return False
        self.asleep = False
        return True

    def activity(self, kind: str, minutes: float = 1.0) -> bool:
        """Порция эффекта занятия (расписание/автономия) за заданное число минут.

        Возвращает True, если попутно сменилась стадия роста.
        """
        m = max(0.0, minutes)
        if kind == "sleep":
            self.asleep = True
            self.energy = clamp(self.energy + SLEEP_RECOVERY * m)
            return False
        self.asleep = False
        if kind == "eating":
            self.hunger = clamp(self.hunger + 6.0 * m)
            self.hygiene = clamp(self.hygiene - 0.8 * m)
            self.affection = clamp(self.affection + 0.6 * m)
            return self._xp(1.2 * m)
        if kind in ("playing", "ball"):
            self.fun = clamp(self.fun + 5.0 * m)
            self.energy = clamp(self.energy - 1.6 * m)
            self.hunger = clamp(self.hunger - 1.0 * m)
            self.affection = clamp(self.affection + 1.0 * m)
            return self._xp(1.5 * m)
        if kind == "dancing":
            self.fun = clamp(self.fun + 4.0 * m)
            self.energy = clamp(self.energy - 1.8 * m)
            self.affection = clamp(self.affection + 0.8 * m)
            return self._xp(1.3 * m)
        if kind == "jumping":
            self.fun = clamp(self.fun + 3.0 * m)
            self.energy = clamp(self.energy - 2.0 * m)
            self.hygiene = clamp(self.hygiene - 1.0 * m)
            return self._xp(1.2 * m)
        if kind == "walking":
            self.fun = clamp(self.fun + 2.4 * m)
            self.energy = clamp(self.energy - 1.1 * m)
            self.hygiene = clamp(self.hygiene - 1.4 * m)
            self.hunger = clamp(self.hunger - 1.0 * m)
            return self._xp(1.0 * m)
        if kind == "washing":
            self.hygiene = clamp(self.hygiene + 5.0 * m)
            self.affection = clamp(self.affection + 0.5 * m)
            return self._xp(1.0 * m)
        if kind == "flowers":
            self.fun = clamp(self.fun + 1.5 * m)
            self.affection = clamp(self.affection + 1.0 * m)
            return self._xp(0.5 * m)
        if kind == "give_flowers":
            self.affection = clamp(self.affection + 3.0 * m)
            self.fun = clamp(self.fun + 1.0 * m)
            return self._xp(0.8 * m)
        if kind == "balloon":
            self.fun = clamp(self.fun + 2.0 * m)
            return self._xp(0.5 * m)
        if kind == "flirt":
            self.affection = clamp(self.affection + 2.0 * m)
            self.fun = clamp(self.fun + 1.0 * m)
            return self._xp(0.5 * m)
        if kind == "rain":
            self.fun = clamp(self.fun + 1.0 * m)
            self.energy = clamp(self.energy + 0.5 * m)
            return self._xp(0.3 * m)
        if kind == "idea":
            self.fun = clamp(self.fun + 1.5 * m)
            return self._xp(0.6 * m)
        if kind == "working":
            self.energy = clamp(self.energy - 1.2 * m)
            self.fun = clamp(self.fun - 0.9 * m)
            return self._xp(2.0 * m)
        if kind == "punished":
            self.affection = clamp(self.affection - 2.0 * m)
            self.fun = clamp(self.fun - 1.5 * m)
            return False
        if kind == "sick":
            self.energy = clamp(self.energy - 1.6 * m)
            self.hunger = clamp(self.hunger - 1.2 * m)
            self.fun = clamp(self.fun - 1.2 * m)
            return False
        return False

    def _xp(self, amount: float) -> bool:
        """Дробное начисление опыта: целая часть уходит в xp, остаток копится."""
        self.xp_partial += max(0.0, float(amount))
        whole = int(self.xp_partial)
        if whole <= 0:
            return False
        self.xp_partial -= whole
        return self.add_xp(whole)

    def add_xp(self, amount: int) -> bool:
        """Начисляет опыт; True, если питомец перешёл на новую стадию."""
        before = self.stage.key
        self.xp = max(0, self.xp + int(amount))
        return self.stage.key != before

    def tick(self, minutes: float, idle: bool = False, xp: bool = True) -> bool:
        """Обновляет потребности. True, если стадия сменилась.

        ``xp=False`` — опыт не начислять (его даёт занятие из расписания).
        """
        minutes = max(0.0, min(minutes, MAX_OFFLINE_MIN))
        if minutes <= 0:
            return False
        if self.asleep:
            self.energy = clamp(self.energy + SLEEP_RECOVERY * minutes)
            self.hunger = clamp(self.hunger - DECAY["hunger"] * 0.55 * minutes)
            self.hygiene = clamp(self.hygiene - DECAY["hygiene"] * 0.5 * minutes)
            if self.energy >= 99 and minutes >= 1:
                self.asleep = False
            return False
        for key, rate in DECAY.items():
            setattr(self, key, clamp(getattr(self, key) - rate * minutes))
        if idle:
            self.fun = clamp(self.fun - 0.25 * minutes)
            self.affection = clamp(self.affection - 0.2 * minutes)
        if not xp:
            return False
        grew = False
        if self.average >= 55 and not idle:
            grew = self.add_xp(max(1, int(round(minutes * 1.0))))
        elif self.average >= 55:
            grew = self.add_xp(max(1, int(round(minutes * 0.4))))
        return grew

    def apply_offline(self, seconds: float) -> bool:
        """Догоняет пропущенное время после выключения."""
        if seconds < 60:
            return False
        minutes = min(seconds / 60.0, MAX_OFFLINE_MIN)
        if self.asleep:
            self.energy = clamp(self.energy + SLEEP_RECOVERY * minutes * 0.5)
            self.hunger = clamp(self.hunger - DECAY["hunger"] * 0.5 * minutes)
            self.hygiene = clamp(self.hygiene - DECAY["hygiene"] * 0.4 * minutes)
            self.asleep = self.energy < 99
            return False
        for key, rate in DECAY.items():
            setattr(self, key, clamp(getattr(self, key) - rate * minutes * 0.55))
        return False

    def stats(self) -> dict:
        return {
            "Уровень": self.level,
            "Стадия": self.stage.title,
            "Опыт": f"{self.xp} / {self.next_level_xp}",
            "Сытость": round(self.hunger),
            "Энергия": round(self.energy),
            "Настроение": round(self.fun),
            "Чистота": round(self.hygiene),
            "Ласка": round(self.affection),
            "Кормлений": self.total_fed,
            "Игр": self.total_played,
            "Поглаживаний": self.total_petted,
        }

    # --- сохранение -----------------------------------------------------------
    def save(self, path: Path | None = None) -> None:
        target = Path(path or STATE_PATH)
        target.parent.mkdir(parents=True, exist_ok=True)
        self.last_saved = time.time()
        data = asdict(self)
        tmp = target.with_suffix(".tmp")
        try:
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(target)
        except OSError:
            log.exception("Не удалось сохранить состояние")

    @classmethod
    def load(cls, path: Path | None = None) -> "PetState":
        target = Path(path or STATE_PATH)
        if not target.exists():
            return cls()
        try:
            raw = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            log.exception("Не удалось прочитать состояние")
            return cls()
        if not isinstance(raw, dict):
            return cls()
        known = {f.name for f in fields(cls)}
        state = cls(**{k: v for k, v in raw.items() if k in known})
        state.hunger = clamp(float(state.hunger))
        state.energy = clamp(float(state.energy))
        state.fun = clamp(float(state.fun))
        state.hygiene = clamp(float(state.hygiene))
        state.affection = clamp(float(state.affection))
        state.xp = max(0, int(state.xp))
        state.xp_partial = max(0.0, min(0.99, float(state.xp_partial or 0.0)))
        elapsed = max(0.0, time.time() - float(state.last_saved))
        state.apply_offline(elapsed)
        return state


def stage_bounds() -> list[tuple[str, int, int]]:
    """(ключ, нижний уровень, верхний уровень) для прогресс-бара стадий."""
    result = []
    for index, stage in enumerate(STAGES):
        low = stage.min_level
        high = STAGES[index + 1].min_level - 1 if index + 1 < len(STAGES) else 99
        result.append((stage.key, low, high))
    return result


def format_duration(seconds: float) -> str:
    seconds = int(max(0, math.ceil(seconds)))
    minutes, sec = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{sec:02d}"
    return f"{minutes:02d}:{sec:02d}"
