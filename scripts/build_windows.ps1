$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
if (-not (Test-Path .venv)) { py -m venv .venv }
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install --disable-pip-version-check -q -r requirements-build.txt
if ($LASTEXITCODE) { exit $LASTEXITCODE }
& $python -m PyInstaller --clean --noconfirm --log-level ERROR mxmouse.spec
if ($LASTEXITCODE) { exit $LASTEXITCODE }

$compiler = @(
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($compiler) {
    $version = (Select-String -Path src\mxmouse\__init__.py -Pattern '__version__ = "(.+)"').Matches[0].Groups[1].Value
    & $compiler /Q "/DVersion=$version" packaging\windows.iss
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
} else {
    Write-Warning "Inno Setup 6 not found: only the portable version was built."
}
Get-ChildItem dist\*.exe | Select-Object Name, Length
