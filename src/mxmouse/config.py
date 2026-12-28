from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from .device import DEFAULT_DEVICE_NAMES

SCHEMA_VERSION = 2

RING_MIN, RING_MAX = 3, 8
DEFAULT_RING = (
    "play_pause",
    "copy",
    "paste",
    "lock_screen",
    "task_view",
    "screenshot",
    "emoji",
    "file_explorer",
)


def xdg_config_home() -> Path:
    override = os.environ.get("XDG_CONFIG_HOME")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".config"


def default_config_path() -> Path:
    return xdg_config_home() / "mxmouse" / "config.json"


@dataclass
class GestureSettings:
    enabled: bool = True
    threshold: int = 55
    click_action: str = "show_desktop"
    actions: dict[str, str] = field(
        default_factory=lambda: {
            "up": "terminal",
            "down": "show_desktop",
            "left": "back",
            "right": "forward",
        }
    )


@dataclass
class ThumbWheelSettings:
    mode: str = "horizontal_scroll"
    invert: bool = False
    interval: int = 6
    axis_multiplier: float = 1.0


@dataclass
class ScrollSettings:
    hires: bool = True
    invert: bool = False
    smartshift: bool = True
    smartshift_threshold: int = 30
    smartshift_torque: int = 75
    dpi: int = 1600
    adopted: bool = False


@dataclass
class HapticSettings:
    level: int = 45
    force: int = 38
    events: dict[str, int] = field(
        default_factory=lambda: {
            "ring_open": 0, "ring_hover": 4, "ring_select": 1, "gesture": 0,
            "drag_start": -1, "drag_drop": 3, "window_edge": 4, "window_snap": 0, "window_drop": -1, "close_hover": -1,
        }
    )
    desktop: bool = False


@dataclass
class RingSettings:
    items: list[str] = field(default_factory=lambda: list(DEFAULT_RING))


@dataclass
class AppConfig:
    schema_version: int = SCHEMA_VERSION
    device_names: list[str] = field(default_factory=lambda: list(DEFAULT_DEVICE_NAMES))
    button_actions: dict[str, str] = field(
        default_factory=lambda: {
            "gesture": "show_desktop",
            "forward": "forward",
            "back": "back",
            "middle": "middle_click",
            "smartshift": "toggle_smartshift",
            "haptic": "actions_ring",
        }
    )
    gestures: GestureSettings = field(default_factory=GestureSettings)
    thumbwheel: ThumbWheelSettings = field(default_factory=ThumbWheelSettings)
    scroll: ScrollSettings = field(default_factory=ScrollSettings)
    haptics: HapticSettings = field(default_factory=HapticSettings)
    ring: RingSettings = field(default_factory=RingSettings)
    images: dict[str, str] = field(default_factory=dict)
    language: str = ""
    backend: str = "native"

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AppConfig":
        data = migrate_config(data)
        return cls(
            schema_version=int(data.get("schema_version", SCHEMA_VERSION)),
            device_names=list(data.get("device_names", DEFAULT_DEVICE_NAMES)),
            button_actions=dict(data.get("button_actions", {})),
            gestures=_build(GestureSettings, data.get("gestures")),
            thumbwheel=_build(ThumbWheelSettings, data.get("thumbwheel")),
            scroll=_build(ScrollSettings, data.get("scroll")),
            haptics=_build(HapticSettings, data.get("haptics")),
            ring=_build(RingSettings, data.get("ring")),
            images=dict(data.get("images", {})),
            language=str(data.get("language", "")),
            backend=str(data.get("backend", "native")),
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _build(cls: type, data: Any) -> Any:
    known = {item.name for item in fields(cls)}
    return cls(**{key: value for key, value in dict(data or {}).items() if key in known})


def migrate_config(data: dict[str, Any]) -> dict[str, Any]:
    if not data:
        return AppConfig().to_dict()

    if "Button 1" in data or "Button 5" in data:
        migrated = AppConfig()
        button_1 = data.get("Button 1", {})
        if isinstance(button_1, dict):
            migrated.button_actions["gesture"] = _legacy_action_to_id(button_1.get("action", ""))
            migrated.gestures.enabled = bool(button_1.get("gestures_enabled", False))
            migrated.gestures.actions = {
                "up": _legacy_action_to_id(button_1.get("gesture_up", "")),
                "down": _legacy_action_to_id(button_1.get("gesture_down", "")),
                "left": _legacy_action_to_id(button_1.get("gesture_left", "")),
                "right": _legacy_action_to_id(button_1.get("gesture_right", "")),
            }
        else:
            migrated.button_actions["gesture"] = _legacy_action_to_id(button_1)

        migrated.button_actions["forward"] = _legacy_action_to_id(data.get("Button 2", "forward"))
        migrated.button_actions["back"] = _legacy_action_to_id(data.get("Button 3", "back"))
        migrated.button_actions["middle"] = _legacy_action_to_id(data.get("Button 4", "middle_click"))
        button_5 = data.get("Button 5", {})
        if isinstance(button_5, dict):
            migrated.thumbwheel.invert = bool(button_5.get("inverted", False))
            migrated.thumbwheel.interval = _sensitivity_to_interval(int(button_5.get("sensitivity", 100)))
            migrated.thumbwheel.mode = _legacy_wheel_mode(str(button_5.get("function", "")))
        return migrated.to_dict()

    default = AppConfig().to_dict()
    merged = _deep_merge(default, data)
    if int(data.get("schema_version", 1)) < 2:
        merged["scroll"]["adopted"] = "scroll" in data
        if int(merged["thumbwheel"]["interval"]) <= 1:
            merged["thumbwheel"]["interval"] = ThumbWheelSettings.interval
        names = merged["device_names"]
        merged["device_names"] = names + [name for name in DEFAULT_DEVICE_NAMES if name not in names]
    merged["schema_version"] = SCHEMA_VERSION
    return merged


def _deep_merge(base: dict[str, Any], extra: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in extra.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _legacy_action_to_id(value: Any) -> str:
    if not isinstance(value, str) or not value:
        return "none"
    text = value.removeprefix("Command:").strip().lower()
    mapping = {
        "copy": "copy",
        "paste": "paste",
        "volume up": "volume_up",
        "volume down": "volume_down",
        "mute": "mute",
        "undo": "undo",
        "redo": "redo",
        "scroll left": "none",
        "scroll right": "none",
        "left click": "left_click",
        "right click": "right_click",
        "forward": "forward",
        "back": "back",
        "open terminal": "terminal",
        "show desktop": "show_desktop",
        "close window": "close_window",
    }
    return mapping.get(text, "none")


def _legacy_wheel_mode(value: str) -> str:
    normalized = value.strip().lower()
    if normalized == "volume control":
        return "volume"
    if normalized == "zoom":
        return "zoom"
    return "horizontal_scroll"


def _sensitivity_to_interval(value: int) -> int:
    clamped = max(50, min(value, 200))
    return max(1, min(12, round(16 - clamped / 13)))


class ConfigStore:
    def __init__(self, path: Path | None = None):
        self.import_legacy = path is None
        self.path = path or default_config_path()

    def load(self) -> AppConfig:
        if not self.path.exists():
            legacy_path = Path.home() / ".mxmaster3s" / "actions.json"
            if self.import_legacy and legacy_path.exists():
                with legacy_path.open("r", encoding="utf-8") as handle:
                    config = AppConfig.from_dict(json.load(handle))
            else:
                config = AppConfig()
            self.save(config)
            return config
        with self.path.open("r", encoding="utf-8") as handle:
            return AppConfig.from_dict(json.load(handle))

    def save(self, config: AppConfig) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(config.to_dict(), indent=2, sort_keys=True)
        with NamedTemporaryFile("w", encoding="utf-8", dir=self.path.parent, delete=False) as handle:
            handle.write(payload)
            handle.write("\n")
            temp_name = handle.name
        Path(temp_name).replace(self.path)
