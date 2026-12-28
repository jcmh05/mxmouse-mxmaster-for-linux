from __future__ import annotations

import copy
import logging
import queue
import struct
import threading
import time
from dataclasses import dataclass, replace
from typing import Any, Callable

from .actions import APP_PREFIX, COMMAND_PREFIX, KEYS_PREFIX, OPEN_PREFIX, custom_keys, custom_payload, get_action
from .apps import launch_app
from .config import AppConfig
from .desktop_events import DESKTOP_EVENTS, DesktopEvents
from .device import DeviceModel, model_for_name
from .hidpp import Device, DeviceGone, Feature, HidppError, Notification, find_device
from .input import BUTTONS as MOUSE_BUTTONS
from .input import IS_WINDOWS, InputInjector, open_target, run_command
from .system import conflicting_program

log = logging.getLogger(__name__)

WAVEFORMS: tuple[tuple[int, str], ...] = (
    (0, "Cambio nítido"),
    (1, "Cambio suave"),
    (2, "Choque nítido"),
    (3, "Choque suave"),
    (4, "Choque sutil"),
    (27, "Susurro"),
    (12, "Toque"),
    (7, "Completado"),
    (5, "Alerta alegre"),
    (6, "Alerta enfadada"),
    (8, "Cuadrada"),
    (9, "Onda"),
    (10, "Fuegos artificiales"),
    (11, "Frenética"),
    (13, "Tintineo"),
    (14, "Timbre"),
)

RETRY_SECONDS = 2.0
INPUT_DENIED = "input-denied"
CONFLICT_SECONDS = 5.0
BATTERY_SECONDS = 120.0
RECEIVER_SCAN_EVERY = 5

THUMBWHEEL_ACTIONS = {
    "volume": ("volume_down", "volume_up"),
    "zoom": ("zoom_out", "zoom_in"),
    "browser_tabs": ("previous_tab", "next_tab"),
}


MAX_DPI = 8000


@dataclass(frozen=True)
class EngineState:
    status: str = "searching"
    detail: str = ""
    model_id: str = ""
    battery: int | None = None
    charging: bool = False
    host: int = 0
    host_names: tuple[str, ...] = ()
    max_dpi: int = MAX_DPI


def gesture_direction(dx: int, dy: int, threshold: float) -> str | None:
    if max(abs(dx), abs(dy)) < threshold:
        return None
    if abs(dx) >= abs(dy):
        return "right" if dx > 0 else "left"
    return "down" if dy > 0 else "up"


class Engine:
    def __init__(self, config: AppConfig, *, ignore_conflicts: bool = False, injector: InputInjector | None = None):
        self.on_state: Callable[[EngineState], None] = lambda _state: None
        self.on_adopt: Callable[[dict[str, Any]], None] = lambda _values: None
        self.on_ring: Callable[[bool], None] = lambda _pressed: None
        self.on_open_settings: Callable[[], None] = lambda: None
        self.state = EngineState()
        self._config = copy.deepcopy(config)
        self._ignore_conflicts = ignore_conflicts
        self._injector = injector or InputInjector()
        self._jobs: queue.Queue[Callable[[], None]] = queue.Queue()
        self._running = False
        self._thread: threading.Thread | None = None
        self._device: Device | None = None
        self._model: DeviceModel | None = None
        self._max_dpi = MAX_DPI
        self._attempt = 0
        self._next_battery = 0.0
        self._next_conflict_check = 0.0
        self._diverted: set[int] = set()
        self._pressed: list[int] = []
        self._gesture: list[int] | None = None
        self._gesture_fired = False
        self._wheel = 0
        self._desktop = DesktopEvents(self.play_event)

    def start(self) -> None:
        self._running = True
        self._watch_desktop()
        self._thread = threading.Thread(target=self._run, name="mxmouse-engine", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if self._thread is None:
            return
        self._desktop.set_events(())
        self._jobs.put(self._shutdown)
        self._thread.join(timeout=5)
        self._thread = None

    def apply(self, config: AppConfig) -> None:
        snapshot = copy.deepcopy(config)
        self._jobs.put(lambda: self._set_config(snapshot))

    def play(self, waveform: int) -> None:
        self._jobs.put(lambda: self._play(waveform))

    def play_event(self, event: str) -> None:
        self._jobs.put(lambda: self._play_event(event))

    def run_action(self, action_id: str) -> None:
        self._jobs.put(lambda: self._execute(action_id))

    def switch_host(self, host: int) -> None:
        self._jobs.put(lambda: self._change_host(host))

    def _run(self) -> None:
        while self._running:
            if self._device is None and not self._try_connect():
                wait = RETRY_SECONDS
            else:
                wait = 1.0
            deadline = time.monotonic() + wait
            while self._running:
                try:
                    job = self._jobs.get(timeout=max(0.0, deadline - time.monotonic()))
                except queue.Empty:
                    break
                self._guard(job)
                if self._device is not None and time.monotonic() >= deadline:
                    break
            if self._device is not None:
                self._guard(self._housekeeping)

    def _guard(self, job: Callable[[], None]) -> None:
        try:
            job()
        except DeviceGone:
            self._disconnect()
        except HidppError as exc:
            log.warning("HID++ request failed: %s", exc)
        except OSError as exc:
            log.warning("Action failed: %s", exc)
            if isinstance(exc, PermissionError):
                self._publish(detail=INPUT_DENIED)
        except Exception:
            log.exception("Unexpected engine error")

    def _housekeeping(self) -> None:
        now = time.monotonic()
        if now >= self._next_conflict_check:
            self._next_conflict_check = now + CONFLICT_SECONDS
            if self._conflict():
                self._disconnect()
                return
        if now >= self._next_battery:
            self._next_battery = now + BATTERY_SECONDS
            self._read_battery()

    def _conflict(self) -> str | None:
        return None if self._ignore_conflicts else conflicting_program()

    def _try_connect(self) -> bool:
        program = self._conflict()
        if program:
            self._publish(EngineState("conflict", program))
            return False
        self._attempt += 1
        scan_receivers = self._attempt % RECEIVER_SCAN_EVERY == 1
        try:
            found = find_device(lambda name: model_for_name(name) is not None, scan_receivers)
        except PermissionError:
            self._publish(EngineState("denied"))
            return False
        except OSError as exc:
            log.info("Device scan failed: %s", exc)
            found = None
        if found is None:
            self._publish(EngineState("searching"))
            return False
        device, name = found
        self._device, self._model = device, model_for_name(name)
        device.connection.on_notification = lambda event: self._jobs.put(lambda: self._notify(device, event))
        device.connection.on_closed = lambda: self._jobs.put(lambda: self._lost(device))
        self._attempt = 0
        self._next_battery = time.monotonic() + BATTERY_SECONDS
        try:
            self._max_dpi = self._read_max_dpi()
            self._configure()
            self._read_battery()
            host, names = self._read_hosts()
        except HidppError as exc:
            log.warning("Could not configure %s: %s", name, exc)
            self._disconnect()
            return False
        assert self._model is not None
        self._publish(
            status="connected",
            detail=name.replace("_", " "),
            model_id=self._model.model_id,
            host=host,
            host_names=names,
            max_dpi=self._max_dpi,
        )
        return True

    def _lost(self, device: Device) -> None:
        if device is self._device:
            self._disconnect()

    def _disconnect(self) -> None:
        device, self._device = self._device, None
        self._reset_input_state()
        self._diverted.clear()
        if device is not None:
            device.connection.close()
        self._publish(EngineState("searching"))

    def _shutdown(self) -> None:
        self._running = False
        if self._device is not None:
            try:
                self._release_controls()
            except HidppError as exc:
                log.info("Could not restore the buttons: %s", exc)
            self._device.connection.close()
            self._device = None

    def _publish(self, state: EngineState | None = None, **changes: Any) -> None:
        new = state if state is not None else replace(self.state, **changes)
        if new != self.state:
            log.info("state %s %s", new.status, new.detail)
            self.state = new
            self.on_state(new)

    def _set_config(self, config: AppConfig) -> None:
        self._config = config
        self._watch_desktop()
        if self._device is not None:
            self._configure()

    def _watch_desktop(self) -> None:
        haptics = self._config.haptics
        active = haptics.desktop and haptics.level > 0
        self._desktop.set_events(name for name in DESKTOP_EVENTS if active and haptics.events.get(name, -1) >= 0)

    def _configure(self) -> None:
        self._reset_input_state()
        if not self._config.scroll.adopted:
            self.on_adopt(self._read_settings())
        else:
            for step in (self._write_dpi, self._write_wheel, self._write_haptics):
                try:
                    step()
                except DeviceGone:
                    raise
                except HidppError as exc:
                    log.warning("%s: %s", step.__name__, exc)
        self._write_thumbwheel()
        self._write_controls()

    def _read_settings(self) -> dict[str, Any]:
        device = self._require_device()
        values: dict[str, Any] = {}
        if device.has(Feature.DPI):
            values["dpi"] = int.from_bytes(device.call(Feature.DPI, 2, 0)[1:3], "big")
        if device.has(Feature.SMARTSHIFT_ENHANCED):
            _, threshold, torque = device.call(Feature.SMARTSHIFT_ENHANCED, 1)[:3]
            values["smartshift_torque"] = torque
        elif device.has(Feature.SMARTSHIFT):
            threshold = device.call(Feature.SMARTSHIFT, 0)[1]
        else:
            threshold = 0
        if threshold:
            values["smartshift"] = threshold != 0xFF
            if threshold != 0xFF:
                values["smartshift_threshold"] = threshold
        if device.has(Feature.HIRES_WHEEL):
            values["invert"] = bool(device.call(Feature.HIRES_WHEEL, 1)[0] & 0x04)
        if device.has(Feature.HAPTIC):
            enabled, level = device.call(Feature.HAPTIC, 1)[:2]
            values["haptic_level"] = level if enabled & 1 else 0
        if device.has(Feature.FORCE_BUTTON):
            low, high = self._force_range()
            current = int.from_bytes(device.call(Feature.FORCE_BUTTON, 2, 0)[:2], "big")
            values["force"] = round(100 * (current - low) / max(1, high - low))
        return values

    def _read_max_dpi(self) -> int:
        try:
            reply = self._require_device().call(Feature.DPI, 1, 0)
        except DeviceGone:
            raise
        except HidppError:
            return MAX_DPI
        values = [int.from_bytes(reply[index : index + 2], "big") for index in range(1, len(reply) - 1, 2)]
        return max((value for value in values if value < 0xE000), default=0) or MAX_DPI

    def _write_dpi(self) -> None:
        device = self._require_device()
        if device.has(Feature.DPI):
            dpi = max(200, min(int(self._config.scroll.dpi), self._max_dpi))
            device.call(Feature.DPI, 3, 0, dpi >> 8, dpi & 0xFF)

    def _write_wheel(self) -> None:
        device = self._require_device()
        scroll = self._config.scroll
        threshold = max(1, min(int(scroll.smartshift_threshold), 254)) if scroll.smartshift else 0xFF
        if device.has(Feature.SMARTSHIFT_ENHANCED):
            mode = device.call(Feature.SMARTSHIFT_ENHANCED, 1)[0]
            torque = max(1, min(int(scroll.smartshift_torque), 100))
            device.call(Feature.SMARTSHIFT_ENHANCED, 2, mode, threshold, torque)
        elif device.has(Feature.SMARTSHIFT):
            device.call(Feature.SMARTSHIFT, 1, 0, threshold, threshold)
        if device.has(Feature.HIRES_WHEEL):
            mode = device.call(Feature.HIRES_WHEEL, 1)[0] & 0x02
            device.call(Feature.HIRES_WHEEL, 2, mode | (0x04 if scroll.invert else 0))

    def _write_haptics(self) -> None:
        device = self._require_device()
        haptics = self._config.haptics
        if device.has(Feature.HAPTIC):
            level = max(0, min(int(haptics.level), 100))
            device.call(Feature.HAPTIC, 2, int(level > 0), level or 50)
        if device.has(Feature.FORCE_BUTTON):
            low, high = self._force_range()
            force = low + (high - low) * max(0, min(int(haptics.force), 100)) // 100
            device.call(Feature.FORCE_BUTTON, 3, 0, force >> 8, force & 0xFF)

    def _force_range(self) -> tuple[int, int]:
        reply = self._require_device().call(Feature.FORCE_BUTTON, 1, 0)
        _, _, high, low = struct.unpack(">HHHH", reply[:8])
        return low, high

    def _write_thumbwheel(self) -> None:
        device = self._require_device()
        if device.has(Feature.THUMB_WHEEL):
            wheel = self._config.thumbwheel
            divert = wheel.mode in THUMBWHEEL_ACTIONS
            device.call(Feature.THUMB_WHEEL, 2, int(divert), int(wheel.invert and not divert))

    def _write_controls(self) -> None:
        assert self._model is not None
        for button in self._model.buttons:
            if button.cid is None:
                continue
            if button.kind == "gesture":
                gestures = self._config.gestures
                divert = gestures.enabled or gestures.click_action != "default"
                self._divert(button.cid, divert, raw_xy=gestures.enabled)
            else:
                action = self._config.button_actions.get(button.button_id, "default")
                self._divert(button.cid, action not in ("default", button.native_action))

    def _divert(self, cid: int, divert: bool, raw_xy: bool = False) -> None:
        flags = 0x22 | (0x01 if divert else 0) | (0x10 if raw_xy and divert else 0)
        try:
            self._require_device().call(Feature.CONTROLS, 3, cid >> 8, cid & 0xFF, flags)
        except DeviceGone:
            raise
        except HidppError as exc:
            log.warning("Control 0x%x cannot be configured: %s", cid, exc)
            return
        (self._diverted.add if divert else self._diverted.discard)(cid)

    def _release_controls(self) -> None:
        for cid in list(self._diverted):
            self._divert(cid, False)
        device = self._require_device()
        if device.has(Feature.THUMB_WHEEL):
            device.call(Feature.THUMB_WHEEL, 2, 0, int(self._config.thumbwheel.invert))

    def _require_device(self) -> Device:
        if self._device is None:
            raise HidppError("no device connected")
        return self._device

    def _read_battery(self) -> None:
        device = self._require_device()
        if device.has(Feature.UNIFIED_BATTERY):
            self._on_battery(device.call(Feature.UNIFIED_BATTERY, 1), unified=True)
        elif device.has(Feature.BATTERY_STATUS):
            self._on_battery(device.call(Feature.BATTERY_STATUS, 0), unified=False)

    def _on_battery(self, data: bytes, unified: bool) -> None:
        charging = data[2] in ((1, 2, 3) if unified else (1, 2, 3, 4))
        self._publish(battery=min(100, data[0]), charging=charging)

    def _read_hosts(self) -> tuple[int, tuple[str, ...]]:
        device = self._require_device()
        if not device.has(Feature.CHANGE_HOST):
            return 0, ()
        count, current = device.call(Feature.CHANGE_HOST, 0)[:2]
        names = []
        for host in range(count):
            try:
                names.append(self._host_name(device, host))
            except DeviceGone:
                raise
            except HidppError:
                names.append("")
        return current, tuple(names)

    @staticmethod
    def _host_name(device: Device, host: int) -> str:
        if not device.has(Feature.HOSTS_INFO):
            return ""
        info = device.call(Feature.HOSTS_INFO, 1, host)
        paired, length = info[1], info[4]
        name = b""
        while paired and len(name) < length:
            chunk = device.call(Feature.HOSTS_INFO, 3, host, len(name))[2:]
            name += chunk[: length - len(name)]
        return name.rstrip(b"\0").decode("utf-8", "replace")

    def _notify(self, device: Device, event: Notification) -> None:
        if device is not self._device or event.device_number != device.number:
            return
        index = event.feature_index
        if index == device.feature_index(Feature.CONTROLS):
            if event.event == 0:
                self._on_buttons([cid for cid in struct.unpack(">4H", event.data[:8]) if cid])
            elif event.event == 1:
                self._on_raw_xy(*struct.unpack(">2h", event.data[:4]))
        elif index == device.feature_index(Feature.THUMB_WHEEL):
            self._on_thumbwheel(struct.unpack(">h", event.data[:2])[0])
        elif index == device.feature_index(Feature.UNIFIED_BATTERY):
            self._on_battery(event.data, unified=True)
        elif index == device.feature_index(Feature.WIRELESS_STATUS):
            self._configure()

    def _on_buttons(self, pressed: list[int]) -> None:
        previous, self._pressed = self._pressed, pressed
        for cid in previous:
            if cid not in pressed:
                self._on_button(cid, False)
        for cid in pressed:
            if cid not in previous:
                self._on_button(cid, True)

    def _on_button(self, cid: int, down: bool) -> None:
        assert self._model is not None
        button = next((item for item in self._model.buttons if item.cid == cid), None)
        if button is None or cid not in self._diverted:
            return
        log.info("%s %s", button.button_id, "down" if down else "up")
        if button.kind == "gesture" and self._config.gestures.enabled:
            self._on_gesture_button(down)
        elif button.kind == "gesture":
            self._trigger(self._config.gestures.click_action, down)
        else:
            self._trigger(self._config.button_actions.get(button.button_id, "default"), down)

    def _on_gesture_button(self, down: bool) -> None:
        if down:
            self._gesture = [0, 0]
            self._gesture_fired = False
            return
        if self._gesture is not None and not self._gesture_fired:
            self._execute(self._config.gestures.click_action)
        self._gesture = None

    def _on_raw_xy(self, dx: int, dy: int) -> None:
        if self._gesture is None or self._gesture_fired:
            return
        self._gesture[0] += dx
        self._gesture[1] += dy
        threshold = max(1, self._config.gestures.threshold) * min(self._config.scroll.dpi, self._max_dpi) / 1000
        direction = gesture_direction(*self._gesture, threshold)
        if direction:
            self._gesture_fired = True
            action = self._config.gestures.actions.get(direction, "none")
            if action != "none":
                self._play_event("gesture")
                self._execute(action)

    def _on_thumbwheel(self, rotation: int) -> None:
        wheel = self._config.thumbwheel
        if wheel.mode not in THUMBWHEEL_ACTIONS or not rotation:
            return
        if (rotation > 0) != (self._wheel > 0):
            self._wheel = 0
        self._wheel += rotation
        step = max(1, int(wheel.interval))
        backward, forward = THUMBWHEEL_ACTIONS[wheel.mode]
        if wheel.invert:
            backward, forward = forward, backward
        while abs(self._wheel) >= step:
            positive = self._wheel > 0
            self._wheel += -step if positive else step
            self._execute(forward if positive else backward)

    def _reset_input_state(self) -> None:
        self._gesture_fired = True
        if self._model is not None:
            self._on_buttons([])
        self._gesture = None
        self._wheel = 0

    def _trigger(self, action_id: str, down: bool) -> None:
        if action_id == "actions_ring":
            self._show_ring(down)
            return
        keys = get_action(action_id).keys
        if keys and keys[0] in MOUSE_BUTTONS:
            (self._injector.press if down else self._injector.release)(keys)
        elif down:
            self._execute(action_id)

    def _show_ring(self, pressed: bool) -> None:
        self.on_ring(pressed)
        if pressed:
            self._play_event("ring_open")

    def _execute(self, action_id: str) -> None:
        log.info("action %s", action_id.split(":", 1)[0])
        if action_id.startswith(KEYS_PREFIX):
            self._injector.tap(custom_keys(action_id))
            return
        if action_id.startswith(COMMAND_PREFIX):
            run_command(custom_payload(action_id))
            return
        if action_id.startswith(APP_PREFIX):
            launch_app(action_id)
            return
        if action_id.startswith(OPEN_PREFIX):
            open_target(custom_payload(action_id))
            return
        action = get_action(action_id)
        kind = action.logiops_type
        if kind == "Keypress":
            command = action.command_for(IS_WINDOWS)
            if command:
                run_command(command)
            else:
                self._injector.tap(action.keys_for(IS_WINDOWS))
        elif kind == "ActionsRing":
            self._show_ring(True)
            self.on_ring(False)
        elif kind == "OpenSettings":
            self.on_open_settings()
        elif kind == "ToggleSmartShift":
            self._toggle_wheel_mode()
        elif kind == "ToggleHiresScroll":
            mode = self._require_device().call(Feature.HIRES_WHEEL, 1)[0]
            self._require_device().call(Feature.HIRES_WHEEL, 2, mode ^ 0x02)
        elif kind == "CycleDPI":
            self._cycle_dpi(action.dpis)
        elif kind == "ChangeHost":
            count = len(self.state.host_names)
            if count:
                self._change_host((self.state.host + (1 if action.host == "next" else -1)) % count)

    def _toggle_wheel_mode(self) -> None:
        device = self._require_device()
        if device.has(Feature.SMARTSHIFT_ENHANCED):
            mode, threshold, torque = device.call(Feature.SMARTSHIFT_ENHANCED, 1)[:3]
            device.call(Feature.SMARTSHIFT_ENHANCED, 2, 1 if mode == 2 else 2, threshold, torque)
        else:
            mode = device.call(Feature.SMARTSHIFT, 0)[0]
            device.call(Feature.SMARTSHIFT, 1, 1 if mode == 2 else 2)

    def _cycle_dpi(self, steps: tuple[int, ...]) -> None:
        current = self._config.scroll.dpi
        self._config.scroll.dpi = next((dpi for dpi in steps if current < dpi <= self._max_dpi), steps[0])
        self._write_dpi()

    def _change_host(self, host: int) -> None:
        if host == self.state.host:
            return
        try:
            self._require_device().call(Feature.CHANGE_HOST, 1, host, retry=False)
        except HidppError:
            pass

    def _play_event(self, event: str) -> None:
        waveform = int(self._config.haptics.events.get(event, -1))
        if waveform >= 0:
            self._play(waveform)

    def _play(self, waveform: int) -> None:
        device = self._device
        if device is not None and device.has(Feature.HAPTIC) and self._config.haptics.level > 0:
            device.call(Feature.HAPTIC, 4, waveform, retry=False)
