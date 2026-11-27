"""Живая проверка: трекер пишет ссылки и h1 браузера в интервалы и события.

Настройки подменены простой заглушкой: проверка не должна трогать
пользовательский data/settings.json.
"""

import sys
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root / "src"))

from PySide6.QtWidgets import QApplication

from db import Database
from tracker import Tracker


class _MemorySettings:
    """Минимальный набор методов, которые нужны трекеру."""

    def __init__(self, **values):
        self._values = {"paused": False, "idle_threshold": 0, **values}

    def get(self, key, default=None):
        return self._values.get(key, default)

    def set(self, key, value):
        self._values[key] = value


app = QApplication([])

tmp = Path(tempfile.mkdtemp(prefix="tt-url-"))
db = Database(tmp / "tracker.db")
tracker = Tracker(db, _MemorySettings())
tracker.start()

# Даём трекеру несколько циклов: скан всех окон и опрос фокуса.
for _ in range(12):
    app.processEvents()
    time.sleep(0.9)

tracker.stop()
db.close()

db = Database(tmp / "tracker.db")
now = datetime.now().timestamp()
start = now - timedelta(hours=1).total_seconds()
end = now + 60

sessions = (db.sessions_between("focus", start, end)
            + db.sessions_between("open", start, end))
events = db.events_between(start, end)

browser_sessions = [s for s in sessions if s.is_browser]
browser_events = [e for e in events if e.is_browser]

print("sessions:", len(sessions), "browser:", len(browser_sessions))
print("events:", len(events), "browser:", len(browser_events))
for s in browser_sessions[:6]:
    print(f"  {s.kind:5} {s.tab[:30]!r:34} -> {s.url[:46]!r} | {s.heading[:30]!r}")
for e in browser_events[:6]:
    print(f"  event {e.kind:5} {e.tab[:30]!r:34} -> {e.url[:46]!r} | {e.heading[:30]!r}")

with_url = [s for s in browser_sessions if s.url]
with_heading = [s for s in browser_sessions if s.heading]
print("browser sessions with url:", len(with_url))
print("browser sessions with h1:", len(with_heading))
print("events with url:", len([e for e in browser_events if e.url]))
print("events with h1:", len([e for e in browser_events if e.heading]))

bad = [s.url for s in browser_sessions if s.url and "://" not in s.url]
print("bad urls:", bad[:3])
print("OK" if with_url or not browser_sessions else "URL не записались")
