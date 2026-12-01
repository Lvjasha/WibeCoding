"""Скриншот вкладки «Расписание» с пересекающимися интервалами."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("KODA_PET_HOME", str(ROOT / "data_test"))
if os.environ.get("KODA_PET_GUI") != "1":
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QScrollArea  # noqa: E402

from koda_pet.audio import SoundPlayer  # noqa: E402
from koda_pet.engine import PetController  # noqa: E402
from koda_pet.idle import FakeIdleMonitor  # noqa: E402
from koda_pet.pet_window import PetWindow  # noqa: E402
from koda_pet.schedule import ScheduleEntry, new_id  # noqa: E402
from koda_pet.settings import Settings  # noqa: E402
from koda_pet.settings_window import SettingsWindow  # noqa: E402
from koda_pet.state import PetState  # noqa: E402

OUT = ROOT / "shots"


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    OUT.mkdir(parents=True, exist_ok=True)
    settings = Settings(species="cat", scale=1.0)
    settings.schedule.mode = "schedule"
    # Дубль как у пользователя: два «Работает» с пересекающимся временем.
    settings.schedule.entries = [
        ScheduleEntry(action="sleep", start=23 * 60, end=7 * 60, id=new_id()),
        ScheduleEntry(action="working", start=10 * 60, end=13 * 60, id=new_id()),
        ScheduleEntry(action="eating", start=13 * 60, end=13 * 60 + 30, id=new_id()),
        ScheduleEntry(action="walking", start=15 * 60 + 45, end=17 * 60 + 45, id=new_id()),
        ScheduleEntry(action="working", start=10 * 60, end=10 * 60 + 30, id=new_id()),
    ]
    state = PetState(species="cat", xp=9000)
    window = PetWindow(settings, state)
    controller = PetController(settings, state, window, SoundPlayer(enabled=False),
                               FakeIdleMonitor(0.0))
    dialog = SettingsWindow(controller)
    dialog.resize(760, 800)
    dialog.show()
    dialog.tabs.setCurrentIndex(2)
    scroll = dialog.tabs.widget(2).findChild(QScrollArea)
    for _ in range(6):
        app.processEvents()
    if scroll is not None:
        scroll.verticalScrollBar().setValue(scroll.verticalScrollBar().maximum() // 2)
    for _ in range(6):
        app.processEvents()

    marks = [row.mark.isVisible() for row in dialog.schedule_rows]
    print("конфликтные строки:", marks)
    print("предупреждение:", dialog.conflict_notice.text()[:120])
    dialog.grab().toImage().save(str(OUT / "schedule_conflict.png"))
    print("saved schedule_conflict.png")

    dialog.close()
    window.close()
    controller.shutdown()
    bad = sum(marks) != 4 or "Пересека" not in dialog.conflict_notice.text()
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
