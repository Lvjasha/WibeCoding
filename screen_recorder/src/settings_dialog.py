"""Диалог настроек ScreenRecorder."""

from typing import Dict, List, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
    QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
    QMainWindow, QMessageBox, QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

import audio_capture
import settings as settings_mod

from config import APP_VERSION


def _add_sound_sources(layout: QFormLayout, sources: List[dict]) -> None:
    """Создаёт чекбоксы для источников звука."""
    layout.addRow(QLabel("Можно выбрать несколько."))
    layout.addRow("")
    for src in sources:
        cb = QCheckBox(src["name"])
        cb.setProperty("source", src)
        layout.addRow(cb)


class SettingsDialog(QDialog):
    """Возвращает обновлённый словарь настроек при OK."""

    def __init__(self, settings: Dict, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowTitle("Настройки")
        self.setMinimumWidth(460)
        self._s = dict(settings)
        self._sources = audio_capture.list_sources()

        # --- output dir ---
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        form.setFormAlignment(Qt.AlignTop)

        # --- Output ---
        grp = QGroupBox("Вывод")
        l = QFormLayout()
        self.ed_dir = QLineEdit(self._s.get("output_dir", ""))
        self.btn_dir = QPushButton("...")
        self.btn_dir.clicked.connect(self._pick_dir)
        d = QHBoxLayout()
        d.addWidget(self.ed_dir)
        d.addWidget(self.btn_dir)
        row_w = QWidget()
        row_w.setLayout(d)
        l.addRow("Папка сохранений:", row_w)

        self.sb_fps = QSpinBox()
        self.sb_fps.setRange(1, 120)
        self.sb_fps.setValue(int(self._s.get("fps", 30)))
        l.addRow("Частота кадров:", self.sb_fps)

        self.cb_br = QComboBox()
        for v in ("4M", "8M", "16M", "50M"):
            self.cb_br.addItem(v)
        self.cb_br.setCurrentText(str(self._s.get("video_bitrate", "8M")))
        l.addRow("Битрейт видео:", self.cb_br)

        grp.setLayout(l)

        # --- Audio ---
        grp_a = QGroupBox("Звук")
        al = QFormLayout()
        self.cb_audio = QComboBox()
        self.cb_audio.addItem("Нет", "")
        self.cb_audio.addItem("Системный звук", "system")
        for i, src in enumerate(self._sources):
            if src["kind"] == "mic":
                self.cb_audio.addItem(f"Микрофон {i+1}: {src['name']}", src)
        sel_kind = self._s.get("audio_enabled", True)
        if not sel_kind:
            self.cb_audio.setCurrentIndex(0)
        else:
            sk = self._s.get("record_system_sound")
            sm = self._s.get("record_microphone")
            sn = self._s.get("microphone_name")
            found = False
            for i in range(1, self.cb_audio.count()):
                item = self.cb_audio.itemData(i)
                if item == "system" and sk:
                    self.cb_audio.setCurrentIndex(i)
                    found = True
                    break
                if isinstance(item, dict) and item.get("name") == sn and sm:
                    self.cb_audio.setCurrentIndex(i)
                    found = True
                    break
            if not found:
                self.cb_audio.setCurrentIndex(1)
        al.addRow("Запись звука:", self.cb_audio)
        grp_a.setLayout(al)

        # --- Hotkeys ---
        grp_h = QGroupBox("Горячие клавиши")
        hl = QFormLayout()
        self.ed_h_start = QLineEdit(str(self._s.get("hotkey_start", "F9")))
        self.ed_h_stop = QLineEdit(str(self._s.get("hotkey_stop", "F10")))
        self.ed_h_shot = QLineEdit(str(self._s.get("hotkey_screenshot", "F11")))
        hl.addRow("Начать запись:", self.ed_h_start)
        hl.addRow("Остановить запись:", self.ed_h_stop)
        hl.addRow("Снимок экрана:", self.ed_h_shot)
        grp_h.setLayout(hl)

        # --- Misc ---
        grp_m = QGroupBox("Прочее")
        ml = QFormLayout()
        self.sb_countdown = QSpinBox()
        self.sb_countdown.setRange(0, 60)
        self.sb_countdown.setValue(int(self._s.get("countdown_seconds", 3)))
        ml.addRow("Таймер перед записью (сек):", self.sb_countdown)
        grp_m.setLayout(ml)

        # --- Buttons ---
        btns = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel,
            Qt.Horizontal, self,
            accepted=self.accept,
            rejected=self.reject,
        )

        root = QVBoxLayout(self)
        root.addWidget(grp)
        root.addWidget(grp_a)
        root.addWidget(grp_h)
        root.addWidget(grp_m)
        root.addWidget(btns)

    def _pick_dir(self) -> None:
        d = QFileDialog(self)
        d.setFileMode(QFileDialog.Directory)
        d.setOption(QFileDialog.ShowDirsOnly, True)
        if d.exec():
            self.ed_dir.setText(d.selectedFiles()[0])

    def settings(self) -> Dict:
        s = dict(self._s)
        s["output_dir"] = self.ed_dir.text().strip() or str(self._s.get("output_dir", ""))
        s["fps"] = self.sb_fps.value()
        s["video_bitrate"] = self.cb_br.currentText()
        idx = self.cb_audio.currentIndex()
        kind = self.cb_audio.itemData(idx)
        s["audio_enabled"] = kind != ""
        if kind == "system":
            s["record_system_sound"] = True
            s["record_microphone"] = False
        elif isinstance(kind, dict):
            s["record_system_sound"] = False
            s["record_microphone"] = True
            s["microphone_id"] = kind["id"]
            s["microphone_name"] = kind["name"]
        else:
            s["record_system_sound"] = False
            s["record_microphone"] = False
        s["hotkey_start"] = self.ed_h_start.text().strip() or "F9"
        s["hotkey_stop"] = self.ed_h_stop.text().strip() or "F10"
        s["hotkey_screenshot"] = self.ed_h_shot.text().strip() or "F11"
        s["countdown_seconds"] = self.sb_countdown.value()
        err = settings_mod.save_settings(s)
        if err:
            QMessageBox.warning(self, "Ошибка записи настроек", err)
        return s
