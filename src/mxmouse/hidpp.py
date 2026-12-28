from __future__ import annotations

import logging
import os
import select
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Protocol

log = logging.getLogger(__name__)

LOGITECH = 0x046D
RECEIVER_PIDS = {0xC52B, 0xC532, 0xC548}
REPORT_SHORT = 0x10
REPORT_LONG = 0x11
LONG_SIZE = 20
SOFTWARE_ID = 0x0B
DIRECT = 0xFF


class Feature:
    ROOT = 0x0000
    NAME = 0x0005
    BATTERY_STATUS = 0x1000
    UNIFIED_BATTERY = 0x1004
    CHANGE_HOST = 0x1814
    HOSTS_INFO = 0x1815
    HAPTIC = 0x19B0
    FORCE_BUTTON = 0x19C0
    CONTROLS = 0x1B04
    WIRELESS_STATUS = 0x1D4B
    SMARTSHIFT = 0x2110
    SMARTSHIFT_ENHANCED = 0x2111
    HIRES_WHEEL = 0x2121
    THUMB_WHEEL = 0x2150
    DPI = 0x2201


class HidppError(Exception):
    pass


class RequestTimeout(HidppError):
    pass


class DeviceGone(HidppError):
    pass


@dataclass(frozen=True)
class Endpoint:
    path: bytes | str
    product_id: int
    is_receiver: bool


@dataclass(frozen=True)
class Notification:
    device_number: int
    feature_index: int
    event: int
    data: bytes


class Transport(Protocol):
    def read(self, timeout_ms: int) -> bytes: ...

    def write(self, data: bytes) -> None: ...

    def close(self) -> None: ...


class HidapiTransport:
    def __init__(self, path: bytes):
        import hid

        self._device = hid.device()
        self._device.open_path(path)

    def read(self, timeout_ms: int) -> bytes:
        return bytes(self._device.read(64, timeout_ms))

    def write(self, data: bytes) -> None:
        if self._device.write(data) < 0:
            raise OSError("HID write failed")

    def close(self) -> None:
        self._device.close()


class HidrawTransport:
    def __init__(self, path: str):
        self._fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)

    def read(self, timeout_ms: int) -> bytes:
        ready, _, _ = select.select([self._fd], [], [], timeout_ms / 1000)
        if not ready:
            return b""
        data = os.read(self._fd, 64)
        if not data:
            raise OSError("hidraw closed")
        return data

    def write(self, data: bytes) -> None:
        os.write(self._fd, data)

    def close(self) -> None:
        os.close(self._fd)


def list_endpoints() -> list[Endpoint]:
    found = _linux_endpoints() if sys.platform.startswith("linux") else _hidapi_endpoints()
    return sorted(found, key=lambda endpoint: endpoint.is_receiver)


def _hidapi_endpoints() -> list[Endpoint]:
    import hid

    endpoints = []
    for info in hid.enumerate(LOGITECH, 0):
        usage = (info["usage_page"], info["usage"])
        pid = info["product_id"]
        if usage == (0xFF43, 0x0202):
            endpoints.append(Endpoint(info["path"], pid, False))
        elif usage == (0xFF00, 0x0002) and pid in RECEIVER_PIDS:
            endpoints.append(Endpoint(info["path"], pid, True))
    return endpoints


def _linux_endpoints(sys_root: Path = Path("/sys/class/hidraw")) -> list[Endpoint]:
    endpoints = []
    for node in sorted(sys_root.glob("hidraw*")):
        try:
            uevent = (node / "device/uevent").read_text()
            descriptor = (node / "device/report_descriptor").read_bytes()
        except OSError:
            continue
        fields = dict(line.split("=", 1) for line in uevent.splitlines() if "=" in line)
        try:
            bus, vendor, product = (int(part, 16) for part in fields["HID_ID"].split(":"))
        except (KeyError, ValueError):
            continue
        if vendor != LOGITECH or b"\x85\x11" not in descriptor:
            continue
        if product in RECEIVER_PIDS:
            endpoints.append(Endpoint(f"/dev/{node.name}", product, True))
        elif bus == 0x0005:
            endpoints.append(Endpoint(f"/dev/{node.name}", product, False))
    return endpoints


def open_transport(endpoint: Endpoint) -> Transport:
    if sys.platform.startswith("linux"):
        return HidrawTransport(str(endpoint.path))
    return HidapiTransport(endpoint.path)  # type: ignore[arg-type]


class Connection:
    def __init__(self, transport: Transport):
        self.on_notification: Callable[[Notification], None] = lambda _n: None
        self.on_closed: Callable[[], None] = lambda: None
        self._transport = transport
        self._request_lock = threading.Lock()
        self._condition = threading.Condition()
        self._pending: tuple[int, int, int] | None = None
        self._reply: bytes | HidppError | None = None
        self._stopping = False
        self.closed = False
        self._thread = threading.Thread(target=self._read_loop, name="hidpp-reader", daemon=True)
        self._thread.start()

    def close(self) -> None:
        self._stopping = True
        if threading.current_thread() is not self._thread:
            self._thread.join(timeout=2)

    def request(
        self, device: int, feature_index: int, function: int, params: bytes = b"", timeout: float = 1.0
    ) -> bytes:
        address = (function << 4) | SOFTWARE_ID
        packet = bytes([REPORT_LONG, device, feature_index, address]) + params
        packet = packet.ljust(LONG_SIZE, b"\0")
        with self._request_lock:
            with self._condition:
                if self.closed:
                    raise DeviceGone("connection closed")
                self._pending = (device, feature_index, address)
                self._reply = None
            try:
                self._transport.write(packet)
            except (OSError, ValueError) as exc:
                raise DeviceGone(str(exc)) from exc
            deadline = time.monotonic() + timeout
            with self._condition:
                while self._reply is None and not self.closed:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0 or not self._condition.wait(remaining):
                        break
                reply, self._pending = self._reply, None
        if isinstance(reply, HidppError):
            raise reply
        if reply is None:
            if self.closed:
                raise DeviceGone("connection closed")
            raise RequestTimeout("timeout")
        return reply

    def _read_loop(self) -> None:
        try:
            while not self._stopping:
                data = self._transport.read(250)
                if data:
                    self._handle(bytes(data))
        except (OSError, ValueError) as exc:
            log.info("HID connection lost: %s", exc)
        finally:
            with self._condition:
                self.closed = True
                self._condition.notify_all()
            try:
                self._transport.close()
            except (OSError, ValueError):
                pass
            if not self._stopping:
                self.on_closed()

    def _handle(self, data: bytes) -> None:
        if len(data) < 7 or data[0] not in (REPORT_SHORT, REPORT_LONG):
            return
        device, feature, address = data[1], data[2], data[3]
        with self._condition:
            if self._pending is not None:
                if (device, feature, address) == self._pending:
                    self._reply = data[4:]
                    self._condition.notify_all()
                    return
                if feature in (0xFF, 0x8F) and (device, address, data[4]) == self._pending:
                    self._reply = HidppError(f"device error 0x{data[5]:02x}")
                    self._condition.notify_all()
                    return
        if data[0] == REPORT_LONG and feature not in (0xFF, 0x8F) and address & 0x0F == 0:
            self.on_notification(Notification(device, feature, address >> 4, data[4:]))


class Device:
    def __init__(self, connection: Connection, number: int, timeout: float = 0.5, attempts: int = 3):
        self.connection = connection
        self.number = number
        self.timeout = timeout
        self.attempts = attempts
        self._indexes: dict[int, int] = {Feature.ROOT: 0}

    def feature_index(self, feature: int) -> int | None:
        if feature not in self._indexes:
            reply = self._request(0, 0, feature.to_bytes(2, "big"), attempts=self.attempts)
            self._indexes[feature] = reply[0]
        return self._indexes[feature] or (0 if feature == Feature.ROOT else None)

    def has(self, feature: int) -> bool:
        return self.feature_index(feature) is not None

    def call(self, feature: int, function: int, *params: int, retry: bool = True) -> bytes:
        index = self.feature_index(feature)
        if index is None:
            raise HidppError(f"feature 0x{feature:04x} not supported")
        return self._request(index, function, bytes(params), attempts=self.attempts if retry else 1)

    def _request(self, index: int, function: int, params: bytes, attempts: int) -> bytes:
        while True:
            attempts -= 1
            try:
                return self.connection.request(self.number, index, function, params, timeout=self.timeout)
            except RequestTimeout:
                if attempts <= 0:
                    raise

    def read_name(self) -> str:
        length = self.call(Feature.NAME, 0)[0]
        name = b""
        while len(name) < length:
            chunk = self.call(Feature.NAME, 1, len(name))[: length - len(name)]
            if not chunk.strip(b"\0"):
                break
            name += chunk
        return name.rstrip(b"\0").decode("ascii", "replace")


def find_device(accept: Callable[[str], bool], include_receivers: bool = True) -> tuple[Device, str] | None:
    denied: OSError | None = None
    for endpoint in list_endpoints():
        if endpoint.is_receiver and not include_receivers:
            continue
        try:
            connection = Connection(open_transport(endpoint))
        except OSError as exc:
            log.info("Cannot open %s: %s", endpoint.path, exc)
            denied = exc if isinstance(exc, PermissionError) else denied
            continue
        numbers = range(1, 7) if endpoint.is_receiver else (DIRECT,)
        for number in numbers:
            device = Device(connection, number, 0.35, 1) if endpoint.is_receiver else Device(connection, number)
            try:
                name = device.read_name()
            except DeviceGone:
                break
            except HidppError:
                continue
            if accept(name):
                device.timeout, device.attempts = 0.5, 3
                return device, name
        connection.close()
    if denied is not None:
        raise denied
    return None
