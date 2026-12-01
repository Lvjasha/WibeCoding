"""ИИ-слой питомца: локальная модель, личность и кэш реплик.

Модуль необязательный: без Ollama работает NullBackend, а движок берёт
шаблоны из species.LINES. Импорт пакета не должен требовать сети.
"""

from .brain import Brain
from .llm import Backend, NullBackend, OllamaBackend, make_backend, probe
from .persona import Snapshot, build_prompt, sanitize

__all__ = [
    "Brain",
    "Backend",
    "NullBackend",
    "OllamaBackend",
    "Snapshot",
    "build_prompt",
    "make_backend",
    "probe",
    "sanitize",
]
