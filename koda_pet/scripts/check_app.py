"""Проверка запуска приложения: окно, трей, меню и выход."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["KODA_PET_HOME"] = str(ROOT / "data_test")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt, QTimer  # noqa: E402
from PySide6.QtWidgets import (QApplication, QMessageBox,  # noqa: E402
                               QSystemTrayIcon)

from koda_pet.app import KodaApp, app_icon  # noqa: E402
from koda_pet.species import SPECIES  # noqa: E402

# Диалоги подтверждения в тесте никто не нажмёт: отвечаем «да» автоматически.
QMessageBox.question = staticmethod(
    lambda *args, **kwargs: QMessageBox.Yes)

FAILS: list[str] = []


def check(name: str, condition: bool, extra: str = "") -> None:
    if condition:
        print(f"  OK  {name}")
    else:
        FAILS.append(name)
        print(f"  FAIL {name} {extra}")


def main() -> int:
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    offscreen = app.platformName() == "offscreen"
    if QSystemTrayIcon.isSystemTrayAvailable():
        print("  OK  трей доступен")
    elif offscreen:
        print("  --  трей недоступен в offscreen (не считается ошибкой)")
    else:
        FAILS.append("трей доступен")
        print("  FAIL трей недоступен")
    koda = KodaApp(app)
    app.processEvents()
    check("окно видимо", koda.window.isVisible())
    check("прозрачность", koda.window.testAttribute(Qt.WA_TranslucentBackground))
    check("иконка трея", not koda.tray.icon().isNull())
    check("иконка приложения", not app_icon(48).isNull())

    menu = koda._build_menu()
    actions = [a.text() for a in menu.actions() if a.text()]
    check("меню без кнопок ухода", not any("Покормить" in a or "Поиграть" in a
                                           or "Помыть" in a for a in actions),
          str(actions[:6]))
    check("меню содержит поглаживание", any("Погладить" in a for a in actions))
    check("меню содержит режим жизни", any("Режим жизни" in a for a in actions),
          str(actions))
    check("меню содержит виды", any("Вид питомца" in a for a in actions))
    check("меню содержит таймер", any("Таймер" in a for a in actions))
    check("меню содержит настройки", any("Настройки" in a for a in actions))

    koda._set_life_mode("schedule")
    check("режим переключился", koda.settings.schedule.mode == "schedule")
    koda._set_life_mode("free")
    check("режим вернулся", koda.settings.schedule.mode == "free")

    koda.controller.start_countdown(30)
    check("таймер в окне", koda.window.timer_active)
    menu = koda._build_menu()
    texts = [a.text() for a in menu.actions()]
    check("в меню есть остановка таймера", any("Остановить таймер" in t for t in texts), str(texts))
    koda.controller.stop_countdown()

    for key in SPECIES:
        koda.controller.change_species(key)
        check(f"вид {key}", koda.window.species.key == key)

    koda.controller.change_scale(1.25)
    app.processEvents()
    check("размер окна изменён", abs(koda.window.scale - 1.25) < 0.01)

    koda.open_settings()
    app.processEvents()
    check("окно настроек открылось", koda.settings_window is not None and
          koda.settings_window.isVisible())
    win = koda.settings_window
    tabs = [win.tabs.tabText(i) for i in range(win.tabs.count())]
    check("вкладка расписания", "Расписание" in tabs, str(tabs))
    check("вкладка напоминаний", "Напоминания" in tabs, str(tabs))
    win._add_span()
    win._add_reminder()
    app.processEvents()
    check("интервал добавлен", len(koda.settings.schedule.entries) >= 1)
    check("напоминание добавлено", len(koda.settings.schedule.reminders) >= 1)
    win._on_mode("schedule")
    check("режим из настроек", koda.settings.schedule.mode == "schedule")
    win._on_mode("free")
    win._preview_reminder()
    check("облачко напоминания показано", koda.window.has_message)

    # Дубль занятия: повторный клик по чипу не создаёт вторую строку.
    win.tabs.setCurrentIndex(2)
    before = len(win.schedule_rows)
    win._add_span_action("dancing")
    app.processEvents()
    check("чип добавил занятие", len(win.schedule_rows) == before + 1)
    win._add_span_action("dancing")
    app.processEvents()
    check("дубль не создан", len(win.schedule_rows) == before + 1,
          str(len(win.schedule_rows)))

    # Пересечение по времени подсвечивается.
    win.tabs.setCurrentIndex(2)
    win.settings.schedule.entries = []
    for old in list(win.schedule_rows):
        win.spans_layout.removeWidget(old)
        old.deleteLater()
    win.schedule_rows.clear()
    from koda_pet.schedule import ScheduleEntry as SE, new_id as nid  # noqa: E402
    a = SE(action="working", start=10 * 60, end=13 * 60, id=nid())
    b = SE(action="walking", start=12 * 60, end=14 * 60, id=nid())
    for item in (a, b):
        win.settings.schedule.entries.append(item)
        win._add_span_row(item)
    win._sync_spans()
    app.processEvents()
    check("обе конфликтные строки подсвечены",
          all(r.mark.isVisible() for r in win.schedule_rows),
          str([r.mark.isVisible() for r in win.schedule_rows]))
    check("предупреждение о пересечении видно",
          win.conflict_notice.isVisible() and "Пересека" in win.conflict_notice.text())
    win.schedule_rows[1].on.setChecked(False)
    app.processEvents()
    check("после выключения конфликт исчез",
          all(not r.mark.isVisible() for r in win.schedule_rows) and
          not win.conflict_notice.isVisible())

    # Тихий режим из меню: звук выключается, настройки синхронизируются.
    koda._set_quiet(True)
    check("тихий режим выключил звук", koda.settings.sounds is False and
          koda.controller.settings.sounds is False)
    check("тумблер звука синхронизирован", win.sound_switch.isChecked() is False)
    koda._set_quiet(False)
    check("звук вернулся", koda.settings.sounds is True)
    app.processEvents()
    check("тумблер вернулся", win.sound_switch.isChecked() is True)
    win.close()

    # Методы ухода остались только для скриптов: в UI кнопок больше нет.
    koda.controller.feed()
    koda.controller.play()
    koda.controller.pet()
    koda.controller.wash()
    koda.controller.toggle_sleep()
    check("сон включён", koda.state.asleep)
    koda.controller.toggle_sleep()
    check("сон выключен", not koda.state.asleep)

    QTimer.singleShot(50, koda.quit)
    app.exec()
    check("файлы сохранены", (ROOT / "data_test" / "settings.json").exists() and
          (ROOT / "data_test" / "state.json").exists())

    print()
    if FAILS:
        print("ПРОВАЛЕНО:", len(FAILS))
        return 1
    print("приложение запускается и закрывается")
    return 0


if __name__ == "__main__":
    sys.exit(main())
