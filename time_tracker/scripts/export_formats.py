"""Проверка форматов выгрузки: CSV и XLSX (структура книги)."""

import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from datetime import date, timedelta
from pathlib import Path

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root / "src"))

import export as export_mod
from db import Database

db = Database(root / "demo.db")
folder = Path(tempfile.mkdtemp(prefix="tt-xlsx-"))

today = date.today()
week_start = today - timedelta(days=6)

log_xlsx = export_mod.export_log(db, today, folder, fmt="xlsx")
report_xlsx = export_mod.export_report(db, week_start, today, folder, fmt="xlsx")
log_csv = export_mod.export_log(db, today, folder, fmt="csv")
period_log = export_mod.export_log_period(db, week_start, today, folder, fmt="xlsx")

print("files:", sorted(p.name for p in folder.iterdir()))

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def inspect(path: Path) -> None:
    print(f"--- {path.name} ({path.stat().st_size} bytes)")
    with zipfile.ZipFile(path) as archive:
        bad = archive.testzip()
        print("  zip ok:", bad is None)
        names = archive.namelist()
        print("  parts:", len(names))
        # Все XML-части должны парситься.
        for name in names:
            if name.endswith(".xml") or name.endswith(".rels"):
                ET.fromstring(archive.read(name))
        book = ET.fromstring(archive.read("xl/workbook.xml"))
        sheets = [s.get("name") for s in book.iter(f"{NS}sheet")]
        print("  sheets:", sheets)
        for index in range(1, len(sheets) + 1):
            xml = archive.read(f"xl/worksheets/sheet{index}.xml")
            sheet = ET.fromstring(xml)
            rows = list(sheet.iter(f"{NS}row"))
            first = []
            if rows:
                for cell in rows[0]:
                    text = cell.find(f"{NS}is/{NS}t")
                    first.append(text.text if text is not None else "")
            print(f"  sheet{index}: rows={len(rows)} header={first}")
            widths = [c.get("width") for c in sheet.iter(f"{NS}col")]
            print(f"  sheet{index}: widths={widths[:4]}")
        print("  autofilter:", b"autoFilter" in archive.read("xl/worksheets/sheet1.xml"))


for path in (log_xlsx, report_xlsx, period_log):
    inspect(path)

print("--- csv rows:", len(log_csv.read_text(encoding="utf-8-sig").splitlines()))
print("OK")
