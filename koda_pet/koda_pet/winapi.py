"""Небольшие обёртки WinAPI: сквозные клики и идентификатор приложения."""

from __future__ import annotations

import ctypes
import logging
import sys

log = logging.getLogger(__name__)

GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020


def set_click_through(hwnd: int, enabled: bool) -> bool:
    """Включает/выключает пропуск мыши сквозь окно, сохраняя прозрачность."""
    if sys.platform != "win32" or not hwnd:
        return False
    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.GetWindowLongW.restype = ctypes.c_long
        style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        if enabled:
            new_style = style | WS_EX_TRANSPARENT | WS_EX_LAYERED
        else:
            new_style = style & ~WS_EX_TRANSPARENT
        if new_style != style:
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, new_style)
        return True
    except OSError:
        log.debug("Не удалось изменить стиль окна", exc_info=True)
        return False


def set_app_id(app_id: str = "Koda.Pet") -> None:
    """Идентификатор для группировки в панели задач и трее."""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
    except OSError:
        pass
