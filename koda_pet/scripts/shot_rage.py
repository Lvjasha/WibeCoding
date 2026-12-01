"""Счётчик простоя и страшная мордочка: снимок живого окна."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["KODA_PET_HOME"] = str(ROOT / "data_shot_rage")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.stdout.reconfigure(encoding="utf-8")

from PySide6.QtWidgets import QApplication

from koda_pet.config import SCENE_H, SCENE_W
from koda_pet.pet_window import PetWindow
from koda_pet.settings import Settings
from koda_pet.species import stage_for_level
from koda_pet.state import PetState


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    _ = app
    settings = Settings()
    state = PetState()
    win = PetWindow(settings, state)
    win.set_scale(1.0)
    win.resize(SCENE_W, SCENE_H)

    shots = ROOT / "shots"
    shots.mkdir(exist_ok=True)

    # 1. Простой идёт 12 секунд, стук уже был.
    win.start_rage_clock()
    win.set_mood_override("knocking", 30.0)
    win.knock(3.0)
    for _ in range(12 * 12):
        win._tick()
    win.grab().save(str(shots / "rage_12s.png"))
    print("saved rage_12s.png")

    # 2. Долгий простой: 3 минуты 20 секунд.
    for _ in range((3 * 60 + 8) * 12):
        win._tick()
    win.knock(3.0)
    win.grab().save(str(shots / "rage_3m.png"))
    print("saved rage_3m.png")

    # 3. Больше часа.
    for _ in range(58 * 60 * 12):
        win._tick()
    win.grab().save(str(shots / "rage_1h.png"))
    print("saved rage_1h.png")

    # 4. Пользователь вернулся — счётчик исчез.
    win.stop_rage_clock()
    win.set_mood_override(None, 0.0)
    win.grab().save(str(shots / "rage_off.png"))
    print("saved rage_off.png")
    return 0


if __name__ == "__main__":
    sys.exit(main())
