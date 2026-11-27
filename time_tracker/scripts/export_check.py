"""Проверка сохранения логов и отчётов в выбранную папку."""

import sys
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root / "src"))

from PySide6.QtGui import QFont
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import export as export_mod
from db import Database
from settings import Settings
from ui import STYLE

app = QApplication([])
app.setStyle("Fusion")
app.setFont(QFont("Segoe UI", 10))
app.setStyleSheet(STYLE)

db = Database(root / "demo.db")
folder = Path(tempfile.mkdtemp(prefix="tt-export-"))

log_path = export_mod.export_log(db, date.today(), folder)
report_path = export_mod.export_report(db, date.today(), date.today(), folder)
period_path = export_mod.export_report(db, date.today() - timedelta(days=6),
                                       date.today(), folder)
auto = export_mod.auto_export(db, folder)

print("log:", log_path.name, log_path.stat().st_size, "bytes")
print("report:", report_path.name, report_path.stat().st_size, "bytes")
print("period:", period_path.name, period_path.stat().st_size, "bytes")
print("auto:", [p.name for p in auto])

text = log_path.read_text(encoding="utf-8-sig")
lines = text.splitlines()
print("header:", lines[0])
print("rows:", len(lines) - 1)
print("sample:", lines[1] if len(lines) > 1 else "—")

report_text = report_path.read_text(encoding="utf-8-sig").splitlines()
print("report rows:", len(report_text) - 1)
print("report sample:", report_text[1] if len(report_text) > 1 else "—")
sections = {line.split(";")[0] for line in report_text[1:] if line}
print("sections:", sorted(sections))

# --- окна: кнопка «Сохранить в папку…» и чекбокс автосохранения
from log_window import LogWindow
from reports_window import ReportsWindow

settings = Settings()
settings.set("export_dir", str(folder))
settings.set("export_auto", False)

log_win = LogWindow(db, settings)
log_win.show()
QTest.qWait(300)
app.processEvents()
print("log export bar visible:", log_win._export_bar.isVisible())
print("folder label:", log_win._folder_label.fullText())
log_win.export_now()
QTest.qWait(200)
app.processEvents()
print("log status:", log_win._export_status.text())
print("auto enabled:", log_win.auto_export.isEnabled(),
      "checked:", log_win.auto_export.isChecked())
log_win.grab().save(str(root / "shots" / "log_export.png"))

rep_win = ReportsWindow(db, settings)
rep_win.select_period("week")
rep_win.show()
QTest.qWait(300)
app.processEvents()
rep_win.export_now()
QTest.qWait(200)
app.processEvents()
print("report status:", rep_win._export_status.text())
rep_win.grab().save(str(root / "shots" / "reports_export.png"))

files = sorted(p.name for p in folder.iterdir())
print("files:", files)
print("OK")
