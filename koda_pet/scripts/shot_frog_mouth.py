"""Крупные кадры лягушки: проверка ширины и высоты рта."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("KODA_PET_HOME", str(ROOT / "data_test"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRectF  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from koda_pet.render import PetRenderer, RenderOptions  # noqa: E402
from koda_pet.species import SPECIES, STAGES  # noqa: E402

OUT = ROOT / "shots"
MOODS = ("content", "happy", "dancing", "eating", "sleeping", "sad", "angry")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication(sys.argv)
    _ = app
    cell = 300
    image = QImage(cell * len(MOODS), cell, QImage.Format_ARGB32)
    image.fill(QColor("#dfe4ec"))
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing, True)
    for i, mood in enumerate(MOODS):
        box = QRectF(i * cell + 10, 10, cell - 20, cell - 20)
        PetRenderer().draw(painter, box, SPECIES["frog"],
                           RenderOptions(mood=mood, stage=STAGES[2], t=0.9))
    painter.end()
    path = OUT / "frog_mouth.png"
    image.save(str(path))
    print("saved", path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
