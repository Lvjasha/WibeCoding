"""Живой тест на рабочем столе: окно, прозрачность, меню и звуки.

Запуск: KODA_PET_GUI=1 python scripts/shot_live.py
Делает снимок экрана с питомцем и сохраняет в shots/live_desktop.png.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["KODA_PET_HOME"] = str(ROOT / "data_live")
os.environ["KODA_PET_NO_AUTOSTART"] = "1"
os.environ.pop("QT_QPA_PLATFORM", None)

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtGui import QScreen  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from koda_pet.app import KodaApp  # noqa: E402
from koda_pet.config import SCENE_H, SCENE_W  # noqa: E402

OUT = ROOT / "shots"


def shoot(app: QApplication, koda: KodaApp, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    app.processEvents()
    time.sleep(0.35)
    app.processEvents()
    screen = app.primaryScreen()
    assert isinstance(screen, QScreen)
    image = screen.grabWindow(0).toImage()
    path = OUT / name
    image.save(str(path))
    print("saved", path.name)


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    koda = KodaApp(app)
    koda.controller.start()
    koda.window.resize(round(SCENE_W * 1.3), round(SCENE_H * 1.3))
    koda.window.move(140, 140)
    koda.settings.pos = None

    def step1() -> None:
        koda.controller.feed()
        shoot(app, koda, "live_eating.png")

    def step2() -> None:
        koda.controller.stop_countdown()
        koda.controller.start_countdown(20, "manual")
        koda.window.show_message("Проверка реплики и значка таймера", 8)
        shoot(app, koda, "live_timer.png")

    def step3() -> None:
        koda.controller.stop_countdown()
        koda.controller.change_species("dragon")
        koda.controller.play()
        shoot(app, koda, "live_playing.png")

    def step4() -> None:
        koda.controller.change_species("cat")
        koda.controller.state.fun = 10
        koda.controller.state.hunger = 10
        koda.window.refresh()
        koda.controller._start_rage()
        shoot(app, koda, "live_knocking.png")

    def step5() -> None:
        koda.quit()

    QTimer.singleShot(1200, step1)
    QTimer.singleShot(3200, step2)
    QTimer.singleShot(5200, step3)
    QTimer.singleShot(7200, step4)
    QTimer.singleShot(9500, step5)
    app.exec()
    print("готово")
    return 0


if __name__ == "__main__":
    sys.exit(main())
