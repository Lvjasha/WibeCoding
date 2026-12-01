"""Движок записи: связывает захват экрана, звука и сборку итогового MP4.

Пауза вырезает интервал целиком: и кадры, и звук в это время не пишутся,
поэтому дорожки остаются синхронными, а файл остаётся одним сегментом.
"""

import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import QObject, QThread, Signal

import audio_capture
import window_capture
from config import DEFAULT_AUDIO_BITRATE, DEFAULT_FPS, DEFAULT_VIDEO_BITRATE
from video_writer import VideoWriter, finalize


class RecordingSession(QObject):
    """Одна сессия записи: запуск, пауза, остановка и сборка файла."""

    finished = Signal(str)          # путь к готовому MP4
    failed = Signal(str)            # текст ошибки
    audio_warnings = Signal(str)    # предупреждения по звуку (не фатальные)

    def __init__(self, region: dict, out_dir: str, fps: int = DEFAULT_FPS,
                 bitrate: str = DEFAULT_VIDEO_BITRATE,
                 audio_sources: Optional[List[dict]] = None,
                 audio_bitrate: str = DEFAULT_AUDIO_BITRATE,
                 filename_prefix: str = "recording",
                 follow_hwnd: int = 0):
        super().__init__()
        self.region = dict(region)
        self.out_dir = Path(out_dir)
        self.fps = int(fps)
        self.bitrate = bitrate
        self.audio_sources = list(audio_sources or [])
        self.audio_bitrate = audio_bitrate
        self.filename_prefix = filename_prefix
        # nonzero hwnd = записываем окно и следим за его перемещением
        self.follow_hwnd = int(follow_hwnd or 0)

        self._tmp: Optional[tempfile.TemporaryDirectory] = None
        self._video: Optional[VideoWriter] = None
        self._audio: Optional[audio_capture.AudioCapture] = None
        self._paused = False
        self._paused_total = 0.0
        self._paused_at: Optional[float] = None
        self._started_at: Optional[float] = None
        self._active = False
        self._worker: Optional[threading.Thread] = None

    # ------------------------------------------------------------------ state
    @property
    def active(self) -> bool:
        return self._active

    @property
    def paused(self) -> bool:
        return self._paused

    @property
    def frames(self) -> int:
        return self._video.frames if self._video else 0

    def elapsed(self) -> int:
        """Длительность записи в секундах без учёта пауз."""
        if self._started_at is None:
            return 0
        now = time.monotonic()
        base = now - self._started_at - self._paused_total
        if self._paused_at is not None:
            base -= now - self._paused_at
        return max(0, int(base))

    # ------------------------------------------------------------------ start
    def start(self) -> None:
        if self._active:
            return
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self._tmp = tempfile.TemporaryDirectory(prefix="screc_")
        video_tmp = str(Path(self._tmp.name) / "video.mp4")
        self._video = VideoWriter(self.region, video_tmp, self.fps, self.bitrate)
        self._video.start()

        if self.audio_sources:
            self._audio = audio_capture.AudioCapture(Path(self._tmp.name),
                                                     self.audio_sources)
            try:
                self._audio.start()
            except Exception as exc:
                self._audio = None
                self._video.stop()
                self._active = False
                raise RuntimeError(f"Не удалось начать запись звука: {exc}") from exc

        self._active = True
        self._paused = False
        self._paused_at = None
        self._paused_total = 0.0
        self._paused_at = None
        self._started_at = time.monotonic()

    # ------------------------------------------------------------------ pause
    def toggle_pause(self) -> bool:
        """True - пауза включена, False - запись продолжается."""
        if not self._active:
            return False
        if not self._paused:
            self._paused = True
            self._paused_at = time.monotonic()
        else:
            self._paused_total += time.monotonic() - self._paused_at
            self._paused_at = None
            self._paused = False
        if self._video:
            self._video.set_paused(self._paused)
        if self._audio:
            self._audio.set_paused(self._paused)
        return self._paused

    # ------------------------------------------------------- follow window
    def update_follow(self) -> bool:
        """Сдвигает регион за выбранным окном (если follow_hwd != 0)."""
        if not self._active or not self.follow_hwnd or not self._video:
            return False
        region = window_capture.window_region(self.follow_hwnd)
        if not region:
            return False
        return self._video.set_region(region)

    # ------------------------------------------------------------------ stop
    def stop(self) -> None:
        """Останавливает захват и запускает сборку MP4 в фоновом потоке."""
        if not self._active:
            return
        self._active = False
        wavs: List[str] = []
        video_tmp = None
        try:
            if self._video:
                video_tmp = self._video.out_path
                self._video.stop()
        finally:
            if self._audio:
                wavs = self._audio.stop()
                for msg in self._audio.errors:
                    self.audio_warnings.emit(msg)

        if not video_tmp or not Path(video_tmp).exists():
            self._cleanup()
            self.failed.emit("Видеофайл не создан: запись не удалась")
            return

        stamp = time.strftime("%Y-%m-%d_%H-%M-%S")
        out_path = str(self.out_dir / f"{self.filename_prefix}_{stamp}.mp4")
        tmp_dir = self._tmp

        def work():
            try:
                finalize(video_tmp, wavs, out_path, self.audio_bitrate)
                if not Path(out_path).exists() or Path(out_path).stat().st_size < 1024:
                    raise RuntimeError("Итоговый файл пуст или не создан")
                self.finished.emit(out_path)
            except Exception as exc:
                self.failed.emit(str(exc))
            finally:
                if tmp_dir is not None:
                    try:
                        tmp_dir.cleanup()
                    except Exception:
                        pass

        self._worker = threading.Thread(target=work, daemon=True)
        self._worker.start()

    def wait(self, timeout: float = 60.0) -> None:
        if self._worker is not None:
            self._worker.join(timeout)
        self._cleanup()

    def _cleanup(self) -> None:
        if self._tmp is not None:
            try:
                self._tmp.cleanup()
            except Exception:
                pass
            self._tmp = None
