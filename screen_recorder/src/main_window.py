"""Главное окно ScreenRecorder."""

import subprocess
from pathlib import Path
from typing import Dict, List, Optional

from PySide6.QtCore import Qt, QTimer, Slot
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFormLayout, QGroupBox, QHBoxLayout,
    QLabel, QMainWindow, QMenu, QMessageBox, QPushButton, QSystemTrayIcon,
    QVBoxLayout, QWidget,
)

import audio_capture
import screenshot as shots
import settings as settings_mod
import window_capture
from config import APP_NAME, APP_VERSION, QUALITY_PRESETS, preset_index, preset_label
from hotkeys import HotkeyManager
from overlay import RecordingIndicator, RegionSelector
from record_engine import RecordingSession
from settings_dialog import SettingsDialog
from voice_note import VoiceRecorder

STYLE = """
QMainWindow, QDialog, QWidget#root { background: #1b1e26; }
QLabel { color: #e8eaf0; font: 13px 'Segoe UI'; }
QLabel#title { font: 600 20px 'Segoe UI'; color: #ffffff; }
QLabel#muted { color: #9aa3b5; font: 12px 'Segoe UI'; }
QCheckBox { color: #cfd5e2; font: 13px 'Segoe UI'; spacing: 8px; }
QGroupBox {
    color: #cfd5e2; font: 600 13px 'Segoe UI'; border: 1px solid #2c313d;
    border-radius: 10px; margin-top: 14px; padding: 12px 10px 10px 10px;
    background: #21252f;
}
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 6px; color: #8fb8ff; }
QPushButton {
    color: #eef1f7; background: #2c313d; border: 1px solid #3a4152;
    border-radius: 8px; padding: 8px 14px; font: 13px 'Segoe UI';
}
QPushButton:hover { background: #373e4d; }
QPushButton:disabled { color: #6b7385; background: #23262f; }
QPushButton#primary { background: #2f6fed; border: none; font: 600 14px 'Segoe UI'; }
QPushButton#primary:hover { background: #3f7cf5; }
QPushButton#danger { background: #d64550; border: none; font: 600 14px 'Segoe UI'; }
QPushButton#danger:hover { background: #e25862; }
QPushButton#mic { background: #1f8a5f; border: none; font: 600 13px 'Segoe UI'; }
QPushButton#mic:hover { background: #27a173; }
QComboBox, QSpinBox, QLineEdit {
    background: #171a21; color: #e8eaf0; border: 1px solid #3a4152;
    border-radius: 6px; padding: 6px 8px; font: 13px 'Segoe UI';
    selection-background-color: #2f6fed;
}
QComboBox::drop-down { border: none; width: 22px; }
QComboBox QAbstractItemView { background: #171a21; color: #e8eaf0;
    selection-background-color: #2f6fed; border: 1px solid #3a4152; }
QToolTip { background: #171a21; color: #e8eaf0; border: 1px solid #3a4152; }
QStatusBar { background: #171a21; color: #9aa3b5; }
"""


def make_icon(size: int = 64, recording: bool = False) -> QIcon:
    """Процедурная иконка: экран с точкой записи (внешние .ico не нужны)."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(47, 111, 237))
    p.drawRoundedRect(4, 8, size - 8, size - 22, size // 8, size // 8)
    p.setBrush(QColor(23, 26, 33))
    p.drawRoundedRect(9, 13, size - 18, size - 32, size // 12, size // 12)
    p.setBrush(QColor(214, 69, 80) if recording else QColor(255, 90, 90))
    r = size * 0.26
    c = size / 2
    p.drawEllipse(int(c - r / 2), int(c - r / 2 - 2), int(r), int(r))
    p.setBrush(QColor(47, 111, 237))
    p.drawRoundedRect(size * 0.36, size - 12, size * 0.28, 5, 2, 2)
    p.end()
    return QIcon(pm)


def _fit_button_width(btn, *texts) -> None:
    """Минимальная ширина кнопки под самую длинную из её надписей.

    sizeHint() без ensurePolished() не учитывает padding из QSS, из-за чего
    подпись оказывалась шире кнопки и обрезалась с двух сторон (текст
    центрирован). Поэтому берём максимум из sizeHint и «ширина текста +
    отступы», посчитанной уже по отполированному виджету.
    """
    original = btn.text()
    btn.ensurePolished()
    fm = btn.fontMetrics()
    width = btn.sizeHint().width()
    for text in texts or (original,):
        btn.setText(text)
        btn.ensurePolished()
        width = max(width, btn.sizeHint().width(), fm.horizontalAdvance(text) + 32)
    btn.setText(original)
    btn.setMinimumWidth(width)


def _clock(secs: int) -> str:
    if secs >= 3600:
        return f"{secs // 3600:02d}:{secs % 3600 // 60:02d}:{secs % 60:02d}"
    return f"{secs // 60:02d}:{secs % 60:02d}"


class MainWindow(QMainWindow):
    """Главное окно приложения."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} v{APP_VERSION}")
        self.setWindowIcon(make_icon())

        self._settings: Dict = settings_mod.load_settings()
        self._session: Optional[RecordingSession] = None
        self._voice: Optional[VoiceRecorder] = None
        self._hotkeys: Optional[HotkeyManager] = None
        self._audio_sources: List[dict] = []
        # Режим захвата: full | region | window. Хранится в настройках, чтобы
        # выбор переживал перезапуск и был виден в подписи под кнопками.
        self._mode = self._settings.get("capture_mode", "full")
        self._window_hwnd = int(self._settings.get("last_window_hwnd") or 0)

        self._setup_ui()
        self._refresh_audio_sources()
        self._setup_tray()
        self._setup_hotkeys()
        self._restore_labels()
        self.statusBar().showMessage("Готово")

    # ==================================================================== UI
    def _setup_ui(self) -> None:
        self.resize(440, 620)
        self.setMinimumWidth(420)

        central = QWidget()
        central.setObjectName("root")
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setSpacing(10)
        root.setContentsMargins(16, 14, 16, 12)

        title = QLabel("ScreenRecorder")
        title.setObjectName("title")
        root.addWidget(title)
        subtitle = QLabel("Запись выбранной области экрана со звуком и снимки")
        subtitle.setObjectName("muted")
        subtitle.setWordWrap(True)
        root.addWidget(subtitle)

        grp_region = QGroupBox("Область захвата")
        rl = QVBoxLayout()
        self.btn_region = QPushButton("Выбрать область экрана")
        self.btn_region.clicked.connect(self._pick_region)
        rl.addWidget(self.btn_region)
        self.btn_window = QPushButton("Выбрать окно приложения")
        self.btn_window.clicked.connect(self._pick_window)
        rl.addWidget(self.btn_window)
        self.btn_full = QPushButton("Записывать весь экран")
        self.btn_full.clicked.connect(self._use_full_screen)
        rl.addWidget(self.btn_full)
        # Общая ширина: три кнопки одного ряда должны выглядеть парой, а не
        # «разнокалиберными» - считаем по самой длинной подписи.
        for b in (self.btn_region, self.btn_window, self.btn_full):
            _fit_button_width(b, self.btn_region.text(), self.btn_window.text(),
                              self.btn_full.text())
        self.lbl_region = QLabel("")
        self.lbl_region.setObjectName("muted")
        self.lbl_region.setWordWrap(True)
        rl.addWidget(self.lbl_region)
        grp_region.setLayout(rl)
        root.addWidget(grp_region)

        grp_rec = QGroupBox("Запись")
        rcl = QFormLayout()
        rcl.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        self.cb_audio = QComboBox()
        rcl.addRow("Звук:", self.cb_audio)
        self.cb_quality = QComboBox()
        for p in QUALITY_PRESETS:
            self.cb_quality.addItem(preset_label(p))
        self.cb_quality.currentIndexChanged.connect(self._on_quality_changed)
        rcl.addRow("Качество:", self.cb_quality)
        self.chk_ask_region = QCheckBox("Спрашивать область перед записью")
        self.chk_ask_region.toggled.connect(self._on_ask_region_toggled)
        rcl.addRow("", self.chk_ask_region)
        self.btn_dir = QPushButton("Открыть папку сохранений")
        self.btn_dir.clicked.connect(self._open_output_dir)
        rcl.addRow(self.btn_dir)
        grp_rec.setLayout(rcl)
        root.addWidget(grp_rec)

        self.btn_start = QPushButton("Начать запись  (F9)")
        self.btn_start.setObjectName("primary")
        self.btn_start.setMinimumHeight(44)
        _fit_button_width(self.btn_start, "Начать запись  (F9)",
                          "Остановить запись  (F10)")
        self.btn_start.clicked.connect(self._toggle_recording)
        root.addWidget(self.btn_start)

        row = QHBoxLayout()
        self.btn_shot = QPushButton("Снимок экрана")
        self.btn_shot.setMinimumHeight(38)
        self.btn_shot.clicked.connect(self._shot_button_clicked)
        self.btn_voice = QPushButton("Диктофон")
        self.btn_voice.setObjectName("mic")
        self.btn_voice.setMinimumHeight(38)
        self.btn_voice.clicked.connect(self._toggle_voice)
        self.btn_settings = QPushButton("Настройки")
        self.btn_settings.setMinimumHeight(38)
        self.btn_settings.clicked.connect(self._show_settings)
        for b in (self.btn_shot, self.btn_voice, self.btn_settings):
            _fit_button_width(b)
            row.addWidget(b)
        root.addLayout(row)

        hint = QLabel("Во время записи окно сворачивается в трей, а на экране "
                      "остаётся панель: таймер, пауза, снимок, стоп. Её можно "
                      "перетащить мышью и работать как обычно.")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        root.addWidget(hint)
        root.addStretch(1)

        self.indicator = RecordingIndicator()
        self.indicator.stop_requested.connect(self._stop_recording)
        self.indicator.pause_requested.connect(self._toggle_pause)
        self.indicator.shot_requested.connect(self._take_screenshot)
        self.indicator.hide()

        self._timer = QTimer(self)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self._update_timer)
        self._timer.start()

        # Следим за перемещением записываемого окна, чтобы рамка не «отъехала».
        self._follow_timer = QTimer(self)
        self._follow_timer.setInterval(250)
        self._follow_timer.timeout.connect(self._follow_window)

    def _restore_labels(self) -> None:
        """Подпись режима захвата + синхронизация виджетов с настройками."""
        r = self._settings.get("last_region")
        if self._mode == "window" and self._window_hwnd:
            title = window_capture.window_title(self._window_hwnd) or "?"
            self.lbl_region.setText(
                f"Окно: {title}"
                + (f"  ({r['width']}×{r['height']} px)" if r else ""))
        elif self._mode == "region" and r:
            self.lbl_region.setText(
                f"Область: {r['width']}×{r['height']} px, "
                f"старт ({r['left']}, {r['top']})")
        else:
            self.lbl_region.setText("Область: весь экран")

        idx = preset_index(self._settings.get("fps", 30),
                           self._settings.get("video_bitrate", "8M"))
        self.cb_quality.blockSignals(True)
        self.cb_quality.setCurrentIndex(max(0, idx))
        self.cb_quality.blockSignals(False)
        self.chk_ask_region.blockSignals(True)
        self.chk_ask_region.setChecked(bool(self._settings.get("ask_region", True)))
        self.chk_ask_region.blockSignals(False)
        self.chk_ask_region.toggled.connect(self._on_ask_region_toggled)

    def _on_quality_changed(self, index: int) -> None:
        """Пресет качества пишет fps и битрейт в настройки сразу."""
        if index < 0 or index >= len(QUALITY_PRESETS):
            return
        preset = QUALITY_PRESETS[index]
        self._settings["fps"] = preset["fps"]
        self._settings["video_bitrate"] = preset["bitrate"]
        settings_mod.save_settings(self._settings)
        self.statusBar().showMessage("Качество: " + preset_label(preset), 4000)

    def _on_ask_region_toggled(self, checked: bool) -> None:
        self._settings["ask_region"] = bool(checked)
        settings_mod.save_settings(self._settings)

    def _refresh_audio_sources(self) -> None:
        """Обновляет список устройств звука, сохраняя текущий выбор."""
        try:
            self._audio_sources = audio_capture.list_sources()
        except Exception as exc:
            self._audio_sources = []
            self.statusBar().showMessage("Звук недоступен: " + str(exc), 8000)

        current = self.cb_audio.currentData()
        self.cb_audio.blockSignals(True)
        self.cb_audio.clear()
        self.cb_audio.addItem("Не записывать звук", None)
        for src in self._audio_sources:
            label = ("Системный звук — " if src["kind"] == audio_capture.SYSTEM
                     else "Микрофон — ") + src["name"]
            self.cb_audio.addItem(label, src)

        index = 0
        for i in range(self.cb_audio.count()):
            data = self.cb_audio.itemData(i)
            if data and current and data.get("id") == current.get("id"):
                index = i
                break
        else:
            index = self._audio_index_from_settings()
        self.cb_audio.setCurrentIndex(index)
        self.cb_audio.blockSignals(False)

    def _audio_index_from_settings(self) -> int:
        if not self._settings.get("audio_enabled", True):
            return 0
        want = self._settings.get("microphone_name")
        if self._settings.get("record_microphone") and want:
            for i in range(self.cb_audio.count()):
                data = self.cb_audio.itemData(i)
                if data and data.get("name") == want:
                    return i
        if self._settings.get("record_system_sound", True):
            for i in range(self.cb_audio.count()):
                data = self.cb_audio.itemData(i)
                if data and data.get("kind") == audio_capture.SYSTEM:
                    return i
        return 0

    # ================================================================ выбор
    def _pick_region(self) -> None:
        """Окно скрывается, чтобы не попасть в застывший кадр оверлея."""
        self.hide()
        QTimer.singleShot(150, self._pick_region_now)

    def _pick_region_now(self, accept_text: str = "Снимок") -> Optional[dict]:
        try:
            region = RegionSelector(accept_text=accept_text).select("region")
        finally:
            self.showNormal()
        if region is None:
            self.statusBar().showMessage("Выбор области отменён", 4000)
            return None
        self._window_hwnd = 0
        self._mode = "region"
        self._settings["last_region"] = region
        self._settings["capture_mode"] = self._mode
        self._settings["last_window_hwnd"] = 0
        settings_mod.save_settings(self._settings)
        self._restore_labels()
        self.statusBar().showMessage("Область выбрана", 4000)
        return region

    def _pick_window(self) -> None:
        self.hide()
        QTimer.singleShot(150, self._pick_window_now)

    def _pick_window_now(self, accept_text: str = "Снимок") -> Optional[dict]:
        """Оверлей с подсветкой окна под курсором: пишет регион вместе с hwnd."""
        try:
            region = RegionSelector(accept_text=accept_text).select("window")
        finally:
            self.showNormal()
        if region is None:
            self.statusBar().showMessage("Выбор окна отменён", 4000)
            return None
        self._mode = "window"
        self._window_hwnd = int(region.get("hwnd") or 0)
        self._settings["last_region"] = {k: v for k, v in region.items()
                                         if k in ("left", "top", "width", "height")}
        self._settings["last_window_hwnd"] = self._window_hwnd
        self._settings["last_window_title"] = region.get("title", "")
        self._settings["capture_mode"] = self._mode
        settings_mod.save_settings(self._settings)
        self._restore_labels()
        self.statusBar().showMessage("Окно выбрано: "
                                     + region.get("title", ""), 5000)
        return region

    def _use_full_screen(self) -> None:
        self._mode = "full"
        self._window_hwnd = 0
        self._settings["last_region"] = None
        self._settings["capture_mode"] = self._mode
        self._settings["last_window_hwnd"] = 0
        settings_mod.save_settings(self._settings)
        self.lbl_region.setText("Область: весь экран")
        self.statusBar().showMessage("Будет записан весь экран", 4000)

    def _region(self) -> dict:
        """Актуальный регион захвата: окно перечитывается на месте."""
        if self._mode == "window" and self._window_hwnd:
            live = window_capture.window_region(self._window_hwnd)
            if live:
                return dict(live)
        r = self._settings.get("last_region")
        if r and self._mode == "region":
            return dict(r)
        if self._settings.get("last_region"):
            return dict(self._settings["last_region"])
        return shots.full_screen_region()

    # ================================================================== tray
    def _setup_tray(self) -> None:
        self.tray = QSystemTrayIcon(make_icon(), self)
        menu = QMenu(self)
        for text, handler in (
            ("Открыть окно", self._show_window),
            ("Начать / остановить запись", self._toggle_recording),
            ("Снимок экрана", self._screenshot_menu_tray),
            ("Диктофон: начать / остановить", self._toggle_voice),
            ("Папка сохранений", self._open_output_dir),
            ("Настройки", self._show_settings),
        ):
            menu.addAction(QAction(text, menu, triggered=handler))
        menu.addSeparator()
        menu.addAction(QAction("Выход", menu, triggered=self._quit))
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._tray_click)
        self.tray.setToolTip(APP_NAME)
        self.tray.show()

    def _tray_click(self, reason) -> None:
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self._show_window()

    def _show_window(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _screenshot_menu_tray(self) -> None:
        from PySide6.QtGui import QCursor
        self._screenshot_menu(QCursor.pos())

    def _quit(self) -> None:
        if self._session is not None:
            self._stop_recording()
            if self._session is not None:
                self._session.wait()
        if self._voice is not None:
            self._stop_voice(save=False)
        self._cleanup()
        QApplication.quit()

    def _cleanup(self) -> None:
        if self._hotkeys is not None:
            self._hotkeys.unregister_all()
        self.indicator.hide()
        self.tray.hide()

    # ================================================================ hotkeys
    def _setup_hotkeys(self) -> None:
        if self._hotkeys is None:
            self._hotkeys = HotkeyManager(self)
            self._hotkeys.triggered.connect(self._hotkey)
        errors = self._hotkeys.register_all({
            "start": self._settings.get("hotkey_start", "F9"),
            "stop": self._settings.get("hotkey_stop", "F10"),
            "shot": self._settings.get("hotkey_screenshot", "F11"),
        })
        if errors:
            self.statusBar().showMessage("Хоткеи: " + "; ".join(errors), 10000)

    def _hotkey(self, name: str) -> None:
        if name == "start":
            self._toggle_recording()
        elif name == "stop":
            if self._session is not None:
                self._stop_recording()
        elif name == "shot":
            self._take_screenshot()

    # ================================================================= record
    def _selected_source(self) -> List[dict]:
        data = self.cb_audio.currentData()
        return [data] if data else []

    def _toggle_recording(self) -> None:
        if self._session is not None:
            self._stop_recording()
        else:
            self._start_recording()

    def _start_recording(self) -> None:
        """Старт с проверкой области: если она не задана - спрашиваем."""
        if self._session is not None or self._voice is not None:
            return
        out_dir = self._settings.get("output_dir", "")
        if not out_dir:
            self._show_settings()
            return
        if self._settings.get("ask_region", True) and not self._settings.get("last_region"):
            # Пользователь ещё не выбирал ни область, ни окно: показываем
            # оверлей с кнопкой «Записать» и стартуем только после подтверждения.
            self.hide()
            QTimer.singleShot(150, self._ask_region_and_start)
            return
        self._begin_recording()

    def _ask_region_and_start(self) -> None:
        try:
            region = RegionSelector(accept_text="Записать").select("region")
        finally:
            self.showNormal()
        if region is None:
            self.statusBar().showMessage("Запись не начата: выбор отменён", 4000)
            return
        self._mode = "region"
        self._window_hwnd = 0
        self._settings["last_region"] = region
        self._settings["capture_mode"] = self._mode
        self._settings["last_window_hwnd"] = 0
        settings_mod.save_settings(self._settings)
        self._restore_labels()
        self._begin_recording()

    def _begin_recording(self) -> None:
        if self._session is not None:
            return
        sources = self._selected_source()
        region = self._region()
        session = RecordingSession(
            region=region,
            out_dir=self._settings.get("output_dir", ""),
            fps=int(self._settings.get("fps", 30)),
            bitrate=str(self._settings.get("video_bitrate", "8M")),
            audio_sources=sources,
            follow_hwnd=self._window_hwnd if self._mode == "window" else 0,
        )
        session.finished.connect(self._on_record_finished)
        session.failed.connect(self._on_record_failed)
        session.audio_warnings.connect(
            lambda msg: self.statusBar().showMessage("Звук: " + msg, 8000))
        try:
            session.start()
        except Exception as exc:
            QMessageBox.critical(self, "Не удалось начать запись", str(exc))
            return

        self._session = session
        self.btn_start.setText("Остановить запись  (F10)")
        self.btn_start.setObjectName("danger")
        self.btn_start.style().polish(self.btn_start)
        self.btn_region.setEnabled(False)
        self.btn_full.setEnabled(False)
        self.btn_window.setEnabled(False)
        self.cb_audio.setEnabled(False)
        self.cb_quality.setEnabled(False)

        if self._mode == "window" and self._window_hwnd:
            title = window_capture.window_title(self._window_hwnd) or "окно"
            info = f"Окно: {title[:28]}  {region['width']}×{region['height']}"
            self._follow_timer.start()
        else:
            info = f"{region['width']}×{region['height']}"
        self.indicator.info.setText(info + ("  + звук" if sources else "  без звука"))
        self.indicator.set_paused(False)
        self.indicator.place_bottom_right()
        self.indicator.show()

        if self._settings.get("minimize_to_tray", True):
            self.hide()
        self.tray.showMessage(APP_NAME, "Идёт запись экрана", make_icon(True), 3000)

    def _follow_window(self) -> None:
        """Двигает рамку захвата за окном; свернутое окно просто пропускаем."""
        if self._session is None or not self._session.active:
            return
        self._session.update_follow()

    def _toggle_pause(self) -> None:
        if self._session is None:
            return
        self.indicator.set_paused(self._session.toggle_pause())

    def _stop_recording(self) -> None:
        session = self._session
        if session is None:
            return
        self._session = None
        self._follow_timer.stop()
        self.indicator.hide()
        self.btn_start.setText("Начать запись  (F9)")
        self.btn_start.setObjectName("primary")
        self.btn_start.style().polish(self.btn_start)
        self.btn_region.setEnabled(True)
        self.btn_full.setEnabled(True)
        self.btn_window.setEnabled(True)
        self.cb_audio.setEnabled(True)
        self.cb_quality.setEnabled(True)
        self.statusBar().showMessage("Сборка видеофайла…")
        session.stop()

    @Slot(str)
    def _on_record_finished(self, path: str) -> None:
        self.statusBar().showMessage("Сохранено: " + path, 20000)
        self.tray.showMessage(APP_NAME, "Запись сохранена", make_icon(), 5000)
        box = QMessageBox(self)
        box.setWindowTitle("Запись готова")
        box.setIcon(QMessageBox.Information)
        box.setText("Файл сохранён:" + chr(10) + path)
        open_btn = box.addButton("Открыть папку", QMessageBox.AcceptRole)
        box.addButton("Закрыть", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is open_btn:
            self._open_in_explorer(path)
        if self._settings.get("minimize_to_tray", True):
            self._show_window()

    @Slot(str)
    def _on_record_failed(self, message: str) -> None:
        self.statusBar().showMessage("Ошибка сборки: " + message, 20000)
        self.tray.showMessage(APP_NAME, "Запись не удалась", make_icon(), 6000)
        QMessageBox.critical(self, "Запись не удалась", message)

    def _update_timer(self) -> None:
        if self._voice is not None:
            self.btn_voice.setText("Остановить  " + _clock(self._voice.elapsed()))
            return
        if self._session is None or not self.indicator.isVisible():
            return
        self.indicator.timer.setText(_clock(self._session.elapsed()))

    # =============================================================== диктофон
    def _toggle_voice(self) -> None:
        if self._voice is not None:
            self._stop_voice()
        else:
            self._start_voice()

    def _voice_source(self) -> Optional[dict]:
        """Микрофон из выбора «Звук», либо первый доступный микрофон."""
        data = self.cb_audio.currentData()
        if data and data.get("kind") == audio_capture.MIC:
            return data
        for src in self._audio_sources:
            if src["kind"] == audio_capture.MIC:
                return src
        return None

    def _start_voice(self) -> None:
        if self._session is not None or self._voice is not None:
            return
        out_dir = self._settings.get("output_dir", "")
        if not out_dir:
            self._show_settings()
            return
        source = self._voice_source()
        if source is None:
            QMessageBox.warning(self, "Микрофон не найден",
                                "Нет доступного микрофона для диктофона.")
            return
        rec = VoiceRecorder(out_dir=out_dir, source=source)
        rec.finished.connect(self._on_voice_finished)
        rec.failed.connect(self._on_voice_failed)
        try:
            rec.start()
        except Exception as exc:
            QMessageBox.critical(self, "Диктофон не запущен", str(exc))
            return
        self._voice = rec
        self.btn_voice.setText("Остановить  00:00")
        self.btn_voice.setObjectName("danger")
        self.btn_voice.style().polish(self.btn_voice)
        self.btn_start.setEnabled(False)
        self.tray.showMessage(APP_NAME, "Диктофон пишет: " + source["name"],
                              make_icon(True), 3000)
        self.statusBar().showMessage("Диктофон: " + source["name"])

    def _stop_voice(self, save: bool = True) -> None:
        rec = self._voice
        if rec is None:
            return
        self._voice = None
        self.btn_voice.setText("Диктофон")
        self.btn_voice.setObjectName("mic")
        self.btn_voice.style().polish(self.btn_voice)
        self.btn_start.setEnabled(True)
        if save:
            self.statusBar().showMessage("Сохранение диктофона…")
            rec.stop()
        else:
            rec.stop()

    @Slot(str)
    def _on_voice_finished(self, path: str) -> None:
        self.statusBar().showMessage("Диктофон сохранён: " + path, 20000)
        self.tray.showMessage(APP_NAME, "Диктофон сохранён", make_icon(), 5000)
        box = QMessageBox(self)
        box.setWindowTitle("Запись голоса готова")
        box.setIcon(QMessageBox.Information)
        box.setText("Файл сохранён:" + chr(10) + path)
        open_btn = box.addButton("Открыть папку", QMessageBox.AcceptRole)
        box.addButton("Закрыть", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is open_btn:
            self._open_in_explorer(path)

    @Slot(str)
    def _on_voice_failed(self, message: str) -> None:
        self.statusBar().showMessage("Диктофон: " + message, 20000)
        QMessageBox.critical(self, "Диктофон не записал звук", message)

    # ================================================================== shot
    def _shot_button_clicked(self) -> None:
        self._screenshot_menu(self.btn_shot.mapToGlobal(
            self.btn_shot.rect().bottomLeft()))

    def _screenshot_menu(self, pos) -> None:
        """Выбор места снимка: весь экран, область, окно, новое выделение."""
        menu = QMenu(self)
        act_full = QAction("Весь экран", menu)
        act_region = QAction("Выбранная область", menu)
        act_window = QAction("Окно приложения…", menu)
        act_pick = QAction("Выделить на экране…", menu)
        act_region.setEnabled(bool(self._settings.get("last_region")))
        for a in (act_full, act_region, act_window, act_pick):
            menu.addAction(a)
        chosen = {"r": None}
        act_full.triggered.connect(lambda: chosen.update(r="full"))
        act_region.triggered.connect(lambda: chosen.update(r="region"))
        act_window.triggered.connect(lambda: chosen.update(r="window"))
        act_pick.triggered.connect(lambda: chosen.update(r="pick"))
        menu.exec(pos)

        if chosen["r"] == "full":
            self.hide()
            QTimer.singleShot(150, lambda: self._capture(
                shots.full_screen_region(), True))
        elif chosen["r"] == "region":
            self.hide()
            QTimer.singleShot(150, lambda: self._capture(self._region(), True))
        elif chosen["r"] == "window":
            self._pick_window_capture()
        elif chosen["r"] == "pick":
            self._pick_region_now_capture()

    def _pick_region_now_capture(self) -> None:
        """Скрываем окно, показываем оверлей, снимаем выделенное."""
        self.hide()
        QTimer.singleShot(150, self._pick_and_capture)

    def _pick_and_capture(self) -> None:
        region = self._pick_region_now(accept_text="Снимок")
        if region is None:
            return
        QTimer.singleShot(150, lambda: self._capture(region, False))

    def _pick_window_capture(self) -> None:
        self.hide()
        QTimer.singleShot(150, self._pick_window_and_capture)

    def _pick_window_and_capture(self) -> None:
        region = self._pick_window_now(accept_text="Снимок")
        if region is None:
            return
        QTimer.singleShot(150, lambda: self._capture(region, False))

    def _take_screenshot(self) -> None:
        """Быстрый снимок без диалогов: хоткей и кнопка на индикаторе."""
        if self._session is not None:
            self._capture(self._region())
            return
        visible = self.isVisible()
        self.hide()  # окно не должно попасть в собственный снимок
        QTimer.singleShot(150, lambda: self._capture(self._region(), visible))

    def _capture(self, region: dict, restore: bool = False) -> None:
        folder = self._settings.get("output_dir", "")
        if not folder:
            self._show_settings()
            if restore:
                self._show_window()
            return
        try:
            path = shots.save(region, folder)
        except Exception as exc:
            QMessageBox.critical(self, "Снимок не удался", str(exc))
            return
        finally:
            if restore:
                self._show_window()
        self.statusBar().showMessage("Снимок сохранён: " + path, 15000)
        self.tray.showMessage(APP_NAME, "Снимок сохранён", make_icon(), 3000)

    # ============================================================== settings
    def _show_settings(self) -> None:
        dlg = SettingsDialog(self._settings, self)
        if dlg.exec():
            self._settings = dlg.settings()
            self._mode = self._settings.get("capture_mode", self._mode)
            self._window_hwnd = int(self._settings.get("last_window_hwnd") or 0)
            self._refresh_audio_sources()
            self._restore_labels()
            self._setup_hotkeys()
            self.statusBar().showMessage("Настройки сохранены", 6000)
        dlg.deleteLater()

    def _open_output_dir(self) -> None:
        folder = Path(self._settings.get("output_dir", ""))
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except Exception as exc:
            QMessageBox.warning(self, "Папка недоступна", str(exc))
            return
        self._open_in_explorer(str(folder))

    @staticmethod
    def _open_in_explorer(path: str) -> None:
        target = Path(path)
        try:
            if target.is_file():
                subprocess.Popen(["explorer", "/select,", str(target)])
            else:
                subprocess.Popen(["explorer", str(target)])
        except Exception:
            pass

    # ================================================================ close
    def closeEvent(self, event) -> None:  # noqa: N802
        """Крестик сворачивает в трей; выход — через меню трей или «Выход»."""
        if self._settings.get("minimize_to_tray", True) and self.tray.isVisible():
            event.ignore()
            self.hide()
            self.tray.showMessage(
                APP_NAME,
                "Программа работает в трее (правый клик — меню)",
                make_icon(), 4000)
            return
        event.accept()
