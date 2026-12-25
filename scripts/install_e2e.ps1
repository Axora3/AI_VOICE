# Fresh installation from the committed source in a throwaway folder: Setup, Start, use, Stop. Never touches the real studio (own port, own data).
# Usage: install_e2e.ps1 -Work <new folder>
param([Parameter(Mandatory)][string]$Work)
$ErrorActionPreference = 'Stop'; $root = Split-Path $PSScriptRoot; $port = 3916; $bad = 0
if (Test-Path $Work) { throw 'Work folder must not exist' }
function Check($n, $ok, $d) { if (-not $ok) { $script:bad++ }; "{0} {1} {2}" -f $(if ($ok) { 'PASS' } else { 'FAIL' }), $n, $d }
git clone -q $root $Work; Set-Location $Work
[IO.File]::WriteAllText("$Work\config\studio.json", "{`"port`": $port}")
$env:MVS_NO_BROWSER = '1'
$o = powershell -NoProfile -ExecutionPolicy Bypass -File .\Setup-Studio.ps1 | Out-String
Check 'Setup finishes and its tests pass' (($LASTEXITCODE -eq 0) -and ($o -match '(\d+) passed') -and ($o -notmatch 'failed')) $(if ($o -match '\d+ passed') { $Matches[0] })
if ($o -match 'failed|rror') { ($o -split "`n" | Select-String 'FAILED|rror|passed' | Select-Object -First 12) -join "`n" }  # say what failed
cmd /c ".\Start-Studio.cmd >NUL 2>&1"  # not a pipe: the server would keep it open
try {
    $h = Invoke-RestMethod "http://127.0.0.1:$port/api/health"
    Check 'Start: server answers on its own port' $h.ok
    $p = Invoke-WebRequest "http://127.0.0.1:$port/" -UseBasicParsing
    Check 'interface loads' (($p.StatusCode -eq 200) -and ($p.Content -match 'Mongol Voice Studio'))
    $v = @(Invoke-RestMethod "http://127.0.0.1:$port/api/voices" | Where-Object { $_.id })
    Check 'a new installation starts without voices and does not fail' ($v.Count -le 1) "voices: $($v.Count)"
    Check 'data stays inside the new folder' (Test-Path "$Work\data\studio.db")
} finally { cmd /c ".\Stop-Studio.cmd >NUL 2>&1" }
Check 'Stop: port is free' (-not (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue))
Set-Location $root
if ($bad) { "FAILED: $bad"; exit 1 } else { 'all passed' }
