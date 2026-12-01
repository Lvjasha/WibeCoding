"""Диктофон: запись голоса с микрофона в аудиофайл (m4a).

Использует тот же audio_capture, что и видеозапись: WAV пишется в temp, а при
остановке ffmpeg перекодирует его в AAC (.m4a) - компактно и открывается
везде. Отдельный от видео сценарий: без захвата экрана, только микрофон.
"""

import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import QObject, Signal

import audio_capture
from config import DEFAULT_AUDIO_BITRATE, get_ffmpeg_exe


class VoiceRecorder(QObject):
    """Одна сессия диктофона: старт, остановка и сборка файла в фоне."""

    finished = Signal(str)         # путь к готовому m4a
    failed = Signal(str)
    warnings = Signal(str)

    def __init__(self, out_dir: str, source: dict,
                 audio_bitrate: str = DEFAULT_AUDIO_BITRATE,
                 filename_prefix: str = "voice"):
        super().__init__()
        self.out_dir = Path(out_dir)
        self.source = dict(source)
        self.audio_bitrate = audio_bitrate
        self.filename_prefix = filename_prefix

        self._tmp: Optional[tempfile.TemporaryDirectory] = None
        self._capture: Optional[audio_capture.AudioCapture] = None
        self._started_at: Optional[float] = None
        self._active = False
        self._worker: Optional[threading.Thread] = None

    @property
    def active(self) -> bool:
        return self._active

    def elapsed(self) -> int:
        if self._started_at is None:
            return 0
        return max(0, int(time.monotonic() - self._started_at))

    def start(self) -> None:
        if self._active:
            return
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self._tmp = tempfile.TemporaryDirectory(prefix="voice_")
        self._capture = audio_capture.AudioCapture(
            Path(self._tmp.name), [self.source])
        try:
            self._capture.start()
        except Exception as exc:
            self._capture = None
            self._cleanup()
            raise RuntimeError(f"Не удалось начать запись микрофона: {exc}") from exc
        self._active = True
        self._started_at = time.monotonic()

    def stop(self) -> None:
        if not self._active:
            return
        self._active = False
        wavs: List[str] = []
        try:
            if self._capture:
                wavs = self._capture.stop()
                for msg in self._capture.errors:
                    self.warnings.emit(msg)
        finally:
            self._capture = None

        if not wavs:
            self._cleanup()
            self.failed.emit("Микрофон не записал ни секунды звука")
            return

        stamp = time.strftime("%Y-%m-%d_%H-%M-%S")
        out_path = str(self.out_dir / f"{self.filename_prefix}_{stamp}.m4a")
        tmp_dir = self._tmp

        def work():
            try:
                _encode_m4a(wavs[0], out_path, self.audio_bitrate)
                if not Path(out_path).exists() or Path(out_path).stat().st_size < 512:
                    raise RuntimeError("Файл диктофона пуст или не создан")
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

    def wait(self, timeout: float = 30.0) -> None:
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


def _encode_m4a(wav_path: str, out_path: str, audio_bitrate: str) -> None:
    """WAV -> AAC в контейнере m4a. Бросает RuntimeError с текстом ffmpeg."""
    cmd = [get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y",
           "-i", wav_path, "-c:a", "aac", "-b:a", audio_bitrate,
           "-movflags", "+faststart", out_path]
    proc = subprocess.run(cmd, capture_output=True)
    if proc.returncode != 0:
        msg = proc.stderr.decode("utf-8", "replace").strip()
        raise RuntimeError(msg or "ffmpeg завершился с ошибкой")
