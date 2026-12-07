"""Завершение WGC и опрос Num9 без глобальных клавиатурных callback."""

import ctypes
from ctypes import wintypes

import win32api
import win32con

_capture_library_pinned = False


def stop_key_pressed() -> bool:
    """Num9 при включённом Num Lock; опрашивается существующим циклом кадров."""
    return bool(win32api.GetAsyncKeyState(win32con.VK_NUMPAD9) & 0x8000)


def pin_capture_library() -> None:
    """Не даёт COM выгрузить GraphicsCapture.dll, пока живы её native callback.

    WGC может ещё завершать внутренние задачи после остановки сессии.
    PIN удерживает DLL до завершения процесса; ОС затем освобождает её сама.
    """
    global _capture_library_pinned
    if _capture_library_pinned:
        return
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    load_library = kernel.LoadLibraryExW
    load_library.argtypes = (wintypes.LPCWSTR, wintypes.HANDLE, wintypes.DWORD)
    load_library.restype = wintypes.HMODULE
    pin_library = kernel.GetModuleHandleExW
    pin_library.argtypes = (wintypes.DWORD, wintypes.LPCWSTR, ctypes.POINTER(wintypes.HMODULE))
    pin_library.restype = wintypes.BOOL
    free_library = kernel.FreeLibrary
    free_library.argtypes = (wintypes.HMODULE,)
    free_library.restype = wintypes.BOOL

    library = load_library("GraphicsCapture.dll", None, 0x00000800)  # System32 only.
    if not library:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        pinned = wintypes.HMODULE()
        if not pin_library(0x00000001, "GraphicsCapture.dll", ctypes.byref(pinned)):
            raise ctypes.WinError(ctypes.get_last_error())
        _capture_library_pinned = True
    finally:
        free_library(library)  # Освобождаем только нашу временную ссылку LoadLibraryEx.
