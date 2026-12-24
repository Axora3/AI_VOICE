# Stops only the MONGOL VOICE STUDIO server: the listener must be python running server.app.
$root = Split-Path $PSScriptRoot -Parent
$port = 3910
$cfg = Join-Path $root 'config\studio.json'
if (Test-Path $cfg) { $p = (Get-Content $cfg -Raw -Encoding UTF8 | ConvertFrom-Json).port; if ($p) { $port = [int]$p } }
$c = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
if (-not $c) { Write-Host '[MVS] Ажиллаагүй байна.'; exit 0 }
foreach ($id in ($c.OwningProcess | Select-Object -Unique)) {
    $cmd = (Get-CimInstance Win32_Process -Filter "ProcessId=$id").CommandLine
    if ($cmd -match 'server\.app') { Stop-Process -Id $id -Force; Write-Host "[MVS] Зогсоолоо (PID $id). Дуусаагүй ажил дараа асаахад үргэлжлэх боломжтой." }
    else { Write-Host "[MVS] Порт $port-г өөр программ эзэлсэн тул хөндсөнгүй (PID $id)."; exit 1 }
}
exit 0
