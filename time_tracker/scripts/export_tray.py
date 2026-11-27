"""Проверка экспорта из меню трея: пункты меню, автосохранение, открытие папки."""

import sys
import tempfile
from datetime import date
from pathlib import Path

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root / "src"))

from PySide6.QtGui import QFont
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import main as app_main
from settings import Settings
from ui import STYLE

app = QApplication([])
app.setQuitOnLastWindowClosed(False)
app.setStyle("Fusion")
app.setFont(QFont("Segoe UI", 10))
app.setStyleSheet(STYLE)

folder = Path(tempfile.mkdtemp(prefix="tt-tray-"))

# Ставим папку заранее, как будто пользователь уже выбирал её раньше.
settings = Settings()
before = {"export_dir": settings.get("export_dir"),
          "export_auto": settings.get("export_auto")}
settings.set("export_dir", str(folder))
settings.set("export_auto", True)

controller = app_main.Application(app)
controller._refresh_export_menu()
print("act_export:", controller.act_export.text())
print("act_open:", controller.act_open_export.text(),
      "enabled:", controller.act_open_export.isEnabled())

controller.export_action()
QTest.qWait(300)
app.processEvents()
print("after export:", sorted(p.name for p in folder.iterdir()))

# Автосохранение: тик таймера обновляет файлы за сегодня.
log_file = folder / f"log-{date.today().isoformat()}.csv"
stamp = log_file.stat().st_mtime
QTest.qWait(1100)
controller._auto_export_tick()
QTest.qWait(200)
print("auto tick rewrote file:", log_file.stat().st_mtime >= stamp)

# Окно лога подхватывает папку из настроек.
controller.show_log()
QTest.qWait(400)
app.processEvents()
print("log folder label:", controller.log_window._folder_label.fullText())
print("log auto checkbox:", controller.log_window.auto_export.isChecked(),
      "enabled:", controller.log_window.auto_export.isEnabled())
controller.log_window.grab().save(str(root / "shots" / "log_export_tray.png"))

controller.tracker.stop()
controller.db.close()

settings.set("export_dir", before["export_dir"] or "")
settings.set("export_auto", before["export_auto"] or False)
print("done")
