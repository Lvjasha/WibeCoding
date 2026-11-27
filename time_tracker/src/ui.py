"""Стиль, палитра и небольшие визуальные примитивы."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QRectF, Qt, QUrl
from PySide6.QtGui import (QColor, QDesktopServices, QFontMetrics, QIcon,
                           QLinearGradient, QPainter, QPen, QPixmap)
from PySide6.QtWidgets import QLabel, QWidget

from config import resource_path

BG = "#14161c"
PANEL = "#1a1d25"
CARD = "#20242e"
CARD_HOVER = "#262b37"
BORDER = "#2b303c"
TEXT = "#e9ecf3"
MUTED = "#98a1b4"
ACCENT = "#4f8cff"
GREEN = "#3ddc84"
AMBER = "#ffb648"
RED = "#ff5d6c"

# В exe ассеты лежат во временной папке распаковки, в dev-режиме — рядом с src.
_ASSETS = Path(resource_path("assets"))


def _asset_url(name: str) -> str:
    """Путь для QSS: кавычки нужны, если в пути есть пробелы (профиль Windows)."""
    path = (_ASSETS / name).as_posix()
    return f'url("{path}")'


STYLE = f"""
QWidget {{ color: {TEXT}; font: 13px 'Segoe UI'; }}
QMainWindow, QDialog {{ background: {BG}; }}
QWidget#root {{ background: {BG}; }}
QWidget#card {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 12px; }}
QWidget#panel {{ background: {PANEL}; border: 1px solid {BORDER}; border-radius: 14px; }}

QLabel {{ color: {TEXT}; background: transparent; }}
QLabel#h1 {{ font: 600 20px 'Segoe UI'; color: #ffffff; }}
QLabel#h2 {{ font: 600 15px 'Segoe UI'; color: #ffffff; }}
QLabel#muted {{ color: {MUTED}; font: 12px 'Segoe UI'; }}
QLabel#stat {{ font: 600 22px 'Segoe UI'; color: #ffffff; }}
QLabel#mono {{ font: 12px 'Consolas'; color: {MUTED}; }}

QPushButton {{
    color: {TEXT}; background: {CARD}; border: 1px solid {BORDER};
    border-radius: 9px; padding: 7px 14px;
}}
QPushButton:hover {{ background: {CARD_HOVER}; border-color: #3a4152; }}
QPushButton:pressed {{ background: #2b3140; }}
QPushButton:checked {{ background: rgba(79, 140, 255, 0.20);
    border-color: {ACCENT}; color: #ffffff; }}
QPushButton#primary {{ background: {ACCENT}; border: none; font: 600 13px 'Segoe UI'; }}
QPushButton#primary:hover {{ background: #659cff; }}
QPushButton#ghost {{ background: transparent; border: 1px solid {BORDER}; }}
QPushButton#ghost:hover {{ background: {CARD}; }}

QLineEdit, QComboBox, QSpinBox, QDateEdit {{
    background: #171a21; color: {TEXT}; border: 1px solid {BORDER};
    border-radius: 9px; padding: 7px 10px; selection-background-color: {ACCENT};
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDateEdit:focus {{ border-color: {ACCENT}; }}
QComboBox::drop-down, QDateEdit::drop-down {{
    subcontrol-origin: padding; subcontrol-position: center right;
    border: none; background: transparent; width: 20px;
}}
QComboBox::down-arrow, QDateEdit::down-arrow {{
    image: {_asset_url("chevron_down.png")}; width: 12px; height: 12px; margin-right: 4px;
}}
QComboBox::down-arrow:on, QDateEdit::down-arrow:on {{
    image: {_asset_url("chevron_up.png")};
}}
QComboBox QAbstractItemView {{
    background: #171a21; color: {TEXT}; border: 1px solid {BORDER};
    selection-background-color: {ACCENT}; outline: none;
}}
QCalendarWidget QWidget {{ background: #1b1e26; color: {TEXT}; }}
QCalendarWidget QAbstractItemView {{
    background: #1b1e26; color: {TEXT}; selection-background-color: {ACCENT};
    selection-color: #ffffff; outline: none;
}}
QCalendarWidget QToolButton {{
    background: transparent; color: {TEXT}; border: none; padding: 4px 8px;
}}
QCalendarWidget QToolButton:hover {{ background: {CARD_HOVER}; border-radius: 6px; }}

QTabWidget::pane {{ border: none; }}
QTabBar::tab {{
    background: transparent; color: {MUTED}; padding: 7px 16px;
    border: 1px solid transparent; border-radius: 9px; margin-right: 6px;
}}
QTabBar::tab:selected {{ background: rgba(79, 140, 255, 0.18); color: #ffffff;
    border-color: {ACCENT}; }}
QTabBar::tab:hover {{ color: #ffffff; }}

QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #333a49; border-radius: 5px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #414a5d; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: none; }}

QMenu {{
    background: #1b1e26; color: {TEXT}; border: 1px solid {BORDER};
    border-radius: 10px; padding: 6px;
}}
QMenu::item {{ padding: 7px 26px 7px 14px; border-radius: 7px; }}
QMenu::item:selected {{ background: rgba(79, 140, 255, 0.22); }}
QMenu::item:disabled {{ color: #6b7385; }}
QMenu::separator {{ height: 1px; background: {BORDER}; margin: 6px 8px; }}

QToolTip {{ background: #171a21; color: {TEXT}; border: 1px solid {BORDER}; padding: 5px; }}
QCheckBox {{ color: {TEXT}; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 5px;
    border: 1px solid #3a4152; background: #171a21; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}
"""

_AVATAR_COLORS = (
    "#4f8cff", "#3ddc84", "#ffb648", "#ff7a9c", "#a78bfa",
    "#38bdf8", "#fb923c", "#34d399", "#f472b6", "#c084fc",
)


def avatar_color(name: str) -> str:
    return _AVATAR_COLORS[sum(map(ord, name or "?")) % len(_AVATAR_COLORS)]


def initials(name: str) -> str:
    words = [w for w in (name or "?").replace("_", " ").split() if w]
    if not words:
        return "?"
    if len(words) == 1:
        return words[0][:2].upper()
    return (words[0][:1] + words[1][:1]).upper()


def make_icon(size: int = 64, active: bool = True) -> QIcon:
    """Иконка приложения и трея: циферблат с точкой статуса."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)

    rect = QRectF(size * 0.06, size * 0.06, size * 0.88, size * 0.88)
    grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
    grad.setColorAt(0.0, QColor("#3f7cf5"))
    grad.setColorAt(1.0, QColor("#1b3f8f"))
    p.setPen(Qt.NoPen)
    p.setBrush(grad)
    p.drawEllipse(rect)

    pen = QPen(QColor("#ffffff"))
    pen.setWidthF(max(1.5, size * 0.07))
    pen.setCapStyle(Qt.RoundCap)
    p.setPen(pen)
    p.drawLine(int(size * 0.5), int(size * 0.5), int(size * 0.5), int(size * 0.28))
    p.drawLine(int(size * 0.5), int(size * 0.5), int(size * 0.67), int(size * 0.58))

    p.setPen(QPen(QColor("#151821"), max(1.0, size * 0.04)))
    p.setBrush(QColor(GREEN if active else MUTED))
    p.drawEllipse(QRectF(size * 0.62, size * 0.62, size * 0.32, size * 0.32))
    p.end()
    return QIcon(pm)


class ElidedLabel(QLabel):
    """QLabel с обрезкой длинного текста по фактической ширине."""

    def __init__(self, text: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        self._full = text
        self.setMinimumWidth(20)
        super().setText(text)

    def setFullText(self, text: str) -> None:
        self._full = text
        self._apply()

    def fullText(self) -> str:
        return self._full

    def resizeEvent(self, event):  # noqa: N802 - Qt API
        super().resizeEvent(event)
        self._apply()

    def _apply(self) -> None:
        metrics = QFontMetrics(self.font())
        width = max(20, self.width() - 2)
        super().setText(metrics.elidedText(self._full, Qt.ElideRight, width))


class Avatar(QLabel):
    """Кружок с инициалами программы."""

    def __init__(self, name: str, diameter: int = 32, parent: QWidget | None = None):
        super().__init__(parent)
        self._d = diameter
        self.setFixedSize(diameter, diameter)
        self.setAlignment(Qt.AlignCenter)
        self.set_name(name)

    def set_name(self, name: str) -> None:
        color = QColor(avatar_color(name))
        self.setStyleSheet(
            f"background: rgba({color.red()}, {color.green()}, {color.blue()}, 42);"
            f"color: {avatar_color(name)}; border-radius: {self._d // 2}px;"
            f"font: 600 {max(9, self._d // 3)}px 'Segoe UI';"
        )
        self.setText(initials(name))


class LinkLabel(ElidedLabel):
    """Ссылка на вкладку: обрезается по ширине и открывается по клику."""

    def __init__(self, text: str = "", parent: QWidget | None = None):
        super().__init__(text, parent)
        self._url = ""
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet(f"color: {ACCENT}; font: 11px 'Segoe UI';")
        self.setToolTip("Открыть страницу в браузере")

    def set_url(self, url: str, text: str = "") -> None:
        self._url = url
        self.setFullText(text or url)
        self.setToolTip(url or "Открыть страницу в браузере")

    def mouseReleaseEvent(self, event):  # noqa: N802 - Qt API
        if self._url and event.button() == Qt.LeftButton:
            QDesktopServices.openUrl(QUrl(self._url))
            event.accept()
            return
        super().mouseReleaseEvent(event)


class Card(QWidget):
    """Панель с рамкой и скруглением (нужен WA_StyledBackground для QSS)."""

    def __init__(self, parent: QWidget | None = None, object_name: str = "card"):
        super().__init__(parent)
        self.setObjectName(object_name)
        self.setAttribute(Qt.WA_StyledBackground, True)


def card(parent: QWidget | None = None) -> Card:
    return Card(parent)


def hline(parent: QWidget | None = None) -> QWidget:
    line = QWidget(parent)
    line.setFixedHeight(1)
    line.setStyleSheet(f"background: {BORDER};")
    return line
