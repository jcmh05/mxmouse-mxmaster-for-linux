from __future__ import annotations

from .locales import ORDER, TRANSLATIONS

LANGUAGES: tuple[tuple[str, str], ...] = (
    ("es", "Español"),
    ("en", "English"),
    ("fr", "Français"),
    ("de", "Deutsch"),
    ("it", "Italiano"),
    ("pt", "Português"),
)
CODES = tuple(code for code, _name in LANGUAGES)

_current = "es"


def pick_language(preferred: list[str]) -> str:
    for name in preferred:
        code = name.replace("_", "-").split("-")[0].lower()
        if code in CODES:
            return code
    return "en"


def set_language(code: str = "") -> str:
    global _current
    if code not in CODES:
        from .qt import QtCore

        code = pick_language(list(QtCore.QLocale.system().uiLanguages()))
    _current = code
    return code


def tr(text: str, *values: object) -> str:
    if _current != "es" and text in TRANSLATIONS:
        text = TRANSLATIONS[text][ORDER.index(_current)]
    return text.format(*values) if values else text
