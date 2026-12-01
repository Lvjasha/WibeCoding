"""Точка входа: один экземпляр, трей и питомец на экране."""

from __future__ import annotations

import ctypes
import logging
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

try:
    from koda_pet.app import run  # noqa: E402
except ImportError as exc:  # PySide6 не установлен — объясняем, что сделать
    hint = (
        "Не удалось запустить питомца: %s\n\n"
        "Установите зависимости командой:\n"
        "    pip install -r requirements.txt\n\n"
        "или запустите setup.bat из папки с питомцем." % exc
    )
    try:
        print(hint, file=sys.stderr)
    except (OSError, AttributeError, ValueError):
        import ctypes

        try:
            ctypes.windll.user32.MessageBoxW(None, hint, "Koda", 0x10)
        except OSError:
            pass
    raise SystemExit(1)

log = logging.getLogger(__name__)

MUTEX_NAME = "KodaPet.SingleInstance.v1"
ERROR_ALREADY_EXISTS = 183


def acquire_single_instance() -> tuple[bool, int | None]:
    """Создаёт именованный мьютекс; второй экземпляр просто выходит."""
    if sys.platform != "win32":
        return True, None
    try:
        handle = ctypes.windll.kernel32.CreateMutexW(None, False, MUTEX_NAME)
        if not handle:
            return True, None
        if ctypes.windll.kernel32.GetLastError() == ERROR_ALREADY_EXISTS:
            return False, handle
        return True, handle
    except OSError:
        return True, None


def main() -> int:
    ok, handle = acquire_single_instance()
    if not ok:
        try:
            ctypes.windll.user32.MessageBoxW(
                None,
                "Питомец Koda уже запущен.\nНайдите его в системном трее.",
                "Koda",
                0x40,
            )
        except OSError:
            pass
        return 0
    try:
        return run()
    except Exception:  # noqa: BLE001
        logging.exception("Критическая ошибка")
        raise
    finally:
        if handle:
            try:
                ctypes.windll.kernel32.CloseHandle(handle)
            except OSError:
                pass


if __name__ == "__main__":
    sys.exit(main())
