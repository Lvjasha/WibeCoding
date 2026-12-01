"""Скриншоты окна настроек и контекстного меню."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("KODA_PET_HOME", str(ROOT / "data_test"))
if os.environ.get("KODA_PET_GUI") != "1":
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from koda_pet.audio import SoundPlayer  # noqa: E402
from koda_pet.engine import PetController  # noqa: E402
from koda_pet.idle import FakeIdleMonitor  # noqa: E402
from koda_pet.pet_window import PetWindow  # noqa: E402
from koda_pet.schedule import Reminder, ScheduleEntry, new_id  # noqa: E402
from koda_pet.settings import Settings  # noqa: E402
from koda_pet.settings_window import SettingsWindow  # noqa: E402
from koda_pet.state import PetState  # noqa: E402

OUT = ROOT / "shots"


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    OUT.mkdir(parents=True, exist_ok=True)
    settings = Settings(species="fox", scale=1.0)
    settings.schedule.mode = "schedule"
    settings.schedule.entries = [
        ScheduleEntry(action="sleep", start=23 * 60, end=7 * 60, id=new_id()),
        ScheduleEntry(action="eating", start=8 * 60, end=8 * 60 + 40, id=new_id()),
        ScheduleEntry(action="dancing", start=12 * 60, end=13 * 60, id=new_id()),
        ScheduleEntry(action="punished", start=18 * 60, end=18 * 60 + 20, id=new_id()),
    ]
    settings.schedule.reminders = [
        Reminder(text="Пора попить воды!", at=10 * 60, repeat=True, id=new_id()),
        Reminder(text="Разомнись и посмотри в окно", at=15 * 60, repeat=True, id=new_id()),
        Reminder(text="Сделай зарядку", at=19 * 60 + 30, repeat=False, enabled=False,
                 id=new_id()),
    ]
    state = PetState(species="fox", xp=140, hunger=64, energy=71, fun=58, hygiene=44,
                     affection=77, total_fed=12, total_played=9, total_petted=23)
    window = PetWindow(settings, state)
    sounds = SoundPlayer(enabled=False)
    controller = PetController(settings, state, window, sounds, FakeIdleMonitor(0.0))
    dialog = SettingsWindow(controller)
    dialog.resize(760, 800)
    dialog.show()
    app.processEvents()

    from PySide6.QtWidgets import QScrollArea  # noqa: E402

    for index in range(dialog.tabs.count()):
        dialog.tabs.setCurrentIndex(index)
        app.processEvents()
        if index == 2:  # Расписание: прокручиваем к чипам занятий
            scroll = dialog.tabs.widget(index).findChild(QScrollArea)
            if scroll is not None:
                scroll.verticalScrollBar().setValue(
                    scroll.verticalScrollBar().maximum())
        for _ in range(4):
            app.processEvents()
        image = dialog.grab().toImage()
        if image.isNull():
            print("пустое изображение на вкладке", index)
            continue
        image.save(str(OUT / f"settings_{index}.png"))
        print("saved settings", index, image.width(), image.height())

    menu = controller and None
    _ = menu
    window.close()
    dialog.close()
    controller.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
