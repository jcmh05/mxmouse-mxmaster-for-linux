from __future__ import annotations

import argparse
import getpass
import logging
import os
import sys

from . import __version__


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="mxmouse", description="Configurator for Logitech MX Master mice")
    parser.add_argument("--hidden", action="store_true", help="start in the system tray")
    parser.add_argument("--force", action="store_true", help="use the mouse even if Options+ or logid is running")
    parser.add_argument("--debug", action="store_true", help="print diagnostic information")
    parser.add_argument("--quit", action="store_true", help="close the running MXMouse and wait for it")
    parser.add_argument("--version", action="version", version=f"MXMouse {__version__}")
    return parser.parse_known_args(argv)[0]


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    args = parse_args(argv[1:])
    logging.basicConfig(level=logging.INFO if args.debug else logging.WARNING)
    if os.environ.get("XDG_SESSION_TYPE") == "wayland":
        os.environ.setdefault("QT_QPA_PLATFORM", "xcb")

    if sys.platform == "win32":
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("MXMouse.MXMouse")

    from .config import ConfigStore
    from .engine import Engine, EngineState
    from .gui import MainWindow
    from .qt import QtNetwork, QtWidgets
    from .system import detach_from_bundle

    app = QtWidgets.QApplication(argv)
    detach_from_bundle()
    app.setApplicationName("MXMouse")
    app.setStyle("Fusion")
    app.setQuitOnLastWindowClosed(False)

    server_name = f"mxmouse-{getpass.getuser()}"
    socket = QtNetwork.QLocalSocket()
    socket.connectToServer(server_name)
    if socket.waitForConnected(300):
        socket.write(b"quit" if args.quit else b"show")
        socket.waitForBytesWritten(500)
        if args.quit:
            socket.waitForDisconnected(10000)
        socket.disconnectFromServer()
        return 0
    if args.quit:
        return 0
    QtNetwork.QLocalServer.removeServer(server_name)
    server = QtNetwork.QLocalServer()
    server.listen(server_name)

    store = ConfigStore()
    config = store.load()
    engine = Engine(config, ignore_conflicts=args.force)
    window = MainWindow(store, engine, config)

    def on_connection() -> None:
        client = server.nextPendingConnection()
        if client.bytesAvailable() or client.waitForReadyRead(300):
            if bytes(client.readAll()) == b"quit":
                app.quit()
                return
        window.present()

    server.newConnection.connect(on_connection)
    if config.backend == "logiops" and sys.platform.startswith("linux"):
        window.show_state(EngineState("stopped"))
    else:
        engine.start()
    if not args.hidden:
        window.show()
    code = app.exec() if hasattr(app, "exec") else app.exec_()
    engine.stop()
    return code


if __name__ == "__main__":
    raise SystemExit(main())
