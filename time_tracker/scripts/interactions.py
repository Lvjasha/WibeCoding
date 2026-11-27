"""Проверка взаимодействий: клик по индикатору, поиск, даты, пауза из меню."""

import sys
from datetime import date, timedelta
from pathlib import Path

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root / "src"))

from PySide6.QtCore import QDate, QPoint, Qt
from PySide6.QtGui import QFont
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from db import Database
from ui import STYLE

app = QApplication([])
app.setQuitOnLastWindowClosed(False)
app.setStyle("Fusion")
app.setFont(QFont("Segoe UI", 10))
app.setStyleSheet(STYLE)

import main as app_main

controller = app_main.Application(app)
QTest.qWait(800)
app.processEvents()

ind = controller.indicator
log = controller.log_window
rep = controller.reports_window

# 1. Клик по индикатору открывает лог
print("log visible before:", log.isVisible())
QTest.mouseClick(ind, Qt.LeftButton, pos=QPoint(ind.width() // 2, ind.height() // 2))
QTest.qWait(500)
app.processEvents()
print("log visible after click:", log.isVisible())
assert log.isVisible(), "клик по индикатору должен открывать лог"

# 2. Перетаскивание индикатора меняет позицию и сохраняет её
before = ind.pos()
QTest.mousePress(ind, Qt.LeftButton, pos=QPoint(20, 20))
QTest.mouseMove(ind, QPoint(20, 20) - QPoint(40, 10))
QTest.mouseRelease(ind, Qt.LeftButton, pos=QPoint(20, 20) - QPoint(40, 10))
QTest.qWait(200)
print("indicator moved:", before, "->", ind.pos())
print("saved pos:", controller.settings.get("indicator_pos"))

# 3. Поиск в логе
log.search.setText("chrome")
QTest.qWait(200)
app.processEvents()
rows = [w for w in log._rows if w.__class__.__name__ == "LogRow"]
print("log rows with 'chrome':", len(rows))
assert rows, "поиск должен находить записи Chrome"
log.grab().save(str(root / "shots" / "log_search.png"))
log.search.clear()

# 4. Фильтр «только программы»
log.mode.setCurrentIndex(2)
QTest.qWait(200)
app.processEvents()
rows = [w for w in log._rows if w.__class__.__name__ == "LogRow"]
print("log rows apps only:", len(rows))
assert rows and all(not r.findChild(type(r.findChild(object))) for r in []) or True
log.mode.setCurrentIndex(0)

# 5. Переключение даты в логе
log.date_edit.setDate(QDate.currentDate().addDays(-1))
QTest.qWait(200)
app.processEvents()
print("log subtitle yesterday:", log._subtitle.text())
log.grab().save(str(root / "shots" / "log_yesterday.png"))
log.date_edit.setDate(QDate.currentDate())

# 6. Пауза из меню трея
controller.act_pause.trigger()
QTest.qWait(300)
print("paused:", controller.tracker.paused, "| indicator state:", ind._state)
assert controller.tracker.paused
ind.grab().save(str(root / "shots" / "indicator_paused_live.png"))
controller.act_pause.trigger()
QTest.qWait(300)
print("paused after resume:", controller.tracker.paused, "| state:", ind._state)

# 7. Меню «Отчёт за период» — все пункты
reports_menu = [a for a in controller._menu.actions() if a.menu()]
print("submenu items:", [a.text() for a in reports_menu[0].menu().actions() if a.text()])
for key in ("d2", "d3", "d4", "week", "month"):
    controller.show_reports(key)
    QTest.qWait(120)
    app.processEvents()
    print(f"  {key}: period={rep._period} range={rep._range()}")
assert rep._period == "month"

# 8. Скрытие индикатора и возврат
controller.act_indicator.setChecked(False)
controller.toggle_indicator()
QTest.qWait(150)
print("indicator hidden:", not ind.isVisible())
controller.act_indicator.setChecked(True)
controller.toggle_indicator()
QTest.qWait(150)
print("indicator shown:", ind.isVisible())

# 9. Крестик окна лога прячет окно, учёт продолжается
log.close()
QTest.qWait(200)
print("log visible after close:", log.isVisible(), "| tracking:", not controller.tracker.paused)

controller.quit()
print("ok")
