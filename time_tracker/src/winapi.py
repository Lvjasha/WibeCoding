"""Обёртки над WinAPI: окна, процессы, активность пользователя.

Никаких сторонних зависимостей, кроме pywin32 (имена программ) и psutil —
запасной путь для процессов, к которым нет доступа через WinAPI.
"""

from __future__ import annotations

import ctypes
import os
import re
from ctypes import wintypes
from dataclasses import dataclass

import win32api

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)

_GWL_EXSTYLE = -20
_WS_EX_TOOLWINDOW = 0x00000080
_DWMWA_CLOAKED = 14
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

_ENUM_PROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


class _LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


user32.EnumWindows.argtypes = (_ENUM_PROC, wintypes.LPARAM)
user32.EnumWindows.restype = wintypes.BOOL
user32.IsWindowVisible.argtypes = (wintypes.HWND,)
user32.IsWindowVisible.restype = wintypes.BOOL
user32.GetWindowTextLengthW.argtypes = (wintypes.HWND,)
user32.GetWindowTextLengthW.restype = ctypes.c_int
user32.GetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
user32.GetWindowTextW.restype = ctypes.c_int
user32.GetClassNameW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
user32.GetClassNameW.restype = ctypes.c_int
user32.GetWindowLongW.argtypes = (wintypes.HWND, ctypes.c_int)
user32.GetWindowLongW.restype = ctypes.c_long
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetShellWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.GetWindowRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
user32.GetWindowRect.restype = wintypes.BOOL
user32.GetLastInputInfo.argtypes = (ctypes.POINTER(_LASTINPUTINFO),)
user32.GetLastInputInfo.restype = wintypes.BOOL
kernel32.GetTickCount.restype = wintypes.DWORD
kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = (
    wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD))
kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
dwmapi.DwmGetWindowAttribute.argtypes = (
    wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD)

# --------------------------------------------------------------- браузеры
BROWSERS: dict[str, tuple[str, tuple[str, ...]]] = {
    "chrome.exe": ("Google Chrome", ("Google Chrome", "Chrome")),
    "msedge.exe": ("Microsoft Edge", ("Microsoft Edge", "Edge")),
    "firefox.exe": ("Mozilla Firefox", ("Mozilla Firefox Private Browsing",
                                        "Mozilla Firefox", "Firefox")),
    "opera.exe": ("Opera", ("Opera",)),
    "opera_gx.exe": ("Opera GX", ("Opera GX", "Opera")),
    "brave.exe": ("Brave", ("Brave",)),
    "vivaldi.exe": ("Vivaldi", ("Vivaldi",)),
    "browser.exe": ("Яндекс Браузер", ("Яндекс Браузер", "Yandex")),
    "yandex.exe": ("Яндекс Браузер", ("Яндекс Браузер", "Yandex")),
    "chromium.exe": ("Chromium", ("Chromium",)),
    "arc.exe": ("Arc", ("Arc",)),
    "iexplore.exe": ("Internet Explorer", ("Internet Explorer",)),
}

_FRIENDLY = {
    "code.exe": "Visual Studio Code",
    "code - insiders.exe": "Visual Studio Code",
    "winword.exe": "Microsoft Word",
    "excel.exe": "Microsoft Excel",
    "powerpnt.exe": "Microsoft PowerPoint",
    "outlook.exe": "Microsoft Outlook",
    "onenote.exe": "Microsoft OneNote",
    "telegram.exe": "Telegram",
    "discord.exe": "Discord",
    "explorer.exe": "Проводник",
    "windowsterminal.exe": "Windows Terminal",
    "openconsole.exe": "Консоль",
    "notepad.exe": "Блокнот",
    "notepad++.exe": "Notepad++",
    "mspaint.exe": "Paint",
    "photoshop.exe": "Adobe Photoshop",
    "illustrator.exe": "Adobe Illustrator",
    "figma.exe": "Figma",
    "idea64.exe": "IntelliJ IDEA",
    "pycharm64.exe": "PyCharm",
    "webstorm64.exe": "WebStorm",
    "python.exe": "Python",
    "pythonw.exe": "Python",
    "cmd.exe": "Командная строка",
    "powershell.exe": "PowerShell",
    "pwsh.exe": "PowerShell",
    "1cv8.exe": "1С:Предприятие",
    "1cv8c.exe": "1С:Предприятие",
    "ms-teams.exe": "Microsoft Teams",
    "teams.exe": "Microsoft Teams",
    "slack.exe": "Slack",
    "zoom.exe": "Zoom",
    "skype.exe": "Skype",
    "vlc.exe": "VLC",
    "spotify.exe": "Spotify",
    "acrobat.exe": "Adobe Acrobat",
    "acrord32.exe": "Adobe Reader",
    "winrar.exe": "WinRAR",
    "7zfm.exe": "7-Zip",
    "systemsettings.exe": "Параметры",
    "applicationframehost.exe": "Приложение Windows",
    "time_tracker.exe": "Учёт времени",
    "pythonw.exe": "Python",
}

_SKIP_TITLES = {
    "", "program manager", "windows input experience", "msctfime ui",
    "default ime", "nvsphelperui", "программа",
}
_SKIP_CLASSES = {
    "progman", "shell_traywnd", "workerw", "ime", "msctfime ui",
    "gdi+ hook window class", "tasklistthumnailclass",
}

_SEPS = (" - ", " — ", " – ")
_PROFILE_RE = re.compile(
    r"^(personal|work|school|default|profile\s*\d+|профиль\s*\d*|работа|учёба|личный)$",
    re.IGNORECASE,
)
_MORE_TABS_RE = re.compile(
    r"\s*(?:and|и)\s+\d+\s+(?:more\s+tabs?|ещё\s+\d*\s*вклад\w*)\s*$",
    re.IGNORECASE,
)
# Таймкоды и проценты в заголовках плееров меняются каждую секунду — их и
# нормализуем, чтобы окно не считалось «новым» на каждом опросе.
_TIMECODE_RE = re.compile(r"\b\d{1,2}:\d{2}(?::\d{2})?\b")
_PERCENT_RE = re.compile(r"\b\d{1,3}\s?%")


@dataclass(frozen=True)
class WindowInfo:
    """Снимок окна верхнего уровня."""

    hwnd: int
    pid: int
    proc: str
    app: str
    title: str
    tab: str
    is_browser: bool

    @property
    def label(self) -> str:
        """Для браузера — вкладка, для остальных — заголовок окна."""
        return self.tab or self.title


# ------------------------------------------------------------------ кеши
_pid_cache: dict[int, tuple[str, str]] = {}
_app_cache: dict[str, str] = {}


def _proc_info(pid: int) -> tuple[str, str]:
    """Возвращает (имя процесса, путь к exe)."""
    cached = _pid_cache.get(pid)
    if cached:
        return cached
    if len(_pid_cache) > 600:
        _pid_cache.clear()

    name, path = "", ""
    handle = kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if handle:
        try:
            size = wintypes.DWORD(1024)
            buf = ctypes.create_unicode_buffer(size.value)
            if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                path = buf.value
                name = os.path.basename(path)
        finally:
            kernel32.CloseHandle(handle)

    if not name:
        try:
            import psutil
            proc = psutil.Process(pid)
            name = proc.name()
            path = path or proc.exe()
        except Exception:
            name = ""

    result = (name, path)
    _pid_cache[pid] = result
    return result


def _file_description(path: str) -> str:
    if not path:
        return ""
    try:
        translations = win32api.GetFileVersionInfo(path, "\\VarFileInfo\\Translation")
        lang, codepage = translations[0]
        key = f"\\StringFileInfo\\{lang:04x}{codepage:04x}\\FileDescription"
        value = win32api.GetFileVersionInfo(path, key)
        return str(value).strip()
    except Exception:
        return ""


def app_display_name(proc: str, path: str = "") -> str:
    """Человеческое имя программы: «Google Chrome», «Microsoft Word», …"""
    key = proc.lower()
    if key in _app_cache:
        return _app_cache[key]

    if key in BROWSERS:
        name = BROWSERS[key][0]
    else:
        name = _file_description(path) or _FRIENDLY.get(key) or ""
        if not name:
            stem = os.path.splitext(proc)[0]
            name = stem.replace("_", " ").strip() or "Неизвестная программа"
            name = name[:1].upper() + name[1:]

    _app_cache[key] = name
    return name


def _strip_browser_suffix(title: str, proc: str) -> tuple[str, bool]:
    """Отделяет название вкладки от названия браузера в заголовке окна."""
    entry = BROWSERS.get(proc.lower())
    if not entry:
        return title, False

    for suffix in entry[1]:
        for sep in _SEPS:
            marker = f"{sep}{suffix}"
            if title.lower().endswith(marker.lower()):
                rest = title[: -len(marker)].strip()
                if not rest:
                    return "", True
                # «Заголовок - Профиль 1» — отрезаем имя профиля
                for sep2 in _SEPS:
                    head, _, tail = rest.rpartition(sep2)
                    if head and _PROFILE_RE.match(tail.strip()):
                        rest = head.strip()
                        break
                rest = _MORE_TABS_RE.sub("", rest).strip()
                return rest, True
    return title, True


def _is_cloaked(hwnd: int) -> bool:
    cloaked = ctypes.c_int(0)
    try:
        dwmapi.DwmGetWindowAttribute(
            hwnd, _DWMWA_CLOAKED, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
    except Exception:
        return False
    return bool(cloaked.value)


def _window_info(hwnd: int) -> WindowInfo | None:
    length = user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return None
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    title = " ".join(buf.value.split())
    if not title or title.lower() in _SKIP_TITLES:
        return None

    cls_buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, cls_buf, 256)
    if cls_buf.value.lower() in _SKIP_CLASSES:
        return None

    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not pid.value or pid.value == os.getpid():
        return None

    proc, path = _proc_info(pid.value)
    if not proc:
        return None

    tab, is_browser = _strip_browser_suffix(title, proc)
    return WindowInfo(
        hwnd=int(hwnd),
        pid=int(pid.value),
        proc=proc,
        app=app_display_name(proc, path),
        title=title,
        tab=tab if is_browser else "",
        is_browser=is_browser,
    )


def _window_area(hwnd: int) -> tuple[int, int]:
    rect = wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return (0, 0)
    return (max(0, rect.right - rect.left), max(0, rect.bottom - rect.top))


def visible_windows() -> list[WindowInfo]:
    """Все видимые окна верхнего уровня с заголовком."""
    shell = user32.GetShellWindow()
    result: list[WindowInfo] = []

    def _cb(hwnd, _lparam):
        if hwnd == shell:
            return True
        if not user32.IsWindowVisible(hwnd):
            return True
        exstyle = user32.GetWindowLongW(hwnd, _GWL_EXSTYLE)
        if exstyle & _WS_EX_TOOLWINDOW:
            return True
        if _is_cloaked(hwnd):
            return True
        width, height = _window_area(hwnd)
        if width < 90 or height < 50:
            return True
        info = _window_info(hwnd)
        if info is not None:
            result.append(info)
        return True

    user32.EnumWindows(_ENUM_PROC(_cb), 0)
    return result


def foreground_window() -> WindowInfo | None:
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None
    if not user32.IsWindowVisible(hwnd):
        return None
    return _window_info(hwnd)


def foreground_pid() -> int:
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return 0
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value)


def idle_seconds() -> float:
    """Сколько секунд прошло с последнего ввода (мышь/клавиатура)."""
    info = _LASTINPUTINFO()
    info.cbSize = ctypes.sizeof(info)
    if not user32.GetLastInputInfo(ctypes.byref(info)):
        return 0.0
    now = kernel32.GetTickCount()
    diff = (now - info.dwTime) & 0xFFFFFFFF
    return diff / 1000.0


def title_signature(title: str) -> str:
    """Заголовок без «живых» цифр: отсекает таймкоды плееров и проценты прогресса.

    Именно по этой строке решается, то же окно перед нами или новое, поэтому
    «YouTube — 0:12:34» и «YouTube — 0:12:35» должны совпадать.
    """
    normalized = _TIMECODE_RE.sub("#", title)
    normalized = _PERCENT_RE.sub("#%", normalized)
    return normalized.strip()


def tab_signature(tab: str) -> str:
    """Название вкладки без изменчивых счётчиков («(3) Почта» → «Почта»)."""
    return title_signature(re.sub(r"^\(\d+\)\s*", "", tab))
