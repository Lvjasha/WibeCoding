"""Проверка выхода из дедлока: старт с hunger=0, energy=0, hygiene=0."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(r"D:\WibeCoding\koda_pet_work")
sys.path.insert(0, str(ROOT))
os.environ["KODA_PET_HOME"] = str(ROOT / "data_deadlock")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.stdout.reconfigure(encoding="utf-8")

from PySide6.QtWidgets import QApplication

from koda_pet import engine as E
from koda_pet.app import KodaApp


class FakeTime:
    def __init__(self) -> None:
        self.now = 1000.0

    def monotonic(self) -> float:
        return self.now

    def time(self) -> float:
        return 1_700_000_000.0 + self.now

    def localtime(self, seconds=None):
        import time as real
        return real.localtime(seconds)


def run(start_hunger, start_energy, start_hygiene, minutes=180):
    app = QApplication.instance() or QApplication(sys.argv)
    fake = FakeTime()
    E.time = fake
    koda = KodaApp(app)
    ctrl = koda.controller
    cfg = koda.settings.schedule
    cfg.mode = "free"
    cfg.autonomy_min = 1
    koda.settings.ai_enabled = False
    ctrl.apply_settings(koda.settings.copy())

    koda.state.hunger = start_hunger
    koda.state.energy = start_energy
    koda.state.hygiene = start_hygiene
    koda.state.fun = 50.0
    koda.state.affection = 50.0
    koda.state.asleep = False

    changes = 0
    prev = "?"
    sleeps = 0
    eats = 0
    trace = []
    for i in range(1, minutes * 12 + 1):  # шаг 5 с
        fake.now = 1000.0 + i * 5.0
        ctrl._tick()
        if ctrl._activity != prev:
            changes += 1
            prev = ctrl._activity
            trace.append((i * 5 // 60, ctrl._activity))
        if ctrl._activity == "sleep":
            sleeps += 1
        if ctrl._activity == "eating":
            eats += 1

    res = (koda.state.hunger, koda.state.energy, koda.state.hygiene)
    print(f"старт H={start_hunger:5.1f} E={start_energy:5.1f} C={start_hygiene:5.1f} -> "
          f"финал H={res[0]:5.1f} E={res[1]:5.1f} C={res[2]:5.1f} | "
          f"смен={changes:3d} тиков_сна={sleeps:3d} тиков_еды={eats:3d}")
    print("   первые занятия:", trace[:8])
    ctrl.shutdown()
    return res


print("=== Тест дедлока сна и еды ===")
print()
print("1) Полный ноль (как в реальном баге):")
h, e, c = run(0.0, 0.0, 0.0)
ok1 = h > 40 and e > 40

print()
print("2) Только энергия на нуле:")
h2, e2, c2 = run(60.0, 0.0, 60.0)
ok2 = e2 > 40

print()
print("3) Только голод на нуле:")
h3, e3, c3 = run(0.0, 60.0, 60.0)
ok3 = h3 > 40

print()
print("ИТОГ:")
for name, ok in (("полный ноль", ok1), ("энергия=0", ok2), ("голод=0", ok3)):
    print(f"  {'OK  ' if ok else 'FAIL'} {name}")
sys.exit(0 if (ok1 and ok2 and ok3) else 1)
