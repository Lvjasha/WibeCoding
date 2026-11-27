"""Переиспользуемые элементы интерфейса: карточки статистики, строки с полосами."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout,
                               QWidget)

from fmt import fmt_total
from ui import (ACCENT, AMBER, BORDER, CARD, GREEN, MUTED, TEXT, Avatar, Card,
                ElidedLabel, LinkLabel)


class StatCard(Card):
    """Карточка с подписью и крупным значением."""

    def __init__(self, title: str, accent: str = ACCENT, parent: QWidget | None = None):
        super().__init__(parent)
        self.setMinimumHeight(84)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(4)

        self._title = QLabel(title.upper())
        self._title.setStyleSheet(
            f"color: {MUTED}; font: 600 10px 'Segoe UI'; letter-spacing: 1px;")
        self._value = QLabel("—")
        self._value.setObjectName("stat")
        self._value.setStyleSheet(f"color: #ffffff; font: 600 22px 'Segoe UI';")
        self._hint = QLabel("")
        self._hint.setObjectName("muted")

        layout.addWidget(self._title)
        layout.addWidget(self._value)
        layout.addWidget(self._hint)

        self._accent = accent
        self._hint.setStyleSheet(f"color: {MUTED}; font: 11px 'Segoe UI';")

    def set_value(self, value: str, hint: str = "") -> None:
        self._value.setText(value)
        self._hint.setText(hint)
        self._hint.setVisible(bool(hint))

    def paintEvent(self, event):  # noqa: N802 - Qt API
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(self._accent))
        p.drawRoundedRect(QRectF(0, 14, 3, self.height() - 28), 2, 2)
        p.end()


class TimeBar(QWidget):
    """Горизонтальная полоса-доля от максимума."""

    def __init__(self, color: str = ACCENT, parent: QWidget | None = None):
        super().__init__(parent)
        self._ratio = 0.0
        self._color = QColor(color)
        self.setFixedHeight(6)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set_ratio(self, ratio: float) -> None:
        self._ratio = max(0.0, min(1.0, ratio))
        self.update()

    def set_color(self, color: str) -> None:
        self._color = QColor(color)
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt API
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#2a2f3b"))
        p.drawRoundedRect(QRectF(0, 0, self.width(), 6), 3, 3)
        width = self.width() * self._ratio
        if width > 0.5:
            color = QColor(self._color)
            p.setBrush(color)
            p.drawRoundedRect(QRectF(0, 0, max(6.0, width), 6), 3, 3)
        p.end()


class TimeRow(QWidget):
    """Строка отчёта: аватар, название, заголовок страницы, ссылка, подпись, полоса, время."""

    def __init__(self, name: str, subtitle: str = "", color: str = ACCENT,
                 parent: QWidget | None = None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 8, 0, 8)
        layout.setSpacing(12)

        self._avatar = Avatar(name, 30)
        layout.addWidget(self._avatar, 0, Qt.AlignTop)

        center = QVBoxLayout()
        center.setSpacing(5)
        center.setContentsMargins(0, 0, 0, 0)
        self._name = ElidedLabel(name)
        self._name.setStyleSheet("font: 600 13px 'Segoe UI';")
        self._heading = ElidedLabel("")
        self._heading.setStyleSheet(f"color: {TEXT}; font: 12px 'Segoe UI';")
        self._heading.setVisible(False)
        self._link = LinkLabel("")
        self._link.setVisible(False)
        self._sub = ElidedLabel(subtitle)
        self._sub.setStyleSheet(f"color: {MUTED}; font: 11px 'Segoe UI';")
        self._bar = TimeBar(color)
        center.addWidget(self._name)
        center.addWidget(self._heading)
        center.addWidget(self._link)
        center.addWidget(self._sub)
        center.addSpacing(2)
        center.addWidget(self._bar)
        layout.addLayout(center, 1)

        self._value = QLabel("—")
        self._value.setStyleSheet("font: 600 13px 'Segoe UI';")
        self._value.setAlignment(Qt.AlignRight | Qt.AlignTop)
        self._value.setMinimumWidth(84)
        layout.addWidget(self._value, 0, Qt.AlignTop)

    def set_ratio(self, ratio: float) -> None:
        self._bar.set_ratio(ratio)

    def set_heading(self, heading: str) -> None:
        """Показывает главный заголовок (h1) страницы под названием вкладки."""
        self._heading.setFullText(heading)
        self._heading.setToolTip(heading)
        self._heading.setVisible(bool(heading))

    def set_link(self, url: str, text: str = "") -> None:
        """Показывает адрес страницы под названием вкладки."""
        self._link.set_url(url, text)
        self._link.setVisible(bool(url))

    def set_value(self, seconds: float, suffix: str = "", tooltip: str = "") -> None:
        self._value.setText(f"{fmt_total(seconds)}{suffix}")
        self._value.setToolTip(tooltip)


class EmptyState(QWidget):
    """Заглушка для пустых списков."""

    def __init__(self, text: str, parent: QWidget | None = None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 36, 0, 36)
        label = QLabel(text)
        label.setAlignment(Qt.AlignCenter)
        label.setWordWrap(True)
        label.setStyleSheet(f"color: {MUTED}; font: 13px 'Segoe UI';")
        layout.addWidget(label)


class DayChart(QWidget):
    """Столбики по дням: наглядно видно распределение времени."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._items: list[tuple[str, float]] = []
        self.setMinimumHeight(150)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

    def set_items(self, items: list[tuple[str, float]]) -> None:
        self._items = list(items)
        self.update()

    def paintEvent(self, event):  # noqa: N802 - Qt API
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if not self._items:
            p.setPen(QColor(MUTED))
            p.setFont(QFont("Segoe UI", 9))
            p.drawText(self.rect(), Qt.AlignCenter, "Нет данных за период")
            p.end()
            return

        peak = max(value for _, value in self._items) or 1.0
        count = len(self._items)
        left, right, top, bottom = 6, 6, 22, 26
        width = max(1, self.width() - left - right)
        height = max(1, self.height() - top - bottom)
        slot = width / count
        bar_width = min(46.0, max(3.0, slot * 0.55))
        step = max(1, int(round(58 / slot))) if slot < 58 else 1

        p.setPen(QPen(QColor(BORDER), 1))
        p.drawLine(int(left), int(top + height), int(left + width), int(top + height))

        for index, (label, value) in enumerate(self._items):
            ratio = value / peak
            bar_height = max(3.0, height * ratio)
            x = left + slot * index + (slot - bar_width) / 2
            y = top + height - bar_height
            color = QColor(ACCENT if ratio > 0.001 else "#2a2f3b")
            color.setAlpha(235 if ratio > 0.6 else 170)
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            p.drawRoundedRect(QRectF(x, y, bar_width, bar_height), 5, 5)

            if slot >= 44:
                p.setPen(QColor("#d7dcea"))
                p.setFont(QFont("Segoe UI", 8, QFont.DemiBold))
                p.drawText(QRectF(x - slot * 0.2, y - 17, bar_width + slot * 0.4, 14),
                           Qt.AlignCenter, fmt_total(value) if value >= 60 else "")

            if index % step == 0:
                p.setPen(QColor(MUTED))
                p.setFont(QFont("Segoe UI", 8))
                p.drawText(QRectF(x - slot * 0.35, top + height + 6,
                                  bar_width + slot * 0.7, 14),
                           Qt.AlignCenter, label)
        p.end()


def divider(parent: QWidget | None = None) -> QWidget:
    line = QWidget(parent)
    line.setFixedHeight(1)
    line.setStyleSheet(f"background: {BORDER};")
    return line


class Tag(QLabel):
    """Небольшая метка: «вкладка», «программа»."""

    def __init__(self, text: str, color: str = ACCENT, parent: QWidget | None = None):
        super().__init__(text, parent)
        c = QColor(color)
        self.setStyleSheet(
            f"color: {color}; background: rgba({c.red()}, {c.green()}, {c.blue()}, 36);"
            f"border-radius: 6px; padding: 1px 7px; font: 600 10px 'Segoe UI';")
        self.setAlignment(Qt.AlignCenter)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
