# Backup -> restore round trip with the real PowerShell scripts, on a copy. The real data folder is only read.
# Usage: restore_e2e.ps1 -Work <empty or new folder> [-Data <data folder to copy from>]
param([Parameter(Mandatory)][string]$Work, [string]$Data = '')
$ErrorActionPreference = 'Stop'; $root = Split-Path $PSScriptRoot; $bad = 0
if (-not $Data) { $Data = Join-Path $root 'data' }
[Console]::OutputEncoding = [Text.Encoding]::UTF8
if (Test-Path $Work) { if (Get-ChildItem $Work -Force) { throw 'Work folder is not empty' } } else { New-Item -ItemType Directory $Work | Out-Null }
$Work = (Resolve-Path $Work).Path
function Check($n, $ok, $d) { if (-not $ok) { $script:bad++ }; "{0} {1} {2}" -f $(if ($ok) { 'PASS' } else { 'FAIL' }), $n, $d }
function Get-Sums($dir) { $h = @{}; Get-ChildItem $dir -Recurse -File | Where-Object { $_.Name -notlike 'studio.db*' } | ForEach-Object { $h[$_.FullName.Substring($dir.Length + 1)] = (Get-FileHash $_.FullName).Hash }; $h }
function Run($file, $more) { $ErrorActionPreference = 'Continue'; $script:out = (powershell -NoProfile -ExecutionPolicy Bypass -File $file @more 2>&1 | Out-String); $LASTEXITCODE }

New-Item -ItemType Directory "$Work\scripts" | Out-Null
Copy-Item "$root\scripts\backup.py", "$root\scripts\find-python.ps1" "$Work\scripts"
Copy-Item "$root\Backup-Studio.ps1" $Work
# only the port is changed in the copy: the real studio may keep running
[IO.File]::WriteAllText("$Work\Restore-Studio.ps1", [IO.File]::ReadAllText("$root\Restore-Studio.ps1").Replace('LocalPort 3910', 'LocalPort 1'), (New-Object Text.UTF8Encoding $true))
New-Item -ItemType Directory "$Work\data" | Out-Null
Get-ChildItem $Data | Where-Object { $_.Name -notin 'cache', 'logs', 'outputs' } | Copy-Item -Destination "$Work\data" -Recurse
$before = Get-Sums "$Work\data"; $recs = @($before.Keys | Where-Object { $_ -like 'training\*.wav' })
Check 'the copy holds voice recordings' ($recs.Count -gt 0) "$($recs.Count)"

$code = Run "$Work\Backup-Studio.ps1" @(); $zip = Get-ChildItem "$Work\backups\*.zip"
Check 'Backup-Studio.ps1 made one zip' ($code -eq 0 -and @($zip).Count -eq 1) $out.Trim()
Rename-Item "$Work\data" 'data.lost'   # the disk lost everything
$code = Run "$Work\Restore-Studio.ps1" @('-Zip', $zip.FullName)
$after = if (Test-Path "$Work\data") { Get-Sums "$Work\data" } else { @{} }
$lost = @($before.Keys | Where-Object { $_ -notlike 'uploads\*' -and $_ -notlike 'exports\*' -and $after[$_] -ne $before[$_] })
Check 'every file came back identical from the zip alone' ($code -eq 0 -and $lost.Count -eq 0) "$($before.Count) files, missing or different: $($lost -join ', ')"
Check 'every recording came back identical' (@($recs | Where-Object { $after[$_] -ne $before[$_] }).Count -eq 0) "$($recs.Count)"
$py = & "$root\scripts\find-python.ps1"
[IO.File]::WriteAllText("$Work\count.py", 'import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); print(c.execute("PRAGMA integrity_check").fetchone()[0], *[c.execute("SELECT COUNT(*) FROM "+t).fetchone()[0] for t in ("voices","generations","chunks")])')
$a = & $py "$Work\count.py" "$Work\data.lost\studio.db"; $b = & $py "$Work\count.py" "$Work\data\studio.db"
Check 'database intact, same number of rows' ($a -eq $b -and $a -like 'ok *') "$a | $b"

[IO.File]::WriteAllText("$Work\data\mine.txt", 'keep me')
$code = Run "$Work\Restore-Studio.ps1" @('-Zip', $zip.FullName)
$keep = @(Get-ChildItem $Work -Directory -Filter 'data.before-restore-*')
Check 'existing data is kept aside, not overwritten' ($code -eq 0 -and $keep.Count -eq 1 -and (Get-Content "$($keep[0].FullName)\mine.txt") -eq 'keep me')
$raw = [IO.File]::ReadAllBytes($zip.FullName); $raw[[int]($raw.Length / 3)] = $raw[[int]($raw.Length / 3)] -bxor 255; [IO.File]::WriteAllBytes("$Work\broken.zip", $raw)
$now = Get-Sums "$Work\data"; $code = Run "$Work\Restore-Studio.ps1" @('-Zip', "$Work\broken.zip"); $then = Get-Sums "$Work\data"
Check 'a damaged zip is refused and nothing changes' ($code -ne 0 -and $now.Count -eq $then.Count -and @($now.Keys | Where-Object { $now[$_] -ne $then[$_] }).Count -eq 0) "exit $code"
if ($bad) { "FAILED: $bad"; exit 1 } else { 'all passed' }
