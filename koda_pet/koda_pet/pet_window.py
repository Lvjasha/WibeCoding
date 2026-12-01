"""Прозрачное окно питомца поверх рабочего стола."""

from __future__ import annotations

import math
from dataclasses import dataclass

from PySide6.QtCore import (QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal)
from PySide6.QtGui import (QColor, QCursor, QFont, QFontMetrics, QLinearGradient, QPainter,
                           QPainterPath, QPen)
from PySide6.QtWidgets import QApplication, QWidget

from .config import FRAME_MS, MAX_SCALE, MIN_SCALE, SCENE_H, SCENE_W
from .render import PetRenderer, RenderOptions
from .species import MOOD_TITLES, Species, stage_for_level, species_of
from .state import PetState, format_duration


@dataclass
class Bubble:
    text: str
    seconds: float
    kind: str = "speech"
    age: float = 0.0

    @property
    def alpha(self) -> float:
        fade_in = min(1.0, self.age / 0.18)
        fade_out = min(1.0, max(0.0, (self.seconds - self.age) / 0.35))
        return max(0.0, min(fade_in, fade_out))


class PetWindow(QWidget):
    """Окно со сценой: пузырь с репликой, сам питомец и таймер."""

    petted = Signal()
    settings_requested = Signal()
    menu_requested = Signal(QPoint)
    moved = Signal(QPoint)
    hover_changed = Signal(bool)

    def __init__(self, settings, state: PetState, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.settings = settings
        self.state = state
        self.species: Species = species_of(settings.species)
        self.renderer = PetRenderer()

        self._scale = float(settings.scale)
        self._t = 0.0
        self._bubble: Bubble | None = None
        self._hover = False
        self._hover_progress = 0.0
        self._blink = 0.0
        self._blink_timer = 2.5
        self._look = 0.0
        self._look_target = 0.0
        self._look_timer = 1.4
        self._shake = 0.0
        self._knock_left = 0.0
        # Часы простоя: тикают с первого оповещения и не зависят от стука.
        self._rage_elapsed = 0.0
        self._rage_clock = False
        self._mood_override: str | None = None
        self._mood_left = 0.0
        self._timer_left = 0.0
        self._timer_total = 0.0
        self._drag_origin: QPoint | None = None
        self._drag_start = QPoint()
        self._dragged = False
        self._press_on_badge = False

        flags = Qt.FramelessWindowHint | Qt.Tool | Qt.NoDropShadowWindowHint
        if settings.always_on_top:
            flags |= Qt.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setMouseTracking(True)
        self.setWindowTitle("Koda")
        self.setCursor(Qt.OpenHandCursor)
        self._apply_size()

        self._frame = QTimer(self)
        self._frame.setInterval(FRAME_MS)
        self._frame.timeout.connect(self._tick)
        self._frame.start()

    # --- геометрия и внешний вид ---------------------------------------------
    def _apply_size(self) -> None:
        self.resize(QSize(round(SCENE_W * self._scale), round(SCENE_H * self._scale)))
        self._update_mask()

    @property
    def scale(self) -> float:
        return self._scale

    def set_scale(self, scale: float) -> None:
        """Меняет размер питомца, сохраняя точку под центром окна на месте."""
        if abs(scale - self._scale) < 1e-3:
            return
        center = self.geometry().center()
        old_w = self.width()
        self._scale = scale
        self._apply_size()
        new_w = self.width()
        self.move(center.x() - new_w // 2, center.y() - self.height() // 2)
        _ = old_w
        self.moved.emit(self.pos())
        self.update()

    def set_species(self, key: str) -> None:
        self.species = species_of(key)
        self.update()

    def refresh(self, state: PetState | None = None) -> None:
        if state is not None:
            self.state = state
        self.update()

    def _pet_rect(self) -> QRectF:
        """Прямоугольник, в котором рисуется питомец (координаты сцены)."""
        top = 92.0 if self._bubble is not None else 52.0
        return QRectF(26.0, top, SCENE_W - 52.0, SCENE_H - top - 46.0)

    def _bubble_rect(self) -> QRectF:
        return QRectF(16.0, 8.0, SCENE_W - 32.0, 78.0)

    def _badge_rect(self) -> QRectF:
        return QRectF(SCENE_W - 96.0, SCENE_H - 46.0, 74.0, 30.0)

    def _top_limit(self) -> float:
        """Верх доступной области рисования (координаты сцены).

        Под пузырём и hover-карточкой верх занят, поэтому питомец рисуется
        ниже их; в остальное время доступен почти весь верх окна.
        """
        if self._bubble is not None or self._hover_progress > 0.02:
            return self._pet_rect().top()
        return 6.0

    def _update_mask(self) -> None:
        """Форма окна = весь прямоугольник.

        Маска меньше окна срезала контент: предметы над головой, искры и
        прыжки выходят за _pet_rect. Фон окна прозрачный, поэтому видно
        только нарисованное.
        """
        self.clearMask()

    def set_always_on_top(self, enabled: bool) -> None:
        if bool(self.windowFlags() & Qt.WindowStaysOnTopHint) == enabled:
            return
        visible = self.isVisible()
        self.setWindowFlag(Qt.WindowStaysOnTopHint, enabled)
        if visible:
            self.show()

    # --- сообщения -----------------------------------------------------------
    def show_message(self, text: str, seconds: float = 4.5, kind: str = "speech") -> None:
        if not self.settings.bubbles and kind == "speech":
            return
        self._bubble = Bubble(text=text, seconds=max(1.2, seconds), kind=kind)
        self._update_mask()
        self.update()

    def clear_message(self) -> None:
        self._bubble = None
        self._update_mask()
        self.update()

    @property
    def has_message(self) -> bool:
        return self._bubble is not None

    @property
    def mood_override(self) -> str | None:
        return self._mood_override

    @property
    def mood_left(self) -> float:
        return self._mood_left

    def set_mood_override(self, mood: str | None, seconds: float) -> None:
        """Ставит временное настроение; None снимает его."""
        self._mood_override = mood
        self._mood_left = max(0.0, float(seconds))
        self.update()

    def show_thought(self, text: str, seconds: float = 9.0) -> None:
        """Облачко-мысль над головой: пушистое облако с хвостиком из кружков."""
        self._bubble = Bubble(text=text, seconds=max(2.0, seconds), kind="thought")
        self._update_mask()
        self.update()

    def current_mood(self) -> str:
        if self._mood_override and self._mood_left > 0:
            return self._mood_override
        return self.state.mood()

    def start_timer(self, seconds: float) -> None:
        self._timer_total = max(1.0, float(seconds))
        self._timer_left = self._timer_total
        self._update_mask()
        self.update()

    def set_timer_left(self, seconds: float) -> None:
        self._timer_left = max(0.0, float(seconds))
        self.update()

    def stop_timer(self) -> None:
        self._timer_left = 0.0
        self._timer_total = 0.0
        self._update_mask()
        self.update()

    @property
    def timer_active(self) -> bool:
        return self._timer_left > 0

    def knock(self, seconds: float = 3.0) -> None:
        self._knock_left = max(self._knock_left, seconds)
        self._shake = 1.0
        self.update()

    def start_rage_clock(self) -> None:
        """Счётчик над головой: сколько прошло с первого оповещения о простое."""
        self._rage_elapsed = 0.0
        self._rage_clock = True
        self.update()

    def stop_rage_clock(self) -> None:
        self._rage_clock = False
        self._rage_elapsed = 0.0
        self._knock_left = 0.0
        self._shake = 0.0
        self.update()

    @property
    def rage_elapsed(self) -> float:
        return self._rage_elapsed

    @property
    def rage_clock_on(self) -> bool:
        return self._rage_clock

    @property
    def knocking(self) -> bool:
        return self._knock_left > 0

    # --- анимация ------------------------------------------------------------
    def _tick(self) -> None:
        dt = FRAME_MS / 1000.0
        self._t += dt
        if self._bubble is not None:
            self._bubble.age += dt
            if self._bubble.age >= self._bubble.seconds:
                self.clear_message()
        if self._mood_left > 0:
            self._mood_left -= dt
            if self._mood_left <= 0:
                self._mood_override = None
        if self._rage_clock:
            self._rage_elapsed += dt
        if self._knock_left > 0:
            self._knock_left -= dt
            self._shake = min(1.0, max(0.0, self._knock_left / 1.2))
            if self._knock_left <= 0:
                self._shake = 0.0
        # моргание
        self._blink_timer -= dt
        if self._blink_timer <= 0:
            self._blink = 1.0
            self._blink_timer = 2.4 + (hash(self._t) % 100) / 55.0
        if self._blink > 0:
            self._blink = max(0.0, self._blink - dt * 6.0)
        # взгляд в сторону курсора
        self._look_timer -= dt
        if self._look_timer <= 0:
            self._look_timer = 1.6 + (hash(self._t * 3) % 100) / 45.0
            self._look_target = ((hash(self._t * 7) % 200) / 100.0) - 1.0
        self._look += (self._look_target - self._look) * min(1.0, dt * 5.0)
        if self._hover:
            self._hover_progress = min(1.0, self._hover_progress + dt * 5.0)
        else:
            self._hover_progress = max(0.0, self._hover_progress - dt * 5.0)
        if self.isVisible():
            self.update()

    # --- отрисовка -----------------------------------------------------------
    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)
        painter.scale(self._scale, self._scale)

        mood = self.current_mood()
        stage = stage_for_level(self.state.level)

        if self._bubble is not None:
            self._draw_bubble(painter, self._bubble)
        elif self._hover_progress > 0.02:
            self._draw_hover_card(painter, self._hover_progress)

        if self._timer_left > 0 and self.settings.show_timer:
            self._draw_timer_badge(painter)

        # Рисование не обрезается по _pet_rect: над головой свободно всё до
        # верха окна, пока там не появились облачко реплик или карточка.
        opts = RenderOptions(
            mood=mood,
            stage=stage,
            t=self._t,
            scale=self._scale,
            blink=self._blink,
            look=self._look,
            shake=self._shake,
            ceiling=self._top_limit(),
        )
        self.renderer.draw(painter, self._pet_rect(), self.species, opts)

        if mood in ("sleeping", "sleepy"):
            self._draw_sleep_zzz(painter, stage)
        if self._knock_left > 0:
            self._draw_knock_effects(painter)
        if self._rage_clock:
            self._draw_rage_badge(painter)

    def _draw_bubble(self, painter: QPainter, bubble: Bubble) -> None:
        if bubble.kind == "thought":
            self._draw_thought(painter, bubble)
            return
        rect = self._bubble_rect()
        alpha = bubble.alpha
        painter.save()
        painter.setOpacity(alpha)

        tail_x = rect.center().x()
        path = QPainterPath()
        path.addRoundedRect(rect, 16, 16)
        tail = QPainterPath()
        tail.moveTo(tail_x - 9, rect.bottom() - 2)
        tail.lineTo(tail_x, rect.bottom() + 12)
        tail.lineTo(tail_x + 9, rect.bottom() - 2)
        tail.closeSubpath()
        shape = path.united(tail)

        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(10, 12, 18, 45))
        painter.drawPath(shape.translated(0, 3))

        if bubble.kind == "timer":
            gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
            gradient.setColorAt(0.0, QColor("#ff9f43"))
            gradient.setColorAt(1.0, QColor("#ff6b6b"))
            painter.setBrush(gradient)
            painter.setPen(QPen(QColor(255, 255, 255, 90), 1.0))
        elif bubble.kind == "alert":
            gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
            gradient.setColorAt(0.0, QColor("#ff5d6c"))
            gradient.setColorAt(1.0, QColor("#c9315c"))
            painter.setBrush(gradient)
            painter.setPen(QPen(QColor(255, 255, 255, 90), 1.0))
        else:
            painter.setBrush(QColor(255, 255, 255, 243))
            painter.setPen(QPen(QColor(196, 206, 224), 1.0))
        painter.drawPath(shape)

        font = QFont("Segoe UI")
        font.setFamilies(["Segoe UI", "Tahoma", "Arial"])
        font.setPixelSize(14)
        font.setWeight(QFont.DemiBold if bubble.kind != "speech" else QFont.Medium)
        painter.setFont(font)
        painter.setPen(QColor("#ffffff") if bubble.kind != "speech" else QColor("#1b2230"))
        text_rect = rect.adjusted(14, 10, -14, -10)
        painter.drawText(text_rect, Qt.AlignCenter | Qt.TextWordWrap, bubble.text)
        painter.restore()

    def _draw_thought(self, painter: QPainter, bubble: Bubble) -> None:
        """Рисованное облако-мысль: неровные «кучевые» лопасти и хвостик из кружков."""
        rect = self._bubble_rect()
        painter.save()
        painter.setOpacity(bubble.alpha)

        ink = QColor(58, 42, 32)
        cx = rect.center().x()
        cy = rect.center().y() - 2
        w = rect.width() * 0.46
        h = rect.height() * 0.44
        # Лопасти облака: окружности по эллипсу, задают пушистый силуэт.
        lobes = [
            (cx - w * 0.78, cy + h * 0.22, w * 0.52, h * 0.52),
            (cx + w * 0.78, cy + h * 0.18, w * 0.56, h * 0.50),
            (cx - w * 0.34, cy - h * 0.52, w * 0.58, h * 0.56),
            (cx + w * 0.40, cy - h * 0.48, w * 0.54, h * 0.52),
            (cx, cy + h * 0.12, w * 0.98, h * 0.78),
        ]
        shape = QPainterPath()
        shape.addEllipse(QPointF(*lobes[4][:2]), lobes[4][2], lobes[4][3])
        for lx, ly, lw, lh in lobes[:4]:
            blob = QPainterPath()
            blob.addEllipse(QPointF(lx, ly), lw, lh)
            shape = shape.united(blob)

        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(10, 12, 18, 38))
        painter.drawPath(shape.translated(0, 3))

        painter.setBrush(QColor(255, 255, 255, 248))
        painter.setPen(QPen(ink, 2.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        painter.drawPath(shape)

        # Тонкие «штрихи» поверх контура — эффект рисованной тушью.
        painter.setPen(QPen(QColor(58, 42, 32, 130), 1.3, Qt.SolidLine, Qt.RoundCap))
        painter.setBrush(Qt.NoBrush)
        for lx, ly, lw, lh in lobes[:4]:
            arc = QRectF(lx - lw, ly - lh, lw * 2, lh * 2)
            painter.drawArc(arc, 100 * 16, 70 * 16)

        # Хвостик: два кружка, уменьшающихся к голове.
        pet = self._pet_rect()
        anchor_x = pet.center().x() - pet.width() * 0.22
        anchor_y = pet.y() + 8
        for radius, dy in ((9.0, 26.0), (5.0, 14.0)):
            painter.setBrush(QColor(255, 255, 255, 246))
            painter.setPen(QPen(ink, 2.0))
            painter.drawEllipse(QPointF(anchor_x - radius * 0.8, anchor_y + dy), radius,
                                radius * 0.86)

        font = QFont("Segoe UI")
        font.setFamilies(["Segoe UI", "Tahoma", "Arial"])
        font.setPixelSize(13)
        font.setWeight(QFont.Medium)
        painter.setFont(font)
        painter.setPen(QColor(40, 30, 22))
        text_rect = QRectF(cx - w * 0.82, cy - h * 0.5, w * 1.64, h * 1.1)
        painter.drawText(text_rect, Qt.AlignCenter | Qt.TextWordWrap, "💭 " + bubble.text)
        painter.restore()

    def _draw_hover_card(self, painter: QPainter, progress: float) -> None:
        rect = self._bubble_rect()
        card_h = rect.height() + 28  # запас для 4 полосок потребностей
        card_rect = QRectF(rect.x(), rect.y(), rect.width(), card_h)
        painter.save()
        painter.setOpacity(progress)
        painter.setPen(QPen(QColor(70, 82, 105), 1.0))
        painter.setBrush(QColor(22, 26, 34, 240))
        painter.drawRoundedRect(card_rect, 14, 14)

        font = QFont("Segoe UI")
        font.setFamilies(["Segoe UI", "Tahoma", "Arial"])
        font.setPixelSize(13)
        font.setWeight(QFont.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor("#ffffff"))
        name = self.settings.name or "Koda"
        painter.drawText(QRectF(rect.x() + 14, rect.y() + 8, rect.width() - 28, 18),
                         Qt.AlignLeft | Qt.AlignVCenter, name)

        font.setPixelSize(11)
        font.setWeight(QFont.Normal)
        painter.setFont(font)
        painter.setPen(QColor("#98a1b4"))
        stage = stage_for_level(self.state.level)
        mood = MOOD_TITLES.get(self.current_mood(), "")
        info = f"ур. {self.state.level} · {stage.title} · {mood}"
        painter.drawText(QRectF(rect.x() + 14, rect.y() + 26, rect.width() - 28, 14),
                         Qt.AlignLeft | Qt.AlignVCenter, info)

        needs = (
            ("Сытость", self.state.hunger, QColor("#ffb648")),
            ("Энергия", self.state.energy, QColor("#4f8cff")),
            ("Игры", self.state.fun, QColor("#3ddc84")),
            ("Чистота", self.state.hygiene, QColor("#7fd3b8")),
        )
        top = rect.y() + 46
        bar_w = rect.width() - 92
        font.setPixelSize(10)
        painter.setFont(font)
        for index, (title, value, color) in enumerate(needs):
            y = top + index * 12
            painter.setPen(QColor("#8d96a8"))
            painter.drawText(QRectF(rect.x() + 14, y, 52, 10), Qt.AlignLeft | Qt.AlignVCenter,
                             title)
            track = QRectF(rect.x() + 68, y + 3, bar_w, 5)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#2b3240"))
            painter.drawRoundedRect(track, 2.5, 2.5)
            fill = QRectF(track.x(), track.y(), max(2.0, track.width() * value / 100.0), 5)
            painter.setBrush(color if value >= 30 else QColor("#ff5d6c"))
            painter.drawRoundedRect(fill, 2.5, 2.5)
        painter.restore()

    def _draw_timer_badge(self, painter: QPainter) -> None:
        rect = self._badge_rect()
        progress = 0.0 if self._timer_total <= 0 else max(
            0.0, min(1.0, self._timer_left / self._timer_total))
        painter.save()
        painter.setPen(QPen(QColor(255, 255, 255, 70), 1.0))
        painter.setBrush(QColor(20, 24, 32, 232))
        painter.drawRoundedRect(rect, 15, 15)

        ring = QRectF(rect.x() + 5, rect.y() + 5, 20, 20)
        painter.setPen(QPen(QColor(52, 60, 76), 3.0))
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(ring)
        pen = QPen(QColor("#ff9f43") if self._timer_left > 10 else QColor("#ff5d6c"), 3.0)
        pen.setCapStyle(Qt.RoundCap)
        painter.setPen(pen)
        painter.drawArc(ring, 90 * 16, -int(360 * 16 * progress))

        font = QFont("Consolas")
        font.setPixelSize(13)
        font.setWeight(QFont.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor("#ffffff"))
        text_rect = QRectF(rect.x() + 30, rect.y(), rect.width() - 34, rect.height())
        painter.drawText(text_rect, Qt.AlignLeft | Qt.AlignVCenter,
                         format_duration(self._timer_left))
        painter.restore()

    def _draw_sleep_zzz(self, painter: QPainter, stage) -> None:
        pet = self._pet_rect()
        base_x = pet.center().x() + pet.width() * 0.24
        base_y = pet.y() + pet.height() * 0.24
        painter.save()
        font = QFont("Segoe UI")
        font.setWeight(QFont.Bold)
        for i in range(3):
            phase = (self._t * 0.42 + i / 3.0) % 1.0
            size = 10 + int(phase * 10)
            font.setPixelSize(size)
            painter.setFont(font)
            painter.setPen(QColor(226, 234, 250, int(200 * (1 - phase))))
            x = base_x + phase * 22
            y = base_y - phase * 46
            painter.drawText(QPointF(x, y), "z")
        painter.restore()

    def _draw_knock_effects(self, painter: QPainter) -> None:
        pet = self._pet_rect()
        painter.save()
        center = QPointF(pet.right() - 12, pet.center().y() - 10)
        pulse = (math.sin(self._t * 26.0) + 1) / 2
        for i in range(3):
            radius = 16 + i * 13 + pulse * 8
            alpha = int(190 * (1 - i / 3.5) * (0.5 + pulse * 0.5))
            pen = QPen(QColor(255, 120, 130, alpha), 2.6)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawArc(QRectF(center.x() - radius, center.y() - radius, radius * 2,
                                   radius * 2), -75 * 16, 150 * 16)
        painter.restore()

    def _draw_rage_badge(self, painter: QPainter) -> None:
        """Счётчик над головой: сколько прошло с первого стука.

        Отдельно от нижнего бейджа таймера: тот показывает, сколько осталось,
        а этот — сколько питомец уже злится.
        """
        pet = self._pet_rect()
        text = format_duration(self._rage_elapsed)
        font = QFont("Consolas")
        font.setPixelSize(15)
        font.setWeight(QFont.Bold)
        painter.save()
        painter.setFont(font)
        metrics = QFontMetrics(font)
        tw = metrics.horizontalAdvance(text)
        bw = tw + 30.0
        bh = 24.0
        bx = pet.center().x() - bw / 2.0
        by = pet.top() - bh + 4.0
        rect = QRectF(bx, by, bw, bh)

        # Красная рамка пульсирует в такт ударам — видно, что это не таймер.
        pulse = 0.5 + 0.5 * math.sin(self._t * 7.0)
        painter.setPen(QPen(QColor(255, 70, 90, int(150 + 90 * pulse)), 1.6))
        painter.setBrush(QColor(38, 14, 20, 224))
        painter.drawRoundedRect(rect, 12, 12)

        # Точка-индикатор слева.
        dot_r = 4.0
        dot_x = rect.x() + 11.0
        dot_y = rect.center().y()
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(255, 70, 90, int(170 + 70 * pulse)))
        painter.drawEllipse(QPointF(dot_x, dot_y), dot_r, dot_r)

        painter.setPen(QColor("#ffd9de"))
        painter.drawText(QRectF(rect.x() + 19, rect.y(), rect.width() - 23, rect.height()),
                         Qt.AlignLeft | Qt.AlignVCenter, text)
        painter.restore()

    # --- мышь ----------------------------------------------------------------
    def _hit_badge(self, pos: QPoint) -> bool:
        if self._timer_left <= 0:
            return False
        rect = self._badge_rect()
        scaled = QRectF(rect.x() * self._scale, rect.y() * self._scale,
                        rect.width() * self._scale, rect.height() * self._scale)
        return scaled.contains(QPointF(pos))

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self._drag_origin = event.globalPosition().toPoint()
            self._drag_start = self.pos()
            self._dragged = False
            self._press_on_badge = self._hit_badge(event.position().toPoint())
            self.setCursor(Qt.ClosedHandCursor)
            event.accept()
            return
        if event.button() == Qt.RightButton:
            self.menu_requested.emit(event.globalPosition().toPoint())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag_origin is not None and event.buttons() & Qt.LeftButton:
            delta = event.globalPosition().toPoint() - self._drag_origin
            if not self._dragged and delta.manhattanLength() > 4:
                self._dragged = True
            if self._dragged:
                self.move(self._drag_start + delta)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton and self._drag_origin is not None:
            self.setCursor(Qt.OpenHandCursor)
            if self._dragged:
                self.moved.emit(self.pos())
            elif self._press_on_badge:
                self.menu_requested.emit(event.globalPosition().toPoint())
            else:
                self.petted.emit()
            self._drag_origin = None
            self._dragged = False
            self._press_on_badge = False
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self.settings_requested.emit()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.hover_changed.emit(True)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.hover_changed.emit(False)
        super().leaveEvent(event)

    def wheelEvent(self, event) -> None:  # noqa: N802
        step = 0.05 if event.angleDelta().y() > 0 else -0.05
        target = max(MIN_SCALE, min(MAX_SCALE, round(self._scale + step, 2)))
        if abs(target - self._scale) > 1e-3:
            self.set_scale(target)
            self.scaled.emit(target)
        event.accept()

    scaled = Signal(float)

    # --- позиция -------------------------------------------------------------
    def _work_area(self) -> QRect:
        screen = self.screen()
        if screen is None:
            primary = QApplication.primaryScreen()
            screen = primary
        if screen is None:
            return QRect(0, 0, 1280, 800)
        return screen.availableGeometry()

    def clamp_to_screen(self) -> None:
        area = self._work_area()
        x = min(max(self.x(), area.left() - 20), area.right() - self.width() + 20)
        y = min(max(self.y(), area.top() - 10), area.bottom() - self.height() + 40)
        if (x, y) != (self.x(), self.y()):
            self.move(x, y)

    def default_position(self) -> QPoint:
        area = self._work_area()
        return QPoint(area.right() - self.width() - 24, area.bottom() - self.height() - 8)

    def save_position(self) -> None:
        self.settings.pos = [self.x(), self.y()]
        self.settings.save()

    def restore_position(self) -> None:
        if self.settings.pos:
            self.move(QPoint(*self.settings.pos))
        else:
            self.move(self.default_position())
        self.clamp_to_screen()
