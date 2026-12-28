from __future__ import annotations

from dataclasses import dataclass

from .actions import KEYS_PREFIX, custom_keys, get_action, key_list
from .config import AppConfig
from .custom_commands import gesture_shortcut_slot, is_custom_command
from .device import MX_MASTER_3, model_for_name


@dataclass(frozen=True)
class RenderedConfig:
    text: str
    device_count: int


def render_logid_config(config: AppConfig) -> RenderedConfig:
    devices = [name.strip() for name in config.device_names if name.strip()]
    if not devices:
        devices = ["MX Master 3S"]

    blocks = [_render_device(name, config) for name in devices]
    text = "devices: (\n" + ",\n".join(blocks) + "\n);\n"
    return RenderedConfig(text=text, device_count=len(blocks))


def _render_device(name: str, config: AppConfig) -> str:
    lines = [
        "{",
        f'  name: "{_escape(name)}";',
        "  dpi: %d;" % max(200, min(int(config.scroll.dpi), 8000)),
        "  smartshift:",
        "  {",
        f"    on: {_bool(config.scroll.smartshift)};",
        f"    threshold: {max(1, min(int(config.scroll.smartshift_threshold), 255))};",
        f"    default_threshold: {max(1, min(int(config.scroll.smartshift_threshold), 255))};",
        "  };",
        "  hiresscroll:",
        "  {",
        f"    hires: {_bool(config.scroll.hires)};",
        f"    invert: {_bool(config.scroll.invert)};",
        "    target: false;",
        "  };",
        _render_thumbwheel(config),
        _render_buttons(name, config),
        "}",
    ]
    return "\n".join(lines)


def _render_buttons(name: str, config: AppConfig) -> str:
    button_blocks: list[str] = []
    model = model_for_name(name) or MX_MASTER_3
    for button in model.buttons:
        if button.cid is None:
            continue
        if button.kind == "gesture" and config.gestures.enabled:
            action = _render_gesture_action(config, "      ")
        elif button.kind == "gesture":
            action = render_action(config.gestures.click_action, "      ", "gesture_click")
        else:
            action_id = config.button_actions.get(button.button_id, "default")
            action = render_action(action_id, "      ")
        if action is None:
            continue
        block = [
            "    {",
            f"      cid: 0x{button.cid:x};",
            "      action =",
            action,
            "    }",
        ]
        button_blocks.append("\n".join(block))

    if not button_blocks:
        return "  buttons: ( );"
    return "  buttons: (\n" + ",\n".join(button_blocks) + "\n  );"


def _render_gesture_action(config: AppConfig, indent: str) -> str:
    lines = [
        indent + "{",
        indent + '  type: "Gestures";',
        indent + "  gestures: (",
    ]
    for direction in ("up", "down", "left", "right"):
        action_id = config.gestures.actions.get(direction, "none")
        lines.extend(
            _render_gesture_block(
                direction.title(),
                "OnRelease",
                action_id,
                max(1, int(config.gestures.threshold)),
                indent + "    ",
            )
        )
        lines[-1] += ","

    click_action = config.gestures.click_action or config.button_actions.get("gesture", "none")
    if click_action == "none":
        lines.extend(
            [
                indent + "    {",
                indent + '      direction: "None";',
                indent + '      mode: "NoPress";',
                indent + "    }",
            ]
        )
    else:
        lines.extend(
            _render_gesture_block(
                "None",
                "OnRelease",
                click_action,
                max(1, int(config.gestures.threshold)),
                indent + "    ",
            )
        )
    lines.extend([indent + "  );", indent + "};"])
    return "\n".join(lines)


def _render_gesture_block(
    direction: str, mode: str, action_id: str, threshold: int, indent: str
) -> list[str]:
    slot = gesture_shortcut_slot(direction)
    action = render_action(action_id, indent + "  ", slot.slot_id) or render_action("none", indent + "  ")
    return [
        indent + "{",
        indent + f'  direction: "{direction}";',
        indent + f"  threshold: {threshold};",
        indent + f'  mode: "{mode}";',
        indent + "  action =",
        action,
        indent + "}",
    ]


def _render_thumbwheel(config: AppConfig) -> str:
    wheel = config.thumbwheel
    mode = wheel.mode
    interval = max(1, min(int(wheel.interval), 30))

    if mode in {"disabled", "horizontal_scroll"}:
        return "\n".join(
            [
                "  thumbwheel:",
                "  {",
                "    divert: false;",
                f"    invert: {_bool(wheel.invert)};",
                "  };",
            ]
        )

    left_action, right_action = {
        "volume": ("volume_down", "volume_up"),
        "zoom": ("zoom_out", "zoom_in"),
        "browser_tabs": ("previous_tab", "next_tab"),
    }.get(mode, ("volume_down", "volume_up"))

    if left_action == "previous_tab":
        left_fragment = _render_keypress(("KEY_LEFTCTRL", "KEY_LEFTSHIFT", "KEY_TAB"), "      ")
        right_fragment = _render_keypress(("KEY_LEFTCTRL", "KEY_TAB"), "      ")
    else:
        left_fragment = render_action(left_action, "      ") or render_action("none", "      ")
        right_fragment = render_action(right_action, "      ") or render_action("none", "      ")

    return "\n".join(
        [
            "  thumbwheel:",
            "  {",
            "    divert: true;",
            f"    invert: {_bool(wheel.invert)};",
            "    left:",
            "    {",
            f"      interval: {interval};",
            '      mode: "OnInterval";',
            "      action =",
            left_fragment,
            "    };",
            "    right:",
            "    {",
            f"      interval: {interval};",
            '      mode: "OnInterval";',
            "      action =",
            right_fragment,
            "    };",
            "  };",
        ]
    )


def render_action(action_id: str, indent: str = "", command_slot: str | None = None) -> str | None:
    if is_custom_command(action_id):
        if not command_slot:
            return indent + '{ type: "None"; };'
        shortcut = gesture_shortcut_slot(command_slot.removeprefix("gesture_"))
        return _render_keypress(shortcut.keys, indent)

    if action_id.startswith(KEYS_PREFIX):
        return _render_keypress(custom_keys(action_id), indent)

    action = get_action(action_id)
    if action.logiops_type in {"Default", "ActionsRing"}:
        return None
    if action.logiops_type == "None":
        return indent + '{ type: "None"; };'
    if action.logiops_type == "Keypress":
        return _render_keypress(action.keys, indent)
    if action.logiops_type == "ToggleSmartShift":
        return indent + '{ type: "ToggleSmartShift"; };'
    if action.logiops_type == "ToggleHiresScroll":
        return indent + '{ type: "ToggleHiresScroll"; };'
    if action.logiops_type == "CycleDPI":
        dpis = ", ".join(str(dpi) for dpi in action.dpis)
        return indent + f'{{ type: "CycleDPI"; dpis: [{dpis}]; }};'
    if action.logiops_type == "ChangeHost":
        host = action.host
        if isinstance(host, str):
            return indent + f'{{ type: "ChangeHost"; host: "{_escape(host)}"; }};'
        return indent + f'{{ type: "ChangeHost"; host: {host}; }};'
    return indent + '{ type: "None"; };'


def _render_keypress(keys: tuple[str, ...], indent: str) -> str:
    return indent + f'{{ type: "Keypress"; keys: [{key_list(keys)}]; }};'


def _bool(value: bool) -> str:
    return "true" if value else "false"


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"')
