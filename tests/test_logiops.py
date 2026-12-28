from __future__ import annotations

import unittest

from mxmouse.config import AppConfig
from mxmouse.custom_commands import custom_command_action
from mxmouse.logiops import render_logid_config


class LogiopsRendererTests(unittest.TestCase):
    def test_renders_mx_master_3s_logid_config(self):
        config = AppConfig(device_names=["MX Master 3S"])
        config.button_actions["forward"] = "copy"
        config.gestures.actions["up"] = "terminal"
        config.thumbwheel.mode = "volume"

        rendered = render_logid_config(config)

        self.assertEqual(rendered.device_count, 1)
        self.assertIn('name: "MX Master 3S";', rendered.text)
        self.assertIn("cid: 0x56;", rendered.text)
        self.assertIn('keys: ["KEY_LEFTCTRL", "KEY_C"]', rendered.text)
        self.assertIn("cid: 0xc3;", rendered.text)
        self.assertIn('type: "Gestures";', rendered.text)
        self.assertIn('direction: "Up";', rendered.text)
        self.assertIn('keys: ["KEY_LEFTCTRL", "KEY_LEFTALT", "KEY_T"]', rendered.text)
        self.assertIn("thumbwheel:", rendered.text)
        self.assertIn('keys: ["KEY_VOLUMEDOWN"]', rendered.text)
        self.assertIn('keys: ["KEY_VOLUMEUP"]', rendered.text)

    def test_horizontal_thumbwheel_is_passed_to_system(self):
        config = AppConfig(device_names=["MX Master 3S"])
        config.thumbwheel.mode = "horizontal_scroll"

        rendered = render_logid_config(config)

        self.assertIn("thumbwheel:", rendered.text)
        self.assertIn("divert: false;", rendered.text)
        self.assertNotIn('mode: "Axis";', rendered.text)

    def test_custom_gesture_command_renders_shortcut_key(self):
        config = AppConfig(device_names=["MX Master 3S"])
        config.gestures.click_action = custom_command_action("gnome-calculator")
        config.gestures.actions["up"] = custom_command_action("gnome-terminal")

        rendered = render_logid_config(config)

        self.assertIn('direction: "None";', rendered.text)
        self.assertIn('keys: ["KEY_F13"]', rendered.text)
        self.assertIn('direction: "Up";', rendered.text)
        self.assertIn('keys: ["KEY_F14"]', rendered.text)

    def test_default_action_omits_button_mapping(self):
        config = AppConfig(device_names=["MX Master 3S"])
        config.gestures.enabled = False
        config.button_actions["forward"] = "default"
        config.button_actions["back"] = "default"
        config.button_actions["middle"] = "default"
        config.button_actions["smartshift"] = "default"
        config.button_actions["gesture"] = "default"
        config.gestures.click_action = "default"

        rendered = render_logid_config(config)

        self.assertNotIn("cid:", rendered.text)
        self.assertIn("buttons: ( );", rendered.text)


if __name__ == "__main__":
    unittest.main()
