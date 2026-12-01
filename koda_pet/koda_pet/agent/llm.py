"""Доступ к локальным языковым моделям.

Никаких внешних зависимостей: Ollama общается по HTTP через стандартный urllib.
Если Ollama не запущена, Backend.available() возвращает False, а generate()
молча отдаёт None — вызывающий код обязан иметь шаблонный запасной вариант.
"""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request
from typing import Protocol

log = logging.getLogger(__name__)

DEFAULT_HOST = "http://localhost:11434"
DEFAULT_MODEL = "qwen2.5:1.5b"
# Короткий таймаут на проверку: настройки не должны подвисать, если Ollama нет.
PROBE_TIMEOUT = 1.5
GENERATE_TIMEOUT = 12.0


class Backend(Protocol):
    """Минимальный контракт модели: имя, доступность и генерация."""

    name: str

    def available(self) -> bool: ...

    def models(self) -> list[str]: ...

    def generate(self, prompt: str, max_tokens: int, temperature: float) -> str | None: ...


class NullBackend:
    """Заглушка: питомец живёт на шаблонах, как до появления ИИ."""

    name = "off"

    def available(self) -> bool:
        return False

    def models(self) -> list[str]:
        return []

    def generate(self, prompt: str, max_tokens: int, temperature: float) -> str | None:
        return None


class OllamaBackend:
    """Локальный сервер Ollama: HTTP на localhost, без облака и без токенов."""

    name = "ollama"

    def __init__(self, host: str = DEFAULT_HOST, model: str = DEFAULT_MODEL,
                 timeout: float = GENERATE_TIMEOUT) -> None:
        self.host = (host or DEFAULT_HOST).rstrip("/")
        self.model = model or DEFAULT_MODEL
        self.timeout = timeout

    # --- HTTP ---------------------------------------------------------------
    def _request(self, path: str, payload: dict | None = None,
                 timeout: float | None = None) -> dict:
        url = f"{self.host}{path}"
        data = None
        headers = {"Content-Type": "application/json"}
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(url, data=data, headers=headers)
        with urllib.request.urlopen(request, timeout=timeout or self.timeout) as response:
            raw = response.read().decode("utf-8", "replace")
        return json.loads(raw) if raw else {}

    # --- контракт -----------------------------------------------------------
    def available(self) -> bool:
        """Быстрая проверка: сервер отвечает на список моделей."""
        try:
            self._request("/api/tags", timeout=PROBE_TIMEOUT)
            return True
        except (urllib.error.URLError, OSError, ValueError):
            log.debug("Ollama недоступна по адресу %s", self.host)
            return False

    def models(self) -> list[str]:
        try:
            data = self._request("/api/tags", timeout=PROBE_TIMEOUT)
        except (urllib.error.URLError, OSError, ValueError):
            return []
        items = data.get("models")
        if not isinstance(items, list):
            return []
        names = []
        for item in items:
            if isinstance(item, dict) and isinstance(item.get("name"), str):
                names.append(item["name"])
        return names

    def generate(self, prompt: str, max_tokens: int = 48,
                 temperature: float = 0.8) -> str | None:
        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": temperature,
                "top_p": 0.9,
                "num_predict": max(8, int(max_tokens)),
                "repeat_penalty": 1.15,
            },
        }
        try:
            data = self._request("/api/generate", payload)
        except (urllib.error.URLError, OSError, ValueError):
            log.debug("Генерация не удалась: модель %s недоступна", self.model)
            return None
        text = data.get("response")
        if not isinstance(text, str):
            return None
        return text.strip() or None


def make_backend(kind: str, host: str = DEFAULT_HOST, model: str = DEFAULT_MODEL) -> Backend:
    """Собирает backend по имени из настроек."""
    if kind == "ollama":
        return OllamaBackend(host=host, model=model)
    return NullBackend()


def probe(host: str = DEFAULT_HOST) -> tuple[bool, list[str]]:
    """Проверка из окна настроек: (доступна ли Ollama, какие модели есть)."""
    backend = OllamaBackend(host=host)
    if not backend.available():
        return False, []
    return True, backend.models()
