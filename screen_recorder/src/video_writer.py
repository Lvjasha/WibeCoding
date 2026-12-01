"""Запись видео через ffmpeg.

Двухстадийная схема:
  1. Во время записи ffmpeg принимает сырые RGB-кадры из stdin и пишет
     беззвучный H.264-файл во временную папку.
  2. После остановки ffmpeg склеивает это видео с записанными WAV-дорожками
     (видео копируется без перекодирования, звук -> AAC).

Так не приходится синхронизировать несколько pipe у одного процесса, что на
Windows часто приводит к зависанию.
"""

import subprocess
import threading
import time
from pathlib import Path
from typing import List, Optional

import mss
import numpy as np

from config import (
    DEFAULT_AUDIO_BITRATE, DEFAULT_FPS, DEFAULT_VIDEO_BITRATE, get_ffmpeg_exe,
)

AUDIO_RATE = 48000


def even(value: int) -> int:
    """H.264 + yuv420p требует чётных размеров кадра."""
    return value - value % 2


class VideoWriter:
    """Пишет кадры выбранной области экрана в H.264-видеофайл."""

    def __init__(self, region: dict, out_path: str, fps: int = DEFAULT_FPS,
                 bitrate: str = DEFAULT_VIDEO_BITRATE):
        self.region = dict(region)
        self.region["width"] = even(int(region["width"]))
        self.region["height"] = even(int(region["height"]))
        self.out_path = out_path
        self.fps = max(1, int(fps))
        self.bitrate = bitrate

        self._proc: Optional[subprocess.Popen] = None
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._paused = threading.Event()
        self._error: Optional[str] = None
        self._frames = 0

    @property
    def error(self) -> Optional[str]:
        return self._error

    @property
    def frames(self) -> int:
        return self._frames

    @property
    def size(self):
        return self.region["width"], self.region["height"]

    # ------------------------------------------------------------------ API
    def start(self) -> None:
        cmd = [
            get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y",
            "-f", "rawvideo", "-pix_fmt", "rgb24",
            "-s", f"{self.region['width']}x{self.region['height']}",
            "-framerate", str(self.fps),
            "-i", "pipe:0",
            "-an",
            "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
            "-b:v", self.bitrate, "-movflags", "+faststart",
            self.out_path,
        ]
        self._proc = subprocess.Popen(
            cmd, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        self._stop.clear()
        self._paused.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def set_paused(self, paused: bool) -> None:
        """Пауза: кадры перестают подаваться, интервал просто не пишется."""
        if paused:
            self._paused.set()
        else:
            self._paused.clear()

    def set_region(self, region: dict) -> bool:
        """Сдвигает область (для записи окна) без пересборки кодировщика.

        Размер кадра менять нельзя: ffmpeg пишет поток с фиксированным -s,
        поэтому при ресайзе окна регион остаётся прежним, а вот координаты
        обновляются freely. Возвращает True, если регион действительно сменился.
        """
        width, height = even(int(region["width"])), even(int(region["height"]))
        if (width, height) != (self.region["width"], self.region["height"]):
            return False
        new = {"left": int(region["left"]), "top": int(region["top"]),
               "width": width, "height": height}
        if new == self.region:
            return False
        self.region = new
        return True

    def stop(self) -> None:
        """Останавливает захват, дожидается финализации файла ffmpeg."""
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None
        if self._proc is None:
            return
        try:
            self._proc.stdin.close()
        except Exception:
            pass
        try:
            self._proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            self._proc.kill()
        stderr = self._proc.stderr.read().decode("utf-8", "replace").strip()
        if stderr:
            self._error = stderr
        self._proc = None

    # ------------------------------------------------------------- internals
    def _loop(self) -> None:
        """Захватывает кадры строго по таймеру fps и отдаёт их в ffmpeg."""
        interval = 1.0 / self.fps
        next_deadline = time.monotonic()
        with mss.mss() as sct:
            while not self._stop.is_set():
                if self._paused.is_set():
                    time.sleep(0.05)
                    next_deadline = time.monotonic()
                    continue
                try:
                    shot = sct.grab(self.region)
                except Exception as exc:
                    self._error = str(exc)
                    break
                frame = np.asarray(shot, dtype=np.uint8)[:, :, :3]
                try:
                    self._proc.stdin.write(frame.tobytes())
                except (BrokenPipeError, ValueError) as exc:
                    self._error = str(exc)
                    break
                self._frames += 1
                next_deadline += interval
                sleep = next_deadline - time.monotonic()
                if sleep > 0:
                    time.sleep(sleep)
                else:
                    next_deadline = time.monotonic()


def build_audio_filter(count: int) -> str:
    """resample всех дорожек -> стерео 48 kHz и их смешивание.

    Input 0 - это видео, поэтому audio input i имеет индекс i + 1.
    """
    per_input = [
        f"[{i + 1}:a]aresample={AUDIO_RATE}:async=1,aformat=channel_layouts=stereo[a{i}]"
        for i in range(count)
    ]
    if count == 1:
        return ";".join(per_input) + ";[a0]alimiter=limit=0.95[outa]"
    labels = "".join(f"[a{i}]" for i in range(count))
    return (";".join(per_input)
            + f";{labels}amix=inputs={count}:duration=longest:dropout_transition=0:normalize=0,"
              "alimiter=limit=0.95[outa]")


def finalize(video_path: str, wav_paths: List[str], out_path: str,
             audio_bitrate: str = DEFAULT_AUDIO_BITRATE) -> None:
    """Собирает итоговый MP4: видео без перекодирования + дорожки звука.

    Бросает RuntimeError с текстом ffmpeg, если сборка не удалась.
    """
    ffmpeg = get_ffmpeg_exe()
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", video_path]
    for wav in wav_paths:
        cmd += ["-i", wav]

    if wav_paths:
        n = len(wav_paths)
        cmd += ["-filter_complex", build_audio_filter(n), "-map", "0:v",
                "-map", "[outa]", "-c:v", "copy", "-c:a", "aac",
                "-b:a", audio_bitrate, "-movflags", "+faststart", "-shortest"]
    else:
        cmd += ["-c", "copy", "-movflags", "+faststart"]
    cmd.append(out_path)

    proc = subprocess.run(cmd, capture_output=True)
    if proc.returncode == 0:
        return
    msg = proc.stderr.decode("utf-8", "replace").strip()

    # Аудиодорожка могла оказаться нечитаемой - сохраняем хотя бы видео.
    if wav_paths:
        retry = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                 "-i", video_path, "-c", "copy", "-movflags", "+faststart",
                 out_path]
        if subprocess.run(retry, capture_output=True).returncode == 0                 and Path(out_path).exists():
            return
    raise RuntimeError(msg or "ffmpeg завершился с ошибкой")
