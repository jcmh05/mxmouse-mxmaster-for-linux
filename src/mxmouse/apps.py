from __future__ import annotations

import configparser
import json
import locale
import logging
import os
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .actions import app_parts

log = logging.getLogger(__name__)
IS_WINDOWS = sys.platform == "win32"
SHELL_PREFIX = "shell:AppsFolder\\"


@dataclass(frozen=True)
class InstalledApp:
    name: str
    target: str


def list_apps() -> list[InstalledApp]:
    found = _windows_apps() if IS_WINDOWS else _linux_apps(_linux_folders())
    return sorted(found, key=lambda app: app.name.casefold())


def _windows_apps() -> list[InstalledApp]:
    script = (
        "[Console]::OutputEncoding = [Text.Encoding]::UTF8; "
        "ConvertTo-Json -Compress @(Get-StartApps | Select-Object Name, AppID)"
    )
    output = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        timeout=30,
        check=True,
        creationflags=subprocess.CREATE_NO_WINDOW,
    ).stdout
    return parse_start_apps(output.decode("utf-8", "replace"))


def parse_start_apps(text: str) -> list[InstalledApp]:
    return [
        InstalledApp(item["Name"], SHELL_PREFIX + item["AppID"])
        for item in json.loads(text or "[]")
        if item["Name"] and not item["AppID"].lower().startswith(("http:", "https:"))
    ]


def _linux_folders() -> list[Path]:
    home = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local/share")
    system = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    return [Path(folder) / "applications" for folder in (home, *system.split(":")) if folder]


def _linux_apps(folders: list[Path]) -> list[InstalledApp]:
    language = (locale.getlocale()[0] or "").split("_")[0]
    seen: set[str] = set()
    found = []
    for folder in folders:
        for path in sorted(folder.rglob("*.desktop")):
            desktop_id = "-".join(path.relative_to(folder).parts)
            if desktop_id in seen:
                continue
            seen.add(desktop_id)
            entry = _desktop_entry(path)
            hidden = any(entry.get(key, "").lower() == "true" for key in ("NoDisplay", "Hidden"))
            name = entry.get(f"Name[{language}]") or entry.get("Name")
            if name and entry.get("Type") == "Application" and not hidden:
                found.append(InstalledApp(name, desktop_id))
    return found


def _desktop_entry(path: Path) -> dict[str, str]:
    parser = configparser.RawConfigParser(strict=False, delimiters=("=",), comment_prefixes=("#",))
    parser.optionxform = str  # type: ignore[assignment,method-assign]
    try:
        parser.read(path, encoding="utf-8")
        return dict(parser["Desktop Entry"])
    except (OSError, UnicodeDecodeError, configparser.Error, KeyError):
        return {}


def launch_app(action_id: str) -> None:
    name, target = app_parts(action_id)
    if target.startswith(SHELL_PREFIX) != IS_WINDOWS:
        match = next((app for app in list_apps() if app.name.casefold() == name.casefold()), None)
        if match is None:
            log.warning("%s is not installed here", name)
            return
        target = match.target
    if IS_WINDOWS:
        os.startfile(target)  # type: ignore[attr-defined]
    else:
        subprocess.Popen(["gtk-launch", target], start_new_session=True)


@lru_cache(maxsize=1024)
def app_pixmap(target: str, size: int):
    from .qt import QtGui

    if target.startswith(SHELL_PREFIX) != IS_WINDOWS:
        return QtGui.QPixmap()
    try:
        return _windows_pixmap(target, size) if IS_WINDOWS else _linux_pixmap(target, size)
    except OSError as exc:
        log.info("No icon for %s: %s", target, exc)
        return QtGui.QPixmap()


@lru_cache(maxsize=256)
def file_pixmap(target: str, size: int):
    from .qt import QtGui

    path = os.path.normpath(os.path.expandvars(os.path.expanduser(target)))
    if not os.path.isabs(path) or not os.path.exists(path):
        return QtGui.QPixmap()
    try:
        if not IS_WINDOWS:
            return _linux_file_pixmap(path, size)
        if path.lower().endswith(".exe") and not _has_icon(path):
            return QtGui.QPixmap()
        return _windows_pixmap(path, size)
    except OSError as exc:
        log.info("No icon for the chosen file: %s", exc)
        return QtGui.QPixmap()


def _has_icon(program: str) -> bool:
    import ctypes
    from ctypes import wintypes

    count = ctypes.WinDLL("shell32").ExtractIconExW
    count.argtypes = [wintypes.LPCWSTR, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
    count.restype = wintypes.UINT
    return count(program, -1, None, None, 0) > 0


def _linux_file_pixmap(path: str, size: int):
    from .qt import QtCore, QtGui

    entry = _desktop_entry(Path(path)) if path.endswith(".desktop") else _entry_for_program(path, _linux_folders())
    name = entry.get("Icon", "")
    if not name and not os.access(path, os.X_OK):
        name = QtCore.QMimeDatabase().mimeTypeForFile(path).iconName()
    icon = QtGui.QIcon(name) if name.startswith("/") else QtGui.QIcon.fromTheme(name)
    return icon.pixmap(size, size)


def _entry_for_program(program: str, folders: list[Path]) -> dict[str, str]:
    wanted = os.path.realpath(program)
    for folder in folders:
        for path in sorted(folder.rglob("*.desktop")):
            entry = _desktop_entry(path)
            try:
                words = shlex.split(entry.get("Exec", ""))
            except ValueError:
                continue
            command = next((word for word in words if word != "env" and "=" not in word), "")
            command = command if os.path.isabs(command) else shutil.which(command) or ""
            if command and os.path.realpath(command) == wanted:
                return entry
    return {}


def _linux_pixmap(target: str, size: int):
    from .qt import QtGui

    for folder in _linux_folders():
        path = folder / target
        if path.exists():
            name = _desktop_entry(path).get("Icon", "")
            icon = QtGui.QIcon(name) if name.startswith("/") else QtGui.QIcon.fromTheme(name)
            return icon.pixmap(size, size)
    return QtGui.QPixmap()


def _windows_pixmap(target: str, size: int):
    import ctypes
    from ctypes import wintypes

    from .qt import QtGui

    class Guid(ctypes.Structure):
        _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]

    class BitmapHeader(ctypes.Structure):
        _fields_ = [
            ("size", wintypes.DWORD), ("width", wintypes.LONG), ("height", wintypes.LONG), ("planes", wintypes.WORD),
            ("bits", wintypes.WORD), ("compression", wintypes.DWORD), ("image_size", wintypes.DWORD),
            ("x", wintypes.LONG), ("y", wintypes.LONG), ("used", wintypes.DWORD), ("important", wintypes.DWORD),
        ]

    ctypes.WinDLL("ole32").CoInitialize(None)
    shell32, gdi32, user32 = ctypes.WinDLL("shell32"), ctypes.WinDLL("gdi32"), ctypes.WinDLL("user32")
    create = shell32.SHCreateItemFromParsingName
    create.argtypes = [wintypes.LPCWSTR, ctypes.c_void_p, ctypes.POINTER(Guid), ctypes.POINTER(ctypes.c_void_p)]
    create.restype = ctypes.HRESULT
    user32.GetDC.restype = wintypes.HDC
    user32.GetDC.argtypes = [wintypes.HWND]
    user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    gdi32.GetDIBits.argtypes = [
        wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT, ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT,
    ]

    iid = Guid(0xBCC18B79, 0xBA16, 0x442F, (ctypes.c_ubyte * 8)(0x80, 0xC4, 0x8A, 0x59, 0xC3, 0x0C, 0x46, 0x3B))
    factory = ctypes.c_void_p()
    create(target, None, ctypes.byref(iid), ctypes.byref(factory))
    methods = ctypes.cast(ctypes.cast(factory, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
    release = ctypes.WINFUNCTYPE(wintypes.ULONG, ctypes.c_void_p)(methods[2])
    get_image = ctypes.WINFUNCTYPE(
        ctypes.HRESULT, ctypes.c_void_p, wintypes.SIZE, ctypes.c_int, ctypes.POINTER(wintypes.HBITMAP)
    )(methods[3])
    bitmap = wintypes.HBITMAP()
    try:
        get_image(factory, wintypes.SIZE(size, size), 0x4, ctypes.byref(bitmap))
    finally:
        release(factory)

    header = BitmapHeader(ctypes.sizeof(BitmapHeader), size, -size, 1, 32)
    pixels = ctypes.create_string_buffer(size * size * 4)
    screen = user32.GetDC(None)
    try:
        gdi32.GetDIBits(screen, bitmap, 0, size, pixels, ctypes.byref(header), 0)
    finally:
        user32.ReleaseDC(None, screen)
        gdi32.DeleteObject(bitmap)
    raw = pixels.raw
    straight = any(max(raw[i : i + 3]) > raw[i + 3] for i in range(0, len(raw), 4))
    formats = QtGui.QImage.Format
    image = QtGui.QImage(
        raw, size, size, size * 4, formats.Format_ARGB32 if straight else formats.Format_ARGB32_Premultiplied
    )
    return QtGui.QPixmap.fromImage(image.copy())
