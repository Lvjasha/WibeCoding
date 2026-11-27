"""Скриншоты окон с реальным прогоном цикла событий."""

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

from indicator import Indicator
from log_window import LogWindow
from reports_window import ReportsWindow

out = Path(root / "shots")
out.mkdir(exist_ok=True)


def shoot(widget, name: str, wait: int = 250) -> None:
    widget.show()
    widget.raise_()
    QTest.qWait(wait)
    app.processEvents()
    widget.grab().save(str(out / f"{name}.png"))
    print(name, widget.width(), widget.height())


log = LogWindow(db)
log.resize(760, 620)
shoot(log, "log")

rep = ReportsWindow(db)
rep.resize(880, 720)
shoot(rep, "reports_apps")

rep._set_period("month")
shoot(rep, "reports_apps_month")

rep.tabs.setCurrentIndex(1)
QTest.qWait(200)
app.processEvents()
rep.grab().save(str(out / "reports_windows.png"))

rep.tabs.setCurrentIndex(2)
QTest.qWait(200)
app.processEvents()
rep.grab().save(str(out / "reports_days.png"))

ind = Indicator()
ind.set_current("Google Chrome", "Jira — Мои задачи", 754.0)
shoot(ind, "indicator")
ind.set_state("paused")
ind.set_current("Пауза", "сбор приостановлен", 0)
QTest.qWait(200)
app.processEvents()
ind.grab().save(str(out / "indicator_paused.png"))
print("ok")
