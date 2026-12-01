"""Проверка логики: состояние, рост, таймер, простой и реакции без трея."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("KODA_PET_HOME", str(ROOT / "data_test"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from koda_pet.audio import SoundPlayer  # noqa: E402
from koda_pet.engine import PetController  # noqa: E402
from koda_pet.idle import FakeIdleMonitor  # noqa: E402
from koda_pet.pet_window import PetWindow  # noqa: E402
from koda_pet.settings import Settings  # noqa: E402
from koda_pet.species import SPECIES, STAGES, stage_for_level  # noqa: E402
from koda_pet.state import PetState, level_from_xp, xp_for_level  # noqa: E402

OUT = ROOT / "shots"
FAILS: list[str] = []


def check(name: str, condition: bool, extra: str = "") -> None:
    if condition:
        print(f"  OK  {name}")
    else:
        FAILS.append(name)
        print(f"  FAIL {name} {extra}")


def test_state() -> None:
    print("состояние и рост")
    state = PetState()
    check("стартовый уровень 1", state.level == 1, str(state.level))
    check("стартовая стадия baby", state.stage.key == "baby", state.stage.key)
    for _ in range(40):
        state.feed()
        state.play()
        state.pet()
    check("уровень растёт", state.level > 3, str(state.level))
    check("стадия сменилась", state.stage.key != "baby", state.stage.key)
    check("xp_for_level монотонен",
          all(xp_for_level(i) < xp_for_level(i + 1) for i in range(1, 20)))
    check("level_from_xp обратен", all(level_from_xp(xp_for_level(i)) == i for i in range(1, 15)))
    check("взрослая стадия на 8", stage_for_level(8).key == "adult", stage_for_level(8).key)

    hungry = PetState(hunger=5, energy=80, fun=80, hygiene=80, affection=80)
    check("голод определяется", hungry.mood() == "hungry", hungry.mood())
    check("предупреждение о голоде", hungry.need_warning() == "hungry", str(hungry.need_warning()))
    tired = PetState(hunger=80, energy=5, fun=80, hygiene=80, affection=80)
    check("сонливость", tired.mood() == "sleepy", tired.mood())
    dirty = PetState(hunger=80, energy=80, fun=80, hygiene=5, affection=80)
    check("грязь", dirty.mood() == "dirty", dirty.mood())
    happy = PetState(hunger=95, energy=95, fun=95, hygiene=95, affection=95)
    check("восторг", happy.mood() == "excited", happy.mood())

    sleeper = PetState(energy=20)
    sleeper.sleep()
    check("сон", sleeper.mood() == "sleeping", sleeper.mood())
    before = sleeper.energy
    sleeper.tick(5)
    check("энергия во сне растёт", sleeper.energy > before, f"{before}->{sleeper.energy}")

    saved = PetState(hunger=50)
    path = ROOT / "data_test" / "state_check.json"
    saved.save(path)
    loaded = PetState.load(path)
    check("состояние читается", abs(loaded.hunger - 50) < 1.0, str(loaded.hunger))

    offline = PetState(hunger=80, energy=80, fun=80, hygiene=80, affection=80)
    offline.save(path)
    import json
    raw = json.loads(path.read_text(encoding="utf-8"))
    raw["last_saved"] = time.time() - 3600
    path.write_text(json.dumps(raw), encoding="utf-8")
    loaded = PetState.load(path)
    check("офлайн-время учтено", loaded.hunger < 80, str(loaded.hunger))


def test_controller(app: QApplication) -> None:
    print("контроллер и таймер")
    settings = Settings(species="fox", sounds=False, idle_after_min=1, idle_countdown_sec=10)
    state = PetState(species="fox", hunger=40, energy=60, fun=40)
    window = PetWindow(settings, state)
    sounds = SoundPlayer(enabled=False)
    idle = FakeIdleMonitor(0.0)
    controller = PetController(settings, state, window, sounds, idle)
    window.show()

    check("настроение в окне", window.current_mood() in
          ("content", "happy", "bored", "hungry"), window.current_mood())
    hunger_before = state.hunger
    controller.feed()
    check("кормление повышает сытость", state.hunger > hunger_before,
          f"{hunger_before}->{state.hunger}")
    check("анимация еды", window.current_mood() == "eating", window.current_mood())

    energy_before = state.energy
    controller.play()
    check("игра тратит энергию", state.energy < energy_before, str(state.energy))

    affection_before = state.affection
    controller.pet()
    check("ласка повышает ласку", state.affection >= affection_before, str(state.affection))

    controller.start_countdown(2, "manual")
    check("таймер запущен", controller.countdown.active)
    check("значок таймера виден", window.timer_active)
    for _ in range(3):
        controller._update_countdown(1.0)
    check("таймер завершился", not controller.countdown.active)
    check("питомец стучит", window.knocking)
    check("настроение возмущения", window.current_mood() == "knocking", window.current_mood())

    controller.stop_countdown()
    check("остановка таймера", not controller.countdown.active)

    idle.seconds = 90
    controller._update_idle(0.5)
    check("простой запускает отсчёт", controller.countdown.active and
          controller.countdown.mode == "idle")
    idle.seconds = 0.0
    controller._update_idle(0.5)
    check("возврат отменяет отсчёт", not controller.countdown.active)

    controller.change_species("dragon")
    check("смена вида", settings.species == "dragon" and window.species.key == "dragon")
    controller.change_scale(1.4)
    check("масштаб окна", abs(window.scale - 1.4) < 0.01 and
          abs(window.width() - round(300 * 1.4)) <= 1, str(window.width()))

    controller.change_name("Барсик")
    check("имя", settings.name == "Барсик")

    # отрисовка окна в картинку
    OUT.mkdir(parents=True, exist_ok=True)
    controller.start_countdown(65, "manual")
    window.show_message("Проверка реплики и таймера", 30)
    window.resize(round(300 * 1.4), round(352 * 1.4))
    app.processEvents()
    image = window.grab().toImage()
    image.save(str(OUT / "window_timer.png"))
    check("окно отрисовано", not image.isNull() and image.width() > 100)

    window.clear_message()
    controller.stop_countdown()
    controller.state.sleep()
    window.refresh()
    app.processEvents()
    window.grab().toImage().save(str(OUT / "window_sleep.png"))

    window.close()
    controller.shutdown()


def test_species_all(app: QApplication) -> None:
    print("виды и стадии")
    from koda_pet.render import render_pixmap
    for key, species in SPECIES.items():
        for stage in STAGES:
            pixmap = render_pixmap(species, stage, "happy", 64)
            check(f"картинка {key}/{stage.key}", not pixmap.isNull())
    _ = app


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    test_state()
    test_species_all(app)
    test_controller(app)
    print()
    if FAILS:
        print("ПРОВАЛЕНО:", len(FAILS))
        for name in FAILS:
            print(" -", name)
        return 1
    print("все проверки прошли")
    return 0


if __name__ == "__main__":
    sys.exit(main())
