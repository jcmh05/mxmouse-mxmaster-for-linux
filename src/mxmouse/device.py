from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ButtonDefinition:
    button_id: str
    label: str
    cid: int | None
    marker: tuple[float, float]
    side: str = "right"
    kind: str = "button"
    native_action: str | None = None


@dataclass(frozen=True)
class DeviceModel:
    model_id: str
    name: str
    image: str
    names: tuple[str, ...]
    buttons: tuple[ButtonDefinition, ...]

    def button(self, button_id: str) -> ButtonDefinition | None:
        return next((button for button in self.buttons if button.button_id == button_id), None)

    @property
    def has_haptics(self) -> bool:
        return self.button("haptic") is not None


def _buttons(markers: dict[str, tuple[float, float]]) -> tuple[ButtonDefinition, ...]:
    catalog = (
        ("gesture", "Botón de gestos", 0xC3, "left", "gesture", None),
        ("forward", "Botón adelante", 0x56, "left", "button", "forward"),
        ("haptic", "Panel háptico", 0x1A0, "left", "button", None),
        ("back", "Botón atrás", 0x53, "left", "button", "back"),
        ("middle", "Botón central", 0x52, "right", "button", "middle_click"),
        ("smartshift", "Modo de rueda", 0xC4, "right", "button", "toggle_smartshift"),
        ("thumb_wheel", "Rueda lateral", None, "right", "thumbwheel", None),
    )
    return tuple(
        ButtonDefinition(button_id, label, cid, markers[button_id], side, kind, native)
        for button_id, label, cid, side, kind, native in catalog
        if button_id in markers
    )


MX_MASTER_4 = DeviceModel(
    "mx_master_4",
    "MX Master 4",
    "assets/mx_master_4.png",
    ("MX Master 4",),
    _buttons(
        {
            "gesture": (0.405, 0.39),
            "forward": (0.445, 0.505),
            "haptic": (0.31, 0.49),
            "back": (0.48, 0.595),
            "middle": (0.735, 0.235),
            "smartshift": (0.81, 0.425),
            "thumb_wheel": (0.56, 0.515),
        }
    ),
)

MX_MASTER_3 = DeviceModel(
    "mx_master_3",
    "MX Master 3 / 3S",
    "assets/mx_master_3.png",
    ("MX Master 3S", "Wireless Mouse MX Master 3S", "MX Master 3", "Wireless Mouse MX Master 3"),
    _buttons(
        {
            "gesture": (0.086, 0.615),
            "forward": (0.394, 0.455),
            "back": (0.451, 0.569),
            "middle": (0.719, 0.211),
            "smartshift": (0.828, 0.393),
            "thumb_wheel": (0.524, 0.484),
        }
    ),
)

MODELS: tuple[DeviceModel, ...] = (MX_MASTER_4, MX_MASTER_3)
MODEL_BY_ID = {model.model_id: model for model in MODELS}

DEFAULT_DEVICE_NAMES = tuple(name for model in MODELS for name in model.names)


def model_for_name(name: str) -> DeviceModel | None:
    normalized = name.replace("_", " ").lower()
    if "mx master 4" in normalized:
        return MX_MASTER_4
    if "mx master 3" in normalized:
        return MX_MASTER_3
    return None
