# Backs up everything of yours in data\ into a checked zip: recordings, trainings, voices, projects, dictionary, database.
# Generated audio only with -IncludeAudio. What stays out is listed at the end. Safe while the studio runs.
# Usage: .\Backup-Studio.ps1 [-IncludeAudio] [-Dest D:\Backups]
param([switch]$IncludeAudio, [string]$Dest = (Join-Path $PSScriptRoot 'backups'))
$ErrorActionPreference = 'Stop'
$data = Join-Path $PSScriptRoot 'data'
if (-not (Test-Path $data)) { Write-Host 'data фолдер алга — нөөцлөх зүйлгүй.'; exit 0 }
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$py = & (Join-Path $PSScriptRoot 'scripts\find-python.ps1')
$more = @(if ($IncludeAudio) { '--audio' })
& $py (Join-Path $PSScriptRoot 'scripts\backup.py') make --data $data --dest $Dest @more | Out-Host
if ($LASTEXITCODE) { throw 'Нөөцлөлт амжилтгүй. Нөөц үүсээгүй.' }
