# MXMouse

Lightweight, open-source alternative to Logi Options+ for Logitech MX Master mice, on **Windows and Linux**. No account, no cloud.

![Button mapping on the MX Master 4](docs/buttons.png)

## Table of contents

- [Supported mice](#supported-mice)
- [Features](#features)
- [Screenshots](#screenshots)
- [Installation](#installation)
  - [Windows](#windows)
  - [Linux](#linux)
- [Usage](#usage)
- [Building from source](#building-from-source)
- [Credits](#credits)
- [License](#license)

## Supported mice

| Mouse | Status |
| --- | --- |
| MX Master 4 | Tested over Bluetooth on Windows 11 |
| MX Master 3 / 3S | Supported, tested only with a simulated mouse |

Bluetooth, Logi Bolt and Unifying connections are supported. The receivers have not been tested on real hardware yet, so [reports](https://github.com/jcmh05/mxmouse-mxmaster-for-linux/issues) are welcome.

## Features

- Remap every button: shortcuts, media, windows, custom keys, commands, apps, files and websites.
- On-screen actions ring with 3 to 8 actions.
- Gesture button with a click and four directions.
- Thumb wheel for horizontal scroll, volume, zoom or browser tabs.
- Pointer speed, SmartShift and natural scrolling.
- Haptic feedback settings for the MX Master 4.
- Easy-Switch and battery level.
- English, Spanish, French, German, Italian and Portuguese.

## Screenshots

| Actions ring | Haptic feedback |
| --- | --- |
| ![Actions ring](docs/ring.png) | ![Haptic feedback](docs/haptics.png) |

**MX Master 3 / 3S**

![MX Master 3](docs/mx-master-3.png)

## Installation

Download the latest version from [Releases](https://github.com/jcmh05/mxmouse-mxmaster-for-linux/releases).

Only one program can control the mouse. Close Logi Options+ (or `logid` / Solaar on Linux) before using MXMouse.

### Windows

1. Download `MXMouse-Setup-<version>.exe` and run it. Administrator rights are not needed.
2. The files are not signed, so SmartScreen may show a warning. Choose **More info → Run anyway**.
3. Open MXMouse from the Start menu.

To update, run the new installer. To remove it, use **Settings → Apps**. `mxmouse.exe` is a portable version that needs no installation.

### Linux

**Debian, Ubuntu and derivatives**

```bash
sudo apt install ./mxmouse_*_all.deb
```

To remove it: `sudo apt remove mxmouse`

**Fedora, Arch, openSUSE and others**

```bash
tar xzf mxmouse-*-linux.tar.gz
cd mxmouse-*/
sudo ./install.sh
```

To remove it: `sudo ./install.sh --uninstall`

If the mouse is not detected after installing, reconnect it or log in again so the new permissions apply.

## Usage

- Keep MXMouse running, it can stay in the tray. Turn on **Settings → Start with the system** to open it automatically.
- Click a button on the picture of the mouse to change what it does.
- On the MX Master 4 the haptic panel opens the actions ring. On the MX Master 3 / 3S, open **Actions ring** and choose **Use the gesture button**, or assign *Show actions ring* to any other button.
- Your settings are stored in `~/.config/mxmouse/config.json` and work on both systems.

## Building from source

Requires Python 3.9 or later.

```bash
git clone --depth 1 https://github.com/jcmh05/mxmouse-mxmaster-for-linux.git
cd mxmouse-mxmaster-for-linux
python -m venv .venv
```

Windows:

```powershell
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python run_mxmouse.py
```

Linux:

```bash
.venv/bin/pip install -r requirements.txt
sudo cp packaging/70-mxmouse.rules /etc/udev/rules.d/
sudo modprobe uinput
sudo udevadm control --reload-rules && sudo udevadm trigger
.venv/bin/python run_mxmouse.py
```

To create the installers:

| Output | Command |
| --- | --- |
| Windows installer and portable | `powershell -ExecutionPolicy Bypass -File scripts\build_windows.ps1` (the installer needs [Inno Setup 6](https://jrsoftware.org/isinfo.php)) |
| Linux `.deb` and `.tar.gz` | `python scripts/build_source_deb.py` |

## Credits

- [Solaar](https://github.com/pwr-Solaar/Solaar) and [logiops](https://github.com/PixlOne/logiops), references for the HID++ protocol.
- App icon based on [Material Symbols](https://github.com/google/material-design-icons) (Apache 2.0).

MXMouse is not affiliated with or endorsed by Logitech.

## License

[MIT](LICENSE)
