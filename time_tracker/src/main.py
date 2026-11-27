"""Точка входа TimeTracker: трей, индикатор, окна."""

from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QFont
from PySide6.QtWidgets import (QApplication, QFileDialog, QMenu, QMessageBox,
                               QSystemTrayIcon)

import autostart
import export as export_mod
from config import APP_NAME, APP_TITLE, APP_VERSION
from db import Database
from export_dialog import ExportDialog
from indicator import Indicator
from log_window import LogWindow
from reports_window import ReportsWindow
from settings import Settings
from single_instance import SingleInstance
from tracker import Tracker
from ui import STYLE, make_icon


class Application:
    """Связывает трекер, значок в трее, плавающий индикатор и окна."""

    def __init__(self, app: QApplication):
        self.app = app
        self.settings = Settings()
        self.db = Database()
        self.tracker = Tracker(self.db, self.settings)

        self.indicator = Indicator()
        self.log_window = LogWindow(self.db, self.settings)
        self.reports_window = ReportsWindow(self.db, self.settings)

        self._build_tray()
        self._connect()

        self.indicator.set_state("paused" if self.tracker.paused else "tracking")
        if self.settings.get("indicator_visible", True):
            self.indicator.restore_position(self.settings.get("indicator_pos"))
            self.indicator.show()

        self.tracker.start()
        self._refresh_status()
        self._refresh_current()
        self._refresh_export_menu()

        self._clock = QTimer()
        self._clock.setInterval(1000)
        self._clock.timeout.connect(self._refresh_current)
        self._clock.start()

        self._export_timer = QTimer()
        self._export_timer.setInterval(60000)
        self._export_timer.timeout.connect(self._auto_export_tick)
        self._export_timer.start()

    # ------------------------------------------------------------------ трей
    def _build_tray(self) -> None:
        self.tray = QSystemTrayIcon(make_icon(active=True))
        self.tray.setToolTip(f"{APP_TITLE} — идёт учёт")

        menu = QMenu()
        self._menu = menu

        self.act_status = menu.addAction("Учёт включён")
        self.act_status.setEnabled(False)
        menu.addSeparator()

        act_log = menu.addAction("Лог действий…")
        act_log.triggered.connect(self.show_log)

        act_report = menu.addAction("Отчёт за сегодня")
        act_report.triggered.connect(lambda: self.show_reports("today"))

        act_apps = menu.addAction("Время по программам")
        act_apps.triggered.connect(lambda: self.show_reports("today", tab=0))

        act_tabs = menu.addAction("Время по окнам и вкладкам")
        act_tabs.triggered.connect(lambda: self.show_reports("today", tab=1))

        reports = menu.addMenu("Отчёт за период")
        for key, caption in (("d2", "2 дня"), ("d3", "3 дня"), ("d4", "4 дня"),
                             ("week", "Неделя"), ("month", "Месяц")):
            action = reports.addAction(caption)
            action.triggered.connect(lambda _=False, k=key: self.show_reports(k))
        reports.addSeparator()
        action = reports.addAction("Свой период…")
        action.triggered.connect(lambda: self.show_reports("custom"))

        menu.addSeparator()
        self.act_export = menu.addAction("Сохранить логи в папку…")
        self.act_export.triggered.connect(self.export_action)

        self.act_export_period = menu.addAction("Сохранить за период…")
        self.act_export_period.triggered.connect(self.export_period)

        self.act_open_export = menu.addAction("Открыть папку сохранения")
        self.act_open_export.triggered.connect(self.open_export_folder)

        menu.addSeparator()
        self.act_export_exit = menu.addAction("Сохранять при выходе")
        self.act_export_exit.setCheckable(True)
        self.act_export_exit.setChecked(bool(self.settings.get("export_on_exit", True)))
        self.act_export_exit.triggered.connect(self.toggle_export_on_exit)

        menu.addSeparator()
        self.act_pause = menu.addAction("Пауза")
        self.act_pause.triggered.connect(self.toggle_pause)

        self.act_indicator = menu.addAction("Показывать значок на экране")
        self.act_indicator.setCheckable(True)
        self.act_indicator.setChecked(bool(self.settings.get("indicator_visible", True)))
        self.act_indicator.triggered.connect(self.toggle_indicator)

        self.act_autostart = menu.addAction("Запускать при входе в Windows")
        self.act_autostart.setCheckable(True)
        self.act_autostart.setChecked(autostart.is_enabled())
        self.act_autostart.triggered.connect(self.toggle_autostart)

        menu.addSeparator()
        act_quit = menu.addAction("Выход")
        act_quit.triggered.connect(self.quit)

        self.tray.setContextMenu(menu)
        menu.aboutToShow.connect(self._refresh_export_menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _connect(self) -> None:
        self.indicator.clicked.connect(self.show_log)
        self.indicator.moved.connect(self._save_indicator_pos)
        self.tracker.state_changed.connect(self._refresh_current)
        self.tracker.state_changed.connect(self._refresh_status)

    # ---------------------------------------------------------------- события
    def _on_tray_activated(self, reason) -> None:
        if reason == QSystemTrayIcon.Trigger:
            self.show_log()
        elif reason == QSystemTrayIcon.DoubleClick:
            self.show_reports("today")

    def _save_indicator_pos(self, pos) -> None:
        self.settings.set("indicator_pos", {"x": pos.x(), "y": pos.y()})

    def _refresh_status(self) -> None:
        paused = self.tracker.paused
        if paused:
            self.act_status.setText("Учёт на паузе")
            self.act_pause.setText("Продолжить учёт")
            self.tray.setIcon(make_icon(active=False))
            self.tray.setToolTip(f"{APP_TITLE} — пауза")
        else:
            self.act_status.setText("Учёт включён")
            self.act_pause.setText("Пауза")
            self.tray.setIcon(make_icon(active=True))
            self.tray.setToolTip(f"{APP_TITLE} — идёт учёт")

        if paused:
            state = "paused"
        elif self.tracker.idle:
            state = "idle"
        else:
            state = "tracking"
        self.indicator.set_state(state)

    def _refresh_current(self) -> None:
        elapsed = 0.0
        if self.tracker.current_since:
            elapsed = max(0.0, time.time() - self.tracker.current_since)
        self.indicator.set_current(
            self.tracker.current_app, self.tracker.current_label, elapsed)

    # -------------------------------------------------------------- действия
    def toggle_pause(self) -> None:
        self.tracker.toggle_paused()
        self._refresh_status()
        self._refresh_current()

    def toggle_indicator(self) -> None:
        visible = self.act_indicator.isChecked()
        self.settings.set("indicator_visible", visible)
        if visible:
            self.indicator.restore_position(self.settings.get("indicator_pos"))
            self.indicator.show()
        else:
            self.indicator.hide()

    def toggle_autostart(self) -> None:
        enabled = autostart.set_enabled(self.act_autostart.isChecked())
        self.act_autostart.setChecked(enabled)
        self.settings.set("autostart", enabled)

    def show_log(self) -> None:
        self.log_window.show()
        self.log_window.raise_()
        self.log_window.activateWindow()

    def show_reports(self, period: str, tab: int | None = None) -> None:
        self.reports_window.select_period(period, tab)
        self.reports_window.show()
        self.reports_window.raise_()
        self.reports_window.activateWindow()

    # --------------------------------------------------------------- экспорт
    def _export_folder(self) -> Path | None:
        raw = str(self.settings.get("export_dir") or "").strip()
        if not raw:
            return None
        folder = Path(raw)
        return folder if folder.is_dir() else None

    def choose_export_folder(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self, "Куда сохранять логи и отчёты", export_mod.start_dir(self.settings))
        if not chosen:
            return
        self.settings.set("export_dir", chosen)
        self.log_window.settings = self.settings
        self.reports_window.settings = self.settings
        self.log_window.refresh_export_state()
        self.save_today()
        self._refresh_export_menu()

    def export_action(self) -> None:
        """Меню трея: первый раз спрашиваем папку, дальше сразу сохраняем."""
        if self._export_folder() is None:
            self.choose_export_folder()
        else:
            self.save_today()

    def _export_format(self) -> str:
        return export_mod.normalize_format(self.settings.get("export_format", "csv"))

    def export_period(self) -> None:
        """Диалог: диапазон дат и формат, затем выгрузка лога и отчёта."""
        dialog = ExportDialog(self.settings, parent=None)
        if dialog.exec() != ExportDialog.Accepted:
            return
        start_day, end_day = dialog.range()
        fmt = dialog.fmt()
        self.settings.set("export_format", fmt)
        folder = self._export_folder()
        if folder is None:
            chosen = QFileDialog.getExistingDirectory(
                self, "Куда сохранять логи и отчёты", export_mod.start_dir(self.settings))
            if not chosen:
                return
            self.settings.set("export_dir", chosen)
            folder = Path(chosen)
            self.log_window.settings = self.settings
            self.reports_window.settings = self.settings
            self.log_window.refresh_export_state()
        try:
            log_path = export_mod.export_log_period(self.db, start_day, end_day,
                                                    folder, fmt=fmt)
            report_path = export_mod.export_report(self.db, start_day, end_day,
                                                   folder, fmt=fmt)
        except OSError as exc:
            QMessageBox.warning(None, "Не удалось сохранить", str(exc))
            return
        self._refresh_export_menu()
        QMessageBox.information(
            None, "Логи сохранены",
            f"Папка: {folder}\n\n{log_path.name}\n{report_path.name}")

    def toggle_export_on_exit(self) -> None:
        enabled = self.act_export_exit.isChecked()
        self.settings.set("export_on_exit", enabled)

    def save_today(self) -> None:
        folder = self._export_folder()
        if folder is None:
            return
        try:
            export_mod.auto_export(self.db, folder, self._export_format())
        except OSError:
            return
        self._refresh_export_menu()

    def open_export_folder(self) -> None:
        folder = self._export_folder()
        if folder is None:
            self.choose_export_folder()
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def _refresh_export_menu(self) -> None:
        folder = self._export_folder()
        self.act_open_export.setEnabled(folder is not None)
        if folder is None:
            self.act_export.setText("Сохранить логи в папку…")
            self.act_open_export.setText("Открыть папку сохранения")
        else:
            self.act_export.setText("Сохранить логи сейчас")
            self.act_open_export.setText(
                f"Открыть папку: {export_mod.short_path(folder, 32)}")

    def _auto_export_tick(self) -> None:
        if not bool(self.settings.get("export_auto", False)):
            return
        if self._export_folder() is None:
            return
        self.save_today()

    def quit(self) -> None:
        self.settings.set("indicator_pos", self.indicator.position_dict())
        self.tracker.stop()
        if bool(self.settings.get("export_on_exit", True)):
            self.save_today()
        self.db.close()
        self.tray.hide()
        self.app.quit()


def main() -> int:
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI", 10))
    app.setStyleSheet(STYLE)
    app.setWindowIcon(make_icon())

    guard = SingleInstance()
    if not guard.try_acquire():
        return 0

    controller = Application(app)
    guard.activated.connect(controller.show_log)
    app.aboutToQuit.connect(guard.release)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
