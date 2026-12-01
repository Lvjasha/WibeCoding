"""Список открытых окон Windows и их геометрия (Win32 API через ctypes).

Координаты GetWindowRect совпадают с физическими пикселями mss, потому что
Qt-процесс объявлен per-monitor DPI aware: и Win32, и mss оперируют одними и
теми же физическими пикселями.
"""

import ctypes
import os
from ctypes import wintypes
from typing import List, Optional

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
gdi32 = ctypes.windll.gdi32

# Без restypes/argtypes ctypes возвращает c_int и передаёт аргументы как
# 32-бит int: на x64 HWND/HDC/указатели обрезаются, и вызовы падают или
# сравнивают неверно.
HWND_T, DC_T = wintypes.HWND, wintypes.HDC
gdi32.GetDIBits.argtypes = [DC_T, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT,
                            ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
gdi32.GetDIBits.restype = ctypes.c_int
gdi32.SelectObject.argtypes = [DC_T, wintypes.HGDIOBJ]
gdi32.SelectObject.restype = wintypes.HGDIOBJ
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
gdi32.DeleteObject.restype = wintypes.BOOL
gdi32.DeleteDC.argtypes = [DC_T]
gdi32.DeleteDC.restype = wintypes.BOOL
gdi32.BitBlt.argtypes = [DC_T, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                         ctypes.c_int, DC_T, ctypes.c_int, ctypes.c_int,
                         wintypes.DWORD]
gdi32.BitBlt.restype = wintypes.BOOL
gdi32.CreateCompatibleDC.argtypes = [DC_T]
gdi32.CreateCompatibleDC.restype = DC_T
gdi32.CreateCompatibleBitmap.argtypes = [DC_T, ctypes.c_int, ctypes.c_int]
gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
user32.GetDC.argtypes = [HWND_T]
user32.GetDC.restype = DC_T
user32.GetWindowDC.argtypes = [HWND_T]
user32.GetWindowDC.restype = DC_T
user32.ReleaseDC.argtypes = [HWND_T, DC_T]
user32.ReleaseDC.restype = ctypes.c_int
user32.ReleaseDC.argtypes = [HWND_T, DC_T]
user32.ReleaseDC.restype = ctypes.c_int
user32.PrintWindow.argtypes = [HWND_T, DC_T, wintypes.UINT]
user32.PrintWindow.restype = wintypes.BOOL
user32.WindowFromPoint.argtypes = [wintypes.POINT]
user32.WindowFromPoint.restype = HWND_T
user32.GetAncestor.argtypes = [HWND_T, wintypes.UINT]
user32.GetAncestor.restype = HWND_T
user32.GetDesktopWindow.restype = HWND_T
user32.GetWindow.restype = HWND_T

GW_OWNER = 4
GA_ROOTOWNER = 3
SW_SHOWMINIMIZED = 2

WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000

_MIN_SIZE = 50


def _own_pid() -> int:
    return os.getpid()


def _window_pid(hwnd: int) -> int:
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value)


def _window_text(hwnd: int) -> str:
    length = user32.GetWindowTextLengthW(hwnd)
    if not length:
        return ""
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value or ""


def _class_name(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value or ""


def _ex_styles(hwnd: int) -> int:
    # GWL_EXSTYLE = -20; GetWindowLongW возвращает LONG (знаковый).
    return user32.GetWindowLongW(hwnd, -20) & 0xFFFFFFFF


def window_rect(hwnd: int) -> Optional[dict]:
    """Физические пиксели окна: {left, top, width, height} или None."""
    rect = wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return None
    width, height = rect.right - rect.left, rect.bottom - rect.top
    if width <= 0 or height <= 0:
        return None
    return {"left": rect.left, "top": rect.top, "width": width, "height": height}


def is_minimized(hwnd: int) -> bool:
    return bool(user32.IsIconic(wintypes.HWND(int(hwnd))))


def is_recordable(hwnd: int) -> bool:
    """Видимое приложенное окно достаточного размера, не служебное и не наше."""
    if not user32.IsWindowVisible(hwnd):
        return False
    if _window_pid(hwnd) == _own_pid():
        return False
    ex = _ex_styles(hwnd)
    if ex & WS_EX_TOOLWINDOW and not ex & WS_EX_APPWINDOW:
        return False
    root = user32.GetAncestor(hwnd, GA_ROOTOWNER)
    if root != hwnd:
        return False
    if not _window_text(hwnd):
        return False
    if _class_name(hwnd) in ("Progman", "WorkerW", "Shell_TrayWnd",
                             "Windows.UI.Core.CoreWindow",
                             "NotifyIconOverflowWindow",
                             "TopLevelWindowForOverflowXamlIsland"):
        return False
    # Свёрнутое окно в галерее показывать можно: регион у него появится после
    # восстановления, а миниатюру PrintWindow отдаёт по кэшированному кадру.
    if is_minimized(hwnd):
        return True
    rect = window_rect(hwnd)
    if not rect or rect["width"] < _MIN_SIZE or rect["height"] < _MIN_SIZE:
        return False
    return True


def virtual_desktop() -> dict:
    """Границы виртуального стола в физических пикселях."""
    SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN = 76, 77
    SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN = 78, 79
    left = user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
    top = user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
    width = user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)
    height = user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)
    return {"left": left, "top": top, "width": width, "height": height}


def _clamp_to_desktop(rect: dict) -> Optional[dict]:
    """Обрезает окно по виртуальному столу: mss не умеет читать за его краем,
    а свёрнутое/уведённое за экран окно даёт невалидный регион."""
    desk = virtual_desktop()
    left = max(rect["left"], desk["left"])
    top = max(rect["top"], desk["top"])
    right = min(rect["left"] + rect["width"], desk["left"] + desk["width"])
    bottom = min(rect["top"] + rect["height"], desk["top"] + desk["height"])
    width, height = right - left, bottom - top
    if width < _MIN_SIZE or height < _MIN_SIZE:
        return None
    return {"left": left, "top": top, "width": width, "height": height}


def window_region(hwnd: int) -> Optional[dict]:
    """Видимая на столе часть окна - готовый регион для mss."""
    rect = window_rect(int(hwnd))
    return _clamp_to_desktop(rect) if rect else None


class _WINDOWPLACEMENT(ctypes.Structure):
    _fields_ = [("length", wintypes.UINT), ("flags", wintypes.UINT),
                ("showCmd", wintypes.UINT),
                ("ptMinPosition", wintypes.POINT),
                ("ptMaxPosition", wintypes.POINT),
                ("rcNormalPosition", wintypes.RECT)]


def normal_region(hwnd: int) -> Optional[dict]:
    """Геометрия окна в восстановленном состоянии.

    Для свёрнутого окна GetWindowRect отдаёт координаты ярлыка на столе
    (~160x28), поэтому регион такого окна берём из rcNormalPosition: он
    совпадёт с реальным окном сразу после ShowWindow(SW_RESTORE).
    """
    if not is_minimized(hwnd):
        return window_region(hwnd)
    pl = _WINDOWPLACEMENT()
    pl.length = ctypes.sizeof(_WINDOWPLACEMENT)
    if not user32.GetWindowPlacement(wintypes.HWND(int(hwnd)),
                                     ctypes.byref(pl)):
        return None
    r = pl.rcNormalPosition
    rect = {"left": r.left, "top": r.top,
            "width": r.right - r.left, "height": r.bottom - r.top}
    return _clamp_to_desktop(rect)


def list_windows() -> List[dict]:
    """Открытые приложения: [{hwnd, title, class, region, minimized}].

    Обход идёт EnumWindows сверху вниз по Z-порядку, поэтому порядок списка
    совпадает с тем, что пользователь видит на столе. Свёрнутые окна остаются
    в списке (region у них появляется только после восстановления) - галерея
    показывает их миниатюру и поднимает окно по клику.
    """
    result: List[dict] = []
    seen = set()

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def _enum(hwnd, _lparam):
        if hwnd in seen or not is_recordable(hwnd):
            return True
        seen.add(hwnd)
        minimized = is_minimized(hwnd)
        result.append({
            "hwnd": int(hwnd),
            "title": _window_text(hwnd),
            "class": _class_name(hwnd),
            "minimized": minimized,
            "region": normal_region(hwnd),
        })
        return True

    user32.EnumWindows(_enum, 0)
    return [w for w in result if w["region"]]


SW_RESTORE = 9


def restore_window(hwnd: int) -> bool:
    """Разворачивает свёрнутое окно и поднимает его на передний план.

    Нужно при выборе окна из галереи: без этого регион неизвестен, а mss
    снимает пустоту.
    """
    hwnd = int(hwnd)
    ok = bool(user32.ShowWindow(wintypes.HWND(hwnd), SW_RESTORE))
    user32.SetForegroundWindow(wintypes.HWND(hwnd))
    return ok


def _rect_contains(rect: dict, x: int, y: int) -> bool:
    return (rect["left"] <= x < rect["left"] + rect["width"]
            and rect["top"] <= y < rect["top"] + rect["height"])


def _topmost_at(x: int, y: int) -> Optional[dict]:
    """Верхнее записываемое окно, накрывающее точку.

    WindowFromPoint при выборе окна бесполезен: под курсором всегда лежит наш
    же полноэкранный оверлей, а is_recordable отсекает окна своего процесса.
    EnumWindows обходит окна сверху вниз по Z-порядку, поэтому первое совпадение
    - то, что пользователь реально видит под курсором.
    """
    hit: List[dict] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def _enum(hwnd, _lparam):
        if not is_recordable(hwnd):
            return True
        rect = window_rect(hwnd)
        if rect and _rect_contains(rect, x, y):
            region = window_region(hwnd)
            if region:
                hit.append({"hwnd": int(hwnd), "title": _window_text(hwnd),
                            "class": _class_name(hwnd), "region": region})
            return False
        return True

    user32.EnumWindows(_enum, 0)
    return hit[0] if hit else None


def window_at(x: int, y: int) -> Optional[dict]:
    """Окно приложения под точкой экрана - для выбора наведением мыши."""
    pt = wintypes.POINT(int(x), int(y))
    hwnd = user32.WindowFromPoint(pt)
    if hwnd:
        root = user32.GetAncestor(hwnd, GA_ROOTOWNER)
        for candidate in (root, hwnd):
            if candidate and is_recordable(candidate):
                region = window_region(candidate)
                if region:
                    return {"hwnd": int(candidate), "title": _window_text(candidate),
                            "class": _class_name(candidate), "region": region}
    return _topmost_at(x, y)


class _BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG), ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class _BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", _BITMAPINFOHEADER),
                ("bmiColors", wintypes.DWORD * 3)]


PW_CLIENTONLY = 0x1
PW_RENDERFULLCONTENT = 0x2
SRCCOPY = 0x00CC0020
DIB_RGB_COLORS = 0


def capture_thumbnail(hwnd: int, max_width: int = 360):
    """Миниатюра окна как PIL.Image (RGB) или None.

    PrintWindow рисует окно сам в переданный DC, поэтому снимок не зависит от
    того, что поверх окна (наш оверлей, другие окна) и не требует разворачивания.
    PW_RENDERFULLCONTENT нужен для DirectComposition/Chromium-окон, без него
    Chrome и Electron отдают пустой кадр. Для окон, игнорирующих WM_PRINT,
    остаётся BitBlt из DC окна.
    """
    hwnd = int(hwnd)
    # У свёрнутого окна GetWindowRect = размер значка (~160x28), поэтому берём
    # нормальную геометрию: PrintWindow рисует содержимое из кэша DWM и в этом
    # размере, так что превью свёрнутого окна получается полноценным.
    rect = normal_region(hwnd)
    if not rect:
        return None
    w, h = int(rect["width"]), int(rect["height"])
    if w < 2 or h < 2 or w * h > 40_000_000:
        return None

    screen_dc = user32.GetDC(None)
    mem_dc = gdi32.CreateCompatibleDC(screen_dc)
    bitmap = gdi32.CreateCompatibleBitmap(screen_dc, w, h)
    old = gdi32.SelectObject(mem_dc, bitmap)
    drawn = False
    try:
        try:
            drawn = bool(user32.PrintWindow(wintypes.HWND(hwnd), mem_dc,
                                           PW_RENDERFULLCONTENT))
            if not drawn:
                drawn = bool(user32.PrintWindow(wintypes.HWND(hwnd), mem_dc, 0))
        except Exception:
            drawn = False
        if not drawn:
            win_dc = user32.GetWindowDC(wintypes.HWND(hwnd))
            if win_dc:
                try:
                    gdi32.BitBlt(mem_dc, 0, 0, w, h, win_dc, 0, 0, SRCCOPY)
                finally:
                    user32.ReleaseDC(wintypes.HWND(hwnd), win_dc)

        info = _BITMAPINFO()
        info.bmiHeader.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
        info.bmiHeader.biWidth = w
        info.bmiHeader.biHeight = -h          # top-down: рядки как в изображении
        info.bmiHeader.biPlanes = 1
        info.bmiHeader.biBitCount = 32
        info.bmiHeader.biCompression = 0
        buf = ctypes.create_string_buffer(w * h * 4)
        got = gdi32.GetDIBits(mem_dc, bitmap, 0, h, buf, ctypes.byref(info),
                              DIB_RGB_COLORS)
        if not got:
            return None
    finally:
        gdi32.SelectObject(mem_dc, old)
        gdi32.DeleteObject(bitmap)
        gdi32.DeleteDC(mem_dc)
        user32.ReleaseDC(None, screen_dc)

    try:
        from PIL import Image
        # .raw, а не .value/.getvalue(): последние обрезают массив по первому
        # нулевому байту, а в BGRA-кадре нули встречаются сплошь.
        img = Image.frombytes("RGBA", (w, h), buf.raw,
                              "raw", "BGRA", 0, -1).convert("RGB")
    except Exception:
        return None

    # Пустой (чисто чёрный) кадр = окно не поддержало PrintWindow.
    try:
        extrema = img.getextrema()
        if all(mx - mn < 4 for mn, mx in extrema):
            return None
    except Exception:
        pass

    if w > max_width:
        img.thumbnail((max_width, max_width * 4))
    return img


def window_title(hwnd: int) -> str:
    return _window_text(int(hwnd))
