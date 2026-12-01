"""Точка входа ScreenRecorder."""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QMessageBox

from config import APP_NAME, APP_VERSION, get_ffmpeg_exe
from main_window import STYLE, MainWindow, make_icon


def main() -> int:
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    app.setFont(QFont("Segoe UI", 10))
    app.setWindowIcon(make_icon())
    app.setQuitOnLastWindowClosed(False)

    try:
        Path(get_ffmpeg_exe())
    except Exception as exc:
        QMessageBox.critical(
            None, "Отсутствует ffmpeg",
            "Для записи видео нужен ffmpeg. Ошибка: " + str(exc))
        return 1

    win = MainWindow()
    if "--minimized" in sys.argv:
        win.showMinimized()
    else:
        win.show()

    if "--selftest" in sys.argv:
        return _selftest(app, win)

    return app.exec()


def _selftest(app, win) -> int:
    """Неинтерактивная проверка собранного exe: GUI, ffmpeg, захват экрана."""
    import tempfile

    from record_engine import RecordingSession

    log_path = Path(sys.executable).resolve().parent / "selftest.log"

    def log(msg):
        print(msg, flush=True)
        try:
            with log_path.open("a", encoding="utf-8") as fh:
                fh.write(msg + "\n")
        except Exception:
            pass

    try:
        log_path.unlink()
    except Exception:
        pass

    ffmpeg = get_ffmpeg_exe()
    log("[selftest] ffmpeg: " + ffmpeg)
    log("[selftest] ffmpeg exists: " + str(Path(ffmpeg).exists()))

    result = {}
    session = RecordingSession(
        region={"left": 0, "top": 0, "width": 640, "height": 360},
        out_dir=tempfile.mkdtemp(prefix="sr_selftest_"),
        fps=15, bitrate="2M", audio_sources=[],
    )
    session.finished.connect(lambda path: result.update(path=path))
    session.failed.connect(lambda msg: result.update(error=msg))
    try:
        session.start()
    except Exception as exc:
        log("[selftest] FAIL start: " + str(exc))
        return 2

    timer = QTimer()
    timer.setInterval(200)
    state = {"n": 0}

    def tick():
        state["n"] += 1
        if state["n"] >= 13 and not result and not session.active:
            pass
        if state["n"] == 13:
            session.stop()
        if result:
            timer.stop()
            win.close()
            app.quit()

    timer.timeout.connect(tick)
    timer.start()

    # Жёсткий watchdog: selftest не должен зависать никогда, даже если
    # какая-то подсистема не ответит (окно без консоли показать нельзя).
    watchdog = QTimer()
    watchdog.setSingleShot(True)
    watchdog.timeout.connect(lambda: (log("[selftest] FAIL: timeout"),
                                      os._exit(9)))
    watchdog.start(60000)

    app.exec()

    if "error" in result:
        log("[selftest] FAIL: " + result["error"])
        return 3
    path = result.get("path", "")
    size = Path(path).stat().st_size if Path(path).exists() else 0
    log("[selftest] recorded: " + path + " (" + str(size) + " bytes)")
    if size < 1024:
        log("[selftest] FAIL: файл слишком маленький")
        return 4
    log("[selftest] OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
