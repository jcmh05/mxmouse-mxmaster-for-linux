#!/bin/sh
set -eu

HERE="$(cd "$(dirname "$0")" && pwd)"
STAGED="${DESTDIR:-}"
TARGET="${DESTDIR:-/}"
MANIFEST="$TARGET/usr/lib/mxmouse/manifest"

if [ -z "$STAGED" ]; then
  if [ "$(id -u)" -ne 0 ]; then
    echo "Run it as root: sudo $0 $*" >&2
    exit 1
  fi
  if command -v dpkg-query >/dev/null 2>&1 && dpkg-query -W -f='${Status}' mxmouse 2>/dev/null | grep -q "ok installed"; then
    echo "MXMouse was installed from its .deb package. Update or remove it with apt." >&2
    exit 1
  fi
fi
remove_files() {
  [ -f "$MANIFEST" ] || return 0
  while IFS= read -r file; do
    case "$file" in
      *..*) ;;
      usr/*|etc/*) rm -f "${TARGET:?}/${file:?}" ;;
    esac
  done < "$MANIFEST"
  rm -f "${TARGET:?}/usr/lib/mxmouse/manifest"
  if [ -d "$TARGET/usr/lib/mxmouse" ]; then
    find "${TARGET:?}/usr/lib/mxmouse" -name '*.pyc' -type f -delete
    find "${TARGET:?}/usr/lib/mxmouse" -depth -type d -empty -delete
  fi
}

if [ "${1:-}" = "--uninstall" ]; then
  if [ ! -f "$MANIFEST" ]; then
    echo "MXMouse is not installed." >&2
    exit 1
  fi
  remove_files
  [ -n "$STAGED" ] || sh "$HERE/postrm" remove
  echo "MXMouse removed. Your profile is still in ~/.config/mxmouse"
  exit 0
fi

has_qt() {
  python3 - 2>/dev/null <<'PY'
for name in ("PySide6", "PyQt6", "PyQt5"):
    try:
        for module in ("QtCore", "QtGui", "QtNetwork", "QtSvg", "QtWidgets"):
            __import__(name + "." + module)
        break
    except ImportError:
        pass
else:
    raise SystemExit(1)
PY
}

if [ -z "$STAGED" ] && ! has_qt; then
  echo "Installing Python and Qt..."
  if command -v apt-get >/dev/null 2>&1; then
    apt-get install -y python3 python3-pyqt5 python3-pyqt5.qtsvg || true
  elif command -v dnf >/dev/null 2>&1; then
    dnf install -y python3 python3-pyqt6 qt6-qtsvg || true
  elif command -v pacman >/dev/null 2>&1; then
    pacman -S --needed --noconfirm python python-pyqt6 qt6-svg || true
  elif command -v zypper >/dev/null 2>&1; then
    zypper --non-interactive install python3 python3-PyQt6 || true
  fi
  if ! has_qt; then
    echo "Install Python 3.9+ and PySide6, PyQt6 or PyQt5 (with QtSvg) and run this again." >&2
    exit 1
  fi
fi

remove_files # files of an older version that no longer exist
while IFS= read -r file; do
  [ -n "$file" ] || continue
  mode=0644
  [ -x "$HERE/files/$file" ] && mode=0755
  mkdir -p "$TARGET/$(dirname "$file")"
  install -m "$mode" "$HERE/files/$file" "$TARGET/$file"
done < "$HERE/manifest"
install -m 0644 "$HERE/manifest" "$MANIFEST"

if [ -z "$STAGED" ]; then
  sh "$HERE/postinst" configure
  echo "MXMouse installed. Open it from the applications menu."
fi
