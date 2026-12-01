"""Личность питомца: снимок состояния, промпт и проверка ответа модели.

Характер берётся из species.py — tagline вида и note стадии уже написаны
человеческим языком, поэтому промпт не дублирует их, а подставляет.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# Слова, которых не должно быть в реплике: они выдают, что питомец «видит» служебные поля.
FORBIDDEN = (
    "настроение", "голод", "энергия", "сытость", "гигиена", "привязанность",
    "потребност", "уровень", "стадия", "промпт", "ассистент", "языковая модель",
)
# Модель любит добавлять пояснения от себя: «Вот реплика:», «Ответ:».
PREFIXES = (
    "вот реплика:", "реплика:", "ответ:", "фраза:", "питомец:", "koda:",
)


@dataclass(frozen=True)
class Snapshot:
    """Только чтение: то, что питомец знает о себе и о пользователе."""

    name: str
    species_title: str
    tagline: str
    stage_title: str
    stage_note: str
    mood_title: str
    needs: dict[str, float] = field(default_factory=dict)
    idle_min: float = 0.0
    hour: int = 12
    weekday: str = ""
    activity: str | None = None

    def lowest_need(self) -> tuple[str, float] | None:
        if not self.needs:
            return None
        key = min(self.needs, key=lambda k: self.needs[k])
        return key, self.needs[key]

    def time_of_day(self) -> str:
        if 5 <= self.hour < 11:
            return "утро"
        if 11 <= self.hour < 17:
            return "день"
        if 17 <= self.hour < 23:
            return "вечер"
        return "ночь"


def _needs_line(needs: dict[str, float]) -> str:
    """Только просевшие потребности: модель не должна перечислять всё подряд."""
    if not needs:
        return "всё в порядке"
    low = [(title, value) for title, value in needs.items() if value < 45]
    if not low:
        return "все потребности в норме"
    low.sort(key=lambda item: item[1])
    return ", ".join(f"{title.lower()} {round(value)}/100" for title, value in low[:2])


def build_prompt(snapshot: Snapshot, intent: str, hint: str, max_chars: int = 70,
                 free: bool = False) -> str:
    """Промпт на русском: одна короткая реплика в характере, без служебных слов."""
    activity = snapshot.activity or "ничем не занят"
    needs = _needs_line(snapshot.needs)
    context = [
        f"Ты — {snapshot.name}, {snapshot.species_title.lower()} и живёшь на рабочем столе.",
        f"Характер: {snapshot.tagline}",
        f"Возраст: {snapshot.stage_title.lower()} — {snapshot.stage_note}",
        f"Сейчас: {snapshot.mood_title or 'спокойно'}, {activity}.",
        f"Самочувствие: {needs}.",
        f"Время: {snapshot.time_of_day()}, {snapshot.weekday}, {snapshot.hour:02d}:00.",
    ]
    if snapshot.idle_min >= 3:
        context.append(f"Пользователь не трогал мышь {round(snapshot.idle_min)} мин.")
    else:
        context.append("Пользователь рядом, работает за компьютером.")

    if free:
        task = (f"Скажи одну короткую фразу по поводу: {intent}. "
                f"Опирайся на время, самочувствие и то, чем занят пользователь.")
    else:
        task = (f"Перескажи своими словами эту мысль: «{hint}». "
                f"Смысл сохрани, формулировку и интонацию — свои.")

    return "\n".join([
        *context,
        task,
        f"Не больше {max_chars} символов. Одна фраза, без кавычек, без пояснений, "
        f"без цифр и названий внутренних состояний. Пиши только реплику.",
    ])


def sanitize(text: str, max_chars: int = 70) -> str | None:
    """Приводит ответ модели к виду, пригодному для облачка.

    None означает «ответ не годится» — вызывающий код возьмёт шаблон.
    """
    if not text:
        return None
    cleaned = " ".join(str(text).replace("\r", " ").replace("\n", " ").split())
    if not cleaned:
        return None
    cleaned = cleaned.strip().strip('«»"\'“”„ ')
    low = cleaned.lower()
    for prefix in PREFIXES:
        if low.startswith(prefix):
            cleaned = cleaned[len(prefix):].strip().strip('«»"\'“”„ ')
            low = cleaned.lower()
            break
    if not cleaned:
        return None
    # Эмодзи-мусор и markdown-разметку в облачке не показываем.
    cleaned = re.sub(r"[*_`#]+", "", cleaned).strip()
    if not cleaned:
        return None
    if any(word in cleaned.lower() for word in FORBIDDEN):
        return None
    # Цифры выдают перечисление потребностей и выглядят неестественно в реплике.
    if re.search(r"\d", cleaned):
        return None
    if len(cleaned) > max_chars + 20:
        return None
    # Многоточие «...» заменяем на один знак «…», чтобы не считать за 3 точки
    cleaned = re.sub(r"\.\.+", "…", cleaned)
    if cleaned.count(".") > 2 or cleaned.count("!") > 2 or cleaned.count("?") > 2:
        return None
    if len(cleaned) < 3:
        return None
    return cleaned
