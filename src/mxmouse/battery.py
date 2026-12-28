from __future__ import annotations

import platform
import re
import shutil
import subprocess
from dataclasses import dataclass


@dataclass(frozen=True)
class BatteryStatus:
    percentage: int | None
    source: str = ""
    detail: str = ""

    @property
    def label(self) -> str:
        if self.percentage is None:
            return "--"
        return f"{self.percentage}%"


class BatteryReader:
    def get_status(self) -> BatteryStatus:
        if platform.system() != "Linux":
            return BatteryStatus(None, detail="Battery is only available on Linux.")
        if shutil.which("upower") is None:
            return BatteryStatus(None, detail="upower is not installed.")

        try:
            devices = _run(["upower", "-e"]).splitlines()
        except subprocess.SubprocessError as exc:
            return BatteryStatus(None, detail=str(exc))

        candidates: list[tuple[int, str, str, int | None]] = []
        for device in devices:
            try:
                info = _run(["upower", "-i", device])
            except subprocess.SubprocessError:
                continue
            percentage = parse_percentage(info)
            if percentage is None:
                continue
            score = _score_device(device, info)
            if score > 0:
                candidates.append((score, device, info, percentage))

        if not candidates:
            return BatteryStatus(None, detail="No Logitech mouse battery exposed by UPower.")

        _, device, info, percentage = max(candidates, key=lambda item: item[0])
        name = parse_field(info, "model") or parse_field(info, "native-path") or device
        return BatteryStatus(percentage=percentage, source=device, detail=name)


def parse_percentage(text: str) -> int | None:
    match = re.search(r"percentage:\s*(\d{1,3})%", text, re.IGNORECASE)
    if not match:
        return None
    return max(0, min(int(match.group(1)), 100))


def parse_field(text: str, field: str) -> str:
    match = re.search(rf"^\s*{re.escape(field)}:\s*(.+)$", text, re.IGNORECASE | re.MULTILINE)
    return match.group(1).strip() if match else ""


def _score_device(device: str, info: str) -> int:
    haystack = f"{device}\n{info}".lower()
    score = 0
    if "mx master" in haystack:
        score += 50
    if "logitech" in haystack:
        score += 20
    if "mouse" in haystack:
        score += 10
    if "keyboard" in haystack:
        score -= 30
    if "display" in haystack or "battery_bat" in haystack:
        score -= 50
    return score


def _run(args: list[str]) -> str:
    return subprocess.check_output(args, text=True, stderr=subprocess.STDOUT, timeout=3)
