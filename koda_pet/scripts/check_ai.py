"""Проверка ИИ-слоя: кэш, prefetch, валидация и откат на шаблоны."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["KODA_PET_HOME"] = str(ROOT / "data_test_ai")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication  # noqa: E402

from koda_pet.agent import brain as B  # noqa: E402
from koda_pet.agent.persona import Snapshot, build_prompt, sanitize  # noqa: E402

FAILS: list[str] = []


def check(name: str, condition: bool, extra: str = "") -> None:
    if condition:
        print(f"  OK  {name}")
    else:
        FAILS.append(name)
        print(f"  FAIL {name} {extra}")


class FakeBackend:
    """Модель-пустышка: отвечает мгновенно и предсказуемо."""

    name = "fake"

    def __init__(self, text: str = "Я есть хочу, мяу!", available: bool = True) -> None:
        self.text = text
        self.available_flag = available
        self.calls = 0
        self.last_prompt = ""

    def available(self) -> bool:
        return self.available_flag

    def models(self) -> list[str]:
        return ["fake:1b"]

    def generate(self, prompt: str, max_tokens: int, temperature: float) -> str | None:
        self.calls += 1
        self.last_prompt = prompt
        return self.text


def snapshot() -> Snapshot:
    return Snapshot(
        name="Koda",
        species_title="Котёнок",
        tagline="Мурчит, когда всё хорошо.",
        stage_title="Малыш",
        stage_note="Огромная голова и пухлые щёки.",
        mood_title="голодный",
        needs={"Сытость": 18.0, "Энергия": 70.0},
        idle_min=14.0,
        hour=23,
        weekday="среда",
        activity="работает",
    )


def main() -> int:
    app = QCoreApplication(sys.argv)  # noqa: F841 — нужен цикл событий для сигналов

    # --- валидатор -----------------------------------------------------------
    check("снимает префикс модели", sanitize("Вот реплика: «Есть хочется, мяу!»") ==
          "Есть хочется, мяу!")
    check("отбрасывает цифры", sanitize("Я голоден на 20/100") is None)
    check("отбрасывает служебные слова", sanitize("Моё настроение упало") is None)
    check("чистит markdown", sanitize("**Есть хочу!**") == "Есть хочу!")
    check("отбрасывает слишком короткое", sanitize("a") is None)
    check("нормальную фразу оставляет", sanitize("Мне скучно") == "Мне скучно")

    # --- промпт --------------------------------------------------------------
    prompt = build_prompt(snapshot(), "hungry", "Есть хочется… мяу!")
    check("промпт содержит имя", "Koda" in prompt)
    check("промпт содержит время суток", "ночь" in prompt)
    check("промпт содержит простой", "14" in prompt)
    check("промпт не перечисляет сытые потребности", "Энергия" not in prompt)

    # --- кэш и откат ---------------------------------------------------------
    brain = B.Brain()
    check("выключенный мозг молчит", brain.pop("hungry") is None)
    brain.ask("hungry", snapshot(), "Есть хочется")
    check("выключенный мозг не тратит запросы", brain.stats()["в очереди"] == 0)

    fake = FakeBackend()
    brain._backend = fake
    brain._enabled = True
    brain.ask("hungry", snapshot(), "Есть хочется", force=True)
    for _ in range(60):
        app.processEvents()
        time.sleep(0.02)
        if brain.peek("hungry"):
            break
    check("фраза попала в кэш", brain.peek("hungry"))
    check("модель вызвана один раз", fake.calls == 1, str(fake.calls))
    text = brain.pop("hungry")
    check("фраза отдаётся из кэша", text == "Я есть хочу, мяу!", repr(text))
    check("кэш опустел после выдачи", not brain.peek("hungry"))

    # --- плохой ответ не кэшируется -----------------------------------------
    bad = FakeBackend(text="Я голоден на 20/100")
    brain._backend = bad
    brain.ask("sad", snapshot(), "Мне одиноко", force=True)
    for _ in range(60):
        app.processEvents()
        time.sleep(0.02)
        if bad.calls:
            break
    time.sleep(0.15)
    app.processEvents()
    check("невалидный ответ не попал в кэш", not brain.peek("sad"))

    # --- prefetch идёт по кругу ---------------------------------------------
    # Курсор нужен, чтобы просевшая потребность не заняла всю очередь:
    # проверяем, что за несколько вызовов берутся разные намерения.
    brain._backend = FakeBackend()
    brain._prefetch_cursor = 0
    items = [("a", "раз"), ("b", "два"), ("c", "три")]
    seen: set[str] = set()
    for _ in range(3):
        brain._pending.clear()
        brain._cache.clear()
        brain._last_request_at = 0.0
        brain.prefetch(items, snapshot())
        seen.update(brain._pending)
    check("prefetch обходит разные намерения", len(seen) >= 2, str(seen))
    brain._pending.clear()
    brain._cache.clear()
    brain._last_request_at = 0.0
    brain.prefetch([("a", "раз")], snapshot())
    check("prefetch берёт единственное намерение", "a" in brain._pending)
    brain._pending.clear()
    brain._last_request_at = time.monotonic()
    brain.prefetch(items, snapshot())
    check("пауза между запросами соблюдается", not brain._pending)
    brain._pending.clear()

    # --- недоступная модель не блокирует -----------------------------------
    down = FakeBackend(available=False)
    brain._backend = down
    started = time.monotonic()
    brain.ask("greeting", snapshot(), "Привет", force=True)
    elapsed = time.monotonic() - started
    check("запрос не блокирует вызывающий код", elapsed < 0.05, f"{elapsed:.3f}s")

    brain.shutdown()
    print()
    if FAILS:
        print("ПРОВАЛЕНО:", len(FAILS), FAILS)
        return 1
    print("ИИ-слой работает: кэш, валидация и откат на шаблоны")
    return 0


if __name__ == "__main__":
    sys.exit(main())
