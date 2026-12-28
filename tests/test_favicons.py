from __future__ import annotations

import os
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from mxmouse.actions import action_icon, action_label, web_action, web_address
from mxmouse.favicons import SiteIcons, fetch_icon, icon_addresses
from mxmouse.qt import QtCore, QtGui, QtWidgets

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def png(side: int, color: str) -> bytes:
    image = QtGui.QImage(side, side, QtGui.QImage.Format.Format_ARGB32)
    image.fill(QtGui.QColor(color))
    data = QtCore.QByteArray()
    buffer = QtCore.QBuffer(data)
    buffer.open(QtCore.QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(data)


PAGES = {
    "/maps": b'<head><link rel="shortcut icon" href="small.png" sizes="16x16"><link rel="icon" href="/big.png" sizes="96x96"></head>',
    "/plain": b"<p>no icons</p>",
    "/small.png": png(16, "red"),
    "/big.png": png(96, "blue"),
    "/favicon.ico": png(32, "green"),
}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = PAGES.get(self.path)
        self.send_response(200 if body else 404)
        self.end_headers()
        self.wfile.write(body or b"")

    def log_message(self, *_args):
        pass


class FaviconTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), Handler)
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_web_actions(self):
        self.assertEqual(web_action("youtube.com"), "open:https://youtube.com")
        self.assertEqual(web_address("open:https://youtube.com"), "https://youtube.com")
        self.assertEqual(web_address("open:C:\\notes.txt"), "")
        self.assertEqual(action_label("open:https://www.google.es/maps?hl=es"), "google.es/maps")
        self.assertEqual(action_icon("open:https://a.b"), "globe")

    def test_sharp_icons_come_first(self):
        page = '<link rel=icon href=a.png sizes=16x16><link rel=icon href=b.png sizes=192x192><link rel=manifest href=/m.json>'
        self.assertEqual(
            icon_addresses(page, "https://x.y/z/"), (["https://x.y/z/b.png", "https://x.y/z/a.png"], "https://x.y/m.json")
        )

    def test_uses_the_icon_of_the_page_then_the_one_of_the_site(self):
        declared = fetch_icon(self.url + "/maps")
        self.assertEqual((declared.width(), declared.pixelColor(48, 48).name()), (96, "#0000ff"))
        self.assertEqual(declared.pixelColor(0, 0).alpha(), 0)
        self.assertEqual(fetch_icon(self.url + "/plain").pixelColor(16, 16).name(), "#008000")

    def test_icon_is_stored_and_reused(self):
        with tempfile.TemporaryDirectory() as directory:
            icons, arrived = SiteIcons(), []
            icons.folder = Path(directory)
            icons.ready.connect(lambda: arrived.append(True))
            url = self.url + "/maps"
            self.assertTrue(icons.pixmap(url).isNull())
            deadline = time.monotonic() + 5
            while not arrived and time.monotonic() < deadline:
                APP.processEvents()
                time.sleep(0.01)
            self.assertEqual(icons.pixmap(url).width(), 96)
            again = SiteIcons()
            again.folder = Path(directory)
            self.assertFalse(again.pixmap(url).isNull())


if __name__ == "__main__":
    unittest.main()
