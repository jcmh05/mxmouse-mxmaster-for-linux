from __future__ import annotations

import time
import unittest
from unittest import mock

from fake_mouse import MX3_FEATURES, MX4_FEATURES, FakeMouse

from mxmouse import engine as engine_module
from mxmouse import hidpp
from mxmouse.config import AppConfig
from mxmouse.engine import Engine, gesture_direction
from mxmouse.hidpp import Feature

GESTURE, BACK, FORWARD, MIDDLE, SHIFT, PANEL = 0xC3, 0x53, 0x56, 0x52, 0xC4, 0x1A0


class RecordingInjector:
    def __init__(self):
        self.events = []

    def tap(self, keys):
        self.events.append(("tap", tuple(keys)))

    def press(self, keys):
        self.events.append(("press", tuple(keys)))

    def release(self, keys):
        self.events.append(("release", tuple(keys)))


class EngineTestCase(unittest.TestCase):
    def start(self, config: AppConfig, mouse: FakeMouse | None = None) -> Engine:
        self.mouse = mouse or FakeMouse()
        self.injector = RecordingInjector()
        self.rings, self.adopted = [], []
        endpoint = hidpp.Endpoint("fake", 0xB042, False)
        for patcher in (
            mock.patch.object(hidpp, "list_endpoints", lambda: [endpoint]),
            mock.patch.object(hidpp, "open_transport", lambda _endpoint: self.mouse),
            mock.patch.object(engine_module, "IS_WINDOWS", True),
            mock.patch.object(engine_module, "conflicting_program", lambda: self.conflict),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        engine = Engine(config, injector=self.injector)
        engine.on_ring = self.rings.append
        engine.on_adopt = self.adopted.append
        engine.start()
        self.addCleanup(engine.stop)
        return engine

    conflict = None

    def wait(self, condition, message="condition not met"):
        deadline = time.monotonic() + 4
        while not condition():
            if time.monotonic() > deadline:
                self.fail(message)
            time.sleep(0.005)

    def ready(self, engine):
        self.wait(lambda: engine.state.status == "connected" and engine.state.battery is not None)

    @staticmethod
    def config() -> AppConfig:
        config = AppConfig()
        config.scroll.adopted = True
        config.scroll.dpi = 1000
        return config

    def test_configures_and_releases_mx_master_4(self):
        engine = self.start(self.config())
        self.ready(engine)
        self.assertEqual((engine.state.model_id, engine.state.battery), ("mx_master_4", 45))
        self.assertEqual(self.mouse.controls[BACK], 0x22)
        self.assertEqual(self.mouse.controls[PANEL], 0x23)
        self.assertEqual(self.mouse.controls[GESTURE], 0x33)
        engine.stop()
        self.assertEqual({flags & 1 for flags in self.mouse.controls.values()}, {0})

    def test_first_run_adopts_values_from_the_mouse(self):
        engine = self.start(AppConfig())
        self.ready(engine)
        self.assertEqual(self.adopted[0]["dpi"], 1000)
        self.assertEqual(self.adopted[0]["force"], 38)
        self.assertEqual(self.mouse.calls(Feature.DPI, 3), [])

    def test_mx_master_3_still_works(self):
        config = self.config()
        config.button_actions["back"] = "copy"
        engine = self.start(config, FakeMouse("Wireless Mouse MX Master 3", MX3_FEATURES))
        self.ready(engine)
        self.assertEqual((engine.state.model_id, engine.state.battery), ("mx_master_3", 80))
        self.assertNotIn(PANEL, self.mouse.controls)
        self.assertEqual(self.mouse.calls(Feature.SMARTSHIFT, 1)[0][:3], bytes([0, 30, 30]))
        self.mouse.buttons(BACK)
        self.wait(lambda: self.injector.events == [("tap", ("KEY_LEFTCTRL", "KEY_C"))])

    def test_mx_master_3_limits_dpi_and_opens_ring_with_gesture_button(self):
        config = self.config()
        config.scroll.dpi = 8000
        config.gestures.click_action = "actions_ring"
        engine = self.start(config, FakeMouse("MX Master 3", MX3_FEATURES, max_dpi=4000))
        self.ready(engine)
        self.assertEqual((engine.state.max_dpi, self.mouse.dpi), (4000, 4000))
        self.mouse.buttons(GESTURE)
        self.mouse.buttons()
        self.wait(lambda: self.rings)
        self.assertTrue(self.rings[0])

    def test_mx_master_3s_uses_its_own_features(self):
        features = tuple(f for f in MX4_FEATURES if f not in (Feature.HAPTIC, Feature.FORCE_BUTTON))
        engine = self.start(self.config(), FakeMouse("MX Master 3S", features))
        self.ready(engine)
        self.assertEqual((engine.state.model_id, engine.state.battery), ("mx_master_3", 45))
        self.assertTrue(self.mouse.calls(Feature.SMARTSHIFT_ENHANCED, 2))
        self.mouse.controls.clear()
        self.mouse.event(Feature.WIRELESS_STATUS, 0, bytes([1, 1, 1]))
        self.wait(lambda: self.mouse.controls.get(GESTURE) == 0x33)

    def test_finds_a_mouse_behind_a_receiver(self):
        mouse = FakeMouse("MX Master 3S", MX3_FEATURES)
        answer = mouse.write
        mouse.write = lambda data: answer(data) if data[1] == 2 else None
        endpoints = [hidpp.Endpoint("receiver", 0xC548, True)]
        with mock.patch.object(hidpp, "list_endpoints", return_value=endpoints), mock.patch.object(
            hidpp, "open_transport", return_value=mouse
        ):
            device, name = hidpp.find_device(lambda name: "MX Master 3" in name)
        self.assertEqual((device.number, name), (2, "MX Master 3S"))
        device.connection.close()

    def test_panel_opens_ring_and_vibrates(self):
        engine = self.start(self.config())
        self.ready(engine)
        self.mouse.buttons(PANEL)
        self.mouse.buttons()
        self.wait(lambda: self.rings == [True, False])
        self.wait(lambda: self.mouse.calls(Feature.HAPTIC, 4))
        self.assertEqual(self.mouse.calls(Feature.HAPTIC, 4)[0][0], 0)

    def test_no_vibration_when_level_is_zero(self):
        config = self.config()
        config.haptics.level = 0
        engine = self.start(config)
        self.ready(engine)
        self.mouse.buttons(PANEL)
        self.wait(lambda: self.rings == [True])
        engine.stop()
        self.assertEqual(self.mouse.calls(Feature.HAPTIC, 4), [])
        self.assertEqual(self.mouse.calls(Feature.HAPTIC, 2)[0][:2], bytes([0, 50]))

    def test_gesture_fires_once_and_replaces_click(self):
        config = self.config()
        config.gestures.actions["left"] = "copy"
        config.gestures.click_action = "paste"
        engine = self.start(config)
        self.ready(engine)
        self.mouse.buttons(GESTURE)
        for _ in range(4):
            self.mouse.event(Feature.CONTROLS, 1, (-40).to_bytes(2, "big", signed=True) + bytes(2))
        self.mouse.buttons()
        self.mouse.buttons(GESTURE)
        self.mouse.buttons()
        self.wait(lambda: len(self.injector.events) >= 2)
        self.assertEqual(
            self.injector.events,
            [("tap", ("KEY_LEFTCTRL", "KEY_C")), ("tap", ("KEY_LEFTCTRL", "KEY_V"))],
        )

    def test_mouse_button_actions_are_held(self):
        config = self.config()
        config.button_actions["forward"] = "middle_click"
        engine = self.start(config)
        self.ready(engine)
        self.mouse.buttons(FORWARD)
        self.wait(lambda: self.injector.events == [("press", ("BTN_MIDDLE",))])
        self.mouse.buttons()
        self.wait(lambda: self.injector.events[-1] == ("release", ("BTN_MIDDLE",)))

    def test_thumbwheel_accumulates_rotation(self):
        config = self.config()
        config.thumbwheel.mode = "volume"
        config.thumbwheel.interval = 6
        engine = self.start(config)
        self.ready(engine)
        for rotation in (4, 4, 4, -6):
            self.mouse.event(Feature.THUMB_WHEEL, 0, rotation.to_bytes(2, "big", signed=True))
        self.wait(lambda: len(self.injector.events) == 3)
        up, down = ("tap", ("KEY_VOLUMEUP",)), ("tap", ("KEY_VOLUMEDOWN",))
        self.assertEqual(self.injector.events, [up, up, down])

    def test_retries_dropped_requests(self):
        engine = self.start(self.config())
        self.ready(engine)
        self.mouse.drop_next = 1
        config = self.config()
        config.scroll.dpi = 2400
        engine.apply(config)
        self.wait(lambda: self.mouse.dpi == 2400)

    def test_reconfigures_after_wake_up(self):
        engine = self.start(self.config())
        self.ready(engine)
        self.mouse.controls.clear()
        self.mouse.event(Feature.WIRELESS_STATUS, 0, bytes([1, 1, 1]))
        self.wait(lambda: self.mouse.controls.get(PANEL) == 0x23)

    def test_reports_disconnection(self):
        engine = self.start(self.config())
        self.ready(engine)
        self.mouse.gone = True
        self.wait(lambda: engine.state.status == "searching")

    def test_stays_away_while_another_program_runs(self):
        self.conflict = "Logi Options+"
        engine = self.start(self.config())
        self.wait(lambda: engine.state.status == "conflict")
        self.assertEqual(self.mouse.writes, [])


class GestureTests(unittest.TestCase):
    def test_direction(self):
        self.assertIsNone(gesture_direction(10, -20, 50))
        self.assertEqual(gesture_direction(10, -60, 50), "up")
        self.assertEqual(gesture_direction(80, 60, 50), "right")


if __name__ == "__main__":
    unittest.main()
