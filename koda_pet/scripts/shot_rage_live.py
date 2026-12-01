"""Счётчик простоя в настоящем окне (не offscreen): проверка шрифта."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["KODA_PET_HOME"] = str(ROOT / "data_shot_rage")
sys.stdout.reconfigure(encoding="utf-8")

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from koda_pet.config import SCENE_H, SCENE_W
from koda_pet.pet_window import PetWindow
from koda_pet.settings import Settings
from koda_pet.state import PetState


def main() -> int:
    app = QApplication(sys.argv)
    settings = Settings()
    state = PetState()
    win = PetWindow(settings, state)
    win.set_scale(1.0)
    win.resize(SCENE_W, SCENE_H)
    win.move(120, 120)
    win.show()

    win.start_rage_clock()
    win.set_mood_override("knocking", 60.0)
    win.knock(4.0)
    shots = ROOT / "shots"

    def grab_12s() -> None:
        win.grab().save(str(shots / "rage_live_12s.png"))
        print("saved rage_live_12s.png")

    def grab_3m() -> None:
        win.grab().save(str(shots / "rage_live_3m.png"))
        print("saved rage_live_3m.png")
        app.quit()

    QTimer.singleShot(12000, grab_12s)
    QTimer.singleShot(32000, grab_3m)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
