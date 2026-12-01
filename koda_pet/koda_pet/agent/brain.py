"""Мозг питомца: фоновые реплики через локальную модель.

Главное правило — движок никогда не ждёт модель. Реплики готовятся заранее,
в фоновом потоке, и складываются в кэш по «намерениям» (intent). Когда
engine.speak() просит фразу, она уже лежит в кэше и отдаётся мгновенно.
Если кэш пуст — движок берёт шаблон из species.LINES, и пользователь
не видит ни задержки, ни разницы в поведении.

Модель работает на CPU, поэтому одновременно выполняется только один запрос,
а между запросами выдерживается пауза: иначе питомец съест всю батарею.
"""

from __future__ import annotations

import logging
import time
from collections import deque

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

from .llm import Backend, NullBackend, make_backend
from .persona import Snapshot, build_prompt, sanitize

log = logging.getLogger(__name__)

CACHE_PER_INTENT = 3
MIN_REQUEST_GAP = 6.0     # секунд между запросами: модель на CPU не должна греться
MAX_CACHE_TOTAL = 24


class _Signals(QObject):
    """Отдельный объект для сигналов: QRunnable не может быть QObject."""

    done = Signal(str, str, int)


class _Job(QRunnable):
    """Один запрос к модели. Ничего не знает о Qt-окне и не блокирует UI."""

    def __init__(self, backend: Backend, prompt: str, max_tokens: int,
                 temperature: float, intent: str, seq: int, signals: _Signals) -> None:
        super().__init__()
        self.backend = backend
        self.prompt = prompt
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.intent = intent
        self.seq = seq
        self.signals = signals

    def run(self) -> None:
        text = ""
        try:
            text = self.backend.generate(self.prompt, self.max_tokens, self.temperature) or ""
        except Exception:  # noqa: BLE001 — модель не должна ронять питомца
            log.exception("Сбой генерации для %s", self.intent)
        try:
            self.signals.done.emit(self.intent, text, self.seq)
        except RuntimeError:
            pass  # приложение уже закрывается


class Brain(QObject):
    """Кэш готовых реплик плюс очередь фоновых запросов к модели."""

    line_ready = Signal(str)   # intent: в кэше появилась новая фраза

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._cache: dict[str, deque[str]] = {}
        self._pending: set[str] = set()
        self._seq = 0
        self._last_request_at = 0.0
        self._prefetch_cursor = 0
        self._backend: Backend = NullBackend()
        self._enabled = False
        self._free = False
        self._max_chars = 70

        self._signals = _Signals(self)
        self._signals.done.connect(self._on_done)

        self._pool = QThreadPool(self)
        # Модель локальная и на CPU: два одновременных запроса только мешают друг другу.
        self._pool.setMaxThreadCount(1)

    # --- настройка -----------------------------------------------------------
    def configure(self, enabled: bool, backend: str = "ollama",
                  host: str = "http://localhost:11434", model: str = "qwen2.5:1.5b",
                  free: bool = False, max_chars: int = 70) -> None:
        """Применяет настройки. Выключение мгновенно очищает кэш и очередь."""
        self._free = bool(free)
        self._max_chars = max(24, int(max_chars))
        if not enabled:
            self._enabled = False
            self._backend = NullBackend()
            self.clear()
            return
        self._backend = make_backend(backend, host=host, model=model)
        self._enabled = True
        self.clear()

    @property
    def enabled(self) -> bool:
        return self._enabled

    @property
    def backend_name(self) -> str:
        return self._backend.name

    def available(self) -> bool:
        return self._enabled and self._backend.available()

    # --- кэш -----------------------------------------------------------------
    def pop(self, intent: str) -> str | None:
        """Готовая фраза или None. Никогда не ждёт модель."""
        bucket = self._cache.get(intent)
        if not bucket:
            return None
        text = bucket.popleft()
        if not bucket:
            self._cache.pop(intent, None)
        return text

    def peek(self, intent: str) -> bool:
        return bool(self._cache.get(intent))

    def clear(self) -> None:
        self._cache.clear()
        self._pending.clear()

    def cached_count(self) -> int:
        return sum(len(bucket) for bucket in self._cache.values())

    def stats(self) -> dict:
        return {
            "включён": self._enabled,
            "модель": self._backend.name,
            "в очереди": len(self._pending),
            "готово фраз": self.cached_count(),
        }

    # --- запросы -------------------------------------------------------------
    def ask(self, intent: str, snapshot: Snapshot, hint: str,
            free: bool | None = None, force: bool = False) -> None:
        """Ставит генерацию в очередь. Возвращает управление сразу."""
        if not self._enabled:
            return
        if intent in self._pending:
            return
        if not force and len(self._cache.get(intent, ())) >= CACHE_PER_INTENT:
            return
        if self.cached_count() >= MAX_CACHE_TOTAL and not force:
            return
        now = time.monotonic()
        if not force and now - self._last_request_at < MIN_REQUEST_GAP:
            return
        self._last_request_at = now

        prompt = build_prompt(snapshot, intent, hint, self._max_chars,
                              free=self._free if free is None else free)
        self._seq += 1
        self._pending.add(intent)
        job = _Job(self._backend, prompt, max_tokens=56, temperature=0.85,
                   intent=intent, seq=self._seq, signals=self._signals)
        self._pool.start(job)

    def prefetch(self, items: list[tuple[str, str]], snapshot: Snapshot) -> None:
        """Готовит фразы заранее: по одной за вызов, по кругу.

        Курсор нужен, чтобы просевшая потребность не занимала очередь целиком:
        иначе приветствие и реакции на действия никогда не дойдут до модели.
        """
        if not self._enabled or not items:
            return
        if self._pending:
            return
        total = len(items)
        for offset in range(total):
            intent, hint = items[(self._prefetch_cursor + offset) % total]
            if self._cache.get(intent):
                continue
            self._prefetch_cursor = (self._prefetch_cursor + offset + 1) % total
            self.ask(intent, snapshot, hint)
            return
        self._prefetch_cursor = (self._prefetch_cursor + 1) % total

    def _on_done(self, intent: str, text: str, seq: int) -> None:
        self._pending.discard(intent)
        if not self._enabled:
            return
        cleaned = sanitize(text, self._max_chars)
        if not cleaned:
            return
        bucket = self._cache.setdefault(intent, deque(maxlen=CACHE_PER_INTENT))
        if cleaned in bucket:
            return
        bucket.append(cleaned)
        self.line_ready.emit(intent)

    def shutdown(self) -> None:
        self._enabled = False
        self._backend = NullBackend()
        self.clear()
        self._pool.clear()
        self._pool.waitForDone(300)
