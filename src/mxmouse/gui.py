from __future__ import annotations

import platform
import tempfile
from dataclasses import replace
from pathlib import Path
from typing import Any

from .actions import action_label
from .battery import BatteryReader
from .config import RING_MAX, RING_MIN, AppConfig, ConfigStore
from .custom_commands import CommandShortcutManager
from .device import MODEL_BY_ID, MX_MASTER_4, DeviceModel
from .desktop_events import windows_signals_enabled
from .engine import INPUT_DENIED, WAVEFORMS, Engine, EngineState
from .favicons import site_icons
from .i18n import LANGUAGES, set_language, tr
from .icons import icon, icon_pixmap
from .qt import QtCore, QtGui, QtWidgets, Signal
from .resources import resource_path
from .ring import RingOverlay, action_pixmap
from .system import Autostart, LogiopsService
from .theme import ACCENT, GOOD, MUTED, STYLE, TEXT, WARNING
from .widgets import ActionPicker, Card, MouseMap, RingEditor, Slider, Switch, button, label, scrollable, state_icon

Qt = QtCore.Qt

THUMBWHEEL_MODES = (
    ("horizontal_scroll", "Desplazamiento horizontal", "lines"),
    ("volume", "Volumen", "volume-up"),
    ("zoom", "Zoom", "zoom-in"),
    ("browser_tabs", "Pestañas del navegador", "chevrons-right"),
)
GESTURE_SLOTS = (
    ("click", "Pulsar", "gesture"),
    ("up", "Arriba", "arrow-up"),
    ("down", "Abajo", "arrow-down"),
    ("left", "Izquierda", "arrow-left"),
    ("right", "Derecha", "arrow-right"),
)
HAPTIC_EVENTS = (
    ("ring_open", "Al abrir la rueda"),
    ("ring_hover", "Al pasar por una acción"),
    ("ring_select", "Al elegir una acción"),
    ("gesture", "Al completar un gesto"),
)
DESKTOP_HAPTIC_EVENTS = (
    ("drag_drop", "Al soltar un archivo u otro elemento"),
    ("drag_start", "Al empezar a arrastrarlo"),
    ("window_edge", "Al llevar una ventana al borde de la pantalla"),
    ("window_snap", "Al acoplar o maximizar una ventana"),
    ("window_drop", "Al soltar una ventana sin acoplarla"),
    ("close_hover", "Al pasar por el botón Cerrar"),
)


class EngineBridge(QtCore.QObject):
    state = Signal(object)
    adopt = Signal(object)
    ring = Signal(bool)
    settings = Signal()

    def __init__(self, engine: Engine):
        super().__init__()
        engine.on_state = self.state.emit
        engine.on_adopt = self.adopt.emit
        engine.on_ring = self.ring.emit
        engine.on_open_settings = self.settings.emit


class MainWindow(QtWidgets.QMainWindow):
    def __init__(self, store: ConfigStore, engine: Engine, config: AppConfig):
        super().__init__()
        self.store, self.engine, self.config = store, engine, config
        self.autostart = Autostart()
        site_icons.folder = store.path.parent / "icons"
        site_icons.ready.connect(self._on_site_icon)
        self.logiops = LogiopsService()
        self.model: DeviceModel = MX_MASTER_4
        self.current_button = ""
        self.gesture_slot = "click"
        self.ring_index = 0

        set_language(config.language)
        self.setWindowTitle("MXMouse")
        icon_file = "app_icon.ico" if platform.system() == "Windows" else "app_icon.png"
        self.setWindowIcon(QtGui.QIcon(str(resource_path(f"assets/{icon_file}"))))
        self.setMinimumSize(1100, 700)
        self.resize(1380, 820)
        self.setStyleSheet(STYLE.replace("@ARROW@", _arrow_image()))
        self._build()
        self._build_tray()
        self._load()

        self.overlay = RingOverlay()
        self.overlay.hovered.connect(lambda: engine.play_event("ring_hover"))
        self.overlay.chosen.connect(self._run_ring_action)

        self.bridge = EngineBridge(engine)
        self.bridge.state.connect(self.show_state)
        self.bridge.adopt.connect(self._adopt)
        self.bridge.ring.connect(self._on_ring_button)
        self.bridge.settings.connect(self.present)
        self.show_state(engine.state)

    def _build(self) -> None:
        root = QtWidgets.QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        outer = QtWidgets.QHBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        side = QtWidgets.QVBoxLayout()
        side.setContentsMargins(24, 22, 8, 22)
        side.setSpacing(8)
        self.title = label("", "Title")
        side.addWidget(self.title)
        side.addStretch(2)
        self.nav = QtWidgets.QButtonGroup(self)
        self.pages = QtWidgets.QStackedWidget()
        self.nav_buttons: dict[str, QtWidgets.QPushButton] = {}
        for index, (page_id, text, icon_name, builder) in enumerate(
            (
                ("buttons", "BOTONES", "buttons", self._buttons_page),
                ("pointer", "SEÑALAR Y DESPLAZAR", "mouse", self._pointer_page),
                ("ring", "RUEDA DE ACCIONES", "ring", self._ring_page),
                ("haptics", "RESPUESTA HÁPTICA", "haptic", self._haptics_page),
                ("hosts", "EASY-SWITCH", "hosts", self._hosts_page),
                ("settings", "CONFIGURACIÓN", "settings", self._settings_page),
            )
        ):
            entry = button(f"  {tr(text)}", "Nav", lambda i=index: self.pages.setCurrentIndex(i))
            entry.setCheckable(True)
            entry.setIcon(state_icon(icon_name, 22))
            entry.setIconSize(QtCore.QSize(22, 22))
            entry.setChecked(index == 0)
            self.nav.addButton(entry)
            self.nav_buttons[page_id] = entry
            side.addWidget(entry)
            self.pages.addWidget(builder())
        side.addStretch(3)
        side.addWidget(self._status_chip(), 0, Qt.AlignmentFlag.AlignLeft)
        host = QtWidgets.QWidget()
        host.setFixedWidth(264)
        host.setLayout(side)
        outer.addWidget(host)

        main = QtWidgets.QVBoxLayout()
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(0)
        main.addWidget(self._banner())
        main.addWidget(self.pages, 1)
        outer.addLayout(main, 1)

    def _status_chip(self) -> QtWidgets.QFrame:
        chip = QtWidgets.QFrame()
        chip.setObjectName("Chip")
        layout = QtWidgets.QHBoxLayout(chip)
        layout.setContentsMargins(12, 8, 12, 8)
        self.status_dot = QtWidgets.QLabel()
        self.status_dot.setFixedSize(8, 8)
        self.status_text = label("")
        layout.addWidget(self.status_dot)
        layout.addWidget(self.status_text)
        return chip

    def _banner(self) -> QtWidgets.QWidget:
        self.banner = QtWidgets.QWidget()
        outer = QtWidgets.QVBoxLayout(self.banner)
        outer.setContentsMargins(24, 18, 24, 0)
        frame = QtWidgets.QFrame()
        frame.setObjectName("Banner")
        layout = QtWidgets.QHBoxLayout(frame)
        layout.setContentsMargins(16, 11, 16, 11)
        self.banner_text = label("", wrap=True)
        layout.addWidget(self.banner_text, 1)
        outer.addWidget(frame)
        self.banner.hide()
        return self.banner

    def _side_panel(self, width: int = 372) -> tuple[QtWidgets.QFrame, QtWidgets.QVBoxLayout]:
        panel = QtWidgets.QFrame()
        panel.setObjectName("Panel")
        panel.setFixedWidth(width)
        layout = QtWidgets.QVBoxLayout(panel)
        layout.setContentsMargins(20, 22, 12, 0)
        layout.setSpacing(12)
        return panel, layout

    def _buttons_page(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        layout = QtWidgets.QHBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.map = MouseMap()
        self.map.selected.connect(self.select_button)
        layout.addWidget(self.map, 1)

        self.panel, panel = self._side_panel()
        header = QtWidgets.QHBoxLayout()
        self.panel_title = label("", "PanelTitle")
        header.addWidget(self.panel_title, 1)
        close = button("", "Nav", lambda: self.select_button(""))
        close.setIcon(icon("close", TEXT, 18))
        close.setAccessibleName(tr("Cerrar panel"))
        header.addWidget(close)
        panel.addLayout(header)

        self.gesture_box = QtWidgets.QWidget()
        gestures = QtWidgets.QVBoxLayout(self.gesture_box)
        gestures.setContentsMargins(0, 0, 8, 0)
        gestures.setSpacing(10)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(label("Gestos al mover el ratón"), 1)
        self.gestures_enabled = Switch()
        self.gestures_enabled.setAccessibleName(tr("Gestos al mover el ratón"))
        self.gestures_enabled.clicked.connect(self._on_gestures_enabled)
        row.addWidget(self.gestures_enabled)
        gestures.addLayout(row)
        self.gesture_threshold = Slider("Distancia del gesto", 20, 140)
        self.gesture_threshold.changed.connect(lambda v: self._set(self.config.gestures, "threshold", v))
        gestures.addWidget(self.gesture_threshold)
        self.slot_row = QtWidgets.QWidget()
        slots = QtWidgets.QHBoxLayout(self.slot_row)
        slots.setContentsMargins(0, 0, 0, 0)
        slots.setSpacing(6)
        self.slot_buttons: dict[str, QtWidgets.QPushButton] = {}
        slot_group = QtWidgets.QButtonGroup(self)
        for slot, text, icon_name in GESTURE_SLOTS:
            entry = button("", "Slot", lambda s=slot: self._select_gesture(s))
            entry.setCheckable(True)
            entry.setToolTip(tr(text))
            entry.setAccessibleName(tr(text))
            entry.setIcon(state_icon(icon_name, 20))
            entry.setIconSize(QtCore.QSize(20, 20))
            slot_group.addButton(entry)
            self.slot_buttons[slot] = entry
            slots.addWidget(entry)
        gestures.addWidget(self.slot_row)
        self.slot_text = label("", "Muted")
        gestures.addWidget(self.slot_text)
        panel.addWidget(self.gesture_box)

        self.wheel_box = QtWidgets.QWidget()
        wheel = QtWidgets.QVBoxLayout(self.wheel_box)
        wheel.setContentsMargins(0, 0, 8, 0)
        wheel.setSpacing(8)
        self.wheel_rows: dict[str, QtWidgets.QPushButton] = {}
        wheel_group = QtWidgets.QButtonGroup(self)
        for mode, text, icon_name in THUMBWHEEL_MODES:
            entry = button(f"  {tr(text)}", "ActionRow", lambda m=mode: self._on_wheel_mode(m))
            entry.setCheckable(True)
            entry.setIcon(state_icon(icon_name))
            entry.setIconSize(QtCore.QSize(20, 20))
            wheel_group.addButton(entry)
            self.wheel_rows[mode] = entry
            wheel.addWidget(entry)
        invert = QtWidgets.QHBoxLayout()
        invert.addWidget(label("Invertir dirección"), 1)
        self.wheel_invert = Switch()
        self.wheel_invert.setAccessibleName(tr("Invertir dirección de la rueda lateral"))
        self.wheel_invert.clicked.connect(lambda on: self._set(self.config.thumbwheel, "invert", on))
        invert.addWidget(self.wheel_invert)
        wheel.addSpacing(8)
        wheel.addLayout(invert)
        self.wheel_step = Slider("Giro necesario por paso", 1, 30)
        self.wheel_step.changed.connect(lambda v: self._set(self.config.thumbwheel, "interval", v))
        wheel.addWidget(self.wheel_step)
        wheel.addStretch()
        panel.addWidget(self.wheel_box, 1)

        self.picker = ActionPicker()
        self.picker.chosen.connect(self._on_action)
        panel.addWidget(self.picker, 1)
        self.panel.hide()
        layout.addWidget(self.panel)
        return page

    def _column_page(self, title: str, cards: list[QtWidgets.QWidget]) -> QtWidgets.QWidget:
        content = QtWidgets.QWidget()
        outer = QtWidgets.QHBoxLayout(content)
        outer.setContentsMargins(32, 28, 32, 28)
        column = QtWidgets.QWidget()
        column.setMaximumWidth(680)
        layout = QtWidgets.QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        layout.addWidget(label(title, "PageTitle"))
        for card in cards:
            layout.addWidget(card)
        layout.addStretch()
        outer.addStretch(1)
        outer.addWidget(column, 12)
        outer.addStretch(1)
        return scrollable(content)

    def _pointer_page(self) -> QtWidgets.QWidget:
        scroll = self.config.scroll
        self.dpi = Slider("Sensibilidad", 200, 8000, 50, lambda v: f"{v} DPI")
        self.dpi.changed.connect(lambda v: self._set(self.config.scroll, "dpi", v))
        pointer = Card("Velocidad del puntero", "Cuántos puntos avanza el puntero por cada pulgada de movimiento.")
        pointer.body.addWidget(self.dpi)

        self.smartshift = Switch()
        self.smartshift.clicked.connect(self._on_smartshift)
        shift = Card(
            "SmartShift", "La rueda pasa sola de girar por pasos a girar libre cuando la impulsas con fuerza.", self.smartshift
        )
        self.shift_threshold = Slider("Impulso necesario", 1, 50)
        self.shift_threshold.changed.connect(lambda v: self._set(self.config.scroll, "smartshift_threshold", v))
        self.torque = Slider("Resistencia de cada paso", 1, 100, 1, lambda v: f"{v} %")
        self.torque.changed.connect(lambda v: self._set(self.config.scroll, "smartshift_torque", v))
        shift.body.addWidget(self.shift_threshold)
        shift.body.addWidget(self.torque)

        self.scroll_invert = Switch()
        self.scroll_invert.setChecked(scroll.invert)
        self.scroll_invert.clicked.connect(lambda on: self._set(self.config.scroll, "invert", on))
        invert = Card("Desplazamiento natural", "Invierte la dirección de la rueda principal.", self.scroll_invert)
        return self._column_page("Señalar y desplazar", [pointer, shift, invert])

    def _ring_page(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        layout = QtWidgets.QHBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        center = QtWidgets.QVBoxLayout()
        center.setContentsMargins(28, 28, 28, 28)
        center.addWidget(label("Rueda de acciones", "PageTitle"))
        center.addWidget(
            label("Toca el botón de la rueda y elige, o mantenlo pulsado, mueve el ratón y suelta sobre la acción.", "Muted", True)
        )
        self.ring_hint = QtWidgets.QWidget()
        hint = QtWidgets.QHBoxLayout(self.ring_hint)
        hint.setContentsMargins(0, 12, 0, 0)
        hint.setSpacing(12)
        hint.addWidget(label("Ningún botón abre la rueda todavía.", "Muted", True), 1)
        hint.addWidget(button("Usar botón de gestos", "Secondary", self._open_ring_with_gesture))
        center.addWidget(self.ring_hint)
        center.addStretch()
        self.ring_editor = RingEditor()
        self.ring_editor.selected.connect(self._select_ring)
        center.addWidget(self.ring_editor, 0, Qt.AlignmentFlag.AlignHCenter)
        center.addStretch()
        tools = QtWidgets.QHBoxLayout()
        tools.setSpacing(10)
        tools.addStretch()
        self.ring_left = button("Mover atrás", "Secondary", lambda: self._move_ring(-1))
        self.ring_right = button("Mover adelante", "Secondary", lambda: self._move_ring(1))
        self.ring_remove = button("Quitar", "Secondary", self._remove_ring)
        self.ring_add = button("Añadir acción", "Primary", self._add_ring)
        for widget in (self.ring_left, self.ring_right, self.ring_remove, self.ring_add):
            tools.addWidget(widget)
        tools.addStretch()
        center.addLayout(tools)
        layout.addLayout(center, 1)

        frame, panel = self._side_panel()
        self.ring_title = label("", "PanelTitle")
        panel.addWidget(self.ring_title)
        self.ring_picker = ActionPicker(exclude=("actions_ring", "default", "none"))
        self.ring_picker.chosen.connect(self._on_ring_action)
        panel.addWidget(self.ring_picker, 1)
        layout.addWidget(frame)
        return page

    def _haptics_page(self) -> QtWidgets.QWidget:
        self.haptic_level = Slider("Intensidad", 0, 100, 5, lambda v: f"{v} %" if v else tr("Desactivada"))
        self.haptic_level.changed.connect(self._on_haptic_level)
        level = Card("Vibración", "Fuerza con la que vibra el panel del pulgar.")
        level.body.addWidget(self.haptic_level)

        self.force = Slider("Presión necesaria", 0, 100, 1, lambda v: f"{v} %")
        self.force.changed.connect(lambda v: self._set(self.config.haptics, "force", v))
        force = Card("Sensibilidad del panel", "Cuánto hay que apretar para que el panel cuente como pulsado.")
        force.body.addWidget(self.force)

        events = Card("Patrones", "Elige cómo se siente cada momento.")
        self.wave_boxes: dict[str, QtWidgets.QComboBox] = {}
        events.body.addLayout(self._pattern_grid(HAPTIC_EVENTS))
        cards = [level, force, events]
        if platform.system() == "Windows":
            cards.append(self._desktop_haptics_card())
        return self._column_page("Respuesta háptica", cards)

    def _desktop_haptics_card(self) -> QtWidgets.QWidget:
        self.desktop_switch = Switch()
        self.desktop_switch.clicked.connect(self._on_desktop_haptics)
        card = Card(
            "Ventanas y archivos",
            "Elige qué vibra al mover ventanas o soltar archivos, en lugar de las señales de Windows.",
            self.desktop_switch,
        )
        self.signals_row = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(self.signals_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(12)
        self.signals_text = label("", wrap=True)
        row.addWidget(self.signals_text, 1)
        row.addWidget(button("Abrir ajustes de Windows", "Secondary", _open_mouse_settings))
        card.body.addWidget(self.signals_row)
        self.desktop_grid = QtWidgets.QWidget()
        grid = self._pattern_grid(DESKTOP_HAPTIC_EVENTS)
        grid.setContentsMargins(0, 0, 0, 0)
        self.desktop_grid.setLayout(grid)
        card.body.addWidget(self.desktop_grid)
        return card

    def _pattern_grid(self, events: tuple[tuple[str, str], ...]) -> QtWidgets.QGridLayout:
        grid = QtWidgets.QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(10)
        grid.setColumnStretch(0, 1)
        for row, (event, text) in enumerate(events):
            box = QtWidgets.QComboBox()
            box.setMinimumWidth(210)
            box.setAccessibleName(tr(text))
            box.addItem(tr("Sin vibración"), -1)
            for waveform, name in WAVEFORMS:
                box.addItem(tr(name), waveform)
            box.activated.connect(lambda _index, e=event: self._on_waveform(e))
            self.wave_boxes[event] = box
            grid.addWidget(label(text, wrap=True), row, 0)
            grid.addWidget(box, row, 1)
            grid.addWidget(button("Probar", "Secondary", lambda e=event: self.engine.play_event(e)), row, 2)
        return grid

    def _hosts_page(self) -> QtWidgets.QWidget:
        self.hosts_card = Card("Equipos emparejados", "Cambia el ratón a otro ordenador sin tocar el botón inferior.")
        self.hosts_layout = QtWidgets.QVBoxLayout()
        self.hosts_layout.setSpacing(8)
        self.hosts_card.body.addLayout(self.hosts_layout)
        return self._column_page("Easy-Switch", [self.hosts_card])

    def _settings_page(self) -> QtWidgets.QWidget:
        self.autostart_switch = Switch()
        self.autostart_switch.setChecked(self.autostart.enabled())
        self.autostart_switch.clicked.connect(self._on_autostart)
        start = Card(
            "Iniciar con el sistema", "MXMouse tiene que estar abierto para que funcionen los botones.", self.autostart_switch
        )

        self.language_box = QtWidgets.QComboBox()
        self.language_box.setMinimumWidth(210)
        self.language_box.addItem(tr("Automático"), "")
        for code, name in LANGUAGES:
            self.language_box.addItem(name, code)
        self.language_box.activated.connect(lambda _index: self._on_language(self.language_box.currentData()))
        language = Card("Idioma", "En automático, MXMouse usa el idioma del sistema.", self.language_box)

        image = Card("Imagen del ratón", "Sustituye la ilustración por una foto tuya, vista desde el mismo ángulo.")
        row = QtWidgets.QHBoxLayout()
        row.addWidget(button("Elegir imagen", "Secondary", self._choose_image))
        row.addWidget(button("Usar ilustración", "Secondary", lambda: self._set_image("")))
        row.addStretch()
        image.body.addLayout(row)

        cards: list[QtWidgets.QWidget] = [start, language, image]
        if platform.system() == "Linux":
            self.backend_switch = Switch()
            self.backend_switch.setChecked(self.config.backend == "logiops")
            self.backend_switch.clicked.connect(self._on_backend)
            backend = Card(
                "Usar logiops",
                "Escribe /etc/logid.cfg en lugar de controlar el ratón directamente. Sin rueda de acciones ni vibración.",
                self.backend_switch,
            )
            self.logiops_text = label("", "Muted", True)
            self.logiops_apply = button("Aplicar a logid", "Secondary", self._apply_logiops)
            backend.body.addWidget(self.logiops_apply, 0, Qt.AlignmentFlag.AlignLeft)
            backend.body.addWidget(self.logiops_text)
            self.logiops_apply.setEnabled(self.config.backend == "logiops")
            cards.append(backend)

        reset = Card("Restablecer", "Vuelve a la configuración inicial de botones, rueda y vibración.")
        reset.body.addWidget(button("Restablecer todo", "Secondary", self._reset), 0, Qt.AlignmentFlag.AlignLeft)
        cards.append(reset)
        return self._column_page("Configuración", cards)

    def _build_tray(self) -> None:
        self.tray = QtWidgets.QSystemTrayIcon(self.windowIcon(), self)
        self.tray.setToolTip("MXMouse")
        self.tray_menu = QtWidgets.QMenu(self)
        self._fill_tray_menu()
        self.tray.setContextMenu(self.tray_menu)
        self.tray.activated.connect(
            lambda reason: self.present() if reason == QtWidgets.QSystemTrayIcon.ActivationReason.Trigger else None
        )
        self.tray.show()

    def _fill_tray_menu(self) -> None:
        self.tray_menu.clear()
        self.tray_menu.addAction(tr("Abrir MXMouse")).triggered.connect(lambda _checked=False: self.present())
        self.tray_menu.addAction(tr("Salir")).triggered.connect(lambda _checked=False: QtWidgets.QApplication.quit())

    def _load(self) -> None:
        config = self.config
        self.title.setText(self.model.name)
        custom = config.images.get(self.model.model_id, "")
        image = custom if custom and Path(custom).exists() else str(resource_path(self.model.image))
        self.map.set_model(self.model, image)
        self.nav_buttons["haptics"].setVisible(self.model.has_haptics)
        self.dpi.set_value(config.scroll.dpi)
        self.smartshift.setChecked(config.scroll.smartshift)
        self.shift_threshold.set_value(config.scroll.smartshift_threshold)
        self.torque.set_value(config.scroll.smartshift_torque)
        self.torque.setVisible(self.model.has_haptics)
        self._enable_smartshift()
        self.scroll_invert.setChecked(config.scroll.invert)
        self.haptic_level.set_value(config.haptics.level)
        self.force.set_value(config.haptics.force)
        for event, box in self.wave_boxes.items():
            box.setCurrentIndex(max(0, box.findData(config.haptics.events.get(event, -1))))
        self.language_box.setCurrentIndex(max(0, self.language_box.findData(config.language)))
        self._load_desktop_haptics()
        self._load_panel()
        self._load_ring()
        self._update_captions()

    def _load_desktop_haptics(self) -> None:
        if platform.system() != "Windows":
            return
        custom, signals = self.config.haptics.desktop, windows_signals_enabled()
        self.desktop_switch.setChecked(custom)
        self.desktop_grid.setVisible(custom)
        self.signals_row.setVisible(signals or not custom)
        self.signals_text.setText(
            tr("Windows también vibra en estos momentos. Desactiva «Señales hápticas» en sus ajustes para no sentirlo dos veces.")
            if signals and custom
            else tr("Ahora vibra Windows. Solo permite cambiar la intensidad de todo a la vez.")
            if signals
            else tr("Las señales hápticas de Windows están desactivadas.")
        )

    def _update_captions(self) -> None:
        captions = {}
        for item in self.model.buttons:
            if item.kind == "thumbwheel":
                mode = self.config.thumbwheel.mode
                detail = next((tr(text) for key, text, _icon in THUMBWHEEL_MODES if key == mode), tr("Función original"))
            elif item.kind == "gesture":
                gestures = self.config.gestures
                detail = tr("Gestos en 4 direcciones") if gestures.enabled else action_label(gestures.click_action)
            else:
                detail = action_label(self.config.button_actions.get(item.button_id, "default"))
            captions[item.button_id] = (tr(item.label), detail)
        self.map.set_captions(captions)
        self.ring_hint.setVisible(not self._ring_is_assigned())

    def _ring_is_assigned(self) -> bool:
        gestures = self.config.gestures
        actions = [self.config.button_actions.get(item.button_id) for item in self.model.buttons if item.kind == "button"]
        actions.append(gestures.click_action)
        if gestures.enabled:
            actions += gestures.actions.values()
        return "actions_ring" in actions

    def _open_ring_with_gesture(self) -> None:
        self._set(self.config.gestures, "click_action", "actions_ring")
        self._load_panel()

    def _load_panel(self) -> None:
        item = self.model.button(self.current_button)
        self.panel.setVisible(item is not None)
        self.map.set_selected(self.current_button if item else "")
        if item is None:
            return
        self.panel_title.setText(tr(item.label))
        self.gesture_box.setVisible(item.kind == "gesture")
        self.wheel_box.setVisible(item.kind == "thumbwheel")
        self.picker.setVisible(item.kind != "thumbwheel")
        if item.kind == "thumbwheel":
            wheel = self.config.thumbwheel
            for mode, row in self.wheel_rows.items():
                row.setChecked(mode == wheel.mode)
            self.wheel_invert.setChecked(wheel.invert)
            self.wheel_step.set_value(wheel.interval)
            self.wheel_step.setVisible(wheel.mode not in ("horizontal_scroll", "disabled"))
        elif item.kind == "gesture":
            gestures = self.config.gestures
            if not gestures.enabled:
                self.gesture_slot = "click"
            self.gestures_enabled.setChecked(gestures.enabled)
            self.gesture_threshold.setVisible(gestures.enabled)
            self.gesture_threshold.set_value(gestures.threshold)
            self.slot_row.setVisible(gestures.enabled)
            for slot, entry in self.slot_buttons.items():
                entry.setChecked(slot == self.gesture_slot)
            name = next(text for slot, text, _icon in GESTURE_SLOTS if slot == self.gesture_slot)
            self.slot_text.setText(f"{tr(name)}: {action_label(self._gesture_action())}")
            self.picker.set_value(self._gesture_action())
        else:
            self.picker.set_value(self.config.button_actions.get(item.button_id, "default"))

    def _load_ring(self) -> None:
        items = self.config.ring.items
        for item in items:
            action_pixmap(item)
        self.ring_index = max(0, min(self.ring_index, len(items) - 1))
        self.ring_editor.set_items(items, self.ring_index)
        self.ring_title.setText(tr("Acción {0} de {1}", self.ring_index + 1, len(items)))
        self.ring_picker.set_value(items[self.ring_index])
        self.ring_add.setEnabled(len(items) < RING_MAX)
        self.ring_remove.setEnabled(len(items) > RING_MIN)

    def show_state(self, state: EngineState) -> None:
        if state.model_id and state.model_id != self.model.model_id:
            self.model = MODEL_BY_ID[state.model_id]
            self.current_button = ""
            self._load()
        connected = state.status == "connected"
        if connected:
            self.dpi.set_high(state.max_dpi)
            self.dpi.set_value(self.config.scroll.dpi)
        if connected:
            text = tr("Conectado")
            if state.battery is not None:
                text = f"{state.battery} %" + (f" · {tr('Cargando')}" if state.charging else "")
        else:
            if state.status == "stopped" and state.battery is None:
                state = replace(state, battery=BatteryReader().get_status().percentage)
            names = {"conflict": "En pausa", "denied": "Sin permiso", "stopped": "Usando logiops"}
            text = tr(names.get(state.status, "Buscando ratón…"))
            if state.battery is not None:
                text += f" · {state.battery} %"
        self.status_text.setText(text)
        color = GOOD if connected else WARNING if state.status in ("conflict", "denied") else MUTED
        self.status_dot.setStyleSheet(f"background: {color}; border-radius: 4px;")
        self.tray.setToolTip(f"MXMouse · {text}")
        message = ""
        if state.status == "conflict":
            message = tr(
                "{0} también está controlando el ratón. Ciérralo y MXMouse tomará el control automáticamente; "
                "los cambios que hagas aquí ya se guardan.",
                state.detail,
            )
        elif state.status == "denied":
            message = tr("MXMouse no tiene permiso para usar el ratón. Instala las reglas udev del paquete y vuelve a conectarlo.")
        elif connected and state.detail == INPUT_DENIED:
            message = tr("Sin permiso para simular teclas. Revisa las reglas udev de MXMouse.")
        self.banner_text.setText(message)
        self.banner.setVisible(bool(message))
        self._load_hosts(state)

    def _load_hosts(self, state: EngineState) -> None:
        while self.hosts_layout.count():
            widget = self.hosts_layout.takeAt(0).widget()
            if widget is not None:
                widget.deleteLater()
        if state.status != "connected" or not state.host_names:
            self.hosts_layout.addWidget(label("Conecta el ratón para ver sus equipos.", "Muted"))
            return
        for index, name in enumerate(state.host_names):
            current = index == state.host
            text = f"{index + 1}   {name or tr('Sin nombre')}" + (f"  ·  {tr('Este equipo')}" if current else "")
            entry = button(text, "ActionRow", lambda i=index: self.engine.switch_host(i))
            entry.setCheckable(True)
            entry.setChecked(current)
            entry.setEnabled(not current)
            self.hosts_layout.addWidget(entry)

    def _changed(self) -> None:
        self.store.save(self.config)
        self.engine.apply(self.config)
        self._update_captions()

    def _set(self, section: Any, name: str, value: Any) -> None:
        setattr(section, name, value)
        self._changed()

    def select_button(self, button_id: str) -> None:
        self.current_button = button_id
        self.gesture_slot = "click"
        self._load_panel()

    def _gesture_action(self) -> str:
        gestures = self.config.gestures
        return gestures.click_action if self.gesture_slot == "click" else gestures.actions.get(self.gesture_slot, "none")

    def _select_gesture(self, slot: str) -> None:
        self.gesture_slot = slot
        self._load_panel()

    def _on_gestures_enabled(self, enabled: bool) -> None:
        self._set(self.config.gestures, "enabled", enabled)
        self._load_panel()

    def _on_action(self, action_id: str) -> None:
        item = self.model.button(self.current_button)
        if item is None:
            return
        if item.kind != "gesture":
            self.config.button_actions[item.button_id] = action_id
        elif self.gesture_slot == "click":
            self.config.gestures.click_action = action_id
        else:
            self.config.gestures.actions[self.gesture_slot] = action_id
        if item.kind == "gesture":
            name = next(text for slot, text, _icon in GESTURE_SLOTS if slot == self.gesture_slot)
            self.slot_text.setText(f"{tr(name)}: {action_label(action_id)}")
        self._changed()

    def _on_wheel_mode(self, mode: str) -> None:
        self._set(self.config.thumbwheel, "mode", mode)
        self._load_panel()

    def _on_smartshift(self, enabled: bool) -> None:
        self._set(self.config.scroll, "smartshift", enabled)
        self._enable_smartshift()

    def _enable_smartshift(self) -> None:
        self.shift_threshold.setEnabled(self.config.scroll.smartshift)

    def _on_haptic_level(self, level: int) -> None:
        self._set(self.config.haptics, "level", level)
        self.engine.play(0)

    def _on_waveform(self, event: str) -> None:
        self.config.haptics.events[event] = int(self.wave_boxes[event].currentData())
        self._changed()
        self.engine.play_event(event)

    def _select_ring(self, index: int) -> None:
        self.ring_index = index
        self._load_ring()

    def _on_ring_action(self, action_id: str) -> None:
        self.config.ring.items[self.ring_index] = action_id
        self.ring_editor.set_items(self.config.ring.items, self.ring_index)
        self._changed()

    def _move_ring(self, step: int) -> None:
        items = self.config.ring.items
        target = (self.ring_index + step) % len(items)
        items[self.ring_index], items[target] = items[target], items[self.ring_index]
        self.ring_index = target
        self._load_ring()
        self._changed()

    def _add_ring(self) -> None:
        if len(self.config.ring.items) < RING_MAX:
            self.config.ring.items.append("open_settings")
            self.ring_index = len(self.config.ring.items) - 1
            self._load_ring()
            self._changed()

    def _remove_ring(self) -> None:
        if len(self.config.ring.items) > RING_MIN:
            del self.config.ring.items[self.ring_index]
            self._load_ring()
            self._changed()

    def _on_desktop_haptics(self, enabled: bool) -> None:
        self._set(self.config.haptics, "desktop", enabled)
        self._load_desktop_haptics()

    def _on_site_icon(self) -> None:
        self.ring_editor.update()
        self.overlay.update()
        self.picker.refresh_icons()
        self.ring_picker.refresh_icons()

    def _on_language(self, code: str) -> None:
        self.config.language = code
        self.store.save(self.config)
        QtCore.QTimer.singleShot(0, self._retranslate)

    def _retranslate(self) -> None:
        set_language(self.config.language)
        page = self.pages.currentIndex()
        self._build()
        self.pages.setCurrentIndex(page)
        list(self.nav_buttons.values())[page].setChecked(True)
        self._fill_tray_menu()
        self._load()
        self.show_state(self.engine.state)

    def _on_autostart(self, enabled: bool) -> None:
        try:
            self.autostart.set_enabled(enabled)
        except OSError as exc:
            QtWidgets.QMessageBox.warning(self, "MXMouse", tr("No se pudo cambiar el inicio automático: {0}", exc))
        self.autostart_switch.setChecked(self.autostart.enabled())

    def _choose_image(self) -> None:
        path, _filter = QtWidgets.QFileDialog.getOpenFileName(
            self, tr("Elegir imagen del ratón"), "", f"{tr('Imágenes')} (*.png *.webp *.jpg *.jpeg)"
        )
        if not path:
            return
        target = self.store.path.parent / f"{self.model.model_id}.png"
        if import_image(path, target):
            self._set_image(str(target))
        else:
            QtWidgets.QMessageBox.warning(self, "MXMouse", tr("No se pudo leer esa imagen."))

    def _set_image(self, path: str) -> None:
        self.config.images[self.model.model_id] = path
        self.store.save(self.config)
        self._load()

    def _on_backend(self, use_logiops: bool) -> None:
        self.config.backend = "logiops" if use_logiops else "native"
        self.logiops_apply.setEnabled(use_logiops)
        self.store.save(self.config)
        if use_logiops:
            self.engine.stop()
            self.show_state(EngineState("stopped"))
        else:
            self.logiops_text.setText(tr("Detén logid para que MXMouse use el ratón: {0}", "sudo systemctl disable --now logid"))
            self.engine.apply(self.config)
            self.engine.start()

    def _apply_logiops(self) -> None:
        shortcuts = CommandShortcutManager().sync(self.config)
        result = self.logiops.apply(self.config)
        details = (result.stderr or result.stdout).strip()[:260]
        self.logiops_text.setText("\n".join(part for part in (result.message, shortcuts, details) if part))

    def _reset(self) -> None:
        yes, no = QtWidgets.QMessageBox.StandardButton.Yes, QtWidgets.QMessageBox.StandardButton.No
        answer = QtWidgets.QMessageBox.question(
            self,
            tr("Restablecer"),
            tr("¿Volver a la configuración inicial? Perderás tus acciones personalizadas."),
            yes | no,
            no,
        )
        if answer != yes:
            return
        fresh = AppConfig()
        fresh.scroll.adopted = True
        fresh.images, fresh.backend = self.config.images, self.config.backend
        fresh.language = self.config.language
        self.config = fresh
        self._load()
        self._changed()

    def _adopt(self, values: dict[str, Any]) -> None:
        if self.config.scroll.adopted:
            return
        for name in ("dpi", "smartshift", "smartshift_threshold", "smartshift_torque", "invert"):
            if name in values:
                setattr(self.config.scroll, name, values[name])
        self.config.haptics.level = values.get("haptic_level", self.config.haptics.level)
        self.config.haptics.force = values.get("force", self.config.haptics.force)
        self.config.scroll.adopted = True
        self._load()
        self._changed()

    def _on_ring_button(self, pressed: bool) -> None:
        if not pressed:
            self.overlay.button_released()
        elif self.overlay.isVisible():
            self.overlay.close_ring()
        else:
            self.overlay.open(self.config.ring.items)

    def _run_ring_action(self, action_id: str) -> None:
        self.engine.play_event("ring_select")
        QtCore.QTimer.singleShot(90, lambda: self.engine.run_action(action_id))

    def present(self) -> None:
        self.showNormal() if self.isMinimized() else self.show()
        self.raise_()
        self.activateWindow()

    def changeEvent(self, event: QtCore.QEvent) -> None:
        super().changeEvent(event)
        if event.type() == QtCore.QEvent.Type.ActivationChange and self.isActiveWindow():
            self._load_desktop_haptics()

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:
        if self.tray.isVisible() and QtWidgets.QSystemTrayIcon.isSystemTrayAvailable():
            event.ignore()
            self.hide()
        else:
            super().closeEvent(event)
            QtWidgets.QApplication.quit()


def _open_mouse_settings() -> None:
    QtGui.QDesktopServices.openUrl(QtCore.QUrl("ms-settings:mousetouchpad"))


def import_image(source: str, target: Path) -> bool:
    image = QtGui.QImage(source)
    if image.isNull():
        return False
    if image.hasAlphaChannel():
        mask = image.createAlphaMask(Qt.ImageConversionFlag.ThresholdAlphaDither)
        bounds = QtGui.QRegion(QtGui.QBitmap.fromImage(mask)).boundingRect()
        if not bounds.isEmpty():
            image = image.copy(bounds)
    target.parent.mkdir(parents=True, exist_ok=True)
    return image.save(str(target), "PNG")


def _arrow_image() -> str:
    path = Path(tempfile.gettempdir()) / "mxmouse-arrow.png"
    icon_pixmap("chevron-down", ACCENT, 12).save(str(path))
    return path.as_posix()
