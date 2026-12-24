# MONGOL VOICE STUDIO — setup (idempotent, no admin, no paid services).
# Reuses the existing VoiceStudio runtime (Python 3.11 + torch cu128 + omnivoice + OmniVoice weights).
# Creates a small project venv (system Python) only for tests. Downloads NOTHING large.
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
Set-Location $root
Write-Host '== 1. VoiceStudio runtime'
$py = & (Join-Path $root 'scripts\find-python.ps1')
if (-not $py) {
    Write-Host 'VoiceStudio runtime олдсонгүй. https://github.com/debpalash/VoiceStudio/releases -ээс суулгаад OmniVoice model-ийг апп дотроос татна уу.' -ForegroundColor Yellow
    exit 1
}
Write-Host "  python: $py"
& $py -c "import torch,omnivoice,fastapi,soundfile;print('  torch',torch.__version__,'cuda',torch.cuda.is_available())" 2>$null
if ($LASTEXITCODE -ne 0) {
    # omnivoice lives in <root>/project, add it for the check
    $vsproj = Split-Path (Split-Path (Split-Path $py))
    $env:PYTHONPATH = $vsproj
    & $py -c "import torch,omnivoice,fastapi,soundfile;print('  torch',torch.__version__,'cuda',torch.cuda.is_available())"
    if ($LASTEXITCODE -ne 0) { throw 'Runtime-д шаардлагатай package дутуу байна.' }
}
Write-Host '== 2. Model files'
& $py -c "import sys;sys.path.insert(0,r'$root');from server.config import load_config as l;c=l();import os;[print('  ',k,'OK' if c[k] and os.path.exists(c[k]) else 'MISSING',c[k]) for k in ('omnivoice_model_dir','whisper_model_dir','ffmpeg')]"
Write-Host '== 3. Test venv (pytest, numpy, scipy, fastapi)'
if (-not (Test-Path '.venv\Scripts\python.exe')) { py -3 -m venv .venv }
& .\.venv\Scripts\python.exe -m pip install -q --disable-pip-version-check pytest numpy scipy fastapi
& .\.venv\Scripts\python.exe -m pytest -q tests
Write-Host '== 4. Folders'
foreach ($d in 'data', 'logs', 'cache', 'exports') { New-Item -ItemType Directory -Force $d | Out-Null }
Write-Host 'Бэлэн. Start-Studio.cmd -ээр асаана уу.' -ForegroundColor Green
