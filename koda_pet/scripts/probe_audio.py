"""Диагностика звука: реально ли QSoundEffect играет knock.wav."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("KODA_PET_HOME", str(ROOT / "data_test"))

from PySide6.QtCore import QUrl
from PySide6.QtMultimedia import QSoundEffect
from PySide6.QtWidgets import QApplication

from koda_pet.sounds import ensure_sounds
from koda_pet.config import SOUND_DIR

app = QApplication.instance() or QApplication(sys.argv)
paths = ensure_sounds(SOUND_DIR)
print("файлы:", {k: (v.exists(), v.stat().st_size) for k, v in sorted(paths.items())})

for name in ("knock", "alert", "meow"):
    path = paths.get(name)
    if not path:
        print(name, "— нет файла")
        continue
    eff = QSoundEffect()
    eff.setSource(QUrl.fromLocalFile(str(path)))
    eff.setVolume(0.9)
    for _ in range(40):
        app.processEvents()
        if eff.status() == QSoundEffect.Ready:
            break
        time.sleep(0.05)
    print(name, "status", eff.status(), "loaded", eff.isLoaded())
    eff.play()
    played = False
    for _ in range(30):
        app.processEvents()
        time.sleep(0.05)
        if eff.isPlaying():
            played = True
    print(name, "isPlaying за 1.5с:", played)

import ctypes

winmm = ctypes.windll.winmm
for name in ("knock", "alert"):
    path = paths[name]
    SND_ASYNC = 0x0001
    SND_FILENAME = 0x00020000
    res = winmm.PlaySoundW(str(path), None, SND_ASYNC | SND_FILENAME)
    print("winmm PlaySound", name, "->", res)
    time.sleep(1.2)
    winmm.PlaySoundW(None, None, 0)
