from __future__ import annotations

from functools import lru_cache

from .qt import QtCore, QtGui, QtSvg

_MOUSE = '<rect x="6" y="3" width="12" height="18" rx="6"/>'
_SCREEN = '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>'
_SPEAKER = '<path d="M4 9.5v5h3.5L12 19V5L7.5 9.5z"/>'
_LENS = '<circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5 21 21"/>'

ICONS: dict[str, str] = {
    "ring": "".join(
        f'<circle cx="{x}" cy="{y}" r="1.5"/>'
        for x, y in ((12, 4), (17.7, 6.3), (20, 12), (17.7, 17.7), (12, 20), (6.3, 17.7), (4, 12), (6.3, 6.3))
    ),
    "reset": '<path d="M4 5v5h5"/><path d="M4.6 14.5A8 8 0 1 0 6 7.2L4 10"/>',
    "ban": '<circle cx="12" cy="12" r="8.5"/><path d="M6 6l12 12"/>',
    "grid": '<rect x="4" y="4" width="7" height="7" rx="1.5"/><rect x="13" y="4" width="7" height="7" rx="1.5"/><rect x="4" y="13" width="7" height="7" rx="1.5"/><rect x="13" y="13" width="7" height="7" rx="1.5"/>',
    "desktop": _SCREEN,
    "camera": '<path d="M4 8V5.5A1.5 1.5 0 0 1 5.500 4H8M16 4h2.500A1.500 1.500 0 0 1 20 5.500V8M20 16v2.500a1.500 1.500 0 0 1-1.500 1.500H16M8 20H5.500A1.500 1.500 0 0 1 4 18.500V16"/><path d="M7.500 10h2l1-1.500h3l1 1.500h2v5.500h-9z"/><circle cx="12" cy="12.600" r="1.300"/>',
    "switch": '<rect x="3" y="3.500" width="10" height="8" rx="1.500"/><rect x="11" y="12.500" width="10" height="8" rx="1.500"/><path d="M17 5.500v4M15 7.500l2 2 2-2"/>',
    "copy": '<rect x="8.500" y="8.500" width="12" height="12" rx="2"/><path d="M5.500 15.500H5a1.500 1.500 0 0 1-1.500-1.500V5A1.500 1.500 0 0 1 5 3.500h9A1.500 1.500 0 0 1 15.500 5v.5"/>',
    "paste": '<rect x="5" y="4.500" width="14" height="16.500" rx="2"/><rect x="9" y="2.800" width="6" height="3.500" rx="1"/><path d="M8.500 11.500h7M8.500 15.500h5"/>',
    "cut": '<circle cx="6.500" cy="17.500" r="2.500"/><circle cx="17.500" cy="17.500" r="2.500"/><path d="M8 15.500 17 4M16 15.500 7 4"/>',
    "undo": '<path d="M8 5 4 9l4 4"/><path d="M4 9h10a5.500 5.500 0 0 1 0 11H9"/>',
    "redo": '<path d="M16 5l4 4-4 4"/><path d="M20 9H10a5.500 5.500 0 0 0 0 11h5"/>',
    "select": '<path d="M4 8V4h4M16 4h4v4M20 16v4h-4M8 20H4v-4"/><rect x="8" y="8" width="8" height="8" rx="1"/>',
    "save": '<path d="M5 4h11l4 4v11a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1z"/><path d="M8 4v5h7V4M8 20v-6h8v6"/>',
    "globe": '<circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17M12 3.5c5 5 5 12 0 17M12 3.5c-5 5-5 12 0 17"/>',
    "search": _LENS,
    "smile": '<circle cx="12" cy="12" r="8.500"/><path d="M8.300 14c1.800 2.700 5.600 2.700 7.400 0M9 9.500v.6M15 9.500v.6"/>',
    "arrow-left": '<path d="M20 12H4M10 6l-6 6 6 6"/>',
    "arrow-right": '<path d="M4 12h16M14 6l6 6-6 6"/>',
    "arrow-up": '<path d="M12 20V4M6 10l6-6 6 6"/>',
    "arrow-down": '<path d="M12 4v16M6 14l6 6 6-6"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "minus": '<path d="M5 12h14"/>',
    "close": '<path d="M6 6l12 12M18 6 6 18"/>',
    "chevron-right": '<path d="M9 5l7 7-7 7"/>',
    "chevron-down": '<path d="M5 9l7 7 7-7"/>',
    "chevrons-right": '<path d="M5 6l6 6-6 6M13 6l6 6-6 6"/>',
    "chevrons-left": '<path d="M19 6l-6 6 6 6M11 6l-6 6 6 6"/>',
    "window-close": '<rect x="3.500" y="4" width="17" height="16" rx="2"/><path d="M3.500 8.500h17M9.700 12l4.600 4.600M14.300 12l-4.600 4.600"/>',
    "maximize": '<path d="M14 4h6v6M20 4l-7 7M10 20H4v-6M4 20l7-7"/>',
    "desk-left": '<rect x="3" y="4" width="18" height="13" rx="2"/><path d="M15.500 10.500h-7M11 8l-2.500 2.500L11 13M9 20.500h6"/>',
    "desk-right": '<rect x="3" y="4" width="18" height="13" rx="2"/><path d="M8.500 10.500h7M13 8l2.500 2.500L13 13M9 20.500h6"/>',
    "play": '<path d="M8 5.500v13l10.500-6.500z"/>',
    "skip-back": '<path d="M18 6v12l-9-6zM6 6v12"/>',
    "skip-next": '<path d="M6 6v12l9-6zM18 6v12"/>',
    "volume-up": _SPEAKER + '<path d="M15 9.500a3.500 3.500 0 0 1 0 5M17.500 7a7 7 0 0 1 0 10"/>',
    "volume-down": _SPEAKER + '<path d="M15 9.500a3.500 3.500 0 0 1 0 5"/>',
    "mute": _SPEAKER + '<path d="M15.500 9.500l5 5M20.500 9.500l-5 5"/>',
    "mouse": _MOUSE + '<path d="M12 7v3"/>',
    "mouse-left": _MOUSE + '<path d="M12 3v7H6M9 6.500v.5"/>',
    "mouse-right": _MOUSE + '<path d="M12 3v7h6M15 6.500v.5"/>',
    "mouse-middle": _MOUSE + '<rect x="10.500" y="6.500" width="3" height="5" rx="1.500"/>',
    "wheel": '<rect x="8" y="3" width="8" height="18" rx="4"/><path d="M8 9h8M8 12h8M8 15h8"/>',
    "target": '<circle cx="12" cy="12" r="6.500"/><circle cx="12" cy="12" r="1.500"/><path d="M12 2.500v4M12 17.500v4M2.500 12h4M17.500 12h4"/>',
    "lines": '<path d="M4 7h16M4 12h11M4 17h7"/>',
    "zoom-in": _LENS + '<path d="M10.500 8v5M8 10.500h5"/>',
    "zoom-out": _LENS + '<path d="M8 10.500h5"/>',
    "host-next": '<rect x="2.500" y="6" width="12" height="9" rx="1.500"/><path d="M6 19h5M17 8l4 3.500-4 3.500"/>',
    "host-prev": '<rect x="9.500" y="6" width="12" height="9" rx="1.500"/><path d="M13 19h5M7 8l-4 3.500L7 15"/>',
    "settings": '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>',
    "lock": '<rect x="5" y="10.500" width="14" height="10" rx="2"/><path d="M8 10.500V7.500a4 4 0 0 1 8 0v3M12 14.500v2"/>',
    "folder": '<path d="M3.500 18V6A1.500 1.500 0 0 1 5 4.500h4.500l2 2.500H19A1.500 1.500 0 0 1 20.500 8.500V18a1.500 1.500 0 0 1-1.500 1.500H5A1.500 1.500 0 0 1 3.500 18z"/><path d="M3.500 11h17"/>',
    "terminal": '<rect x="3" y="4.500" width="18" height="15" rx="2"/><path d="M7 9.500l3 2.500-3 2.500M12.500 15H17"/>',
    "calculator": '<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M8.500 7.500h7M9 12v.1M12 12v.1M15 12v.1M9 16v.1M12 16v.1M15 16v.1"/>',
    "keyboard": '<rect x="2.500" y="6" width="19" height="12" rx="2"/><path d="M6.500 10v.1M10 10v.1M14 10v.1M17.500 10v.1M8 14.200h8"/>',
    "external": '<path d="M13.500 4H20v6.500M20 4l-9 9"/><path d="M17.500 14v4.500A1.500 1.500 0 0 1 16 20H5.500A1.500 1.500 0 0 1 4 18.500V8a1.500 1.500 0 0 1 1.500-1.500H10"/>',
    "haptic": '<circle cx="12" cy="12" r="2"/><circle cx="12" cy="12" r="5.500"/><circle cx="12" cy="12" r="9"/>',
    "buttons": '<rect x="3" y="5" width="11" height="5" rx="2.500"/><rect x="3" y="14" width="18" height="5" rx="2.500"/><circle cx="18.500" cy="7.500" r="2.500"/>',
    "hosts": '<rect x="2.500" y="9.500" width="11" height="8" rx="1.500"/><path d="M5.500 20.500h5M9 6V5a1.500 1.500 0 0 1 1.500-1.500H20A1.500 1.500 0 0 1 21.500 5v7a1.500 1.500 0 0 1-1.500 1.500h-3"/>',
    "gesture": '<path d="M12 3v18M3 12h18M9.500 5.500 12 3l2.500 2.500M9.500 18.500 12 21l2.500-2.500M5.500 9.500 3 12l2.500 2.500M18.500 9.500 21 12l-2.500 2.500"/>',
    "bolt": '<path d="M13 3 6 13.500h5L10.500 21 18 10.500h-5z"/>',
}


@lru_cache(maxsize=512)
def icon_pixmap(name: str, color: str, size: int, ratio: float = 2.0) -> QtGui.QPixmap:
    body = ICONS.get(name, ICONS["keyboard"])
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
        f'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">{body}</svg>'
    )
    pixels = max(1, round(size * ratio))
    image = QtGui.QImage(pixels, pixels, QtGui.QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(0)
    painter = QtGui.QPainter(image)
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    QtSvg.QSvgRenderer(QtCore.QByteArray(svg.encode())).render(painter)
    painter.end()
    pixmap = QtGui.QPixmap.fromImage(image)
    pixmap.setDevicePixelRatio(ratio)
    return pixmap


def icon(name: str, color: str = "#f2f3f4", size: int = 20) -> QtGui.QIcon:
    return QtGui.QIcon(icon_pixmap(name, color, size))


def draw_icon(painter: QtGui.QPainter, name: str, center: QtCore.QPointF, size: int, color: str) -> None:
    pixmap = icon_pixmap(name, color, size)
    painter.drawPixmap(QtCore.QPointF(center.x() - size / 2, center.y() - size / 2), pixmap)
