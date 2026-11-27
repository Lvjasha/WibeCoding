"""Диалог выгрузки: диапазон дат и формат файла."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (QComboBox, QDateEdit, QDialog, QHBoxLayout,
                               QLabel, QPushButton, QVBoxLayout, QWidget)

import export as export_mod
from settings import Settings
from ui import MUTED, make_icon


class ExportDialog(QDialog):
    """Спрашивает период и формат; папку берёт из настроек."""

    def __init__(self, settings: Settings, days: int = 1,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle("Сохранить логи за период")
        self.setWindowIcon(make_icon())
        self.setModal(True)
        self.setMinimumWidth(420)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 16)
        root.setSpacing(12)

        title = QLabel("Сохранить логи за период")
        title.setObjectName("h2")
        root.addWidget(title)

        folder = str(settings.get("export_dir") or "").strip()
        hint = QLabel(f"Папка: {export_mod.short_path(Path(folder))}" if folder
                      else "Папка не выбрана — она будет запрошена после подтверждения.")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        hint.setToolTip(folder)
        root.addWidget(hint)

        dates = QHBoxLayout()
        dates.setSpacing(8)
        today = QDate.currentDate()
        self.date_from = QDateEdit()
        self.date_from.setCalendarPopup(True)
        self.date_from.setDisplayFormat("dd.MM.yyyy")
        self.date_from.setDate(today.addDays(-(max(1, days) - 1)))
        self.date_to = QDateEdit()
        self.date_to.setCalendarPopup(True)
        self.date_to.setDisplayFormat("dd.MM.yyyy")
        self.date_to.setDate(today)
        dates.addWidget(QLabel("с"))
        dates.addWidget(self.date_from)
        dates.addWidget(QLabel("по"))
        dates.addWidget(self.date_to)
        dates.addStretch(1)
        root.addLayout(dates)

        formats = QHBoxLayout()
        formats.setSpacing(8)
        formats.addWidget(QLabel("Формат"))
        self.format_box = QComboBox()
        for key, caption in export_mod.FORMATS:
            self.format_box.addItem(caption, key)
        current = export_mod.normalize_format(settings.get("export_format", "csv"))
        index = self.format_box.findData(current)
        self.format_box.setCurrentIndex(max(0, index))
        formats.addWidget(self.format_box, 1)
        root.addLayout(formats)

        note = QLabel("Сохранятся два файла: лог действий и сводный отчёт.")
        note.setStyleSheet(f"color: {MUTED}; font: 11px 'Segoe UI';")
        root.addWidget(note)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Отмена")
        cancel.setObjectName("ghost")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        save = QPushButton("Сохранить")
        save.setObjectName("primary")
        save.setDefault(True)
        save.clicked.connect(self.accept)
        buttons.addWidget(save)
        root.addLayout(buttons)

    def range(self) -> tuple[date, date]:
        start = self.date_from.date()
        end = self.date_to.date()
        start_d = date(start.year(), start.month(), start.day())
        end_d = date(end.year(), end.month(), end.day())
        if end_d < start_d:
            start_d, end_d = end_d, start_d
        return start_d, end_d

    def fmt(self) -> str:
        return export_mod.normalize_format(self.format_box.currentData())
