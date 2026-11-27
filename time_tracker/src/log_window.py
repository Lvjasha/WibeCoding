"""Окно лога: когда и какое окно/вкладка открывались."""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

from PySide6.QtCore import QDate, Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDateEdit, QFileDialog,
                               QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QScrollArea, QVBoxLayout, QWidget)

import db as db_mod
import export as export_mod
import uia
from fmt import day_bounds, fmt_date_full, fmt_duration, fmt_hms, plural
from settings import Settings
from ui import (ACCENT, GREEN, MUTED, RED, TEXT, Avatar, Card, ElidedLabel,
                LinkLabel, make_icon)
from widgets import Tag, divider

_KIND_LABEL = {
    "open": ("открыто окно", ACCENT),
    "tab": ("новая вкладка", GREEN),
}


class LogRow(QWidget):
    """Одна запись лога: время, программа, окно/вкладка, длительность."""

    def __init__(self, event: db_mod.Event, duration: float, live: bool,
                 parent: QWidget | None = None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 9, 14, 9)
        layout.setSpacing(12)

        time_label = QLabel(fmt_hms(event.ts))
        time_label.setStyleSheet(f"font: 600 12px 'Consolas'; color: {ACCENT};")
        time_label.setFixedWidth(66)
        time_label.setToolTip(datetime.fromtimestamp(event.ts).strftime("%d.%m.%Y %H:%M:%S"))
        layout.addWidget(time_label, 0, Qt.AlignTop)

        layout.addWidget(Avatar(event.app, 28), 0, Qt.AlignTop)

        center = QVBoxLayout()
        center.setSpacing(2)
        center.setContentsMargins(0, 0, 0, 0)

        title = ElidedLabel(event.label or event.app)
        title.setStyleSheet("font: 600 12px 'Segoe UI';")
        title.setToolTip(event.title or event.label)
        center.addWidget(title)

        if event.heading:
            heading = ElidedLabel(event.heading)
            heading.setStyleSheet(f"color: {TEXT}; font: 12px 'Segoe UI';")
            heading.setToolTip(event.heading)
            center.addWidget(heading)

        meta = QHBoxLayout()
        meta.setSpacing(8)
        meta.setContentsMargins(0, 0, 0, 0)
        app_label = QLabel(event.app)
        app_label.setStyleSheet(f"color: {MUTED}; font: 11px 'Segoe UI';")
        meta.addWidget(app_label)
        if event.is_browser:
            kind_text, kind_color = "вкладка", GREEN
        else:
            kind_text, kind_color = _KIND_LABEL.get(event.kind, _KIND_LABEL["open"])
        meta.addWidget(Tag(kind_text, kind_color))
        if event.url:
            link = LinkLabel("")
            link.set_url(event.url, uia.short_url(event.url, 80))
            meta.addWidget(link, 1)
        elif event.is_browser and event.title and event.label != event.title:
            full = ElidedLabel(event.title)
            full.setStyleSheet("color: #6f7889; font: 11px 'Segoe UI';")
            full.setToolTip(event.title)
            meta.addWidget(full, 1)
        meta.addStretch(1)
        center.addLayout(meta)
        layout.addLayout(center, 1)

        if duration > 0:
            dur = QLabel("сейчас" if live else fmt_duration(duration))
            color = GREEN if live else MUTED
            dur.setStyleSheet(f"color: {color}; font: 11px 'Consolas';")
            dur.setAlignment(Qt.AlignRight | Qt.AlignTop)
            dur.setToolTip("Окно было в фокусе это время")
            layout.addWidget(dur, 0, Qt.AlignTop)


class LogWindow(QWidget):
    """Лог открытий окон и вкладок по дням."""

    def __init__(self, database: db_mod.Database, settings: Settings | None = None,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.db = database
        self.settings = settings
        self.setWindowTitle("Лог действий — Учёт времени")
        self.setWindowIcon(make_icon())
        self.setObjectName("root")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.resize(780, 640)

        self._day = date.today()
        self._rows: list[QWidget] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 16)
        root.setSpacing(12)

        header = QHBoxLayout()
        header.setSpacing(8)
        title = QLabel("Лог действий")
        title.setObjectName("h1")
        header.addWidget(title)
        header.addStretch(1)

        self.btn_export = QPushButton("Сохранить в папку…")
        self.btn_export.setObjectName("ghost")
        self.btn_export.setToolTip("Выгрузить лог за этот день в CSV-файл")
        self.btn_export.clicked.connect(self.choose_export_folder)

        self.btn_prev = QPushButton("‹")
        self.btn_prev.setFixedWidth(34)
        self.btn_prev.setToolTip("Предыдущий день")
        self.btn_prev.clicked.connect(lambda: self._shift(-1))
        header.addWidget(self.btn_prev)

        self.date_edit = QDateEdit()
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("dd.MM.yyyy")
        self.date_edit.setDate(QDate.currentDate())
        self.date_edit.dateChanged.connect(self._on_date_changed)
        header.addWidget(self.date_edit)

        self.btn_next = QPushButton("›")
        self.btn_next.setFixedWidth(34)
        self.btn_next.setToolTip("Следующий день")
        self.btn_next.clicked.connect(lambda: self._shift(1))
        header.addWidget(self.btn_next)

        self.btn_today = QPushButton("Сегодня")
        self.btn_today.setObjectName("ghost")
        self.btn_today.clicked.connect(self._go_today)
        header.addWidget(self.btn_today)
        header.addWidget(self.btn_export)
        root.addLayout(header)

        self._subtitle = QLabel("")
        self._subtitle.setObjectName("muted")
        root.addWidget(self._subtitle)

        self._export_bar = QWidget()
        bar = QHBoxLayout(self._export_bar)
        bar.setContentsMargins(0, 0, 0, 0)
        bar.setSpacing(8)
        self._folder_label = ElidedLabel("")
        self._folder_label.setObjectName("muted")
        bar.addWidget(self._folder_label, 1)

        self.auto_export = QCheckBox("Сохранять автоматически")
        self.auto_export.setToolTip(
            "Обновлять log-… и report-… за сегодня в этой папке при каждом изменении")
        self.auto_export.toggled.connect(self._toggle_auto_export)
        bar.addWidget(self.auto_export)

        self.format_box = QComboBox()
        self.format_box.setToolTip("Формат сохраняемых файлов")
        self.format_box.setFixedWidth(126)
        for key, caption in export_mod.FORMATS:
            self.format_box.addItem(caption, key)
        self.format_box.currentIndexChanged.connect(self._format_changed)
        bar.addWidget(self.format_box)

        self.btn_export_now = QPushButton("Сохранить сейчас")
        self.btn_export_now.setObjectName("ghost")
        self.btn_export_now.clicked.connect(self.export_now)
        bar.addWidget(self.btn_export_now)
        root.addWidget(self._export_bar)

        self._export_status = QLabel("")
        self._export_status.setObjectName("muted")
        self._export_status.setVisible(False)
        root.addWidget(self._export_status)

        if settings is None:
            self._export_bar.setVisible(False)
            self.btn_export.setVisible(False)

        filters = QHBoxLayout()
        filters.setSpacing(10)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Поиск по программе, окну или заголовку страницы…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._render)
        filters.addWidget(self.search, 1)

        self.mode = QComboBox()
        self.mode.addItem("Все записи", "all")
        self.mode.addItem("Только браузер", "browser")
        self.mode.addItem("Только программы", "apps")
        self.mode.currentIndexChanged.connect(self._render)
        filters.addWidget(self.mode)
        root.addLayout(filters)

        card = Card()
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(0, 4, 0, 4)
        card_layout.setSpacing(0)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._content = QWidget()
        self._content_layout = QVBoxLayout(self._content)
        self._content_layout.setContentsMargins(0, 0, 0, 0)
        self._content_layout.setSpacing(0)
        self._content_layout.addStretch(1)
        self.scroll.setWidget(self._content)
        card_layout.addWidget(self.scroll)
        root.addWidget(card, 1)

        self._auto = QTimer(self)
        self._auto.setInterval(5000)
        self._auto.timeout.connect(self._maybe_refresh)
        self._auto.start()

    # ---------------------------------------------------------------- данные
    def showEvent(self, event):  # noqa: N802 - Qt API
        super().showEvent(event)
        self._sync_export_bar()
        self._render()

    def closeEvent(self, event):  # noqa: N802 - Qt API
        """Крестик прячет окно: программа продолжает учитывать время."""
        event.ignore()
        self.hide()

    def _on_date_changed(self, qdate: QDate) -> None:
        self._day = date(qdate.year(), qdate.month(), qdate.day())
        self._render()

    def _shift(self, delta: int) -> None:
        self.date_edit.setDate(self.date_edit.date().addDays(delta))

    def _go_today(self) -> None:
        self.date_edit.setDate(QDate.currentDate())

    def _maybe_refresh(self) -> None:
        if self.isVisible() and self._day == date.today():
            self._render()

    # --------------------------------------------------------------- экспорт
    def _export_folder(self) -> Path | None:
        if self.settings is None:
            return None
        raw = str(self.settings.get("export_dir") or "").strip()
        if not raw:
            return None
        folder = Path(raw)
        return folder if folder.is_dir() else None

    def _sync_export_bar(self) -> None:
        folder = self._export_folder()
        auto = bool(self.settings.get("export_auto", False)) if self.settings else False
        self.auto_export.blockSignals(True)
        self.auto_export.setChecked(auto and folder is not None)
        self.auto_export.blockSignals(False)
        self.auto_export.setEnabled(folder is not None)
        self.format_box.blockSignals(True)
        fmt = export_mod.normalize_format(
            self.settings.get("export_format", "csv") if self.settings else "csv")
        self.format_box.setCurrentIndex(max(0, self.format_box.findData(fmt)))
        self.format_box.blockSignals(False)
        self.format_box.setEnabled(folder is not None)
        if folder is None:
            self._folder_label.setFullText(
                "Файлы пока не сохраняются — выберите папку кнопкой выше.")
            self._folder_label.setStyleSheet(f"color: {MUTED}; font: 11px 'Segoe UI';")
            self.btn_export_now.setEnabled(False)
        else:
            self._folder_label.setFullText(f"Папка: {export_mod.short_path(folder)}")
            self._folder_label.setToolTip(str(folder))
            self._folder_label.setStyleSheet(
                f"color: {ACCENT}; font: 11px 'Segoe UI';")
            self.btn_export_now.setEnabled(True)

    def _export_format(self) -> str:
        if self.settings is None:
            return "csv"
        return export_mod.normalize_format(self.settings.get("export_format", "csv"))

    def _format_changed(self) -> None:
        if self.settings is None:
            return
        fmt = export_mod.normalize_format(self.format_box.currentData())
        self.settings.set("export_format", fmt)
        if self._export_folder() is not None:
            self.export_now()

    def refresh_export_state(self) -> None:
        """Обновить подпись папки, если её выбрали из меню трея."""
        self._sync_export_bar()

    def choose_export_folder(self) -> None:
        if self.settings is None:
            return
        chosen = QFileDialog.getExistingDirectory(
            self, "Куда сохранять логи и отчёты", export_mod.start_dir(self.settings))
        if not chosen:
            return
        self.settings.set("export_dir", chosen)
        self._sync_export_bar()
        self.export_now()

    def _toggle_auto_export(self, enabled: bool) -> None:
        if self.settings is None:
            return
        self.settings.set("export_auto", bool(enabled))
        if enabled:
            folder = self._export_folder()
            if folder is not None:
                try:
                    export_mod.auto_export(self.db, folder, self._export_format())
                except OSError as exc:
                    self._show_status(f"Не удалось сохранить: {exc}", RED)
                    return
                self._show_status(
                    f"Автосохранение включено: {folder.name or folder}", GREEN)

    def export_now(self) -> None:
        folder = self._export_folder()
        if folder is None:
            self.choose_export_folder()
            return
        mode = self.mode.currentData()
        query = self.search.text().strip()
        try:
            path = export_mod.export_log(self.db, self._day, folder, mode, query,
                                         self._export_format())
        except OSError as exc:
            self._show_status(f"Не удалось сохранить: {exc}", RED)
            return
        self._show_status(f"Сохранено: {path.name}", GREEN)
        self._sync_export_bar()

    def _show_status(self, text: str, color: str) -> None:
        self._export_status.setText(text)
        self._export_status.setStyleSheet(f"color: {color}; font: 11px 'Segoe UI';")
        self._export_status.setVisible(True)
        QTimer.singleShot(6000, lambda: self._export_status.setVisible(False))

    def _clear(self) -> None:
        while self._content_layout.count() > 1:
            item = self._content_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        self._rows.clear()

    def _duration_for(self, event: db_mod.Event, sessions: list[db_mod.Session],
                      now: float) -> tuple[float, bool]:
        """Сколько времени окно было в фокусе после этого события."""
        return export_mod.duration_for_event(event, sessions, now)

    def _render(self) -> None:
        if not self.isVisible():
            return
        self._clear()

        start, end = day_bounds(self._day)
        now = datetime.now().timestamp()
        if self._day == date.today():
            end = now + 1

        events = self.db.events_between(start, end)
        sessions = self.db.sessions_between("focus", start, end)

        query = self.search.text().strip().lower()
        mode = self.mode.currentData()

        shown = 0
        for event in events:
            if mode == "browser" and not event.is_browser:
                continue
            if mode == "apps" and event.is_browser:
                continue
            if query:
                haystack = (f"{event.app} {event.title} {event.label} {event.proc} "
                            f"{event.url} {event.heading}").lower()
                if query not in haystack:
                    continue

            if shown:
                self._add(divider())

            duration, live = self._duration_for(event, sessions, now)
            self._add(LogRow(event, duration, live))
            shown += 1
            if shown >= 600:
                break

        if shown == 0:
            hint = QLabel("За этот день записей нет.\n"
                          "Учёт запускается автоматически — события появятся сами.")
            hint.setAlignment(Qt.AlignCenter)
            hint.setWordWrap(True)
            hint.setStyleSheet(f"color: {MUTED}; font: 13px 'Segoe UI'; padding: 40px;")
            self._add(hint)

        browsers = sum(1 for e in events if e.is_browser)
        total_time = self.db.total("focus", start, end)
        parts = [fmt_date_full(self._day)]
        if events:
            parts.append(plural(len(events), "событие", "события", "событий"))
            parts.append(f"вкладок: {browsers}")
            parts.append(f"активно: {fmt_duration(total_time)}")
        self._subtitle.setText("   ·   ".join(parts))

    def _add(self, widget: QWidget) -> None:
        self._content_layout.insertWidget(self._content_layout.count() - 1, widget)
        self._rows.append(widget)
