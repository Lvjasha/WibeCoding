"""Глобальные горячие клавиши Windows (RegisterHotKey + native event filter).

Работают, даже когда окно свёрнуто в трей, поэтому запись можно остановить,
не прерывая работу в другом приложении.
"""

import ctypes
from ctypes import wintypes
from typing import Dict, List, Optional

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, Signal

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312

SPECIAL_KEYS = {
    "space": 0x20, "pgup": 0x21, "pgdn": 0x22, "end": 0x23, "home": 0x24,
    "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
    "insert": 0x2D, "delete": 0x2E, "print": 0x2A, "+": 0xBB, "-": 0xBD,
}


def parse_combo(text: str):
    """'Ctrl+Alt+R' -> (modifiers, vk). Возвращает (None, None) при ошибке."""
    if not text:
        return None, None
    mods = MOD_NOREPEAT
    vk = None
    for part in str(text).replace(" ", "").split("+"):
        key = part.lower()
        if key in ("ctrl", "control"):
            mods |= MOD_CONTROL
        elif key == "alt":
            mods |= MOD_ALT
        elif key in ("shift",):
            mods |= MOD_SHIFT
        elif key in ("win", "meta", "super"):
            mods |= MOD_WIN
        elif key.startswith("f") and key[1:].isdigit() and 1 <= int(key[1:]) <= 24:
            vk = 0x70 + int(key[1:]) - 1
        elif key in SPECIAL_KEYS:
            vk = SPECIAL_KEYS[key]
        elif len(key) == 1 and key.isalnum():
            vk = ord(key.upper())
        else:
            return None, None
    if vk is None:
        return None, None
    return mods, vk


class _HotkeyFilter(QAbstractNativeEventFilter):
    def __init__(self, ids: Dict[int, str], signal):
        super().__init__()
        self._ids = ids
        self._signal = signal

    def nativeEventFilter(self, event_type, message):
        """PySide6: (bool handled, int result). message - адрес MSG."""
        if event_type != b"windows_generic_MSG":
            return False, 0
        try:
            msg = wintypes.MSG.from_address(int(message))
        except Exception:
            return False, 0
        if msg.message == WM_HOTKEY:
            name = self._ids.get(int(msg.wParam))
            if name:
                self._signal.emit(name)
                return True, 0
        return False, 0


class HotkeyManager(QObject):
    """Регистрирует сочетания и emits triggered(name)."""

    triggered = Signal(str)

    def __init__(self, parent: Optional[QObject] = None):
        super().__init__(parent)
        self._user32 = ctypes.windll.user32
        self._ids: Dict[int, str] = {}
        self._next_id = 0xA000
        self._errors: List[str] = []
        self._filter = _HotkeyFilter(self._ids, self.triggered)
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance()
        if app is not None:
            app.installNativeEventFilter(self._filter)

    def register_all(self, mapping: Dict[str, str]) -> List[str]:
        """mapping: {'start': 'F9', ...}. Возвращает список ошибок."""
        self.unregister_all()
        for name, combo in mapping.items():
            mods, vk = parse_combo(combo)
            if vk is None:
                if combo:
                    self._errors.append(f"{name}: неверное сочетание «{combo}»")
                continue
            self._next_id += 1
            hid = self._next_id
            try:
                ok = self._user32.RegisterHotKey(None, hid, mods, vk)
            except Exception:
                ok = 0
            if ok:
                self._ids[hid] = name
            else:
                self._errors.append(f"{name}: «{combo}» уже занята другой программой")
        return list(self._errors)

    def unregister_all(self) -> None:
        for hid in list(self._ids):
            try:
                self._user32.UnregisterHotKey(None, hid)
            except Exception:
                pass
        self._ids.clear()
