# Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE.
"""Ordered, DPI-aware sizing of the one Jarvis app window."""
from __future__ import annotations

import math
import os
import threading
from contextlib import contextmanager

LOCK = threading.Lock()
LATEST = (0.0, 0)


def bounds(rect, compact, dpi=96):
    left, top, right, bottom = rect
    available_width, available_height = right-left, bottom-top
    if available_width <= 0 or available_height <= 0:
        raise ValueError('Dimensões inválidas do monitor.')
    if not compact:
        return left, top, available_width, available_height
    scale = max(1, dpi / 96)
    margin = min(round(12*scale), available_width//8, available_height//8)
    width = min(round(540*scale), available_width-2*margin)
    height = min(round(460*scale), available_height-2*margin)
    return right-width-margin, bottom-height-margin, width, height


def surface_needs_alignment(rect, origin, size):
    return tuple(rect) != (origin[0], origin[1], origin[0]+size[0], origin[1]+size[1])


def align_surfaces(user, hwnd, ctypes, w):
    """Repair Edge's cross-process GPU child after native movement/resizing.

    Its outer window can be correct while Intermediate D3D Window retains its
    old screen-space origin. Only the direct compositor child of this already
    validated Jarvis window is touched; browser tabs/other apps are excluded.
    """
    user.GetParent.argtypes = [w.HWND]
    user.GetParent.restype = w.HWND
    user.ClientToScreen.argtypes = [w.HWND, ctypes.POINTER(w.POINT)]
    client, origin = w.RECT(), w.POINT()
    user.GetClientRect(hwnd, ctypes.byref(client))
    user.ClientToScreen(hwnd, ctypes.byref(origin))
    size = client.right-client.left, client.bottom-client.top
    if min(size) <= 0:
        raise ValueError('A área de conteúdo da janela está vazia.')
    children = []
    def check(child, _):
        cls = ctypes.create_unicode_buffer(128)
        user.GetClassNameW(child, cls, 128)
        if cls.value == 'Intermediate D3D Window' and user.GetParent(child) == hwnd:
            children.append(child)
        return True
    callback = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)(check)
    user.EnumChildWindows.argtypes = [w.HWND, type(callback), w.LPARAM]
    user.EnumChildWindows(hwnd, callback, 0)
    surfaces = []
    for child in children:
        rect = w.RECT()
        user.GetWindowRect(child, ctypes.byref(rect))
        actual = (rect.left, rect.top, rect.right, rect.bottom)
        if surface_needs_alignment(actual, (origin.x, origin.y), size):
            if not user.SetWindowPos(child, w.HWND(0), 0, 0, *size, 0x0014):
                raise ValueError('Não foi possível alinhar a área gráfica do Jarvis.')
            user.GetWindowRect(child, ctypes.byref(rect))
        actual = (rect.left, rect.top, rect.right, rect.bottom)
        if surface_needs_alignment(actual, (origin.x, origin.y), size):
            raise ValueError('A área gráfica ainda está deslocada. Reabra a janela do Jarvis.')
        surfaces.append(list(actual))
    return surfaces


@contextmanager
def dpi_context(user, ctypes, w):
    setter = getattr(user, 'SetThreadDpiAwarenessContext', None)
    previous = None
    if setter is not None:
        setter.argtypes = [w.HANDLE]
        setter.restype = w.HANDLE
        previous = setter(w.HANDLE(-4))  # per-monitor V2; never changes OS settings
    try:
        yield
    finally:
        if previous:
            setter(previous)


def resize(compact):
    if os.name != 'nt':
        return {'native': False}
    import ctypes
    from ctypes import wintypes as w
    import psutil
    user = ctypes.WinDLL('user32', use_last_error=True)
    user.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
    user.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
    user.GetClassNameW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
    user.SetWindowPos.argtypes = [w.HWND, w.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, w.UINT]
    user.SetWindowPos.restype = w.BOOL
    user.ShowWindow.argtypes = [w.HWND, ctypes.c_int]
    user.GetWindowLongW.argtypes = [w.HWND, ctypes.c_int]
    user.GetWindowLongW.restype = w.LONG
    user.SetWindowLongW.argtypes = [w.HWND, ctypes.c_int, w.LONG]
    user.SetWindowLongW.restype = w.LONG
    user.MonitorFromWindow.argtypes = [w.HWND, w.DWORD]
    user.MonitorFromWindow.restype = w.HANDLE
    user.GetWindowRect.argtypes = [w.HWND, ctypes.POINTER(w.RECT)]
    user.GetClientRect.argtypes = [w.HWND, ctypes.POINTER(w.RECT)]
    class Info(ctypes.Structure):
        _fields_ = [('size', w.DWORD), ('monitor', w.RECT), ('work', w.RECT), ('flags', w.DWORD)]
    user.GetMonitorInfoW.argtypes = [w.HANDLE, ctypes.POINTER(Info)]
    found = []
    def check(hwnd, _):
        title, cls, pid = ctypes.create_unicode_buffer(128), ctypes.create_unicode_buffer(64), w.DWORD()
        user.GetWindowTextW(hwnd, title, 128)
        user.GetClassNameW(hwnd, cls, 64)
        if title.value in {'Jarvis', 'Ultron'} and cls.value == 'Chrome_WidgetWin_1':
            user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            try:
                if psutil.Process(pid.value).name().lower() in {'msedge.exe', 'chrome.exe'}:
                    found.append(hwnd)
            except psutil.Error:
                pass
        return True
    callback = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)(check)
    user.EnumWindows.argtypes = [type(callback), w.LPARAM]
    user.EnumWindows(callback, 0)
    if not found:
        return {'native': False, 'note': 'Modo compacto dentro do navegador.'}
    if len(found) != 1:
        return {'native': False, 'note': 'Há mais de uma janela do Jarvis; não alterei a janela errada.'}
    hwnd = found[0]
    with dpi_context(user, ctypes, w):
        info = Info(); info.size = ctypes.sizeof(info)
        if not user.GetMonitorInfoW(user.MonitorFromWindow(hwnd, 2), ctypes.byref(info)):
            raise ValueError('Não foi possível obter as dimensões do monitor.')
        dpi = 96
        if hasattr(user, 'GetDpiForWindow'):
            user.GetDpiForWindow.argtypes = [w.HWND]
            user.GetDpiForWindow.restype = w.UINT
            dpi = user.GetDpiForWindow(hwnd) or 96
        rect = info.work if compact else info.monitor
        target = bounds((rect.left, rect.top, rect.right, rect.bottom), compact, dpi)
        # Restore before resizing: a maximized Edge window can retain its old
        # renderer/client geometry when only its outer position is changed.
        user.ShowWindow(hwnd, 9)
        style = user.GetWindowLongW(hwnd, -16)
        user.SetWindowLongW(hwnd, -16, ctypes.c_long((style & ~0x00CF0000) | 0x80000000).value)
        if not user.SetWindowPos(hwnd, w.HWND(-1 if compact else -2), *target, 0x0160):
            raise ValueError('O Windows não permitiu redimensionar a janela.')
        actual, client = w.RECT(), w.RECT()
        user.GetWindowRect(hwnd, ctypes.byref(actual))
        user.GetClientRect(hwnd, ctypes.byref(client))
        surfaces = align_surfaces(user, hwnd, ctypes, w)
        return {'native': True, 'compact': compact, 'dpi': dpi,
                'bounds': [actual.left, actual.top, actual.right-actual.left, actual.bottom-actual.top],
                'client_size': [client.right-client.left, client.bottom-client.top],
                'monitor': [rect.left, rect.top, rect.right, rect.bottom],
                'surfaces': surfaces}


def apply(compact, epoch=None, revision=None):
    """Latest UI request wins; an old cached page cannot shrink the native app."""
    global LATEST
    stamped = isinstance(epoch, (float, int)) and not isinstance(epoch, bool) and math.isfinite(epoch) and epoch > 0 and isinstance(revision, int) and not isinstance(revision, bool) and revision >= 0
    if compact and not stamped:
        return {'native': False, 'note': 'Atualize a interface para usar o widget nativo.'}
    with LOCK:
        if stamped:
            stamp = float(epoch), revision
            if stamp < LATEST:
                return {'native': False, 'stale': True}
            LATEST = stamp
        return resize(compact)
