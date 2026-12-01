"""Все виды в настроении knocking: проверить, у всех ли страшная мордочка."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("KODA_PET_HOME", str(ROOT / "data_test"))

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter
from PySide6.QtWidgets import QApplication

from koda_pet.render import PetRenderer, RenderOptions
from koda_pet.species import SPECIES, STAGES

OUT = ROOT / "shots"
KEYS = ("cat", "fox", "dragon", "frog", "meerkat", "lion")


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    _ = app
    OUT.mkdir(exist_ok=True)
    cw, ch, cols = 240, 280, 3
    rows = (len(KEYS) + cols - 1) // cols
    image = QImage(cols * cw, rows * ch, QImage.Format_ARGB32)
    image.fill(QColor("#dfe4ec"))
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing, True)
    for i, key in enumerate(KEYS):
        x = (i % cols) * cw
        y = (i // cols) * ch
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#f2f4f8"))
        p.drawRoundedRect(x + 4, y + 4, cw - 8, ch - 8, 10, 10)
        f = QFont("Segoe UI")
        f.setPixelSize(12)
        p.setFont(f)
        p.setPen(QColor("#66708a"))
        p.drawText(x + 10, y + 20, f"{key} · knocking")
        PetRenderer().draw(p, QRectF(x + 8, y + 26, cw - 16, ch - 34),
                           SPECIES[key], RenderOptions(mood="knocking", stage=STAGES[2], t=1.1))
    p.end()
    image.save(str(OUT / "knock_all.png"))
    print("saved knock_all.png")
    return 0


if __name__ == "__main__":
    sys.exit(main())
