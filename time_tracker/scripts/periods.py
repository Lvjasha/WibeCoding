"""Проверка переключения периодов в отчётах (скриншоты всех вариантов)."""

import sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root / "src"))

from PySide6.QtGui import QFont
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from db import Database
from ui import STYLE

app = QApplication([])
app.setStyle("Fusion")
app.setFont(QFont("Segoe UI", 10))
app.setStyleSheet(STYLE)

db = Database(root / "demo.db")
out = root / "shots"
out.mkdir(exist_ok=True)

from reports_window import PERIODS, ReportsWindow

win = ReportsWindow(db)
win.resize(880, 720)
win.show()
QTest.qWait(300)
app.processEvents()

for key, caption, days in PERIODS:
    win.select_period(key)
    QTest.qWait(150)
    app.processEvents()
    print(f"{key:6s} {caption:8s} range={win._range()} tab={win.tabs.currentIndex()} "
          f"rows={win._layout_apps.count()}")
    win.grab().save(str(out / f"period_{key}.png"))

win.select_period("week", tab=2)
QTest.qWait(200)
app.processEvents()
win.grab().save(str(out / "period_week_days.png"))

win.select_period("month", tab=1)
QTest.qWait(200)
app.processEvents()
win.grab().save(str(out / "period_month_windows.png"))

# Произвольный период
win.date_from.setDate(win.date_from.date().addDays(-10))
win.date_to.setDate(win.date_to.date().addDays(-3))
win.select_period("custom")
QTest.qWait(200)
app.processEvents()
print("custom range:", win._range())
win.grab().save(str(out / "period_custom.png"))
print("ok")
