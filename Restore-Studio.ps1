# Restores a backup zip created by Backup-Studio.ps1. Never overwrites silently:
# the current data folder is first moved to data.before-restore-<date>.
# Usage: .\Restore-Studio.ps1 -Zip backups\mvs-backup-XXXX.zip
param([Parameter(Mandatory = $true)][string]$Zip)
$ErrorActionPreference = 'Stop'
if (-not (Test-Path $Zip)) { throw "Файл олдсонгүй: $Zip" }
if (Get-NetTCPConnection -LocalPort 3910 -State Listen -ErrorAction SilentlyContinue) { throw 'Эхлээд Stop-Studio.cmd ажиллуулна уу.' }
$data = Join-Path $PSScriptRoot 'data'
if (Test-Path $data) {
    $keep = "$data.before-restore-" + (Get-Date -Format 'yyyyMMdd-HHmmss')
    Move-Item $data $keep
    Write-Host "Одоогийн өгөгдлийг хадгаллаа: $keep"
}
New-Item -ItemType Directory -Force $data | Out-Null
Expand-Archive -Path $Zip -DestinationPath $data
Write-Host "Сэргээлээ: $data"
