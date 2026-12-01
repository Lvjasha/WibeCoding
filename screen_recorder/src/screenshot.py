"""Мгновенные снимки экрана: весь экран, выбранная область или окно."""

from datetime import datetime
from pathlib import Path
from typing import Optional

import mss
from PIL import Image


def _mss_region(region: dict) -> dict:
    """mss понимает только left/top/width/height, остальные ключи отбрасываем."""
    return {"left": int(region["left"]), "top": int(region["top"]),
            "width": int(region["width"]), "height": int(region["height"])}


def grab_region(region: dict) -> Image.Image:
    """Возвращает PIL-изображение указанной области экрана."""
    with mss.mss() as sct:
        shot = sct.grab(_mss_region(region))
        return Image.frombytes("RGB", shot.size, shot.rgb)


def monitors() -> list:
    """Список мониторов [{left, top, width, height}] (первый - весь виртуальный стол)."""
    with mss.mss() as sct:
        return [dict(m) for m in sct.monitors]


def full_screen_region(monitor_index: int = 1) -> dict:
    with mss.mss() as sct:
        index = monitor_index if 0 < monitor_index < len(sct.monitors) else 1
        return dict(sct.monitors[index])


def build_path(folder: str, prefix: str = "screenshot", ext: str = "png") -> str:
    """Уникальное имя файла снимка с меткой времени (ms для серии подряд)."""
    out = Path(folder)
    out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S") + f"_{datetime.now().microsecond // 1000:03d}"
    return str(out / f"{prefix}_{stamp}.{ext}")


def save(region: Optional[dict], folder: str, prefix: str = "screenshot") -> str:
    """Снимок области (или всего экрана) в PNG. Возвращает путь к файлу."""
    if region is None:
        region = full_screen_region()
    image = grab_region(region)
    path = build_path(folder, prefix)
    image.save(path)
    return path
