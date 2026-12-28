from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen

from .qt import QtCore, QtGui, QtSvg, Signal

log = logging.getLogger(__name__)

SIDE = 128
GOOD_SIDE = 64
MAX_BYTES = 2_000_000
MAX_DOWNLOADS = 6
TIMEOUT = 8
RETRY_SECONDS = 60
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/140.0 Safari/537.36"}


class _IconLinks(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.icons: list[tuple[int, str]] = []
        self.manifest = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {name: value or "" for name, value in attrs}
        rels = values.get("rel", "").lower().split()
        href = values.get("href", "").strip()
        if tag != "link" or not href:
            return
        if "manifest" in rels:
            self.manifest = href
        elif "icon" in rels:
            self.icons.append((_rank(values.get("sizes", ""), href), href))
        elif any(rel.startswith("apple-touch-icon") for rel in rels):
            self.icons.append((_rank(values.get("sizes", "") or "180x180", href) - 1, href))


def _rank(sizes: str, address: str) -> int:
    if sizes == "any" or address.lower().split("?")[0].endswith(".svg"):
        return 200
    widths = [int(size.split("x")[0]) for size in sizes.lower().split() if size.split("x")[0].isdigit()]
    if not widths:
        return 60
    return 300 - min(max(widths), 1024) // 16 if max(widths) >= GOOD_SIDE else max(widths)


def icon_addresses(page: str, base: str) -> tuple[list[str], str]:
    parser = _IconLinks()
    parser.feed(page)
    ordered = sorted(parser.icons, key=lambda item: -item[0])
    manifest = urljoin(base, parser.manifest) if parser.manifest else ""
    return [urljoin(base, address) for _rank_value, address in ordered], manifest


def _download(address: str) -> tuple[bytes, str]:
    if urlsplit(address).scheme not in ("http", "https", "data"):
        raise ValueError(f"unsupported address {address[:40]}")
    with urlopen(Request(address, headers=HEADERS), timeout=TIMEOUT) as reply:
        return reply.read(MAX_BYTES), reply.geturl()


def _manifest_icons(address: str) -> list[str]:
    data, base = _download(address)
    icons = json.loads(data.decode("utf-8-sig")).get("icons", [])
    usable = [icon for icon in icons if icon.get("src") and icon.get("purpose", "any") != "monochrome"]
    usable.sort(key=lambda icon: -_rank(icon.get("sizes", ""), icon["src"]))
    return [urljoin(base, icon["src"]) for icon in usable[:2]]


def decode_icon(data: bytes) -> QtGui.QImage:
    if b"<svg" in data[:2000].lower():
        renderer = QtSvg.QSvgRenderer(QtCore.QByteArray(data))
        if not renderer.isValid():
            return QtGui.QImage()
        image = QtGui.QImage(SIDE, SIDE, QtGui.QImage.Format.Format_ARGB32)
        image.fill(0)
        painter = QtGui.QPainter(image)
        renderer.render(painter)
        painter.end()
        return image
    buffer = QtCore.QBuffer()
    buffer.setData(data)
    buffer.open(QtCore.QIODevice.OpenModeFlag.ReadOnly)
    reader = QtGui.QImageReader(buffer)
    best = reader.read()
    while reader.jumpToNextImage():
        image = reader.read()
        if image.width() > best.width():
            best = image
    return best


def _finish(image: QtGui.QImage) -> QtGui.QImage:
    if max(image.width(), image.height()) > SIDE:
        image = image.scaled(
            SIDE, SIDE, QtCore.Qt.AspectRatioMode.KeepAspectRatio, QtCore.Qt.TransformationMode.SmoothTransformation
        )
    image = image.convertToFormat(QtGui.QImage.Format.Format_ARGB32)
    right, bottom = image.width() - 1, image.height() - 1
    if any(image.pixelColor(x, y).alpha() < 250 for x in (0, right) for y in (0, bottom)):
        return image
    rounded = QtGui.QImage(image.size(), QtGui.QImage.Format.Format_ARGB32)
    rounded.fill(0)
    painter = QtGui.QPainter(rounded)
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    painter.setBrush(QtGui.QBrush(image))
    radius = image.width() * 0.22
    painter.drawRoundedRect(QtCore.QRectF(image.rect()), radius, radius)
    painter.end()
    return rounded


def fetch_icon(url: str) -> QtGui.QImage:
    base, addresses, manifest = url, [], ""
    try:
        page, base = _download(url)
        addresses, manifest = icon_addresses(page.decode("utf-8", "replace"), base)
    except (OSError, ValueError) as exc:
        log.info("Could not read %s: %s", urlsplit(url).hostname, exc)

    def candidates():
        yield from addresses
        if manifest:
            try:
                yield from _manifest_icons(manifest)
            except (OSError, ValueError, AttributeError) as exc:
                log.info("Unusable manifest: %s", exc)
        yield urljoin(url, "/favicon.ico")

    best = QtGui.QImage()
    for count, address in enumerate(candidates()):
        if count >= MAX_DOWNLOADS or best.width() >= GOOD_SIDE:
            break
        try:
            image = decode_icon(_download(address)[0])
        except (OSError, ValueError) as exc:
            log.info("Icon not available: %s", exc)
            continue
        if image.width() > best.width():
            best = image
    return best if best.isNull() else _finish(best)


class SiteIcons(QtCore.QObject):
    ready = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.folder: Path | None = None
        self._pixmaps: dict[str, QtGui.QPixmap] = {}
        self._requested: dict[str, float] = {}

    def path(self, url: str) -> Path:
        assert self.folder is not None
        return self.folder / f"{hashlib.sha256(url.encode()).hexdigest()[:24]}.png"

    def pixmap(self, url: str) -> QtGui.QPixmap:
        if url in self._pixmaps:
            return self._pixmaps[url]
        if self.folder is None:
            return QtGui.QPixmap()
        pixmap = QtGui.QPixmap(str(self.path(url)))
        if not pixmap.isNull():
            self._pixmaps[url] = pixmap
        elif time.monotonic() - self._requested.get(url, float("-inf")) > RETRY_SECONDS:
            self._requested[url] = time.monotonic()
            threading.Thread(target=self._fetch, args=(url,), name="mxmouse-icon", daemon=True).start()
        return pixmap

    def _fetch(self, url: str) -> None:
        try:
            image = fetch_icon(url)
            if image.isNull():
                return
            path = self.path(url)
            path.parent.mkdir(parents=True, exist_ok=True)
            image.save(str(path), "PNG")
            self.ready.emit()
        except Exception:
            log.exception("Could not get a website icon")


site_icons = SiteIcons()
