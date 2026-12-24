# Backs up the studio database, dictionary, voices and (optionally) generated audio into a zip.
# Usage: .\Backup-Studio.ps1 [-IncludeAudio] [-Dest D:\Backups]
param([switch]$IncludeAudio, [string]$Dest = (Join-Path $PSScriptRoot 'backups'))
$ErrorActionPreference = 'Stop'
$data = Join-Path $PSScriptRoot 'data'
if (-not (Test-Path $data)) { Write-Host 'data фолдер алга — нөөцлөх зүйлгүй.'; exit 0 }
New-Item -ItemType Directory -Force $Dest | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$tmp = Join-Path $env:TEMP "mvs-backup-$stamp"
New-Item -ItemType Directory -Force $tmp | Out-Null
try {
    # consistent SQLite copy via python's backup API (safe while server runs)
    $py = & (Join-Path $PSScriptRoot 'scripts\find-python.ps1')
    & $py -c "import sqlite3,sys;s=sqlite3.connect(sys.argv[1]);d=sqlite3.connect(sys.argv[2]);s.backup(d);d.close();s.close()" (Join-Path $data 'studio.db') (Join-Path $tmp 'studio.db')
    foreach ($f in 'dictionary.json') { if (Test-Path (Join-Path $data $f)) { Copy-Item (Join-Path $data $f) $tmp } }
    foreach ($d in @('voices', 'projects') + $(if ($IncludeAudio) { 'outputs' } else { @() })) {
        if (Test-Path (Join-Path $data $d)) { Copy-Item (Join-Path $data $d) (Join-Path $tmp $d) -Recurse }
    }
    $zip = Join-Path $Dest "mvs-backup-$stamp.zip"
    Compress-Archive -Path (Join-Path $tmp '*') -DestinationPath $zip
    Write-Host "Нөөц: $zip"
} finally { Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue }
