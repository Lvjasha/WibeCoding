"""Проигрывание коротких WAV-звуков через QtMultimedia."""

from __future__ import annotations

import logging

from PySide6.QtCore import QUrl
from PySide6.QtMultimedia import QAudioDevice, QMediaDevices, QSoundEffect

from .config import SOUND_DIR
from .sounds import ensure_sounds

log = logging.getLogger(__name__)


def audio_devices() -> list[tuple[str, str]]:
    """Доступные устройства вывода: (id, описание).

    Пустой id означает «системное по умолчанию» и в список не попадает.
    """
    result: list[tuple[str, str]] = []
    for device in QMediaDevices.audioOutputs():
        try:
            ident = bytes(device.id().data()).decode("utf-8", "replace")
        except Exception:  # noqa: BLE001 - id бывает пустым у «заглушек»
            continue
        if not ident:
            continue
        result.append((ident, device.description()))
    return result


def find_device(device_id: str) -> QAudioDevice | None:
    if not device_id:
        return None
    for device in QMediaDevices.audioOutputs():
        try:
            ident = bytes(device.id().data()).decode("utf-8", "replace")
        except Exception:  # noqa: BLE001
            continue
        if ident == device_id:
            return device
    return None


class SoundPlayer:
    """Пул QSoundEffect: несколько экземпляров на звук, чтобы не обрывать себя."""

    def __init__(self, enabled: bool = True, volume: int = 70, device_id: str = "") -> None:
        self.enabled = enabled
        self._volume = volume
        self._device_id = device_id or ""
        self._files = ensure_sounds(SOUND_DIR)
        self._effects: dict[str, list[QSoundEffect]] = {}
        self._cursor: dict[str, int] = {}
        for name, path in self._files.items():
            pool = []
            for _ in range(3):
                effect = QSoundEffect()
                effect.setSource(QUrl.fromLocalFile(str(path)))
                effect.setVolume(self._level())
                self._apply_device(effect)
                pool.append(effect)
            self._effects[name] = pool
            self._cursor[name] = 0

    def _level(self, volume: int | None = None, boost: bool = False) -> float:
        """Итоговая громкость эффекта.

        Обычный звук масштабируется общей громкостью. Напоминания передают свой
        уровень и `boost`: он поднимает громкость до своего значения, но не
        отменяет общую — иначе ползунок «Громкость» на них не влиял бы вовсе.
        """
        base = max(0.0, min(1.0, self._volume / 100.0))
        if volume is None:
            return base * 0.85
        extra = max(0.0, min(1.0, int(volume) / 100.0))
        if boost:
            # Напоминание и стук важнее общей громкости: если общий ползунок
            # убавлен до 6 %, напоминание всё равно должно быть слышно.
            # Ослабляем лишь немного (до 60 %), чтобы ручка всё же что-то
            # делала, но не глушила сигнал.
            level = extra * (0.6 + 0.4 * base)
        else:
            level = base * extra
        return level * 0.85

    def _apply_device(self, effect: QSoundEffect) -> None:
        device = find_device(self._device_id)
        if device is not None:
            effect.setAudioDevice(device)

    def device(self) -> str:
        return self._device_id

    def set_device(self, device_id: str) -> None:
        """Переключает вывод на выбранное устройство; пустая строка — системное."""
        device_id = device_id or ""
        if device_id == self._device_id:
            return
        self._device_id = device_id
        if not device_id:
            fallback = QMediaDevices.defaultAudioOutput()
            for pool in self._effects.values():
                for effect in pool:
                    effect.setAudioDevice(fallback)
            return
        for pool in self._effects.values():
            for effect in pool:
                self._apply_device(effect)

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = enabled
        if not enabled:
            self.stop_all()

    def set_volume(self, volume: int) -> None:
        self._volume = max(0, min(100, int(volume)))
        for pool in self._effects.values():
            for effect in pool:
                effect.setVolume(self._level())

    def has(self, name: str) -> bool:
        return name in self._effects

    def play(self, name: str, volume: int | None = None, boost: bool = False) -> None:
        if not self.enabled:
            return
        pool = self._effects.get(name)
        if not pool:
            return
        index = self._cursor.get(name, 0) % len(pool)
        self._cursor[name] = index + 1
        effect = pool[index]
        effect.setVolume(self._level(volume, boost))
        if effect.isPlaying():
            effect.stop()
        effect.play()

    def stop_all(self) -> None:
        for pool in self._effects.values():
            for effect in pool:
                if effect.isPlaying():
                    effect.stop()
