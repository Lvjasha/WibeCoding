"""Окно настроек питомца."""

from __future__ import annotations

import time
from dataclasses import replace

from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTime, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton,
                               QScrollArea, QSizePolicy, QSlider, QSpinBox, QTabWidget,
                               QTimeEdit, QVBoxLayout, QWidget)

from .agent.llm import probe
from .audio import audio_devices
from .config import MAX_SCALE, MIN_SCALE, SCENE_H, SCENE_W
from .engine import PetController
from .schedule import (ACTIONS, ACTION_KEYS, ScheduleConfig, ScheduleEntry, Reminder,
                       format_hhmm, parse_hhmm, now_minutes, today_key, new_id)
from .settings import Settings
from .species import LINES, SPECIES, STAGES, stage_for_level, species_of
from .state import PetState, format_duration, xp_for_level
from .ui import (ACCENT, BAD, BORDER, CARD, GOOD, MUTED, STYLE, TEXT, WARN, Card, Chip, NeedBar,
                 PetPreview, SettingRow, SpeciesCard, Switch, section_title, separator,
                 value_label)

# Проверенные модели: маленькие отвечают быстро даже на процессоре.
AI_MODELS = (
    "qwen2.5:1.5b",
    "qwen2.5:3b",
    "llama3.2:3b",
    "gemma2:2b",
    "phi3.5:3.8b",
)


class LevelBar(QWidget):
    """Полоса опыта до следующего уровня."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(10)
        self.progress = 0.0

    def set_progress(self, value: float) -> None:
        self.progress = max(0.0, min(1.0, value))
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#262c38"))
        painter.drawRoundedRect(self.rect(), 5, 5)
        width = int(self.width() * self.progress)
        if width > 2:
            painter.setBrush(QColor(ACCENT))
            painter.drawRoundedRect(0, 0, width, self.height(), 5, 5)


class _ProbeSignals(QObject):
    """Сигналы проверки Ollama: результат приходит в поток окна настроек."""

    finished = Signal(bool, list, str)


class _Probe(QRunnable):
    """Однократная проверка доступности Ollama в фоновом потоке."""

    def __init__(self, host: str, model: str, signals: _ProbeSignals) -> None:
        super().__init__()
        self.host = host
        self.model = model
        self.signals = signals

    def run(self) -> None:
        ok, models = probe(self.host)
        try:
            self.signals.finished.emit(ok, models, self.model)
        except RuntimeError:
            pass  # окно уже закрыто


class ScheduleRow(QWidget):
    """Одна строка расписания: действие, время начала и конца, вкл/выкл, удалить."""

    changed = Signal()
    removed = Signal(str)
    duplicated = Signal(str)

    def __init__(self, entry: ScheduleEntry, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.entry_id = entry.id
        self._loading = True
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.setSpacing(8)

        self.action = QComboBox()
        for key in ACTION_KEYS:
            label, emoji = ACTIONS[key]
            self.action.addItem(f"{emoji} {label}", key)
        index = self.action.findData(entry.action)
        self.action.setCurrentIndex(max(0, index))
        self.action.setMinimumWidth(168)
        self.action.currentIndexChanged.connect(self._emit)

        self.start = QTimeEdit()
        self.start.setDisplayFormat("HH:mm")
        self.start.setTime(QTime(entry.start // 60, entry.start % 60))
        self.start.timeChanged.connect(self._emit)

        dash = QLabel("—")
        dash.setObjectName("muted")

        self.end = QTimeEdit()
        self.end.setDisplayFormat("HH:mm")
        self.end.setTime(QTime(entry.end // 60, entry.end % 60))
        self.end.timeChanged.connect(self._emit)

        self.on = Switch()
        self.on.setChecked(entry.enabled)
        self.on.toggled.connect(self._emit)

        again = QPushButton("+")
        again.setObjectName("ghost")
        again.setFixedWidth(32)
        again.setToolTip("Добавить повтор этого занятия в другое время")
        again.clicked.connect(lambda _=False: self.duplicated.emit(self.entry_id))

        remove = QPushButton("✕")
        remove.setObjectName("ghost")
        remove.setFixedWidth(32)
        remove.setToolTip("Удалить интервал")
        remove.clicked.connect(lambda _=False: self.removed.emit(self.entry_id))

        self.mark = QLabel("⚠")
        self.mark.setObjectName("conflict")
        self.mark.setFixedWidth(18)
        self.mark.setToolTip("Время пересекается с другим интервалом")
        self.mark.setVisible(False)

        layout.addWidget(self.mark, 0)
        layout.addWidget(self.action, 1)
        layout.addWidget(self.start, 0)
        layout.addWidget(dash, 0)
        layout.addWidget(self.end, 0)
        layout.addWidget(self.on, 0)
        layout.addWidget(again, 0)
        layout.addWidget(remove, 0)
        self._loading = False

    def _emit(self) -> None:
        if not self._loading:
            self.changed.emit()

    def set_conflict(self, conflict: bool) -> None:
        """Подсветка пересечения. Свой флаг, а не isVisible(): виджет может быть скрыт
        вместе с невидимой вкладкой, и тогда isVisible() всегда вернёт False."""
        conflict = bool(conflict)
        if getattr(self, "_conflict", False) == conflict:
            return
        self._conflict = conflict
        self.mark.setVisible(conflict)
        color = BAD if conflict else BORDER
        self.action.setStyleSheet(f"QComboBox {{ border: 1px solid {color}; }}")

    def has_conflict(self) -> bool:
        return getattr(self, "_conflict", False)

    def current_action(self) -> str:
        return str(self.action.currentData())

    def minutes(self) -> tuple[int, int]:
        return (self.start.time().hour() * 60 + self.start.time().minute(),
                self.end.time().hour() * 60 + self.end.time().minute())

    def values(self) -> ScheduleEntry:
        return ScheduleEntry(
            action=str(self.action.currentData()),
            start=self.start.time().hour() * 60 + self.start.time().minute(),
            end=self.end.time().hour() * 60 + self.end.time().minute(),
            enabled=self.on.isChecked(),
            id=self.entry_id,
        )


class ReminderRow(QWidget):
    """Одна строка напоминания: текст, время, повтор, вкл/выкл, удалить."""

    changed = Signal()
    removed = Signal(str)

    def __init__(self, reminder: Reminder, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.reminder_id = reminder.id
        self._loading = True
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.setSpacing(8)

        self.text = QLineEdit(reminder.text)
        self.text.setPlaceholderText("Например: разомнись и попей воды")
        self.text.setMaxLength(80)
        self.text.textEdited.connect(self._emit)

        self.at = QTimeEdit()
        self.at.setDisplayFormat("HH:mm")
        self.at.setTime(QTime(reminder.at // 60, reminder.at % 60))
        self.at.timeChanged.connect(self._emit)

        self.repeat = QCheckBox("каждый день")
        self.repeat.setChecked(reminder.repeat)
        self.repeat.toggled.connect(self._emit)

        self.snooze_spin = QSpinBox()
        self.snooze_spin.setRange(0, 360)
        self.snooze_spin.setSingleStep(5)
        self.snooze_spin.setSuffix(" мин")
        self.snooze_spin.setValue(reminder.snooze_min)
        self.snooze_spin.setToolTip("Интервал повтора внутри дня. 0 — без повтора")
        self.snooze_spin.valueChanged.connect(self._emit)

        self.max_spin = QSpinBox()
        self.max_spin.setRange(1, 24)
        self.max_spin.setSuffix(" раз")
        self.max_spin.setValue(reminder.max_times)
        self.max_spin.setToolTip("Сколько раз сработать за день")
        self.max_spin.valueChanged.connect(self._emit)

        self.on = Switch()
        self.on.setChecked(reminder.enabled)
        self.on.toggled.connect(self._emit)

        remove = QPushButton("✕")
        remove.setObjectName("ghost")
        remove.setFixedWidth(32)
        remove.setToolTip("Удалить напоминание")
        remove.clicked.connect(lambda _=False: self.removed.emit(self.reminder_id))

        layout.addWidget(self.text, 1)
        layout.addWidget(self.at, 0)
        layout.addWidget(self.repeat, 0)
        layout.addWidget(QLabel("повтор:"), 0)
        layout.addWidget(self.snooze_spin, 0)
        layout.addWidget(self.max_spin, 0)
        layout.addWidget(self.on, 0)
        layout.addWidget(remove, 0)
        self._loading = False

    def _emit(self) -> None:
        if not self._loading:
            self.changed.emit()

    def values(self) -> Reminder:
        return Reminder(
            text=self.text.text().strip()[:80] or "Напоминание",
            at=self.at.time().hour() * 60 + self.at.time().minute(),
            repeat=self.repeat.isChecked(),
            snooze_min=self.snooze_spin.value(),
            max_times=self.max_spin.value(),
            enabled=self.on.isChecked(),
            id=self.reminder_id,
        )


class SettingsWindow(QDialog):
    """Настройки: вид, уход, таймер, поведение и прогресс."""

    reset_requested = Signal()
    quit_requested = Signal()

    def __init__(self, controller: PetController, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.controller = controller
        self.settings: Settings = controller.settings.copy()
        self._loading = True
        self.setWindowTitle("Koda — настройки")
        self.setStyleSheet(STYLE)
        self.setMinimumSize(700, 720)
        self.resize(720, 760)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        header = QFrame()
        header.setObjectName("header")
        head = QHBoxLayout(header)
        head.setContentsMargins(24, 18, 24, 18)
        head.setSpacing(16)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        title = QLabel("Питомец Koda")
        title.setObjectName("h1")
        subtitle = QLabel("Настройте внешний вид, характер и напоминания")
        subtitle.setObjectName("muted")
        titles.addWidget(title)
        titles.addWidget(subtitle)
        head.addLayout(titles, 1)
        self.summary = QLabel("")
        self.summary.setObjectName("chip")
        head.addWidget(self.summary, 0, Qt.AlignVCenter)
        root.addWidget(header)

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        tabs_holder = QWidget()
        tabs_layout = QVBoxLayout(tabs_holder)
        tabs_layout.setContentsMargins(20, 14, 20, 0)
        tabs_layout.addWidget(self.tabs)
        root.addWidget(tabs_holder, 1)

        self.tabs.addTab(self._build_look_tab(), "Питомец")
        self.tabs.addTab(self._build_care_tab(), "Уход")
        self.tabs.addTab(self._build_schedule_tab(), "Расписание")
        self.tabs.addTab(self._build_reminders_tab(), "Напоминания")
        self.tabs.addTab(self._build_timer_tab(), "Таймер")
        self.tabs.addTab(self._build_behaviour_tab(), "Поведение")
        self.tabs.addTab(self._build_ai_tab(), "Голос")
        self.tabs.addTab(self._build_progress_tab(), "Рост")

        footer = QFrame()
        footer.setObjectName("footer")
        foot = QHBoxLayout(footer)
        foot.setContentsMargins(24, 14, 24, 14)
        foot.setSpacing(10)
        reset = QPushButton("Сбросить питомца")
        reset.setObjectName("ghost")
        reset.clicked.connect(self._confirm_reset)
        foot.addWidget(reset)
        quit_button = QPushButton("Выйти из программы")
        quit_button.setObjectName("ghost")
        quit_button.clicked.connect(self._confirm_quit)
        foot.addWidget(quit_button)
        foot.addStretch(1)
        close = QPushButton("Готово")
        close.setObjectName("primary")
        close.clicked.connect(self.accept)
        foot.addWidget(close)
        root.addWidget(footer)

        self._loading = False
        self._refresh_from_state()
        self._preview_timer = QTimer(self)
        self._preview_timer.setInterval(1000)
        self._preview_timer.timeout.connect(self._refresh_from_state)
        self._preview_timer.start()

    # --- вкладки -------------------------------------------------------------
    def _scroll_page(self) -> tuple[QWidget, QVBoxLayout]:
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(4, 10, 12, 16)
        layout.setSpacing(14)
        scroll.setWidget(content)
        outer.addWidget(scroll)
        return page, layout

    def _build_look_tab(self) -> QWidget:
        page, layout = self._scroll_page()

        top = Card()
        row = QHBoxLayout()
        row.setSpacing(18)
        self.preview = PetPreview()
        self.preview.setFixedWidth(200)
        self.preview.setMinimumHeight(220)
        row.addWidget(self.preview, 0)
        side = QVBoxLayout()
        side.setSpacing(10)
        side.addWidget(section_title("Как его зовут"))
        self.name_edit = QLineEdit(self.settings.name)
        self.name_edit.setMaxLength(18)
        self.name_edit.setPlaceholderText("Koda")
        self.name_edit.textEdited.connect(self._on_name)
        side.addWidget(self.name_edit)
        side.addWidget(separator())
        side.addWidget(section_title("Размер на экране"))
        scale_row = QHBoxLayout()
        scale_row.setSpacing(10)
        self.scale_slider = QSlider(Qt.Horizontal)
        self.scale_slider.setRange(int(MIN_SCALE * 100), int(MAX_SCALE * 100))
        self.scale_slider.setValue(int(round(self.settings.scale * 100)))
        self.scale_slider.setSingleStep(5)
        self.scale_slider.setPageStep(10)
        self.scale_slider.valueChanged.connect(self._on_scale_slider)
        self.scale_label = value_label(f"{int(round(self.settings.scale * 100))}%", 52)
        scale_row.addWidget(self.scale_slider, 1)
        scale_row.addWidget(self.scale_label)
        side.addLayout(scale_row)
        hint = QLabel("Колесо мыши над питомцем тоже меняет размер.")
        hint.setObjectName("tiny")
        side.addWidget(hint)
        size_row = QHBoxLayout()
        size_row.setSpacing(8)
        for percent in (70, 100, 130, 160):
            chip = QPushButton(f"{percent}%")
            chip.setObjectName("ghost")
            chip.setFixedHeight(28)
            chip.clicked.connect(lambda _=False, p=percent: self.scale_slider.setValue(p))
            size_row.addWidget(chip)
        size_row.addStretch(1)
        side.addLayout(size_row)
        side.addStretch(1)
        row.addLayout(side, 1)
        top.body.addLayout(row)
        layout.addWidget(top)

        layout.addWidget(section_title("Кто живёт на экране"))
        cards = QHBoxLayout()
        cards.setSpacing(10)
        self.species_cards: dict[str, SpeciesCard] = {}
        stage = self.controller.state.stage
        for key, species in SPECIES.items():
            card = SpeciesCard(species, stage)
            card.clicked.connect(self._on_species)
            cards.addWidget(card, 1)
            self.species_cards[key] = card
        layout.addLayout(cards)
        self.species_cards[self.settings.species].set_checked(True)

        note = QLabel("Вид можно менять в любой момент — прогресс, уровень и опыт сохраняются.")
        note.setObjectName("tiny")
        layout.addWidget(note)
        layout.addStretch(1)
        return page

    def _build_care_tab(self) -> QWidget:
        page, layout = self._scroll_page()
        card = Card()
        card.body.addWidget(section_title("Как себя чувствует питомец"))
        self.needs: dict[str, NeedBar] = {}
        for key, title, color in (
            ("hunger", "Сытость", "#ffb648"),
            ("energy", "Энергия", "#4f8cff"),
            ("fun", "Настроение", "#3ddc84"),
            ("hygiene", "Чистота", "#7fd3b8"),
            ("affection", "Ласка", "#ff86b3"),
        ):
            bar = NeedBar(title, color)
            self.needs[key] = bar
            card.body.addWidget(bar)
        card.body.addWidget(separator())
        self.need_hint = QLabel("")
        self.need_hint.setObjectName("muted")
        self.need_hint.setWordWrap(True)
        card.body.addWidget(self.need_hint)
        layout.addWidget(card)

        care_hint = QLabel("Питомец сам решает, чем заниматься. "
                           "Вы можете помочь кликом по экрану (погладить) "
                           "или настроить расписание во вкладке «Расписание».")
        care_hint.setObjectName("muted")
        care_hint.setWordWrap(True)
        layout.addWidget(care_hint)

        self.sleep_hint = QLabel("")
        self.sleep_hint.setObjectName("tiny")
        layout.addWidget(self.sleep_hint)
        layout.addStretch(1)
        return page

    def _build_schedule_tab(self) -> QWidget:
        page, layout = self._scroll_page()
        cfg = self.settings.schedule

        mode_card = Card()
        mode_card.body.addWidget(section_title("Как проходит день питомца"))
        mode_hint = QLabel("В свободной жизни питомец сам выбирает занятия по потребностям. "
                           "В режиме расписания он живёт по интервалам, которые вы зададите.")
        mode_hint.setObjectName("muted")
        mode_hint.setWordWrap(True)
        mode_card.body.addWidget(mode_hint)

        modes = QHBoxLayout()
        modes.setSpacing(8)
        self.mode_free = QPushButton("🕊️  Свободная жизнь")
        self.mode_free.setObjectName("primary" if not cfg.by_schedule else "ghost")
        self.mode_free.setCheckable(True)
        self.mode_free.setChecked(not cfg.by_schedule)
        self.mode_free.clicked.connect(lambda _=False: self._on_mode("free"))
        self.mode_schedule = QPushButton("🗓️  По расписанию")
        self.mode_schedule.setObjectName("primary" if cfg.by_schedule else "ghost")
        self.mode_schedule.setCheckable(True)
        self.mode_schedule.setChecked(cfg.by_schedule)
        self.mode_schedule.clicked.connect(lambda _=False: self._on_mode("schedule"))
        modes.addWidget(self.mode_free, 1)
        modes.addWidget(self.mode_schedule, 1)
        mode_card.body.addLayout(modes)

        self.autonomy_after = QSpinBox()
        self.autonomy_after.setRange(1, 120)
        self.autonomy_after.setSuffix(" мин")
        self.autonomy_after.setValue(cfg.autonomy_min)
        self.autonomy_after.valueChanged.connect(self._on_autonomy)
        mode_card.body.addWidget(SettingRow(
            "Как часто сам себя занимает",
            "Только для свободной жизни: интервал самодеятельности.",
            self.autonomy_after))
        self.autonomy_after.setEnabled(not cfg.by_schedule)
        layout.addWidget(mode_card)

        spans_card = Card()
        spans_card.body.addWidget(section_title("Интервалы дня"))
        spans_hint = QLabel("Порядок сверху вниз: первое совпадение выигрывает. "
                            "Интервал может переходить через полночь (22:00 — 07:00).")
        spans_hint.setObjectName("tiny")
        spans_hint.setWordWrap(True)
        spans_card.body.addWidget(spans_hint)

        self.spans_holder = QWidget()
        self.spans_layout = QVBoxLayout(self.spans_holder)
        self.spans_layout.setContentsMargins(0, 0, 0, 0)
        self.spans_layout.setSpacing(4)
        self.schedule_rows: list[ScheduleRow] = []
        for entry in cfg.entries:
            self._add_span_row(entry)
        spans_card.body.addWidget(self.spans_holder)

        self.spans_empty = QLabel("Интервалов пока нет — добавьте первый.")
        self.spans_empty.setObjectName("tiny")
        self.spans_empty.setVisible(not cfg.entries)
        spans_card.body.addWidget(self.spans_empty)

        add_row = QHBoxLayout()
        add_row.setSpacing(8)
        add_span = QPushButton("+ Добавить интервал")
        add_span.setObjectName("ghost")
        add_span.clicked.connect(self._add_span)
        add_row.addWidget(add_span)
        add_row.addStretch(1)
        spans_card.body.addLayout(add_row)

        spans_card.body.addWidget(section_title("Добавить занятие"))
        quick = QGridLayout()
        quick.setHorizontalSpacing(6)
        quick.setVerticalSpacing(6)
        self.action_chips: dict[str, QPushButton] = {}
        for index, key in enumerate(ACTION_KEYS):
            label, emoji = ACTIONS[key]
            chip = QPushButton(f"{emoji} {label}")
            chip.setObjectName("ghost")
            chip.setMinimumHeight(30)
            chip.clicked.connect(lambda _=False, k=key: self._add_span_action(k))
            quick.addWidget(chip, index // 4, index % 4)
            self.action_chips[key] = chip
        holder = QWidget()
        holder.setLayout(quick)
        spans_card.body.addWidget(holder)

        self.action_notice = QLabel("")
        self.action_notice.setObjectName("muted")
        self.action_notice.setWordWrap(True)
        self.action_notice.setVisible(False)
        spans_card.body.addWidget(self.action_notice)

        self.schedule_status = QLabel("")
        self.schedule_status.setObjectName("muted")
        self.schedule_status.setWordWrap(True)
        spans_card.body.addWidget(self.schedule_status)

        self.conflict_notice = QLabel("")
        self.conflict_notice.setObjectName("conflict")
        self.conflict_notice.setWordWrap(True)
        spans_card.body.addWidget(self.conflict_notice)

        layout.addWidget(spans_card)
        layout.addStretch(1)
        return page

    def _build_reminders_tab(self) -> QWidget:
        page, layout = self._scroll_page()
        cfg = self.settings.schedule

        card = Card()
        card.body.addWidget(section_title("Напоминания"))
        hint = QLabel("В назначенное время питомец покажет облачко с текстом над головой "
                      "и пискнет. Напоминания работают в любом режиме жизни.")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        card.body.addWidget(hint)

        self.reminders_holder = QWidget()
        self.reminders_layout = QVBoxLayout(self.reminders_holder)
        self.reminders_layout.setContentsMargins(0, 0, 0, 0)
        self.reminders_layout.setSpacing(4)
        self.reminder_rows: list[ReminderRow] = []
        for reminder in cfg.reminders:
            self._add_reminder_row(reminder)
        card.body.addWidget(self.reminders_holder)

        self.reminders_empty = QLabel("Напоминаний пока нет — добавьте первый.")
        self.reminders_empty.setObjectName("tiny")
        self.reminders_empty.setVisible(not cfg.reminders)
        card.body.addWidget(self.reminders_empty)

        add_row = QHBoxLayout()
        add_row.setSpacing(8)
        add_reminder = QPushButton("+ Добавить напоминание")
        add_reminder.setObjectName("ghost")
        add_reminder.clicked.connect(self._add_reminder)
        add_row.addWidget(add_reminder)
        preview = QPushButton("Показать облачко сейчас")
        preview.setObjectName("ghost")
        preview.clicked.connect(self._preview_reminder)
        add_row.addWidget(preview)
        add_row.addStretch(1)
        card.body.addLayout(add_row)
        layout.addWidget(card)

        next_card = Card()
        next_card.body.addWidget(section_title("Ближайшее напоминание"))
        self.reminder_next = QLabel("")
        self.reminder_next.setObjectName("muted")
        self.reminder_next.setWordWrap(True)
        next_card.body.addWidget(self.reminder_next)
        layout.addWidget(next_card)
        layout.addStretch(1)
        return page

    def _build_timer_tab(self) -> QWidget:
        page, layout = self._scroll_page()
        card = Card()
        card.body.addWidget(section_title("Отсчёт при простое"))
        hint = QLabel("Если за компьютером ничего не происходит, питомец запускает таймер. "
                      "Когда время выйдет — он начнёт возмущаться, стучать по экрану "
                      "и издавать звуки.")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        card.body.addWidget(hint)
        card.body.addWidget(separator())

        self.idle_switch = Switch()
        self.idle_switch.setChecked(self.settings.idle_countdown)
        self.idle_switch.toggled.connect(self._on_idle_toggle)
        card.body.addWidget(SettingRow(
            "Включать отсчёт при простое",
            "Мышь и клавиатура не трогали — значит, пора напомнить о себе.",
            self.idle_switch))

        self.idle_after = QSpinBox()
        self.idle_after.setRange(1, 240)
        self.idle_after.setSuffix(" мин")
        self.idle_after.setValue(self.settings.idle_after_min)
        self.idle_after.valueChanged.connect(self._on_idle_after)
        card.body.addWidget(SettingRow(
            "Считать простоем после",
            "Столько времени без ввода мыши и клавиатуры.",
            self.idle_after))

        self.idle_seconds = QSpinBox()
        self.idle_seconds.setRange(10, 3600)
        self.idle_seconds.setSingleStep(10)
        self.idle_seconds.setSuffix(" сек")
        self.idle_seconds.setValue(self.settings.idle_countdown_sec)
        self.idle_seconds.valueChanged.connect(self._on_idle_seconds)
        card.body.addWidget(SettingRow(
            "Длина отсчёта",
            "Сколько питомец ждёт после начала простоя.",
            self.idle_seconds))
        layout.addWidget(card)

        manual = Card()
        manual.body.addWidget(section_title("Свой таймер"))
        manual_hint = QLabel("Запустите отсчёт вручную — например, на перерыв или на задачу.")
        manual_hint.setObjectName("muted")
        manual_hint.setWordWrap(True)
        manual.body.addWidget(manual_hint)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.manual_minutes = QSpinBox()
        self.manual_minutes.setRange(1, 180)
        self.manual_minutes.setSuffix(" мин")
        self.manual_minutes.setValue(5)
        row.addWidget(self.manual_minutes, 0)
        start = QPushButton("Запустить")
        start.setObjectName("primary")
        start.clicked.connect(self._start_manual)
        row.addWidget(start)
        stop = QPushButton("Остановить")
        stop.setObjectName("ghost")
        stop.clicked.connect(self.controller.stop_countdown)
        row.addWidget(stop)
        row.addStretch(1)
        manual.body.addLayout(row)

        presets = QHBoxLayout()
        presets.setSpacing(8)
        for minutes in (1, 3, 5, 10, 15, 30):
            chip = QPushButton(f"{minutes} мин")
            chip.setObjectName("ghost")
            chip.setFixedHeight(28)
            chip.clicked.connect(lambda _=False, m=minutes: self._start_preset(m))
            presets.addWidget(chip)
        presets.addStretch(1)
        manual.body.addLayout(presets)

        self.timer_status = QLabel("")
        self.timer_status.setObjectName("muted")
        manual.body.addWidget(self.timer_status)
        layout.addWidget(manual)
        layout.addStretch(1)
        return page

    def _build_behaviour_tab(self) -> QWidget:
        page, layout = self._scroll_page()
        card = Card()
        card.body.addWidget(section_title("Окно питомца"))

        self.top_switch = Switch()
        self.top_switch.setChecked(self.settings.always_on_top)
        self.top_switch.toggled.connect(self._on_top)
        card.body.addWidget(SettingRow(
            "Поверх всех окон", "Питомец остаётся видимым, даже когда открыты другие программы.",
            self.top_switch))

        self.bubble_switch = Switch()
        self.bubble_switch.setChecked(self.settings.bubbles)
        self.bubble_switch.toggled.connect(self._on_bubbles)
        card.body.addWidget(SettingRow(
            "Реплики в облачке", "Короткие фразы, когда питомец хочет что-то сказать.",
            self.bubble_switch))

        self.timer_switch = Switch()
        self.timer_switch.setChecked(self.settings.show_timer)
        self.timer_switch.toggled.connect(self._on_show_timer)
        card.body.addWidget(SettingRow(
            "Показывать таймер на питомце", "Значок с обратным отсчётом рядом с питомцем.",
            self.timer_switch))
        layout.addWidget(card)

        sound_card = Card()
        sound_card.body.addWidget(section_title("Звуки"))
        self.sound_switch = Switch()
        self.sound_switch.setChecked(self.settings.sounds)
        self.sound_switch.toggled.connect(self._on_sounds)
        sound_card.body.addWidget(SettingRow(
            "Звуки питомца", "Мурчание, мяуканье и стук по экрану.", self.sound_switch))

        volume_row = QHBoxLayout()
        volume_row.setSpacing(10)
        self.volume_slider = QSlider(Qt.Horizontal)
        self.volume_slider.setRange(0, 100)
        self.volume_slider.setValue(self.settings.volume)
        self.volume_slider.valueChanged.connect(self._on_volume)
        self.volume_label = value_label(f"{self.settings.volume}%", 52)
        volume_row.addWidget(self.volume_slider, 1)
        volume_row.addWidget(self.volume_label)
        sound_card.body.addLayout(volume_row)

        device_title = QLabel("Устройство вывода")
        device_title.setObjectName("muted")
        sound_card.body.addWidget(device_title)
        self.device_box = QComboBox()
        self.device_box.addItem("Системное по умолчанию", "")
        for ident, title in audio_devices():
            self.device_box.addItem(title, ident)
        current = self.settings.audio_device
        index = self.device_box.findData(current)
        self.device_box.setCurrentIndex(index if index >= 0 else 0)
        self.device_box.currentIndexChanged.connect(self._on_device)
        sound_card.body.addWidget(self.device_box)
        device_hint = QLabel("Если фильм идёт через телевизор по HDMI, выберите "
                             "динамики компьютера — иначе звуки питомца уйдут в телевизор.")
        device_hint.setObjectName("tiny")
        device_hint.setWordWrap(True)
        sound_card.body.addWidget(device_hint)

        remind_title = QLabel("Громкость напоминаний")
        remind_title.setObjectName("muted")
        sound_card.body.addWidget(remind_title)
        remind_row = QHBoxLayout()
        remind_row.setSpacing(10)
        self.remind_slider = QSlider(Qt.Horizontal)
        self.remind_slider.setRange(0, 100)
        self.remind_slider.setValue(self.settings.remind_volume)
        self.remind_slider.valueChanged.connect(self._on_remind_volume)
        self.remind_label = value_label(f"{self.settings.remind_volume}%", 52)
        remind_row.addWidget(self.remind_slider, 1)
        remind_row.addWidget(self.remind_label)
        sound_card.body.addLayout(remind_row)
        remind_hint = QLabel("Напоминания звучат громче остальных звуков, чтобы их не пропустить.")
        remind_hint.setObjectName("tiny")
        remind_hint.setWordWrap(True)
        sound_card.body.addWidget(remind_hint)
        test = QPushButton("Проверить звук")
        test.setObjectName("ghost")
        test.clicked.connect(self._test_sound)
        sound_card.body.addWidget(test, 0, Qt.AlignLeft)
        layout.addWidget(sound_card)

        system_card = Card()
        system_card.body.addWidget(section_title("Система"))
        self.autostart_switch = Switch()
        self.autostart_switch.setChecked(self.settings.autostart)
        self.autostart_switch.toggled.connect(self._on_autostart)
        system_card.body.addWidget(SettingRow(
            "Запускать при входе в Windows",
            "Питомец будет появляться на экране сам и продолжит с того места, где остановился.",
            self.autostart_switch))
        hint = QLabel("Настройки и состояние хранятся в папке data рядом с программой.")
        hint.setObjectName("tiny")
        hint.setWordWrap(True)
        system_card.body.addWidget(hint)
        layout.addWidget(system_card)
        layout.addStretch(1)
        return page

    def _build_ai_tab(self) -> QWidget:
        page, layout = self._scroll_page()
        card = Card()
        card.body.addWidget(section_title("Локальный ИИ"))
        hint = QLabel("Питомец может говорить не тремя заученными фразами, а своими словами — "
                      "с учётом времени, настроения и того, чем вы заняты. Модель работает "
                      "на вашем компьютере: ничего не уходит в интернет. Без Ollama питомец "
                      "продолжает жить на обычных репликах.")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        card.body.addWidget(hint)
        card.body.addWidget(separator())

        self.ai_switch = Switch()
        self.ai_switch.setChecked(self.settings.ai_enabled)
        self.ai_switch.toggled.connect(self._on_ai_enabled)
        card.body.addWidget(SettingRow(
            "Свой голос", "Генерировать реплики локальной моделью вместо готовых шаблонов.",
            self.ai_switch))

        self.ai_model = QComboBox()
        self.ai_model.setEditable(True)
        self.ai_model.setMinimumWidth(230)
        for name in AI_MODELS:
            self.ai_model.addItem(name)
        index = self.ai_model.findText(self.settings.ai_model)
        if index >= 0:
            self.ai_model.setCurrentIndex(index)
        else:
            self.ai_model.setEditText(self.settings.ai_model)
        self.ai_model.currentTextChanged.connect(self._on_ai_model)
        card.body.addWidget(SettingRow(
            "Модель", "Маленькие модели на 1–3 млрд параметров отвечают быстро даже без видеокарты.",
            self.ai_model))

        self.ai_host = QLineEdit(self.settings.ai_host)
        self.ai_host.setPlaceholderText("http://localhost:11434")
        self.ai_host.editingFinished.connect(self._on_ai_host)
        card.body.addWidget(SettingRow(
            "Адрес Ollama", "Обычно localhost:11434. Меняйте, только если сервер на другом порту.",
            self.ai_host))

        self.ai_free_switch = Switch()
        self.ai_free_switch.setChecked(self.settings.ai_free)
        self.ai_free_switch.toggled.connect(self._on_ai_free)
        card.body.addWidget(SettingRow(
            "Свободная речь", "Питомец сам решает, что сказать. Выключено — он пересказывает "
                              "готовую мысль своими словами, и смысл остаётся точным.",
            self.ai_free_switch))

        self.ai_chars = QSpinBox()
        self.ai_chars.setRange(24, 160)
        self.ai_chars.setSuffix(" симв.")
        self.ai_chars.setValue(self.settings.ai_max_chars)
        self.ai_chars.valueChanged.connect(self._on_ai_chars)
        card.body.addWidget(SettingRow(
            "Длина реплики", "Сколько символов помещается в облачке над головой.",
            self.ai_chars))

        test_row = QHBoxLayout()
        test_row.setSpacing(8)
        check = QPushButton("Проверить связь")
        check.setObjectName("ghost")
        check.clicked.connect(self._check_ai)
        test_row.addWidget(check)
        sample = QPushButton("Сказать фразу")
        sample.setObjectName("ghost")
        sample.clicked.connect(self._sample_ai)
        test_row.addWidget(sample)
        test_row.addStretch(1)
        card.body.addLayout(test_row)

        self.ai_status = QLabel("Проверка не запускалась.")
        self.ai_status.setObjectName("tiny")
        self.ai_status.setWordWrap(True)
        card.body.addWidget(self.ai_status)
        layout.addWidget(card)

        install = Card()
        install.body.addWidget(section_title("Если Ollama ещё не установлена"))
        steps = QLabel(
            "1. Скачайте Ollama с ollama.com и установите — это бесплатно и без регистрации.\n"
            "2. В командной строке выполните: ollama pull qwen2.5:1.5b\n"
            "3. Вернитесь сюда и нажмите «Проверить связь».\n\n"
            "Модель занимает около гигабайта на диске и работает офлайн. "
            "Если передумаете — выключите «Свой голос», и питомец вернётся к шаблонам."
        )
        steps.setObjectName("muted")
        steps.setWordWrap(True)
        steps.setTextInteractionFlags(Qt.TextSelectableByMouse)
        install.body.addWidget(steps)
        layout.addWidget(install)
        layout.addStretch(1)
        return page

    def _build_progress_tab(self) -> QWidget:
        page, layout = self._scroll_page()
        card = Card()
        head = QHBoxLayout()
        self.level_label = QLabel("Уровень 1")
        self.level_label.setObjectName("stat")
        head.addWidget(self.level_label)
        head.addStretch(1)
        self.stage_label = QLabel("")
        self.stage_label.setObjectName("chip")
        head.addWidget(self.stage_label)
        card.body.addLayout(head)

        self.level_bar = LevelBar()
        card.body.addWidget(self.level_bar)
        self.xp_label = QLabel("")
        self.xp_label.setObjectName("muted")
        card.body.addWidget(self.xp_label)
        card.body.addWidget(separator())

        self.stage_row = QHBoxLayout()
        self.stage_row.setSpacing(8)
        self.stage_chips: dict[str, Chip] = {}
        for stage in STAGES:
            chip = Chip(stage.title)
            chip.setToolTip(f"{stage.note}\nОткрывается на уровне {stage.min_level + 1}.")
            self.stage_chips[stage.key] = chip
            self.stage_row.addWidget(chip)
        self.stage_row.addStretch(1)
        card.body.addLayout(self.stage_row)

        self.stage_note = QLabel("")
        self.stage_note.setObjectName("muted")
        self.stage_note.setWordWrap(True)
        card.body.addWidget(self.stage_note)
        layout.addWidget(card)

        stats_card = Card()
        stats_card.body.addWidget(section_title("Статистика"))
        self.stats_grid = QGridLayout()
        self.stats_grid.setHorizontalSpacing(18)
        self.stats_grid.setVerticalSpacing(8)
        self.stat_values: dict[str, QLabel] = {}
        for index, title in enumerate(("Уровень", "Стадия", "Опыт", "Сытость", "Энергия",
                                       "Настроение", "Чистота", "Ласка", "Кормлений", "Игр",
                                       "Поглаживаний")):
            key = QLabel(title)
            key.setObjectName("muted")
            val = QLabel("—")
            val.setStyleSheet("font-weight: 600;")
            self.stat_values[title] = val
            row = index // 3
            col = (index % 3) * 2
            self.stats_grid.addWidget(key, row, col)
            self.stats_grid.addWidget(val, row, col + 1)
        stats_card.body.addLayout(self.stats_grid)
        layout.addWidget(stats_card)

        about = QLabel("Питомец растёт, когда за ним ухаживают: кормление, игры, ласка и мытьё "
                       "дают опыт. Чем выше уровень, тем взрослее выглядит питомец.")
        about.setObjectName("tiny")
        about.setWordWrap(True)
        layout.addWidget(about)
        layout.addStretch(1)
        return page

    # --- обновление ----------------------------------------------------------
    def _refresh_from_state(self) -> None:
        state = self.controller.state
        stage = stage_for_level(state.level)
        self.preview.set_species(species_of(self.settings.species))
        self.preview.set_state(state)
        for card in self.species_cards.values():
            card.set_stage(stage)
        for key, bar in self.needs.items():
            bar.set_value(getattr(state, key))
        warning = state.need_warning()
        if warning:
            text = {
                "hungry": "Питомец голоден — он поест, когда придёт время по расписанию.",
                "sleepy": "Питомец хочет спать — добавьте сон в расписание.",
                "dirty": "Питомец хочет помыться.",
                "bored": "Питомец скучает — поиграйте с ним или поставьте игру в расписание.",
                "sad": "Питомцу не хватает ласки — погладьте его кликом.",
            }.get(warning, "")
            self.need_hint.setText(text)
        elif state.asleep:
            self.need_hint.setText("Питомец спит и восстанавливает силы.")
        else:
            self.need_hint.setText("Питомец чувствует себя хорошо.")
        self.sleep_hint.setText("Сейчас: спит" if state.asleep else "Сейчас: бодрствует")

        cfg = self.settings.schedule
        self.spans_empty.setVisible(not self.schedule_rows)
        self.reminders_empty.setVisible(not self.reminder_rows)
        if cfg.by_schedule:
            current = cfg.spans_at(now_minutes())
            if current is not None:
                label, emoji = ACTIONS.get(current.action, (current.action, "•"))
                self.schedule_status.setText(
                    f"Сейчас по расписанию: {emoji} {label.lower()} "
                    f"({format_hhmm(current.start)}–{format_hhmm(current.end)}).")
            else:
                self.schedule_status.setText(
                    "Сейчас нет активного интервала — питомец отдыхает. "
                    "Добавьте интервал на это время.")
        else:
            self.schedule_status.setText(
                f"Свободная жизнь: питомец сам находит занятие "
                f"примерно раз в {cfg.autonomy_min} мин. Интервалы расписания игнорируются.")
        self.reminder_next.setText(self._next_reminder_text())

        self.level_label.setText(f"Уровень {state.level}")
        self.stage_label.setText(stage.title)
        self.level_bar.set_progress(state.level_progress)
        self.xp_label.setText(
            f"{state.xp} из {state.next_level_xp} опыта до уровня {state.level + 1}")
        for key, chip in self.stage_chips.items():
            chip.set_active(key == stage.key)
        self.stage_note.setText(stage.note)

        stats = state.stats()
        for title, value in stats.items():
            label = self.stat_values.get(title)
            if label is not None:
                label.setText(str(value))

        self.summary.setText(self.controller.summary())
        self.scale_label.setText(f"{int(round(self.settings.scale * 100))}%")
        self._sync_external()

        if self.controller.countdown.active:
            self.timer_status.setText(
                f"Идёт отсчёт: {format_duration(self.controller.countdown.left)} "
                f"({'простой' if self.controller.countdown.mode == 'idle' else 'вручную'})")
        else:
            self.timer_status.setText("Таймер не запущен.")

    # --- обработчики ---------------------------------------------------------
    def _apply(self) -> None:
        if self._loading:
            return
        self.controller.apply_settings(self.settings.copy())

    def _on_name(self, text: str) -> None:
        self.settings.name = text.strip()[:18] or "Koda"
        self.controller.change_name(self.settings.name)

    def _on_species(self, key: str) -> None:
        for card_key, card in self.species_cards.items():
            card.set_checked(card_key == key)
        self.settings.species = key
        self.controller.change_species(key)
        self._refresh_from_state()

    def _on_scale_slider(self, value: int) -> None:
        scale = round(value / 100.0, 2)
        self.settings.scale = scale
        self.scale_label.setText(f"{int(round(scale * 100))}%")
        if self._loading:
            return
        self.controller.change_scale(scale)

    def _on_idle_toggle(self, checked: bool) -> None:
        self.settings.idle_countdown = checked
        self._apply()

    def _on_idle_after(self, value: int) -> None:
        self.settings.idle_after_min = value
        self._apply()

    def _on_idle_seconds(self, value: int) -> None:
        self.settings.idle_countdown_sec = value
        self._apply()

    def _on_top(self, checked: bool) -> None:
        self.settings.always_on_top = checked
        self._apply()

    def _on_bubbles(self, checked: bool) -> None:
        self.settings.bubbles = checked
        self._apply()

    def _on_show_timer(self, checked: bool) -> None:
        self.settings.show_timer = checked
        self._apply()

    def _on_sounds(self, checked: bool) -> None:
        self.settings.sounds = checked
        self._apply()

    def _sync_external(self) -> None:
        """Синхронизирует UI с реальными настройками контроллера (внешние изменения)."""
        ctrl_sounds = self.controller.settings.sounds
        if self.sound_switch.isChecked() != ctrl_sounds:
            self.sound_switch.setChecked(ctrl_sounds)
        ctrl_remind = self.controller.settings.remind_volume
        if self.remind_slider.value() != ctrl_remind:
            self.remind_slider.setValue(ctrl_remind)
        ctrl_mode = self.controller.settings.schedule.mode
        by_sched = ctrl_mode == "schedule"
        if self.mode_free.isChecked() != (not by_sched):
            self._on_mode("free" if not by_sched else "schedule")
        self.autonomy_after.setEnabled(not by_sched)

    def _on_device(self, index: int) -> None:
        self.settings.audio_device = self.device_box.itemData(index) or ""
        self.controller.sounds.set_device(self.settings.audio_device)
        self.controller.sounds.play(
            {"cat": "meow", "fox": "bark", "dragon": "growl"}
            .get(self.settings.species, "meow"))

    def _on_volume(self, value: int) -> None:
        self.settings.volume = value
        self.volume_label.setText(f"{value}%")
        self._apply()

    def _on_remind_volume(self, value: int) -> None:
        self.settings.remind_volume = value
        self.remind_label.setText(f"{value}%")
        self._apply()

    def _on_autostart(self, checked: bool) -> None:
        self.settings.autostart = checked
        self._apply()

    # --- ИИ ------------------------------------------------------------------
    def _on_ai_enabled(self, checked: bool) -> None:
        self.settings.ai_enabled = checked
        self._apply()
        if checked:
            self._check_ai()

    def _on_ai_model(self, text: str) -> None:
        name = str(text or "").strip()
        if not name or name == self.settings.ai_model:
            return
        self.settings.ai_model = name
        self._apply()

    def _on_ai_host(self) -> None:
        host = self.ai_host.text().strip() or "http://localhost:11434"
        if host == self.settings.ai_host:
            return
        self.settings.ai_host = host
        self.ai_host.setText(host)
        self._apply()

    def _on_ai_free(self, checked: bool) -> None:
        self.settings.ai_free = checked
        self._apply()

    def _on_ai_chars(self, value: int) -> None:
        self.settings.ai_max_chars = value
        self._apply()

    def _check_ai(self) -> None:
        """Проверка Ollama в отдельном потоке: окно не должно подвисать."""
        self.ai_status.setText("Проверяю…")
        host = self.ai_host.text().strip() or "http://localhost:11434"
        model = self.ai_model.currentText().strip()
        signals = _ProbeSignals(self)
        signals.finished.connect(self._on_ai_probe)
        self._probe_signals = signals
        QThreadPool.globalInstance().start(_Probe(host, model, signals))

    def _on_ai_probe(self, ok: bool, models: list, model: str) -> None:
        if not ok:
            self.ai_status.setText(
                "Ollama не отвечает. Проверьте, что она установлена и запущена, "
                "и что адрес совпадает с настройками сервера.")
            return
        if not models:
            self.ai_status.setText("Ollama работает, но моделей нет. "
                                   f"Выполните в командной строке: ollama pull {model}")
            return
        if model and model not in models:
            self.ai_status.setText(
                f"Ollama работает. Модели: {', '.join(models[:4])}. "
                f"Вашей модели «{model}» нет — загрузите её: ollama pull {model}")
            return
        self.ai_status.setText(f"Ollama на связи, модель «{model}» готова.")

    def _sample_ai(self) -> None:
        """Пробная фраза: показывает, как звучит голос с текущими настройками."""
        controller = self.controller
        if not controller.brain.enabled:
            self.ai_status.setText("Сначала включите «Свой голос».")
            return
        if not controller.brain.available():
            self.ai_status.setText("Ollama не отвечает — фраза будет шаблонной.")
        self.ai_status.setText("Генерирую фразу…")
        snapshot = controller._snapshot()
        controller.brain.ask("greeting", snapshot,
                             (LINES.get("greeting") or [""])[0], force=True)
        QTimer.singleShot(2500, self._sample_result)

    def _sample_result(self) -> None:
        text = self.controller.brain.pop("greeting")
        if not text:
            self.ai_status.setText("Модель ещё думает. Нажмите «Сказать фразу» ещё раз через пару секунд.")
            return
        self.controller.window.show_message(text, 6.0)
        self.ai_status.setText(f"Готовая фраза: {text}")

    # --- расписание ----------------------------------------------------------
    def _on_mode(self, mode: str) -> None:
        self.settings.schedule.mode = mode
        by_schedule = mode == "schedule"
        self.mode_free.setChecked(not by_schedule)
        self.mode_schedule.setChecked(by_schedule)
        self.mode_free.setObjectName("ghost" if by_schedule else "primary")
        self.mode_schedule.setObjectName("primary" if by_schedule else "ghost")
        for button in (self.mode_free, self.mode_schedule):
            button.style().unpolish(button)
            button.style().polish(button)
        self.autonomy_after.setEnabled(not by_schedule)
        self._apply()
        self._refresh_from_state()

    def _on_autonomy(self, value: int) -> None:
        self.settings.schedule.autonomy_min = value
        self._apply()

    def _add_span_row(self, entry: ScheduleEntry) -> None:
        row = ScheduleRow(entry)
        row.changed.connect(self._sync_spans)
        row.removed.connect(self._remove_span)
        row.duplicated.connect(self._duplicate_span)
        self.spans_layout.addWidget(row)
        self.schedule_rows.append(row)

    def _free_slot(self, duration: int, skip_id: str = "") -> tuple[int, int] | None:
        """Первый свободный интервал нужной длительности, не пересекающийся ни с чем."""
        duration = max(15, min(24 * 60 - 15, int(duration)))
        busy: list[tuple[int, int]] = []
        for row in self.schedule_rows:
            if row.entry_id == skip_id or not row.on.isChecked():
                continue
            busy.append(self._split_span(*row.minutes()))
        for start in range(0, 24 * 60 - duration + 1, 15):
            end = start + duration
            spans = self._split_span(start, end)
            if all(not self._spans_overlap(a, b) for a in spans for b in busy):
                return start, end
        return None

    def _split_span(self, start: int, end: int) -> list[tuple[int, int]]:
        """Интервал через полночь разбивается на пару «хвост + голова»."""
        if start <= end:
            return [(start, end)]
        return [(start, 24 * 60), (0, end)]

    def _duplicate_span(self, entry_id: str) -> None:
        """Кнопка «+»: повтор того же занятия в ближайшее свободное время."""
        source = next((r for r in self.schedule_rows if r.entry_id == entry_id), None)
        if source is None:
            return
        start, end = source.minutes()
        duration = (end - start) if end > start else (24 * 60 - start + end)
        slot = self._free_slot(duration, skip_id=entry_id)
        if slot is None:
            self.conflict_notice.setVisible(True)
            self.conflict_notice.setStyleSheet(f"color: {BAD}; font-size: 12px;")
            self.conflict_notice.setText(
                "В сутках не осталось свободного времени для повтора — "
                "укоротите или отключите другие интервалы.")
            return
        self.conflict_notice.setStyleSheet("")
        action = source.current_action()
        entry = ScheduleEntry(action=action, start=slot[0], end=slot[1],
                              enabled=True, id=new_id())
        self.settings.schedule.entries.append(entry)
        self._add_span_row(entry)
        self.spans_empty.setVisible(False)
        self._sync_spans()

    def _add_span(self) -> None:
        self._add_span_action("content")

    def _add_span_action(self, action: str) -> None:
        """Добавляет занятие, не плодя дублей: повтор существующего только выделяет его."""
        for row in self.schedule_rows:
            if row.current_action() == action:
                self.conflict_notice.setVisible(True)
                self.conflict_notice.setStyleSheet(
                    f"color: {WARN}; font-size: 12px;")
                label, emoji = ACTIONS.get(action, (action, "•"))
                self.conflict_notice.setText(
                    f"{emoji} «{label}» уже есть в расписании — измените его время, "
                    "а не добавляйте второй интервал.")
                row.action.setFocus()
                return
        self.conflict_notice.setStyleSheet("")
        last_end = self.schedule_rows[-1].end.time() if self.schedule_rows else QTime(7, 0)
        start = QTime(last_end.hour(), last_end.minute())
        end = QTime((start.hour() + 1) % 24, start.minute())
        entry = ScheduleEntry(action=action,
                              start=start.hour() * 60 + start.minute(),
                              end=end.hour() * 60 + end.minute(),
                              id=new_id())
        self.settings.schedule.entries.append(entry)
        self._add_span_row(entry)
        self.spans_empty.setVisible(False)
        self._sync_spans()

    def _remove_span(self, entry_id: str) -> None:
        for row in list(self.schedule_rows):
            if row.entry_id == entry_id:
                self.schedule_rows.remove(row)
                self.spans_layout.removeWidget(row)
                row.deleteLater()
        self._sync_spans()

    def _sync_spans(self) -> None:
        if self._loading:
            return
        self.settings.schedule.entries = [row.values() for row in self.schedule_rows]
        self._highlight_conflicts()
        self._apply()
        self._refresh_from_state()

    def _highlight_conflicts(self) -> list[str]:
        """Подсвечивает строки, чьё время пересекается с другой включённой."""
        rows = [r for r in self.schedule_rows if r.on.isChecked()]
        conflicted: set[str] = set()
        for index, row in enumerate(rows):
            for other in rows[index + 1:]:
                if self._spans_overlap(row.values(), other.values()):
                    conflicted.add(row.entry_id)
                    conflicted.add(other.entry_id)
        for row in self.schedule_rows:
            row.set_conflict(row.entry_id in conflicted)
        titles = []
        if conflicted:
            for row in self.schedule_rows:
                if row.entry_id in conflicted:
                    label, emoji = ACTIONS.get(row.current_action(), (row.current_action(), "•"))
                    start, end = row.minutes()
                    titles.append(f"{emoji} {label} {format_hhmm(start)}–{format_hhmm(end)}")
        if titles:
            self.conflict_notice.setText(
                "⚠ Пересекающиеся интервалы: " + ", ".join(titles) +
                ". Работает тот, что выше по списку — уберите дубль или сдвиньте время.")
            self.conflict_notice.setVisible(True)
        else:
            self.conflict_notice.clear()
            self.conflict_notice.setVisible(False)
        return sorted(conflicted)

    @staticmethod
    def _spans_overlap(a: ScheduleEntry, b: ScheduleEntry) -> bool:
        """Пересечение двух интервалов, включая переход через полночь."""
        def parts(entry: ScheduleEntry) -> list[tuple[int, int]]:
            if entry.start <= entry.end:
                return [(entry.start, entry.end)]
            return [(entry.start, 24 * 60), (0, entry.end)]

        for a_start, a_end in parts(a):
            for b_start, b_end in parts(b):
                if max(a_start, b_start) < min(a_end, b_end):
                    return True
        return False

    def _sync_reminders(self) -> None:
        if self._loading:
            return
        self.settings.schedule.reminders = [row.values() for row in self.reminder_rows]
        self._apply()
        self._refresh_from_state()

    def _add_reminder_row(self, reminder: Reminder) -> None:
        row = ReminderRow(reminder)
        row.changed.connect(self._sync_reminders)
        row.removed.connect(self._remove_reminder)
        self.reminders_layout.addWidget(row)
        self.reminder_rows.append(row)

    def _add_reminder(self) -> None:
        minute = now_minutes() + 60
        reminder = Reminder(text="Пора сделать перерыв!", at=minute % (24 * 60),
                            repeat=True, id=new_id())
        self.settings.schedule.reminders.append(reminder)
        self._add_reminder_row(reminder)
        self._sync_reminders()

    def _remove_reminder(self, reminder_id: str) -> None:
        for row in list(self.reminder_rows):
            if row.reminder_id == reminder_id:
                self.reminder_rows.remove(row)
                self.reminders_layout.removeWidget(row)
                row.deleteLater()
        self._sync_reminders()

    def _preview_reminder(self) -> None:
        text = self.reminder_rows[0].text.text().strip() if self.reminder_rows else ""
        self.controller.preview_reminder(text or "Пример: пора размяться!")

    def _next_reminder_text(self) -> str:
        now = now_minutes()
        day = today_key()
        best = self.settings.schedule.next_reminder(now, day)
        if best is None:
            return "Нет upcoming напоминаний."
        reminder, minute = best
        left = (minute - now) % (24 * 60)
        when = "через минуту" if left <= 1 else format_duration(left * 60)
        daily = "каждый день" if reminder.repeat else "один раз"
        limit = reminder.daily_limit()
        extra = f", {limit} раз/день" if limit > 1 else ""
        return (f"{format_hhmm(minute)} — «{reminder.text}» ({daily}, "
                f"повтор каждые {reminder.snooze_min} мин{extra}), "
                f"сегодня {when}. Дата: {day}")

    def _test_sound(self) -> None:
        self.controller.sounds.play(
            {"cat": "meow", "fox": "bark", "dragon": "growl"}.get(self.settings.species, "meow"),
            volume=self.settings.remind_volume, boost=True)

    def _start_manual(self) -> None:
        self.controller.start_countdown(self.manual_minutes.value() * 60, "manual")
        self._refresh_from_state()

    def _start_preset(self, minutes: int) -> None:
        self.manual_minutes.setValue(minutes)
        self._start_manual()

    def _confirm_reset(self) -> None:
        answer = QMessageBox.question(
            self,
            "Сбросить питомца",
            "Питомец начнёт с начала: уровень, опыт и потребности обнулятся. "
            "Настройки вида и размера сохранятся. Продолжить?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer == QMessageBox.Yes:
            self.reset_requested.emit()
            self._refresh_from_state()

    def _confirm_quit(self) -> None:
        self.quit_requested.emit()

    def showEvent(self, event) -> None:  # noqa: N802
        self._refresh_from_state()
        super().showEvent(event)

    def closeEvent(self, event) -> None:  # noqa: N802
        self._preview_timer.stop()
        super().closeEvent(event)


_ = (QSize, QSizePolicy, QCheckBox, QFrame, QFont, QPen, replace, time, SCENE_W, SCENE_H,
     xp_for_level, CARD, BORDER, TEXT, BAD, GOOD, WARN, PetState)
