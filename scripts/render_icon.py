#!/usr/bin/env python3

from __future__ import annotations

import io
import os
import re
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image
from PySide6 import QtCore, QtGui, QtSvg

ASSETS = Path(__file__).resolve().parents[1] / "assets"
ICO_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def render(svg: str, size: int) -> Image.Image:
    if size <= 48:
        svg = re.sub(r'(<g id="mouse" transform=")[^"]*', r"\1translate(16 496) scale(.5)", svg)
        svg = re.sub(r'<rect id="border".*?/>', "", svg)
    image = QtGui.QImage(size, size, QtGui.QImage.Format.Format_ARGB32)
    image.fill(0)
    painter = QtGui.QPainter(image)
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    QtSvg.QSvgRenderer(QtCore.QByteArray(svg.encode())).render(painter)
    painter.end()
    buffer = QtCore.QBuffer()
    buffer.open(QtCore.QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return Image.open(io.BytesIO(bytes(buffer.data()))).convert("RGBA")


def main() -> None:
    svg = (ASSETS / "app_icon.svg").read_text(encoding="utf-8")
    render(svg, 256).save(ASSETS / "app_icon.png")
    images = [render(svg, size) for size in ICO_SIZES]
    images[-1].save(
        ASSETS / "app_icon.ico", sizes=[(size, size) for size in ICO_SIZES], append_images=images[:-1]
    )


if __name__ == "__main__":
    main()
