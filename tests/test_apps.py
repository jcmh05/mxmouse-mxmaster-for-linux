from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from mxmouse import apps
from mxmouse.actions import action_label, app_action, app_parts, is_custom
from mxmouse.qt import QtWidgets

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


class AppsTests(unittest.TestCase):
    def test_action_roundtrip(self):
        action = app_action("A|B", "shell:AppsFolder\\x!App")
        self.assertTrue(is_custom(action))
        self.assertEqual(app_parts(action), ("A B", "shell:AppsFolder\\x!App"))
        self.assertEqual(action_label(action), "A B")

    def test_parses_start_menu_and_skips_links(self):
        found = apps.parse_start_apps('[{"Name":"Música","AppID":"m!App"},{"Name":"Web","AppID":"https://x.y"}]')
        self.assertEqual(found, [apps.InstalledApp("Música", "shell:AppsFolder\\m!App")])

    def test_reads_desktop_files(self):
        with tempfile.TemporaryDirectory() as directory:
            user, system = Path(directory) / "user", Path(directory) / "system"
            (system / "kde").mkdir(parents=True)
            user.mkdir()
            entry = "[Desktop Entry]\nType=Application\nName={}\nExec=x %U\n{}"
            (user / "a.desktop").write_text(entry.format("Mine", ""), encoding="utf-8")
            (system / "a.desktop").write_text(entry.format("Overridden", ""), encoding="utf-8")
            (system / "b.desktop").write_text(entry.format("Hidden", "NoDisplay=true\n"), encoding="utf-8")
            (system / "kde" / "c.desktop").write_text(entry.format("Nested", ""), encoding="utf-8")
            found = apps._linux_apps([user, system])
        self.assertEqual({(app.name, app.target) for app in found}, {("Mine", "a.desktop"), ("Nested", "kde-c.desktop")})

    def test_finds_the_menu_entry_of_a_program(self):
        with tempfile.TemporaryDirectory() as directory:
            program = Path(directory) / "tool"
            program.write_text("")
            (Path(directory) / "other.desktop").write_text("[Desktop Entry]\nExec=missing-program\nIcon=other\n")
            (Path(directory) / "tool.desktop").write_text(
                f'[Desktop Entry]\nExec=env A=1 "{program.as_posix()}" %U\nIcon=tool-icon\n'
            )
            entry = apps._entry_for_program(str(program), [Path(directory)])
        self.assertEqual(entry.get("Icon"), "tool-icon")

    def test_files_without_icon_keep_the_generic_one(self):
        self.assertTrue(apps.file_pixmap("notepad", 64).isNull())
        self.assertTrue(apps.file_pixmap("/does/not/exist.exe", 64).isNull())

    @unittest.skipUnless(apps.IS_WINDOWS, "Windows only")
    def test_program_icon_on_windows(self):
        for path in ("%WINDIR%\\explorer.exe", "C:/Windows/explorer.exe"):
            self.assertEqual(apps.file_pixmap(path, 64).width(), 64)

    def test_profile_from_other_system_falls_back_to_name(self):
        local = apps.InstalledApp("Firefox", "firefox.desktop")
        with (
            mock.patch.object(apps, "IS_WINDOWS", False),
            mock.patch.object(apps, "list_apps", lambda: [local]),
            mock.patch.object(apps.subprocess, "Popen") as popen,
        ):
            apps.launch_app(app_action("Firefox", "shell:AppsFolder\\abc"))
        self.assertEqual(popen.call_args.args[0], ["gtk-launch", "firefox.desktop"])


if __name__ == "__main__":
    unittest.main()
