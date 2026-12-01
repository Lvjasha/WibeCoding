"""Векторный рендер питомца: шесть видов, четыре стадии, настроения и анимации."""

from __future__ import annotations

import math
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen,
                           QPixmap, QRadialGradient)

from .species import Species, Stage


@dataclass
class RenderOptions:
    mood: str = "content"
    stage: Stage | None = None
    t: float = 0.0
    scale: float = 1.0
    blink: float = 0.0
    look: float = 0.0
    shake: float = 0.0
    # Верх доступной области в координатах окна: рисование не обрезается по
    # _pet_rect, поэтому без этой подсказки пояс над головой кажется слишком
    # узким и мяч с тучкой сжимаются до пикселей.
    ceiling: float | None = None


def _mix(a: QColor, b: QColor, k: float) -> QColor:
    k = max(0.0, min(1.0, k))
    return QColor(
        int(a.red() + (b.red() - a.red()) * k),
        int(a.green() + (b.green() - a.green()) * k),
        int(a.blue() + (b.blue() - a.blue()) * k),
        int(a.alpha() + (b.alpha() - a.alpha()) * k),
    )


def _light(color: QColor, k: float) -> QColor:
    return _mix(color, QColor("#ffffff"), k)


def _dark(color: QColor, k: float) -> QColor:
    return _mix(color, QColor("#0e1017"), k)


def _fill(painter: QPainter, color: QColor) -> None:
    painter.setPen(Qt.NoPen)
    painter.setBrush(color)


def _outline(painter: QPainter, color: QColor, line: QColor, width: float) -> None:
    pen = QPen(line, width)
    pen.setJoinStyle(Qt.RoundJoin)
    pen.setCapStyle(Qt.RoundCap)
    painter.setPen(pen)
    painter.setBrush(color)


def _ellipse(painter: QPainter, cx: float, cy: float, rx: float, ry: float,
             color: QColor) -> None:
    _fill(painter, color)
    painter.drawEllipse(QPointF(cx, cy), rx, ry)


# Позы: как питомец стоит на полу.
ACTIVE_MOODS = ("excited", "playing", "dancing", "jumping", "ball")
CALM_MOODS = ("content", "sleeping", "sleepy", "working", "punished", "sick")


# Верхушка силуэта головы по видам: уши, рога и грива выступают выше эллипса
# головы, и без их учёта мяч и тучка оказываются «за» ними.
CROWN_K = {"frog": 0.76, "lion": 1.42, "fox": 1.46, "dragon": 1.30,
           "cat": 1.24, "meerkat": 0.93}


# Сколько unit нужно предмету НАД макушкой: тучка над куполом, лампочка,
# воздушный шарик. Числа выведены из выражений самих сцен (см. патчи 13), а
# не подобраны: купол 2+11 unit, облако 1.5+7*0.8+15.92; лампа 2+13*0.9+13*1.62.
# Сколько unit нужно над макушкой, чтобы предмет влез целиком.
# Значения измерены по пикселям всех видов и стадий, запас ~1.5 unit.
TOP_NEED = {"rain": 37.5, "idea": 44.0, "balloon": 39.0}
# Запас от верхушки предмета до края доступной области, в unit.
TOP_MARGIN = 2.0


class PetRenderer:
    """Рисует питомца в прямоугольнике сцены."""

    def draw(self, painter: QPainter, rect: QRectF, species: Species, opts: RenderOptions) -> None:
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)

        stage = opts.stage
        head_k = stage.head_scale if stage else 1.0
        body_k = stage.body_scale if stage else 1.0
        detail = stage.detail if stage else 0.7
        gray = stage.gray if stage else 0.0
        wrinkle = stage.wrinkle if stage else 0.0
        slump = stage.slump if stage else 0.0
        # Малыш заметно меньше взрослого, старый чуть «усыхает».
        grow = 0.80 + 0.20 * min(1.0, max(0.0, (stage.min_level if stage else 0) / 7.0))
        grow -= slump * 0.04

        unit = min(rect.width(), rect.height()) / 168.0 * grow
        mood = opts.mood

        # Предмет над головой (тучка, лампочка, воздушный шарик) обязан
        # остаться в кадре. У взрослого с карточкой/пузырём макушка доходит
        # до самого верха доступной области, поэтому персонаж уменьшается
        # ровно до размера, при котором предмет целиком влезает.
        need = TOP_NEED.get(mood)
        if need is not None:
            hk = (stage.head_scale if stage else 1.0) * (1.06 if species.body == "frog" else 1.0)
            bk = (stage.body_scale if stage else 1.0) * (
                1.16 if species.body == "stand" else 0.86 if species.body == "frog" else 1.0)
            height = (1.72 * 43.0 * bk + 11.0
                      + (0.42 + CROWN_K.get(species.key, 0.93)) * 40.0 * hk + slump * 5.0)
            top_limit = rect.top() if opts.ceiling is None else opts.ceiling
            unit = min(unit, (rect.bottom() - top_limit)
                         / (height + 6.0 + need + TOP_MARGIN))

        # Смещение по горизонтали: прогулка и наказание уводят питомца в сторону.
        drift = math.sin(opts.t * 1.4) * 1.2 * unit
        if mood == "walking":
            drift = math.sin(opts.t * 2.1) * 10.0 * unit
        elif mood == "punished":
            drift = -14.0 * unit
        cx = rect.center().x() + drift
        floor = rect.bottom() - 6 * unit

        breathing = math.sin(opts.t * 2.1) * 1.5 * unit
        if mood in ("sleeping", "sleepy"):
            breathing *= 2.0
        elif mood in ACTIVE_MOODS:
            breathing = abs(math.sin(opts.t * 4.6)) * 3.2 * unit
        elif mood == "sick":
            breathing = math.sin(opts.t * 1.1) * 2.4 * unit
        elif slump > 0:
            breathing *= 0.6

        bob = 0.0
        if mood == "excited":
            bob = -abs(math.sin(opts.t * 4.0)) * 5.0 * unit
        elif mood == "playing":
            bob = -abs(math.sin(opts.t * 3.2)) * 3.0 * unit
        elif mood == "knocking":
            bob = math.sin(opts.t * 24.0) * 2.0 * unit
        elif mood == "dancing":
            bob = -abs(math.sin(opts.t * 5.4)) * 7.0 * unit
        elif mood == "jumping":
            bob = -abs(math.sin(opts.t * 3.6)) * 20.0 * unit
        elif mood == "walking":
            bob = -abs(math.sin(opts.t * 4.2)) * 2.6 * unit
        elif mood == "sick":
            bob = math.sin(opts.t * 1.2) * 1.2 * unit
        elif mood == "ball":
            bob = -abs(math.sin(opts.t * 3.0)) * 4.0 * unit

        lean = 0.0
        if mood == "dancing":
            lean = math.sin(opts.t * 5.4) * 9.0
        elif mood == "punished":
            lean = -10.0
        elif mood == "working":
            lean = 6.0
        elif mood == "sick":
            lean = math.sin(opts.t * 0.9) * 4.0
        elif slump > 0:
            lean = slump * 7.0

        shake_x = math.sin(opts.t * 32.0) * 4.5 * unit * opts.shake
        painter.translate(cx + shake_x, floor + bob)
        painter.rotate(lean)

        palette = species.palette
        fur = palette.color("fur")
        fur_dark = palette.color("fur_dark")
        fur_light = palette.color("fur_light")
        belly = palette.color("belly")
        accent = palette.color("accent")
        line = palette.color("line")
        inner_ear = palette.color("inner_ear")
        eye_color = palette.color("eye")

        # Поседение: шерсть и контур светлеют, появляются «иней» на лапах и морде.
        if gray > 0:
            frost = QColor("#eef1f6")
            fur = _mix(fur, frost, gray * 0.42)
            fur_light = _mix(fur_light, frost, gray * 0.34)
            fur_dark = _mix(fur_dark, frost, gray * 0.24)
            belly = _mix(belly, frost, gray * 0.20)
            line = _mix(line, frost, gray * 0.30)

        if mood == "dirty":
            fur = _mix(fur, QColor("#8a7a60"), 0.16)
            fur_light = _mix(fur_light, QColor("#8a7a60"), 0.12)
        elif mood in ("sad", "bored", "sick"):
            fur = _mix(fur, QColor("#7b8496"), 0.10)

        standing = species.body in ("stand", "frog")
        body_w = 47 * unit * body_k
        body_h = 43 * unit * body_k
        if species.body == "stand":
            body_w *= 0.82
            body_h *= 1.16
        elif species.body == "frog":
            body_w *= 1.02
            body_h *= 0.86
        body_cy = -body_h - 11 * unit
        head_r = 40 * unit * head_k
        if species.body == "frog":
            head_r *= 1.06
        head_cy = body_cy - body_h * 0.72 - head_r * 0.42 - (slump * 5 * unit)

        self._shadow(painter, unit, body_w)
        self._tail(painter, species, unit, body_w, body_cy, body_h, fur, fur_dark, line, detail,
                   opts, gray)
        self._feet(painter, unit, body_w, fur, fur_dark, belly, line, species, opts, gray)
        self._body(painter, species, unit, body_w, body_h, body_cy, fur, fur_light, fur_dark,
                   belly, accent, line, detail, opts, breathing, wrinkle, gray)
        self._head(painter, species, unit, head_r, head_cy, fur, fur_light, fur_dark, belly,
                   inner_ear, accent, line, detail, opts, breathing, wrinkle, gray)
        self._face(painter, unit, head_r, head_cy, species, eye_color, line, accent, belly,
                   opts, detail, wrinkle)
        # Верх доступной области в локальных координатах питомца: с учётом
        # подпрыгивания тела, иначе объекты уходят за край в моменты прыжка.
        top_limit = rect.top() if opts.ceiling is None else opts.ceiling
        ceiling = top_limit - floor - bob
        self._extras(painter, unit, head_r, head_cy, body_w, body_cy, body_h, accent, opts,
                     species, wrinkle, gray, ceiling)

        _ = standing
        painter.restore()

    # --- крупные части --------------------------------------------------------
    def _shadow(self, painter: QPainter, unit: float, body_w: float) -> None:
        grad = QRadialGradient(QPointF(0, 0), body_w * 1.5)
        grad.setColorAt(0.0, QColor(18, 21, 32, 96))
        grad.setColorAt(0.65, QColor(18, 21, 32, 34))
        grad.setColorAt(1.0, QColor(18, 21, 32, 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(grad))
        painter.drawEllipse(QPointF(0, -1.5 * unit), body_w * 1.3, 8 * unit)

    def _tail(self, painter: QPainter, species: Species, unit: float, body_w: float,
              body_cy: float, body_h: float, fur: QColor, fur_dark: QColor, line: QColor,
              detail: float, opts: RenderOptions, gray: float) -> None:
        mood = opts.mood
        if mood in ("happy", "excited", "petting", "dancing"):
            swing = math.sin(opts.t * 4.6) * 14
        elif mood in ("angry", "knocking"):
            swing = math.sin(opts.t * 9.0) * 20
        elif mood in ("sleeping", "sleepy", "punished", "sick"):
            swing = 3 + math.sin(opts.t * 0.7) * 3
        else:
            swing = math.sin(opts.t * 2.0) * 7

        if species.tail == "none":
            return

        painter.save()
        painter.translate(body_w * 0.74, body_cy + body_h * 0.28)
        painter.rotate(swing)
        if species.tail == "fox":
            pen = QPen(fur_dark, 13 * unit, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            path = QPainterPath()
            path.moveTo(0, 2 * unit)
            path.cubicTo(16 * unit, 4 * unit, 30 * unit, -8 * unit, 31 * unit, -30 * unit)
            path.cubicTo(31.5 * unit, -38 * unit, 28 * unit, -44 * unit, 24 * unit, -46 * unit)
            painter.drawPath(path)
            if detail > 0.3:
                painter.setPen(QPen(QColor("#fdf3e6"), 12.5 * unit, Qt.SolidLine, Qt.RoundCap))
                tip = QPainterPath()
                tip.moveTo(26 * unit, -36 * unit)
                tip.cubicTo(30 * unit, -40 * unit, 26 * unit, -45 * unit, 23 * unit, -45 * unit)
                painter.drawPath(tip)
        elif species.tail == "striped":
            # Сурикат: длинный тонкий хвост с тёмными кольцами.
            path = QPainterPath()
            path.moveTo(0, 0)
            path.cubicTo(14 * unit, 6 * unit, 26 * unit, 2 * unit, 30 * unit, -14 * unit)
            painter.setPen(QPen(fur, 7.0 * unit, Qt.SolidLine, Qt.RoundCap))
            painter.setBrush(Qt.NoBrush)
            painter.drawPath(path)
            painter.setPen(QPen(_dark(line, 0.1), 2.0))
            painter.drawPath(path)
            if detail > 0.4:
                painter.setPen(QPen(_dark(fur_dark, 0.2), 6.4 * unit, Qt.SolidLine, Qt.RoundCap))
                for i in range(4):
                    pos = 0.28 + i * 0.18
                    point = path.pointAtPercent(pos)
                    painter.drawLine(point, point + QPointF(0, 0.1))
                    _ellipse(painter, point.x(), point.y(), 3.2 * unit, 1.6 * unit,
                             _dark(fur_dark, 0.25))
            _ellipse(painter, 30 * unit, -16 * unit, 3.4 * unit, 3.4 * unit,
                     _dark(fur_dark, 0.3))
        elif species.tail == "dragon":
            pen = QPen(fur_dark, 9 * unit, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            painter.setPen(pen)
            path = QPainterPath()
            path.moveTo(0, 2 * unit)
            path.cubicTo(18 * unit, 6 * unit, 30 * unit, -6 * unit, 26 * unit, -28 * unit)
            painter.drawPath(path)
            painter.setPen(QPen(fur, 5 * unit, Qt.SolidLine, Qt.RoundCap))
            painter.drawPath(path)
            if detail > 0.4:
                painter.setPen(QPen(_light(fur, 0.35), 4.0 * unit, Qt.SolidLine, Qt.RoundCap))
                for i in range(2):
                    y = -10 * unit - i * 9 * unit
                    painter.drawLine(QPointF(22 * unit + i * unit, y),
                                     QPointF(28 * unit + i * 1.5 * unit, y - 5 * unit))
        else:
            # Кошачий хвост (кот, лев) — лев получает кисточку на конце.
            pen = QPen(fur_dark, 8 * unit, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            painter.setPen(pen)
            path = QPainterPath()
            path.moveTo(0, 2 * unit)
            path.cubicTo(14 * unit, 5 * unit, 24 * unit, -4 * unit, 20 * unit, -24 * unit)
            painter.drawPath(path)
            if detail > 0.5:
                painter.setPen(QPen(fur, 4.5 * unit, Qt.SolidLine, Qt.RoundCap))
                painter.drawPath(path)
            if "tuft" in species.extras:
                _fill(painter, _dark(accent_color(species), 0.05))
                painter.drawEllipse(QPointF(20 * unit, -26 * unit), 6.0 * unit, 7.0 * unit)
        painter.restore()

    def _feet(self, painter: QPainter, unit: float, body_w: float, fur: QColor, fur_dark: QColor,
              belly: QColor, line: QColor, species: Species, opts: RenderOptions,
              gray: float) -> None:
        mood = opts.mood
        y = -6.5 * unit
        spread = body_w * 0.48

        # Перепончатые лапы лягушки: широкие, с пальцами-лучами.
        if species.body == "frog":
            hop = -abs(math.sin(opts.t * 3.6)) * 4 * unit if mood in ("jumping", "dancing") else 0
            for side in (-1, 1):
                fx = side * spread * 1.12
                fy = y + hop
                _outline(painter, _light(fur, 0.04), line, 1.9)
                painter.drawEllipse(QPointF(fx, fy), 17 * unit, 8.0 * unit)
                painter.setPen(QPen(_dark(line, 0.05), 1.4, Qt.SolidLine, Qt.RoundCap))
                for k in range(4):
                    angle = math.radians(-160 + k * 40)
                    tip_x = fx + math.cos(angle) * 16 * unit
                    tip_y = fy + math.sin(angle) * 6.0 * unit
                    painter.drawLine(QPointF(fx, fy - 1 * unit), QPointF(tip_x, tip_y))
                    _ellipse(painter, tip_x, tip_y, 2.4 * unit, 2.0 * unit, _light(fur, 0.12))
            return

        # Шагающие лапы: поочерёдно приподнимаются.
        lift = {1: 0.0, -1: 0.0}
        if mood == "walking":
            phase = math.sin(opts.t * 4.2)
            lift[1] = max(0.0, phase) * 5 * unit
            lift[-1] = max(0.0, -phase) * 5 * unit
        elif mood in ("dancing", "jumping"):
            phase = math.sin(opts.t * 5.4)
            lift[1] = max(0.0, phase) * 8 * unit
            lift[-1] = max(0.0, -phase) * 8 * unit
        elif mood == "punished":
            lift[1] = lift[-1] = 0.0

        for side in (-1, 1):
            fy = y - lift[side]
            _outline(painter, fur_dark, line, 1.9)
            painter.drawEllipse(QPointF(side * spread, fy), 14 * unit, 7.6 * unit)
            _fill(painter, _light(belly, 0.05))
            painter.drawEllipse(QPointF(side * spread, fy - 1.4 * unit), 8.4 * unit, 4.0 * unit)
            painter.setPen(QPen(_dark(line, 0.05), 1.0, Qt.SolidLine, Qt.RoundCap))
            for i in (-1, 0, 1):
                x = side * spread + i * 3.4 * unit
                painter.drawLine(QPointF(x, fy + 0.6 * unit), QPointF(x, fy + 3.6 * unit))
        _ = gray

    def _body(self, painter: QPainter, species: Species, unit: float, body_w: float,
              body_h: float, body_cy: float, fur: QColor, fur_light: QColor, fur_dark: QColor,
              belly: QColor, accent: QColor, line: QColor, detail: float, opts: RenderOptions,
              breathing: float, wrinkle: float, gray: float) -> None:
        grad = QLinearGradient(-body_w, body_cy - body_h, body_w, body_cy + body_h)
        grad.setColorAt(0.0, _light(fur, 0.10))
        grad.setColorAt(0.55, fur)
        grad.setColorAt(1.0, _dark(fur, 0.10))

        path = QPainterPath()
        if species.body == "stand":
            # Сурикат/лев/лисёнок: вытянутый торс, узкие плечи, широкие бёдра.
            path.moveTo(0, body_cy - body_h - breathing * 0.2)
            path.cubicTo(body_w * 0.72, body_cy - body_h * 0.88,
                         body_w * 0.86, body_cy - body_h * 0.1,
                         body_w * 0.92, body_cy + body_h * 0.55)
            path.cubicTo(body_w * 0.72, body_cy + body_h * 1.06, -body_w * 0.72,
                         body_cy + body_h * 1.06, -body_w * 0.92, body_cy + body_h * 0.55)
            path.cubicTo(-body_w * 0.86, body_cy - body_h * 0.1, -body_w * 0.72,
                         body_cy - body_h * 0.88, 0, body_cy - body_h - breathing * 0.2)
        elif species.body == "frog":
            # Лягушка: широкое приземистое тело, плоское дно.
            path.moveTo(0, body_cy - body_h * 0.92 - breathing * 0.2)
            path.cubicTo(body_w * 1.06, body_cy - body_h * 0.7,
                         body_w * 1.12, body_cy + body_h * 0.55,
                         body_w * 0.62, body_cy + body_h * 0.98)
            path.cubicTo(body_w * 0.2, body_cy + body_h * 1.1, -body_w * 0.2,
                         body_cy + body_h * 1.1, -body_w * 0.62, body_cy + body_h * 0.98)
            path.cubicTo(-body_w * 1.12, body_cy + body_h * 0.55, -body_w * 1.06,
                         body_cy - body_h * 0.7, 0, body_cy - body_h * 0.92 - breathing * 0.2)
        else:
            path.moveTo(0, body_cy - body_h - breathing * 0.2)
            path.cubicTo(body_w * 0.98, body_cy - body_h * 0.92,
                         body_w * 1.06, body_cy + body_h * 0.2,
                         body_w * 0.72, body_cy + body_h * 0.92)
            path.cubicTo(body_w * 0.4, body_cy + body_h * 1.12, -body_w * 0.4,
                         body_cy + body_h * 1.12, -body_w * 0.72, body_cy + body_h * 0.92)
            path.cubicTo(-body_w * 1.06, body_cy + body_h * 0.2, -body_w * 0.98,
                         body_cy - body_h * 0.92, 0, body_cy - body_h - breathing * 0.2)
        painter.setPen(QPen(line, 2.2))
        painter.setBrush(QBrush(grad))
        painter.drawPath(path)

        # светлый живот
        _fill(painter, belly)
        belly_path = QPainterPath()
        belly_path.moveTo(0, body_cy - body_h * 0.28)
        belly_path.cubicTo(body_w * 0.56, body_cy - body_h * 0.2,
                           body_w * 0.6, body_cy + body_h * 0.86,
                           0, body_cy + body_h * 1.04)
        belly_path.cubicTo(-body_w * 0.6, body_cy + body_h * 0.86,
                           -body_w * 0.56, body_cy - body_h * 0.2,
                           0, body_cy - body_h * 0.28)
        painter.drawPath(belly_path)

        if species.key == "dragon" and detail > 0.45:
            _fill(painter, _mix(accent, belly, 0.35))
            for i in range(3):
                y = body_cy + body_h * (0.02 + i * 0.22)
                spike = QPainterPath()
                spike.moveTo(-5.4 * unit, y)
                spike.lineTo(0, y - 5.2 * unit)
                spike.lineTo(5.4 * unit, y)
                spike.closeSubpath()
                painter.drawPath(spike)

        if species.key == "cat" and detail > 0.55:
            painter.setPen(QPen(_dark(fur, 0.13), 3.4, Qt.SolidLine, Qt.RoundCap))
            painter.setBrush(Qt.NoBrush)
            for i in range(2):
                y = body_cy - body_h * 0.42 + i * body_h * 0.36
                stripe = QPainterPath()
                stripe.moveTo(-body_w * 0.6, y)
                stripe.cubicTo(-body_w * 0.22, y - 4.6 * unit, body_w * 0.22, y + 3.6 * unit,
                               body_w * 0.56, y - 1.6 * unit)
                painter.drawPath(stripe)

        if species.key == "meerkat" and detail > 0.5:
            # Полоски на спине суриката.
            _fill(painter, _dark(fur_dark, 0.18))
            for i in range(3):
                y = body_cy - body_h * 0.1 + i * body_h * 0.26
                painter.drawEllipse(QPointF(-body_w * 0.66, y), 5.0 * unit, 2.4 * unit)
                painter.drawEllipse(QPointF(body_w * 0.66, y), 5.0 * unit, 2.4 * unit)

        # Морщинки/складки у старого питомца.
        if wrinkle > 0.3:
            painter.setPen(QPen(_dark(fur_dark, 0.1), 1.6, Qt.SolidLine, Qt.RoundCap))
            painter.setBrush(Qt.NoBrush)
            for i in range(2):
                y = body_cy + body_h * (0.34 + i * 0.24)
                fold = QPainterPath()
                fold.moveTo(-body_w * 0.42, y)
                fold.cubicTo(-body_w * 0.1, y + 3.0 * unit, body_w * 0.1, y - 2.4 * unit,
                             body_w * 0.4, y + 0.6 * unit)
                painter.drawPath(fold)

        self._arms(painter, species, unit, body_w, body_cy, body_h, fur, fur_dark, line, opts,
                   gray)
        if species.key == "dragon" and detail > 0.45:
            self._wings(painter, unit, body_w, body_cy, body_h, accent, line, opts)

    def _arms(self, painter: QPainter, species: Species, unit: float, body_w: float,
              body_cy: float, body_h: float, fur: QColor, fur_dark: QColor, line: QColor,
              opts: RenderOptions, gray: float) -> None:
        mood = opts.mood
        swing = math.sin(opts.t * 2.4) * 2.6 * unit
        raise_l = raise_r = 0.0
        if mood == "knocking":
            swing = math.sin(opts.t * 24.0) * 6 * unit
            raise_r = -16 * unit
        elif mood in ACTIVE_MOODS:
            swing = math.sin(opts.t * 6.0) * 5 * unit
        if mood == "dancing":
            phase = math.sin(opts.t * 5.4)
            raise_l = -18 * unit * max(0.0, phase)
            raise_r = -18 * unit * max(0.0, -phase)
        elif mood == "ball":
            # Мяч скачет внизу, поэтому лапы тянутся к полу, а не вверх.
            phase = math.sin(opts.t * 3.0)
            raise_l = raise_r = 8 * unit * max(0.0, -phase)
        elif mood == "working":
            phase = math.sin(opts.t * 3.4)
            raise_l = -6 * unit * max(0.0, phase)
            raise_r = -6 * unit * max(0.0, -phase)
        elif mood == "punished":
            raise_l = raise_r = 8 * unit
        elif mood == "jumping":
            raise_l = raise_r = -12 * unit
        elif mood in ("flowers", "give_flowers", "balloon", "flirt"):
            # Обе лапы собраны к центру — питомец держит букет, шарик или цветок.
            hold = -10 * unit if mood == "balloon" else -14 * unit
            raise_l = raise_r = hold
        elif mood == "eating":
            # Лапы чуть сведены и подняты: в них мороженое и яблоко.
            raise_l = raise_r = -10 * unit
        elif mood == "rain":
            # Правая лапа поднята к куполу: иначе стержень зонта тянется
            # через всё лицо к животу и выглядит как рамка вокруг головы.
            raise_l = raise_r = -40 * unit

        # Лягушка: тонкие длинные руки-линии с растопыренными пальцами.
        if species.body == "frog":
            for side in (-1, 1):
                sx = side * body_w * 0.78
                sy = body_cy - body_h * 0.1
                hx = side * body_w * 1.24
                hy = body_cy - body_h * 0.5 + swing * side
                hy += raise_l if side < 0 else raise_r
                painter.setPen(QPen(fur, 5.4 * unit, Qt.SolidLine, Qt.RoundCap))
                painter.drawLine(QPointF(sx, sy), QPointF(hx, hy))
                painter.setPen(QPen(_dark(line, 0.05), 1.6, Qt.SolidLine, Qt.RoundCap))
                for k in range(4):
                    ang = math.radians(-60 + k * 40)
                    painter.drawLine(QPointF(hx, hy),
                                     QPointF(hx + math.cos(ang) * 8 * unit,
                                             hy + math.sin(ang) * 8 * unit))
            return

        hand_color = _dark(fur_dark, 0.25) if "dark_hands" in species.extras else \
            _light(fur_dark, 0.12)
        # В «держащих» настроениях лапы сходятся к центру — там будет предмет.
        pull = 0.52 if mood in ("flowers", "give_flowers", "balloon", "flirt") else 0.9
        for side in (-1, 1):
            y = body_cy + body_h * 0.16 + swing * side
            y += raise_l if side < 0 else raise_r
            x = side * body_w * pull
            _outline(painter, _light(fur, 0.02), line, 1.9)
            painter.drawEllipse(QPointF(x, y), 8.4 * unit, 11.4 * unit)
            _fill(painter, hand_color)
            painter.drawEllipse(QPointF(x, y + 2.0 * unit), 4.6 * unit, 6.2 * unit)
        _ = gray

    def _wings(self, painter: QPainter, unit: float, body_w: float, body_cy: float,
               body_h: float, accent: QColor, line: QColor, opts: RenderOptions) -> None:
        flap = math.sin(opts.t * (5.0 if opts.mood in ACTIVE_MOODS else 1.8))
        for side in (-1, 1):
            base_x = side * body_w * 0.66
            base_y = body_cy - body_h * 0.34
            path = QPainterPath()
            path.moveTo(base_x, base_y)
            path.cubicTo(base_x + side * 24 * unit, base_y - 26 * unit - flap * 3 * unit,
                         base_x + side * 46 * unit, base_y - 12 * unit - flap * 3 * unit,
                         base_x + side * 36 * unit, base_y + 14 * unit)
            path.cubicTo(base_x + side * 28 * unit, base_y + 2 * unit,
                         base_x + side * 20 * unit, base_y - 2 * unit,
                         base_x, base_y + 6 * unit)
            path.closeSubpath()
            painter.setPen(QPen(line, 1.7))
            painter.setBrush(_light(accent, 0.30))
            painter.drawPath(path)
            painter.setPen(QPen(_dark(accent, 0.06), 1.2))
            for k in (0.35, 0.6):
                line_path = QPainterPath()
                line_path.moveTo(base_x + side * 6 * unit, base_y - 2 * unit)
                line_path.lineTo(base_x + side * (14 + 22 * k) * unit,
                                 base_y - 12 * unit - 8 * k * unit)
                painter.drawPath(line_path)

    def _head(self, painter: QPainter, species: Species, unit: float, head_r: float,
              head_cy: float, fur: QColor, fur_light: QColor, fur_dark: QColor, belly: QColor,
              inner_ear: QColor, accent: QColor, line: QColor, detail: float,
              opts: RenderOptions, breathing: float, wrinkle: float, gray: float) -> None:
        head_cy += breathing * 0.25
        # Грива льва рисуется до головы, чтобы голова лежала поверх.
        if "mane" in species.extras:
            self._mane(painter, unit, head_r, head_cy, opts, accent)
        self._ears(painter, species, unit, head_r, head_cy, fur, fur_dark, inner_ear, accent,
                   line, detail, opts)

        grad = QRadialGradient(QPointF(-head_r * 0.28, head_cy - head_r * 0.36), head_r * 1.9)
        grad.setColorAt(0.0, _light(fur, 0.14))
        grad.setColorAt(1.0, fur)
        painter.setPen(QPen(line, 2.3))
        painter.setBrush(QBrush(grad))

        if species.body == "frog":
            # Лягушка: широкая голова с торчащими в стороны щёчками и буграми глаз.
            head = QPainterPath()
            head.addEllipse(QPointF(0, head_cy + head_r * 0.12), head_r * 1.0, head_r * 0.76)
            for side in (-1, 1):
                cheek = QPainterPath()
                cheek.addEllipse(QPointF(side * head_r * 0.90, head_cy + head_r * 0.14),
                                 head_r * 0.36, head_r * 0.34)
                head = head.united(cheek)
                bump = QPainterPath()
                bump.addEllipse(QPointF(side * head_r * 0.46, head_cy - head_r * 0.36),
                                head_r * 0.42, head_r * 0.40)
                head = head.united(bump)
            painter.drawPath(head)
        else:
            painter.drawEllipse(QPointF(0, head_cy), head_r, head_r * 0.93)

        # светлая морда
        if species.key == "fox":
            muzzle = QPainterPath()
            muzzle.moveTo(-head_r * 0.56, head_cy + head_r * 0.02)
            muzzle.cubicTo(-head_r * 0.42, head_cy + head_r * 0.72, -head_r * 0.16,
                           head_cy + head_r * 0.88, 0, head_cy + head_r * 0.88)
            muzzle.cubicTo(head_r * 0.16, head_cy + head_r * 0.88, head_r * 0.42,
                           head_r * 0.72, head_r * 0.56, head_r * 0.02)
            muzzle.cubicTo(head_r * 0.3, head_r * 0.2 + head_cy, -head_r * 0.3,
                           head_cy + head_r * 0.2, -head_r * 0.56, head_cy + head_r * 0.02)
            painter.setPen(Qt.NoPen)
            painter.setBrush(belly)
            painter.drawPath(muzzle)
        elif species.body == "frog":
            # Белое «горло» лягушки.
            throat = QPainterPath()
            throat.moveTo(-head_r * 0.62, head_cy + head_r * 0.22)
            throat.cubicTo(-head_r * 0.5, head_cy + head_r * 0.92, head_r * 0.5,
                           head_cy + head_r * 0.92, head_r * 0.62, head_cy + head_r * 0.22)
            throat.closeSubpath()
            painter.setPen(Qt.NoPen)
            painter.setBrush(belly)
            painter.drawPath(throat)
        elif species.key == "lion":
            _fill(painter, belly)
            painter.drawEllipse(QPointF(0, head_cy + head_r * 0.42), head_r * 0.62,
                                head_r * 0.44)
        else:
            _fill(painter, belly)
            painter.drawEllipse(QPointF(0, head_cy + head_r * 0.36), head_r * 0.52,
                                head_r * 0.38)

        if species.key == "cat" and detail > 0.55:
            painter.setPen(QPen(_dark(fur, 0.1), 3.2, Qt.SolidLine, Qt.RoundCap))
            for i in range(3):
                x = -head_r * 0.24 + i * head_r * 0.24
                path = QPainterPath()
                path.moveTo(x, head_cy - head_r * 0.9)
                path.lineTo(x + head_r * 0.02, head_cy - head_r * 0.66)
                painter.drawPath(path)

        # Тёмные «очки» суриката вокруг глаз.
        if "eye_patches" in species.extras:
            _fill(painter, _dark(fur_dark, 0.35))
            for side in (-1, 1):
                painter.drawEllipse(QPointF(side * head_r * 0.37, head_cy - head_r * 0.12),
                                    head_r * 0.26, head_r * 0.24)

        # Седые брови и «иней» на морде у старого.
        if gray > 0.4:
            _fill(painter, QColor(240, 243, 248, 190))
            for side in (-1, 1):
                painter.drawEllipse(QPointF(side * head_r * 0.42, head_cy - head_r * 0.5),
                                    head_r * 0.16, head_r * 0.075)
            self._silver_beard(painter, unit, head_r, head_cy, species, gray)

    def _silver_beard(self, painter: QPainter, unit: float, head_r: float, head_cy: float,
                      species: Species, gray: float) -> None:
        """Седая борода и длинные усы — признак почтенного возраста."""
        frost = QColor(243, 246, 251)
        shade = QColor(214, 221, 232)
        alpha = int(150 + 100 * min(1.0, gray))
        chin = head_cy + head_r * 0.62

        # Усы: длинные, приспущенные вниз — как у дедушки.
        painter.setPen(QPen(QColor(frost.red(), frost.green(), frost.blue(), alpha),
                            2.0 * max(0.8, unit), Qt.SolidLine, Qt.RoundCap))
        for side in (-1, 1):
            for k, (spread, drop) in enumerate(((0.72, 0.10), (0.86, 0.30), (0.74, 0.52))):
                path = QPainterPath()
                path.moveTo(side * head_r * 0.26, chin - head_r * 0.16 + k * head_r * 0.05)
                path.quadTo(side * head_r * (spread * 0.66), chin + head_r * drop * 0.4,
                            side * head_r * spread, chin + head_r * drop)
                painter.drawPath(path)

        if species.body == "frog":
            return  # у лягушки подбородка нет — оставляем только усы

        # Борода: мягкая «капля» шерсти под подбородком.
        painter.setPen(QPen(QColor(206, 214, 228, alpha), 1.7))
        painter.setBrush(QColor(frost.red(), frost.green(), frost.blue(), alpha))
        beard = QPainterPath()
        beard.moveTo(-head_r * 0.40, chin - head_r * 0.04)
        beard.cubicTo(-head_r * 0.46, chin + head_r * 0.52, -head_r * 0.20,
                      chin + head_r * 0.78, 0, chin + head_r * 0.80)
        beard.cubicTo(head_r * 0.20, chin + head_r * 0.78, head_r * 0.46,
                      chin + head_r * 0.52, head_r * 0.40, chin - head_r * 0.04)
        beard.cubicTo(head_r * 0.18, chin + head_r * 0.16, -head_r * 0.18,
                      chin + head_r * 0.16, -head_r * 0.40, chin - head_r * 0.04)
        beard.closeSubpath()
        painter.drawPath(beard)

        # Пряди, чтобы борода не выглядела плоским пятном.
        painter.setPen(QPen(shade, 1.4, Qt.SolidLine, Qt.RoundCap))
        for dx in (-0.22, 0.0, 0.22):
            path = QPainterPath()
            path.moveTo(dx * head_r, chin + head_r * 0.12)
            path.quadTo(dx * head_r * 1.15, chin + head_r * 0.44,
                        dx * head_r * 0.7, chin + head_r * 0.66)
            painter.drawPath(path)

    def _mane(self, painter: QPainter, unit: float, head_r: float, head_cy: float,
              opts: RenderOptions, accent: QColor) -> None:
        """Рыжья грива льва: волнистое «солнце» из прядей."""
        wobble = math.sin(opts.t * 1.6) * 0.05
        painter.save()
        painter.translate(0, head_cy)
        dark = _dark(accent, 0.12)
        light = _light(accent, 0.14)
        for ring, radius, color in ((2, head_r * 1.42, dark), (1, head_r * 1.22, light)):
            painter.setPen(QPen(dark if ring == 2 else accent, 1.6))
            painter.setBrush(color)
            path = QPainterPath()
            petals = 12 + ring * 2
            for i in range(petals):
                angle = (i / petals) * math.tau + wobble
                r_out = radius * (1.0 if ring == 2 else 1.04)
                r_in = radius * 0.82
                tip = QPointF(math.cos(angle) * r_out, math.sin(angle) * r_out * 0.96)
                a0 = angle - math.tau / petals / 2
                a1 = angle + math.tau / petals / 2
                p0 = QPointF(math.cos(a0) * r_in, math.sin(a0) * r_in * 0.96)
                p1 = QPointF(math.cos(a1) * r_in, math.sin(a1) * r_in * 0.96)
                if i == 0:
                    path.moveTo(p0)
                path.quadTo(tip, p1)
            path.closeSubpath()
            painter.drawPath(path)
        painter.restore()

    def _ears(self, painter: QPainter, species: Species, unit: float, head_r: float,
              head_cy: float, fur: QColor, fur_dark: QColor, inner_ear: QColor, accent: QColor,
              line: QColor, detail: float, opts: RenderOptions) -> None:
        if species.ear == "none":
            return
        flop = 0.0
        if opts.mood in ("sad", "sick", "punished"):
            flop = 10.0
        elif opts.mood in ("excited", "dancing"):
            flop = -8.0
        for side in (-1, 1):
            painter.save()
            painter.translate(side * head_r * 0.6, head_cy - head_r * 0.5)
            painter.rotate(side * flop)
            painter.translate(-side * head_r * 0.6, -(head_cy - head_r * 0.5))
            if species.ear == "cat":
                outer = QPainterPath()
                outer.moveTo(side * head_r * 0.86, head_cy - head_r * 0.24)
                outer.lineTo(side * head_r * 0.74, head_cy - head_r * 1.24)
                outer.lineTo(side * head_r * 0.20, head_cy - head_r * 0.78)
                outer.closeSubpath()
                _outline(painter, fur, line, 2.1)
                painter.drawPath(outer)
                inner = QPainterPath()
                inner.moveTo(side * head_r * 0.76, head_cy - head_r * 0.34)
                inner.lineTo(side * head_r * 0.7, head_cy - head_r * 1.06)
                inner.lineTo(side * head_r * 0.32, head_cy - head_r * 0.76)
                inner.closeSubpath()
                _fill(painter, inner_ear)
                painter.drawPath(inner)
            elif species.ear == "fox":
                outer = QPainterPath()
                outer.moveTo(side * head_r * 0.94, head_cy - head_r * 0.14)
                outer.lineTo(side * head_r * 0.82, head_cy - head_r * 1.46)
                outer.lineTo(side * head_r * 0.12, head_cy - head_r * 0.8)
                outer.closeSubpath()
                _outline(painter, fur_dark, line, 2.1)
                painter.drawPath(outer)
                inner = QPainterPath()
                inner.moveTo(side * head_r * 0.82, head_cy - head_r * 0.3)
                inner.lineTo(side * head_r * 0.75, head_cy - head_r * 1.24)
                inner.lineTo(side * head_r * 0.26, head_cy - head_r * 0.78)
                inner.closeSubpath()
                _fill(painter, inner_ear)
                painter.drawPath(inner)
            elif species.ear == "round":
                # Круглые ушки суриката и львёнка.
                _outline(painter, fur_dark, line, 2.0)
                painter.drawEllipse(QPointF(side * head_r * 0.82, head_cy - head_r * 0.5),
                                    head_r * 0.2, head_r * 0.22)
                _fill(painter, inner_ear)
                painter.drawEllipse(QPointF(side * head_r * 0.82, head_cy - head_r * 0.5),
                                    head_r * 0.11, head_r * 0.13)
            else:
                fin = QPainterPath()
                fin.moveTo(side * head_r * 0.88, head_cy - head_r * 0.3)
                fin.cubicTo(side * head_r * 1.24, head_cy - head_r * 1.0,
                            side * head_r * 1.12, head_cy - head_r * 1.3,
                            side * head_r * 0.52, head_cy - head_r * 0.86)
                fin.closeSubpath()
                _outline(painter, _light(accent, 0.16), line, 2.0)
                painter.drawPath(fin)
                if detail > 0.35:
                    horn = QPainterPath()
                    horn.moveTo(side * head_r * 0.46, head_cy - head_r * 0.86)
                    horn.cubicTo(side * head_r * 0.44, head_cy - head_r * 1.4,
                                 side * head_r * 0.7, head_cy - head_r * 1.5,
                                 side * head_r * 0.62, head_cy - head_r * 1.1)
                    horn.closeSubpath()
                    _outline(painter, QColor("#f6e7c6"), _mix(line, QColor("#c9b183"), 0.5), 1.6)
                    painter.drawPath(horn)
            painter.restore()

    def _face(self, painter: QPainter, unit: float, head_r: float, head_cy: float,
              species: Species, eye_color: QColor, line: QColor, accent: QColor,
              belly: QColor, opts: RenderOptions, detail: float, wrinkle: float) -> None:
        mood = opts.mood
        frog = species.body == "frog"
        # У лягушки глаза — крупные белые шары, торчащие из бугров на макушке.
        eye_y = head_cy - head_r * (0.44 if frog else 0.10)
        eye_dx = head_r * (0.46 if frog else 0.37)
        eye_r = head_r * (0.33 if frog else 0.165)
        look = max(-1.0, min(1.0, opts.look)) * head_r * 0.04
        closed = mood == "sleeping" or opts.blink > 0.72
        happy_eyes = mood in ("happy", "petting", "dancing")
        sleepy_eyes = mood in ("sleepy", "sick", "punished")
        wide = mood in ("excited", "angry", "knocking", "hungry", "jumping", "ball")
        sad = mood in ("sad", "bored", "dirty", "punished", "sick")
        # Стук по экрану — самая злая мордочка: красные глаза и клыки.
        scary = mood == "knocking"

        for side in (-1, 1):
            ex = side * eye_dx + look
            if frog:
                # Белок крупного глаза лягушки сидит в бугре на макушке.
                _ellipse(painter, ex, eye_y, eye_r * 1.06, eye_r * 1.06,
                         QColor(255, 255, 255))
            if closed or sleepy_eyes:
                droop = 0.55 if sleepy_eyes else 0.85
                painter.setPen(QPen(line, 2.5, Qt.SolidLine, Qt.RoundCap))
                painter.setBrush(Qt.NoBrush)
                path = QPainterPath()
                path.moveTo(ex - eye_r * 1.05, eye_y)
                path.quadTo(ex, eye_y + eye_r * droop, ex + eye_r * 1.05, eye_y)
                painter.drawPath(path)
                continue
            if happy_eyes:
                painter.setPen(QPen(line, 2.5, Qt.SolidLine, Qt.RoundCap))
                painter.setBrush(Qt.NoBrush)
                path = QPainterPath()
                path.moveTo(ex - eye_r * 1.0, eye_y + eye_r * 0.28)
                path.quadTo(ex, eye_y - eye_r * 0.95, ex + eye_r * 1.0, eye_y + eye_r * 0.28)
                painter.drawPath(path)
                continue

            ry = eye_r * (1.2 if wide else 1.0)
            if sad:
                ry = eye_r * 0.9
            if scary:
                # Багровое свечение вокруг глаза — видно даже на светлом фоне.
                _ellipse(painter, ex, eye_y, eye_r * 1.75, ry * 1.55,
                         QColor(255, 60, 70, 46))
                _ellipse(painter, ex, eye_y, eye_r * 1.32, ry * 1.24,
                         QColor(255, 40, 60, 72))
            _ellipse(painter, ex, eye_y, eye_r * 0.92, ry,
                     QColor(255, 236, 238) if scary else QColor(255, 255, 255))
            if frog:
                # Зрачки лягушки: крупные, смотрят к центру головы (конвергенция).
                pupil = eye_r * (0.52 if not wide else 0.44)
                convergence = -side * eye_r * 0.12  # зрачок смещается к центру
                _ellipse(painter, ex + look * 0.5 + convergence, eye_y + 0.04 * eye_r,
                         pupil, pupil * 1.1, QColor("#ff2233") if scary else eye_color)
                # Большие блики на глазах лягушки.
                _ellipse(painter, ex - eye_r * 0.22 + look * 0.5, eye_y - pupil * 0.48,
                         pupil * 0.42, pupil * 0.42, QColor(255, 255, 255, 255))
                _ellipse(painter, ex + pupil * 0.22 + look * 0.5, eye_y + pupil * 0.28,
                         pupil * 0.18, pupil * 0.18, QColor(255, 255, 255, 220))
            else:
                pupil = eye_r * (0.44 if not wide else 0.36)
                if scary:
                    # Зрачок шире обычного: глаз «налит кровью».
                    pupil *= 1.22
                _ellipse(painter, ex + look * 0.5, eye_y + (0.06 * eye_r if sad else 0), pupil,
                         pupil * 1.1, QColor("#ff2233") if scary else eye_color)
                glint = QColor(255, 220, 225, 210) if scary else QColor(255, 255, 255, 240)
                _ellipse(painter, ex - pupil * 0.36 + look * 0.5, eye_y - pupil * 0.52,
                         pupil * 0.36, pupil * 0.36, glint)
                if mood in ("excited", "playing", "ball", "jumping"):
                    _ellipse(painter, ex + pupil * 0.34, eye_y + pupil * 0.46, pupil * 0.2,
                             pupil * 0.2, QColor(255, 255, 255, 200))

        if mood in ("angry", "knocking", "sad", "bored", "hungry", "punished"):
            painter.setPen(QPen(line, 2.3, Qt.SolidLine, Qt.RoundCap))
            for side in (-1, 1):
                x = side * eye_dx
                path = QPainterPath()
                if mood in ("angry", "knocking"):
                    path.moveTo(x - side * eye_r * 0.95, eye_y - eye_r * 1.55)
                    path.lineTo(x + side * eye_r * 0.95, eye_y - eye_r * 2.15)
                else:
                    path.moveTo(x - side * eye_r * 0.95, eye_y - eye_r * 2.05)
                    path.lineTo(x + side * eye_r * 0.95, eye_y - eye_r * 1.5)
                painter.drawPath(path)

        # «Гусиные лапки» и носогубные морщинки у старого.
        if wrinkle > 0.3:
            painter.setPen(QPen(_dark(line, 0.05), 1.5, Qt.SolidLine, Qt.RoundCap))
            painter.setBrush(Qt.NoBrush)
            for side in (-1, 1):
                x = side * (eye_dx + eye_r * 1.3)
                for k in range(3):
                    path = QPainterPath()
                    path.moveTo(x, eye_y - eye_r * 0.4 + k * eye_r * 0.45)
                    path.lineTo(x + side * eye_r * 0.7, eye_y - eye_r * 0.6 + k * eye_r * 0.6)
                    painter.drawPath(path)

        # Румянец у малышей и в хорошем настроении.
        if mood in ("happy", "excited", "petting", "playing", "dancing", "ball") or detail < 0.5:
            for side in (-1, 1):
                _ellipse(painter, side * head_r * 0.62, eye_y + head_r * 0.26,
                         head_r * 0.14, head_r * 0.075, QColor(255, 138, 160, 70))

        # Ноздри лягушки — на нижней кромке контура глаз, по центру между ними.
        nose_y = head_cy + head_r * (0.2 if not frog else -0.10)
        if species.key == "fox":
            nose = QPainterPath()
            nose.moveTo(-head_r * 0.085, nose_y - head_r * 0.01)
            nose.cubicTo(-head_r * 0.03, nose_y + head_r * 0.1, head_r * 0.03,
                         nose_y + head_r * 0.1, head_r * 0.085, nose_y - head_r * 0.01)
            nose.cubicTo(head_r * 0.05, nose_y - head_r * 0.06, -head_r * 0.05,
                         nose_y - head_r * 0.06, -head_r * 0.085, nose_y - head_r * 0.01)
            _fill(painter, QColor("#33241a"))
            painter.drawPath(nose)
        elif species.key == "lion":
            # Львиный нос — крупный, округлый, кирпичный.
            _fill(painter, QColor("#b5502a"))
            nose = QPainterPath()
            nose.moveTo(-head_r * 0.13, nose_y - head_r * 0.04)
            nose.cubicTo(-head_r * 0.15, nose_y + head_r * 0.13, head_r * 0.15,
                         nose_y + head_r * 0.13, head_r * 0.13, nose_y - head_r * 0.04)
            nose.cubicTo(head_r * 0.07, nose_y - head_r * 0.12, -head_r * 0.07,
                         nose_y - head_r * 0.12, -head_r * 0.13, nose_y - head_r * 0.04)
            painter.drawPath(nose)
        else:
            if frog:
                # Ноздри лягушки — две точки на морде.
                for side in (-1, 1):
                    _ellipse(painter, side * head_r * 0.08, nose_y,
                             head_r * 0.045, head_r * 0.04, _dark(line, 0.25))
            else:
                nose = QPainterPath()
                nose.moveTo(-head_r * 0.075, nose_y)
                nose.lineTo(head_r * 0.075, nose_y)
                nose.lineTo(0, nose_y + head_r * 0.075)
                nose.closeSubpath()
                _fill(painter, _dark(accent, 0.2))
                painter.drawPath(nose)

        mouth_y = nose_y + head_r * 0.13
        if frog:
            # У лягушки пасть — нижняя половина лица: сажаем её заметно ниже
            # ноздрей, иначе улыбка торчит прямо под глазами.
            mouth_y = head_cy + head_r * 0.10
        painter.setBrush(Qt.NoBrush)
        if mood in ("eating", "hungry"):
            # Жевание: пасть ритмично раскрывается и смыкается. Без этой фазы
            # питомец выглядит так, будто просто позирует с едой в лапах.
            chew = (math.sin(opts.t * 6.2) + 1.0) / 2.0
            if mood == "hungry":
                chew = 0.45
            if frog:
                # Работает нижняя губа: чем шире раскрыта пасть, тем ниже дуга.
                spread = head_r * (0.08 + 0.38 * chew)
                bite = QPainterPath()
                bite.moveTo(-head_r * 0.95, mouth_y)
                bite.cubicTo(-head_r * 0.5, mouth_y + spread, head_r * 0.5,
                             mouth_y + spread, head_r * 0.95, mouth_y)
                bite.cubicTo(head_r * 0.6, mouth_y - head_r * 0.10, -head_r * 0.6,
                             mouth_y - head_r * 0.10, -head_r * 0.95, mouth_y)
                bite.closeSubpath()
                painter.setPen(QPen(line, 1.8))
                painter.setBrush(QColor("#8a2330"))
                painter.drawPath(bite)
                # Язык поднимается к нёбу, когда пасть почти закрыта.
                tongue = QPainterPath()
                tongue.addEllipse(QPointF(0, mouth_y + spread * 0.55),
                                  head_r * (0.30 + 0.16 * chew),
                                  head_r * (0.08 + 0.05 * chew))
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor("#e84a5e"))
                painter.drawPath(tongue)
                painter.setBrush(Qt.NoBrush)
            else:
                _fill(painter, QColor("#8a3d4e"))
                painter.setPen(QPen(line, 1.7))
                painter.drawEllipse(QPointF(0, mouth_y + head_r * 0.05),
                                    head_r * (0.11 + 0.05 * chew),
                                    head_r * (0.05 + 0.12 * chew))
                painter.setBrush(Qt.NoBrush)
        elif mood == "sick":
            painter.setPen(QPen(line, 2.1, Qt.SolidLine, Qt.RoundCap))
            path = QPainterPath()
            if frog:
                half = head_r * 0.95
                path.moveTo(-half, mouth_y + head_r * 0.06)
                path.quadTo(-half * 0.5, mouth_y - head_r * 0.10, 0,
                            mouth_y + head_r * 0.04)
                path.quadTo(half * 0.5, mouth_y + head_r * 0.16, half,
                            mouth_y + head_r * 0.02)
            else:
                path.moveTo(-head_r * 0.13, mouth_y + head_r * 0.12)
                path.quadTo(-head_r * 0.04, mouth_y - head_r * 0.02, 0, mouth_y + head_r * 0.1)
                path.quadTo(head_r * 0.06, mouth_y + head_r * 0.2, head_r * 0.14, mouth_y + 0.08 * head_r)
            painter.drawPath(path)
        elif mood in ("sad", "bored", "punished"):
            painter.setPen(QPen(line, 2.1, Qt.SolidLine, Qt.RoundCap))
            path = QPainterPath()
            if frog:
                half = head_r * 0.95
                path.moveTo(-half, mouth_y + head_r * 0.16)
                path.quadTo(0, mouth_y - head_r * 0.16, half, mouth_y + head_r * 0.16)
            else:
                path.moveTo(-head_r * 0.15, mouth_y + head_r * 0.14)
                path.quadTo(0, mouth_y - head_r * 0.02, head_r * 0.15, mouth_y + head_r * 0.14)
            painter.drawPath(path)
        elif mood in ("angry", "knocking"):
            painter.setPen(QPen(line, 2.1, Qt.SolidLine, Qt.RoundCap))
            path = QPainterPath()
            if frog and mood == "knocking":
                # Оскал лягушки: пасть на всю ширину лица с крупными клыками.
                half = head_r * 0.95
                path.moveTo(-half, mouth_y + head_r * 0.02)
                path.quadTo(0, mouth_y - head_r * 0.30, half, mouth_y + head_r * 0.02)
                path.quadTo(0, mouth_y + head_r * 0.34, -half, mouth_y + head_r * 0.02)
                path.closeSubpath()
                painter.setBrush(QColor("#7d1f2b"))
                painter.drawPath(path)
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(255, 252, 245))
                for i in range(6):
                    x = -half * 0.80 + i * half * 0.32
                    tip = head_r * (0.22 if i in (0, 5) else 0.16)
                    fang = QPainterPath()
                    fang.moveTo(x - head_r * 0.07, mouth_y + head_r * 0.03)
                    fang.lineTo(x + head_r * 0.07, mouth_y + head_r * 0.03)
                    fang.lineTo(x, mouth_y + head_r * 0.03 + tip)
                    fang.closeSubpath()
                    painter.drawPath(fang)
                painter.setBrush(Qt.NoBrush)
            elif frog:
                half = head_r * 0.95
                path.moveTo(-half, mouth_y + head_r * 0.02)
                path.quadTo(0, mouth_y - head_r * 0.20, half, mouth_y + head_r * 0.02)
                painter.drawPath(path)
                for i in range(5):
                    x = -half * 0.72 + i * half * 0.36
                    teeth = QPainterPath()
                    teeth.moveTo(x, mouth_y + head_r * 0.02)
                    teeth.lineTo(x, mouth_y + head_r * 0.13)
                    painter.drawPath(teeth)
            elif mood == "knocking":
                # Оскал: широкая пасть и крупные клыки, а не три штриха.
                path.moveTo(-head_r * 0.30, mouth_y + head_r * 0.10)
                path.quadTo(0, mouth_y - head_r * 0.22, head_r * 0.30, mouth_y + head_r * 0.10)
                path.quadTo(0, mouth_y + head_r * 0.30, -head_r * 0.30, mouth_y + head_r * 0.10)
                path.closeSubpath()
                painter.setPen(QPen(line, 2.1, Qt.SolidLine, Qt.RoundCap))
                painter.setBrush(QColor("#7d1f2b"))
                painter.drawPath(path)
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(255, 252, 245))
                for i, kx in enumerate((-0.20, -0.07, 0.07, 0.20)):
                    tip = head_r * (0.20 if i in (0, 3) else 0.15)
                    fang = QPainterPath()
                    fang.moveTo(kx * head_r - head_r * 0.055, mouth_y + head_r * 0.03)
                    fang.lineTo(kx * head_r + head_r * 0.055, mouth_y + head_r * 0.03)
                    fang.lineTo(kx * head_r, mouth_y + head_r * 0.03 + tip)
                    fang.closeSubpath()
                    painter.drawPath(fang)
                painter.setBrush(Qt.NoBrush)
            else:
                path.moveTo(-head_r * 0.19, mouth_y + head_r * 0.12)
                path.quadTo(0, mouth_y - head_r * 0.14, head_r * 0.19, mouth_y + head_r * 0.12)
                painter.drawPath(path)
                for i in range(3):
                    x = -head_r * 0.1 + i * head_r * 0.1
                    teeth = QPainterPath()
                    teeth.moveTo(x, mouth_y + head_r * 0.02)
                    teeth.lineTo(x, mouth_y + head_r * 0.09)
                    painter.drawPath(teeth)
        elif mood == "dancing" or (frog and mood not in ("sleeping", "sleepy")):
            if frog:
                # Пасть лягушки на всю ширину лица: углы у самых щёк, нижняя
                # губа — глубокая дуга, верхняя почти прямая.
                smile = QPainterPath()
                half = head_r * 0.95
                top = mouth_y - head_r * 0.04
                smile.moveTo(-half, top)
                smile.cubicTo(-half * 0.55, mouth_y + head_r * 0.60,
                              half * 0.55, mouth_y + head_r * 0.60, half, top)
                smile.cubicTo(half * 0.6, mouth_y - head_r * 0.10,
                              -half * 0.6, mouth_y - head_r * 0.10, -half, top)
                smile.closeSubpath()
                painter.setPen(QPen(line, 1.9))
                painter.setBrush(QColor("#8a2330"))
                painter.drawPath(smile)
                # Язык лежит на дне пасти и повторяет её ширину.
                tongue = QPainterPath()
                tongue.addEllipse(QPointF(0, mouth_y + head_r * 0.30),
                                  head_r * 0.52, head_r * 0.19)
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor("#e84a5e"))
                painter.drawPath(tongue)
                painter.setBrush(Qt.NoBrush)
            else:
                smile = QPainterPath()
                half = head_r * 0.48
                smile.moveTo(-half, mouth_y - head_r * 0.02)
                smile.cubicTo(-half * 0.7, mouth_y + head_r * 0.28, half * 0.7,
                              mouth_y + head_r * 0.28, half, mouth_y - head_r * 0.02)
                smile.lineTo(half * 0.55, mouth_y - head_r * 0.06)
                smile.cubicTo(0, mouth_y - head_r * 0.12, 0, mouth_y - head_r * 0.12,
                              -half * 0.55, mouth_y - head_r * 0.06)
                smile.closeSubpath()
                painter.setPen(QPen(line, 1.8))
                painter.setBrush(QColor("#d4352e"))
                painter.drawPath(smile)
                # Язык
                tongue = QPainterPath()
                tongue.addEllipse(QPointF(0, mouth_y + head_r * 0.14),
                                  head_r * 0.22, head_r * 0.08)
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor("#e84a5e"))
                painter.drawPath(tongue)
                painter.setBrush(Qt.NoBrush)
        else:
            if frog:
                # Во сне пасть сомкнута, но линия рта остаётся широкой —
                # иначе мордочка «сжимается» относительно остальных настроений.
                painter.setPen(QPen(line, 2.1, Qt.SolidLine, Qt.RoundCap))
                path = QPainterPath()
                path.moveTo(-head_r * 0.62, mouth_y + head_r * 0.02)
                path.quadTo(0, mouth_y + head_r * 0.14, head_r * 0.62, mouth_y + head_r * 0.02)
                painter.drawPath(path)
            else:
                painter.setPen(QPen(line, 2.1, Qt.SolidLine, Qt.RoundCap))
                left = QPainterPath()
                left.moveTo(0, mouth_y)
                left.quadTo(-head_r * 0.1, mouth_y + head_r * 0.16, -head_r * 0.19, mouth_y)
                painter.drawPath(left)
                right = QPainterPath()
                right.moveTo(0, mouth_y)
                right.quadTo(head_r * 0.1, mouth_y + head_r * 0.16, head_r * 0.19, mouth_y)
                painter.drawPath(right)

        if species.key == "cat" and detail > 0.3:
            painter.setPen(QPen(QColor(58, 68, 92, 150), 1.5, Qt.SolidLine, Qt.RoundCap))
            for side in (-1, 1):
                for i, dy in enumerate((-2.5, 1.5, 5.5)):
                    path = QPainterPath()
                    path.moveTo(side * head_r * 0.3, mouth_y + dy * unit)
                    path.quadTo(side * head_r * 0.62, mouth_y + (dy - 2.0) * unit,
                                side * head_r * 0.92, mouth_y + (dy - 3.5 + i * 1.5) * unit)
                    painter.drawPath(path)

    def _extras(self, painter: QPainter, unit: float, head_r: float, head_cy: float,
                body_w: float, body_cy: float, body_h: float, accent: QColor,
                opts: RenderOptions, species: Species, wrinkle: float, gray: float,
                ceiling: float) -> None:
        mood = opts.mood
        # Макушка вместе с ceiling задаёт пояс, в котором живут мяч и тучка.
        # Раньше оба считались от центра головы и залезали то на морду, то за
        # верхний край сцены.
        crown = head_cy - head_r * CROWN_K.get(species.key, 0.93)

        if mood in ("happy", "petting", "excited"):
            count = 3 if mood == "excited" else 2
            for i in range(count):
                phase = (opts.t * 1.4 + i * 1.9) % 3.0
                x = head_r * 0.95 + math.sin(phase * 1.7) * 7 * unit + i * 8 * unit
                y = head_cy - head_r * 0.95 - phase * 15 * unit
                size = 5.0 * unit * (1 - phase / 4.2)
                if size > 0.5:
                    self._heart(painter, x, y, size, QColor(255, 118, 148, 205))
        if mood == "dirty":
            _fill(painter, QColor(122, 100, 70, 105))
            painter.drawEllipse(QPointF(-body_w * 0.38, body_cy - 2 * unit), 6.4 * unit,
                                4.6 * unit)
            painter.drawEllipse(QPointF(body_w * 0.26, body_cy + 12 * unit), 4.6 * unit,
                                3.6 * unit)
            painter.drawEllipse(QPointF(head_r * 0.46, head_cy + head_r * 0.44), 4.2 * unit,
                                3.2 * unit)
            painter.drawEllipse(QPointF(-head_r * 0.52, head_cy + head_r * 0.1), 3.0 * unit,
                                2.4 * unit)
        if mood in ("angry", "knocking"):
            painter.setPen(QPen(QColor("#ff5d6c"), 3.0, Qt.SolidLine, Qt.RoundCap))
            for side in (-1, 1):
                x = side * head_r * 1.02
                y = head_cy - head_r * 0.62
                painter.drawLine(QPointF(x - 4 * unit, y - 4 * unit),
                                 QPointF(x + 4 * unit, y + 4 * unit))
                painter.drawLine(QPointF(x + 4 * unit, y - 4 * unit),
                                 QPointF(x - 4 * unit, y + 4 * unit))
        if mood == "knocking":
            self._fist(painter, unit, body_w, body_cy, opts)

        # --- новые анимации -------------------------------------------------
        if mood == "dancing":
            self._dance_notes(painter, unit, head_r, head_cy, opts)
        if mood == "ball":
            self._ball_scene(painter, unit, body_w, head_r, crown, ceiling, opts,
                             body_cy, body_h)
        if mood == "punished":
            self._corner(painter, unit, body_w, body_cy, body_h, opts)
        if mood == "working":
            self._desk(painter, unit, body_w, body_cy, body_h, opts)
        if mood == "walking":
            self._walk_fx(painter, unit, body_w, opts)
        if mood == "jumping":
            self._jump_fx(painter, unit, body_w, opts)
        if mood == "sick":
            self._sick_fx(painter, unit, head_r, head_cy, opts)
        if mood == "flowers":
            self._holding_bouquet(painter, unit, body_w, body_cy, body_h, opts, picked=False)
        elif mood == "give_flowers":
            self._holding_bouquet(painter, unit, body_w, body_cy, body_h, opts, picked=True)
        elif mood == "balloon":
            self._balloon(painter, unit, body_w, body_cy, body_h, opts, crown)
        elif mood == "flirt":
            self._flirt_hat(painter, unit, head_r, head_cy, opts)
            self._flower_salute(painter, unit, head_r, head_cy, body_w, opts)
        elif mood == "washing":
            self._washing_bubbles(painter, unit, body_w, body_cy, body_h, head_r, head_cy, opts)
        elif mood == "rain":
            self._rain_scene(painter, unit, head_r, head_cy, body_w, body_cy, body_h,
                             opts, ceiling, crown, species.body == "frog")
        elif mood == "idea":
            self._idea_bulb(painter, unit, head_r, head_cy, opts, crown)
        elif mood == "sleeping":
            self._sleeping_stars(painter, unit, head_r, head_cy, opts)

        if mood == "eating":
            self._eating_food(painter, unit, body_w, body_cy, body_h, opts)
        if species.key == "dragon" and mood in ACTIVE_MOODS:
            _fill(painter, QColor(255, 205, 130, 110))
            for i in range(3):
                painter.drawEllipse(QPointF(head_r * (0.7 + i * 0.2),
                                            head_cy - head_r * (0.85 + i * 0.18)),
                                    2.8 * unit, 2.8 * unit)
        _ = wrinkle, gray

    def _dance_notes(self, painter: QPainter, unit: float, head_r: float, head_cy: float,
                     opts: RenderOptions) -> None:
        """Нотки вокруг танцующего питомца."""
        painter.save()
        font = painter.font()
        font.setPixelSize(max(9, int(16 * unit)))
        font.setBold(True)
        painter.setFont(font)
        for i in range(3):
            phase = (opts.t * 0.9 + i / 3.0) % 1.0
            x = head_r * (0.9 + i * 0.3) * (1 if i % 2 else -1)
            y = head_cy - head_r * 0.5 - phase * 34 * unit
            painter.setPen(QColor(255, 210, 120, int(230 * (1 - phase))))
            painter.drawText(QPointF(x, y), "♪" if i % 2 else "♫")
        painter.restore()

    def _ball_scene(self, painter: QPainter, unit: float, body_w: float, head_r: float,
                    crown: float, ceiling: float, opts: RenderOptions,
                    body_cy: float, body_h: float) -> None:
        """Мяч, скачущий над головой питомца.

        Раньше мяч прыгал сбоку на уровне живота. Теперь он держится в поясе
        между макушкой и верхним краем кадра, а его радиус и высота прыжка
        считаются из размера пояса: мяч не садится «шапкой» на голову и не
        исчезает за кадром у видов с крупной головой.
        """
        # Мяч скачет внизу: нижняя точка - касание пола (local y = -r,
        # начало координат уже опущено на floor), верхняя - уровень груди.
        # Радиус считается от высоты тела, а не от потолка, поэтому игра не
        # зависит от сжатия кадра карточкой или пузырём.
        _ = ceiling, crown
        phase = math.sin(opts.t * 3.0)
        top = body_cy + body_h * 0.05
        r = min(10 * unit, max(7 * unit, abs(top) * 0.30))
        y = -r - abs(phase) * max(0.0, -top - r)
        x = phase * body_w * 0.55
        painter.setPen(QPen(QColor("#2a2f3d"), 1.9))
        painter.setBrush(QColor("#ff6b6b"))
        painter.drawEllipse(QPointF(x, y), r, r)
        painter.setPen(QPen(QColor("#ffffff"), 2.0))
        arc = QRectF(x - r, y - r, 2 * r, 2 * r)
        painter.drawArc(arc, 20 * 16, 140 * 16)
        painter.drawArc(arc, 200 * 16, 140 * 16)

    def _corner(self, painter: QPainter, unit: float, body_w: float, body_cy: float,
                body_h: float, opts: RenderOptions) -> None:
        """Стенка в углу, к которой питомец отвернулся."""
        painter.save()
        painter.setPen(QPen(QColor(90, 100, 122, 190), 3.0, Qt.SolidLine, Qt.RoundCap))
        x = -body_w * 1.25
        top = body_cy - body_h * 1.5
        bottom = 0.0
        painter.drawLine(QPointF(x, top), QPointF(x, bottom))
        painter.setPen(QPen(QColor(90, 100, 122, 120), 2.4, Qt.SolidLine, Qt.RoundCap))
        for i in range(3):
            yy = top + (bottom - top) * (0.2 + i * 0.3)
            painter.drawLine(QPointF(x - 10 * unit, yy), QPointF(x, yy - 6 * unit))
        # Туча над головой — питомец раскаивается.
        cloud_y = top - 6 * unit + math.sin(opts.t * 1.6) * 1.5 * unit
        _fill(painter, QColor(150, 160, 180, 120))
        for dx, dy, r in ((-10, 0, 7), (0, -4, 9), (11, 0, 7)):
            painter.drawEllipse(QPointF(dx + x * 0.5, cloud_y + dy * unit), r * unit,
                                r * 0.7 * unit)
        painter.restore()

    def _desk(self, painter: QPainter, unit: float, body_w: float, body_cy: float,
              body_h: float, opts: RenderOptions) -> None:
        """Рабочий стол: ноутбук и парочка бумаг."""
        top = body_cy + body_h * 0.72
        painter.save()
        painter.setPen(QPen(QColor("#3c4864"), 1.6))
        painter.setBrush(QColor("#c7d1e6"))
        desk = QRectF(-body_w * 1.15, top, body_w * 2.3, 6 * unit)
        painter.drawRect(desk)
        # ноутбук
        painter.setBrush(QColor("#2b3240"))
        lx = body_w * 0.45
        painter.drawRoundedRect(QRectF(lx - 13 * unit, top - 17 * unit, 26 * unit, 15 * unit),
                                2, 2)
        painter.setBrush(QColor("#4f8cff"))
        painter.drawRoundedRect(QRectF(lx - 11 * unit, top - 15 * unit, 22 * unit, 11 * unit),
                                1.5, 1.5)
        # мигающий «экран»
        if math.sin(opts.t * 6.0) > 0:
            painter.setPen(QPen(QColor("#ffffff"), 1.4))
            painter.drawLine(QPointF(lx - 8 * unit, top - 10 * unit),
                             QPointF(lx + 4 * unit, top - 10 * unit))
        painter.restore()

    def _walk_fx(self, painter: QPainter, unit: float, body_w: float,
                 opts: RenderOptions) -> None:
        """Пылевые следы при прогулке."""
        painter.save()
        for i in range(3):
            phase = (opts.t * 1.2 + i / 3.0) % 1.0
            x = -body_w * (0.6 + phase * 0.9)
            _fill(painter, QColor(180, 190, 205, int(120 * (1 - phase))))
            painter.drawEllipse(QPointF(x, -2 * unit), 4.0 * unit * (1 - phase * 0.5),
                                2.2 * unit * (1 - phase * 0.5))
        painter.restore()

    def _jump_fx(self, painter: QPainter, unit: float, body_w: float,
                 opts: RenderOptions) -> None:
        """Земляная «пружина» и линии скорости при прыжке."""
        painter.save()
        painter.setPen(QPen(QColor(255, 255, 255, 150), 2.0, Qt.SolidLine, Qt.RoundCap))
        for side in (-1, 1):
            painter.drawLine(QPointF(side * body_w * 0.7, -6 * unit),
                             QPointF(side * body_w * 0.95, 6 * unit))
        _fill(painter, QColor(120, 130, 150, 90))
        squash = max(0.0, 1.0 - abs(math.sin(opts.t * 3.6)))
        painter.drawEllipse(QPointF(0, -1 * unit), body_w * (0.7 + squash * 0.5),
                            4 * unit * (0.4 + squash))
        painter.restore()

    def _sick_fx(self, painter: QPainter, unit: float, head_r: float, head_cy: float,
                 opts: RenderOptions) -> None:
        """Зелёная аура и испарина при болезни."""
        painter.save()
        _fill(painter, QColor(120, 200, 130, 42))
        painter.drawEllipse(QPointF(0, head_cy + head_r * 0.6), head_r * 1.35, head_r * 1.5)
        # капля пота
        drop_y = head_cy - head_r * 0.5 + (opts.t * 12.0 % 14 * unit)
        painter.setPen(QPen(QColor("#5aa9ff"), 1.4))
        painter.setBrush(QColor(150, 205, 255, 220))
        drop = QPainterPath()
        drop.moveTo(head_r * 0.92, drop_y)
        drop.cubicTo(head_r * 1.05, drop_y + head_r * 0.16, head_r * 0.92,
                     drop_y + head_r * 0.26, head_r * 0.86, drop_y + head_r * 0.16)
        drop.closeSubpath()
        painter.drawPath(drop)
        painter.restore()

    def _fist(self, painter: QPainter, unit: float, body_w: float, body_cy: float,
              opts: RenderOptions) -> None:
        phase = math.sin(opts.t * 24.0)
        fist_x = body_w * 1.18 + phase * 5 * unit
        fist_y = body_cy - body_w * 0.18
        painter.setPen(QPen(QColor("#2a2f3d"), 1.9))
        painter.setBrush(QColor("#f4c9a6"))
        painter.drawEllipse(QPointF(fist_x, fist_y), 10 * unit, 9 * unit)
        _fill(painter, QColor("#f9dcc4"))
        for i in range(3):
            painter.drawEllipse(QPointF(fist_x + (i - 1) * 4.6 * unit, fist_y - 4.4 * unit),
                                2.5 * unit, 2.5 * unit)
        painter.setPen(QPen(QColor(255, 255, 255, 150), 2.0))
        painter.setBrush(Qt.NoBrush)
        for i in range(3):
            radius = 15 * unit + i * 6.5 * unit + (phase + 1) * 2.6 * unit
            painter.drawArc(QRectF(fist_x - radius, fist_y - radius, radius * 2, radius * 2),
                            -62 * 16, 124 * 16)

    def _flower(self, painter: QPainter, x: float, y: float, r: float, color: QColor,
                petals: int = 5, rot: float = 0.0) -> None:
        """Простой цветок: лепестки-кружки вокруг жёлтой середины."""
        painter.save()
        painter.translate(x, y)
        painter.rotate(math.degrees(rot))
        _fill(painter, color)
        for i in range(petals):
            a = i / petals * math.tau
            painter.drawEllipse(QPointF(math.cos(a) * r * 0.72, math.sin(a) * r * 0.72),
                                r * 0.58, r * 0.58)
        _fill(painter, QColor("#ffe066"))
        painter.drawEllipse(QPointF(0, 0), r * 0.42, r * 0.42)
        painter.restore()

    def _stem_flower(self, painter: QPainter, x: float, y: float, r: float, color: QColor,
                     lean: float = 0.0) -> None:
        """Цветок с коротким стебельком вниз — за него удобно «держать»."""
        painter.save()
        painter.setPen(QPen(QColor("#4a8c5c"), 2.0 * max(0.8, r / 6.0), Qt.SolidLine,
                            Qt.RoundCap))
        stem = QPainterPath()
        stem.moveTo(x, y + r * 1.5)
        stem.quadTo(x + lean * r, y + r * 3.0, x, y + r * 4.6)
        painter.drawPath(stem)
        _fill(painter, QColor("#5cb874"))
        painter.drawEllipse(QPointF(x + lean * r * 0.9, y + r * 3.1), r * 0.5, r * 0.26)
        painter.restore()
        self._flower(painter, x, y, r, color, rot=lean * 0.6)

    _FLOWER_COLORS = ("#ff7eb3", "#ffb347", "#7ec8e3", "#c97dff", "#ff6b6b", "#ffd166")

    def _holding_bouquet(self, painter: QPainter, unit: float, body_w: float, body_cy: float,
                         body_h: float, opts: RenderOptions, picked: bool) -> None:
        """Собиратель: цветы растут у ног, а в лапе — 3 цветка, перехваченных за стебли.

        Даритель (picked=True) держит пышный букет обеими лапами.
        """
        painter.save()
        palette = [QColor(c) for c in self._FLOWER_COLORS]
        hand_x = -body_w * 0.52
        hand_y = body_cy + body_h * 0.16 - 14 * unit

        if not picked:
            # Цветочная поляна у ног: стебли торчат из-за лап.
            sway = math.sin(opts.t * 1.8)
            for i, side in enumerate((-1, 1)):
                for k in range(3):
                    gx = side * body_w * (0.55 + k * 0.34)
                    lean = sway * 0.16 * (1 if k % 2 else -1)
                    self._stem_flower(painter, gx, -20 * unit - k * 4 * unit,
                                      5.2 * unit, palette[(i * 3 + k) % len(palette)],
                                      lean=lean)
            # Три цветка в одной руке — стебли перехвачены лапой.
            for k, dx in enumerate((-1.0, 0.0, 1.0)):
                lean = dx * 0.35 + math.sin(opts.t * 2.2) * 0.06
                self._stem_flower(painter, hand_x + dx * 7 * unit,
                                  hand_y - 30 * unit - abs(dx) * -3 * unit,
                                  6.6 * unit, palette[k + 1], lean=lean)
            # манжета-обёртка вокруг стеблей в лапе
            painter.setPen(QPen(QColor("#f2e6cf"), 1.0))
            painter.setBrush(QColor(246, 236, 214, 230))
            wrap = QPainterPath()
            wrap.moveTo(hand_x - 7 * unit, hand_y - 14 * unit)
            wrap.lineTo(hand_x + 7 * unit, hand_y - 14 * unit)
            wrap.lineTo(hand_x + 5 * unit, hand_y - 3 * unit)
            wrap.lineTo(hand_x - 5 * unit, hand_y - 3 * unit)
            wrap.closeSubpath()
            painter.drawPath(wrap)
            painter.restore()
            return

        # Пышный букет в обеих лапах (милость: «дарит цветы»).
        base_x, base_y = 0.0, body_cy + body_h * 0.16 - 16 * unit
        painter.setPen(QPen(QColor("#4a8c5c"), 2.2 * unit, Qt.SolidLine, Qt.RoundCap))
        for k in range(5):
            dx = (k - 2) * 8 * unit
            stem = QPainterPath()
            stem.moveTo(base_x + dx * 0.25, base_y)
            stem.quadTo(dx * 0.7, base_y - 14 * unit, dx, base_y - 26 * unit)
            painter.drawPath(stem)
        painter.setPen(QPen(QColor("#f0e2c6"), 1.2))
        painter.setBrush(QColor(244, 232, 206, 235))
        wrap = QPainterPath()
        wrap.moveTo(base_x - 9 * unit, base_y + 2 * unit)
        wrap.lineTo(base_x + 9 * unit, base_y + 2 * unit)
        wrap.lineTo(base_x + 6 * unit, base_y - 12 * unit)
        wrap.lineTo(base_x - 6 * unit, base_y - 12 * unit)
        wrap.closeSubpath()
        painter.drawPath(wrap)
        for k in range(5):
            dx = (k - 2) * 8 * unit
            dy = -26 * unit - (8 - abs(k - 2) * 4) * unit
            self._flower(painter, base_x + dx, base_y + dy, 7.2 * unit,
                         palette[k % len(palette)], rot=math.sin(opts.t * 1.6 + k) * 0.1)
        painter.restore()

    def _flower_salute(self, painter: QPainter, unit: float, head_r: float, head_cy: float,
                       body_w: float, opts: RenderOptions) -> None:
        """Салют из цветов: бутоны разлетаются вверх по дугам и кружатся."""
        painter.save()
        palette = [QColor(c) for c in self._FLOWER_COLORS]
        cycle = 2.6
        for i in range(8):
            phase = ((opts.t + i * cycle / 8.0) % cycle) / cycle
            angle = math.radians(-160 + i * 26)
            speed = 46.0 + (i % 3) * 12.0
            x = math.cos(angle) * speed * unit * phase
            y = (math.sin(angle) * speed * 0.9 * phase + 34 * phase * phase) * unit
            y -= head_r * 0.4
            spin = opts.t * 3.4 + i
            r = (6.4 - 2.2 * phase) * unit
            alpha = 1.0 - max(0.0, (phase - 0.6) / 0.4)
            painter.setOpacity(alpha)
            self._flower(painter, x, y, r, palette[i % len(palette)], rot=spin)
        painter.restore()

    def _flirt_hat(self, painter: QPainter, unit: float, head_r: float, head_cy: float,
                   opts: RenderOptions) -> None:
        """Шляпа на голове + кокетливый взгляд; цветы «взрываются» вокруг в _extras."""
        painter.save()
        hat_y = head_cy - head_r * 0.55
        painter.setPen(QPen(QColor("#2b3240"), 1.6))
        painter.setBrush(QColor("#4a5572"))
        painter.drawRoundedRect(QRectF(-head_r * 0.55, hat_y - 18 * unit,
                                       head_r * 1.1, 16 * unit), 3, 3)
        painter.setBrush(QColor("#3c4864"))
        painter.drawRoundedRect(QRectF(-head_r * 1.05, hat_y - 3 * unit,
                                       head_r * 2.1, 6 * unit), 3, 3)
        painter.setBrush(QColor("#ff7eb3"))
        painter.drawRect(QRectF(-head_r * 0.55, hat_y - 4 * unit, head_r * 1.1, 3 * unit))
        # Цветок на ленте шляпы — вместо цветка во рту.
        self._flower(painter, -head_r * 0.42, hat_y - 5 * unit, 4.6 * unit,
                     QColor("#ff6b9d"), rot=opts.t * 0.4)
        # Кокетливые сердечки.
        for i in range(2):
            phase = (opts.t * 1.1 + i * 1.3) % 3.0
            hx = head_r * 0.9 + math.sin(phase * 2) * 6 * unit
            hy = head_cy - head_r * 0.3 - phase * 12 * unit
            size = 4.5 * unit * (1 - phase / 4.0)
            if size > 0.5:
                self._heart(painter, hx, hy, size,
                            QColor(255, 118, 148, int(220 * (1 - phase / 4.0))))
        painter.restore()

    def _eating_food(self, painter: QPainter, unit: float, body_w: float, body_cy: float,
                     body_h: float, opts: RenderOptions) -> None:
        """В одной лапе мороженое, в другой — яблоко; еда чуть покачивается."""
        painter.save()
        lift = math.sin(opts.t * 2.6) * 2.0 * unit
        hand_y = body_cy + body_h * 0.16 - 10 * unit

        # Мороженое в левой лапе: стакан-рожок и два шарика.
        ix = -body_w * 0.62
        iy = hand_y - 16 * unit + lift
        painter.setPen(QPen(QColor("#9c6b3f"), 1.4))
        painter.setBrush(QColor("#d9a05b"))
        cone = QPainterPath()
        cone.moveTo(ix - 7 * unit, iy)
        cone.lineTo(ix + 7 * unit, iy)
        cone.lineTo(ix, iy + 17 * unit)
        cone.closeSubpath()
        painter.drawPath(cone)
        painter.setPen(QPen(QColor("#c98ba0"), 1.2))
        painter.setBrush(QColor("#ffc9d6"))
        painter.drawEllipse(QPointF(ix - 3.4 * unit, iy - 5 * unit), 6.4 * unit, 6.0 * unit)
        painter.setBrush(QColor("#fff3f6"))
        painter.drawEllipse(QPointF(ix + 3.4 * unit, iy - 6 * unit), 6.0 * unit, 5.6 * unit)
        _fill(painter, QColor("#e34a5f"))
        painter.drawEllipse(QPointF(ix, iy - 12 * unit), 2.6 * unit, 2.6 * unit)

        # Яблоко в правой лапе.
        ax = body_w * 0.62
        ay = hand_y - 12 * unit - lift
        painter.setPen(QPen(QColor("#a3283a"), 1.4))
        painter.setBrush(QColor("#e8483f"))
        painter.drawEllipse(QPointF(ax, ay), 8.6 * unit, 8.2 * unit)
        _ellipse(painter, ax - 3.0 * unit, ay - 3.2 * unit, 2.4 * unit, 1.8 * unit,
                 QColor(255, 255, 255, 120))
        painter.setPen(QPen(QColor("#6b4423"), 2.0, Qt.SolidLine, Qt.RoundCap))
        painter.drawLine(QPointF(ax, ay - 7.6 * unit), QPointF(ax + 1.4 * unit,
                                                               ay - 12.6 * unit))
        _fill(painter, QColor("#5cb874"))
        painter.drawEllipse(QPointF(ax + 4.4 * unit, ay - 11.4 * unit), 3.4 * unit,
                            1.9 * unit)
        painter.restore()

    def _sleeping_stars(self, painter: QPainter, unit: float, head_r: float, head_cy: float,
                        opts: RenderOptions) -> None:
        """Мерцающие звёздочки вокруг головы спящего питомца."""
        painter.save()
        for i in range(5):
            angle = math.radians(-40 + i * 40)
            radius = head_r * 1.28
            x = math.cos(angle) * radius
            y = head_cy + math.sin(angle) * radius * 0.7 - head_r * 0.35
            twinkle = (math.sin(opts.t * 2.4 + i * 1.7) + 1) / 2
            size = (2.6 + 3.2 * twinkle) * unit
            color = QColor(255, 226, 130, int(90 + 150 * twinkle))
            self._star(painter, x, y, size, color, rot=opts.t * 0.5 + i)
        painter.restore()

    @staticmethod
    def _star(painter: QPainter, x: float, y: float, size: float, color: QColor,
              rot: float = 0.0) -> None:
        """Четырёхлучевая искра."""
        path = QPainterPath()
        pts = []
        for k in range(8):
            a = k * math.tau / 8 + rot
            r = size if k % 2 == 0 else size * 0.36
            pts.append(QPointF(x + math.cos(a) * r, y + math.sin(a) * r))
        path.moveTo(pts[0])
        for p in pts[1:]:
            path.lineTo(p)
        path.closeSubpath()
        _fill(painter, color)
        painter.drawPath(path)

    def _washing_bubbles(self, painter: QPainter, unit: float, body_w: float, body_cy: float,
                         body_h: float, head_r: float, head_cy: float,
                         opts: RenderOptions) -> None:
        """Пена на голове и мыльные пузыри, разлетающиеся в разные стороны."""
        painter.save()
        # Пена «шапкой» на голове.
        _fill(painter, QColor(255, 255, 255, 225))
        for dx, dy, r in ((-0.52, -0.52, 0.26), (-0.18, -0.78, 0.30), (0.22, -0.72, 0.27),
                          (0.55, -0.42, 0.23), (0.0, -0.92, 0.22)):
            painter.drawEllipse(QPointF(head_r * dx, head_cy + head_r * dy),
                                head_r * r, head_r * r * 0.9)
        # Пузыри разлетаются по своим направлениям.
        dirs = ((-1.0, -0.35), (-0.62, -0.95), (0.0, -1.1), (0.62, -0.9), (1.0, -0.3),
                (-0.95, 0.25), (0.95, 0.3), (-0.35, 0.8))
        for i, (dx, dy) in enumerate(dirs):
            phase = ((opts.t * 0.55 + i / len(dirs)) % 1.0)
            dist = (18 + phase * 58) * unit
            x = dx * dist * 1.15 + math.sin(opts.t * 1.6 + i) * 4 * unit
            y = body_cy - body_h * 0.1 + dy * dist
            r = (3.0 + 4.6 * (i % 3) / 2.0) * unit * (1 - phase * 0.35)
            alpha = int(200 * (1 - phase))
            painter.setPen(QPen(QColor(190, 226, 255, alpha), 1.2))
            painter.setBrush(QColor(226, 244, 255, int(alpha * 0.42)))
            painter.drawEllipse(QPointF(x, y), r, r)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(255, 255, 255, alpha))
            painter.drawEllipse(QPointF(x - r * 0.32, y - r * 0.36), r * 0.26, r * 0.22)
        painter.restore()

    @staticmethod
    def _rain_geom(unit: float, head_r: float, head_cy: float, body_w: float,
                   ceiling: float, crown: float,
                   species_is_frog: bool) -> tuple[float, float, float, float, float]:
        """Геометрия дождя: (half_w купола, ux, uy, u_top, cloud_y)."""
        dome_h = min(head_r * 0.20, 11 * unit)
        half_w = max(body_w * 0.80, head_r * 1.10)
        ux = body_w * 0.18
        eye_top = head_cy - head_r * (0.77 if species_is_frog else 0.265)
        uy = min(eye_top - 2 * unit, crown - 2 * unit)
        u_top = uy - dome_h
        room = max(12 * unit, u_top - ceiling)
        s_vert = min(0.80, max(0.30, (room - 3 * unit) / (24.0 * unit)))
        cloud_y = u_top - 3.5 * unit - 7.0 * unit * s_vert
        return half_w, ux, uy, u_top, cloud_y

    def _rain_drops(self, painter: QPainter, unit: float, head_r: float, head_cy: float,
                    body_w: float, opts: RenderOptions, ceiling: float, crown: float,
                    species_is_frog: bool) -> None:
        """Капли — фон: рисуются до питомца, поэтому не бьют по морде."""
        half_w, ux, uy, _u_top, cloud_y = self._rain_geom(
            unit, head_r, head_cy, body_w, ceiling, crown, species_is_frog)
        painter.save()
        painter.setPen(QPen(QColor(120, 180, 240, 200), 2.0 * max(0.8, unit),
                            Qt.SolidLine, Qt.RoundCap))
        bottom = -4 * unit
        for i in range(40):
            phase = ((opts.t * 2.4 + i / 40.0) % 1.0)
            x = (-1.45 + i / 13.5) * body_w * 1.35
            # Под куполом капля стекает с его края, а не проходит сквозь зонт.
            top = uy if abs(x - ux) < half_w else cloud_y + 8 * unit
            y = top + (bottom - top) * phase
            # По морде дождь не хлещет: капля перед лицом читается как царапина.
            if ((x / (head_r * 1.04)) ** 2
                    + ((y - head_cy) / (head_r * 0.94)) ** 2) < 1.0:
                continue
            painter.drawLine(QPointF(x, y), QPointF(x - 1.6 * unit, y + 8 * unit))
        painter.restore()

    def _rain_scene(self, painter: QPainter, unit: float, head_r: float, head_cy: float,
                    body_w: float, body_cy: float, body_h: float, opts: RenderOptions,
                    ceiling: float, crown: float, species_is_frog: bool) -> None:
        """Тучка сверху, капли падают, над головой — плоский зонтик.

        Купол широкий и низкий, его основание поднято строго над линией глаз
        (у лягушки макушка и верх глаз совпадают, поэтому ориентировались на
        глаза). Зонт смещён вправо, к лапе, которая его держит, поэтому стержень
        короткий и не идёт через морду, а над головой остаётся пояс под тучку.
        Тучка вписывается в этот пояс целиком: при нехватке места она
        уменьшается, а не обрезается краем и не ложится на купол.
        """
        painter.save()
        dome_h = min(head_r * 0.20, 11 * unit)
        # Купол обязан перекрывать голову целиком (уши/грива), иначе он
        # читается как ободок или рамка, а не как зонт.
        half_w = max(body_w * 0.80, head_r * 1.10)
        ux = body_w * 0.18
        eye_top = head_cy - head_r * (0.77 if species_is_frog else 0.265)
        # Кромка купола ставится ВЫШЕ макушки (crown): иначе полоса режет
        # уши и гриву.
        uy = min(eye_top - 2 * unit, crown - 2 * unit)
        u_top = uy - dome_h

        # Тучка: масштаб из пояса между краем доступной области и куполом.
        room = max(12 * unit, u_top - ceiling)
        # Высота облака над куполом = 2u + 26.5u*s_vert, поэтому вертикальный
        # масштаб считается из реального зазора: иначе у видов с макушкой у
        # потолка (fox/adult, lion/adult) тучка врезается в край кадра.
        # Горизонтальный масштаб держим не меньше 0.72, иначе облако схлопывается
        # в нечитаемое пятнышко - при нехватке места оно сплющивается, но не тает.
        s_vert = min(0.80, max(0.30, (room - 3 * unit) / (24.0 * unit)))
        s_horiz = max(0.72, s_vert)
        cloud_y = u_top - 3.5 * unit - 7.0 * unit * s_vert
        painter.setPen(QPen(QColor("#7d8aa5"), 1.6))
        painter.setBrush(QColor("#c3cde2"))
        for dx, dy, r in ((-18, 2, 11), (0, -5, 14), (18, 2, 11)):
            painter.drawEllipse(QPointF(ux + dx * s_horiz * unit,
                                        cloud_y + dy * s_vert * unit),
                                r * s_horiz * unit, r * 0.78 * s_vert * unit)

        # Плоский купол: почти прямое основание с лёгкими зубцами.
        painter.setPen(QPen(QColor("#b3364c"), 1.8))
        dome = QPainterPath()
        dome.moveTo(ux - half_w, uy)
        dome.cubicTo(ux - half_w * 0.62, u_top, ux + half_w * 0.62, u_top,
                     ux + half_w, uy)
        for k in range(4):
            x1 = ux - half_w + (k + 1) * half_w * 0.5
            x0 = x1 - half_w * 0.5
            dome.quadTo((x0 + x1) / 2, uy - 4 * unit, x1, uy)
        dome.closeSubpath()
        painter.setBrush(QColor("#e8485e"))
        painter.drawPath(dome)

        # Стержень у правого края купола: короткий, до поднятой лапы.
        # Точка хвата = фактическая позиция правой лапы в _arms при
        # raise_r = -40u, иначе ручка уходит диагональю через пол-лица.
        if species_is_frog:
            hand_x, hand_y = body_w * 1.24, body_cy - body_h * 0.5 - 40 * unit
        else:
            hand_x, hand_y = body_w * 0.90, body_cy + body_h * 0.16 - 40 * unit
        # Стержень не должен заходить за контур головы: у малыша (baby)
        # half_w*0.86 меньше head_r, и ручка лезла бы на щёку.
        shaft_x = max(ux + half_w * 0.86, head_r + 2.5 * unit)
        shaft_top = uy - dome_h * 0.3
        shaft_bottom = max(shaft_top + 8 * unit, hand_y - 8 * unit)
        painter.setPen(QPen(QColor("#b3364c"), 2.2, Qt.SolidLine, Qt.RoundCap))
        painter.drawLine(QPointF(shaft_x, shaft_top), QPointF(shaft_x, shaft_bottom))
        painter.setPen(QPen(QColor("#8a5a2b"), 2.6, Qt.SolidLine, Qt.RoundCap))
        painter.drawLine(QPointF(shaft_x, shaft_bottom), QPointF(hand_x, hand_y))
        self._rain_drops(painter, unit, head_r, head_cy, body_w, opts, ceiling,
                         crown, species_is_frog)
        painter.restore()

    def _idea_bulb(self, painter: QPainter, unit: float, head_r: float, head_cy: float,
                   opts: RenderOptions, crown: float) -> None:
        """Большая мигающая лампочка над головой."""
        painter.save()
        blink = (math.sin(opts.t * 4.4) + 1) / 2
        bob = math.sin(opts.t * 2.0) * 3.0 * unit
        r = 13 * unit
        # Лампа ставится от верхушки силуэта: head_cy - 1.55*head_r у взрослого
        # оказывается выше потолка кадра, и лампочка целиком исчезала за краем.
        bx = head_r * 0.62
        by = crown - 1.5 * unit - r * 0.9 + bob
        # Свечение держим компактным: оно определяет, насколько питомец
        # уменьшится, чтобы предмет целиком влез в кадр.
        glow = QRadialGradient(QPointF(bx, by), r * 2.2)
        glow.setColorAt(0.0, QColor(255, 226, 120, int(120 + 90 * blink)))
        glow.setColorAt(1.0, QColor(255, 226, 120, 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(QPointF(bx, by), r * 2.0, r * 2.0)
        # Лучи.
        painter.setPen(QPen(QColor(255, 200, 60, int(120 + 130 * blink)),
                            2.2 * max(0.8, unit), Qt.SolidLine, Qt.RoundCap))
        for k in range(6):
            a = math.radians(-60 + k * 24)
            r0, r1 = r * 1.25, r * (1.62 + 0.20 * blink)
            painter.drawLine(QPointF(bx + math.cos(a) * r0, by + math.sin(a) * r0),
                             QPointF(bx + math.cos(a) * r1, by + math.sin(a) * r1))
        # Груша.
        painter.setPen(QPen(QColor("#c98f1f"), 1.8))
        painter.setBrush(QColor(255, 232, 140, int(190 + 60 * blink)))
        bulb = QPainterPath()
        bulb.addEllipse(QPointF(bx, by), r, r)
        neck = QPainterPath()
        neck.addRect(QRectF(bx - r * 0.36, by + r * 0.7, r * 0.72, r * 0.5))
        painter.drawPath(bulb.united(neck))
        # Цоколь.
        painter.setPen(QPen(QColor("#6d7484"), 1.4))
        painter.setBrush(QColor("#aab2c2"))
        painter.drawRoundedRect(QRectF(bx - r * 0.4, by + r * 1.12, r * 0.8, r * 0.55),
                                2, 2)
        # Нить.
        painter.setPen(QPen(QColor("#c98f1f"), 1.5, Qt.SolidLine, Qt.RoundCap))
        filament = QPainterPath()
        filament.moveTo(bx - r * 0.3, by + r * 0.35)
        filament.quadTo(bx - r * 0.12, by - r * 0.25, bx, by + r * 0.1)
        filament.quadTo(bx + r * 0.12, by + r * 0.45, bx + r * 0.3, by - r * 0.1)
        painter.drawPath(filament)
        painter.restore()

    def _balloon(self, painter: QPainter, unit: float, body_w: float, body_cy: float,
                 body_h: float, opts: RenderOptions, crown: float) -> None:
        """Воздушный шарик с ниткой, привязанной к лапе."""
        painter.save()
        # нитка
        string_x = body_w * 0.7
        string_y = body_cy + body_h * 0.1
        top_x = string_x
        # Нить кончается у макушки: у взрослого корпус с головой доходит до
        # потолка, и шарик на body_cy - 1.4*body_h выходил за край кадра.
        top_y = crown - 2 * unit
        path = QPainterPath()
        path.moveTo(body_w * 0.85, string_y)
        for i in range(1, 6):
            t = i / 6.0
            mx = (body_w * 0.85 + top_x) * t + math.sin(opts.t * 2 + i) * 5 * unit * (1 - t)
            my = string_y + (top_y - string_y) * t
            path.quadTo(mx, my - 4 * unit, top_x, top_y)
        painter.setPen(QPen(QColor("#888888"), 1.4 * unit, Qt.SolidLine, Qt.RoundCap))
        painter.strokePath(path, painter.pen())
        # шарик
        bx, by, br = top_x, top_y - 10 * unit, 24 * unit
        grad = QRadialGradient(QPointF(bx - br * 0.3, by - br * 0.3), br * 1.2)
        grad.setColorAt(0, QColor("#ff9a76"))
        grad.setColorAt(1, QColor("#ff5e78"))
        painter.setPen(QPen(QColor("#d94050"), 1.6))
        painter.setBrush(grad)
        painter.drawEllipse(QPointF(bx, by), br, br)
        # блик
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(255, 255, 255, 140))
        painter.drawEllipse(QPointF(bx - br * 0.25, by - br * 0.35), br * 0.22, br * 0.35)
        # узелок
        painter.setPen(QPen(QColor("#d94050"), 1.8))
        painter.setBrush(QColor("#e84a5e"))
        painter.drawEllipse(QPointF(bx, by + br + 3 * unit), 4 * unit, 3 * unit)
        painter.restore()

    @staticmethod
    def _heart(painter: QPainter, x: float, y: float, size: float, color: QColor) -> None:
        path = QPainterPath()
        path.moveTo(x, y + size * 0.9)
        path.cubicTo(x - size * 1.5, y - size * 0.35, x - size * 0.55, y - size * 1.5,
                     x, y - size * 0.45)
        path.cubicTo(x + size * 0.55, y - size * 1.5, x + size * 1.5, y - size * 0.35,
                     x, y + size * 0.9)
        _fill(painter, color)
        painter.drawPath(path)


def accent_color(species: Species) -> QColor:
    return species.palette.color("accent")


def render_pixmap(species: Species, stage: Stage, mood: str, size: int = 96) -> QPixmap:
    """Готовая картинка питомца для карточек выбора вида и трея."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    PetRenderer().draw(painter, QRectF(2, 2, size - 4, size - 4), species,
                       RenderOptions(mood=mood, stage=stage, t=0.6))
    painter.end()
    return pixmap


def draw_badge(painter: QPainter, rect: QRectF, text: str, color: QColor) -> None:
    painter.save()
    font = painter.font()
    font.setPointSizeF(max(6.0, rect.height() * 0.42))
    font.setBold(True)
    painter.setFont(font)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(255, 255, 255, 235))
    painter.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
    painter.setPen(QPen(color))
    painter.drawText(rect, Qt.AlignCenter, text)
    painter.restore()
