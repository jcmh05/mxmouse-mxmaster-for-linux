$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$edge = @(
    "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe",
    "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $edge) { throw "Microsoft Edge not found" }

$work = Join-Path ([IO.Path]::GetTempPath()) "mxmouse-render"
New-Item -ItemType Directory -Force $work | Out-Null
$svg = Get-Content -Raw -Encoding UTF8 (Join-Path $root "assets\mx_master_4.svg")
$page = Join-Path $work "page.html"
"<!doctype html><style>*{margin:0}svg{display:block}</style>$svg" | Set-Content -Encoding UTF8 $page
$png = Join-Path $root "assets\mx_master_4.png"
$arguments = @(
    "--headless", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1.5",
    "--default-background-color=00000000", "--window-size=656,1024",
    "--user-data-dir=`"$work\profile`"", "--screenshot=`"$png`"", "`"file:///$($page -replace '\\', '/')`""
)
Start-Process -FilePath $edge -ArgumentList $arguments -Wait -WindowStyle Hidden
Get-Item $png | Select-Object Name, Length, LastWriteTime
