"""Захват звука Windows: системный звук (WASAPI Loopback) и микрофон.

Особенность WASAPI Loopback: в полной тишине драйвер не отдаёт данные,
поэтому блокирующее read() зависает, а callback вообще не вызывается.
Решение - clock-driven запись:

  * callback только складывает пришедшие буферы в очередь;
  * отдельный поток-писец знает, сколько кадров ДОЛЖНО быть записано к
    текущему моменту (по часам), и дозаполняет недостающее тишиной.

Благодаря этому длительность WAV всегда равна длительности видео, а пауза
(остановка часов) вырезает интервал из обеих дорожек одинаково.
"""

import threading
import time
import wave
from collections import deque
from pathlib import Path
from typing import List, Optional

import numpy as np
import pyaudiowpatch as pa

SYSTEM = "system"
MIC = "mic"
BLOCK = 1024
MAX_QUEUED_BLOCKS = 64


def list_sources() -> List[dict]:
    """Доступные источники звука: kind == SYSTEM (loopback) или MIC."""
    result: List[dict] = []
    p: Optional[pa.PyAudio] = None
    try:
        p = pa.PyAudio()
        try:
            for dev in p.get_loopback_device_info_generator():
                result.append({
                    "id": int(dev["index"]),
                    "name": dev["name"],
                    "kind": SYSTEM,
                    "rate": int(dev["defaultSampleRate"]),
                    "channels": max(1, int(dev["maxInputChannels"])),
                })
        except Exception:
            pass
        for i in range(p.get_device_count()):
            try:
                dev = p.get_device_info_by_index(i)
            except Exception:
                continue
            if dev["maxInputChannels"] > 0 and not dev.get("isLoopbackDevice"):
                result.append({
                    "id": i,
                    "name": dev["name"],
                    "kind": MIC,
                    "rate": int(dev["defaultSampleRate"]),
                    "channels": max(1, int(dev["maxInputChannels"])),
                })
    finally:
        if p is not None:
            try:
                p.terminate()
            except Exception:
                pass
    return result


class _SourceWriter:
    """Один источник звука -> свой WAV. Часы и дозаполнение тишиной."""

    def __init__(self, pa_obj: pa.PyAudio, source: dict, wav_path: str):
        self.source = source
        self.wav_path = wav_path
        self.error: Optional[str] = None
        self._pa = pa_obj
        self._stop = threading.Event()
        self._paused = threading.Event()
        self._stream = None
        self._writer: Optional[threading.Thread] = None
        self._wav: Optional[wave.Wave_write] = None
        self._q: deque = deque()
        self._lock = threading.Lock()
        self._format = pa.paInt16
        self._channels = 2
        self._rate = 48000
        self._written = 0          # кадров уже в файле
        self._target_at = 0.0      # по часам: сколько кадров должно быть записано

    # ------------------------------------------------------------------ open
    def open(self) -> bool:
        idx = int(self.source["id"])
        self._rate = int(self.source.get("rate", 48000)) or 48000
        self._channels = int(self.source.get("channels", 2)) or 2
        for fmt in (pa.paInt16, pa.paFloat32):
            try:
                self._stream = self._pa.open(
                    format=fmt, channels=self._channels, rate=self._rate,
                    input=True, input_device_index=idx, frames_per_buffer=BLOCK,
                    stream_callback=self._callback,
                )
                self._format = fmt
                return True
            except Exception as exc:
                self.error = str(exc)
        return False

    def _callback(self, in_data, frame_count, time_info, status):
        """Только складываем данные в очередь - быстро, без дисковых операций."""
        if in_data:
            with self._lock:
                if len(self._q) < MAX_QUEUED_BLOCKS:
                    self._q.append(in_data)
        return (None, pa.paContinue)

    # ----------------------------------------------------------------- start
    def start(self) -> None:
        self._wav = wave.open(self.wav_path, "wb")
        self._wav.setnchannels(self._channels)
        self._wav.setsampwidth(2)
        self._wav.setframerate(self._rate)
        self._written = 0
        self._target_at = time.monotonic()
        self._stream.start_stream()
        self._writer = threading.Thread(target=self._pump, daemon=True)
        self._writer.start()

    def _pump(self) -> None:
        """Пишет кадры по часам: данные из очереди, недобор - тишиной."""
        silence = bytes(BLOCK * self._channels * 2)
        while not self._stop.is_set():
            if self._paused.is_set():
                # Пауза вырезает интервал: переставляем часы и забываем очередь.
                self._target_at = time.monotonic()
                with self._lock:
                    self._q.clear()
                time.sleep(0.05)
                continue
            needed = int((time.monotonic() - self._target_at) * self._rate)
            if needed <= self._written:
                time.sleep(0.01)
                continue
            with self._lock:
                raw = self._q.popleft() if self._q else None
            if raw is None:
                raw = silence
            elif self._format == pa.paFloat32:
                raw = self._to_int16(raw)
            try:
                self._wav.writeframes(raw)
            except Exception as exc:
                self.error = self.error or str(exc)
                break
            self._written += len(raw) // (self._channels * 2)

    @staticmethod
    def _to_int16(raw: bytes) -> bytes:
        data = np.frombuffer(raw, dtype=np.float32)
        return (np.clip(data, -1.0, 1.0) * 32767).astype("<i2").tobytes()
    # ----------------------------------------------------------------- close
    def set_paused(self, paused: bool) -> None:
        if paused:
            self._paused.set()
        else:
            self._paused.clear()

    def close(self) -> float:
        """Останавливает писец и поток, закрывает WAV. Длительность в секундах."""
        self._stop.set()
        if self._writer is not None:
            self._writer.join(timeout=3)
            self._writer = None
        for closer in (
            lambda: self._stream and self._stream.stop_stream(),
            lambda: self._stream and self._stream.close(),
            lambda: self._wav and self._wav.close(),
        ):
            try:
                closer()
            except Exception:
                pass
        self._stream = None
        self._wav = None
        return self._written / float(self._rate) if self._rate else 0.0


class AudioCapture:
    """Управляет набором источников звука во время записи экрана."""

    def __init__(self, tmp_dir: Path, sources: List[dict]):
        self.tmp_dir = Path(tmp_dir)
        self.sources = list(sources)
        self.errors: List[str] = []
        self._pa: Optional[pa.PyAudio] = None
        self._writers: List[_SourceWriter] = []

    def start(self) -> None:
        if not self.sources:
            return
        self._pa = pa.PyAudio()
        opened: List[_SourceWriter] = []
        for i, src in enumerate(self.sources):
            writer = _SourceWriter(self._pa, src, str(self.tmp_dir / f"audio_{i}.wav"))
            if writer.open():
                writer.start()
                opened.append(writer)
            else:
                self.errors.append(f"{src['name']}: {writer.error}")
        if not opened:
            try:
                self._pa.terminate()
            except Exception:
                pass
            self._pa = None
            raise RuntimeError(
                "Не удалось открыть аудиопоток: " + "; ".join(self.errors))
        self._writers = opened

    def set_paused(self, paused: bool) -> None:
        for w in self._writers:
            w.set_paused(paused)

    def stop(self) -> List[str]:
        """Останавливает всё; возвращает пути к готовым WAV (только непустые)."""
        paths: List[str] = []
        for w in self._writers:
            try:
                duration = w.close()
            except Exception as exc:
                self.errors.append(f"{w.source['name']}: {exc}")
                duration = 0.0
            if w.error:
                self.errors.append(f"{w.source['name']}: {w.error}")
            if duration > 0.05 and Path(w.wav_path).exists():
                paths.append(w.wav_path)
        self._writers.clear()
        if self._pa is not None:
            try:
                self._pa.terminate()
            except Exception:
                pass
            self._pa = None
        return paths
