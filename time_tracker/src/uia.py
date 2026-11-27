"""Адрес и главный заголовок открытой вкладки через UI Automation.

Заголовок окна даёт только название вкладки. Сам адрес лежит в дереве
доступности браузера: у Chromium-браузеров это адресная строка
(ClassName = «OmniboxViewViews») и корневой документ (AutomationId =
«RootWebArea»), у Firefox — «urlbar-input». Значение читается свойством
UIA_ValueValuePropertyId (30045).

Главный заголовок страницы (h1) ищется по UIA_HeadingLevelPropertyId (30173):
у элементов <h1> уровень равен 80050, текст берётся из UIA_NamePropertyId.

Всё вызывается через ctypes: comtypes не нужен, COM-сессия одна на процесс.
"""

from __future__ import annotations

import ctypes
import unicodedata
import uuid
from ctypes import wintypes

_ole32 = ctypes.OleDLL("ole32")
# WinDLL, а не OleDLL: SysAllocString возвращает указатель, а не HRESULT.
_oleaut32 = ctypes.WinDLL("oleaut32")

_oleaut32.SysAllocString.argtypes = (wintypes.LPCWSTR,)
_oleaut32.SysAllocString.restype = ctypes.c_void_p
_oleaut32.SysFreeString.argtypes = (ctypes.c_void_p,)
_oleaut32.SysFreeString.restype = None

# Свойства и методы UI Automation (значения из uiautomationclient.h).
_UIA_AutomationIdPropertyId = 30011
_UIA_ClassNamePropertyId = 30012
_UIA_ControlTypePropertyId = 30003
_UIA_NamePropertyId = 30005
_UIA_ValueValuePropertyId = 30045
_UIA_HeadingLevelPropertyId = 30173
_UIA_HeadingLevel1 = 80050          # h1
_UIA_ControlTypeText = 50020
_TreeScope_Descendants = 4
_CLSCTX_INPROC_SERVER = 1
_S_OK = 0
_S_FALSE = 1
_RPC_E_CHANGED_MODE = -2147417850  # 0x80010106: COM уже инициализирован иначе

# Индексы в vtable: IUIAutomation, IUIAutomationElement, IUIAutomationElementArray.
_IUNKNOWN_RELEASE = 2
_COLLECTION_LENGTH = 3
_COLLECTION_ITEM = 4
_ELEMENT_FIND_FIRST = 5
_ELEMENT_FIND_ALL = 6
_ELEMENT_FROM_HANDLE = 6
_ELEMENT_GET_PROPERTY = 10
_UIA_CREATE_TRUE_CONDITION = 21
_UIA_CREATE_PROPERTY_CONDITION = 23
# Сколько элементов с признаком заголовка просматриваем, прежде чем сдаться:
# у длинных страниц их бывает больше сотни, а нужен первый текстовый.
_MAX_HEADINGS = 60

# Интерактивные элементы: в разметке компонентов они тоже помечаются как h1,
# но заголовком страницы не являются (кнопки, меню, флажки, поля).
_INTERACTIVE_TYPES = frozenset({
    50000,  # Button
    50002,  # CheckBox
    50003,  # ComboBox
    50004,  # Edit
    50005,  # Hyperlink
    50006,  # Image
    50011,  # MenuItem
    50013,  # RadioButton
    50015,  # Slider
    50019,  # TabItem
    50031,  # SplitButton
})

# Условия поиска в порядке приоритета: сначала адресная строка (она меняется
# при переходах внутри одностраничных приложений), затем адрес документа.
_CONDITIONS = (
    (_UIA_ClassNamePropertyId, "OmniboxViewViews"),      # Chrome, Edge, Brave, …
    (_UIA_ClassNamePropertyId, "urlbar-input"),          # Firefox
    (_UIA_AutomationIdPropertyId, "RootWebArea"),        # документ целиком
    (_UIA_AutomationIdPropertyId, "urlbar"),             # Firefox (запасной путь)
)


class _GUID(ctypes.Structure):
    _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD),
                ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8)]


class _VARIANT(ctypes.Structure):
    """Упрощённый VARIANT: 8 байт заголовка + 16 байт значения (x64)."""

    _fields_ = [("vt", ctypes.c_ushort), ("r1", ctypes.c_ushort),
                ("r2", ctypes.c_ushort), ("r3", ctypes.c_ushort),
                ("value", ctypes.c_byte * 16)]


def _guid(text: str) -> _GUID:
    u = uuid.UUID(text)
    return _GUID(u.time_low, u.time_mid, u.time_hi_version,
                 (ctypes.c_ubyte * 8)(*u.bytes[8:]))


_CLSID_CUIAutomation = _guid("{FF48DBA4-60EF-4201-AA87-54103EEF594E}")
_IID_IUIAutomation = _guid("{30CBE57D-D9D0-452A-AB13-7AC5AC4825EE}")


def _call(ptr, index: int, restype, *argtypes):
    """Вызов метода COM по индексу в vtable."""
    vtable = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    proto = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)
    return proto(vtable[index])


def _release(ptr) -> None:
    if ptr:
        _call(ptr, _IUNKNOWN_RELEASE, ctypes.c_long)(ptr)


def _variant_text(var: _VARIANT) -> str:
    """VT_BSTR из VARIANT с освобождением строки."""
    if var.vt != 8:  # VT_BSTR
        return ""
    ptr = ctypes.c_void_p.from_buffer(var, 8).value
    if not ptr:
        return ""
    try:
        return ctypes.wstring_at(ptr)
    finally:
        _oleaut32.SysFreeString(ctypes.c_void_p(ptr))


def _text_variant(value: str) -> _VARIANT:
    """VARIANT с VT_BSTR (строку освобождает вызывающий)."""
    var = _VARIANT()
    var.vt = 8  # VT_BSTR
    bstr = _oleaut32.SysAllocString(value)
    ctypes.c_void_p.from_buffer(var, 8).value = bstr
    return var


def _int_variant(value: int) -> _VARIANT:
    """VARIANT с VT_I4."""
    var = _VARIANT()
    var.vt = 3  # VT_I4
    ctypes.c_long.from_buffer(var, 8).value = value
    return var


def clean_text(text: str) -> str:
    """Однострочный текст без лишних пробелов и служебных символов.

    В заголовки часто попадают глифы иконочных шрифтов из области частного
    использования Unicode (например, «\ue616 Заявки») — их отбрасываем.
    """
    chars = (ch for ch in (text or "").replace("\u00a0", " ")
             if unicodedata.category(ch)[0] != "C")
    return " ".join("".join(chars).split())


class _Automation:
    """Одна COM-сессия UI Automation на процесс."""

    def __init__(self) -> None:
        self._uia = None
        self._conditions: list = []
        self._heading_condition = None
        self._document_condition = None
        self._ready = False
        self._init()

    def _init(self) -> None:
        hr = _ole32.CoInitializeEx(None, 2)  # COINIT_APARTMENTTHREADED
        if hr not in (_S_OK, _S_FALSE, _RPC_E_CHANGED_MODE):
            return
        uia = ctypes.c_void_p()
        hr = _ole32.CoCreateInstance(
            ctypes.byref(_CLSID_CUIAutomation), None, _CLSCTX_INPROC_SERVER,
            ctypes.byref(_IID_IUIAutomation), ctypes.byref(uia))
        if hr != _S_OK or not uia:
            return
        self._uia = uia
        for prop_id, value in _CONDITIONS:
            condition = self._make_condition(prop_id, _text_variant(value))
            if condition:
                self._conditions.append(condition)
        self._heading_condition = self._make_condition(
            _UIA_HeadingLevelPropertyId, _int_variant(_UIA_HeadingLevel1))
        self._document_condition = self._make_condition(
            _UIA_AutomationIdPropertyId, _text_variant("RootWebArea"))
        self._ready = bool(self._conditions)

    def _make_condition(self, prop_id: int, var: _VARIANT):
        """Условие по свойству; BSTR во VARIANT освобождается после вызова."""
        condition = ctypes.c_void_p()
        try:
            hr = _call(self._uia, _UIA_CREATE_PROPERTY_CONDITION, ctypes.c_long,
                       ctypes.c_int, ctypes.POINTER(_VARIANT),
                       ctypes.POINTER(ctypes.c_void_p))(
                self._uia, prop_id, ctypes.byref(var), ctypes.byref(condition))
        finally:
            if var.vt == 8:
                ptr = ctypes.c_void_p.from_buffer(var, 8).value
                if ptr:
                    _oleaut32.SysFreeString(ctypes.c_void_p(ptr))
        return condition if hr == _S_OK and condition else None

    @property
    def ready(self) -> bool:
        return self._ready

    def element(self, hwnd: int):
        """Корневой элемент окна (вызывающий освобождает сам)."""
        element = ctypes.c_void_p()
        hr = _call(self._uia, _ELEMENT_FROM_HANDLE, ctypes.c_long, ctypes.c_void_p,
                   ctypes.POINTER(ctypes.c_void_p))(
            self._uia, ctypes.c_void_p(hwnd), ctypes.byref(element))
        return element if hr == _S_OK and element else None

    def url(self, hwnd: int) -> str:
        """URL активной вкладки окна или пустая строка."""
        if not self._ready:
            return ""
        element = self.element(hwnd)
        if not element:
            return ""
        try:
            for condition in self._conditions:
                text = self._first_value(element, condition)
                url = normalize_url(text)
                if url:
                    return url
            return ""
        finally:
            _release(element)

    @staticmethod
    def _first_value(element, condition) -> str:
        found = ctypes.c_void_p()
        hr = _call(element, _ELEMENT_FIND_FIRST, ctypes.c_long, ctypes.c_int,
                   ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(
            element, _TreeScope_Descendants, condition, ctypes.byref(found))
        if hr != _S_OK or not found:
            return ""
        try:
            return _element_property(found, _UIA_ValueValuePropertyId)
        finally:
            _release(found)

    def heading(self, hwnd: int) -> str:
        """Текст первого <h1> на странице (пустая строка, если его нет)."""
        if not self._ready or not self._heading_condition or not self._document_condition:
            return ""
        element = self.element(hwnd)
        if not element:
            return ""
        try:
            document = self._document(element)
            if not document:
                return ""
            try:
                return self._first_heading(document)
            finally:
                _release(document)
        finally:
            _release(element)

    def _document(self, element):
        """Корень страницы (RootWebArea): без него в выборку попадает интерфейс браузера."""
        found = ctypes.c_void_p()
        hr = _call(element, _ELEMENT_FIND_FIRST, ctypes.c_long, ctypes.c_int,
                   ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(
            element, _TreeScope_Descendants, self._document_condition,
            ctypes.byref(found))
        return found if hr == _S_OK and found else None

    def _first_heading(self, document) -> str:
        """Заголовок h1 страницы: текст самого заголовка, а не его окружения.

        Chromium отдаёт в выборку не только сам <h1>, но и всё, что лежит
        внутри него: кнопки, пункты меню, иконки. Поэтому сначала ищем
        текстовый узел заголовка (ControlType = Text), а если такого нет —
        берём первый неинтерактивный контейнер с осмысленным текстом.
        """
        found = ctypes.c_void_p()
        hr = _call(document, _ELEMENT_FIND_ALL, ctypes.c_long, ctypes.c_int,
                   ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(
            document, _TreeScope_Descendants, self._heading_condition,
            ctypes.byref(found))
        if hr != _S_OK or not found:
            return ""
        try:
            count = ctypes.c_int()
            hr = _call(found, _COLLECTION_LENGTH, ctypes.c_long,
                       ctypes.POINTER(ctypes.c_int))(found, ctypes.byref(count))
            if hr != _S_OK:
                return ""
            fallback = ""
            for index in range(min(count.value, _MAX_HEADINGS)):
                item = ctypes.c_void_p()
                hr = _call(found, _COLLECTION_ITEM, ctypes.c_long, ctypes.c_int,
                           ctypes.POINTER(ctypes.c_void_p))(
                    found, index, ctypes.byref(item))
                if hr != _S_OK or not item:
                    continue
                try:
                    text = _element_property(item, _UIA_NamePropertyId)
                    kind = _element_int(item, _UIA_ControlTypePropertyId)
                finally:
                    _release(item)
                text = clean_text(text)
                if not text or not any(ch.isalpha() for ch in text):
                    continue
                if kind == _UIA_ControlTypeText:
                    return text
                if not fallback and kind not in _INTERACTIVE_TYPES:
                    fallback = text
            return fallback
        finally:
            _release(found)


def _element_property(element, prop_id: int) -> str:
    var = _VARIANT()
    hr = _call(element, _ELEMENT_GET_PROPERTY, ctypes.c_long, ctypes.c_int,
               ctypes.POINTER(_VARIANT))(element, prop_id, ctypes.byref(var))
    return _variant_text(var) if hr == _S_OK else ""


def _element_int(element, prop_id: int) -> int:
    var = _VARIANT()
    hr = _call(element, _ELEMENT_GET_PROPERTY, ctypes.c_long, ctypes.c_int,
               ctypes.POINTER(_VARIANT))(element, prop_id, ctypes.byref(var))
    if hr != _S_OK or var.vt != 3:  # VT_I4
        return -1
    return ctypes.c_long.from_buffer(var, 8).value


_automation: _Automation | None = None


def _instance() -> _Automation:
    global _automation
    if _automation is None:
        _automation = _Automation()
    return _automation


def normalize_url(text: str) -> str:
    """Приводит «support.perx.ru/x» к полноценной ссылке, чистит пробелы."""
    url = " ".join((text or "").split())
    if not url:
        return ""
    if url.startswith(("http://", "https://", "file://", "about:", "chrome:",
                       "edge:", "view-source:", "ftp://")):
        return url
    if "." in url and " " not in url and "/" not in url.split(".")[0]:
        return "https://" + url
    return ""


def browser_url(hwnd: int) -> str:
    """URL активной вкладки окна браузера (пустая строка, если недоступен)."""
    try:
        return normalize_url(_instance().url(hwnd))
    except Exception:
        return ""


def browser_heading(hwnd: int) -> str:
    """Главный заголовок (h1) открытой вкладки (пустая строка, если его нет)."""
    try:
        return clean_text(_instance().heading(hwnd))
    except Exception:
        return ""


def domain(url: str) -> str:
    """Короткая подпись ссылки для интерфейса: «perx.ru»."""
    if not url:
        return ""
    text = url.split("://", 1)[-1]
    text = text.split("/", 1)[0]
    return text.removeprefix("www.")


def short_url(url: str, limit: int = 64) -> str:
    """Ссылка без схемы и «www.» — так её видно в строке отчёта."""
    if not url:
        return ""
    text = url.split("://", 1)[-1].removeprefix("www.")
    return text if len(text) <= limit else text[:limit - 1] + "…"


def available() -> bool:
    try:
        return _instance().ready
    except Exception:
        return False
