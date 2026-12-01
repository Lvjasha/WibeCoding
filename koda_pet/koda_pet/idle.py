"""Простой системы: сколько секунд пользователь не трогал мышь и клавиатуру."""

from __future__ import annotations

import ctypes
import sys
import time
from ctypes import wintypes


class _LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


class IdleMonitor:
    """Кроссплатформенная заглушка: на Windows использует GetLastInputInfo."""

    def __init__(self) -> None:
        self._available = sys.platform == "win32"
        self._user32 = None
        self._kernel32 = None
        if self._available:
            try:
                self._user32 = ctypes.WinDLL("user32", use_last_error=True)
                self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
                self._user32.GetLastInputInfo.argtypes = [ctypes.POINTER(_LASTINPUTINFO)]
                self._user32.GetLastInputInfo.restype = wintypes.BOOL
                self._kernel32.GetTickCount.restype = wintypes.DWORD
            except OSError:
                self._available = False

    @property
    def available(self) -> bool:
        return self._available

    def idle_seconds(self) -> float:
        if not self._available:
            return 0.0
        info = _LASTINPUTINFO()
        info.cbSize = ctypes.sizeof(_LASTINPUTINFO)
        if not self._user32.GetLastInputInfo(ctypes.byref(info)):
            return 0.0
        now = self._kernel32.GetTickCount()
        # Счётчик тиков 32-битный и переполняется примерно раз в 49 дней.
        delta = (int(now) - int(info.dwTime)) & 0xFFFFFFFF
        return delta / 1000.0


class FakeIdleMonitor:
    """Для тестов: простой задаётся вручную."""

    def __init__(self, seconds: float = 0.0) -> None:
        self.seconds = seconds

    @property
    def available(self) -> bool:
        return True

    def idle_seconds(self) -> float:
        return self.seconds


def system_uptime_seconds() -> float:
    if sys.platform != "win32":
        return time.monotonic()
    try:
        return ctypes.WinDLL("kernel32").GetTickCount64() / 1000.0
    except OSError:
        return time.monotonic()
