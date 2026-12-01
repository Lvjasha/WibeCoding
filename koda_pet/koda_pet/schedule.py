"""Расписание жизни питомца и пользовательские напоминания.

Два режима жизни:
* ``free``      — питомец сам решает, чем заняться, исходя из потребностей;
* ``schedule``  — питомец следует интервалам, которые задал пользователь.
"""

from __future__ import annotations

import logging
import time
import uuid
from dataclasses import asdict, dataclass, field, fields

log = logging.getLogger(__name__)

# Действия, которые можно поставить в расписание. Ключ — это и есть настроение рендера.
ACTIONS: dict[str, tuple[str, str]] = {
    "sleep": ("Спит", "😴"),
    "eating": ("Ест", "🍖"),
    "playing": ("Играет", "🎾"),
    "ball": ("Играет с мячом", "⚽"),
    "dancing": ("Танцует", "🎵"),
    "working": ("Работает", "💼"),
    "walking": ("Гуляет", "🚶"),
    "jumping": ("Прыгает", "🤸"),
    "sick": ("Болет", "🤒"),
    "punished": ("Наказан (угол)", "🚫"),
    "content": ("Отдыхает", "🙂"),
    "flowers": ("Собирает цветы", "💐"),
    "give_flowers": ("Дарит цветы", "🌸"),
    "balloon": ("С воздушным шариком", "🎈"),
    "flirt": ("Флиртует", "😘"),
    "washing": ("Моется", "🫧"),
    "rain": ("Гуляет под дождём", "🌧"),
    "idea": ("Идея!", "💡"),
}

ACTION_KEYS: tuple[str, ...] = tuple(ACTIONS)


def new_id() -> str:
    return uuid.uuid4().hex[:8]


def parse_hhmm(value: str, default: int = 0) -> int:
    """'07:30' -> 450 минут от полуночи. Неразобранное значение -> default."""
    text = str(value or "").strip()
    if not text:
        return default
    parts = text.replace(".", ":").split(":")
    try:
        hours = int(parts[0])
        minutes = int(parts[1]) if len(parts) > 1 else 0
    except ValueError:
        return default
    hours = max(0, min(23, hours))
    minutes = max(0, min(59, minutes))
    return hours * 60 + minutes


def format_hhmm(minutes: int) -> str:
    minutes = max(0, min(24 * 60 - 1, int(minutes)))
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def now_minutes(now: float | None = None) -> int:
    local = time.localtime(now if now is not None else time.time())
    return local.tm_hour * 60 + local.tm_min


def today_key(now: float | None = None) -> str:
    local = time.localtime(now if now is not None else time.time())
    return f"{local.tm_year:04d}-{local.tm_mon:02d}-{local.tm_mday:02d}"


@dataclass
class ScheduleEntry:
    """Интервал «с 07:00 до 08:00 питомец спит»."""

    action: str = "content"
    start: int = 0
    end: int = 60
    enabled: bool = True
    id: str = field(default_factory=new_id)

    @property
    def title(self) -> str:
        label, emoji = ACTIONS.get(self.action, ("Действие", "•"))
        return f"{emoji} {label} {format_hhmm(self.start)}–{format_hhmm(self.end)}"

    def covers(self, minute: int) -> bool:
        """Учитывает интервал, переходящий через полночь (22:00–07:00)."""
        if not self.enabled:
            return False
        minute = max(0, min(24 * 60 - 1, int(minute)))
        if self.start <= self.end:
            return self.start <= minute < self.end
        return minute >= self.start or minute < self.end

    def sanitized(self) -> "ScheduleEntry":
        action = self.action if self.action in ACTION_KEYS else "content"
        return ScheduleEntry(
            action=action,
            start=max(0, min(24 * 60 - 1, int(self.start))),
            end=max(0, min(24 * 60 - 1, int(self.end))),
            enabled=bool(self.enabled),
            id=str(self.id) or new_id(),
        )


@dataclass
class Reminder:
    """Напоминание: в HH:MM питомец показывает облачко с текстом.

    Внутри дня напоминание может повторяться: ``snooze_min`` — шаг в минутах,
    ``max_times`` — сколько раз всего сработать за день.
    """

    text: str = "Пора сделать перерыв!"
    at: int = 9 * 60
    repeat: bool = True          # каждый день или один раз
    snooze_min: int = 0          # шаг повтора внутри дня (0 — без повторов)
    max_times: int = 1           # сколько раз сработать за день
    enabled: bool = True
    last_fired: str = ""         # "2026-11-17" или "once"
    fired_times: int = 0         # сколько раз сработало в дне fired_day
    fired_day: str = ""          # день, к которому относится счётчик
    id: str = field(default_factory=new_id)

    @property
    def title(self) -> str:
        base = f"🔔 {format_hhmm(self.at)} — {self.text}"
        times = self.daily_limit()
        if times > 1:
            base += f" · каждые {self.snooze_min} мин, {times} раз"
        return base

    def daily_limit(self) -> int:
        """Сколько срабатываний даёт настройка повтора за один день."""
        if self.snooze_min <= 0:
            return 1
        return max(1, min(24, int(self.max_times)))

    def times_done(self, day: str) -> int:
        return self.fired_times if self.fired_day == day else 0

    def next_at(self, day: str) -> int | None:
        """Минута следующего срабатывания сегодня (или None, если всё уже отработано)."""
        if not self.enabled:
            return None
        if self.daily_limit() <= self.times_done(day):
            return None
        minute = self.at + self.times_done(day) * max(0, self.snooze_min)
        if minute >= 24 * 60:
            return None
        return minute

    def sanitized(self) -> "Reminder":
        text = str(self.text or "").strip()[:80] or "Напоминание"
        try:
            snooze = max(0, min(360, int(self.snooze_min)))
        except (TypeError, ValueError):
            snooze = 0
        try:
            times = max(1, min(24, int(self.max_times)))
        except (TypeError, ValueError):
            times = 1
        try:
            fired = max(0, min(24, int(self.fired_times)))
        except (TypeError, ValueError):
            fired = 0
        return Reminder(
            text=text,
            at=max(0, min(24 * 60 - 1, int(self.at))),
            repeat=bool(self.repeat),
            snooze_min=snooze,
            max_times=times,
            enabled=bool(self.enabled),
            last_fired=str(self.last_fired or ""),
            fired_times=fired,
            fired_day=str(self.fired_day or ""),
            id=str(self.id) or new_id(),
        )

    def due(self, minute: int, day: str) -> bool:
        """Настало ли время: попали в окно очередного срабатывания."""
        if not self.enabled:
            return False
        if not self.repeat and self.last_fired == "once":
            return False
        target = self.next_at(day)
        if target is None:
            return False
        return target <= max(0, min(24 * 60 - 1, int(minute))) < target + 2

    def mark_fired(self, day: str) -> "Reminder":
        """Отметить срабатывание: передвинуть счётчик и, если нужно, закрыть напоминание."""
        done = self.times_done(day) + 1
        exhausted = done >= self.daily_limit()
        if not self.repeat and exhausted:
            last_fired = "once"
        elif self.repeat:
            last_fired = day
        else:
            last_fired = self.last_fired
        return Reminder(
            text=self.text,
            at=self.at,
            repeat=self.repeat,
            snooze_min=self.snooze_min,
            max_times=self.max_times,
            enabled=self.enabled,
            last_fired=last_fired,
            fired_times=done,
            fired_day=day,
            id=self.id,
        )


@dataclass
class ScheduleConfig:
    """Всё, что связано с режимом жизни: режим, интервалы, напоминания."""

    mode: str = "free"                    # free | schedule
    entries: list[ScheduleEntry] = field(default_factory=list)
    reminders: list[Reminder] = field(default_factory=list)
    autonomy_min: int = 12                # как часто питомец сам себя занимает в free-режиме

    # --- режим ---------------------------------------------------------------
    @property
    def by_schedule(self) -> bool:
        return self.mode == "schedule"

    def action_at(self, minute: int) -> str | None:
        """Какое действие должно идти в эту минуту (первое совпадение сверху)."""
        for entry in self.entries:
            if entry.covers(minute):
                return entry.action
        return None

    def spans_at(self, minute: int) -> ScheduleEntry | None:
        for entry in self.entries:
            if entry.covers(minute):
                return entry
        return None

    def due_reminders(self, minute: int, day: str) -> list[Reminder]:
        return [item for item in self.reminders if item.due(minute, day)]

    def mark_reminders_fired(self, ids: list[str], day: str) -> bool:
        """Отмечает срабатывание напоминаний по id. True — если что-то изменилось."""
        wanted = set(ids)
        if not wanted:
            return False
        changed = False
        for item in self.reminders:
            if item.id in wanted:
                done = item.times_done(day) + 1
                exhausted = done >= item.daily_limit()
                if not item.repeat and exhausted:
                    last_fired = "once"
                elif item.repeat:
                    last_fired = day
                else:
                    last_fired = item.last_fired
                item.last_fired = last_fired
                item.fired_times = done
                item.fired_day = day
                changed = True
        return changed

    def next_reminder(self, minute: int, day: str) -> tuple[Reminder, int] | None:
        """Ближайшее будущее срабатывание сегодня: (напоминание, минута)."""
        best: tuple[Reminder, int] | None = None
        for item in self.reminders:
            target = item.next_at(day)
            if target is None or target < minute:
                continue
            if best is None or target < best[1]:
                best = (item, target)
        return best

    # --- служебное -----------------------------------------------------------
    def copy(self) -> "ScheduleConfig":
        return ScheduleConfig(
            mode=self.mode,
            entries=[ScheduleEntry(**asdict(e)) for e in self.entries],
            reminders=[Reminder(**asdict(r)) for r in self.reminders],
            autonomy_min=self.autonomy_min,
        )

    def to_dict(self) -> dict:
        return {
            "mode": self.mode,
            "autonomy_min": self.autonomy_min,
            "entries": [asdict(e) for e in self.entries],
            "reminders": [asdict(r) for r in self.reminders],
        }

    @classmethod
    def from_dict(cls, raw) -> "ScheduleConfig":
        if not isinstance(raw, dict):
            return default_schedule()
        entry_fields = {f.name for f in fields(ScheduleEntry)}
        reminder_fields = {f.name for f in fields(Reminder)}
        entries = []
        for item in raw.get("entries") or []:
            if isinstance(item, dict):
                entries.append(ScheduleEntry(
                    **{k: v for k, v in item.items() if k in entry_fields}).sanitized())
        reminders = []
        for item in raw.get("reminders") or []:
            if isinstance(item, dict):
                reminders.append(Reminder(
                    **{k: v for k, v in item.items() if k in reminder_fields}).sanitized())
        mode = raw.get("mode") if raw.get("mode") in ("free", "schedule") else "free"
        try:
            autonomy = max(1, min(120, int(raw.get("autonomy_min", 12))))
        except (TypeError, ValueError):
            autonomy = 12
        return cls(mode=mode, entries=entries, reminders=reminders, autonomy_min=autonomy)

    def sanitized(self) -> "ScheduleConfig":
        entries = [e.sanitized() for e in self.entries]
        # Пересечение интервалов недопустимо: позже идущая запись просто не сработает,
        # но при сохранении оставим порядок пользователя, убрав полные дубли.
        seen: set[tuple[str, int, int]] = set()
        unique: list[ScheduleEntry] = []
        for entry in entries:
            key = (entry.action, entry.start, entry.end)
            if key in seen:
                continue
            seen.add(key)
            unique.append(entry)
        mode = self.mode if self.mode in ("free", "schedule") else "free"
        try:
            autonomy = max(1, min(120, int(self.autonomy_min)))
        except (TypeError, ValueError):
            autonomy = 12
        return ScheduleConfig(
            mode=mode,
            entries=unique,
            reminders=[r.sanitized() for r in self.reminders],
            autonomy_min=autonomy,
        )


def default_schedule() -> ScheduleConfig:
    """Разумный день по умолчанию, чтобы вкладка не была пустой."""
    return ScheduleConfig(
        mode="free",
        entries=[
            ScheduleEntry(action="sleep", start=23 * 60, end=7 * 60),
            ScheduleEntry(action="eating", start=8 * 60, end=8 * 60 + 30),
            ScheduleEntry(action="working", start=10 * 60, end=13 * 60),
            ScheduleEntry(action="eating", start=13 * 60, end=13 * 60 + 30),
            ScheduleEntry(action="walking", start=16 * 60, end=17 * 60),
            ScheduleEntry(action="playing", start=19 * 60, end=20 * 60),
        ],
    )
