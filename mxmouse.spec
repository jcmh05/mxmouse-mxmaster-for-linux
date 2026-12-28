import sys

a = Analysis(
    ["run_mxmouse.py"],
    pathex=["src"],
    binaries=[],
    datas=[("assets/*.png", "assets"), ("assets/*.ico", "assets")],
    hiddenimports=["hid"] if sys.platform == "win32" else [],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "PySide6.QtQml", "PySide6.QtQuick"],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="mxmouse",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="assets/app_icon.ico",
)

if sys.platform == "win32":
    folder_exe = EXE(
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        name="mxmouse",
        upx=False,
        console=False,
        icon="assets/app_icon.ico",
    )
    COLLECT(folder_exe, a.binaries, a.datas, upx=False, name="mxmouse-app")
