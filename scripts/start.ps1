# Starts the studio server in the background and waits until it answers. No admin rights.
# Set MVS_NO_BROWSER=1 to skip opening the browser.
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$port = 3910
$cfg = Join-Path $root 'config\studio.json'
if (Test-Path $cfg) { $p = (Get-Content $cfg -Raw -Encoding UTF8 | ConvertFrom-Json).port; if ($p) { $port = [int]$p } }
$url = "http://127.0.0.1:$port"

function Test-Studio {
    try { return ((Invoke-RestMethod "$url/api/health" -TimeoutSec 2).ok -eq $true) } catch { return $false }
}
function Open-Studio { if (-not $env:MVS_NO_BROWSER) { Start-Process $url } }

if (Test-Studio) { Write-Host "[MVS] Аль хэдийн ажиллаж байна: $url"; Open-Studio; exit 0 }
$busy = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
if ($busy) { Write-Host "[MVS] Порт $port-г өөр программ эзэлсэн байна (PID $($busy[0].OwningProcess))." -ForegroundColor Red; exit 1 }

$py = & (Join-Path $PSScriptRoot 'find-python.ps1')
if (-not $py) { Write-Host '[MVS] Python runtime олдсонгүй. Setup-Studio.ps1 ажиллуулна уу.' -ForegroundColor Red; exit 1 }
$logs = Join-Path $root 'logs'
New-Item -ItemType Directory -Force $logs | Out-Null
$env:PYTHONIOENCODING = 'utf-8'; $env:PYTHONUTF8 = '1'
$proc = Start-Process -FilePath $py -ArgumentList '-m', 'server.app' -WorkingDirectory $root -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $logs 'server.out.log') -RedirectStandardError (Join-Path $logs 'server.log')
Write-Host '[MVS] Эхлүүлж байна...'
for ($i = 0; $i -lt 60; $i++) {
    if (Test-Studio) { Write-Host "[MVS] Бэлэн: $url"; Open-Studio; exit 0 }
    if ($proc.HasExited) { break }
    Start-Sleep 1
}
Write-Host '[MVS] Сервер асахгүй байна. Лог: logs\server.log' -ForegroundColor Red
Get-Content (Join-Path $logs 'server.log') -Tail 15 -ErrorAction SilentlyContinue
exit 1
