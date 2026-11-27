"""Заполнение тестовой базы демо-данными (для проверки интерфейса)."""

import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from db import Database

APPS = [
    ("chrome.exe", "Google Chrome", True, [
        "Jira - Мои задачи", "Google Таблицы — Отчёт Q4",
        "GitHub — pull requests", "YouTube", "Почта — Outlook",
        "Документация PySide6", "Stack Overflow",
    ]),
    ("Code.exe", "Visual Studio Code", False, [
        "tracker.py — time_tracker", "main.py — time_tracker",
        "settings.json", "README.md",
    ]),
    ("WINWORD.EXE", "Microsoft Word", False, [
        "Договор_2026.docx", "ТЗ_модуль_отчётов.docx",
    ]),
    ("EXCEL.EXE", "Microsoft Excel", False, [
        "Бюджет.xlsx", "План_на_месяц.xlsx",
    ]),
    ("Telegram.exe", "Telegram", False, ["Telegram", "Рабочий чат"]),
    ("explorer.exe", "Проводник", False, ["Downloads", "Documents", "Проект"]),
]

# Адреса для вкладок демо-браузера: без них отчёт не покажет ссылки.
URLS = {
    "Jira - Мои задачи": "https://perx.atlassian.net/jira/your-work",
    "Google Таблицы — Отчёт Q4": "https://docs.google.com/spreadsheets/d/1Q4",
    "GitHub — pull requests": "https://github.com/perx/time_tracker/pulls",
    "YouTube": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
    "Почта — Outlook": "https://outlook.office.com/mail/inbox",
    "Документация PySide6": "https://doc.qt.io/qtforpython-6/",
    "Stack Overflow": "https://stackoverflow.com/questions/tagged/pyside6",
}

# Главные заголовки (h1) тех же страниц: их отчёт показывает под названием вкладки.
HEADINGS = {
    "Jira - Мои задачи": "Ваша работа",
    "Google Таблицы — Отчёт Q4": "Отчёт Q4",
    "GitHub — pull requests": "Pull requests",
    "YouTube": "Rick Astley - Never Gonna Give You Up",
    "Почта — Outlook": "Входящие",
    "Документация PySide6": "Qt for Python",
    "Stack Overflow": "Newest 'pyside6' Questions",
}


def fill(db: Database, days: int = 35, seed: int = 7) -> None:
    random.seed(seed)
    now = datetime.now()
    for back in range(days):
        day = (now - timedelta(days=back)).replace(hour=9, minute=0, second=0,
                                                   microsecond=0)
        if day.weekday() >= 5 and random.random() < 0.6:
            continue
        cursor = day
        end_of_day = day.replace(hour=19)
        while cursor < end_of_day:
            proc, app, is_browser, titles = random.choice(APPS)
            title = random.choice(titles)
            start = cursor
            end = min(cursor + timedelta(seconds=random.randint(3, 45) * 60), end_of_day)
            tab = title if is_browser else ""
            url = URLS.get(title, "") if is_browser else ""
            heading = HEADINGS.get(title, "") if is_browser else ""
            db.add_event(start.timestamp(), "tab" if is_browser else "open", 0,
                         proc, app, title, is_browser, tab, url, heading)
            session_id = db.add_session("focus", start.timestamp(), 0, proc, app,
                                        title, is_browser, tab, url, heading)
            db.touch(session_id, end.timestamp())
            session_id = db.add_session("open", start.timestamp(), 0, proc, app,
                                        title, is_browser, tab, url, heading)
            db.touch(session_id, end.timestamp())
            cursor = end + timedelta(minutes=random.randint(1, 12))


if __name__ == "__main__":
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("demo.db")
    if path.exists():
        path.unlink()
    database = Database(path)
    fill(database)
    print("готово:", path, path.stat().st_size, "байт")
