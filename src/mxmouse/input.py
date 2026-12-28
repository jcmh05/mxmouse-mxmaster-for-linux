from __future__ import annotations

import logging
import os
import struct
import subprocess
import sys
import threading
import time
from typing import Iterable

log = logging.getLogger(__name__)
IS_WINDOWS = sys.platform == "win32"

KEYS: dict[str, tuple[int, int]] = {
    "KEY_ESC": (1, 0x1B), "KEY_MINUS": (12, 0xBD), "KEY_EQUAL": (13, 0xBB), "KEY_BACKSPACE": (14, 0x08),
    "KEY_TAB": (15, 0x09), "KEY_ENTER": (28, 0x0D), "KEY_LEFTCTRL": (29, 0xA2), "KEY_LEFTSHIFT": (42, 0xA0),
    "KEY_COMMA": (51, 0xBC), "KEY_DOT": (52, 0xBE), "KEY_LEFTALT": (56, 0xA4), "KEY_SPACE": (57, 0x20),
    "KEY_KPMINUS": (74, 0x6D), "KEY_KPPLUS": (78, 0x6B), "KEY_SYSRQ": (99, 0x2C), "KEY_HOME": (102, 0x24),
    "KEY_UP": (103, 0x26), "KEY_PAGEUP": (104, 0x21), "KEY_LEFT": (105, 0x25), "KEY_RIGHT": (106, 0x27),
    "KEY_END": (107, 0x23), "KEY_DOWN": (108, 0x28), "KEY_PAGEDOWN": (109, 0x22), "KEY_INSERT": (110, 0x2D),
    "KEY_DELETE": (111, 0x2E), "KEY_MUTE": (113, 0xAD), "KEY_VOLUMEDOWN": (114, 0xAE), "KEY_VOLUMEUP": (115, 0xAF),
    "KEY_LEFTMETA": (125, 0x5B), "KEY_CALC": (140, 0xB7), "KEY_FILE": (144, 0), "KEY_BACK": (158, 0xA6),
    "KEY_FORWARD": (159, 0xA7), "KEY_NEXTSONG": (163, 0xB0), "KEY_PLAYPAUSE": (164, 0xB3), "KEY_PREVIOUSSONG": (165, 0xB1),
}
for _start, _row in ((2, "1234567890"), (16, "QWERTYUIOP"), (30, "ASDFGHJKL"), (44, "ZXCVBNM")):
    for _offset, _char in enumerate(_row):
        KEYS[f"KEY_{_char}"] = (_start + _offset, ord(_char))
for _number in range(1, 25):
    _code = 58 + _number if _number <= 10 else 76 + _number if _number <= 12 else 170 + _number
    KEYS[f"KEY_F{_number}"] = (_code, 0x6F + _number)

BUTTONS: dict[str, tuple[int, int, int]] = {
    "BTN_LEFT": (0x110, 0x0002, 0x0004),
    "BTN_RIGHT": (0x111, 0x0008, 0x0010),
    "BTN_MIDDLE": (0x112, 0x0020, 0x0040),
}

_EXTENDED_VKS = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2C, 0x2D, 0x2E, 0x5B} | set(range(0xA6, 0xB8))


class InputInjector:
    def __init__(self) -> None:
        self._backend: _WindowsBackend | _UinputBackend | None = None
        self._lock = threading.Lock()

    def tap(self, keys: Iterable[str]) -> None:
        keys = tuple(keys)
        self.press(keys)
        time.sleep(0.012)
        self.release(keys)

    def press(self, keys: Iterable[str]) -> None:
        self._send([(key, True) for key in keys])

    def release(self, keys: Iterable[str]) -> None:
        self._send([(key, False) for key in reversed(tuple(keys))])

    def _send(self, events: list[tuple[str, bool]]) -> None:
        known = [(key, down) for key, down in events if key in KEYS or key in BUTTONS]
        if not known:
            return
        with self._lock:
            if self._backend is None:
                self._backend = _WindowsBackend() if IS_WINDOWS else _UinputBackend()
            self._backend.send(known)


class _WindowsBackend:
    def __init__(self) -> None:
        import ctypes
        from ctypes import wintypes

        pointer = ctypes.c_size_t

        class KeyInput(ctypes.Structure):
            _fields_ = [("vk", wintypes.WORD), ("scan", wintypes.WORD), ("flags", wintypes.DWORD), ("time", wintypes.DWORD), ("extra", pointer)]

        class MouseInput(ctypes.Structure):
            _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("data", wintypes.DWORD), ("flags", wintypes.DWORD), ("time", wintypes.DWORD), ("extra", pointer)]

        class Payload(ctypes.Union):
            _fields_ = [("key", KeyInput), ("mouse", MouseInput)]

        class Input(ctypes.Structure):
            _fields_ = [("type", wintypes.DWORD), ("payload", Payload)]

        self._ctypes = ctypes
        self._input = Input
        self._user32 = ctypes.WinDLL("user32", use_last_error=True)

    def send(self, events: list[tuple[str, bool]]) -> None:
        array = (self._input * len(events))()
        for item, (name, down) in zip(array, events):
            if name in BUTTONS:
                item.type = 0
                item.payload.mouse.flags = BUTTONS[name][1 if down else 2]
                continue
            vk = KEYS[name][1]
            item.type = 1
            item.payload.key.vk = vk
            item.payload.key.scan = self._user32.MapVirtualKeyW(vk, 0)
            item.payload.key.flags = (0 if down else 0x0002) | (0x0001 if vk in _EXTENDED_VKS else 0)
        sent = self._user32.SendInput(len(array), array, self._ctypes.sizeof(self._input))
        if sent != len(array):
            log.warning("SendInput blocked (error %s)", self._ctypes.get_last_error())


class _UinputBackend:
    _SET_EVBIT, _SET_KEYBIT, _SET_RELBIT = 0x40045564, 0x40045565, 0x40045566
    _DEV_SETUP, _DEV_CREATE = 0x405C5503, 0x5501

    def __init__(self) -> None:
        import fcntl

        self._fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
        for event_type in (1, 2):
            fcntl.ioctl(self._fd, self._SET_EVBIT, event_type)
        for axis in (0, 1):
            fcntl.ioctl(self._fd, self._SET_RELBIT, axis)
        for code in [value[0] for value in KEYS.values()] + [value[0] for value in BUTTONS.values()]:
            fcntl.ioctl(self._fd, self._SET_KEYBIT, code)
        setup = struct.pack("4H80sI", 0x06, 0x1209, 0x4D58, 1, b"MXMouse virtual input", 0)
        fcntl.ioctl(self._fd, self._DEV_SETUP, setup)
        fcntl.ioctl(self._fd, self._DEV_CREATE)
        time.sleep(0.2)

    def send(self, events: list[tuple[str, bool]]) -> None:
        for name, down in events:
            code = BUTTONS[name][0] if name in BUTTONS else KEYS[name][0]
            self._emit(1, code, int(down))
            self._emit(0, 0, 0)

    def _emit(self, event_type: int, code: int, value: int) -> None:
        os.write(self._fd, struct.pack("llHHi", 0, 0, event_type, code, value))


def run_command(command: str) -> None:
    if not command:
        return
    if IS_WINDOWS:
        subprocess.Popen(command, shell=True, creationflags=subprocess.CREATE_NO_WINDOW)
    else:
        subprocess.Popen(command, shell=True, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def open_target(target: str) -> None:
    target = os.path.expandvars(os.path.expanduser(target))
    if not target:
        return
    if IS_WINDOWS:
        os.startfile(target)  # type: ignore[attr-defined]
    elif os.path.isfile(target) and os.access(target, os.X_OK):
        subprocess.Popen([target], start_new_session=True)
    else:
        subprocess.Popen(["xdg-open", target], start_new_session=True)
