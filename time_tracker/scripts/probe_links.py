"""Скриншот отчёта с прокруткой до строки браузера (там видна ссылка)."""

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

from log_window import LogWindow
from reports_window import ReportsWindow
from widgets import TimeRow

out = root / "shots"

rep = ReportsWindow(db)
rep.resize(880, 760)
rep.show()
rep.select_period("month", tab=1)
QTest.qWait(400)
app.processEvents()

# Находим первую строку со ссылкой и прокручиваем к ней.
rows = rep._content_windows.findChildren(TimeRow)
target = None
for row in rows:
    if row._link.isVisible() and row._link.fullText():
        target = row
        break
print("rows:", len(rows), "target:", bool(target))
if target is not None:
    print("link:", target._link.fullText())
    rep._scroll_windows.verticalScrollBar().setValue(target.y())
    QTest.qWait(300)
    app.processEvents()
rep.grab().save(str(out / "reports_windows_url.png"))

rep.tabs.setCurrentIndex(2)
QTest.qWait(400)
app.processEvents()
days_rows = rep._content_days.findChildren(TimeRow)
day_target = next((r for r in days_rows if r._link.isVisible() and r._link.fullText()), None)
print("days rows:", len(days_rows), "target:", bool(day_target))
if day_target is not None:
    print("day link:", day_target._link.fullText())
    rep._scroll_days.verticalScrollBar().setValue(day_target.y())
    QTest.qWait(300)
    app.processEvents()
rep.grab().save(str(out / "reports_days_url.png"))

log = LogWindow(db)
log.resize(820, 640)
log.show()
log.mode.setCurrentIndex(1)  # только браузер
QTest.qWait(400)
app.processEvents()
log.grab().save(str(out / "log_url.png"))
print("OK")
