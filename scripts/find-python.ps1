# Prints the Python interpreter that has torch + omnivoice (the VoiceStudio runtime venv),
# and sets MVS_OMNIVOICE_SRC for the caller via stdout-only contract (path printed on one line).
$ErrorActionPreference = 'SilentlyContinue'
$cfg = Join-Path $PSScriptRoot '..\config\studio.json'
if (Test-Path $cfg) {
    $j = Get-Content $cfg -Raw -Encoding utf8 | ConvertFrom-Json
    if ($j.python -and (Test-Path $j.python)) { $j.python; exit 0 }
}
$loc = Join-Path $env:APPDATA 'VoiceStudio\runtime-location.json'
if (Test-Path $loc) {
    $root = (Get-Content $loc -Raw | ConvertFrom-Json).root
    $py = Join-Path $root 'project\.venv\Scripts\python.exe'
    if (Test-Path $py) { $py; exit 0 }
}
exit 1
