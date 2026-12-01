"""Приложение: трей, меню, окна и связка модулей."""

from __future__ import annotations

import logging
import sys

from PySide6.QtCore import QPoint, QTimer, Qt
from PySide6.QtGui import QAction, QActionGroup, QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from . import autostart
from .audio import SoundPlayer
from .config import APP_TITLE, LOG_PATH
from .engine import PetController
from .idle import IdleMonitor
from .pet_window import PetWindow
from .settings import Settings
from .settings_window import SettingsWindow
from .species import MOOD_TITLES, SPECIES, species_of
from .state import PetState, format_duration
from .winapi import set_app_id

log = logging.getLogger(__name__)


def setup_logging() -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.FileHandler(LOG_PATH, encoding="utf-8")],
    )


def app_icon(size: int = 64) -> QIcon:
    """Иконка приложения: мордочка питомца на прозрачном фоне."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor("#4f8cff"))
    painter.drawRoundedRect(0, 0, size, size, size * 0.28, size * 0.28)
    painter.setBrush(QColor("#ffffff"))
    painter.drawEllipse(size * 0.2, size * 0.24, size * 0.6, size * 0.56)
    painter.setBrush(QColor("#1b2230"))
    painter.drawEllipse(size * 0.34, size * 0.42, size * 0.09, size * 0.12)
    painter.drawEllipse(size * 0.57, size * 0.42, size * 0.09, size * 0.12)
    painter.setBrush(QColor("#ff86b3"))
    painter.drawEllipse(size * 0.45, size * 0.58, size * 0.1, size * 0.07)
    painter.end()
    return QIcon(pixmap)


class KodaApp:
    """Владелец всех окон и системного трея."""

    def __init__(self, app: QApplication) -> None:
        self.app = app
        self.settings = Settings.load()
        self.state = PetState.load()
        self.state.species = self.settings.species
        self.state.name = self.settings.name

        self.sounds = SoundPlayer(enabled=self.settings.sounds, volume=self.settings.volume,
                                 device_id=self.settings.audio_device)
        self.window = PetWindow(self.settings, self.state)
        self.controller = PetController(self.settings, self.state, self.window, self.sounds,
                                        IdleMonitor())
        self.settings_window: SettingsWindow | None = None
        self._tray_hint_shown = False
        self._timer_was_active = False

        self._build_tray()
        self.controller.state_changed.connect(self._on_state_changed)
        self.controller.countdown_changed.connect(self._on_countdown_changed)
        self.controller.settings_changed.connect(self._on_settings_changed)
        self.window.settings_requested.connect(self.open_settings)
        self.window.menu_requested.connect(self._show_menu_at)

        self.window.show()
        QTimer.singleShot(350, self._after_show)

    # --- запуск --------------------------------------------------------------
    def _after_show(self) -> None:
        self.controller.start()
        if self.settings.autostart:
            autostart.apply(True)
        self._refresh_tray()
        if not self._tray_hint_shown:
            self._tray_hint_shown = True

    # --- трей ----------------------------------------------------------------
    def _build_tray(self) -> None:
        self.tray = QSystemTrayIcon(self.controller.icon(64), self.app)
        self.tray.setToolTip(APP_TITLE)
        self.tray.activated.connect(self._on_tray_activated)
        tray_menu = QMenu()
        tray_menu.aboutToShow.connect(lambda: self._rebuild_tray_menu(tray_menu))
        self.tray.setContextMenu(tray_menu)
        self.tray.show()

    def _rebuild_tray_menu(self, menu: QMenu) -> None:
        """Меню иконки в трее: показ/скрытие, настройки и выход."""
        menu.clear()
        show = QAction("Скрыть питомца" if self.window.isVisible() else "Показать питомца", menu)
        show.triggered.connect(self._toggle_visible)
        menu.addAction(show)
        settings = QAction("Настройки…", menu)
        settings.triggered.connect(self.open_settings)
        menu.addAction(settings)
        menu.addSeparator()
        quit_action = QAction("Выйти из Koda", menu)
        quit_action.triggered.connect(self.quit)
        menu.addAction(quit_action)

    def _on_tray_activated(self, reason) -> None:
        if reason == QSystemTrayIcon.Trigger:
            if self.window.isVisible():
                self.window.hide()
            else:
                self.window.show()
                self.window.raise_()
        elif reason == QSystemTrayIcon.DoubleClick:
            self.open_settings()

    def _build_menu(self) -> QMenu:
        state = self.state
        menu = QMenu()
        menu.setStyleSheet(
            "QMenu { background: #1b1e26; color: #e9ecf3; border: 1px solid #2b303c;"
            " border-radius: 10px; padding: 6px; }"
            "QMenu::item { padding: 7px 26px 7px 14px; border-radius: 7px; }"
            "QMenu::item:selected { background: rgba(79,140,255,0.22); }"
            "QMenu::separator { height: 1px; background: #2b303c; margin: 6px 8px; }"
            "QMenu::item:disabled { color: #6b7385; }"
        )
        header = QAction(f"{self.settings.name} · {state.stage.title} · ур. {state.level}", menu)
        header.setEnabled(False)
        menu.addAction(header)
        mood = QAction(f"Настроение: {MOOD_TITLES.get(state.mood(), '—')}", menu)
        mood.setEnabled(False)
        menu.addAction(mood)
        menu.addSeparator()

        pet = QAction("Погладить", menu)
        pet.triggered.connect(self.controller.pet)
        menu.addAction(pet)
        menu.addSeparator()

        mode_menu = menu.addMenu("Режим жизни")
        mode_group = QActionGroup(mode_menu)
        mode_group.setExclusive(True)
        for key, title in (("free", "🕊️  Свободная жизнь"), ("schedule", "🗓️  По расписанию")):
            action = QAction(title, mode_menu)
            action.setCheckable(True)
            action.setChecked(self.settings.schedule.mode == key)
            action.triggered.connect(lambda _=False, k=key: self._set_life_mode(k))
            mode_group.addAction(action)
            mode_menu.addAction(action)
        menu.addSeparator()

        if self.controller.countdown.active:
            left = format_duration(self.controller.countdown.left)
            stop = QAction(f"Остановить таймер ({left})", menu)
            stop.triggered.connect(self.controller.stop_countdown)
            menu.addAction(stop)
        timer_menu = menu.addMenu("Таймер на…")
        for minutes in (1, 5, 10, 15, 30, 60):
            action = QAction(f"{minutes} мин", timer_menu)
            action.triggered.connect(
                lambda _=False, m=minutes: self.controller.start_countdown(m * 60))
            timer_menu.addAction(action)

        menu.addSeparator()
        species_menu = menu.addMenu("Вид питомца")
        group = QActionGroup(species_menu)
        group.setExclusive(True)
        for key, species in SPECIES.items():
            action = QAction(f"{species.emoji}  {species.title}", species_menu)
            action.setCheckable(True)
            action.setChecked(key == self.settings.species)
            action.triggered.connect(lambda _=False, k=key: self.controller.change_species(k))
            group.addAction(action)
            species_menu.addAction(action)

        size_menu = menu.addMenu("Размер")
        for percent in (70, 85, 100, 120, 140, 160):
            action = QAction(f"{percent}%", size_menu)
            action.setCheckable(True)
            action.setChecked(abs(self.settings.scale * 100 - percent) < 3)
            action.triggered.connect(
                lambda _=False, p=percent: self.controller.change_scale(p / 100.0))
            size_menu.addAction(action)

        visible = QAction("Скрыть питомца" if self.window.isVisible() else "Показать питомца",
                          menu)
        visible.triggered.connect(self._toggle_visible)
        menu.addAction(visible)

        quiet = QAction("🔇  Тихий режим" if self.settings.sounds else "🔊  Включить звуки",
                        menu)
        quiet.setCheckable(True)
        quiet.setChecked(not self.settings.sounds)
        quiet.setToolTip("Без звуков питомца: молчит, но стучит по экрану и показывает облачка")
        quiet.toggled.connect(self._set_quiet)
        menu.addAction(quiet)

        settings = QAction("Настройки…", menu)
        settings.triggered.connect(self.open_settings)
        menu.addAction(settings)
        menu.addSeparator()

        if self.controller.countdown.active:
            pass
        about = QAction(f"О питомце (уровень {state.level})", menu)
        about.triggered.connect(self.show_about)
        menu.addAction(about)
        quit_action = QAction("Выход", menu)
        quit_action.triggered.connect(self.quit)
        menu.addAction(quit_action)
        return menu

    def _show_menu_at(self, pos: QPoint) -> None:
        menu = self._build_menu()
        menu.exec(pos)

    def _toggle_visible(self) -> None:
        if self.window.isVisible():
            self.window.hide()
        else:
            self.window.show()
            self.window.raise_()

    def _refresh_tray(self) -> None:
        if not hasattr(self, "tray"):
            return
        state = self.state
        parts = [f"{self.settings.name} — {state.stage.title}, ур. {state.level}"]
        parts.append(f"{MOOD_TITLES.get(state.mood(), '')}")
        if self.controller.countdown.active:
            parts.append(f"таймер {format_duration(self.controller.countdown.left)}")
        self.tray.setToolTip("\n".join(parts))
        self.tray.setIcon(self.controller.icon(64))

    # --- события -------------------------------------------------------------
    def _on_state_changed(self) -> None:
        self._refresh_tray()
        if self.settings_window is not None and self.settings_window.isVisible():
            self.settings_window._refresh_from_state()
        if self.controller.countdown.active != self._timer_was_active:
            self._timer_was_active = self.controller.countdown.active

    def _on_countdown_changed(self) -> None:
        self._refresh_tray()

    def _on_settings_changed(self) -> None:
        # apply_settings подменяет объект настроек у контроллера — держим ссылку актуальной.
        self.settings = self.controller.settings
        self._refresh_tray()
        if self.settings_window is not None and self.settings_window.isVisible():
            self.settings_window._refresh_from_state()

    def open_settings(self) -> None:
        if self.settings_window is None:
            self.settings_window = SettingsWindow(self.controller)
            self.settings_window.reset_requested.connect(self.reset_pet)
            self.settings_window.quit_requested.connect(self.quit)
            self.settings_window.finished.connect(self._on_settings_closed)
        self.settings_window.show()
        self.settings_window.raise_()
        self.settings_window.activateWindow()

    def _on_settings_closed(self, _result: int) -> None:
        self.controller.save()

    def _set_life_mode(self, mode: str) -> None:
        """Переключает режим жизни из контекстного меню трея."""
        self.settings.schedule.mode = mode
        self.controller.apply_settings(self.settings.copy())
        self._refresh_tray()

    def _set_quiet(self, quiet: bool) -> None:
        """Тихий режим: выключает звуки, не трогая облачка и стук по экрану."""
        self.settings.sounds = not quiet
        self.controller.apply_settings(self.settings.copy())
        self._refresh_tray()

    def reset_pet(self) -> None:
        species = self.settings.species
        fresh = PetState(species=species, name=self.settings.name)
        self.state.__dict__.update(fresh.__dict__)
        self.controller._last_stage = self.state.stage.key
        self.controller.state.save()
        self.window.refresh()
        self.window.show_message("Начинаем сначала. Привет!", 4.0)
        self.sounds.play("happy")
        self._refresh_tray()

    def show_about(self) -> None:
        state = self.state
        text = (
            f"<b>{self.settings.name}</b> — {species_of(self.settings.species).title}<br>"
            f"Стадия: {state.stage.title} · уровень {state.level}<br>"
            f"Опыт: {state.xp} / {state.next_level_xp}<br><br>"
            "Левый клик — погладить, перетаскивание — передвинуть,<br>"
            "колесо мыши — размер, правый клик — меню, двойной клик — настройки."
        )
        QMessageBox.information(None, "О питомце", text)

    def quit(self) -> None:
        """Сохраняет состояние и полностью завершает приложение."""
        answer = QMessageBox.question(
            None,
            "Выйти из Koda",
            "Питомец сохранит сытость, настроение и уровень, а при следующем запуске "
            "продолжит с того же места. Выйти?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        self.tray.setToolTip(f"{self.settings.name} — завершение работы…")
        try:
            self.controller.shutdown()
        finally:
            if self.settings_window is not None:
                self.settings_window.close()
            self.sounds.stop_all()
            self.tray.hide()
            self.window.hide()
            self.app.quit()


def run() -> int:
    setup_logging()
    set_app_id("Koda.Pet")
    app = QApplication(sys.argv)
    app.setApplicationName("KodaPet")
    app.setApplicationDisplayName(APP_TITLE)
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(app_icon(64))

    if not QSystemTrayIcon.isSystemTrayAvailable():
        log.warning("Системный трей недоступен")

    koda = KodaApp(app)
    app.aboutToQuit.connect(koda.controller.shutdown)
    return app.exec()


_ = (QFont, Qt, QTimer)
