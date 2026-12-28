#!/usr/bin/env python3

from __future__ import annotations

import gzip
import hashlib
import io
import os
import re
import tarfile
import time
from dataclasses import dataclass
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
PACKAGE = "mxmouse"
ARCH = "all"


@dataclass(frozen=True)
class Entry:
    source: Path | None
    target: str
    mode: int
    data: bytes | None = None

    @property
    def payload(self) -> bytes:
        if self.data is not None:
            return self.data
        assert self.source is not None
        return self.source.read_bytes()


def main() -> int:
    version = read_version()
    DIST.mkdir(exist_ok=True)
    package_path = DIST / f"{PACKAGE}_{version}_{ARCH}.deb"

    entries = collect_data_entries()
    control = build_control(version)
    md5sums = build_md5sums(entries)

    control_members = [
        Entry(None, "control", 0o644, control.encode()),
        Entry(ROOT / "packaging/postinst", "postinst", 0o755),
        Entry(ROOT / "packaging/postrm", "postrm", 0o755),
        Entry(None, "md5sums", 0o644, md5sums.encode()),
    ]

    control_tar = make_tar_gz(control_members)
    data_tar = make_tar_gz(entries)

    write_ar(
        package_path,
        {
            "debian-binary": b"2.0\n",
            "control.tar.gz": control_tar,
            "data.tar.gz": data_tar,
        },
    )
    print(package_path)

    folder = f"{PACKAGE}-{version}"
    manifest = "".join(f"{entry.target}\n" for entry in entries)
    installer = [
        Entry(ROOT / "packaging/install.sh", f"{folder}/install.sh", 0o755),
        Entry(ROOT / "packaging/postinst", f"{folder}/postinst", 0o755),
        Entry(ROOT / "packaging/postrm", f"{folder}/postrm", 0o755),
        Entry(None, f"{folder}/manifest", 0o644, manifest.encode()),
    ]
    installer += [Entry(entry.source, f"{folder}/files/{entry.target}", entry.mode, entry.data) for entry in entries]
    archive_path = DIST / f"{PACKAGE}-{version}-linux.tar.gz"
    archive_path.write_bytes(make_tar_gz(installer))
    print(archive_path)
    return 0


def read_version() -> str:
    text = (ROOT / "src/mxmouse/__init__.py").read_text(encoding="utf-8")
    match = re.search(r'__version__\s*=\s*"([^"]+)"', text)
    if not match:
        raise RuntimeError("Cannot find package version")
    return match.group(1)


def collect_data_entries() -> list[Entry]:
    entries: list[Entry] = []
    wrapper = "\n".join(
        [
            "#!/bin/sh",
            "export MXMOUSE_PACKAGED=1",
            'export PYTHONPATH="/usr/lib/mxmouse/src${PYTHONPATH:+:$PYTHONPATH}"',
            'exec python3 -m mxmouse "$@"',
            "",
        ]
    ).encode()

    entries.append(Entry(None, "usr/bin/mxmouse", 0o755, wrapper))

    for path in sorted((ROOT / "src/mxmouse").rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts:
            target = "usr/lib/mxmouse/src/mxmouse/" + path.relative_to(ROOT / "src/mxmouse").as_posix()
            entries.append(Entry(path, target, 0o644))

    for path in sorted((ROOT / "assets").glob("*")):
        if path.suffix in {".png", ".ico"}:
            entries.append(Entry(path, "usr/lib/mxmouse/assets/" + path.name, 0o644))

    entries.extend(
        [
            Entry(ROOT / "packaging/mxmouse-apply-logid", "usr/lib/mxmouse/mxmouse-apply-logid", 0o755),
            Entry(ROOT / "packaging/mxmouse-logid-resume", "usr/lib/systemd/system-sleep/mxmouse-logid-resume", 0o755),
            Entry(ROOT / "packaging/mxmouse.desktop", "usr/share/applications/mxmouse.desktop", 0o644),
            Entry(ROOT / "packaging/mxmouse-autostart.desktop", "etc/xdg/autostart/mxmouse.desktop", 0o644),
            Entry(ROOT / "assets/app_icon.png", "usr/share/icons/hicolor/256x256/apps/mxmouse.png", 0o644),
            Entry(ROOT / "packaging/com.mxmouse.apply.policy", "usr/share/polkit-1/actions/com.mxmouse.apply.policy", 0o644),
            Entry(ROOT / "packaging/70-mxmouse.rules", "etc/udev/rules.d/70-mxmouse.rules", 0o644),
            Entry(ROOT / "README.md", "usr/share/doc/mxmouse/README.md", 0o644),
            Entry(ROOT / "LICENSE", "usr/share/doc/mxmouse/copyright", 0o644),
        ]
    )
    return entries


def build_control(version: str) -> str:
    return "\n".join(
        [
            f"Package: {PACKAGE}",
            f"Version: {version}",
            "Section: utils",
            "Priority: optional",
            f"Architecture: {ARCH}",
            "Depends: python3 (>= 3.9), python3-pyqt5, python3-pyqt5.qtsvg",
            "Suggests: logiops, upower, pkexec | policykit-1",
            "Maintainer: MXMouse",
            "Description: GUI configurator for Logitech MX Master mice on Linux",
            " Remaps buttons, gestures, wheels and the MX Master 4 haptic panel, and shows a",
            " configurable actions ring. Talks HID++ directly to the mouse.",
            "",
        ]
    )


def build_md5sums(entries: list[Entry]) -> str:
    rows = []
    for entry in entries:
        digest = hashlib.md5(normalize_if_text(entry.target, entry.payload)).hexdigest()
        rows.append(f"{digest}  {entry.target}")
    return "\n".join(rows) + "\n"


def make_tar_gz(entries: list[Entry]) -> bytes:
    raw = io.BytesIO()
    directories = collect_directories(entry.target for entry in entries)
    with tarfile.open(fileobj=raw, mode="w") as archive:
        for directory in directories:
            info = tarfile.TarInfo(directory)
            info.type = tarfile.DIRTYPE
            info.mode = 0o755
            info.uid = info.gid = 0
            info.uname = info.gname = "root"
            info.mtime = int(time.time())
            archive.addfile(info)

        for entry in entries:
            payload = normalize_if_text(entry.target, entry.payload)
            info = tarfile.TarInfo(entry.target)
            info.size = len(payload)
            info.mode = entry.mode
            info.uid = info.gid = 0
            info.uname = info.gname = "root"
            info.mtime = int(time.time())
            archive.addfile(info, io.BytesIO(payload))

    compressed = io.BytesIO()
    with gzip.GzipFile(fileobj=compressed, mode="wb", mtime=0) as gz:
        gz.write(raw.getvalue())
    return compressed.getvalue()


def collect_directories(paths: list[str] | tuple[str, ...] | set[str]) -> list[str]:
    directories: set[str] = set()
    for path in paths:
        current = Path(path).parent
        while str(current) not in {"", "."}:
            directories.add(current.as_posix())
            current = current.parent
    return sorted(directories)


def normalize_if_text(target: str, data: bytes) -> bytes:
    text_suffixes = {".py", ".md", ".desktop", ".policy", ".rules", ".txt", ".sh"}
    text_names = {"postinst", "postrm", "mxmouse-apply-logid", "mxmouse-logid-resume", "control", "md5sums"}
    name = Path(target).name
    if Path(target).suffix in text_suffixes or name in text_names:
        return data.replace(b"\r\n", b"\n")
    return data


def write_ar(path: Path, members: dict[str, bytes]) -> None:
    with path.open("wb") as handle:
        handle.write(b"!<arch>\n")
        for name, data in members.items():
            encoded_name = f"{name}/".encode()
            if len(encoded_name) > 16:
                raise ValueError(f"ar member name too long: {name}")
            header = (
                encoded_name.ljust(16, b" ")
                + str(int(time.time())).encode().ljust(12, b" ")
                + b"0     "
                + b"0     "
                + b"100644  "
                + str(len(data)).encode().ljust(10, b" ")
                + b"`\n"
            )
            handle.write(header)
            handle.write(data)
            if len(data) % 2:
                handle.write(b"\n")


if __name__ == "__main__":
    raise SystemExit(main())
