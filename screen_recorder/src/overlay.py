"""Оверлей выбора области экрана + плавающий индикатор записи.

Оверлей показывается на одном мониторе: его физический снимок служит фоном,
поэтому выделение точно соответствует пикселям. Переключение мониторов - Tab.
"""

from typing import List, Optional

import mss
from PySide6.QtCore import QPoint, QRect, Qt, QEventLoop, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QLabel, QPushButton, QWidget,
)

import screenshot as shots
import window_capture

MIN_SIZE = 8
MASK_COLOR = QColor(0, 0, 0, 120)
ACCENT = QColor(30, 144, 255)
HANDLE_SIZE = 9

# Галерея окон: карточки фиксированного размера, чтобы сетка была ровной.
CARD_W = 320
CARD_IMG_H = 190
CARD_TITLE_H = 30
CARD_GAP = 18
CARD_PAD = 10


def _clamp_rect(rect: QRect, bounds: QRect) -> QRect:
    """Держит прямоугольник внутри окна и гарантирует минимальный размер."""
    r = rect.intersected(bounds)
    if r.width() < MIN_SIZE:
        r.setWidth(MIN_SIZE)
    if r.height() < MIN_SIZE:
        r.setHeight(MIN_SIZE)
    return r.normalized()


def _to_qimage(img) -> QImage:
    qimg = QImage(img.tobytes("raw", "RGB"), img.width, img.height,
                  img.width * 3, QImage.Format_RGB888)
    return qimg.copy()



def _fit_button_width(btn, *texts):
    """Set minimum width to match the widest text variant."""
    original = btn.text()
    width = btn.sizeHint().width()
    for text in texts or (original,):
        btn.setText(text)
        width = max(width, btn.sizeHint().width())
    btn.setText(original)
    btn.setMinimumWidth(width)

class RegionSelector(QWidget):
    """Замораживает монитор, затемняет его и даёт выделить прямоугольник.

    Результат - область в физических пикселях (координаты mss) или None (Esc).
    Подтвердить можно кнопкой под рамкой выделения, Enter или двойным кликом.
    """

    chosen = Signal(object)

    def __init__(self, monitor_index: int = 1, accept_text: str = "Снимок",
                 mode: str = "region"):
        super().__init__(None)
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint
                            | Qt.WindowStaysOnTopHint)
        self.setCursor(Qt.CrossCursor if mode == "region" else Qt.PointingHandCursor)
        self.setMouseTracking(True)

        self._mode = mode
        self._monitors = shots.monitors()
        self.monitor_index = monitor_index if 0 < monitor_index < len(self._monitors) else 1
        self._origin_pt = QPoint()
        self._rect = QRect()
        self._selecting = False
        self._moving = False
        self._mouse = QPoint()
        self._finished = False
        self._result = None
        # Режим «окно»: рамка и hwnd окна под курсором (старое поведение).
        self._hover = None
        # Режим «окно»: галерея карточек-превью [{hwnd,title,region,pixmap,rect}].
        self._cards: List[dict] = []
        self._card_index = -1
        self._grid = QRect()

        self._setup_buttons(accept_text)
        self._apply_monitor(self.monitor_index)
        if mode == "window":
            self._build_gallery()

    def _setup_buttons(self, accept_text: str) -> None:
        """Панель «Записать/Снимок» + «Отмена» - виджет, а не подпись на холсте,
        чтобы по ней можно было реально кликнуть мышью."""
        self.actions = QWidget(self)
        self.actions.setObjectName("selectorActions")
        self.actions.setStyleSheet(
            "#selectorActions { background: rgba(18,20,26,235);"
            " border: 1px solid #3a3f4d; border-radius: 8px; }"
            "#selectorActions QPushButton { color: #eef1f7; background: #2c313d;"
            " border: 1px solid #3a4152; border-radius: 6px; padding: 6px 14px;"
            " font: 13px 'Segoe UI'; }"
            "#selectorActions QPushButton:hover { background: #373e4d; }"
            "#selectorActions QPushButton#accept { background: #2f6fed;"
            " border: none; font: 600 13px 'Segoe UI'; }"
            "#selectorActions QPushButton#accept:hover { background: #3f7cf5; }"
        )
        lay = QHBoxLayout(self.actions)
        lay.setContentsMargins(8, 6, 8, 6)
        lay.setSpacing(8)
        self.btn_accept = QPushButton(accept_text)
        self.btn_accept.setObjectName("accept")
        self.btn_cancel = QPushButton("Отмена")
        lay.addWidget(self.btn_accept)
        lay.addWidget(self.btn_cancel)
        self.btn_accept.clicked.connect(self._accept)
        self.btn_cancel.clicked.connect(self._cancel)
        _fit_button_width(self.btn_accept)
        _fit_button_width(self.btn_cancel)
        self.actions.adjustSize()
        self.actions.hide()

    # -------------------------------------------------------------- monitor
    def _apply_monitor(self, index: int) -> None:
        """Пересчитывает геометрию и фон под выбранный монитор."""
        self.monitor_index = index
        self.monitor = dict(self._monitors[index])

        screen = self._screen_for(self.monitor)
        self.dpr = float(screen.devicePixelRatio()) or 1.0
        self.origin = QPoint(int(self.monitor["left"]), int(self.monitor["top"]))
        # Физические пиксели монитора -> логические координаты Qt.
        self.bounds = QRect(
            0, 0,
            max(1, round(self.monitor["width"] / self.dpr)),
            max(1, round(self.monitor["height"] / self.dpr)),
        )
        self.setGeometry(self.origin.x(), self.origin.y(),
                         self.bounds.width(), self.bounds.height())
        self.background = self._grab_background()
        self._rect = QRect()
        self._hover = None
        self._selecting = False
        self._moving = False
        self._mouse = QPoint(0, 0)
        if self._cards:
            # Сетка карточек привязана к геометрии нового монитора.
            self._layout_cards()
        self._update_actions()
        self.update()

    # ------------------------------------------------------------------ rect
    def _logical(self, region: dict) -> QRect:
        """Физический регион (Win32/mss) -> прямоугольник в координатах оверлея."""
        return QRect(
            round((region["left"] - self.origin.x()) / self.dpr),
            round((region["top"] - self.origin.y()) / self.dpr),
            max(1, round(region["width"] / self.dpr)),
            max(1, round(region["height"] / self.dpr)),
        )

    def _current_rect(self) -> QRect:
        """Что сейчас подтверждает кнопка: рамка окна или выделенная область."""
        if self._mode == "window":
            if self._cards:
                # В галерее кнопка подтверждает карточку под курсором (или
                # первую), поэтому «выделение» = вся сетка.
                return self._grid
            return self._hover["rect"] if self._hover else QRect()
        return self._rect

    def _update_hover(self, pos: QPoint) -> None:
        """Режим «окно»: подсвечиваем приложение под курсором."""
        phys_x = self.origin.x() + round(pos.x() * self.dpr)
        phys_y = self.origin.y() + round(pos.y() * self.dpr)
        info = window_capture.window_at(phys_x, phys_y)
        if not info or not info["region"]:
            self._hover = None
            return
        rect = self._logical(info["region"]).intersected(self.bounds)
        if rect.width() < 2 or rect.height() < 2:
            self._hover = None
            return
        self._hover = {"hwnd": info["hwnd"], "title": info["title"],
                       "region": info["region"], "rect": rect}

    def _update_actions(self) -> None:
        """Держит панель кнопок под рамкой выделения (или над ней, если внизу места нет)."""
        sel = self._current_rect()
        if sel.isNull():
            self.actions.hide()
            return
        sel = sel.normalized()
        w, h = self.actions.width(), self.actions.height()
        x = max(4, min(sel.left(), self.width() - w - 4))
        y = sel.bottom() + 10
        if y + h > self.height() - 4:
            y = max(4, sel.top() - h - 10)
        self.actions.move(x, y)
        self.actions.show()
        self.actions.raise_()

    # ------------------------------------------------------------- gallery
    def _build_gallery(self) -> None:
        """Галерея окон: миниатюра каждого приложения карточкой, как Task View.

        Рамка поверх экрана не работала: полноэкранный оверлей перекрывает
        окна, и под курсором всегда оказывался он сам. Миниатюры PrintWindow
        снимаются напрямую с окна, поэтому ни оверлей, ни перекрытия другим
        окном им не мешают.
        """
        self._cards = []
        self._card_index = -1
        try:
            windows = window_capture.list_windows()
        except Exception:
            windows = []
        for win in windows:
            img = None
            try:
                img = window_capture.capture_thumbnail(win["hwnd"])
            except Exception:
                img = None
            if img is None:
                continue
            self._cards.append({
                "hwnd": win["hwnd"],
                "title": win["title"],
                "region": win.get("region"),
                "minimized": win.get("minimized", False),
                "pixmap": QPixmap.fromImage(_to_qimage(img)),
                "rect": QRect(),
            })
        self._layout_cards()

    def _layout_cards(self) -> None:
        """Раскладывает карточки сеткой по центру монитора и считает их rect."""
        if not self._cards:
            return
        area = self.bounds.adjusted(CARD_PAD, CARD_PAD + 40,
                                    -CARD_PAD, -CARD_PAD)
        card_h = CARD_IMG_H + CARD_TITLE_H
        cols = max(1, min(len(self._cards),
                          (area.width() + CARD_GAP) // (CARD_W + CARD_GAP)))
        rows = (len(self._cards) + cols - 1) // cols
        grid_w = cols * CARD_W + (cols - 1) * CARD_GAP
        grid_h = rows * card_h + (rows - 1) * CARD_GAP
        # Если по высоте не влезает, берём больше колонок и меньше рядов.
        while rows > 1 and grid_h > area.height():
            cols += 1
            rows = (len(self._cards) + cols - 1) // cols
            grid_w = cols * CARD_W + (cols - 1) * CARD_GAP
            grid_h = rows * card_h + (rows - 1) * CARD_GAP
        x0 = area.left() + max(0, (area.width() - grid_w) // 2)
        y0 = area.top() + max(0, (area.height() - grid_h) // 2)
        for i, card in enumerate(self._cards):
            r, c = divmod(i, cols)
            x = x0 + c * (CARD_W + CARD_GAP)
            y = y0 + r * (card_h + CARD_GAP)
            card["rect"] = QRect(x, y, CARD_W, card_h)
        self._grid = QRect(x0, y0, grid_w, grid_h)

    def _card_at(self, pos: QPoint) -> int:
        for i, card in enumerate(self._cards):
            if card["rect"].contains(pos):
                return i
        return -1

    def _pick_card(self, index: int) -> None:
        """Клик по карточке: окно становится целью записи/снимка.

        Свёрнутое окно разворачиваем, иначе mss снимет пустоту. Ждать его
        перерисовки не нужно: регион взят из rcNormalPosition, а SW_RESTORE
        возвращает окно ровно в эти координаты.
        """
        if self._finished or index < 0 or index >= len(self._cards):
            return
        card = self._cards[index]
        hwnd = card["hwnd"]
        if card["minimized"]:
            window_capture.restore_window(hwnd)
            region = card.get("region") or window_capture.normal_region(hwnd)
        else:
            region = (window_capture.window_region(hwnd)
                      or card.get("region"))
        if not region:
            return
        result = dict(region)
        result["hwnd"] = hwnd
        result["title"] = card["title"]
        self._finish(result)

    def _draw_gallery(self, painter: QPainter) -> None:
        """Сетка карточек: превью в рамке, под ним заголовок, выбранный - акцент."""
        if not self._cards:
            return
        painter.setFont(QFont("Segoe UI", 9))
        fm = painter.fontMetrics()
        for i, card in enumerate(self._cards):
            rect = card["rect"]
            img_h = CARD_IMG_H
            # Подложка карточки.
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(24, 26, 32, 235))
            painter.drawRoundedRect(rect, 8, 8)
            img_rect = QRect(rect.left(), rect.top(), rect.width(), img_h)
            pix = card["pixmap"]
            if not pix.isNull():
                scaled = pix.scaled(img_rect.size(), Qt.KeepAspectRatio,
                                    Qt.SmoothTransformation)
                sx = img_rect.x() + (img_rect.width() - scaled.width()) // 2
                sy = img_rect.y() + (img_rect.height() - scaled.height()) // 2
                painter.drawPixmap(sx, sy, scaled)
            title_rect = QRect(rect.left(), rect.top() + img_h,
                               rect.width(), CARD_TITLE_H)
            title = card["title"]
            elided = fm.elidedText(title, Qt.ElideRight,
                                   title_rect.width() - 16)
            painter.setPen(QColor(228, 232, 240))
            painter.drawText(title_rect, Qt.AlignCenter, elided)
            selected = i == self._card_index
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(ACCENT, 4 if selected else 2))
            painter.drawRoundedRect(rect.adjusted(1, 1, -1, -1), 8, 8)

    def _screen_for(self, monitor: dict):
        phys = QRect(int(monitor["left"]), int(monitor["top"]),
                     int(monitor["width"]), int(monitor["height"]))
        best, best_area = None, -1
        for s in QApplication.screens():
            inter = s.geometry().intersected(phys)
            area = inter.width() * inter.height()
            if area > best_area:
                best, best_area = s, area
        return best or QApplication.primaryScreen()

    def _grab_background(self) -> QPixmap:
        """Застывший кадр монитора: выделение не дрожит, фон виден под маской."""
        return QPixmap.fromImage(_to_qimage(shots.grab_region(self.monitor)))

    # ------------------------------------------------------------------ paint
    def paintEvent(self, event):  # noqa: N802
        painter = QPainter(self)
        target = QRect(0, 0, self.width(), self.height())
        painter.drawPixmap(target, self.background, self.background.rect())
        painter.fillRect(target, MASK_COLOR)
        if self._mode == "window":
            # Галерея: затемнённый кадр монитора + карточки-превью поверх.
            if self._cards:
                self._draw_gallery(painter)
            elif self._hover:
                self._draw_window_sel(painter, self._hover)
        elif not self._rect.isNull():
            sel = self._rect.normalized()
            src = QRect(
                round(sel.x() * self.dpr), round(sel.y() * self.dpr),
                max(1, round(sel.width() * self.dpr)),
                max(1, round(sel.height() * self.dpr)))
            painter.drawPixmap(sel, self.background,
                               src.intersected(self.background.rect()))
            painter.setPen(QPen(ACCENT, 2))
            painter.drawRect(sel)
            self._draw_handles(painter, sel)
            self._draw_info(painter, sel)
        self._draw_help(painter)
        if self._mode == "region":
            self._draw_crosshair(painter)
        painter.end()

    def _draw_window_sel(self, painter: QPainter, hover: dict) -> None:
        """Рамка окна под курсором + его заголовок: показываем, что именно снимется."""
        rect = hover["rect"]
        # Окно не застывшее (фон — кадр всего монитора), поэтому поверх маски
        # показываем живую рамку и подпись.
        painter.setPen(QPen(ACCENT, 3))
        painter.setBrush(Qt.NoBrush)
        painter.drawRect(rect)
        title = hover["title"]
        if len(title) > 60:
            title = title[:57] + "…"
        phys = hover["region"]
        text = f"Окно: {title}   ({phys['width']}×{phys['height']} px)"
        painter.setFont(QFont("Segoe UI", 9))
        fm = painter.fontMetrics()
        tw, th = fm.horizontalAdvance(text) + 16, fm.height() + 8
        x = max(0, min(rect.left(), self.width() - tw))
        y = rect.top() - th - 4
        if y < 0:
            y = min(rect.bottom() + 4, self.height() - th)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(18, 20, 26, 220))
        painter.drawRoundedRect(x, y, tw, th, 5, 5)
        painter.setPen(QColor(235, 238, 245))
        painter.drawText(x + 8, y + th - fm.descent() - 4, text)

    def _draw_handles(self, painter: QPainter, sel: QRect) -> None:
        """Квадратики по углам и серединам сторон - сигнал «тяни тут»."""
        painter.setPen(QPen(ACCENT, 1))
        painter.setBrush(QColor(255, 255, 255))
        cx, cy = sel.center().x(), sel.center().y()
        for x, y in ((sel.left(), sel.top()), (cx, sel.top()), (sel.right(), sel.top()),
                     (sel.left(), cy), (sel.right(), cy),
                     (sel.left(), sel.bottom()), (cx, sel.bottom()),
                     (sel.right(), sel.bottom())):
            painter.drawRect(x - HANDLE_SIZE // 2, y - HANDLE_SIZE // 2,
                             HANDLE_SIZE, HANDLE_SIZE)

    def _draw_info(self, painter: QPainter, sel: QRect) -> None:
        """Плашка с физическим размером и координатами - «снимок с указанием места»."""
        phys_w = round(sel.width() * self.dpr)
        phys_h = round(sel.height() * self.dpr)
        text = (f"{phys_w} × {phys_h} px   "
                f"X:{self.origin.x() + round(sel.x() * self.dpr)}  "
                f"Y:{self.origin.y() + round(sel.y() * self.dpr)}")
        painter.setFont(QFont("Segoe UI", 9))
        fm = painter.fontMetrics()
        tw, th = fm.horizontalAdvance(text) + 16, fm.height() + 8
        x = max(0, min(sel.left(), self.width() - tw))
        y = sel.top() - th - 4
        if y < 0:
            y = min(sel.bottom() + 4, self.height() - th)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(18, 20, 26, 220))
        painter.drawRoundedRect(x, y, tw, th, 5, 5)
        painter.setPen(QColor(235, 238, 245))
        painter.drawText(x + 8, y + th - fm.descent() - 4, text)

    def _draw_help(self, painter: QPainter) -> None:
        """Подсказка: как подтвердить, отменить и переключить монитор."""
        extra = ("   Tab — следующий монитор"
                 if len(self._monitors) > 2 else "")
        if self._mode == "window":
            if self._cards:
                text = ("Выберите окно. Клик по карточке — ок, Esc — отмена."
                        + extra)
            else:
                text = ("Наведите курсор на окно приложения. Клик или Enter — ок, "
                        "Esc — отмена." + extra)
        else:
            text = ("Выделите область мышью. Кнопка под рамкой или Enter — ок, "
                    "Esc — отмена, стрелки — сдвиг." + extra)
        painter.setFont(QFont("Segoe UI", 9))
        fm = painter.fontMetrics()
        tw, th = fm.horizontalAdvance(text) + 20, fm.height() + 12
        x = max(0, (self.width() - tw) // 2)
        y = 14
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(18, 20, 26, 220))
        painter.drawRoundedRect(x, y, tw, th, 6, 6)
        painter.setPen(QColor(235, 238, 245))
        painter.drawText(x + 10, y + th - fm.descent() - 6, text)

    def _draw_crosshair(self, painter: QPainter) -> None:
        painter.setPen(QPen(QColor(255, 255, 255, 80), 1, Qt.DashLine))
        painter.drawLine(self._mouse.x(), 0, self._mouse.x(), self.height())
        painter.drawLine(0, self._mouse.y(), self.width(), self._mouse.y())

    # ------------------------------------------------------------------ mouse
    def mousePressEvent(self, event):  # noqa: N802
        if event.button() != Qt.LeftButton:
            return
        pos = event.position().toPoint()
        if self._mode == "window":
            if self._cards:
                idx = self._card_at(pos)
                if idx >= 0:
                    self._pick_card(idx)
                return
            # Старое поведение: клик по рамке окна под курсором.
            self._update_hover(pos)
            self._accept()
            return
        if self._rect.contains(pos) and not self._rect.isNull():
            self._moving = True
        else:
            self._moving = False
            self._rect = QRect(pos, pos)
        self._origin_pt = pos
        self._selecting = True
        self.update()

    def mouseMoveEvent(self, event):  # noqa: N802
        self._mouse = event.position().toPoint()
        if self._mode == "window":
            if self._cards:
                idx = self._card_at(self._mouse)
                if idx != self._card_index:
                    self._card_index = idx
                    self._update_actions()
                    self.update()
                return
            self._update_hover(self._mouse)
            self._update_actions()
            self.update()
            return
        if self._selecting:
            p = QPoint(self._mouse)
            p.setX(max(0, min(p.x(), self.bounds.width())))
            p.setY(max(0, min(p.y(), self.bounds.height())))
            if self._moving:
                self._rect.translate(p - self._origin_pt)
                self._origin_pt = p
                self._rect = _clamp_rect(self._rect, self.bounds)
            else:
                self._rect = QRect(self._origin_pt, p)
            self._update_actions()
        self.update()

    def mouseReleaseEvent(self, event):  # noqa: N802
        if event.button() != Qt.LeftButton:
            return
        if self._mode == "window":
            return
        self._selecting = False
        self._moving = False
        self._rect = _clamp_rect(self._rect, self.bounds)
        self._update_actions()
        self.update()

    def mouseDoubleClickEvent(self, event):  # noqa: N802
        self._accept()

    # ---------------------------------------------------------------- keyboard
    def keyPressEvent(self, event):  # noqa: N802
        key = event.key()
        if key == Qt.Key_Escape:
            self._cancel()
        elif key in (Qt.Key_Return, Qt.Key_Enter):
            self._accept()
        elif key == Qt.Key_Tab and len(self._monitors) > 2:
            self._apply_monitor(self.monitor_index % (len(self._monitors) - 1) + 1)
        elif self._mode == "window" and self._cards:
            # Галерея: стрелки переключают карточку, Enter подтверждает.
            cols = max(1, min(len(self._cards),
                              (self._grid.width() + CARD_GAP) // (CARD_W + CARD_GAP)))
            if key == Qt.Key_Left:
                self._card_index = max(-1, self._card_index - 1)
            elif key == Qt.Key_Right:
                self._card_index = min(len(self._cards) - 1, self._card_index + 1)
            elif key == Qt.Key_Up:
                self._card_index = max(-1, self._card_index - cols)
            elif key == Qt.Key_Down:
                self._card_index = min(len(self._cards) - 1, self._card_index + cols)
            else:
                super().keyPressEvent(event)
                return
            self._update_actions()
            self.update()
        elif self._mode == "window":
            super().keyPressEvent(event)
        elif self._rect.isNull():
            self._rect = self.bounds.adjusted(40, 40, -40, -40)
            self._update_actions()
            self.update()
        elif key in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down):
            step = 10 if event.modifiers() & Qt.ShiftModifier else 1
            dx = {Qt.Key_Left: -step, Qt.Key_Right: step}.get(key, 0)
            dy = {Qt.Key_Up: -step, Qt.Key_Down: step}.get(key, 0)
            self._rect = _clamp_rect(self._rect.translated(dx, dy), self.bounds)
            self._update_actions()
            self.update()
        else:
            super().keyPressEvent(event)

    # ------------------------------------------------------------------ result
    def _to_physical(self) -> dict:
        sel = self._rect.normalized()
        return {
            "left": self.origin.x() + round(sel.x() * self.dpr),
            "top": self.origin.y() + round(sel.y() * self.dpr),
            "width": max(MIN_SIZE, round(sel.width() * self.dpr)),
            "height": max(MIN_SIZE, round(sel.height() * self.dpr)),
        }

    def _accept(self) -> None:
        if self._finished:
            return
        if self._mode == "window":
            if self._cards:
                idx = self._card_index if self._card_index >= 0 else 0
                self._pick_card(idx)
                return
            if not self._hover:
                return
            region = dict(self._hover["region"])
            region["hwnd"] = self._hover["hwnd"]
            region["title"] = self._hover["title"]
            self._finish(region)
            return
        self._finish(self._to_physical() if not self._rect.isNull()
                     else dict(self.monitor))

    def _finish(self, result) -> None:
        if self._finished:
            return
        self._finished = True
        self._result = result
        self.chosen.emit(self._result)
        self.close()

    def _cancel(self) -> None:
        if self._finished:
            return
        self._finished = True
        self._result = None
        self.chosen.emit(None)
        self.close()

    def select(self, mode: str = "region") -> Optional[dict]:
        """Модально показывает оверлей и возвращает область либо None.

        mode: "region" — ручное выделение области, "window" — выбор окна наведением.
        """
        self._mode = mode
        if mode == "window":
            self.setCursor(Qt.PointingHandCursor)
            if not self._cards:
                self._build_gallery()
        else:
            self.setCursor(Qt.CrossCursor)
        self.show()
        self.raise_()
        self.activateWindow()
        self.grabKeyboard()
        loop = QEventLoop()
        self.chosen.connect(lambda _r: loop.quit())
        loop.exec()
        self.releaseKeyboard()
        return self._result


class RecordingIndicator(QFrame):
    """Плавающая панель: таймер, кнопки «Снимок», «Пауза», «Стоп».

    Держится поверх всех окон и двигается мышью, поэтому запись идёт, а
    пользователь продолжает работать за компьютером.
    """

    stop_requested = Signal()
    pause_requested = Signal()
    shot_requested = Signal()

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint
                            | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setObjectName("indicator")
        self.setStyleSheet(
            "#indicator { background: rgba(24,26,32,235); border: 1px solid #3a3f4d;"
            " border-radius: 10px; }"
            "#indicator QLabel { color: #e8eaf0; font: 13px 'Segoe UI'; border: none; }"
            "#dot { color: #ff4d4d; font: 16px 'Segoe UI'; border: none; }"
            "#indicator QPushButton { color: #e8eaf0; background: #2b303c;"
            " border: 1px solid #3a3f4d; border-radius: 6px; padding: 4px 12px; }"
            "#indicator QPushButton:hover { background: #3a4152; }"
        )
        self._drag: Optional[QPoint] = None

        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 7, 12, 7)
        lay.setSpacing(8)
        self.dot = QLabel("●")
        self.dot.setObjectName("dot")
        self.timer = QLabel("00:00")
        self.info = QLabel("")
        self.info.setStyleSheet("color:#9aa3b5;")
        lay.addWidget(self.dot)
        lay.addWidget(self.timer)
        lay.addWidget(self.info)
        lay.addSpacing(6)
        self.btn_shot = QPushButton("Снимок")
        self.btn_pause = QPushButton("Пауза")
        self.btn_stop = QPushButton("Стоп")
        for b in (self.btn_shot, self.btn_pause, self.btn_stop):
            lay.addWidget(b)
        self.btn_shot.clicked.connect(self.shot_requested)
        self.btn_pause.clicked.connect(self.pause_requested)
        self.btn_stop.clicked.connect(self.stop_requested)

        # Запас ширины под самый длинный вариант каждой надписи: иначе текст
        # подрезается, когда кнопка меняет подпись или таймер доходит до часов.
        _fit_button_width(self.btn_pause, "Пауза", "Продолжить")
        _fit_button_width(self.btn_shot)
        _fit_button_width(self.btn_stop)
        self.timer.setMinimumWidth(self.timer.fontMetrics().horizontalAdvance("00:00:00") + 4)
        self.adjustSize()

    def set_paused(self, paused: bool) -> None:
        """Оранжевая точка и «Продолжить» во время паузы."""
        self.dot.setStyleSheet(f"color: {'#f0a500' if paused else '#ff4d4d'};")
        self.btn_pause.setText("Продолжить" if paused else "Пауза")
        self._refit()

    def _refit(self) -> None:
        """Подгоняет размер панели и удерживает её целиком на экране."""
        self.adjustSize()
        geo = QApplication.primaryScreen().availableGeometry()
        x = min(self.x(), geo.right() - self.width() - 8)
        y = min(self.y(), geo.bottom() - self.height() - 8)
        self.move(max(geo.left() + 8, x), max(geo.top() + 8, y))

    def place_bottom_right(self) -> None:
        """Ставит панель в правый нижний угол рабочего стола и делает её видимой."""
        self.show()
        self.adjustSize()
        geo = QApplication.primaryScreen().availableGeometry()
        self.move(geo.right() - self.width() - 24,
                  geo.bottom() - self.height() - 24)

    # Перетаскивание за любую пустую область панели.
    def mousePressEvent(self, event):  # noqa: N802
        if event.button() == Qt.LeftButton:
            self._drag = event.globalPosition().toPoint() - self.pos()
            event.accept()

    def mouseMoveEvent(self, event):  # noqa: N802
        if self._drag is not None:
            self.move(event.globalPosition().toPoint() - self._drag)
            event.accept()

    def mouseReleaseEvent(self, event):  # noqa: N802
        self._drag = None
