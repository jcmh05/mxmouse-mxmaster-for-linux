from __future__ import annotations

import ast
import platform
import shutil
import subprocess
from dataclasses import dataclass

from .actions import COMMAND_PREFIX, is_custom_command
from .config import AppConfig
from .i18n import tr


@dataclass(frozen=True)
class CommandShortcut:
    slot_id: str
    name: str
    keys: tuple[str, ...]
    accelerator: str
    path: str


COMMAND_SHORTCUTS: dict[str, CommandShortcut] = {
    "gesture_click": CommandShortcut(
        "gesture_click",
        "MXMouse gesture click",
        ("KEY_F13",),
        "F13",
        "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/mxmouse-gesture-click/",
    ),
    "gesture_up": CommandShortcut(
        "gesture_up",
        "MXMouse gesture up",
        ("KEY_F14",),
        "F14",
        "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/mxmouse-gesture-up/",
    ),
    "gesture_down": CommandShortcut(
        "gesture_down",
        "MXMouse gesture down",
        ("KEY_F15",),
        "F15",
        "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/mxmouse-gesture-down/",
    ),
    "gesture_left": CommandShortcut(
        "gesture_left",
        "MXMouse gesture left",
        ("KEY_F16",),
        "F16",
        "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/mxmouse-gesture-left/",
    ),
    "gesture_right": CommandShortcut(
        "gesture_right",
        "MXMouse gesture right",
        ("KEY_F17",),
        "F17",
        "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/mxmouse-gesture-right/",
    ),
}

MXMOUSE_SHORTCUT_PREFIX = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/mxmouse-"


def custom_command_action(command: str) -> str:
    command = command.strip()
    return f"{COMMAND_PREFIX}{command}" if command else "none"


def custom_command(action_id: str) -> str:
    if not is_custom_command(action_id):
        return ""
    return action_id[len(COMMAND_PREFIX) :].strip()


def gesture_shortcut_slot(direction: str) -> CommandShortcut:
    normalized = direction.lower()
    if normalized == "none":
        normalized = "click"
    return COMMAND_SHORTCUTS[f"gesture_{normalized}"]


class CommandShortcutManager:
    def sync(self, config: AppConfig) -> str:
        if platform.system() != "Linux" or shutil.which("gsettings") is None:
            return tr("Los comandos personalizados solo funcionan en GNOME.")

        try:
            desired = self._desired_shortcuts(config)
            current_paths = self._get_custom_keybinding_paths()
            keep_paths = [
                path
                for path in current_paths
                if not path.startswith(MXMOUSE_SHORTCUT_PREFIX) or path in desired
            ]
            merged_paths = list(dict.fromkeys(keep_paths + list(desired.keys())))
            self._set_custom_keybinding_paths(merged_paths)

            for shortcut, command in desired.values():
                schema = f"org.gnome.settings-daemon.plugins.media-keys.custom-keybinding:{shortcut.path}"
                _run_gsettings(["set", schema, "name", _gvariant_string(shortcut.name)])
                _run_gsettings(["set", schema, "command", _gvariant_string(command)])
                _run_gsettings(["set", schema, "binding", _gvariant_string(shortcut.accelerator)])
        except Exception as exc:
            return tr("No se pudieron sincronizar los comandos personalizados: {0}", exc)

        return tr("Comandos personalizados sincronizados: {0}", len(desired))

    def _desired_shortcuts(self, config: AppConfig) -> dict[str, tuple[CommandShortcut, str]]:
        desired: dict[str, tuple[CommandShortcut, str]] = {}
        click_command = custom_command(config.gestures.click_action)
        if click_command:
            shortcut = COMMAND_SHORTCUTS["gesture_click"]
            desired[shortcut.path] = (shortcut, click_command)

        for direction, action in config.gestures.actions.items():
            command = custom_command(action)
            if command:
                shortcut = COMMAND_SHORTCUTS[f"gesture_{direction}"]
                desired[shortcut.path] = (shortcut, command)
        return desired

    def _get_custom_keybinding_paths(self) -> list[str]:
        completed = _run_gsettings(
            ["get", "org.gnome.settings-daemon.plugins.media-keys", "custom-keybindings"]
        )
        raw = completed.strip()
        if raw in {"@as []", "[]"}:
            return []
        if raw.startswith("@as "):
            raw = raw[4:]
        parsed = ast.literal_eval(raw)
        return [str(path) for path in parsed]

    def _set_custom_keybinding_paths(self, paths: list[str]) -> None:
        value = "[" + ", ".join(_gvariant_string(path) for path in paths) + "]"
        _run_gsettings(["set", "org.gnome.settings-daemon.plugins.media-keys", "custom-keybindings", value])


def _run_gsettings(args: list[str]) -> str:
    return subprocess.check_output(["gsettings", *args], text=True, stderr=subprocess.STDOUT, timeout=5)


def _gvariant_string(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace("'", "\\'")
    return f"'{escaped}'"
