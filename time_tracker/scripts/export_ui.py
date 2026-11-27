"""Проверка UI: выбор формата, диалог периода, сохранение при выходе."""

import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root / "src"))

from PySide6.QtGui import QFont
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import export as export_mod
import main as app_main
from export_dialog import ExportDialog
from settings import Settings
from ui import STYLE

app = QApplication([])
app.setQuitOnLastWindowClosed(False)
app.setStyle("Fusion")
app.setFont(QFont("Segoe UI", 10))
app.setStyleSheet(STYLE)

folder = Path(tempfile.mkdtemp(prefix="tt-ui-"))
settings = Settings()
settings.set("export_dir", str(folder))
settings.set("export_auto", False)
settings.set("export_format", "csv")

controller = app_main.Application(app)
controller.log_window.show()
QTest.qWait(400)
app.processEvents()

print("format combo:", [controller.log_window.format_box.itemData(i)
                        for i in range(controller.log_window.format_box.count())])
print("current:", controller.log_window.format_box.currentData())

# Переключение формата переписывает файл в новом формате.
controller.log_window.format_box.setCurrentIndex(
    controller.log_window.format_box.findData("xlsx"))
QTest.qWait(500)
app.processEvents()
print("after switch:", sorted(p.name for p in folder.iterdir()))
print("status:", controller.log_window._export_status.text())
controller.log_window.grab().save(str(root / "shots" / "log_export_xlsx.png"))

# Диалог периода.
dialog = ExportDialog(settings, days=7)
dialog.date_from.setDate(dialog.date_from.date().addDays(-2))
QTest.qWait(200)
app.processEvents()
dialog.grab().save(str(root / "shots" / "export_dialog.png"))
print("dialog range:", dialog.range(), "fmt:", dialog.fmt())
print("dialog format items:", [dialog.format_box.itemData(i)
                               for i in range(dialog.format_box.count())])
dialog.close()

# Выгрузка за период напрямую через модуль (как делает меню трея).
start_day, end_day = date.today() - timedelta(days=2), date.today()
log_path = export_mod.export_log_period(controller.db, start_day, end_day, folder,
                                        fmt="xlsx")
rep_path = export_mod.export_report(controller.db, start_day, end_day, folder,
                                    fmt="xlsx")
print("period files:", log_path.name, rep_path.name)

# Флаг «сохранять при выходе».
print("export_on_exit:", controller.act_export_exit.isChecked())
controller.act_export_exit.setChecked(False)
controller.toggle_export_on_exit()
print("after toggle:", controller.settings.get("export_on_exit"))
controller.act_export_exit.setChecked(True)
controller.toggle_export_on_exit()
print("restored:", controller.settings.get("export_on_exit"))

controller.tracker.stop()
controller.db.close()

settings.set("export_dir", "")
settings.set("export_format", "csv")
print("done")
