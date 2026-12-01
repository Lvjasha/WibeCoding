"""Скриншоты сцены питомца для проверки отрисовки без запуска трея."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("KODA_PET_HOME", str(ROOT / "data_test"))

from PySide6.QtCore import QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QFont, QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from koda_pet.config import SCENE_H, SCENE_W  # noqa: E402
from koda_pet.render import PetRenderer, RenderOptions  # noqa: E402
from koda_pet.species import MOODS, SPECIES, STAGES  # noqa: E402

OUT = ROOT / "shots"
ALL_KEYS = ("cat", "fox", "dragon", "frog", "meerkat", "lion")
ANIM_MOODS = ("dancing", "ball", "punished", "working", "walking", "jumping", "sick", "eating",
              "knocking", "sleeping")


def cell(painter: QPainter, species, stage, mood: str, x: int, y: int, w: int, h: int,
         t: float = 0.9, caption: str | None = None) -> None:
    painter.save()
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor("#f2f4f8"))
    painter.drawRoundedRect(x, y, w, h, 10, 10)
    painter.setPen(QColor("#66708a"))
    font = QFont("Segoe UI")
    font.setPixelSize(11)
    painter.setFont(font)
    painter.drawText(x + 6, y + 16, caption or f"{mood} · {stage.title}")
    PetRenderer().draw(painter, QRectF(x + 6, y + 18, w - 12, h - 22), species,
                       RenderOptions(mood=mood, stage=stage, t=t))
    painter.restore()


def grid(path: Path, items, cols: int, cell_w: int, cell_h: int) -> None:
    rows = (len(items) + cols - 1) // cols
    image = QImage(cols * cell_w, rows * cell_h, QImage.Format_ARGB32)
    image.fill(QColor("#dfe4ec"))
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing, True)
    for index, (species, stage, mood, t, caption) in enumerate(items):
        x = (index % cols) * cell_w
        y = (index // cols) * cell_h
        cell(painter, species, stage, mood, x + 4, y + 4, cell_w - 8, cell_h - 8, t, caption)
    painter.end()
    image.save(str(path))
    print("saved", path.name)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication(sys.argv)
    _ = app

    # 1. Все настроения, взрослая стадия.
    items = [(SPECIES["cat"], STAGES[2], mood, 0.9, mood) for mood in MOODS]
    grid(OUT / "moods.png", items, 5, 200, 230)

    # 2. Все виды на всех стадиях: видно разницу малыш/подросток/взрослый/старый.
    items = []
    for key in ALL_KEYS:
        for stage in STAGES:
            items.append((SPECIES[key], stage, "happy", 0.9, f"{key} · {stage.title}"))
    grid(OUT / "species_stages.png", items, 4, 250, 270)

    # 3. Анимации: каждый вид в своём движении.
    items = []
    for mood in ANIM_MOODS:
        for key in ALL_KEYS:
            items.append((SPECIES[key], STAGES[2], mood, 1.7, f"{key} · {mood}"))
    grid(OUT / "animations.png", items, 6, 220, 240)

    # 4. Рост: один вид через все стадии подряд.
    items = []
    for key in ("cat", "frog", "lion"):
        for stage in STAGES:
            items.append((SPECIES[key], stage, "content", 0.9, f"{key} · {stage.title}"))
    grid(OUT / "growth.png", items, 4, 250, 270)

    # 5. Сцена в масштабе окна.
    image = QImage(SCENE_W, SCENE_H, QImage.Format_ARGB32)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing, True)
    PetRenderer().draw(painter, QRectF(26, 52, SCENE_W - 52, SCENE_H - 98), SPECIES["fox"],
                       RenderOptions(mood="happy", stage=STAGES[1], t=0.4))
    painter.end()
    image.save(str(OUT / "scene.png"))
    print("saved to", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
