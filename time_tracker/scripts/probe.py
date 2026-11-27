"""Проверка сбора данных WinAPI без GUI."""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import winapi

t0 = time.time()
windows = winapi.visible_windows()
print(f"окон найдено: {len(windows)} за {time.time() - t0:.2f} c")
for info in windows[:15]:
    print(f"  {info.app:28s} | proc={info.proc:18s} | browser={info.is_browser} "
          f"| tab='{info.tab}' | title='{info.title[:60]}'")

fg = winapi.foreground_window()
print("в фокусе:", fg.app if fg else None, "|", fg.label if fg else None)
print("простой, с:", round(winapi.idle_seconds(), 1))
