from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .i18n import tr

COMMAND_PREFIX = "command:"
KEYS_PREFIX = "keys:"
OPEN_PREFIX = "open:"
APP_PREFIX = "app:"

CATEGORIES: tuple[tuple[str, str], ...] = (
    ("recommended", "Recomendado"),
    ("edit", "Edición"),
    ("window", "Ventanas y escritorio"),
    ("media", "Multimedia"),
    ("mouse", "Funciones del ratón"),
    ("system", "Sistema"),
)


@dataclass(frozen=True)
class ActionDefinition:
    action_id: str
    label: str
    logiops_type: str = "Keypress"
    keys: tuple[str, ...] = ()
    windows_keys: tuple[str, ...] | None = None
    linux_command: str = ""
    windows_command: str = ""
    dpis: tuple[int, ...] = ()
    host: str | int | None = None
    icon: str = "keyboard"
    category: str = "system"

    def keys_for(self, windows: bool) -> tuple[str, ...]:
        return self.windows_keys if windows and self.windows_keys is not None else self.keys

    def command_for(self, windows: bool) -> str:
        return self.windows_command if windows else self.linux_command


_A = ActionDefinition
_CTRL, _SHIFT, _ALT, _META = "KEY_LEFTCTRL", "KEY_LEFTSHIFT", "KEY_LEFTALT", "KEY_LEFTMETA"

ACTION_DEFINITIONS: tuple[ActionDefinition, ...] = (
    _A("actions_ring", "Mostrar rueda de acciones", "ActionsRing", icon="ring", category="recommended"),
    _A("default", "Función original", "Default", icon="reset", category="recommended"),
    _A("none", "Sin acción", "None", icon="ban", category="recommended"),
    _A("task_view", "Vista de tareas", keys=(_META,), windows_keys=(_META, "KEY_TAB"), icon="grid", category="recommended"),
    _A("show_desktop", "Mostrar escritorio", keys=(_META, "KEY_D"), icon="desktop", category="recommended"),
    _A("screenshot", "Captura de pantalla", keys=("KEY_SYSRQ",), windows_keys=(_META, _SHIFT, "KEY_S"), icon="camera", category="recommended"),
    _A("switch_app", "Cambiar de aplicación", keys=(_ALT, "KEY_TAB"), icon="switch", category="recommended"),
    _A("copy", "Copiar", keys=(_CTRL, "KEY_C"), icon="copy", category="edit"),
    _A("paste", "Pegar", keys=(_CTRL, "KEY_V"), icon="paste", category="edit"),
    _A("cut", "Cortar", keys=(_CTRL, "KEY_X"), icon="cut", category="edit"),
    _A("undo", "Deshacer", keys=(_CTRL, "KEY_Z"), icon="undo", category="edit"),
    _A("redo", "Rehacer", keys=(_CTRL, _SHIFT, "KEY_Z"), windows_keys=(_CTRL, "KEY_Y"), icon="redo", category="edit"),
    _A("select_all", "Seleccionar todo", keys=(_CTRL, "KEY_A"), icon="select", category="edit"),
    _A("save", "Guardar", keys=(_CTRL, "KEY_S"), icon="save", category="edit"),
    _A("find", "Buscar en la página", keys=(_CTRL, "KEY_F"), icon="search", category="edit"),
    _A("emoji", "Emojis", keys=(_CTRL, "KEY_DOT"), windows_keys=(_META, "KEY_DOT"), icon="smile", category="edit"),
    _A("back", "Atrás", keys=("KEY_BACK",), icon="arrow-left", category="window"),
    _A("forward", "Adelante", keys=("KEY_FORWARD",), icon="arrow-right", category="window"),
    _A("new_tab", "Nueva pestaña", keys=(_CTRL, "KEY_T"), icon="plus", category="window"),
    _A("close_tab", "Cerrar pestaña", keys=(_CTRL, "KEY_W"), icon="close", category="window"),
    _A("next_tab", "Pestaña siguiente", keys=(_CTRL, "KEY_TAB"), icon="chevrons-right", category="window"),
    _A("previous_tab", "Pestaña anterior", keys=(_CTRL, _SHIFT, "KEY_TAB"), icon="chevrons-left", category="window"),
    _A("close_window", "Cerrar ventana", keys=(_ALT, "KEY_F4"), icon="window-close", category="window"),
    _A("maximize", "Maximizar ventana", keys=(_META, "KEY_UP"), icon="maximize", category="window"),
    _A("workspace_left", "Escritorio izquierdo", keys=(_CTRL, _ALT, "KEY_LEFT"), windows_keys=(_CTRL, _META, "KEY_LEFT"), icon="desk-left", category="window"),
    _A("workspace_right", "Escritorio derecho", keys=(_CTRL, _ALT, "KEY_RIGHT"), windows_keys=(_CTRL, _META, "KEY_RIGHT"), icon="desk-right", category="window"),
    _A("play_pause", "Reproducir / Pausa", keys=("KEY_PLAYPAUSE",), icon="play", category="media"),
    _A("previous_track", "Pista anterior", keys=("KEY_PREVIOUSSONG",), icon="skip-back", category="media"),
    _A("next_track", "Pista siguiente", keys=("KEY_NEXTSONG",), icon="skip-next", category="media"),
    _A("volume_up", "Subir volumen", keys=("KEY_VOLUMEUP",), icon="volume-up", category="media"),
    _A("volume_down", "Bajar volumen", keys=("KEY_VOLUMEDOWN",), icon="volume-down", category="media"),
    _A("mute", "Silenciar", keys=("KEY_MUTE",), icon="mute", category="media"),
    _A("left_click", "Clic izquierdo", keys=("BTN_LEFT",), icon="mouse-left", category="mouse"),
    _A("right_click", "Clic derecho", keys=("BTN_RIGHT",), icon="mouse-right", category="mouse"),
    _A("middle_click", "Clic central", keys=("BTN_MIDDLE",), icon="mouse-middle", category="mouse"),
    _A("toggle_smartshift", "Cambiar modo de rueda", "ToggleSmartShift", icon="wheel", category="mouse"),
    _A("cycle_dpi", "Cambiar DPI", "CycleDPI", dpis=(800, 1200, 1600, 2400, 3200), icon="target", category="mouse"),
    _A("toggle_hires_scroll", "Alternar scroll fino", "ToggleHiresScroll", icon="lines", category="mouse"),
    _A("zoom_in", "Acercar zoom", keys=(_CTRL, "KEY_EQUAL"), windows_keys=(_CTRL, "KEY_KPPLUS"), icon="zoom-in", category="mouse"),
    _A("zoom_out", "Alejar zoom", keys=(_CTRL, "KEY_MINUS"), windows_keys=(_CTRL, "KEY_KPMINUS"), icon="zoom-out", category="mouse"),
    _A("host_next", "Siguiente equipo", "ChangeHost", host="next", icon="host-next", category="mouse"),
    _A("host_previous", "Equipo anterior", "ChangeHost", host="previous", icon="host-prev", category="mouse"),
    _A("open_settings", "Abrir MXMouse", "OpenSettings", icon="settings", category="system"),
    _A("lock_screen", "Bloquear pantalla", keys=(_META, "KEY_L"), linux_command="loginctl lock-session", windows_command="rundll32.exe user32.dll,LockWorkStation", icon="lock", category="system"),
    _A("file_explorer", "Explorador de archivos", keys=("KEY_FILE",), windows_keys=(_META, "KEY_E"), linux_command='xdg-open "$HOME"', icon="folder", category="system"),
    _A("terminal", "Abrir terminal", keys=(_CTRL, _ALT, "KEY_T"), windows_command="start wt", icon="terminal", category="system"),
    _A("system_search", "Buscar en el sistema", keys=(_META,), windows_keys=(_META, "KEY_S"), icon="search", category="system"),
    _A("calculator", "Calculadora", keys=("KEY_CALC",), windows_command="start calc", icon="calculator", category="system"),
)

ACTION_BY_ID = {definition.action_id: definition for definition in ACTION_DEFINITIONS}


def is_custom_command(action_id: str) -> bool:
    return isinstance(action_id, str) and action_id.startswith(COMMAND_PREFIX)


def is_custom(action_id: str) -> bool:
    return isinstance(action_id, str) and action_id.startswith((COMMAND_PREFIX, KEYS_PREFIX, OPEN_PREFIX, APP_PREFIX))


def custom_payload(action_id: str) -> str:
    return action_id.split(":", 1)[1].strip() if is_custom(action_id) else ""


def custom_keys(action_id: str) -> tuple[str, ...]:
    if not action_id.startswith(KEYS_PREFIX):
        return ()
    return tuple(key for key in custom_payload(action_id).split("+") if key)


def app_action(name: str, target: str) -> str:
    return f"{APP_PREFIX}{name.replace('|', ' ')}|{target}"


def app_parts(action_id: str) -> tuple[str, str]:
    if not action_id.startswith(APP_PREFIX):
        return "", ""
    name, _, target = custom_payload(action_id).partition("|")
    return name, target


def web_action(text: str) -> str:
    return OPEN_PREFIX + (text if "://" in text else f"https://{text}")


def web_address(action_id: str) -> str:
    target = custom_payload(action_id) if action_id.startswith(OPEN_PREFIX) else ""
    return target if target.lower().startswith(("http://", "https://")) else ""


def get_action(action_id: str) -> ActionDefinition:
    return ACTION_BY_ID.get(action_id, ACTION_BY_ID["none"])


_KEY_LABELS = {
    "LEFTCTRL": "Ctrl",
    "LEFTSHIFT": "Mayús",
    "LEFTALT": "Alt",
    "LEFTMETA": "Win",
    "ESC": "Esc",
    "ENTER": "Intro",
    "SPACE": "Espacio",
    "LEFT": "←",
    "RIGHT": "→",
    "UP": "↑",
    "DOWN": "↓",
    "PAGEUP": "RePág",
    "PAGEDOWN": "AvPág",
    "DELETE": "Supr",
}


def keys_label(keys: Iterable[str]) -> str:
    names = (key.removeprefix("KEY_") for key in keys)
    return " + ".join(tr(_KEY_LABELS.get(name, name.title())) for name in names)


def action_label(action_id: str) -> str:
    payload = custom_payload(action_id)
    if action_id.startswith(KEYS_PREFIX):
        return keys_label(custom_keys(action_id)) or tr("Atajo")
    if action_id.startswith(APP_PREFIX):
        return app_parts(action_id)[0][:40]
    if web_address(action_id):
        address = payload.split("://", 1)[1].split("?")[0].split("#")[0]
        return address.removeprefix("www.").rstrip("/")[:40]
    if action_id.startswith(OPEN_PREFIX):
        name = payload.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1] or payload
        return tr("Abrir {0}", name)[:40]
    if action_id.startswith(COMMAND_PREFIX):
        return tr("Comando: {0}", payload)[:40]
    return tr(get_action(action_id).label)


def action_icon(action_id: str) -> str:
    if action_id.startswith(KEYS_PREFIX):
        return "keyboard"
    if web_address(action_id):
        return "globe"
    if action_id.startswith((OPEN_PREFIX, APP_PREFIX)):
        return "external"
    if action_id.startswith(COMMAND_PREFIX):
        return "terminal"
    return get_action(action_id).icon


def key_list(keys: Iterable[str]) -> str:
    return ", ".join(f'"{key}"' for key in keys)
