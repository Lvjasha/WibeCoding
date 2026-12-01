"""Палитра, стили и небольшие виджеты интерфейса настроек."""

from __future__ import annotations

from PySide6.QtCore import (Property, QEasingCurve, QPropertyAnimation, QRectF, Qt, QTimer,
                            Signal)
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QFrame, QHBoxLayout, QLabel, QSizePolicy,
                               QVBoxLayout, QWidget)

from .render import PetRenderer, RenderOptions, render_pixmap
from .species import Species, Stage

BG = "#12141a"
PANEL = "#161922"
CARD = "#191d26"
CARD_HOVER = "#1f2431"
BORDER = "#272d39"
TEXT = "#e9ecf3"
MUTED = "#98a1b4"
ACCENT = "#4f8cff"
GOOD = "#3ddc84"
WARN = "#ffb648"
BAD = "#ff5d6c"

STYLE = f"""
QWidget {{ color: {TEXT}; font-family: 'Segoe UI'; font-size: 13px; }}
QDialog {{ background: {BG}; }}
QLabel {{ background: transparent; }}
QLabel#h1 {{ font-size: 20px; font-weight: 600; color: #ffffff; }}
QLabel#h2 {{ font-size: 14px; font-weight: 600; color: #ffffff; }}
QLabel#muted {{ color: {MUTED}; font-size: 12px; }}
QLabel#tiny {{ color: {MUTED}; font-size: 11px; }}
QLabel#stat {{ font-size: 20px; font-weight: 600; color: #ffffff; }}
QFrame#card {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 14px; }}
QFrame#header {{ background: {PANEL}; border-bottom: 1px solid {BORDER}; }}
QFrame#footer {{ background: {PANEL}; border-top: 1px solid {BORDER}; }}
QTabWidget::pane {{ border: none; background: transparent; }}
QTabWidget::tab-bar {{ alignment: left; }}
QTabBar {{ background: transparent; }}
QTabBar::tab {{
    background: transparent; color: {MUTED}; padding: 8px 16px; margin-right: 4px;
    border: 1px solid transparent; border-radius: 9px; font-size: 12px;
}}
QTabBar::tab:hover {{ color: #ffffff; background: {CARD}; }}
QTabBar::tab:selected {{ background: rgba(79, 140, 255, 0.16); color: #ffffff;
    border-color: {ACCENT}; }}
QFrame#species {{ background: #1d212a; border: 1px solid {BORDER}; border-radius: 12px; }}
QFrame#species:hover {{ background: #222834; border-color: #39414f; }}
QFrame#species[checked="true"] {{ background: rgba(79, 140, 255, 0.13); border-color: {ACCENT}; }}
QLabel#chip {{ background: #1d212a; border: 1px solid {BORDER}; border-radius: 9px;
    padding: 5px 10px; color: {MUTED}; font-size: 11px; }}
QLabel#chip[active="true"] {{ background: rgba(79, 140, 255, 0.16); border-color: {ACCENT};
    color: #ffffff; }}
QLabel#conflict {{ color: {WARN}; font-size: 12px; }}
QLabel#conflict[state="error"] {{ color: {BAD}; }}
QPushButton {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 9px;
    padding: 7px 14px; }}
QPushButton:hover {{ background: {CARD_HOVER}; border-color: #3a4152; }}
QPushButton:pressed {{ background: #2b3140; }}
QPushButton#primary {{ background: {ACCENT}; border: none; font-weight: 600; color: #ffffff;
    padding: 8px 22px; }}
QPushButton#primary:hover {{ background: #659cff; }}
QPushButton#ghost {{ background: transparent; border: 1px solid {BORDER}; }}
QPushButton#ghost:hover {{ background: {CARD}; }}
QPushButton:disabled {{ color: #6b7385; }}
QLineEdit, QSpinBox {{ background: #151820; border: 1px solid {BORDER}; border-radius: 9px;
    padding: 6px 10px; selection-background-color: {ACCENT}; }}
QLineEdit:focus, QSpinBox:focus {{ border-color: {ACCENT}; }}
QSpinBox::up-button, QSpinBox::down-button {{ width: 18px; background: #1d212a; border: none; }}
QSpinBox::up-button:hover, QSpinBox::down-button:hover {{ background: #262c38; }}
QTimeEdit, QDateTimeEdit {{ background: #151820; border: 1px solid {BORDER}; border-radius: 9px;
    padding: 5px 8px; selection-background-color: {ACCENT}; }}
QTimeEdit:focus, QDateTimeEdit:focus {{ border-color: {ACCENT}; }}
QTimeEdit::up-button, QTimeEdit::down-button,
QDateTimeEdit::up-button, QDateTimeEdit::down-button {{
    width: 15px; background: #1d212a; border: none; }}
QTimeEdit::up-button:hover, QTimeEdit::down-button:hover,
QDateTimeEdit::up-button:hover, QDateTimeEdit::down-button:hover {{ background: #262c38; }}
QComboBox {{ background: #151820; border: 1px solid {BORDER}; border-radius: 9px;
    padding: 5px 10px; }}
QComboBox:focus {{ border-color: {ACCENT}; }}
QComboBox::drop-down {{ width: 22px; border: none; }}
QComboBox QAbstractItemView {{ background: #1b1e26; border: 1px solid {BORDER};
    selection-background-color: rgba(79, 140, 255, 0.22); outline: none; }}
QCheckBox {{ spacing: 7px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 5px;
    border: 1px solid {BORDER}; background: #151820; }}
QCheckBox::indicator:hover {{ border-color: #41506b; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}
QSlider::groove:horizontal {{ height: 6px; background: #262c38; border-radius: 3px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 3px; }}
QSlider::handle:horizontal {{ width: 16px; height: 16px; margin: -6px 0; border-radius: 8px;
    background: #ffffff; }}
QProgressBar {{ background: #262c38; border: none; border-radius: 4px; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 4px; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #333a49; border-radius: 5px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #414a5d; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: none; }}
QMenu {{ background: #1b1e26; border: 1px solid {BORDER}; border-radius: 10px; padding: 6px; }}
QMenu::item {{ padding: 7px 26px 7px 14px; border-radius: 7px; }}
QMenu::item:selected {{ background: rgba(79, 140, 255, 0.22); }}
QMenu::item:disabled {{ color: #6b7385; }}
QMenu::separator {{ height: 1px; background: {BORDER}; margin: 6px 8px; }}
QToolTip {{ background: #151820; color: {TEXT}; border: 1px solid {BORDER}; padding: 5px; }}
QMessageBox {{ background: {BG}; }}
QMessageBox QLabel {{ color: {TEXT}; }}
QInputDialog {{ background: {BG}; }}
"""


def section_title(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("h2")
    return label


class Card(QFrame):
    """Карточка с вертикальным содержимым."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(18, 16, 18, 16)
        self.body.setSpacing(10)


class Switch(QAbstractButton):
    """Переключатель-пилюля с анимацией."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(44, 24)
        self._offset = 0.0
        self._anim = QPropertyAnimation(self, b"offset", self)
        self._anim.setDuration(150)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self.toggled.connect(self._animate)

    def _animate(self, checked: bool) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._offset)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()

    def _get_offset(self) -> float:
        return self._offset

    def _set_offset(self, value: float) -> None:
        self._offset = float(value)
        self.update()

    offset = Property(float, _get_offset, _set_offset)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        width, height = self.width(), self.height()
        on = QColor(ACCENT)
        off = QColor("#333a49")
        k = max(0.0, min(1.0, self._offset))
        track = QColor(
            int(off.red() + (on.red() - off.red()) * k),
            int(off.green() + (on.green() - off.green()) * k),
            int(off.blue() + (on.blue() - off.blue()) * k),
        )
        painter.setPen(Qt.NoPen)
        painter.setBrush(track)
        painter.drawRoundedRect(QRectF(0.5, 0.5, width - 1, height - 1), height / 2, height / 2)
        radius = height - 6
        x = 3 + k * (width - radius - 6)
        painter.setBrush(QColor("#ffffff"))
        painter.drawEllipse(QRectF(x, 3, radius, radius))


class NeedBar(QWidget):
    """Полоса потребности с подписью и процентом."""

    def __init__(self, title: str, color: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.title = title
        self.color = QColor(color)
        self.value = 0.0
        self.setFixedHeight(34)
        self.setMinimumWidth(180)

    def set_value(self, value: float) -> None:
        value = max(0.0, min(100.0, float(value)))
        if abs(value - self.value) > 0.4:
            self.value = value
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        font = QFont("Segoe UI")
        font.setPixelSize(11)
        painter.setFont(font)
        painter.setPen(QColor(MUTED))
        painter.drawText(QRectF(0, 0, self.width() - 46, 15), Qt.AlignLeft | Qt.AlignVCenter,
                         self.title)
        painter.setPen(QColor(TEXT))
        painter.drawText(QRectF(self.width() - 46, 0, 46, 15), Qt.AlignRight | Qt.AlignVCenter,
                         f"{int(round(self.value))}%")
        bar = QRectF(0, 20, self.width(), 7)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#262c38"))
        painter.drawRoundedRect(bar, 3.5, 3.5)
        color = self.color
        if self.value < 30:
            color = QColor(BAD)
        elif self.value < 55:
            color = QColor(WARN)
        fill = QRectF(0, 20, max(0.0, self.width() * self.value / 100.0), 7)
        painter.setBrush(color)
        painter.drawRoundedRect(fill, 3.5, 3.5)


class SpeciesCard(QFrame):
    """Карточка выбора вида с миниатюрой питомца."""

    clicked = Signal(str)

    def __init__(self, species: Species, stage: Stage, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.species = species
        self._stage_key = stage.key
        self.setObjectName("species")
        self.setProperty("checked", False)
        self.setAttribute(Qt.WA_Hover, True)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumWidth(150)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(4)
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setPixmap(render_pixmap(species, stage, "happy", 92))
        title = QLabel(species.title)
        title.setObjectName("h2")
        title.setAlignment(Qt.AlignCenter)
        tagline = QLabel(species.tagline)
        tagline.setObjectName("tiny")
        tagline.setWordWrap(True)
        tagline.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.preview)
        layout.addWidget(title)
        layout.addWidget(tagline)
        layout.addStretch(1)

    def set_stage(self, stage: Stage) -> None:
        if stage.key == self._stage_key:
            return
        self._stage_key = stage.key
        self.preview.setPixmap(render_pixmap(self.species, stage, "happy", 92))

    def set_checked(self, checked: bool) -> None:
        if bool(self.property("checked")) == checked:
            return
        self.setProperty("checked", checked)
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self.species.key)
        super().mousePressEvent(event)


class PetPreview(QWidget):
    """Живая миниатюра питомца для окна настроек."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.renderer = PetRenderer()
        self.species = None
        self.stage: Stage | None = None
        self.state = None
        self.t = 0.0
        self.setMinimumSize(190, 210)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._timer = QTimer(self)
        self._timer.setInterval(60)
        self._timer.timeout.connect(self._advance)
        self._timer.start()

    def set_species(self, species: Species) -> None:
        self.species = species
        self.update()

    def set_stage(self, stage: Stage) -> None:
        self.stage = stage
        self.update()

    def set_state(self, state) -> None:
        self.state = state
        self.stage = state.stage if state is not None else self.stage
        self.update()

    def _advance(self) -> None:
        self.t += 0.06
        if self.isVisible():
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        if self.species is None:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(0, 0, self.width(), self.height())
        painter.setPen(Qt.NoPen)
        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        gradient.setColorAt(0.0, QColor("#1e2431"))
        gradient.setColorAt(1.0, QColor("#161a23"))
        painter.setBrush(gradient)
        painter.drawRoundedRect(rect, 16, 16)
        mood = "happy"
        if self.state is not None:
            mood = self.state.mood()
        pet_rect = QRectF(rect.width() * 0.06, rect.height() * 0.04,
                          rect.width() * 0.88, rect.height() * 0.94)
        self.renderer.draw(painter, pet_rect, self.species,
                           RenderOptions(mood=mood, stage=self.stage, t=self.t))


class SettingRow(QWidget):
    """Строка настройки: заголовок с пояснением и элемент управления справа."""

    def __init__(self, title: str, subtitle: str, control: QWidget,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 4)
        layout.setSpacing(14)
        column = QVBoxLayout()
        column.setSpacing(1)
        label = QLabel(title)
        column.addWidget(label)
        if subtitle:
            hint = QLabel(subtitle)
            hint.setObjectName("tiny")
            hint.setWordWrap(True)
            column.addWidget(hint)
        layout.addLayout(column, 1)
        layout.addWidget(control, 0, Qt.AlignVCenter)


class Chip(QLabel):
    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setObjectName("chip")
        self.setProperty("active", False)

    def set_active(self, active: bool) -> None:
        if bool(self.property("active")) == active:
            return
        self.setProperty("active", active)
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()


def value_label(text: str, width: int = 48) -> QLabel:
    label = QLabel(text)
    label.setObjectName("h2")
    label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
    label.setFixedWidth(width)
    return label


def separator() -> QFrame:
    line = QFrame()
    line.setFixedHeight(1)
    line.setStyleSheet(f"background: {BORDER}; border: none;")
    return line


__all__ = [
    "ACCENT", "BAD", "BG", "BORDER", "CARD", "CARD_HOVER", "GOOD", "MUTED", "PANEL", "STYLE",
    "TEXT", "WARN", "Card", "Chip", "NeedBar", "PetPreview", "SettingRow", "SpeciesCard",
    "Switch", "section_title", "separator", "value_label",
]

_ = QPen  # QPen импортирован для совместимости со старыми темами
