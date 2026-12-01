# -*- coding: utf-8 -*-
"""Проверка колонки «Время открытия» в by_window, CSV и XLSX отчёта."""
import sys
import tempfile
import zipfile
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"D:\WibeCoding\time_tracker")
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import db as db_mod          # noqa: E402
import export as export_mod  # noqa: E402

# --- свежая демо-база во временной папке (реальный data/ не трогаем) ---
tmp = Path(tempfile.mkdtemp(prefix="tt-opened-"))
demo = tmp / "demo.db"
import demo_data  # noqa: E402

database = db_mod.Database(demo)
demo_data.fill(database, days=5)

start = datetime.combine(date.today() - timedelta(days=4), datetime.min.time()).timestamp()
end = datetime.now().timestamp() + 1

# 1. by_window → 7-tuple, последний элемент — timestamp открытия
rows = database.by_window("focus", start, end)
print("by_window rows:", len(rows))
assert rows, "нет строк by_window"
widths = {len(r) for r in rows}
print("tuple width:", widths)
assert widths == {7}, f"ожидался 7-tuple, получил {widths}"
label, app, secs, count, url, heading, opened = rows[0]
print("first:", repr(label)[:40], "| app:", app, "| secs:", round(secs),
      "| count:", count, "| opened:", opened)
assert opened, "opened пустой"
stamp = datetime.fromtimestamp(float(opened))
print("opened as datetime:", stamp)
# время открытия не позже конца самого раннего интервала
assert float(opened) <= end, "opened в будущем"

# 2. report_rows → 9 колонок, время открытия во 2-й
flat = export_mod.report_rows(database, start, end)
print("report_rows:", len(flat), "col widths:", {len(r) for r in flat})
assert {len(r) for r in flat} == {9}
windows = [r for r in flat if r[0] == "Окна и вкладки"]
progs = [r for r in flat if r[0] == "Программы"]
days = [r for r in flat if r[0] == "По дням"]
assert windows and progs and days
print("windows sample:", windows[0][:4])
assert windows[0][1], "у окна нет времени открытия"
assert progs[0][1] == "" and days[0][1] == "", "время открытия не должно быть у программ/дней"

# 3. CSV: заголовок и порядок колонок
folder = tmp / "out"
csv_path = export_mod.export_report(database, date.today() - timedelta(days=4),
                                    date.today(), folder, fmt="csv")
csv_lines = csv_path.read_text(encoding="utf-8-sig").splitlines()
print("csv header:", csv_lines[0])
assert csv_lines[0].split(";")[1] == "Время открытия", "2-я колонка CSV не «Время открытия»"
print("csv first window:", next(l for l in csv_lines[1:]
                                if l.startswith("Окна и вкладки")))

# 4. XLSX: лист «Окна и вкладки», первая колонка — время открытия
xlsx_path = export_mod.export_report(database, date.today() - timedelta(days=4),
                                     date.today(), folder, fmt="xlsx")
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
with zipfile.ZipFile(xlsx_path) as z:
    assert z.testzip() is None
    book = ET.fromstring(z.read("xl/workbook.xml"))
    names = [s.get("name") for s in book.iter(f"{NS}sheet")]
    print("sheets:", names)
    assert names == ["Программы", "Окна и вкладки", "По дням"]
    for n in z.namelist():
        if n.endswith((".xml", ".rels")):
            ET.fromstring(z.read(n))
    idx = names.index("Окна и вкладки") + 1
    sheet = ET.fromstring(z.read(f"xl/worksheets/sheet{idx}.xml"))
    srows = list(sheet.iter(f"{NS}row"))

    def texts(row):
        out = []
        for c in row:
            t = c.find(f"{NS}is/{NS}t")
            out.append(t.text if t is not None else "")
        return out

    header = texts(srows[0])
    print("windows header:", header)
    assert header[0] == "Время открытия", f"первая колонка листа: {header[0]}"
    body = texts(srows[1])
    print("windows row1:", body)
    assert body[0], "в XLSX пустое время открытия в первой строке"
    prog_idx = names.index("Программы") + 1
    psheet = ET.fromstring(z.read(f"xl/worksheets/sheet{prog_idx}.xml"))
    print("programs header:", texts(list(psheet.iter(f"{NS}row"))[0]))

# 5. UI-функция форматирования
sys.path.insert(0, str(ROOT / "src"))
import reports_window  # noqa: E402
print("_opened_text(0):", repr(reports_window._opened_text(0)))
print("_opened_text(now):", repr(reports_window._opened_text(datetime.now().timestamp())))
assert reports_window._opened_text(0) == ""
assert len(reports_window._opened_text(datetime.now().timestamp())) == 16

database.close()
print("\nALL CHECKS PASSED")
