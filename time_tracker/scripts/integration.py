"""Интеграционная проверка: запуск приложения, индикатор, сбор данных."""

import sys
import time
from pathlib import Path

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root / "src"))

from PySide6.QtCore import QTimer
from PySide6.QtGui import QFont, QGuiApplication
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import main as app_main
from ui import STYLE

app = QApplication([])
app.setQuitOnLastWindowClosed(False)
app.setStyle("Fusion")
app.setFont(QFont("Segoe UI", 10))
app.setStyleSheet(STYLE)

controller = app_main.Application(app)

print("indicator visible:", controller.indicator.isVisible())
print("indicator geometry:", controller.indicator.geometry())
print("tray available:", controller.tray.isSystemTrayAvailable())
print("tray visible:", controller.tray.isVisible())
print("menu actions:", [a.text() for a in controller._menu.actions() if a.text()])

QTest.qWait(4000)
app.processEvents()

print("current:", controller.tracker.current_app, "|", controller.tracker.current_label)
print("indicator label:", controller.indicator._app, "|", controller.indicator._label)

screen = QGuiApplication.primaryScreen()
screen.grabWindow(0).save(str(root / "shots" / "desktop.png"))

controller.indicator.grab().save(str(root / "shots" / "indicator_live.png"))

# Открываем лог так же, как по клику на индикатор.
controller.show_log()
QTest.qWait(600)
app.processEvents()
print("log visible:", controller.log_window.isVisible())
controller.log_window.grab().save(str(root / "shots" / "log_live.png"))

controller.show_reports("today")
QTest.qWait(600)
app.processEvents()
print("reports visible:", controller.reports_window.isVisible())
controller.reports_window.grab().save(str(root / "shots" / "reports_live.png"))

controller.show_reports("week", tab=1)
QTest.qWait(400)
app.processEvents()
controller.reports_window.grab().save(str(root / "shots" / "reports_week.png"))

controller.show_reports("month", tab=2)
QTest.qWait(400)
app.processEvents()
controller.reports_window.grab().save(str(root / "shots" / "reports_month.png"))

# Пауза и обратно.
controller.toggle_pause()
QTest.qWait(300)
print("paused:", controller.tracker.paused, "state:", controller.indicator._state)
controller.toggle_pause()
QTest.qWait(300)
print("paused after resume:", controller.tracker.paused, "state:", controller.indicator._state)

controller.tracker.stop()
controller.db.close()
print("done")
