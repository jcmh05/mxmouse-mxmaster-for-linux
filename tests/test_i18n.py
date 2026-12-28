from __future__ import annotations

import ast
import os
import re
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from mxmouse import actions, device, engine, gui, i18n
from mxmouse.config import AppConfig, ConfigStore
from mxmouse.locales import ORDER, TRANSLATIONS
from mxmouse.qt import QtWidgets

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SOURCES = Path(i18n.__file__).parent
TRANSLATING_CALLS = {"tr": 1, "label": 1, "button": 1, "Slider": 1, "Card": 2, "_column_page": 1, "_add_header": 2}


def texts_in_code() -> set[str]:
    found = set()
    for path in SOURCES.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call):
                continue
            name = getattr(node.func, "id", getattr(node.func, "attr", ""))
            for argument in node.args[: TRANSLATING_CALLS.get(name, 0)]:
                parts = [argument] if not isinstance(argument, ast.IfExp) else [argument.body, argument.orelse]
                found |= {part.value for part in parts if isinstance(part, ast.Constant) and isinstance(part.value, str)}
    return {text for text in found if re.search(r"[a-z]", text)} - {"custom", "haptic"}


def texts_in_tables() -> set[str]:
    rows = (gui.GESTURE_SLOTS, gui.THUMBWHEEL_MODES, gui.HAPTIC_EVENTS, gui.DESKTOP_HAPTIC_EVENTS, actions.CATEGORIES)
    found = {row[1] for table in rows for row in table}
    found |= {name for _waveform, name in engine.WAVEFORMS}
    found |= {action.label for action in actions.ACTION_DEFINITIONS}
    found |= {button.label for model in device.MODELS for button in model.buttons}
    return found | {name for name in actions._KEY_LABELS.values() if name.isalpha()}


class TranslationTests(unittest.TestCase):
    def tearDown(self):
        i18n.set_language("es")

    def test_every_text_is_translated(self):
        self.assertEqual(sorted((texts_in_code() | texts_in_tables()) - set(TRANSLATIONS)), [])

    def test_rows_are_complete_and_keep_their_placeholders(self):
        for source, row in TRANSLATIONS.items():
            self.assertEqual(len(row), len(ORDER), source)
            for text in row:
                self.assertTrue(text, source)
                self.assertEqual(sorted(re.findall(r"{\d}", text)), sorted(re.findall(r"{\d}", source)), text)

    def test_system_language(self):
        self.assertEqual(i18n.pick_language(["ca-ES", "es-ES"]), "es")
        self.assertEqual(i18n.pick_language(["pt_BR"]), "pt")
        self.assertEqual(i18n.pick_language(["ja-JP"]), "en")

    def test_window_changes_language_without_restarting(self):
        config = AppConfig(language="es")
        with tempfile.TemporaryDirectory() as directory:
            window = gui.MainWindow(ConfigStore(Path(directory) / "config.json"), engine.Engine(config), config)
            window.pages.setCurrentIndex(5)
            for code in ("de", "en"):
                window.config.language = code
                window._retranslate()
            self.assertEqual(window.pages.currentIndex(), 5)
            self.assertIn("SETTINGS", window.nav_buttons["settings"].text())
            self.assertEqual(window.map._captions["back"], ("Back button", "Back"))
            window.tray.hide()


if __name__ == "__main__":
    unittest.main()
