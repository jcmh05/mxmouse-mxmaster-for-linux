from __future__ import annotations

import time
import unittest

from mxmouse import desktop_events
from mxmouse.config import AppConfig, HapticSettings
from mxmouse.desktop_events import DESKTOP_EVENTS, DesktopEvents, touches_edge, was_snapped

SCREEN = (0, 0, 1920, 1080)


class DesktopEventsTests(unittest.TestCase):
    def test_only_snapping_edges_count(self):
        for point in ((0, 500), (1919, 500), (900, 0)):
            self.assertTrue(touches_edge(point, SCREEN))
        for point in ((900, 1079), (900, 500)):
            self.assertFalse(touches_edge(point, SCREEN))

    def test_snapping_changes_the_size_after_letting_go(self):
        self.assertTrue(was_snapped((800, 600), (960, 1040), False))
        self.assertTrue(was_snapped((800, 600), (800, 600), True))
        self.assertFalse(was_snapped((800, 600), (806, 600), False))

    def test_old_profiles_get_the_new_events_switched_off(self):
        haptics = AppConfig.from_dict({"schema_version": 2, "haptics": {"events": {"gesture": -1}}}).haptics
        self.assertFalse(haptics.desktop)
        self.assertEqual(haptics.events["gesture"], -1)
        self.assertLessEqual(set(DESKTOP_EVENTS), set(haptics.events))
        self.assertEqual(set(HapticSettings().events), set(haptics.events))

    @unittest.skipUnless(desktop_events.IS_WINDOWS, "Windows only")
    def test_watcher_starts_and_stops(self):
        watcher = DesktopEvents(lambda _name: None)
        watcher.set_events(["drag_drop"])
        time.sleep(0.1)
        self.assertTrue(watcher._thread.is_alive())
        thread = watcher._thread
        watcher.set_events([])
        self.assertFalse(thread.is_alive())


if __name__ == "__main__":
    unittest.main()
