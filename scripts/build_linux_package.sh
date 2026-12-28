#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if [[ "$(uname -s)" != "Linux" ]]; then
  echo "This package must be built on Linux so PyInstaller bundles Linux binaries." >&2
  exit 1
fi

VERSION="$(python3 - <<'PY'
from pathlib import Path
text = Path("src/mxmouse/__init__.py").read_text()
for line in text.splitlines():
    if line.startswith("__version__"):
        print(line.split("=")[1].strip().strip('"'))
        break
PY
)"
ARCH="$(dpkg --print-architecture)"
BUILD_ROOT="$ROOT_DIR/packaging/deb/mxmouse"
DEB_NAME="$ROOT_DIR/dist/mxmouse_${VERSION}_${ARCH}.deb"

python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements-build.txt
python -m PyInstaller --clean --noconfirm mxmouse.spec

rm -rf "$BUILD_ROOT"
mkdir -p \
  "$BUILD_ROOT/DEBIAN" \
  "$BUILD_ROOT/usr/bin" \
  "$BUILD_ROOT/usr/lib/mxmouse" \
  "$BUILD_ROOT/usr/share/applications" \
  "$BUILD_ROOT/etc/xdg/autostart" \
  "$BUILD_ROOT/usr/share/icons/hicolor/256x256/apps" \
  "$BUILD_ROOT/usr/share/polkit-1/actions" \
  "$BUILD_ROOT/usr/lib/systemd/system-sleep" \
  "$BUILD_ROOT/etc/udev/rules.d"

install -m 0755 dist/mxmouse "$BUILD_ROOT/usr/bin/mxmouse"
install -m 0755 packaging/mxmouse-apply-logid "$BUILD_ROOT/usr/lib/mxmouse/mxmouse-apply-logid"
install -m 0755 packaging/mxmouse-logid-resume "$BUILD_ROOT/usr/lib/systemd/system-sleep/mxmouse-logid-resume"
install -m 0644 packaging/mxmouse.desktop "$BUILD_ROOT/usr/share/applications/mxmouse.desktop"
install -m 0644 packaging/mxmouse-autostart.desktop "$BUILD_ROOT/etc/xdg/autostart/mxmouse.desktop"
install -m 0644 assets/app_icon.png "$BUILD_ROOT/usr/share/icons/hicolor/256x256/apps/mxmouse.png"
install -m 0644 packaging/com.mxmouse.apply.policy "$BUILD_ROOT/usr/share/polkit-1/actions/com.mxmouse.apply.policy"
install -m 0644 packaging/70-mxmouse.rules "$BUILD_ROOT/etc/udev/rules.d/70-mxmouse.rules"
install -m 0755 packaging/postinst "$BUILD_ROOT/DEBIAN/postinst"
install -m 0755 packaging/postrm "$BUILD_ROOT/DEBIAN/postrm"

cat > "$BUILD_ROOT/DEBIAN/control" <<CONTROL
Package: mxmouse
Version: $VERSION
Section: utils
Priority: optional
Architecture: $ARCH
Suggests: logiops, upower, pkexec | policykit-1
Maintainer: MXMouse
Description: GUI configurator for Logitech MX Master mice on Linux
 Remaps buttons, gestures, wheels and the MX Master 4 haptic panel, and shows a
 configurable actions ring. Talks HID++ directly to the mouse.
CONTROL

mkdir -p dist
fakeroot dpkg-deb --build "$BUILD_ROOT" "$DEB_NAME"
echo "$DEB_NAME"
