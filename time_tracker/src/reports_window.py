"""Окно отчётов: время по программам, окнам и вкладкам за период."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path

from PySide6.QtCore import QDate, Qt, QTimer
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QDateEdit, QFileDialog,
                               QHBoxLayout, QLabel, QPushButton, QScrollArea,
                               QTabWidget, QVBoxLayout, QWidget)

import db as db_mod
import export as export_mod
import uia
from fmt import fmt_date, fmt_total, plural
from settings import Settings
from ui import ACCENT, GREEN, MUTED, RED, Card, make_icon
from widgets import DayChart, EmptyState, StatCard, TimeRow, divider

def _opened_text(opened: float) -> str:
    """Дата и время самого раннего открытия окна."""
    if not opened:
        return ""
    return datetime.fromtimestamp(float(opened)).strftime("%d.%m.%Y %H:%M")


# id -> (подпись, дней)
PERIODS = [
    ("today", "Сегодня", 1),
    ("d2", "2 дня", 2),
    ("d3", "3 дня", 3),
    ("d4", "4 дня", 4),
    ("week", "Неделя", 7),
    ("month", "Месяц", 30),
]


class ReportsWindow(QWidget):
    """Сводные отчёты по времени."""

    def __init__(self, database: db_mod.Database, settings: Settings | None = None,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.db = database
        self.settings = settings
        self.setWindowTitle("Отчёты — Учёт времени")
        self.setWindowIcon(make_icon())
        self.setObjectName("root")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.resize(880, 720)

        self._period = "today"
        self._anchor = date.today()
        self._rows: list[QWidget] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 16)
        root.setSpacing(12)

        header = QHBoxLayout()
        title = QLabel("Отчёты")
        title.setObjectName("h1")
        header.addWidget(title)
        header.addStretch(1)

        self.btn_prev = QPushButton("‹")
        self.btn_prev.setFixedWidth(34)
        self.btn_prev.setToolTip("Предыдущий период")
        self.btn_prev.clicked.connect(lambda: self._shift(-1))
        header.addWidget(self.btn_prev)

        self.range_label = QLabel("")
        self.range_label.setObjectName("muted")
        self.range_label.setAlignment(Qt.AlignCenter)
        self.range_label.setMinimumWidth(180)
        header.addWidget(self.range_label)

        self.btn_next = QPushButton("›")
        self.btn_next.setFixedWidth(34)
        self.btn_next.setToolTip("Следующий период")
        self.btn_next.clicked.connect(lambda: self._shift(1))
        header.addWidget(self.btn_next)

        self.btn_reset = QPushButton("Сбросить")
        self.btn_reset.setObjectName("ghost")
        self.btn_reset.clicked.connect(self._reset)
        header.addWidget(self.btn_reset)

        self.btn_export = QPushButton("Сохранить в папку…")
        self.btn_export.setObjectName("ghost")
        self.btn_export.setToolTip("Выгрузить отчёт за этот период в CSV-файл")
        self.btn_export.clicked.connect(self.choose_export_folder)
        header.addWidget(self.btn_export)
        root.addLayout(header)

        self._export_status = QLabel("")
        self._export_status.setObjectName("muted")
        self._export_status.setVisible(False)
        root.addWidget(self._export_status)

        if settings is None:
            self.btn_export.setVisible(False)

        periods = QHBoxLayout()
        periods.setSpacing(6)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        for key, caption, _ in PERIODS:
            btn = QPushButton(caption)
            btn.setCheckable(True)
            btn.setObjectName("ghost")
            btn.setProperty("period", key)
            btn.clicked.connect(lambda _=False, k=key: self._set_period(k))
            self._group.addButton(btn)
            periods.addWidget(btn)
        periods.addStretch(1)

        self.custom_toggle = QPushButton("Свой период")
        self.custom_toggle.setCheckable(True)
        self.custom_toggle.setObjectName("ghost")
        self.custom_toggle.clicked.connect(self._toggle_custom)
        periods.addWidget(self.custom_toggle)
        root.addLayout(periods)

        custom = QHBoxLayout()
        custom.setSpacing(8)
        self.date_from = QDateEdit()
        self.date_from.setCalendarPopup(True)
        self.date_from.setDisplayFormat("dd.MM.yyyy")
        self.date_from.setDate(QDate.currentDate())
        self.date_from.dateChanged.connect(self._custom_changed)
        self.date_to = QDateEdit()
        self.date_to.setCalendarPopup(True)
        self.date_to.setDisplayFormat("dd.MM.yyyy")
        self.date_to.setDate(QDate.currentDate())
        self.date_to.dateChanged.connect(self._custom_changed)
        custom.addWidget(QLabel("с"))
        custom.addWidget(self.date_from)
        custom.addWidget(QLabel("по"))
        custom.addWidget(self.date_to)
        custom.addStretch(1)
        self._custom_row = QWidget()
        self._custom_row.setLayout(custom)
        self._custom_row.setVisible(False)
        root.addWidget(self._custom_row)

        stats = QHBoxLayout()
        stats.setSpacing(10)
        self.card_total = StatCard("Всего в фокусе", ACCENT)
        self.card_apps = StatCard("Программ", GREEN)
        self.card_tabs = StatCard("Окон и вкладок", "#a78bfa")
        stats.addWidget(self.card_total)
        stats.addWidget(self.card_apps)
        stats.addWidget(self.card_tabs)
        root.addLayout(stats)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._make_page("apps"), "Программы")
        self.tabs.addTab(self._make_page("windows"), "Окна и вкладки")
        self.tabs.addTab(self._make_page("days"), "По дням")
        self.tabs.currentChanged.connect(lambda _: self._render())
        root.addWidget(self.tabs, 1)

        self._sync_buttons()
        self._render()

        self._auto = QTimer(self)
        self._auto.setInterval(8000)
        self._auto.timeout.connect(self._maybe_refresh)
        self._auto.start()

    # ------------------------------------------------------------------ UI
    def showEvent(self, event):  # noqa: N802 - Qt API
        super().showEvent(event)
        self._render()

    def closeEvent(self, event):  # noqa: N802 - Qt API
        """Крестик прячет окно: учёт времени продолжается в фоне."""
        event.ignore()
        self.hide()

    def _make_page(self, kind: str) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 10, 0, 0)
        layout.setSpacing(10)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        inner = QVBoxLayout(content)
        inner.setContentsMargins(0, 0, 8, 0)
        inner.setSpacing(0)
        inner.addStretch(1)
        scroll.setWidget(content)

        if kind == "days":
            self.chart = DayChart()
            layout.addWidget(self.chart)

        card = Card()
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 8, 16, 8)
        card_layout.addWidget(scroll)
        layout.addWidget(card, 1)

        setattr(self, f"_content_{kind}", content)
        setattr(self, f"_layout_{kind}", inner)
        setattr(self, f"_scroll_{kind}", scroll)
        return page

    def _sync_buttons(self) -> None:
        for btn in self._group.buttons():
            btn.setChecked(btn.property("period") == self._period)

    def select_period(self, key: str, tab: int | None = None) -> None:
        """Публичный вход из меню трея: период, вкладка, перерисовка."""
        if tab is not None:
            self.tabs.setCurrentIndex(tab)
        if key == "custom":
            self.custom_toggle.setChecked(True)
            self._toggle_custom()
        else:
            self._set_period(key)
        self._render()

    # -------------------------------------------------------------- период
    def _set_period(self, key: str) -> None:
        self._period = key
        self._anchor = date.today()
        self.custom_toggle.setChecked(False)
        self._custom_row.setVisible(False)
        self._sync_buttons()
        self._render()

    def _toggle_custom(self) -> None:
        visible = self.custom_toggle.isChecked()
        self._custom_row.setVisible(visible)
        if visible:
            self._period = "custom"
            for btn in self._group.buttons():
                btn.setChecked(False)
            self._render()
        else:
            self._set_period("today")

    def _custom_changed(self) -> None:
        if self._period == "custom":
            self._render()

    def _shift(self, delta: int) -> None:
        if self._period == "custom":
            span = self.date_from.date().daysTo(self.date_to.date()) + 1
            self.date_from.setDate(self.date_from.date().addDays(delta * span))
            self.date_to.setDate(self.date_to.date().addDays(delta * span))
            return
        days = dict((k, d) for k, _, d in PERIODS)[self._period]
        self._anchor = self._anchor + timedelta(days=delta * days)
        if self._anchor > date.today():
            self._anchor = date.today()
        self._render()

    def _reset(self) -> None:
        self._set_period("today")

    def _range(self) -> tuple[date, date]:
        if self._period == "custom":
            start = self.date_from.date()
            end = self.date_to.date()
            start_d = date(start.year(), start.month(), start.day())
            end_d = date(end.year(), end.month(), end.day())
            if end_d < start_d:
                start_d, end_d = end_d, start_d
            return start_d, end_d
        days = dict((k, d) for k, _, d in PERIODS)[self._period]
        return self._anchor - timedelta(days=days - 1), self._anchor

    def _bounds(self) -> tuple[float, float]:
        start_day, end_day = self._range()
        start = datetime.combine(start_day, datetime.min.time()).timestamp()
        end = datetime.combine(end_day + timedelta(days=1), datetime.min.time()).timestamp()
        now = datetime.now().timestamp()
        return start, min(end, now + 1)

    def _maybe_refresh(self) -> None:
        if self.isVisible() and self._range()[1] >= date.today():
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

    def choose_export_folder(self) -> None:
        if self.settings is None:
            return
        chosen = QFileDialog.getExistingDirectory(
            self, "Куда сохранять логи и отчёты", export_mod.start_dir(self.settings))
        if not chosen:
            return
        self.settings.set("export_dir", chosen)
        self.export_now()

    def export_now(self) -> None:
        folder = self._export_folder()
        if folder is None:
            self.choose_export_folder()
            return
        start_day, end_day = self._range()
        try:
            path = export_mod.export_report(self.db, start_day, end_day, folder,
                                            self._export_format())
        except OSError as exc:
            self._show_status(f"Не удалось сохранить: {exc}", RED)
            return
        self._show_status(f"Сохранено: {path.name}", GREEN)

    def _export_format(self) -> str:
        if self.settings is None:
            return "csv"
        return export_mod.normalize_format(self.settings.get("export_format", "csv"))

    def _show_status(self, text: str, color: str) -> None:
        self._export_status.setText(text)
        self._export_status.setStyleSheet(f"color: {color}; font: 11px 'Segoe UI';")
        self._export_status.setVisible(True)
        QTimer.singleShot(6000, lambda: self._export_status.setVisible(False))

    # -------------------------------------------------------------- отрисовка
    def _clear(self, kind: str) -> None:
        layout = getattr(self, f"_layout_{kind}")
        while layout.count() > 1:
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()

    def _add(self, kind: str, widget: QWidget) -> None:
        layout = getattr(self, f"_layout_{kind}")
        layout.insertWidget(layout.count() - 1, widget)

    def _render(self) -> None:
        if not self.isVisible():
            return

        start_day, end_day = self._range()
        start, end = self._bounds()
        if start_day == end_day:
            self.range_label.setText(fmt_date(start_day))
        else:
            self.range_label.setText(f"{fmt_date(start_day)} — {fmt_date(end_day)}")

        total = self.db.total("focus", start, end)
        apps = self.db.by_app("focus", start, end)
        windows = self.db.by_window("focus", start, end)
        days = self.db.by_day("focus", start, end)
        open_total = self.db.total("open", start, end)

        span_days = (end_day - start_day).days + 1
        self.card_total.set_value(fmt_total(total),
                                  f"окна открыты: {fmt_total(open_total)}")
        self.card_apps.set_value(str(len(apps)),
                                 f"в среднем {fmt_total(total / max(1, span_days))} в день")
        self.card_tabs.set_value(str(len(windows)), f"за {span_days} дн.")

        self._render_apps(apps, total)
        self._render_windows(windows, total)
        self._render_days(days, start_day, end_day, span_days)

    def _render_apps(self, apps, total: float) -> None:
        self._clear("apps")
        if not apps:
            self._add("apps", EmptyState(
                "Пока нет данных за этот период.\n"
                "Учёт запускается автоматически вместе с программой."))
            return
        peak = apps[0][1] or 1.0
        for index, (app, secs, count) in enumerate(apps):
            if index:
                self._add("apps", divider())
            row = TimeRow(app, f"{plural(count, 'интервал', 'интервала', 'интервалов')}"
                               f" · {fmt_total(secs)}",
                          ACCENT if index < 3 else "#5b6478")
            row.set_ratio(secs / peak)
            share = secs / total * 100 if total else 0
            row.set_value(secs, tooltip=f"{share:.0f}% от всего времени")
            self._add("apps", row)

    def _render_windows(self, windows, total: float) -> None:
        self._clear("windows")
        if not windows:
            self._add("windows", EmptyState("Нет данных об окнах и вкладках."))
            return
        peak = windows[0][2] or 1.0
        for index, (label, app, secs, count, url, heading, opened) in enumerate(windows[:300]):
            if index:
                self._add("windows", divider())
            subtitle = (f"{app} · "
                        f"{plural(count, 'интервал', 'интервала', 'интервалов')}"
                        + (f" · открыто {_opened_text(opened)}" if opened else ""))
            row = TimeRow(label or app, subtitle,
                          "#a78bfa" if index < 3 else "#5b6478")
            if heading:
                row.set_heading(heading)
            if url:
                row.set_link(url, uia.short_url(url, 96))
            row.set_ratio(secs / peak)
            row.set_value(secs)
            self._add("windows", row)

    def _render_days(self, days, start_day: date, end_day: date, span_days: int) -> None:
        self._clear("days")

        by_date = {d: (secs, top, tab) for d, secs, top, tab, _, _ in days}
        items: list[tuple[str, float]] = []
        cursor = start_day
        while cursor <= end_day:
            key = cursor.isoformat()
            items.append((cursor.strftime("%d.%m"), by_date.get(key, (0.0, "", ""))[0]))
            cursor += timedelta(days=1)

        if span_days > 31:
            items = items[-31:]
        self.chart.set_items(items)

        if not days:
            self._add("days", EmptyState("Нет данных за выбранный период."))
            return

        peak = max(secs for _, secs, _, _, _, _ in days) or 1.0
        for index, (day_key, secs, top, tab, url, heading) in enumerate(days):
            if index:
                self._add("days", divider())
            try:
                day = datetime.strptime(day_key, "%Y-%m-%d").date()
            except ValueError:
                continue
            subtitle = f"{top}" + (f" · {tab}" if tab and tab != top else "")
            row = TimeRow(fmt_date(day), subtitle,
                          ACCENT if index < 3 else "#5b6478")
            if heading:
                row.set_heading(heading)
            if url:
                row.set_link(url, uia.short_url(url, 96))
            row.set_ratio(secs / peak)
            row.set_value(secs)
            self._add("days", row)
