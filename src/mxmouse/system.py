from __future__ import annotations

import os
import platform
import shutil
import sys
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .config import AppConfig, xdg_config_home
from .i18n import tr
from .logiops import render_logid_config


HELPER_PATH = Path("/usr/lib/mxmouse/mxmouse-apply-logid")


@dataclass(frozen=True)
class ApplyResult:
    ok: bool
    message: str
    exported_path: Path
    stdout: str = ""
    stderr: str = ""


@dataclass(frozen=True)
class ServiceStatus:
    logid_installed: bool
    logid_active: bool | None
    message: str


class LogiopsService:
    def __init__(self, export_path: Path | None = None):
        self.export_path = export_path or xdg_config_home() / "mxmouse" / "logid.cfg"

    def export(self, config: AppConfig) -> Path:
        rendered = render_logid_config(config)
        self.export_path.parent.mkdir(parents=True, exist_ok=True)
        self.export_path.write_text(rendered.text, encoding="utf-8")
        return self.export_path

    def apply(self, config: AppConfig) -> ApplyResult:
        exported = self.export(config)
        if platform.system() != "Linux":
            return ApplyResult(
                False,
                tr("Perfil exportado. logiops solo funciona en Linux."),
                exported,
            )

        pkexec = shutil.which("pkexec")
        if pkexec and HELPER_PATH.exists():
            completed = subprocess.run(
                [pkexec, str(HELPER_PATH), str(exported)],
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=30,
                check=False,
            )
            return ApplyResult(
                completed.returncode == 0,
                tr("Configuración aplicada a logiops." if completed.returncode == 0 else "No se pudo aplicar la configuración."),
                exported,
                completed.stdout,
                completed.stderr,
            )

        return ApplyResult(
            False,
            tr("Perfil exportado, pero para aplicarlo hay que instalar MXMouse con su paquete."),
            exported,
        )

    def status(self) -> ServiceStatus:
        if platform.system() != "Linux":
            return ServiceStatus(False, None, "No Linux")

        logid = shutil.which("logid")
        if not logid:
            return ServiceStatus(False, False, "logiops/logid no esta instalado")

        systemctl = shutil.which("systemctl")
        if not systemctl:
            return ServiceStatus(True, None, "logid instalado")

        completed = subprocess.run(
            [systemctl, "is-active", "logid.service"],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
            timeout=3,
        )
        active = completed.stdout.strip() == "active"
        return ServiceStatus(True, active, "logid activo" if active else "logid instalado, no activo")


def conflicting_program() -> str | None:
    names = _process_names()
    if platform.system() == "Windows":
        return "Logi Options+" if "logioptionsplus_agent.exe" in names else None
    return next((name for name in ("logid", "solaar") if name in names), None)


def _process_names() -> set[str]:
    if platform.system() == "Windows":
        return _windows_process_names()
    names = set()
    for comm in Path("/proc").glob("[0-9]*/comm"):
        try:
            names.add(comm.read_text().strip().lower())
        except OSError:
            continue
    return names


def _windows_process_names() -> set[str]:
    import ctypes
    from ctypes import wintypes

    class ProcessEntry(ctypes.Structure):
        _fields_ = [
            ("size", wintypes.DWORD),
            ("usage", wintypes.DWORD),
            ("pid", wintypes.DWORD),
            ("heap", ctypes.c_size_t),
            ("module", wintypes.DWORD),
            ("threads", wintypes.DWORD),
            ("parent", wintypes.DWORD),
            ("priority", wintypes.LONG),
            ("flags", wintypes.DWORD),
            ("name", wintypes.WCHAR * 260),
        ]

    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snapshot = wintypes.HANDLE(kernel32.CreateToolhelp32Snapshot(0x2, 0))
    entry = ProcessEntry(size=ctypes.sizeof(ProcessEntry))
    names = set()
    try:
        more = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            names.add(entry.name.lower())
            more = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snapshot)
    return names


class Autostart:
    _RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"

    def __init__(self) -> None:
        self._desktop_file = xdg_config_home() / "autostart" / "mxmouse.desktop"
        self._system_file = Path("/etc/xdg/autostart/mxmouse.desktop")

    def enabled(self) -> bool:
        if platform.system() == "Windows":
            import winreg

            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self._RUN_KEY) as key:
                    winreg.QueryValueEx(key, "MXMouse")
                return True
            except OSError:
                return False
        if self._desktop_file.exists():
            return "Hidden=true" not in self._desktop_file.read_text(encoding="utf-8")
        return self._system_file.exists()

    def set_enabled(self, enabled: bool) -> None:
        command = " ".join(f'"{part}"' for part in launch_command()) + " --hidden"
        if platform.system() == "Windows":
            import winreg

            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, self._RUN_KEY) as key:
                if enabled:
                    winreg.SetValueEx(key, "MXMouse", 0, winreg.REG_SZ, command)
                else:
                    try:
                        winreg.DeleteValue(key, "MXMouse")
                    except FileNotFoundError:
                        pass
            return
        self._desktop_file.parent.mkdir(parents=True, exist_ok=True)
        lines = ["[Desktop Entry]", "Type=Application", "Name=MXMouse", f"Exec={command}", "Icon=mxmouse"]
        if not enabled:
            lines.append("Hidden=true")
        self._desktop_file.write_text("\n".join(lines) + "\n", encoding="utf-8")


def detach_from_bundle() -> None:
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle is None:
        return
    folder = os.path.normcase(os.path.normpath(bundle))
    for name in ("PATH", "QT_PLUGIN_PATH", "QML2_IMPORT_PATH", "LD_LIBRARY_PATH"):
        original = os.environ.pop(f"{name}_ORIG", None)
        parts = (original if original is not None else os.environ.get(name, "")).split(os.pathsep)
        kept = [part for part in parts if part and not os.path.normcase(os.path.normpath(part)).startswith(folder)]
        if kept:
            os.environ[name] = os.pathsep.join(kept)
        else:
            os.environ.pop(name, None)
    if platform.system() == "Windows":
        import ctypes

        ctypes.WinDLL("kernel32").SetDllDirectoryW(None)


def launch_command() -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable]
    if HELPER_PATH.exists():
        return ["mxmouse"]
    python = Path(sys.executable)
    windowless = python.with_name("pythonw.exe")
    launcher = Path(__file__).resolve().parents[2] / "run_mxmouse.py"
    return [str(windowless if windowless.exists() else python), str(launcher)]
