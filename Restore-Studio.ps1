# Restores a backup zip created by Backup-Studio.ps1. Never overwrites silently:
# the zip is checked first, and the current data folder is kept as data.before-restore-<date>.
# Usage: .\Restore-Studio.ps1 -Zip backups\mvs-backup-XXXX.zip
param([Parameter(Mandatory = $true)][string]$Zip)
$ErrorActionPreference = 'Stop'
if (-not (Test-Path $Zip)) { throw "Файл олдсонгүй: $Zip" }
if (Get-NetTCPConnection -LocalPort 3910 -State Listen -ErrorAction SilentlyContinue) { throw 'Эхлээд Stop-Studio.cmd ажиллуулна уу.' }
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$py = & (Join-Path $PSScriptRoot 'scripts\find-python.ps1')
& $py (Join-Path $PSScriptRoot 'scripts\backup.py') restore --zip (Resolve-Path $Zip).Path --data (Join-Path $PSScriptRoot 'data') | Out-Host
if ($LASTEXITCODE) { throw 'Сэргээлт амжилтгүй. Одоогийн өгөгдөл хэвээр байна.' }
