from __future__ import annotations

import math
import os
import sys
from typing import Sequence

from .actions import OPEN_PREFIX, action_icon, action_label, app_parts, custom_payload, web_address
from .apps import app_pixmap, file_pixmap
from .favicons import site_icons
from .icons import draw_icon
from .qt import QtCore, QtGui, QtWidgets, Signal, event_pos

Qt = QtCore.Qt

RADIUS = 86.0
BUBBLE = 25.0
CENTER = 16.0
CLOSE = -1


def bubble_centers(count: int, center: QtCore.QPointF, scale: float = 1.0) -> list[QtCore.QPointF]:
    points = []
    for index in range(count):
        angle = 2 * math.pi * index / count - math.pi / 2
        offset = QtCore.QPointF(math.cos(angle), math.sin(angle)) * (RADIUS * scale)
        points.append(center + offset)
    return points


def hit_test(point: QtCore.QPointF, center: QtCore.QPointF, count: int, scale: float = 1.0) -> int | None:
    delta = point - center
    distance = math.hypot(delta.x(), delta.y())
    if distance <= (CENTER + 12) * scale:
        return CLOSE
    if distance > (RADIUS + BUBBLE + 34) * scale or count == 0:
        return None
    angle = math.atan2(delta.y(), delta.x()) + math.pi / 2
    return round(angle / (2 * math.pi / count)) % count


def paint_ring(
    painter: QtGui.QPainter,
    center: QtCore.QPointF,
    items: Sequence[str],
    hovered: int | None,
    scale: float = 1.0,
    selected: int | None = None,
    show_close: bool = True,
) -> None:
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    for index, point in enumerate(bubble_centers(len(items), center, scale)):
        active = index in (hovered, selected)
        radius = BUBBLE * scale * (1.14 if active else 1.0)
        painter.setPen(Qt.PenStyle.NoPen)
        for spread, alpha in ((5, 22), (3, 34), (1, 46)):
            painter.setBrush(QtGui.QColor(0, 0, 0, alpha))
            painter.drawEllipse(point + QtCore.QPointF(0, 2 * scale), radius + spread, radius + spread)
        painter.setBrush(QtGui.QColor("#00e6c8" if active else "#dcdddf"))
        painter.drawEllipse(point, radius, radius)
        _draw_action(painter, items[index], point, scale)
    if show_close:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QtGui.QColor("#d3304a" if hovered == CLOSE else "#a31f35"))
        painter.drawEllipse(center, CENTER * scale, CENTER * scale)
        draw_icon(painter, "close", center, round(12 * scale), "#ffffff")


def action_pixmap(action_id: str) -> QtGui.QPixmap:
    address = web_address(action_id)
    if address:
        return site_icons.pixmap(address)
    if action_id.startswith(OPEN_PREFIX):
        return file_pixmap(custom_payload(action_id), 64)
    target = app_parts(action_id)[1]
    return app_pixmap(target, 64) if target else QtGui.QPixmap()


def _draw_action(painter: QtGui.QPainter, action_id: str, point: QtCore.QPointF, scale: float) -> None:
    pixmap = action_pixmap(action_id)
    if pixmap.isNull():
        draw_icon(painter, action_icon(action_id), point, round(24 * scale), "#101112")
        return
    side = 28 * scale
    painter.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
    area = QtCore.QRectF(point.x() - side / 2, point.y() - side / 2, side, side)
    painter.drawPixmap(area, pixmap, QtCore.QRectF(pixmap.rect()))


class RingOverlay(QtWidgets.QWidget):
    hovered = Signal()
    chosen = Signal(str)

    def __init__(self) -> None:
        flags = (
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.NoDropShadowWindowHint
        )
        if sys.platform.startswith("linux"):
            flags |= Qt.WindowType.X11BypassWindowManagerHint
        super().__init__(None, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setMouseTracking(True)
        self.items: list[str] = []
        self.center: QtCore.QPointF | None = None
        self.hover: int | None = None
        self._progress = 1.0
        self._pointer_unknown = os.environ.get("XDG_SESSION_TYPE") == "wayland"
        self._animation = QtCore.QVariantAnimation(self)
        self._animation.setStartValue(0.0)
        self._animation.setEndValue(1.0)
        self._animation.setDuration(130)
        self._animation.setEasingCurve(QtCore.QEasingCurve.Type.OutCubic)
        self._animation.valueChanged.connect(self._on_progress)

    def open(self, items: Sequence[str]) -> None:
        self.items = list(items)
        self.hover = None
        position = QtGui.QCursor.pos()
        screen = QtGui.QGuiApplication.screenAt(position) or QtGui.QGuiApplication.primaryScreen()
        self.setGeometry(screen.geometry())
        self.center = None
        self.show()
        self.raise_()
        if self._pointer_unknown:
            QtCore.QTimer.singleShot(120, lambda: self._place(QtCore.QPointF(self.mapFromGlobal(position))))
        else:
            self._place(QtCore.QPointF(self.mapFromGlobal(position)))

    def _place(self, point: QtCore.QPointF) -> None:
        if self.center is not None or not self.isVisible():
            return
        margin = RADIUS + BUBBLE + 34
        self.center = QtCore.QPointF(
            max(margin, min(point.x(), self.width() - margin)),
            max(margin, min(point.y(), self.height() - margin)),
        )
        self._animation.start()

    def button_released(self) -> None:
        if self.isVisible() and self.hover not in (None, CLOSE):
            self._choose(self.hover)

    def close_ring(self) -> None:
        self._animation.stop()
        self.hide()

    def _choose(self, index: int | None) -> None:
        self.close_ring()
        if index is not None and 0 <= index < len(self.items):
            self.chosen.emit(self.items[index])

    def _on_progress(self, value: float) -> None:
        self._progress = float(value)
        self.update()

    def _set_hover(self, value: int | None) -> None:
        if value == self.hover:
            return
        self.hover = value
        self.update()
        if value not in (None, CLOSE):
            self.hovered.emit()

    def enterEvent(self, event: QtCore.QEvent) -> None:
        self._place(event_pos(event))

    def mouseMoveEvent(self, event: QtGui.QMouseEvent) -> None:
        if self.center is None:
            self._place(event_pos(event))
        else:
            self._set_hover(hit_test(event_pos(event), self.center, len(self.items)))

    def mousePressEvent(self, event: QtGui.QMouseEvent) -> None:
        if self.center is None or event.button() != Qt.MouseButton.LeftButton:
            self.close_ring()
            return
        self._choose(hit_test(event_pos(event), self.center, len(self.items)))

    def paintEvent(self, event: QtGui.QPaintEvent) -> None:
        painter = QtGui.QPainter(self)
        painter.setCompositionMode(QtGui.QPainter.CompositionMode.CompositionMode_Source)
        painter.fillRect(self.rect(), QtGui.QColor(0, 0, 0, 1))
        if self.center is None:
            return
        painter.setCompositionMode(QtGui.QPainter.CompositionMode.CompositionMode_SourceOver)
        painter.setOpacity(self._progress)
        paint_ring(painter, self.center, self.items, self.hover, 0.6 + 0.4 * self._progress)
        if self.hover not in (None, CLOSE) and self.hover < len(self.items):
            self._paint_caption(painter, action_label(self.items[self.hover]))

    def _paint_caption(self, painter: QtGui.QPainter, text: str) -> None:
        assert self.center is not None
        font = QtGui.QFont(self.font())
        font.setPixelSize(13)
        font.setWeight(QtGui.QFont.Weight.DemiBold)
        painter.setFont(font)
        width = QtGui.QFontMetrics(font).horizontalAdvance(text) + 24
        rect = QtCore.QRectF(self.center.x() - width / 2, self.center.y() + 24, width, 28)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QtGui.QColor(15, 16, 17, 235))
        painter.drawRoundedRect(rect, 8, 8)
        painter.setPen(QtGui.QColor("#ffffff"))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
