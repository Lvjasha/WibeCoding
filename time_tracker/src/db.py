"""Хранилище интервалов и событий открытия окон (SQLite)."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path

from config import db_path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    kind        TEXT NOT NULL DEFAULT 'open',   -- open | focus
    hwnd        INTEGER NOT NULL DEFAULT 0,
    start_ts    REAL NOT NULL,
    end_ts      REAL NOT NULL,
    proc        TEXT NOT NULL,
    app         TEXT NOT NULL,
    title       TEXT NOT NULL,
    is_browser  INTEGER NOT NULL DEFAULT 0,
    tab         TEXT NOT NULL DEFAULT '',
    url         TEXT NOT NULL DEFAULT '',       -- адрес вкладки браузера
    heading     TEXT NOT NULL DEFAULT ''        -- главный заголовок (h1) страницы
);
CREATE INDEX IF NOT EXISTS idx_sessions_start ON sessions(start_ts);
CREATE INDEX IF NOT EXISTS idx_sessions_kind ON sessions(kind);

CREATE TABLE IF NOT EXISTS events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          REAL NOT NULL,
    kind        TEXT NOT NULL DEFAULT 'open',   -- open | tab
    hwnd        INTEGER NOT NULL DEFAULT 0,
    proc        TEXT NOT NULL,
    app         TEXT NOT NULL,
    title       TEXT NOT NULL,
    is_browser  INTEGER NOT NULL DEFAULT 0,
    tab         TEXT NOT NULL DEFAULT '',
    url         TEXT NOT NULL DEFAULT '',       -- адрес вкладки браузера
    heading     TEXT NOT NULL DEFAULT ''        -- главный заголовок (h1) страницы
);
CREATE INDEX IF NOT EXISTS idx_events_ts ON events(ts);
"""

_CLIPPED = "SUM(MIN(end_ts, ?) - MAX(start_ts, ?))"
_IN_RANGE = "end_ts > ? AND start_ts < ?"


@dataclass(frozen=True)
class Session:
    id: int
    kind: str
    hwnd: int
    start_ts: float
    end_ts: float
    proc: str
    app: str
    title: str
    is_browser: bool
    tab: str
    url: str = ""
    heading: str = ""

    @property
    def duration(self) -> float:
        return max(0.0, self.end_ts - self.start_ts)

    @property
    def label(self) -> str:
        """Название вкладки для браузера, иначе — заголовок окна."""
        return self.tab or self.title


@dataclass(frozen=True)
class Event:
    id: int
    ts: float
    kind: str
    hwnd: int
    proc: str
    app: str
    title: str
    is_browser: bool
    tab: str
    url: str = ""
    heading: str = ""

    @property
    def label(self) -> str:
        return self.tab or self.title


class Database:
    """Тонкая обёртка над SQLite: одна сессия записи, много чтений."""

    def __init__(self, path: Path | None = None):
        self.path = Path(path or db_path())
        self._conn = sqlite3.connect(self.path)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_SCHEMA)
        self._migrate()
        self._conn.commit()

    def _migrate(self) -> None:
        """Дописывает колонки, появившиеся после первых версий схемы."""
        added = {"hwnd": "INTEGER NOT NULL DEFAULT 0", "url": "TEXT NOT NULL DEFAULT ''",
                 "heading": "TEXT NOT NULL DEFAULT ''"}
        for table in ("sessions", "events"):
            columns = {r["name"] for r in
                       self._conn.execute(f"PRAGMA table_info({table})").fetchall()}
            for name, decl in added.items():
                if name not in columns:
                    self._conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {decl}")

    def close(self) -> None:
        self._conn.close()

    # ------------------------------------------------------------ запись
    def add_session(self, kind: str, now: float, hwnd: int, proc: str, app: str,
                    title: str, is_browser: bool, tab: str, url: str = "",
                    heading: str = "") -> int:
        cur = self._conn.execute(
            "INSERT INTO sessions (kind, hwnd, start_ts, end_ts, proc, app, title, "
            "is_browser, tab, url, heading) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (kind, hwnd, now, now, proc, app, title, int(is_browser), tab, url, heading))
        self._conn.commit()
        return int(cur.lastrowid)

    def touch(self, session_id: int, end_ts: float) -> None:
        self._conn.execute(
            "UPDATE sessions SET end_ts = MAX(end_ts, ?) WHERE id = ?",
            (end_ts, session_id))
        self._conn.commit()

    def set_page(self, session_id: int, url: str, heading: str) -> None:
        """Дописывает адрес и заголовок страницы, если они стали известны позже."""
        self._conn.execute(
            "UPDATE sessions SET url = ?, heading = ? WHERE id = ? "
            "AND (url <> ? OR heading <> ?)",
            (url, heading, session_id, url, heading))
        self._conn.commit()

    def add_event(self, ts: float, kind: str, hwnd: int, proc: str, app: str,
                  title: str, is_browser: bool, tab: str, url: str = "",
                  heading: str = "") -> int:
        cur = self._conn.execute(
            "INSERT INTO events (ts, kind, hwnd, proc, app, title, is_browser, tab, url, "
            "heading) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (ts, kind, hwnd, proc, app, title, int(is_browser), tab, url, heading))
        self._conn.commit()
        return int(cur.lastrowid)

    def trim_future(self, now: float) -> None:
        """Обрезает интервалы, «уехавшие» в будущее (сбой питания, смена часов)."""
        self._conn.execute("UPDATE sessions SET end_ts = ? WHERE end_ts > ?", (now, now))
        self._conn.execute("DELETE FROM events WHERE ts > ?", (now,))
        self._conn.commit()

    def clear_all(self) -> None:
        self._conn.execute("DELETE FROM sessions")
        self._conn.execute("DELETE FROM events")
        self._conn.commit()

    def prune(self, before: float) -> None:
        self._conn.execute("DELETE FROM sessions WHERE end_ts < ?", (before,))
        self._conn.execute("DELETE FROM events WHERE ts < ?", (before,))
        self._conn.commit()

    # ------------------------------------------------------------- чтение
    def sessions_between(self, kind: str, start: float, end: float) -> list[Session]:
        rows = self._conn.execute(
            "SELECT id, kind, hwnd, start_ts, end_ts, proc, app, title, is_browser, tab, url, "
            "heading FROM sessions WHERE kind = ? AND end_ts > ? AND start_ts < ? "
            "ORDER BY start_ts",
            (kind, start, end)).fetchall()
        return [
            Session(r["id"], r["kind"], r["hwnd"], r["start_ts"], r["end_ts"], r["proc"],
                    r["app"], r["title"], bool(r["is_browser"]), r["tab"], r["url"],
                    r["heading"])
            for r in rows
        ]

    def events_between(self, start: float, end: float, limit: int = 4000) -> list[Event]:
        rows = self._conn.execute(
            "SELECT id, ts, kind, hwnd, proc, app, title, is_browser, tab, url, heading "
            "FROM events WHERE ts >= ? AND ts < ? ORDER BY ts DESC LIMIT ?",
            (start, end, limit)).fetchall()
        return [
            Event(r["id"], r["ts"], r["kind"], r["hwnd"], r["proc"], r["app"], r["title"],
                  bool(r["is_browser"]), r["tab"], r["url"], r["heading"])
            for r in rows
        ]

    def total(self, kind: str, start: float, end: float) -> float:
        row = self._conn.execute(
            f"SELECT {_CLIPPED} AS secs FROM sessions WHERE kind = ? AND {_IN_RANGE}",
            (end, start, kind, start, end)).fetchone()
        return float(row["secs"] or 0.0)

    def by_app(self, kind: str, start: float, end: float) -> list[tuple[str, float, int]]:
        rows = self._conn.execute(
            f"SELECT app, {_CLIPPED} AS secs, COUNT(*) AS cnt FROM sessions "
            f"WHERE kind = ? AND {_IN_RANGE} GROUP BY app ORDER BY secs DESC",
            (end, start, kind, start, end)).fetchall()
        return [(r["app"], float(r["secs"] or 0.0), int(r["cnt"])) for r in rows]

    def by_window(self, kind: str, start: float,
                  end: float) -> list[tuple[str, str, float, int, str, str, float]]:
        """Название, программа, время, интервалов, ссылка и h1 самой долгой страницы."""
        rows = self._conn.execute(
            "SELECT CASE WHEN is_browser = 1 AND tab <> '' THEN tab ELSE title END AS label, "
            "app, url, heading, MIN(start_ts) AS first_start, "
            f"{_CLIPPED} AS secs, COUNT(*) AS cnt FROM sessions "
            f"WHERE kind = ? AND {_IN_RANGE} GROUP BY label, app, url, heading",
            (end, start, kind, start, end)).fetchall()

        # Одна вкладка может открываться по разным адресам (переходы внутри
        # приложения): время складываем по названию, а ссылку и заголовок берём
        # у той страницы, где вкладка провела больше всего времени.
        merged: dict[tuple[str, str], list] = {}
        for r in rows:
            secs = float(r["secs"] or 0.0)
            bucket = merged.setdefault((r["label"], r["app"]), [0.0, 0, "", "", -1.0, None])
            bucket[0] += secs
            bucket[1] += int(r["cnt"])
            if (r["url"] or r["heading"]) and secs > bucket[4]:
                bucket[2], bucket[3], bucket[4] = r["url"] or "", r["heading"] or "", secs
            if r["first_start"] is not None and (bucket[5] is None
                    or r["first_start"] < bucket[5]):
                bucket[5] = r["first_start"]
        ordered = sorted(merged.items(), key=lambda item: item[1][0], reverse=True)
        return [(label, app, b[0], b[1], b[2], b[3], b[5]) for (label, app), b in ordered]

    def by_day(self, kind: str, start: float,
               end: float) -> list[tuple[str, float, str, str, str, str]]:
        """День, время, самая долгая программа, окно, ссылка и h1 этого окна."""
        rows = self._conn.execute(
            "SELECT date(start_ts, 'unixepoch', 'localtime') AS d, app, "
            "CASE WHEN is_browser = 1 AND tab <> '' THEN tab ELSE title END AS label, url, "
            f"heading, {_CLIPPED} AS secs FROM sessions WHERE kind = ? AND {_IN_RANGE} "
            "GROUP BY d, app, label, url, heading ORDER BY d DESC, secs DESC",
            (end, start, kind, start, end)).fetchall()
        days: dict[str, list] = {}
        for r in rows:
            bucket = days.setdefault(r["d"], [0.0, "", "", "", "", False, False])
            bucket[0] += float(r["secs"] or 0.0)
            # Строки уже отсортированы по времени: первые — самые долгие.
            if not bucket[5] and r["app"]:
                bucket[1], bucket[5] = r["app"], True
            if not bucket[6] and r["label"]:
                bucket[2], bucket[3], bucket[4], bucket[6] = (
                    r["label"], r["url"] or "", r["heading"] or "", True)
        return [(d, b[0], b[1], b[2], b[3], b[4]) for d, b in days.items()]
