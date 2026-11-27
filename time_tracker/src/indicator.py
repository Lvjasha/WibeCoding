"""Плавающий индикатор «программа запущена»."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QWidget

from fmt import fmt_duration
from ui import ACCENT, AMBER, BORDER, GREEN, MUTED, RED

_STATUS = {
    "tracking": (GREEN, "Идёт учёт"),
    "paused": (AMBER, "Пауза"),
    "idle": (MUTED, "Простой"),
}


class Indicator(QWidget):
    """Компактная плашка поверх всех окон: статус, текущее окно, время."""

    clicked = Signal()
    moved = Signal(QPoint)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
            | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Учёт времени: нажмите, чтобы открыть лог")

        self._state = "tracking"
        self._app = "—"
        self._label = "—"
        self._elapsed = 0.0
        self._drag_from: QPoint | None = None
        self._dragged = False

        self.setFixedHeight(46)
        self._relayout()
        self._blink = False
        self._blink_timer = QTimer(self)
        self._blink_timer.setInterval(900)
        self._blink_timer.timeout.connect(self._on_blink)
        self._blink_timer.start()

    # ---------------------------------------------------------------- данные
    def set_state(self, state: str) -> None:
        self._state = state if state in _STATUS else "tracking"
        self.update()

    def set_current(self, app: str, label: str, elapsed: float) -> None:
        self._app = app or "—"
        self._label = label or "—"
        self._elapsed = elapsed
        self._relayout()
        self.update()

    def _on_blink(self) -> None:
        self._blink = not self._blink
        self.update()

    # ------------------------------------------------------------- геометрия
    def _relayout(self) -> None:
        text = f"{self._app}  ·  {fmt_duration(self._elapsed)}"
        metrics = self.fontMetrics()
        width = 128 + metrics.horizontalAdvance(text)
        width = max(240, min(430, width))
        self.setFixedWidth(int(width))

    def paintEvent(self, event):  # noqa: N802 - Qt API
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(1, 1, self.width() - 2, self.height() - 2)

        p.setPen(QPen(QColor(BORDER), 1))
        p.setBrush(QColor(20, 22, 28, 236))
        p.drawRoundedRect(rect, 13, 13)

        color = QColor(_STATUS[self._state][0])
        alpha = 255 if self._state != "tracking" or self._blink else 120
        color.setAlpha(alpha)

        p.setPen(Qt.NoPen)
        p.setBrush(QColor(color.red(), color.green(), color.blue(), 55))
        p.drawEllipse(QRectF(15, 15, 16, 16))
        p.setBrush(color)
        p.drawEllipse(QRectF(20, 20, 6, 6))

        title_font = QFont("Segoe UI", 9, QFont.DemiBold)
        p.setFont(title_font)
        p.setPen(QColor("#ffffff"))
        p.drawText(QRectF(40, 7, self.width() - 56, 17),
                   Qt.AlignLeft | Qt.AlignVCenter, self._app)

        p.setFont(QFont("Segoe UI", 8))
        p.setPen(QColor(MUTED))
        text = self._label
        metrics = p.fontMetrics()
        width = self.width() - 56 - 78
        elided = metrics.elidedText(text, Qt.ElideRight, max(40, int(width)))
        p.drawText(QRectF(40, 24, width, 15), Qt.AlignLeft | Qt.AlignVCenter, elided)

        p.setFont(QFont("Segoe UI", 9, QFont.DemiBold))
        p.setPen(QColor(ACCENT if self._state == "tracking" else AMBER))
        p.drawText(QRectF(self.width() - 118, 7, 104, 32),
                   Qt.AlignRight | Qt.AlignVCenter, fmt_duration(self._elapsed))
        p.end()

    # ----------------------------------------------------------- перемещение
    def mousePressEvent(self, event):  # noqa: N802 - Qt API
        if event.button() == Qt.LeftButton:
            self._drag_from = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self._dragged = False
            event.accept()

    def mouseMoveEvent(self, event):  # noqa: N802 - Qt API
        if self._drag_from is None:
            return
        self._dragged = True
        self.move(event.globalPosition().toPoint() - self._drag_from)
        event.accept()

    def mouseReleaseEvent(self, event):  # noqa: N802 - Qt API
        if event.button() != Qt.LeftButton:
            return
        moved = self._dragged
        self._drag_from = None
        if moved:
            self.moved.emit(self.pos())
        else:
            self.clicked.emit()
        event.accept()

    def restore_position(self, pos: dict | None) -> None:
        screen = QGuiApplication.primaryScreen()
        area = screen.availableGeometry() if screen else None
        if pos:
            point = QPoint(int(pos.get("x", 0)), int(pos.get("y", 0)))
            if area and area.adjusted(-40, -40, 40, 40).contains(point):
                self.move(point)
                return
        if area:
            self.move(area.right() - self.width() - 24, area.top() + 24)

    def position_dict(self) -> dict:
        return {"x": self.x(), "y": self.y()}
