from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from mxmouse.config import AppConfig, ConfigStore


class ConfigTests(unittest.TestCase):
    def test_store_roundtrip(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            store = ConfigStore(path)
            config = AppConfig()
            config.scroll.dpi = 2400
            config.button_actions["forward"] = "copy"

            store.save(config)
            loaded = store.load()

        self.assertEqual(loaded.scroll.dpi, 2400)
        self.assertEqual(loaded.button_actions["forward"], "copy")

    def test_migrates_legacy_actions_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "actions.json"
            path.write_text(
                json.dumps(
                    {
                        "Button 1": {
                            "action": "Show Desktop",
                            "gestures_enabled": True,
                            "gesture_up": "Open Terminal",
                            "gesture_down": "Undo",
                            "gesture_left": "Back",
                            "gesture_right": "Forward",
                        },
                        "Button 2": "Copy",
                        "Button 3": "Paste",
                        "Button 4": "Middle Click",
                        "Button 5": {
                            "inverted": True,
                            "sensitivity": 200,
                            "function": "Volume Control",
                        },
                    }
                ),
                encoding="utf-8",
            )

            loaded = ConfigStore(path).load()

        self.assertEqual(loaded.button_actions["gesture"], "show_desktop")
        self.assertEqual(loaded.button_actions["forward"], "copy")
        self.assertTrue(loaded.gestures.enabled)
        self.assertEqual(loaded.gestures.actions["up"], "terminal")
        self.assertEqual(loaded.thumbwheel.mode, "volume")
        self.assertTrue(loaded.thumbwheel.invert)
        self.assertEqual(loaded.thumbwheel.interval, 1)

    def test_upgrades_v1_profile_and_ignores_unknown_keys(self):
        loaded = AppConfig.from_dict(
            {
                "schema_version": 1,
                "device_names": ["MX Master 3S"],
                "scroll": {"dpi": 2400, "from_the_future": 1},
                "thumbwheel": {"interval": 1},
            }
        )

        self.assertEqual(loaded.scroll.dpi, 2400)
        self.assertTrue(loaded.scroll.adopted)
        self.assertEqual(loaded.thumbwheel.interval, 6)
        self.assertEqual(loaded.device_names[0], "MX Master 3S")
        self.assertIn("MX Master 4", loaded.device_names)
        self.assertEqual(loaded.button_actions["haptic"], "actions_ring")
        self.assertEqual(len(loaded.ring.items), 8)


if __name__ == "__main__":
    unittest.main()
