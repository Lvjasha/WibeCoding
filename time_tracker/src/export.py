"""Сохранение лога и отчётов в выбранную папку: CSV и Excel (.xlsx)."""

from __future__ import annotations

import csv
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import db as db_mod
from fmt import day_bounds, fmt_duration, fmt_total
from xlsx import Sheet, write_workbook

# Excel в русской локали ждёт «;» и BOM — иначе кириллица и колонки ломаются.
DELIMITER = ";"
ENCODING = "utf-8-sig"

LOG_HEADER = ["Дата", "Время", "Программа", "Тип", "Окно или вкладка",
              "Ссылка", "Заголовок страницы (h1)", "Заголовок окна", "Процесс",
              "Длительность", "Секунды"]
REPORT_HEADER = ["Раздел", "Время открытия", "Название", "Программа", "Ссылка",
                 "Заголовок страницы (h1)", "Интервалов", "Время", "Секунды"]
REPORT_SHEETS = (
    ("Программы", ["Название", "Интервалов", "Время", "Секунды"]),
    ("Окна и вкладки", ["Время открытия", "Название", "Программа", "Ссылка",
                        "Заголовок страницы (h1)", "Интервалов", "Время", "Секунды"]),
    ("По дням", ["Дата", "Главное", "Ссылка", "Заголовок страницы (h1)", "Время",
                 "Секунды"]),
)

FORMATS = (("csv", "CSV (Excel)"), ("xlsx", "Excel (.xlsx)"))


def normalize_format(value: Any) -> str:
    text = str(value or "").strip().lower().lstrip(".")
    return text if text in dict(FORMATS) else "csv"


def extension(fmt: str) -> str:
    return normalize_format(fmt)


def duration_for_event(event: db_mod.Event, sessions: list[db_mod.Session],
                       now: float) -> tuple[float, bool]:
    """Сколько времени окно было в фокусе после этого события."""
    best: db_mod.Session | None = None
    for session in sessions:
        if session.hwnd and event.hwnd and session.hwnd != event.hwnd:
            continue
        if session.proc != event.proc:
            continue
        if abs(session.start_ts - event.ts) > 8:
            continue
        if best is None or abs(session.start_ts - event.ts) < abs(best.start_ts - event.ts):
            best = session
    if best is None:
        return 0.0, False
    return best.duration, best.end_ts >= now - 5


def log_rows(database: db_mod.Database, day: date, mode: str = "all",
             query: str = "") -> list[list]:
    """Строки лога за день — те же, что видит пользователь в окне лога."""
    start, end = day_bounds(day)
    now = datetime.now().timestamp()
    if day == date.today():
        end = now + 1

    events = database.events_between(start, end)
    sessions = database.sessions_between("focus", start, end)
    needle = query.strip().lower()

    rows: list[list] = []
    for event in events:
        if mode == "browser" and not event.is_browser:
            continue
        if mode == "apps" and event.is_browser:
            continue
        if needle:
            haystack = (f"{event.app} {event.title} {event.label} {event.proc} "
                        f"{event.url} {event.heading}").lower()
            if needle not in haystack:
                continue
        duration, _ = duration_for_event(event, sessions, now)
        moment = datetime.fromtimestamp(event.ts)
        rows.append([
            moment.strftime("%d.%m.%Y"),
            moment.strftime("%H:%M:%S"),
            event.app,
            "вкладка" if event.is_browser else "окно",
            event.label,
            event.url,
            event.heading,
            event.title,
            event.proc,
            fmt_duration(duration) if duration else "",
            int(round(duration)) if duration else "",
        ])
    return rows


def fmt_opened(ts) -> str:
    """Самый ранний момент открытия окна или вкладки в выбранном периоде."""
    if not ts:
        return ""
    return datetime.fromtimestamp(float(ts)).strftime("%d.%m.%Y %H:%M")


def report_rows(database: db_mod.Database, start: float,
                end: float) -> list[list]:
    """Сводка отчёта: программы, окна и вкладки, дни.

    Строки единые: раздел, время открытия, название, программа, ссылка, h1,
    интервалов, время, секунды. Время открытия известно только для окон и вкладок.
    """
    rows: list[list] = []
    for app, secs, count in database.by_app("focus", start, end):
        rows.append(["Программы", "", app, app, "", "", count, fmt_total(secs),
                     int(round(secs))])
    windows = database.by_window("focus", start, end)[:300]
    for label, app, secs, count, url, heading, opened in windows:
        rows.append(["Окна и вкладки", fmt_opened(opened), label or app, app, url,
                     heading, count, fmt_total(secs), int(round(secs))])
    for day_key, secs, top, tab, url, heading in database.by_day("focus", start, end):
        try:
            label = datetime.strptime(day_key, "%Y-%m-%d").strftime("%d.%m.%Y")
        except ValueError:
            label = day_key
        detail = top + (f" · {tab}" if tab and tab != top else "")
        rows.append(["По дням", "", label, detail, url, heading, "", fmt_total(secs),
                     int(round(secs))])
    return rows


def _write_csv(path: Path, header: list[str], rows: list[list]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding=ENCODING, newline="") as handle:
        writer = csv.writer(handle, delimiter=DELIMITER)
        writer.writerow(header)
        writer.writerows(rows)
    return path


def _write_log_xlsx(path: Path, rows: list[list]) -> Path:
    return write_workbook(path, [Sheet("Лог", LOG_HEADER, rows)])


def _write_report_xlsx(path: Path, rows: list[list]) -> Path:
    programs = [[row[2], row[6], row[7], row[8]]
                for row in rows if row[0] == "Программы"]
    windows = [row[1:] for row in rows if row[0] == "Окна и вкладки"]
    days = [[row[2], row[3], row[4], row[5], row[7], row[8]]
            for row in rows if row[0] == "По дням"]
    sheets = [
        Sheet(REPORT_SHEETS[0][0], REPORT_SHEETS[0][1], programs),
        Sheet(REPORT_SHEETS[1][0], REPORT_SHEETS[1][1], windows),
        Sheet(REPORT_SHEETS[2][0], REPORT_SHEETS[2][1], days),
    ]
    return write_workbook(path, sheets)


def export_log(database: db_mod.Database, day: date, folder: Path,
               mode: str = "all", query: str = "", fmt: str = "csv") -> Path:
    """Лог за один день: log-2026-11-11.csv или .xlsx."""
    return export_log_period(database, day, day, folder, mode, query, fmt)


def export_log_period(database: db_mod.Database, start_day: date, end_day: date,
                      folder: Path, mode: str = "all", query: str = "",
                      fmt: str = "csv") -> Path:
    """Лог за диапазон одним файлом: log-2026-11-01_2026-11-11.csv."""
    fmt = normalize_format(fmt)
    rows: list[list] = []
    cursor = start_day
    while cursor <= end_day:
        rows.extend(log_rows(database, cursor, mode, query))
        cursor += timedelta(days=1)
    if start_day == end_day:
        name = f"log-{start_day.isoformat()}.{extension(fmt)}"
    else:
        name = f"log-{start_day.isoformat()}_{end_day.isoformat()}.{extension(fmt)}"
    path = folder / name
    if fmt == "xlsx":
        return _write_log_xlsx(path, rows)
    return _write_csv(path, LOG_HEADER, rows)


def export_report(database: db_mod.Database, start_day: date, end_day: date,
                  folder: Path, fmt: str = "csv") -> Path:
    """Отчёт за период: report-2026-11-01_2026-11-11.csv или .xlsx."""
    fmt = normalize_format(fmt)
    start = datetime.combine(start_day, datetime.min.time()).timestamp()
    end = datetime.combine(end_day + timedelta(days=1), datetime.min.time()).timestamp()
    end = min(end, datetime.now().timestamp() + 1)
    rows = report_rows(database, start, end)
    if start_day == end_day:
        name = f"report-{start_day.isoformat()}.{extension(fmt)}"
    else:
        name = f"report-{start_day.isoformat()}_{end_day.isoformat()}.{extension(fmt)}"
    path = folder / name
    if fmt == "xlsx":
        return _write_report_xlsx(path, rows)
    return _write_csv(path, REPORT_HEADER, rows)


def auto_export(database: db_mod.Database, folder: Path,
                fmt: str = "csv") -> list[Path]:
    """Перезаписывает лог и отчёт за сегодня — по таймеру и при выходе."""
    today = date.today()
    return [
        export_log(database, today, folder, fmt=fmt),
        export_report(database, today, today, folder, fmt=fmt),
    ]


def start_dir(settings: Any) -> str:
    """Стартовая папка в диалоге выбора: последняя выбранная или «Документы»."""
    saved = str(settings.get("export_dir") or "").strip()
    if saved and Path(saved).is_dir():
        return saved
    docs = Path.home() / "Documents"
    return str(docs if docs.is_dir() else Path.home())


def short_path(folder: Path, limit: int = 46) -> str:
    """Короткая подпись папки: «C:\\…\\Temp\\logs» — виден и диск, и конец пути."""
    text = str(folder)
    if len(text) <= limit:
        return text
    parts = [part for part in folder.parts if part not in ("\\", "/")]
    tail = ""
    for part in reversed(parts):
        candidate = part if not tail else f"{part}\\{tail}"
        if len(candidate) + 6 > limit:
            break
        tail = candidate
    head = parts[0].rstrip("\\/") if parts else ""
    if tail:
        return f"{head}\\…\\{tail}"
    return folder.name[:max(4, limit - 2)] + "…"
