"""Ядро сбора: интервалы активности окон и события открытия окон/вкладок."""

from __future__ import annotations

import os
import time
from dataclasses import dataclass

from PySide6.QtCore import QObject, QTimer, Signal

import uia
import winapi
from config import POLL_INTERVAL_MS, TOUCH_INTERVAL_S
from db import Database
from settings import Settings

# Подряд идущие интервалы одного окна с таким разрывом склеиваем в один.
MERGE_GAP_S = 3.0
# Сканируем все окна реже, чем окно в фокусе: этого хватает для событий.
SCAN_EVERY_N_TICKS = 3
# Пауза в опросе длиннее этого значения = сон/гибернация: время не приписываем.
SLEEP_GAP_S = 90.0
# Окно, пропавшее из перечисления на это время, при возврате не считается новым.
KNOWN_GRACE_S = 60.0
# Адрес вкладки читаем через UI Automation не чаще этого: он меняется реже,
# чем раз в секунду, а вызов идёт в чужой процесс.
URL_REFRESH_S = 10.0
# Заголовок h1 обходится дороже адреса, а меняется только вместе со страницей.
HEADING_REFRESH_S = 60.0

KIND_OPEN = "open"
KIND_FOCUS = "focus"


@dataclass
class _Page:
    """Что известно о странице во вкладке и когда это читали."""

    url: str = ""
    heading: str = ""
    url_at: float = 0.0
    heading_at: float = 0.0


@dataclass
class _Open:
    """Активный интервал в памяти."""

    session_id: int
    key: tuple
    touched: float
    url: str = ""
    heading: str = ""


class Tracker(QObject):
    """Опрашивает систему и пишет интервалы в SQLite."""

    activity_changed = Signal()   # появились новые данные
    state_changed = Signal()      # изменился статус (пауза, простой, текущее окно)

    def __init__(self, db: Database, settings: Settings, parent: QObject | None = None):
        super().__init__(parent)
        self.db = db
        self.settings = settings

        self._paused = bool(settings.get("paused", False))
        self._idle = False
        self._focus: _Open | None = None
        self._windows: dict[int, _Open] = {}
        self._known: dict[int, tuple[str, float]] = {}
        self._closed: dict[str, tuple] = {}
        # (hwnd, название вкладки) → что известно о странице.
        self._pages: dict[tuple[int, str], _Page] = {}
        self._ticks = 0
        self._last_tick = time.time()

        self.current_app = "—"
        self.current_label = "—"
        self.current_since: float | None = None

        self._timer = QTimer(self)
        self._timer.setInterval(POLL_INTERVAL_MS)
        self._timer.timeout.connect(self._tick)

    # ---------------------------------------------------------- управление
    def start(self) -> None:
        self.db.trim_future(time.time())
        self._last_tick = time.time()
        self._tick()
        self._timer.start()

    def stop(self) -> None:
        self._timer.stop()
        self._close_all(time.time())

    @property
    def paused(self) -> bool:
        return self._paused

    @property
    def idle(self) -> bool:
        return self._idle

    def set_paused(self, paused: bool) -> None:
        if paused == self._paused:
            return
        self._paused = paused
        self.settings.set("paused", paused)
        self._close_all(time.time())
        if paused:
            self.current_app = "Пауза"
            self.current_label = "сбор приостановлен"
            self.current_since = None
        else:
            self.current_since = None
        self.state_changed.emit()

    def toggle_paused(self) -> None:
        self.set_paused(not self._paused)

    # -------------------------------------------------------------- опрос
    def _tick(self) -> None:
        now = time.time()
        gap = now - self._last_tick
        self._last_tick = now
        self._ticks += 1

        # Сон, гибернация или зависание: не приписываем этот отрезок окну.
        if gap > SLEEP_GAP_S:
            self._close_all(now - gap + 1.0)
            self.current_since = None
            self.state_changed.emit()

        if self._ticks % SCAN_EVERY_N_TICKS == 1:
            self._scan_windows(now)

        if self._paused:
            return

        threshold = float(self.settings.get("idle_threshold", 120))
        idle = winapi.idle_seconds() if threshold > 0 else 0.0
        if threshold > 0 and idle >= threshold:
            if not self._idle:
                self._idle = True
                # Интервал заканчивается там, где пользователь перестал работать.
                self._close_all(now - idle)
                self.current_app = "Простой"
                self.current_label = f"нет ввода {int(idle // 60)} мин"
                self.current_since = None
                self.state_changed.emit()
            return

        if self._idle:
            self._idle = False
            self.state_changed.emit()

        self._poll_focus(now)

    def _poll_focus(self, now: float) -> None:
        # Свои окна (лог, отчёты, диалоги) не должны прерывать чужой интервал.
        if winapi.foreground_pid() == os.getpid():
            if self._focus:
                self._touch(self._focus, now)
            return

        info = winapi.foreground_window()
        if info is None:
            self._close_focus(now)
            return

        key = self._key(info)
        if self._focus and self._focus.key == key:
            self._touch(self._focus, now)
            self._refresh_page(self._focus, info, now)
            return

        self._close_focus(now)
        self._focus = self._open(KIND_FOCUS, info, key, now)
        self.current_app = info.app
        self.current_label = info.label or info.app
        self.current_since = now
        self.state_changed.emit()

    # ------------------------------------------------------------ страница
    def _page_for(self, info: winapi.WindowInfo, now: float,
                  force: bool = False) -> _Page:
        """Адрес и h1 вкладки: из кэша, если он свежий, иначе запросом в браузер.

        Кэш общий для окна и вкладки, поэтому повторные опросы (раз в 0,8 с для
        фокуса и раз в 2,4 с для всех окон) не тормошат чужой процесс. Пустой
        ответ тоже запоминаем: у служебных страниц адреса может не быть вовсе.
        """
        if not info.is_browser or not info.tab:
            return _Page()
        cache_key = (info.hwnd, winapi.tab_signature(info.tab))
        page = self._pages.get(cache_key)
        if page is None:
            page = self._pages[cache_key] = _Page()
        if force or now - page.url_at >= URL_REFRESH_S:
            fresh = uia.browser_url(info.hwnd)
            if fresh and fresh != page.url:
                page.url = fresh
                # Страница другая — прежний заголовок к ней уже не относится.
                page.heading, page.heading_at = "", 0.0
            page.url_at = now
        # Заголовок обходится дороже адреса, поэтому читаем его только когда он
        # ещё неизвестен или истёк срок годности; смена адреса сбрасывает его.
        if page.heading_at == 0.0 or now - page.heading_at >= HEADING_REFRESH_S:
            page.heading = uia.browser_heading(info.hwnd) or page.heading
            page.heading_at = now
        if len(self._pages) > 400:
            oldest = min(self._pages, key=lambda key: self._pages[key].url_at)
            self._pages.pop(oldest, None)
        return page

    def _refresh_page(self, session: _Open, info: winapi.WindowInfo, now: float,
                      force: bool = False) -> None:
        """Уточняет адрес и заголовок открытой вкладки для текущего интервала.

        Заголовок окна, адрес и h1 меняются не одновременно: после перехода
        внутри одностраничного приложения название вкладки остаётся прежним,
        а страница уже другая. Поэтому адрес и заголовок перепроверяем и
        дописываем в тот же интервал, а не открываем новый.
        """
        page = self._page_for(info, now, force)
        if (page.url and page.url != session.url) or \
                (page.heading and page.heading != session.heading):
            session.url = page.url or session.url
            session.heading = page.heading or session.heading
            self.db.set_page(session.session_id, session.url, session.heading)

    # -------------------------------------------------- все открытые окна
    def _scan_windows(self, now: float) -> None:
        """Интервалы «окно открыто» + события появления окон и смены вкладок."""
        # В простое и на паузе новые интервалы не открываем: иначе каждая
        # проверка создавала бы нулевые записи для всех окон.
        if self._paused or self._idle:
            return

        windows = winapi.visible_windows()
        seen: set[int] = set()

        for info in windows:
            seen.add(info.hwnd)
            key = self._key(info)
            current = self._windows.get(info.hwnd)
            if current and current.key == key:
                self._touch(current, now)
                self._refresh_page(current, info, now)
            else:
                if current:
                    self._close(KIND_OPEN, current, now)
                self._windows[info.hwnd] = self._open(KIND_OPEN, info, key, now)

            signature = winapi.tab_signature(info.tab) if info.is_browser \
                else winapi.title_signature(info.title)
            previous = self._known.get(info.hwnd)
            self._known[info.hwnd] = (signature, now)

            page = self._page_for(info, now) if info.is_browser and info.tab else _Page()

            # Окно, которое пропало из перечисления на минуту (свернулось,
            # заблокировался экран), не считается открытым заново.
            if previous is None or now - previous[1] > KNOWN_GRACE_S:
                self.db.add_event(now, "open", info.hwnd, info.proc, info.app,
                                  info.title, info.is_browser, info.tab, page.url,
                                  page.heading)
                self.activity_changed.emit()
            elif previous[0] != signature:
                self.db.add_event(now, "tab" if info.is_browser else "open", info.hwnd,
                                  info.proc, info.app, info.title, info.is_browser,
                                  info.tab, page.url, page.heading)
                self.activity_changed.emit()

        for hwnd in [h for h in self._windows if h not in seen]:
            self._close(KIND_OPEN, self._windows[hwnd], now)
            del self._windows[hwnd]
        for hwnd in [h for h, (_, seen_at) in self._known.items()
                     if h not in seen and now - seen_at > KNOWN_GRACE_S]:
            del self._known[hwnd]

    # ------------------------------------------------------------- сессии
    @staticmethod
    def _key(info: winapi.WindowInfo) -> tuple:
        if info.is_browser:
            return (info.hwnd, info.proc, winapi.tab_signature(info.tab))
        return (info.hwnd, info.proc, winapi.title_signature(info.title))

    def _open(self, kind: str, info: winapi.WindowInfo, key: tuple, now: float) -> _Open:
        """Открывает интервал; быстрый возврат в то же окно продолжает старый."""
        previous = self._closed.get(kind)
        if previous and previous[0] == key and now - previous[2] <= MERGE_GAP_S:
            self.db.touch(previous[1], now)
            return _Open(session_id=previous[1], key=key, touched=now)

        page = self._page_for(info, now, force=True)
        session_id = self.db.add_session(
            kind, now, info.hwnd, info.proc, info.app, info.title, info.is_browser,
            info.tab, page.url, page.heading)
        self.activity_changed.emit()
        return _Open(session_id=session_id, key=key, touched=now, url=page.url,
                     heading=page.heading)

    def _close(self, kind: str, session: _Open, now: float) -> None:
        self.db.touch(session.session_id, now)
        self._closed[kind] = (session.key, session.session_id, now)

    def _touch(self, session: _Open, now: float) -> None:
        if now - session.touched < TOUCH_INTERVAL_S:
            return
        session.touched = now
        self.db.touch(session.session_id, now)

    def _close_focus(self, now: float) -> None:
        if not self._focus:
            return
        self._close(KIND_FOCUS, self._focus, now)
        self._focus = None

    def _close_all(self, now: float) -> None:
        self._close_focus(now)
        if self._windows:
            for session in self._windows.values():
                self._close(KIND_OPEN, session, now)
            self._windows.clear()
            self.activity_changed.emit()
