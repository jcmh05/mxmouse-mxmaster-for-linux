from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from mxmouse.actions import ACTION_DEFINITIONS, CATEGORIES
from mxmouse.gui import import_image
from mxmouse.icons import ICONS
from mxmouse.input import BUTTONS, KEYS
from mxmouse.qt import QtCore, QtGui, QtWidgets
from mxmouse.ring import CLOSE, RADIUS, RingOverlay, bubble_centers, hit_test
from mxmouse.widgets import shortcut_from_event

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
ORIGIN = QtCore.QPointF(300, 300)


class RingTests(unittest.TestCase):
    def test_each_bubble_hits_its_own_index(self):
        for count in range(3, 9):
            for index, point in enumerate(bubble_centers(count, ORIGIN)):
                self.assertEqual(hit_test(point, ORIGIN, count), index)

    def test_centre_closes_and_far_away_is_outside(self):
        self.assertEqual(hit_test(ORIGIN, ORIGIN, 8), CLOSE)
        self.assertIsNone(hit_test(ORIGIN + QtCore.QPointF(RADIUS * 3, 0), ORIGIN, 8))

    def test_release_chooses_only_when_hovering(self):
        overlay = RingOverlay()
        chosen = []
        overlay.chosen.connect(chosen.append)
        overlay.open(["copy", "paste", "undo"])
        overlay.button_released()
        self.assertTrue(overlay.isVisible())
        overlay._set_hover(1)
        overlay.button_released()
        self.assertEqual(chosen, ["paste"])
        self.assertFalse(overlay.isVisible())


class ImageTests(unittest.TestCase):
    def test_import_trims_transparent_margins(self):
        with tempfile.TemporaryDirectory() as directory:
            source, target = Path(directory) / "in.png", Path(directory) / "sub" / "out.png"
            image = QtGui.QImage(100, 80, QtGui.QImage.Format.Format_ARGB32)
            image.fill(0)
            for x in range(20, 50):
                for y in range(10, 70):
                    image.setPixelColor(x, y, QtGui.QColor("white"))
            image.save(str(source))
            self.assertTrue(import_image(str(source), target))
            size = QtGui.QImage(str(target)).size()
            self.assertEqual((size.width(), size.height()), (30, 60))
            self.assertFalse(import_image(str(Path(directory) / "missing.png"), target))


class ActionCatalogTests(unittest.TestCase):
    def test_every_action_is_complete(self):
        categories = {category for category, _title in CATEGORIES}
        for action in ACTION_DEFINITIONS:
            with self.subTest(action.action_id):
                self.assertIn(action.icon, ICONS)
                self.assertIn(action.category, categories)
                for windows in (True, False):
                    keys = action.keys_for(windows)
                    self.assertTrue(all(key in KEYS or key in BUTTONS for key in keys))
                    if windows and not action.command_for(True):
                        self.assertTrue(all(key in BUTTONS or KEYS[key][1] for key in keys))

    def test_shortcut_capture(self):
        modifiers = QtCore.Qt.KeyboardModifier.ControlModifier | QtCore.Qt.KeyboardModifier.ShiftModifier
        self.assertEqual(
            shortcut_from_event(int(QtCore.Qt.Key.Key_K), modifiers), ("KEY_LEFTCTRL", "KEY_LEFTSHIFT", "KEY_K")
        )
        self.assertEqual(shortcut_from_event(int(QtCore.Qt.Key.Key_Control), modifiers), ())


if __name__ == "__main__":
    unittest.main()
