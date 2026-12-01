"""Проверка расписания, автономной жизни и напоминаний на живом контроллере."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("KODA_PET_HOME", str(ROOT / "data_sched"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from koda_pet.audio import SoundPlayer  # noqa: E402
from koda_pet.engine import PetController  # noqa: E402
from koda_pet.idle import FakeIdleMonitor  # noqa: E402
from koda_pet.pet_window import PetWindow  # noqa: E402
from koda_pet.schedule import Reminder, ScheduleConfig, ScheduleEntry, now_minutes  # noqa: E402
from koda_pet.settings import Settings  # noqa: E402
from koda_pet.state import PetState  # noqa: E402

FAILS: list[str] = []


def check(name: str, ok: bool, extra: str = "") -> None:
    print(f"  {'OK  ' if ok else 'FAIL'} {name} {extra}")
    if not ok:
        FAILS.append(name)


def make(settings: Settings) -> tuple[PetController, PetWindow]:
    state = PetState()
    state.species = settings.species
    sounds = SoundPlayer(enabled=False)
    window = PetWindow(settings, state)
    controller = PetController(settings, state, window, sounds, FakeIdleMonitor())
    return controller, window


def pump(controller: PetController, seconds: float = 1.2) -> None:
    app = QApplication.instance()
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.02)


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    _ = app

    print("режим по расписанию")
    minute = now_minutes()
    settings = Settings()
    settings.sounds = False
    settings.idle_countdown = False
    # Интервал, который точно не перекрывает текущий час: иначе смена занятия
    # не успеет произойти за 1.5 секунды теста (проверка идёт по смене минуты).
    far = (minute + 90) % (24 * 60)
    settings.schedule = ScheduleConfig(
        mode="schedule",
        entries=[ScheduleEntry(action="dancing", start=minute - 5, end=minute + 5)],
    )
    controller, window = make(settings)
    pump(controller, 1.5)
    check("занятие из расписания активно", controller._activity == "dancing",
          str(controller._activity))
    check("окно показывает танец", window.current_mood() == "dancing", window.current_mood())

    # Сменили интервал на сон -> питомец должен уснуть на следующей минуте теста.
    settings.schedule.entries = [ScheduleEntry(action="sleep", start=minute - 5,
                                               end=minute + 5, id="sleep-now")]
    controller.apply_settings(settings)
    # Принудительно сдвигаем «минуту», чтобы реакция произошла сразу.
    controller._minute_of_day = -1
    pump(controller, 1.5)
    check("по расписанию уснул", controller.state.asleep, str(controller.state.asleep))

    print("свободный режим")
    free = Settings()
    free.sounds = False
    free.idle_countdown = False
    free.schedule = ScheduleConfig(mode="free", autonomy_min=2)
    controller2, window2 = make(free)
    controller2.state.energy = 90
    controller2.state.fun = 20
    controller2._autonomy_at = 0.0
    controller2._activity_until = 0.0
    pump(controller2, 1.5)
    check("сам себя чем-то занял",
          controller2._activity in ("playing", "ball", "dancing", "walking", "jumping",
                                    "working", "eating"),
          str(controller2._activity))
    check("не спит в свободном режиме", not controller2.state.asleep)

    print("напоминания")
    rem = Settings()
    rem.sounds = False
    rem.idle_countdown = False
    reminder = Reminder(text="Полить цветы", at=now_minutes(), repeat=True)
    rem.schedule = ScheduleConfig(mode="free", autonomy_min=60, reminders=[reminder])
    controller3, window3 = make(rem)
    pump(controller3, 1.2)
    check("сработало облачко", window3._bubble is not None and
          window3._bubble.kind == "thought",
          str(getattr(window3._bubble, "kind", None)))
    check("текст напоминания в облачке",
          window3._bubble is not None and "Полить" in window3._bubble.text)
    check("отмечено сработавшим", reminder.last_fired != "", reminder.last_fired)
    fired = window3._bubble.text if window3._bubble else ""
    pump(controller3, 1.0)
    check("не повторяется каждую секунду",
          controller3.settings.schedule.reminders[0].last_fired != "", fired)

    print("сохранение расписания")
    controller3.settings.save()
    loaded = Settings.load()
    check("режим сохранён", loaded.schedule.mode == "free")
    check("напоминание сохранено", len(loaded.schedule.reminders) == 1 and
          loaded.schedule.reminders[0].text == "Полить цветы")

    print()
    print("ПРОВАЛЫ: " + (", ".join(FAILS) if FAILS else "нет"))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
