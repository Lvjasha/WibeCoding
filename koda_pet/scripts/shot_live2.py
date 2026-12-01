"""Живой тест: расписание, анимации и облачко-напоминание.

Снимает само окно питомца (window.grab), поэтому кадр не зависит от того,
какие окна открыты поверх. Запуск: KODA_PET_GUI=1 python scripts/shot_live2.py
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["KODA_PET_HOME"] = str(ROOT / "data_live")
os.environ["KODA_PET_NO_AUTOSTART"] = "1"
os.environ.pop("QT_QPA_PLATFORM", None)

from PySide6.QtCore import QRect, QTimer  # noqa: E402
from PySide6.QtGui import QColor, QPainter, QPixmap  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from koda_pet.app import KodaApp  # noqa: E402
from koda_pet.config import SCENE_H, SCENE_W  # noqa: E402
from koda_pet.schedule import Reminder, ScheduleEntry, new_id, now_minutes  # noqa: E402

OUT = ROOT / "shots"
BACKDROP = "#dfe7f2"


def shoot(koda: KodaApp, name: str) -> bool:
    """Снимает окно питомца на светлой подложке (в окне фон прозрачный)."""
    OUT.mkdir(parents=True, exist_ok=True)
    size = koda.window.size()
    canvas = QPixmap(size)
    canvas.fill(QColor(BACKDROP))
    layer = koda.window.grab(QRect(0, 0, size.width(), size.height()))
    painter = QPainter(canvas)
    painter.drawPixmap(0, 0, layer)
    painter.end()
    path = OUT / name
    canvas.save(str(path), "PNG")
    filled = layer.toImage().hasAlphaChannel()
    print(f"saved {name} {size.width()}x{size.height()} alpha={filled}")
    return True


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    koda = KodaApp(app)
    koda.window.resize(round(SCENE_W * 1.3), round(SCENE_H * 1.3))
    koda.window.move(200, 120)
    koda.settings.pos = None

    minute = now_minutes()
    cfg = koda.settings.schedule
    cfg.mode = "schedule"
    koda.controller.apply_settings(koda.settings)

    def act(action: str, name: str) -> None:
        cfg.entries = [ScheduleEntry(action=action, start=(minute - 5) % 1440,
                                     end=(minute + 40) % 1440, id=new_id())]
        koda.controller._minute_of_day = -1
        koda.controller.apply_settings(koda.settings)
        for _ in range(4):
            app.processEvents()
        time.sleep(1.2)
        for _ in range(4):
            app.processEvents()
        shoot(koda, name)

    def step_dance() -> None:
        act("dancing", "live_dancing.png")

    def step_ball() -> None:
        act("ball", "live_ball.png")

    def step_corner() -> None:
        act("punished", "live_punished.png")

    def step_desk() -> None:
        act("working", "live_working.png")

    def step_walk() -> None:
        act("walking", "live_walking.png")

    def step_jump() -> None:
        act("jumping", "live_jumping.png")

    def step_sick() -> None:
        act("sick", "live_sick.png")

    def step_thought() -> None:
        # Прямой вызов: облачко гарантированно на экране в момент съёмки.
        koda.controller.preview_reminder("Пора попить воды!")
        for _ in range(4):
            app.processEvents()
        shoot(koda, "live_thought.png")

    def step_reminder_due() -> None:
        cfg.reminders = [Reminder(text="Разомнись!", at=minute, repeat=True,
                                  last_fired="", id=new_id())]
        koda.controller._reminder_busy = 0.0
        koda.controller.apply_settings(koda.settings)
        for _ in range(3):
            app.processEvents()
        time.sleep(1.2)
        for _ in range(4):
            app.processEvents()
        shoot(koda, "live_reminder_due.png")
        print("thought kind:", getattr(koda.window._bubble, "kind", None),
              "text:", getattr(koda.window._bubble, "text", None))

    def step_old() -> None:
        koda.controller.change_species("lion")
        koda.controller.state.xp = 4000
        koda.window.refresh()
        koda.window.set_mood_override("content", 40.0)
        for _ in range(4):
            app.processEvents()
        shoot(koda, "live_old_lion.png")

    def step_quit() -> None:
        cfg.reminders = []
        cfg.mode = "free"
        cfg.entries = []
        koda.controller.apply_settings(koda.settings)
        koda.tray.hide()
        koda.window.hide()
        app.quit()

    steps = (step_dance, step_ball, step_corner, step_desk, step_walk, step_jump,
             step_sick, step_thought, step_reminder_due, step_old)
    for index, step in enumerate(steps):
        QTimer.singleShot(1400 + index * 2200, step)
    QTimer.singleShot(1400 + len(steps) * 2200, step_quit)
    app.exec()
    print("готово")
    return 0


if __name__ == "__main__":
    sys.exit(main())
