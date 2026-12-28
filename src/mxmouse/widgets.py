from __future__ import annotations

import logging
import threading
from typing import Callable

from .actions import (
    ACTION_DEFINITIONS,
    CATEGORIES,
    COMMAND_PREFIX,
    KEYS_PREFIX,
    OPEN_PREFIX,
    app_action,
    app_parts,
    custom_keys,
    custom_payload,
    is_custom,
    keys_label,
    web_action,
    web_address,
)
from .apps import InstalledApp, app_pixmap, list_apps
from .device import ButtonDefinition, DeviceModel
from .icons import draw_icon, icon, icon_pixmap
from .i18n import tr
from .input import KEYS
from .qt import QtCore, QtGui, QtWidgets, Signal, event_pos
from .ring import BUBBLE, RADIUS, action_pixmap, hit_test, paint_ring
from .theme import ACCENT, MUTED, ON_ACCENT, TEXT

Qt = QtCore.Qt


def label(text: str, name: str = "", wrap: bool = False) -> QtWidgets.QLabel:
    widget = QtWidgets.QLabel(tr(text))
    widget.setObjectName(name)
    widget.setWordWrap(wrap)
    return widget


def button(text: str, name: str, clicked: Callable[[], None]) -> QtWidgets.QPushButton:
    widget = QtWidgets.QPushButton(tr(text))
    widget.setObjectName(name)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    widget.clicked.connect(lambda _checked=False: clicked())
    return widget


def state_icon(name: str, size: int = 20) -> QtGui.QIcon:
    states = QtGui.QIcon()
    states.addPixmap(icon_pixmap(name, TEXT, size), QtGui.QIcon.Mode.Normal, QtGui.QIcon.State.Off)
    states.addPixmap(icon_pixmap(name, ON_ACCENT, size), QtGui.QIcon.Mode.Normal, QtGui.QIcon.State.On)
    return states


def scrollable(content: QtWidgets.QWidget) -> QtWidgets.QScrollArea:
    area = QtWidgets.QScrollArea()
    area.setWidgetResizable(True)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setWidget(content)
    return area


class Switch(QtWidgets.QAbstractButton):
    def __init__(self) -> None:
        super().__init__()
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(46, 26)

    def paintEvent(self, event: QtGui.QPaintEvent) -> None:
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        focus = QtGui.QPen(QtGui.QColor(TEXT), 1) if self.hasFocus() else QtGui.QPen(Qt.PenStyle.NoPen)
        painter.setPen(focus)
        painter.setBrush(QtGui.QColor(ACCENT if self.isChecked() else "#4a4d4f"))
        painter.drawRoundedRect(QtCore.QRectF(1, 1, 44, 24), 12, 12)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QtGui.QColor(ON_ACCENT if self.isChecked() else TEXT))
        painter.drawEllipse(QtCore.QPointF(33 if self.isChecked() else 13, 13), 8, 8)


class Slider(QtWidgets.QWidget):
    changed = Signal(int)

    def __init__(self, title: str, low: int, high: int, step: int = 1, fmt: Callable[[int], str] = str):
        super().__init__()
        self._step, self._fmt = step, fmt
        layout = QtWidgets.QGridLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setVerticalSpacing(4)
        self.value_label = label("", "Value")
        self.slider = QtWidgets.QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(low // step, high // step)
        self.slider.setAccessibleName(tr(title))
        layout.addWidget(label(title), 0, 0)
        layout.addWidget(self.value_label, 0, 1, Qt.AlignmentFlag.AlignRight)
        layout.addWidget(self.slider, 1, 0, 1, 2)
        self._timer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(180)
        self._timer.timeout.connect(lambda: self.changed.emit(self.value()))
        self.slider.valueChanged.connect(self._on_value)

    def value(self) -> int:
        return self.slider.value() * self._step

    def set_value(self, value: int) -> None:
        self.slider.blockSignals(True)
        self.slider.setValue(round(value / self._step))
        self.slider.blockSignals(False)
        self.value_label.setText(self._fmt(self.value()))

    def set_high(self, high: int) -> None:
        self.slider.blockSignals(True)
        self.slider.setMaximum(high // self._step)
        self.slider.blockSignals(False)
        self.value_label.setText(self._fmt(self.value()))

    def _on_value(self, _value: int) -> None:
        self.value_label.setText(self._fmt(self.value()))
        self._timer.start()


class Card(QtWidgets.QFrame):
    def __init__(self, title: str, description: str = "", trailing: QtWidgets.QWidget | None = None):
        super().__init__()
        self.setObjectName("Card")
        self.body = QtWidgets.QVBoxLayout(self)
        self.body.setContentsMargins(20, 16, 20, 16)
        self.body.setSpacing(12)
        header = QtWidgets.QHBoxLayout()
        texts = QtWidgets.QVBoxLayout()
        texts.setSpacing(3)
        texts.addWidget(label(title, "CardTitle"))
        if description:
            texts.addWidget(label(description, "Muted", wrap=True))
        header.addLayout(texts, 1)
        if trailing is not None:
            trailing.setAccessibleName(tr(title))
            header.addWidget(trailing, 0, Qt.AlignmentFlag.AlignVCenter)
        self.body.addLayout(header)


class MouseMap(QtWidgets.QWidget):
    selected = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumSize(560, 420)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(tr("Mapa de botones del ratón"))
        self._model: DeviceModel | None = None
        self._pixmap = QtGui.QPixmap()
        self._scaled = QtGui.QPixmap()
        self._captions: dict[str, tuple[str, str]] = {}
        self._selected = ""
        self._hover = ""

    def set_model(self, model: DeviceModel, image_path: str) -> None:
        self._model = model
        self._pixmap = QtGui.QPixmap(image_path)
        self._scaled = QtGui.QPixmap()
        self.update()

    def set_captions(self, captions: dict[str, tuple[str, str]]) -> None:
        self._captions = captions
        self.update()

    def set_selected(self, button_id: str) -> None:
        self._selected = button_id
        self.update()

    def resizeEvent(self, event: QtGui.QResizeEvent) -> None:
        self._scaled = QtGui.QPixmap()

    def _image_rect(self) -> QtCore.QRectF:
        height = min(self.height() - 40, 620)
        width = height * self._pixmap.width() / max(1, self._pixmap.height())
        limit = max(230.0, min(self.width() * 0.46, self.width() - 2 * 232.0))
        if width > limit:
            width, height = limit, height * limit / width
        return QtCore.QRectF((self.width() - width) / 2, (self.height() - height) / 2, width, height)

    def _fonts(self) -> tuple[QtGui.QFont, QtGui.QFont]:
        title = QtGui.QFont(self.font())
        title.setPixelSize(14)
        title.setWeight(QtGui.QFont.Weight.DemiBold)
        detail = QtGui.QFont(self.font())
        detail.setPixelSize(12)
        return title, detail

    def _layout(self) -> list[tuple[ButtonDefinition, QtCore.QPointF, QtCore.QRectF]]:
        if self._model is None or self._pixmap.isNull():
            return []
        image = self._image_rect()
        title_font, detail_font = self._fonts()
        title_metrics, detail_metrics = QtGui.QFontMetrics(title_font), QtGui.QFontMetrics(detail_font)
        result = []
        for side in ("left", "right"):
            buttons = sorted((item for item in self._model.buttons if item.side == side), key=lambda b: b.marker[1])
            previous = -1e9
            spots = [
                QtCore.QPointF(image.x() + b.marker[0] * image.width(), image.y() + b.marker[1] * image.height())
                for b in buttons
            ]
            gap, box_height = 14.0, 52.0
            middle = sum(spot.y() for spot in spots) / max(1, len(spots))
            top = middle - (len(spots) * (box_height + gap) - gap) / 2
            for item, spot in zip(buttons, spots):
                title, detail = self._captions.get(item.button_id, (item.label, ""))
                width = max(title_metrics.horizontalAdvance(title), detail_metrics.horizontalAdvance(detail)) + 32
                width = min(width, (self.width() - image.width()) / 2 - 36)
                y = max(top, previous + gap) if side == "left" else max(spot.y() - box_height / 2, previous + gap)
                previous = y + box_height
                x = image.left() - 26 - width if side == "left" else image.right() + 26
                result.append((item, spot, QtCore.QRectF(x, y, width, box_height)))
        return result

    def paintEvent(self, event: QtGui.QPaintEvent) -> None:
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
        if self._pixmap.isNull():
            return
        image = self._image_rect()
        shadow = QtGui.QRadialGradient(image.center() + QtCore.QPointF(12, image.height() * 0.12), image.height() * 0.62)
        shadow.setColorAt(0, QtGui.QColor(0, 0, 0, 170))
        shadow.setColorAt(1, QtGui.QColor(0, 0, 0, 0))
        painter.fillRect(self.rect(), shadow)
        if self._scaled.isNull():
            ratio = self.devicePixelRatioF()
            self._scaled = self._pixmap.scaled(
                QtCore.QSizeF(image.width() * ratio, image.height() * ratio).toSize(),
                Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        painter.drawPixmap(image, self._scaled, QtCore.QRectF(self._scaled.rect()))

        title_font, detail_font = self._fonts()
        layout = self._layout()
        for item, spot, box in layout:
            active = item.button_id in (self._selected, self._hover)
            anchor = QtCore.QPointF(box.right() if item.side == "left" else box.left(), box.center().y())
            for color, width in (("#000000", 3.4), (ACCENT if active else "#ffffff", 1.3)):
                painter.setPen(QtGui.QPen(QtGui.QColor(color), width))
                painter.setOpacity(0.35 if color == "#000000" else 1.0 if active else 0.6)
                painter.drawLine(anchor, spot)
            painter.setOpacity(1)
        for item, spot, box in layout:
            chosen, active = item.button_id == self._selected, item.button_id in (self._selected, self._hover)
            painter.setPen(QtGui.QPen(QtGui.QColor(ACCENT if active else "#ffffff"), 2))
            painter.setBrush(QtGui.QColor(20, 20, 20, 215))
            painter.drawEllipse(spot, 7, 7)
            if active:
                painter.setBrush(QtGui.QColor(ACCENT))
                painter.drawEllipse(spot, 3, 3)
            painter.setPen(QtGui.QPen(QtGui.QColor(ACCENT if active else "#343637"), 1))
            painter.setBrush(QtGui.QColor(ACCENT if chosen else "#000000"))
            painter.drawRoundedRect(box, 6, 6)
            title, detail = self._captions.get(item.button_id, (item.label, ""))
            inner = box.adjusted(16, 8, -14, -8)
            painter.setPen(QtGui.QColor(ON_ACCENT if chosen else TEXT))
            painter.setFont(title_font)
            text = QtGui.QFontMetrics(title_font).elidedText(title, Qt.TextElideMode.ElideRight, int(inner.width()) + 2)
            painter.drawText(inner, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft, text)
            painter.setPen(QtGui.QColor(ON_ACCENT if chosen else MUTED))
            painter.setFont(detail_font)
            text = QtGui.QFontMetrics(detail_font).elidedText(detail, Qt.TextElideMode.ElideRight, int(inner.width()) + 2)
            painter.drawText(inner, Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignLeft, text)

    def _button_at(self, point: QtCore.QPointF) -> str:
        for item, spot, box in self._layout():
            if box.contains(point) or (spot - point).manhattanLength() <= 18:
                return item.button_id
        return ""

    def mouseMoveEvent(self, event: QtGui.QMouseEvent) -> None:
        hover = self._button_at(event_pos(event))
        if hover != self._hover:
            self._hover = hover
            self.setCursor(Qt.CursorShape.PointingHandCursor if hover else Qt.CursorShape.ArrowCursor)
            self.update()

    def leaveEvent(self, event: QtCore.QEvent) -> None:
        self._hover = ""
        self.update()

    def mousePressEvent(self, event: QtGui.QMouseEvent) -> None:
        self.selected.emit(self._button_at(event_pos(event)))

    def keyPressEvent(self, event: QtGui.QKeyEvent) -> None:
        ids = [item.button_id for item, _spot, _box in self._layout()]
        steps = {int(Qt.Key.Key_Down): 1, int(Qt.Key.Key_Right): 1, int(Qt.Key.Key_Up): -1, int(Qt.Key.Key_Left): -1}
        key = int(event.key())
        if key in steps and ids:
            index = ids.index(self._selected) + steps[key] if self._selected in ids else 0
            self.selected.emit(ids[index % len(ids)])
        elif key == int(Qt.Key.Key_Escape):
            self.selected.emit("")
        else:
            super().keyPressEvent(event)


_QT_KEYS = {
    "Escape": "ESC", "Tab": "TAB", "Backtab": "TAB", "Backspace": "BACKSPACE", "Return": "ENTER", "Enter": "ENTER",
    "Insert": "INSERT", "Delete": "DELETE", "Home": "HOME", "End": "END", "Left": "LEFT", "Up": "UP",
    "Right": "RIGHT", "Down": "DOWN", "PageUp": "PAGEUP", "PageDown": "PAGEDOWN", "Space": "SPACE",
    "Minus": "MINUS", "Equal": "EQUAL", "Comma": "COMMA", "Period": "DOT", "Print": "SYSRQ", "Plus": "KPPLUS",
}


def shortcut_from_event(key: int, modifiers: QtCore.Qt.KeyboardModifier) -> tuple[str, ...]:
    if int(Qt.Key.Key_A) <= key <= int(Qt.Key.Key_Z) or int(Qt.Key.Key_0) <= key <= int(Qt.Key.Key_9):
        name = chr(key)
    elif int(Qt.Key.Key_F1) <= key <= int(Qt.Key.Key_F24):
        name = f"F{key - int(Qt.Key.Key_F1) + 1}"
    else:
        name = next((ours for qt, ours in _QT_KEYS.items() if int(getattr(Qt.Key, f"Key_{qt}")) == key), "")
    if f"KEY_{name}" not in KEYS:
        return ()
    names = []
    for modifier, held in (
        (Qt.KeyboardModifier.ControlModifier, "KEY_LEFTCTRL"),
        (Qt.KeyboardModifier.MetaModifier, "KEY_LEFTMETA"),
        (Qt.KeyboardModifier.AltModifier, "KEY_LEFTALT"),
        (Qt.KeyboardModifier.ShiftModifier, "KEY_LEFTSHIFT"),
    ):
        if modifiers & modifier:
            names.append(held)
    return (*names, f"KEY_{name}")


class ShortcutEdit(QtWidgets.QLineEdit):
    captured = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setReadOnly(True)
        self.setPlaceholderText(tr("Haz clic y pulsa la combinación"))

    def event(self, event: QtCore.QEvent) -> bool:
        if event.type() == QtCore.QEvent.Type.ShortcutOverride:
            event.accept()
            return True
        if event.type() == QtCore.QEvent.Type.KeyPress:
            self.keyPressEvent(event)
            return True
        return super().event(event)

    def keyPressEvent(self, event: QtGui.QKeyEvent) -> None:
        keys = shortcut_from_event(int(event.key()), event.modifiers())
        if keys:
            self.setText(keys_label(keys))
            self.captured.emit(KEYS_PREFIX + "+".join(keys))


class AppChooser(QtWidgets.QDialog):
    _loaded = Signal(object)

    def __init__(self, parent: QtWidgets.QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle(tr("Elegir aplicación"))
        self.resize(460, 580)
        self.choice: InstalledApp | None = None
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)
        self.search = QtWidgets.QLineEdit()
        self.search.setPlaceholderText(tr("Buscar aplicación"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda _text: self._filter())
        self.search.installEventFilter(self)
        layout.addWidget(self.search)
        self.status = label("Buscando aplicaciones…", "Muted")
        layout.addWidget(self.status)
        self.list = QtWidgets.QListWidget()
        self.list.setObjectName("AppList")
        self.list.setIconSize(QtCore.QSize(28, 28))
        self.list.setUniformItemSizes(True)
        self.list.itemSelectionChanged.connect(lambda: self.accept_button.setEnabled(self._current() is not None))
        self.list.itemDoubleClicked.connect(lambda _item: self.accept())
        layout.addWidget(self.list, 1)
        actions = QtWidgets.QHBoxLayout()
        actions.addStretch()
        actions.addWidget(button("Cancelar", "Secondary", self.reject))
        self.accept_button = button("Elegir", "Primary", self.accept)
        self.accept_button.setDefault(True)
        self.accept_button.setEnabled(False)
        actions.addWidget(self.accept_button)
        layout.addLayout(actions)

        self._without_icon: list[QtWidgets.QListWidgetItem] = []
        self._icon_timer = QtCore.QTimer(self)
        self._icon_timer.timeout.connect(self._load_icons)
        self._loaded.connect(self._show_apps)
        threading.Thread(target=self._load, name="mxmouse-apps", daemon=True).start()

    def _load(self) -> None:
        try:
            apps = list_apps()
        except Exception:
            logging.getLogger(__name__).exception("Could not list the applications")
            apps = []
        try:
            self._loaded.emit(apps)
        except RuntimeError:
            pass

    def _show_apps(self, apps: list[InstalledApp]) -> None:
        for app in apps:
            item = QtWidgets.QListWidgetItem(icon("external", MUTED, 28), app.name)
            item.setData(Qt.ItemDataRole.UserRole, app)
            item.setSizeHint(QtCore.QSize(0, 44))
            self.list.addItem(item)
            self._without_icon.append(item)
        self._filter()
        self._icon_timer.start(0)

    def _load_icons(self) -> None:
        if not self._without_icon or not self.isVisible():
            self._icon_timer.stop()
            return
        view = self.list.viewport().rect()
        on_screen = (item for item in self._without_icon if self.list.visualItemRect(item).intersects(view))
        item = next(on_screen, self._without_icon[0])
        self._without_icon.remove(item)
        pixmap = app_pixmap(item.data(Qt.ItemDataRole.UserRole).target, 32)
        if not pixmap.isNull():
            item.setIcon(QtGui.QIcon(pixmap))

    def _filter(self) -> None:
        query = self.search.text().strip().casefold()
        first = None
        for row in range(self.list.count()):
            item = self.list.item(row)
            hidden = query not in item.text().casefold()
            item.setHidden(hidden)
            if first is None and not hidden:
                first = item
        self.list.setCurrentItem(first if query else None)
        self.status.setText(tr("No se encontró ninguna. Puedes indicar la ruta a mano en el panel."))
        self.status.setVisible(first is None)

    def _current(self) -> InstalledApp | None:
        item = self.list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item is not None and not item.isHidden() else None

    def eventFilter(self, watched: QtCore.QObject, event: QtCore.QEvent) -> bool:
        if event.type() == QtCore.QEvent.Type.KeyPress and int(event.key()) in (int(Qt.Key.Key_Up), int(Qt.Key.Key_Down)):
            QtWidgets.QApplication.sendEvent(self.list, event)
            return True
        return super().eventFilter(watched, event)

    def accept(self) -> None:
        self.choice = self._current()
        if self.choice is not None:
            super().accept()


class ActionPicker(QtWidgets.QWidget):
    chosen = Signal(str)

    def __init__(self, exclude: tuple[str, ...] = ()):
        super().__init__()
        self._exclude = set(exclude)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        self.search = QtWidgets.QLineEdit()
        self.search.setPlaceholderText(tr("Buscar acción"))
        self.search.setClearButtonEnabled(True)
        self.search.addAction(icon("search", MUTED), QtWidgets.QLineEdit.ActionPosition.TrailingPosition)
        self.search.textChanged.connect(lambda _text: self._refresh())
        layout.addWidget(self.search)

        content = QtWidgets.QWidget()
        self._list = QtWidgets.QVBoxLayout(content)
        self._list.setContentsMargins(0, 0, 8, 12)
        self._list.setSpacing(6)
        self._area = scrollable(content)
        layout.addWidget(self._area, 1)

        self._rows: dict[str, tuple[str, QtWidgets.QPushButton]] = {}
        self._headers: dict[str, QtWidgets.QPushButton] = {}
        self._open = {"recommended"}
        for category, title in CATEGORIES:
            self._add_header(category, title)
            for definition in ACTION_DEFINITIONS:
                if definition.category == category:
                    self._add_row(category, definition.action_id, definition.label, definition.icon)
        self._add_header("custom", "Personalizado")
        self._custom = self._build_custom()
        self._list.addWidget(self._custom)
        self._list.addStretch()
        self._refresh()

    def _add_header(self, category: str, title: str) -> None:
        header = button(title, "Category", lambda: self._toggle(category))
        self._headers[category] = header
        self._list.addWidget(header)

    def _add_row(self, category: str, action_id: str, text: str, icon_name: str) -> None:
        row = button(f"  {tr(text)}", "ActionRow", lambda: self._pick(action_id))
        row.setCheckable(True)
        row.setIcon(state_icon(icon_name))
        row.setIconSize(QtCore.QSize(20, 20))
        self._rows[action_id] = (category, row)
        self._list.addWidget(row)

    def _build_custom(self) -> QtWidgets.QWidget:
        host = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(host)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(7)
        layout.addWidget(label("Atajo de teclado", "Muted"))
        self.shortcut = ShortcutEdit()
        self.shortcut.captured.connect(self.chosen.emit)
        layout.addWidget(self.shortcut)
        layout.addWidget(label("Abrir aplicación instalada", "Muted"))
        self.app_button = button("", "ActionRow", self._choose_app)
        self.app_button.setIconSize(QtCore.QSize(20, 20))
        layout.addWidget(self.app_button)
        layout.addWidget(label("Abrir web", "Muted"))
        self.web = QtWidgets.QLineEdit()
        self.web.setPlaceholderText(tr("Dirección, por ejemplo youtube.com"))
        self.web_icon = self.web.addAction(icon("globe", MUTED), QtWidgets.QLineEdit.ActionPosition.LeadingPosition)
        self.web.editingFinished.connect(self._on_web)
        layout.addWidget(self.web)
        layout.addWidget(label("Abrir archivo u otro programa", "Muted"))
        self.target = QtWidgets.QLineEdit()
        self.target.setPlaceholderText(tr("Ruta"))
        self.target_icon = self.target.addAction(
            icon("external", MUTED), QtWidgets.QLineEdit.ActionPosition.LeadingPosition
        )
        self.target.addAction(icon("folder", TEXT), QtWidgets.QLineEdit.ActionPosition.TrailingPosition).triggered.connect(
            lambda _checked=False: self._browse()
        )
        self.target.editingFinished.connect(lambda: self._custom_text(OPEN_PREFIX, self.target))
        layout.addWidget(self.target)
        layout.addWidget(label("Ejecutar comando", "Muted"))
        self.command = QtWidgets.QLineEdit()
        self.command.setPlaceholderText(tr("Comando"))
        self.command.editingFinished.connect(lambda: self._custom_text(COMMAND_PREFIX, self.command))
        layout.addWidget(self.command)
        return host

    def _choose_app(self) -> None:
        dialog = AppChooser(self)
        if dialog.exec() if hasattr(dialog, "exec") else dialog.exec_():
            self._pick(app_action(dialog.choice.name, dialog.choice.target))

    def _browse(self) -> None:
        path, _filter = QtWidgets.QFileDialog.getOpenFileName(self, tr("Elegir aplicación o archivo"))
        if path:
            self.target.setText(path)
            self._custom_text(OPEN_PREFIX, self.target)

    def _custom_text(self, prefix: str, field: QtWidgets.QLineEdit) -> None:
        text = field.text().strip()
        if text and prefix + text != self._value:
            self._pick(prefix + text)

    def _on_web(self) -> None:
        text = self.web.text().strip()
        if text and web_action(text) != self._value:
            self._pick(web_action(text))

    def refresh_icons(self) -> None:
        pixmap = action_pixmap(self._value) if self._value.startswith(OPEN_PREFIX) else QtGui.QPixmap()
        is_web = bool(web_address(self._value))
        for action, name, chosen in ((self.web_icon, "globe", is_web), (self.target_icon, "external", not is_web)):
            action.setIcon(QtGui.QIcon(pixmap) if chosen and not pixmap.isNull() else icon(name, MUTED))

    _value = ""

    def _pick(self, action_id: str) -> None:
        self.set_value(action_id, reveal=False)
        self.chosen.emit(action_id)

    def set_value(self, action_id: str, reveal: bool = True) -> None:
        self._value = action_id
        for row_id, (_category, row) in self._rows.items():
            row.setChecked(row_id == action_id)
        self.shortcut.setText(keys_label(custom_keys(action_id)))
        name, target = app_parts(action_id)
        self.app_button.setText(f"  {name or tr('Elegir de la lista')}")
        self.app_button.setIcon(QtGui.QIcon(app_pixmap(target, 32)) if target else icon("search", MUTED))
        address = web_address(action_id)
        self.web.setText(address)
        self.refresh_icons()
        self.target.setText(custom_payload(action_id) if action_id.startswith(OPEN_PREFIX) and not address else "")
        self.command.setText(custom_payload(action_id) if action_id.startswith(COMMAND_PREFIX) else "")
        if reveal:
            self.search.clear()
            category = "custom" if is_custom(action_id) else self._rows.get(action_id, ("recommended", None))[0]
            self._open = {"recommended", category}
            self._refresh()
            target = self._custom if category == "custom" else self._rows.get(action_id, ("", None))[1]
            if target is not None:
                QtCore.QTimer.singleShot(0, lambda: self._area.ensureWidgetVisible(target, 0, 60))

    def _toggle(self, category: str) -> None:
        self._open ^= {category}
        self._refresh()

    def _refresh(self) -> None:
        query = self.search.text().strip().casefold()
        matches: set[str] = set()
        for action_id, (category, row) in self._rows.items():
            matched = action_id not in self._exclude and query in row.text().casefold()
            if matched:
                matches.add(category)
            row.setVisible(matched and (bool(query) or category in self._open))
        for category, header in self._headers.items():
            header.setVisible(not query or category in matches)
            header.setIcon(icon("chevron-down" if query or category in self._open else "chevron-right", MUTED, 14))
        self._custom.setVisible(not query and "custom" in self._open)


class RingEditor(QtWidgets.QWidget):
    selected = Signal(int)
    SCALE = 1.7

    def __init__(self) -> None:
        super().__init__()
        self.items: list[str] = []
        self.index = 0
        self._hover: int | None = None
        side = int((RADIUS + BUBBLE + 24) * 2 * self.SCALE)
        self.setMinimumSize(side, side)
        self.setMouseTracking(True)
        self.setAccessibleName(tr("Vista previa de la rueda de acciones"))

    def set_items(self, items: list[str], index: int) -> None:
        self.items, self.index = list(items), index
        self.update()

    def _center(self) -> QtCore.QPointF:
        return QtCore.QPointF(self.width() / 2, self.height() / 2)

    def _hit(self, event: QtGui.QMouseEvent) -> int | None:
        hit = hit_test(event_pos(event), self._center(), len(self.items), self.SCALE)
        return hit if hit is not None and hit >= 0 else None

    def mouseMoveEvent(self, event: QtGui.QMouseEvent) -> None:
        self._hover = self._hit(event)
        self.setCursor(Qt.CursorShape.ArrowCursor if self._hover is None else Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, event: QtGui.QMouseEvent) -> None:
        hit = self._hit(event)
        if hit is not None:
            self.selected.emit(hit)

    def paintEvent(self, event: QtGui.QPaintEvent) -> None:
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.setPen(QtGui.QPen(QtGui.QColor("#303233"), 1.5))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(self._center(), RADIUS * self.SCALE, RADIUS * self.SCALE)
        paint_ring(painter, self._center(), self.items, None, self.SCALE, selected=self.index, show_close=False)
        draw_icon(painter, "haptic", self._center(), 44, "#55585a")
