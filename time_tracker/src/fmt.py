"""Форматирование времени и длительностей для интерфейса."""

from __future__ import annotations

from datetime import date, datetime, timedelta


def fmt_hms(ts: float) -> str:
    """Время суток с точностью до секунды."""
    return datetime.fromtimestamp(ts).strftime("%H:%M:%S")


def fmt_clock(seconds: float) -> str:
    """Таймер: 00:12:34."""
    total = max(0, int(seconds))
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def fmt_duration(seconds: float) -> str:
    """Длительность: «1 ч 02 мин», «12 мин 05 с», «42 с»."""
    total = int(round(seconds))
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours} ч {minutes:02d} мин"
    if minutes:
        return f"{minutes} мин {secs:02d} с"
    return f"{secs} с"


def fmt_total(seconds: float) -> str:
    """Итоговое время для карточек: «2 ч 15 мин», «18 мин»."""
    total = int(round(seconds))
    hours, rest = divmod(total, 3600)
    minutes = rest // 60
    if hours:
        return f"{hours} ч {minutes:02d} мин"
    if minutes:
        return f"{minutes} мин"
    return f"{total} с"


_MONTHS = ("января", "февраля", "марта", "апреля", "мая", "июня",
           "июля", "августа", "сентября", "октября", "ноября", "декабря")
_WEEKDAYS = ("понедельник", "вторник", "среда", "четверг",
             "пятница", "суббота", "воскресенье")


def fmt_date(day: date) -> str:
    """«11 ноября»."""
    return f"{day.day} {_MONTHS[day.month - 1]}"


def fmt_weekday(day: date) -> str:
    return _WEEKDAYS[day.weekday()]


def fmt_date_full(day: date) -> str:
    """«среда, 11 ноября»."""
    return f"{fmt_weekday(day)}, {fmt_date(day)}"


def day_bounds(day: date) -> tuple[float, float]:
    start = datetime.combine(day, datetime.min.time())
    return start.timestamp(), (start + timedelta(days=1)).timestamp()


def shift_day(day: date, delta: int) -> date:
    return day + timedelta(days=delta)


def plural(count: int, one: str, few: str, many: str) -> str:
    """Русское склонение: 1 интервал, 2 интервала, 5 интервалов."""
    count = abs(int(count))
    if count % 10 == 1 and count % 100 != 11:
        return f"{count} {one}"
    if 2 <= count % 10 <= 4 and not 12 <= count % 100 <= 14:
        return f"{count} {few}"
    return f"{count} {many}"
