# Updates MONGOL VOICE STUDIO code from git (fast-forward only), then runs tests.
# Never touches data/, models or the VoiceStudio runtime. Backs up the DB first.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (-not (Test-Path .git)) { Write-Host 'Git repo биш — шинэчлэх боломжгүй.'; exit 1 }
$dirty = git status --porcelain
if ($dirty) { Write-Host 'Commit хийгээгүй өөрчлөлт байна — эхлээд хадгална уу:' -ForegroundColor Yellow; $dirty; exit 1 }
if (Test-Path data\studio.db) { & .\Backup-Studio.ps1 }
git fetch --quiet
git merge --ff-only '@{u}'
if ($LASTEXITCODE -ne 0) { throw 'Fast-forward боломжгүй — гараар шийднэ үү.' }
& .\.venv\Scripts\python.exe -m pytest -q tests
Write-Host 'Шинэчлэгдлээ. Studio-г дахин асаана уу (Stop-Studio.cmd, Start-Studio.cmd).' -ForegroundColor Green
