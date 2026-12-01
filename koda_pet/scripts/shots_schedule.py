"""Скриншоты вкладок «Расписание» и «Напоминания»."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["KODA_PET_HOME"] = str(ROOT / "data_sched")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRect  # noqa: E402
from PySide6.QtGui import QColor, QPainter, QPixmap  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from koda_pet.app import KodaApp  # noqa: E402
from koda_pet.schedule import Reminder, ScheduleEntry, new_id  # noqa: E402

FAILS: list[str] = []


def check(name: str, cond: bool, extra: str = "") -> None:
    print(f"  {'OK  ' if cond else 'FAIL'} {name} {extra}")
    if not cond:
        FAILS.append(name)


def shot(widget, tag: str) -> Path:
    """Гравировка виджета на тёмном фоне (offscreen даёт прозрачность)."""
    widget.resize(720, 760)
    widget.grab().toImage()  # форсируем layout
    widget.parentWidget()
    size = widget.size()
    canvas = QPixmap(size)
    canvas.fill(QColor("#12141a"))
    painter = QPainter(canvas)
    canvas2 = widget.grab(QRect(0, 0, size.width(), size.height()))
    painter.drawPixmap(0, 0, canvas2)
    painter.end()
    out = ROOT / "shots" / f"{tag}.png"
    out.parent.mkdir(exist_ok=True)
    canvas.save(str(out), "PNG")
    print(f"  -> {out}")
    return out


def main() -> int:
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    koda = KodaApp(app)
    app.processEvents()

    cfg = koda.settings.schedule
    cfg.mode = "schedule"
    cfg.entries = [
        ScheduleEntry(action="sleep", start=23 * 60, end=7 * 60, id=new_id()),
        ScheduleEntry(action="eating", start=8 * 60, end=8 * 60 + 40, id=new_id()),
        ScheduleEntry(action="dancing", start=12 * 60, end=13 * 60, id=new_id()),
        ScheduleEntry(action="punished", start=18 * 60, end=18 * 60 + 20, id=new_id()),
    ]
    cfg.reminders = [
        Reminder(text="Пора попить воды!", at=10 * 60, repeat=True, id=new_id()),
        Reminder(text="Разомнись и посмотри в окно", at=15 * 60, repeat=True, id=new_id()),
        Reminder(text="Сделай зарядку", at=19 * 30, repeat=False, enabled=False, id=new_id()),
    ]
    koda.controller.apply_settings(koda.settings)

    koda.open_settings()
    win = koda.settings_window
    win.show()
    for _ in range(8):
        app.processEvents()

    tabs = [win.tabs.tabText(i) for i in range(win.tabs.count())]
    check("вкладки", "Расписание" in tabs and "Напоминания" in tabs, str(tabs))

    win.tabs.setCurrentWidget(win.tabs.findChild(type(win.tabs), None) or win.tabs.widget(2))
    win.tabs.setCurrentIndex(2)
    for _ in range(6):
        app.processEvents()
    check("строк расписания", len(win.schedule_rows) == 4, str(len(win.schedule_rows)))
    check("статус расписания виден", win.schedule_status.text() != "")
    shot(win, "settings_schedule")

    win.tabs.setCurrentIndex(3)
    for _ in range(6):
        app.processEvents()
    check("строк напоминаний", len(win.reminder_rows) == 3, str(len(win.reminder_rows)))
    check("ближайшее напоминание", "«" in win.reminder_next.text(), win.reminder_next.text())
    shot(win, "settings_reminders")

    # Облачко-напоминание над питомцем.
    koda.controller.preview_reminder("Пора попить воды!")
    for _ in range(4):
        app.processEvents()
    check("облачко показано", koda.window.has_message)

    win.close()
    koda.controller.shutdown()
    koda.tray.hide()
    koda.window.hide()
    return 1 if FAILS else 0


if __name__ == "__main__":
    code = main()
    print("\nFAILS:", len(FAILS))
    sys.exit(code)
