from __future__ import annotations

try:
    from PySide6 import QtCore, QtGui, QtNetwork, QtSvg, QtWidgets

    Signal = QtCore.Signal
except ImportError:
    try:
        from PyQt6 import QtCore, QtGui, QtNetwork, QtSvg, QtWidgets
    except ImportError:
        from PyQt5 import QtCore, QtGui, QtNetwork, QtSvg, QtWidgets

    Signal = QtCore.pyqtSignal

__all__ = ["QtCore", "QtGui", "QtNetwork", "QtSvg", "QtWidgets", "Signal", "event_pos"]


def event_pos(event: QtGui.QMouseEvent) -> QtCore.QPointF:
    return event.position() if hasattr(event, "position") else event.localPos()
