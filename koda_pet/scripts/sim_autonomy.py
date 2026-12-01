"""Проверка самодеятельности: смена поведения по интервалу и рост потребностей.

Прогоняет PetController на подставном времени (шаг 5 с, чтобы dt не срезался
клипом в _tick) и проверяет четыре сценария: питомец сам берётся за то, что
восполняет самую просевшую потребность, а занятие длится ровно интервал.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["KODA_PET_HOME"] = str(ROOT / "data_test")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from koda_pet import engine as E  # noqa: E402
from koda_pet.schedule import ScheduleConfig  # noqa: E402
from koda_pet.app import KodaApp  # noqa: E402

FAILS: list[str] = []
STEP = 5.0  # секунд реального шага на один тик


def check(name: str, condition: bool, extra: str = "") -> None:
    if condition:
        print(f"  OK  {name}")
    else:
        FAILS.append(name)
        print(f"  FAIL {name} {extra}")


def run(koda: KodaApp, minutes: float) -> list[tuple[str, str | None]]:
    """Крутит _tick подставным временем, возвращает журнал занятий по минутам."""
    ctrl = koda.controller
    log: list[tuple[str, str | None]] = []
    total = int(minutes * 60 / STEP)
    for i in range(total):
        E.time.monotonic = lambda: 1000.0 + (i + 1) * STEP
        ctrl._tick()
        if i % int(60 / STEP) == 0:
            log.append((f"m{i * STEP / 60:.0f}", ctrl._activity))
    return log


def main() -> int:
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    clock = [1000.0]
    E.time.monotonic = lambda: clock[0]

    koda = KodaApp(app)
    cfg = koda.settings.schedule
    cfg.mode = "free"
    cfg.autonomy_min = 1
    koda.controller.apply_settings(koda.settings.copy())

    # 1. Смены поведения происходят каждые autonomy_min минут.
    # Считаем сами выборы занятия: одно и то же действие может выпасть дважды
    # подряд, и по журналу это выглядело бы как «поведение не поменялось».
    state = koda.state
    for key in ("hunger", "energy", "fun", "hygiene", "affection"):
        setattr(state, key, 78.0)
    state.asleep = False
    ctrl = koda.controller
    picks: list[str | None] = []
    original_pick = ctrl._pick_autonomy
    ctrl._pick_autonomy = lambda: (picks.append(original_pick()) or picks[-1])
    busy_ticks = 0
    total_ticks = 0
    clock[0] = 1000.0
    for i in range(int(400 * 60 / STEP)):
        clock[0] = 1000.0 + (i + 1) * STEP
        ctrl._tick()
        total_ticks += 1
        if ctrl._activity:
            busy_ticks += 1
    check("самодеятельность срабатывает каждый интервал", len(picks) >= 250,
          f"выборов {len(picks)} (спим ~90 мин)")
    check("питомец занят почти всё время", busy_ticks > total_ticks * 0.8,
          f"{busy_ticks}/{total_ticks}")
    used = {act for act in picks if act}
    check("занятия из пула самодеятельности", len(used) >= 5, str(sorted(used)))

    # 2. Низкий fun -> играть (playing/ball/dancing), fun растёт.
    def fresh(**values: float) -> None:
        fresh_state = koda.state
        for key in ("hunger", "energy", "fun", "hygiene", "affection"):
            setattr(fresh_state, key, values.get(key, 85.0))
        fresh_state.asleep = False
        koda.controller._activity = None
        koda.controller._activity_until = 0.0
        koda.controller._autonomy_at = 0.0

    fresh(fun=20.0)
    run(koda, 2)
    check("низкий fun -> игра", koda.controller._activity in ("playing", "ball", "dancing"),
          str(koda.controller._activity))
    before = koda.state.fun
    run(koda, 3)
    check("игра поднимает fun", koda.state.fun > before, f"{before:.1f} -> {koda.state.fun:.1f}")

    # 3. Низкий hunger -> есть.
    fresh(hunger=20.0)
    run(koda, 2)
    check("низкий hunger -> еда", koda.controller._activity == "eating",
          str(koda.controller._activity))
    before = koda.state.hunger
    run(koda, 3)
    check("еда поднимает hunger", koda.state.hunger > before,
          f"{before:.1f} -> {koda.state.hunger:.1f}")

    # 4. Низкая hygiene -> мыться (ветки раньше не было в принципе).
    fresh(hygiene=20.0)
    run(koda, 2)
    check("низкая hygiene -> мытьё", koda.controller._activity == "washing",
          str(koda.controller._activity))
    before = koda.state.hygiene
    run(koda, 3)
    check("мытьё поднимает hygiene", koda.state.hygiene > before,
          f"{before:.1f} -> {koda.state.hygiene:.1f}")

    # 5. Низкая energy -> сон, энергия растёт, питомец сам встаёт.
    fresh(energy=30.0)
    run(koda, 2)
    check("низкая energy -> сон", koda.controller._activity == "sleep" or koda.state.asleep,
          f"{koda.controller._activity} asleep={koda.state.asleep}")
    before = koda.state.energy
    run(koda, 60)
    check("сон поднимает энергию", koda.state.energy > before,
          f"{before:.1f} -> {koda.state.energy:.1f}")
    check("выспавшийся встаёт сам", not koda.state.asleep or koda.state.energy > 85,
          f"asleep={koda.state.asleep} energy={koda.state.energy:.1f}")

    # 6. Все потребности высокие -> всё равно чем-то занят (не стоит на месте).
    fresh()
    run(koda, 2)
    check("при высоких потребностях есть занятие", bool(koda.controller._activity),
          str(koda.controller._activity))

    # 7. Минимальный интервал — 1 минута, конфиг не поднимает до 2.
    raw = ScheduleConfig.from_dict({"mode": "free", "autonomy_min": 1})
    check("autonomy_min=1 проходит санитайзер", raw.autonomy_min == 1, str(raw.autonomy_min))
    check("autonomy_min=0 всё же округляется", ScheduleConfig.from_dict(
        {"mode": "free", "autonomy_min": 0}).autonomy_min == 1)

    print("FAILS:", len(FAILS), FAILS)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
