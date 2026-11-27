"""Проверка uia.py: ссылка и h1 активной вкладки для каждого окна браузера."""

import sys
import time
from pathlib import Path

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root / "src"))

import uia
import winapi

print("uia available:", uia.available())
print("clean:", repr(uia.clean_text("  Заголовок\u00a0 с\tпробелами ")))
print("normalize:", uia.normalize_url("support.perx.ru/x"),
      "|", uia.normalize_url("https://a.b/c"),
      "|", uia.normalize_url("просто текст"),
      "|", uia.normalize_url(""))

windows = [w for w in winapi.visible_windows() if w.is_browser]
print("browser windows:", len(windows))
for info in windows:
    start = time.perf_counter()
    url = uia.browser_url(info.hwnd)
    url_ms = (time.perf_counter() - start) * 1000
    start = time.perf_counter()
    heading = uia.browser_heading(info.hwnd)
    head_ms = (time.perf_counter() - start) * 1000
    print("-" * 70)
    print(f"  tab: {info.tab[:56]!r}")
    print(f"  url ({url_ms:5.1f} ms): {url[:90]!r}")
    print(f"  h1  ({head_ms:5.1f} ms): {heading[:90]!r}")

if windows:
    print("-" * 70)
    for _ in range(3):
        start = time.perf_counter()
        url = uia.browser_url(windows[0].hwnd)
        heading = uia.browser_heading(windows[0].hwnd)
        print(f"  repeat {(time.perf_counter() - start) * 1000:6.1f} ms "
              f"-> {url[:50]!r} | {heading[:40]!r}")

print("non-browser hwnd:", uia.browser_url(0), "|", uia.browser_heading(0))
print("OK")
