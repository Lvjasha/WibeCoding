"""Скриншот вкладки «Голос» в окне настроек."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("KODA_PET_HOME", str(ROOT / "data_test"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QScrollArea  # noqa: E402

from koda_pet.audio import SoundPlayer  # noqa: E402
from koda_pet.engine import PetController  # noqa: E402
from koda_pet.idle import FakeIdleMonitor  # noqa: E402
from koda_pet.pet_window import PetWindow  # noqa: E402
from koda_pet.settings import Settings  # noqa: E402
from koda_pet.settings_window import SettingsWindow  # noqa: E402
from koda_pet.state import PetState  # noqa: E402

OUT = ROOT / "shots"


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    OUT.mkdir(parents=True, exist_ok=True)
    settings = Settings(species="cat")
    settings.ai_enabled = True
    settings.ai_model = "qwen2.5:1.5b"
    state = PetState(species="cat", xp=40)
    window = PetWindow(settings, state)
    controller = PetController(settings, state, window, SoundPlayer(enabled=False),
                               FakeIdleMonitor(0.0))
    dialog = SettingsWindow(controller)
    dialog.resize(760, 820)
    dialog.show()
    app.processEvents()

    index = [dialog.tabs.tabText(i) for i in range(dialog.tabs.count())].index("Голос")
    dialog.tabs.setCurrentIndex(index)
    for _ in range(6):
        app.processEvents()
    scroll = dialog.tabs.widget(index).findChild(QScrollArea)
    if scroll is not None:
        scroll.verticalScrollBar().setValue(0)
        app.processEvents()
    image = dialog.grab().toImage()
    target = OUT / "settings_ai.png"
    image.save(str(target))
    print("saved", target, image.width(), image.height())

    scroll = dialog.tabs.widget(index).findChild(QScrollArea)
    if scroll is not None:
        scroll.verticalScrollBar().setValue(scroll.verticalScrollBar().maximum())
        for _ in range(4):
            app.processEvents()
        image2 = dialog.grab().toImage()
        image2.save(str(OUT / "settings_ai_bottom.png"))
        print("saved bottom", image2.width(), image2.height())

    dialog.close()
    window.close()
    controller.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
