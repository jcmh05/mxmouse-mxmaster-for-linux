from __future__ import annotations

import logging
import sys
import threading
import time
from typing import Callable, Iterable

log = logging.getLogger(__name__)
IS_WINDOWS = sys.platform == "win32"

DESKTOP_EVENTS = ("drag_start", "drag_drop", "window_edge", "window_snap", "window_drop", "close_hover")

SIGNALS_KEY = r"Software\Microsoft\Windows NT\CurrentVersion\Windows\EnhancedPenSupport"
SIGNALS_MIN_BUILD = (26100, 8328)

CAPTURE_START, CAPTURE_END, MOVE_START, MOVE_END = 0x8, 0x9, 0xA, 0xB
OLE_DRAG_CLASS = "CLIPBRDWNDCLASS"
SNAP_MIN_CHANGE = 40
POLL_MS = 40
SETTLE_SECONDS = 0.15


def windows_signals_enabled() -> bool:
    if not IS_WINDOWS:
        return False
    import winreg

    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion") as key:
        build = (int(winreg.QueryValueEx(key, "CurrentBuild")[0]), int(winreg.QueryValueEx(key, "UBR")[0]))
    if build[0] < SIGNALS_MIN_BUILD[0] or (build[0] in (26100, 26200) and build[1] < SIGNALS_MIN_BUILD[1]):
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, SIGNALS_KEY) as key:
            return bool(winreg.QueryValueEx(key, "MouseFeedbackEnabled")[0])
    except OSError:
        return True


def touches_edge(point: tuple[int, int], monitor: tuple[int, int, int, int]) -> bool:
    x, y = point
    left, top, right, _bottom = monitor
    return x <= left + 1 or x >= right - 2 or y <= top + 1


def was_snapped(dragged: tuple[int, int], final: tuple[int, int], maximized: bool) -> bool:
    return maximized or any(abs(a - b) > SNAP_MIN_CHANGE for a, b in zip(dragged, final))


class DesktopEvents:
    def __init__(self, on_event: Callable[[str], None]):
        self._on_event = on_event
        self._events: frozenset[str] = frozenset()
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

    def set_events(self, events: Iterable[str]) -> None:
        self._events = frozenset(events)
        if self._events and IS_WINDOWS and self._thread is None:
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, name="mxmouse-desktop", daemon=True)
            self._thread.start()
        elif not self._events and self._thread is not None:
            self._stop.set()
            self._thread.join(timeout=2)
            self._thread = None

    def _emit(self, name: str) -> None:
        if name in self._events:
            log.info("desktop %s", name)
            self._on_event(name)

    def _run(self) -> None:
        try:
            self._watch()
        except Exception:
            log.exception("Desktop events stopped")

    def _watch(self) -> None:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.WinDLL("user32")
        callback_type = ctypes.WINFUNCTYPE(
            None, wintypes.HANDLE, wintypes.DWORD, wintypes.HWND, wintypes.LONG, wintypes.LONG, wintypes.DWORD, wintypes.DWORD
        )

        class MonitorInfo(ctypes.Structure):
            _fields_ = [
                ("size", wintypes.DWORD), ("monitor", wintypes.RECT), ("work", wintypes.RECT), ("flags", wintypes.DWORD),
            ]

        user32.SetWinEventHook.restype = wintypes.HANDLE
        user32.SetWinEventHook.argtypes = [
            wintypes.UINT, wintypes.UINT, wintypes.HMODULE, callback_type, wintypes.DWORD, wintypes.DWORD, wintypes.UINT,
        ]
        user32.UnhookWinEvent.argtypes = [wintypes.HANDLE]
        user32.WindowFromPoint.argtypes = [wintypes.POINT]
        user32.WindowFromPoint.restype = wintypes.HWND
        user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
        user32.MonitorFromPoint.restype = wintypes.HMONITOR
        user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(MonitorInfo)]
        user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        user32.IsZoomed.argtypes = [wintypes.HWND]
        user32.GetAsyncKeyState.restype = ctypes.c_short
        user32.SendMessageTimeoutW.argtypes = [
            wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM, wintypes.UINT, wintypes.UINT,
            ctypes.POINTER(ctypes.c_size_t),
        ]

        def class_name(window: int) -> str:
            buffer = ctypes.create_unicode_buffer(64)
            user32.GetClassNameW(window, buffer, 64)
            return buffer.value

        def window_size(window: int) -> tuple[int, int]:
            rect = wintypes.RECT()
            user32.GetWindowRect(window, ctypes.byref(rect))
            return rect.right - rect.left, rect.bottom - rect.top

        def cursor() -> tuple[int, int]:
            point = wintypes.POINT()
            user32.GetCursorPos(ctypes.byref(point))
            return point.x, point.y

        def at_edge(position: tuple[int, int]) -> bool:
            info = MonitorInfo(ctypes.sizeof(MonitorInfo))
            user32.GetMonitorInfoW(user32.MonitorFromPoint(wintypes.POINT(*position), 2), ctypes.byref(info))
            area = info.monitor
            return touches_edge(position, (area.left, area.top, area.right, area.bottom))

        def over_close(position: tuple[int, int]) -> bool:
            window = user32.WindowFromPoint(wintypes.POINT(*position))
            if not window:
                return False
            place = ctypes.c_size_t()
            where = (position[0] & 0xFFFF) | ((position[1] & 0xFFFF) << 16)
            answered = user32.SendMessageTimeoutW(window, 0x84, 0, where, 0x2, 30, ctypes.byref(place))
            return bool(answered) and place.value == 20

        moving = 0
        size = (0, 0)
        edge = closing = False
        settle: tuple[float, int, tuple[int, int]] | None = None
        last_position = cursor()

        def on_hook(_hook, event, window, _object, _child, _thread, _time) -> None:
            nonlocal moving, size, edge, settle
            if event == MOVE_START:
                moving, size, edge = window or 0, window_size(window), False
            elif event == MOVE_END:
                settle = (time.monotonic() + SETTLE_SECONDS, window, size)
                moving = 0
            elif class_name(window) == OLE_DRAG_CLASS:
                if event == CAPTURE_START:
                    self._emit("drag_start")
                elif not user32.GetAsyncKeyState(0x1B) & 0x8000:
                    self._emit("drag_drop")

        callback = callback_type(on_hook)
        hook = user32.SetWinEventHook(CAPTURE_START, MOVE_END, None, callback, 0, 0, 0)
        message = wintypes.MSG()
        try:
            while not self._stop.is_set():
                user32.MsgWaitForMultipleObjects(0, None, False, POLL_MS, 0x4FF)
                while user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 1):
                    user32.DispatchMessageW(ctypes.byref(message))
                if settle is not None and time.monotonic() >= settle[0]:
                    _when, window, dragged = settle
                    settle = None
                    snapped = was_snapped(dragged, window_size(window), bool(user32.IsZoomed(window)))
                    self._emit("window_snap" if snapped else "window_drop")
                position = cursor()
                if moving:
                    size = window_size(moving)
                    touching = at_edge(position)
                    if touching and not edge:
                        self._emit("window_edge")
                    edge = touching
                elif position != last_position and "close_hover" in self._events:
                    inside = over_close(position)
                    if inside and not closing:
                        self._emit("close_hover")
                    closing = inside
                last_position = position
        finally:
            user32.UnhookWinEvent(hook)
