"""Синтез и воспроизведение звуков питомца без внешних файлов."""

from __future__ import annotations

import logging
import math
import random
import struct
import wave
from pathlib import Path

from .config import SOUND_DIR

log = logging.getLogger(__name__)

RATE = 22050


def _envelope(i: int, total: int, attack: float = 0.02, release: float = 0.25) -> float:
    pos = i / max(1, total - 1)
    if pos < attack:
        return pos / attack
    if pos > 1 - release:
        return max(0.0, (1 - pos) / release)
    return 1.0


def _tone(freq_from: float, freq_to: float, dur: float, *, harmonics=(1.0, 0.35, 0.12),
          vibrato: float = 0.0, vibrato_rate: float = 6.0, noise: float = 0.0,
          volume: float = 0.5, attack: float = 0.02, release: float = 0.3) -> list[float]:
    total = max(1, int(RATE * dur))
    out: list[float] = []
    phase = 0.0
    rnd = random.Random(7)
    for i in range(total):
        pos = i / total
        freq = freq_from + (freq_to - freq_from) * pos
        if vibrato:
            freq *= 1.0 + vibrato * math.sin(2 * math.pi * vibrato_rate * pos)
        phase += 2 * math.pi * freq / RATE
        sample = sum(amp * math.sin(phase * (k + 1)) for k, amp in enumerate(harmonics))
        if noise:
            sample += noise * (rnd.random() * 2 - 1)
        out.append(sample * volume * _envelope(i, total, attack, release))
    return out


def _silence(dur: float) -> list[float]:
    return [0.0] * int(RATE * dur)


def _mix(*tracks: list[float]) -> list[float]:
    length = max((len(t) for t in tracks), default=0)
    out = [0.0] * length
    for track in tracks:
        for i, value in enumerate(track):
            out[i] += value
    peak = max((abs(v) for v in out), default=1.0) or 1.0
    scale = 0.9 / peak if peak > 0.9 else 1.0
    return [v * scale for v in out]


def _write(path: Path, samples: list[float]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    frames = bytearray()
    for value in samples:
        clipped = max(-1.0, min(1.0, value))
        frames += struct.pack("<h", int(clipped * 32767))
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(RATE)
        handle.writeframes(bytes(frames))


# --- отдельные звуки ---------------------------------------------------------

def _meow() -> list[float]:
    a = _tone(760, 470, 0.28, harmonics=(1.0, 0.5, 0.28, 0.1), vibrato=0.02,
              vibrato_rate=9, volume=0.45, attack=0.06, release=0.45)
    b = _tone(520, 640, 0.24, harmonics=(1.0, 0.42, 0.2), vibrato=0.03,
              vibrato_rate=11, volume=0.4, attack=0.1, release=0.55)
    return _mix(a, _silence(0.02) + b)


def _purr() -> list[float]:
    total = int(RATE * 0.9)
    out = []
    for i in range(total):
        pos = i / total
        base = math.sin(2 * math.pi * 46 * pos) * 0.5 + 0.5
        carrier = math.sin(2 * math.pi * 120 * pos) * 0.4
        trem = 0.55 + 0.45 * math.sin(2 * math.pi * 26 * pos)
        out.append((carrier + 0.25 * math.sin(2 * math.pi * 240 * pos)) * trem * base * 0.5)
    return out


def _bark() -> list[float]:
    burst = _tone(420, 240, 0.11, harmonics=(1.0, 0.6, 0.3), noise=0.35, volume=0.6,
                  attack=0.005, release=0.6)
    return _mix(burst, _silence(0.05) + [v * 0.7 for v in burst])


def _growl() -> list[float]:
    total = int(RATE * 0.75)
    out = []
    rnd = random.Random(11)
    for i in range(total):
        pos = i / total
        f = 96 + 18 * math.sin(2 * math.pi * 7 * pos)
        sample = math.sin(2 * math.pi * f * pos) + 0.5 * math.sin(2 * math.pi * f * 2 * pos)
        rough = 1.0 + 0.35 * math.sin(2 * math.pi * 33 * pos) + 0.1 * (rnd.random() - 0.5)
        out.append(sample * rough * 0.35 * _envelope(i, total, 0.08, 0.4))
    return out


def _croak() -> list[float]:
    """Кваканье лягушки — низкий «ква-ква» с модуляцией."""
    a = _tone(220, 160, 0.15, harmonics=(1.0, 0.5, 0.2), vibrato=0.08,
              vibrato_rate=12, volume=0.5, attack=0.01, release=0.5)
    b = _tone(240, 180, 0.12, harmonics=(1.0, 0.4, 0.15), vibrato=0.06,
              vibrato_rate=10, volume=0.45, attack=0.01, release=0.45)
    return _mix(a, _silence(0.08) + b)


def _roar() -> list[float]:
    """Рёв льва — низкий, мощный, с шероховатостью."""
    total = int(RATE * 0.9)
    out = []
    rnd = random.Random(12)
    for i in range(total):
        pos = i / total
        f = 85 + 25 * math.sin(2 * math.pi * 5 * pos)
        sample = math.sin(2 * math.pi * f * pos) + 0.6 * math.sin(2 * math.pi * f * 2 * pos) + 0.3 * math.sin(2 * math.pi * f * 3 * pos)
        rough = 1.0 + 0.4 * math.sin(2 * math.pi * 28 * pos) + 0.15 * (rnd.random() - 0.5)
        out.append(sample * rough * 0.3 * _envelope(i, total, 0.06, 0.5))
    return out


def _chirp() -> list[float]:
    return _tone(980, 1480, 0.16, harmonics=(1.0, 0.3), volume=0.4, attack=0.05, release=0.5)


def _eat() -> list[float]:
    rnd = random.Random(3)
    out: list[float] = []
    for _ in range(3):
        chunk = int(RATE * 0.07)
        for i in range(chunk):
            decay = 1 - i / chunk
            out.append((rnd.random() * 2 - 1) * 0.45 * decay * decay)
        out += _silence(0.07)
    return out


def _play() -> list[float]:
    notes = [660, 880, 1100]
    out: list[float] = []
    for freq in notes:
        out += _tone(freq, freq * 1.02, 0.1, harmonics=(1.0, 0.3), volume=0.35,
                     attack=0.02, release=0.5)
    return out


def _levelup() -> list[float]:
    notes = [523, 659, 784, 1046]
    out: list[float] = []
    for freq in notes:
        out += _tone(freq, freq, 0.13, harmonics=(1.0, 0.4, 0.15), volume=0.4,
                     attack=0.01, release=0.4)
    return out


def _knock() -> list[float]:
    """Один удар по стеклу.

    Раньше в файле было три удара подряд с паузой 0.18 с — они сливались в
    один шум, и «тройной стук» было не отличить от одиночного. Теперь один
    удар на файл, а ритм задаёт движок (KNOCK_ROUNDS × KNOCK_GAP).

    Длительность около 0.45 с: слишком короткий щелчок (0.16 с) ухо читает
    как тихий, даже когда пик заполнен целиком — не хватает звонкого хвоста.
    """
    rnd = random.Random(5)
    total = int(RATE * 0.30)
    out: list[float] = []
    for i in range(total):
        t = i / RATE
        click = (rnd.random() * 2 - 1) * math.exp(-t * 220.0) * 0.55
        body = math.sin(2 * math.pi * (300 - 90 * t) * t) * math.exp(-t * 9.0) * 0.75
        ring1 = math.sin(2 * math.pi * 1180 * t) * math.exp(-t * 7.0) * 0.30
        ring2 = math.sin(2 * math.pi * 1760 * t) * math.exp(-t * 9.1) * 0.165
        thump = math.sin(2 * math.pi * (120 - 30 * t) * t) * math.exp(-t * 4.0) * 0.55
        out.append(click + body + ring1 + ring2 + thump)
    # Нормируем по пику, а не по длине: энергия удара (RMS) должна быть не
    # ниже, чем у сигнала напоминания, иначе он читается как «тихий».
    peak = max((abs(v) for v in out), default=1.0) or 1.0
    return [v * 0.97 / peak for v in out]


def _alert() -> list[float]:
    beep = _tone(880, 880, 0.12, harmonics=(1.0, 0.25), volume=0.4, attack=0.01, release=0.35)
    return _mix(beep, _silence(0.1) + beep, _silence(0.32) + beep)


def _wash() -> list[float]:
    rnd = random.Random(9)
    length = int(RATE * 0.7)
    out = []
    for i in range(length):
        pos = i / length
        band = (rnd.random() * 2 - 1) * (0.4 + 0.3 * math.sin(2 * math.pi * 3 * pos))
        out.append(band * 0.35 * math.sin(math.pi * pos))
    return out


def _sad() -> list[float]:
    return _tone(520, 340, 0.55, harmonics=(1.0, 0.4, 0.2), vibrato=0.02, volume=0.35,
                 attack=0.08, release=0.5)


def _happy() -> list[float]:
    return _tone(700, 1050, 0.22, harmonics=(1.0, 0.35), volume=0.35, attack=0.03, release=0.5)


RECIPES = {
    "meow": _meow,
    "purr": _purr,
    "bark": _bark,
    "growl": _growl,
    "croak": _croak,
    "roar": _roar,
    "chirp": _chirp,
    "eat": _eat,
    "play": _play,
    "levelup": _levelup,
    "knock": _knock,
    "alert": _alert,
    "wash": _wash,
    "sad": _sad,
    "happy": _happy,
}


# Версия рецептов: меняется при правке звука, чтобы старые WAV на диске
# перегенерировались. Иначе файл с тем же именем остаётся навсегда — проверка
# «существует и не пустой» его не замечает.
RECIPE_VERSION = 3


def ensure_sounds(directory: Path | None = None) -> dict[str, Path]:
    """Генерирует WAV-файлы при первом запуске и возвращает пути."""
    target = Path(directory or SOUND_DIR)
    target.mkdir(parents=True, exist_ok=True)
    stamp = target / ".version"
    try:
        fresh = stamp.read_text(encoding="utf-8").strip() == str(RECIPE_VERSION)
    except OSError:
        fresh = False
    paths: dict[str, Path] = {}
    for name, recipe in RECIPES.items():
        path = target / f"{name}.wav"
        if not fresh or not path.exists() or path.stat().st_size < 1000:
            try:
                _write(path, recipe())
            except OSError:
                log.exception("Не удалось создать звук %s", name)
                continue
        paths[name] = path
    try:
        stamp.write_text(str(RECIPE_VERSION), encoding="utf-8")
    except OSError:
        pass
    return paths
