from __future__ import annotations

import queue

from mxmouse.hidpp import Feature

MX4_FEATURES = (
    Feature.NAME, Feature.UNIFIED_BATTERY, Feature.HAPTIC, Feature.FORCE_BUTTON, Feature.CONTROLS,
    Feature.SMARTSHIFT_ENHANCED, Feature.HIRES_WHEEL, Feature.THUMB_WHEEL, Feature.DPI, Feature.WIRELESS_STATUS,
)
MX3_FEATURES = (
    Feature.NAME, Feature.BATTERY_STATUS, Feature.CONTROLS, Feature.SMARTSHIFT, Feature.HIRES_WHEEL,
    Feature.THUMB_WHEEL, Feature.DPI, Feature.WIRELESS_STATUS,
)


class FakeMouse:
    def __init__(self, name: str = "MX_Master_4", features=MX4_FEATURES, max_dpi: int = 8000):
        self.name = name.encode()
        self.features = {feature: index for index, feature in enumerate(features, start=1)}
        self.output: queue.Queue[bytes] = queue.Queue()
        self.writes: list[tuple[int, int, bytes]] = []
        self.drop_next = 0
        self.gone = False
        self.dpi = 1000
        self.max_dpi = max_dpi
        self.controls: dict[int, int] = {}

    def read(self, timeout_ms: int) -> bytes:
        if self.gone:
            raise OSError("unplugged")
        try:
            return self.output.get(timeout=min(timeout_ms, 20) / 1000)
        except queue.Empty:
            return b""

    def write(self, data: bytes) -> None:
        if self.drop_next:
            self.drop_next -= 1
            return
        _, number, index, address = data[:4]
        function, params = address >> 4, data[4:]
        if index == 0:
            feature = int.from_bytes(params[:2], "big")
            self._send(number, index, address, bytes([self.features.get(feature, 0)]))
            return
        feature = next(key for key, value in self.features.items() if value == index)
        self.writes.append((feature, function, params))
        self._send(number, index, address, self._answer(feature, function, params))

    def close(self) -> None:
        pass

    def event(self, feature: int, event: int, payload: bytes) -> None:
        self._send(0xFF, self.features[feature], event << 4, payload)

    def buttons(self, *cids: int) -> None:
        self.event(Feature.CONTROLS, 0, b"".join(cid.to_bytes(2, "big") for cid in cids).ljust(8, b"\0"))

    def calls(self, feature: int, function: int) -> list[bytes]:
        return [params for key, fn, params in self.writes if (key, fn) == (feature, function)]

    def _send(self, number: int, index: int, address: int, payload: bytes) -> None:
        self.output.put((bytes([0x11, number, index, address]) + payload).ljust(20, b"\0"))

    def _answer(self, feature: int, function: int, params: bytes) -> bytes:
        if feature == Feature.NAME:
            return bytes([len(self.name)]) if function == 0 else self.name[params[0] : params[0] + 16]
        if feature == Feature.DPI and function == 1:
            return bytes.fromhex("0000c8e032") + self.max_dpi.to_bytes(2, "big")
        if feature == Feature.DPI:
            if function == 3:
                self.dpi = int.from_bytes(params[1:3], "big")
            return bytes([0]) + self.dpi.to_bytes(2, "big")
        if feature == Feature.CONTROLS and function == 3:
            self.controls[int.from_bytes(params[:2], "big")] = params[2]
        return {
            (Feature.UNIFIED_BATTERY, 1): bytes([45, 4, 0]),
            (Feature.BATTERY_STATUS, 0): bytes([80, 50, 0]),
            (Feature.HAPTIC, 1): bytes([1, 45]),
            (Feature.FORCE_BUTTON, 1): bytes.fromhex("000116ac1e271223"),
            (Feature.FORCE_BUTTON, 2): bytes.fromhex("16ac"),
            (Feature.SMARTSHIFT_ENHANCED, 1): bytes([2, 12, 75]),
            (Feature.SMARTSHIFT, 0): bytes([2, 20, 20]),
        }.get((feature, function), b"")
