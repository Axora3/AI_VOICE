# Tests Update-Studio.ps1 on throwaway clones only. The real installation, its git config and its remotes are never touched.
# Usage: update_e2e.ps1 -Work <new empty folder>
param([Parameter(Mandatory)][string]$Work)
$root = Split-Path $PSScriptRoot
if (Test-Path $Work) { throw "Folder already exists: $Work" }
New-Item -ItemType Directory $Work | Out-Null
$fails = 0
function Check($name, $ok) { if ($ok) { "PASS $name" } else { "FAIL $name"; $script:fails++ } }
function Run-Update($dir) { $o = powershell -NoProfile -ExecutionPolicy Bypass -File "$dir\Update-Studio.ps1" 2>&1 | Out-String; [pscustomobject]@{ code = $LASTEXITCODE; out = $o } }
$gitId = @('-c', 'user.name=test', '-c', 'user.email=test@localhost', '-c', 'core.autocrlf=false')
git clone -q --bare $root "$Work\upstream.git" 2>$null
git @gitId clone -q "$Work\upstream.git" "$Work\install" 2>$null
git @gitId clone -q "$Work\upstream.git" "$Work\dev" 2>$null
Copy-Item "$root\Update-Studio.ps1", "$root\Backup-Studio.ps1" "$Work\install" -Force
git -C "$Work\install" @gitId commit -qam 'local scripts' 2>$null
git -C "$Work\install" push -q 2>$null; git -C "$Work\dev" pull -q 2>$null
$venv = "$root\.venv"
if (-not (Test-Path $venv)) { $venv = Join-Path (Split-Path (git -C $root rev-parse --path-format=absolute --git-common-dir)) '.venv' }  # a worktree borrows it
New-Item -ItemType Junction "$Work\install\.venv" -Target $venv | Out-Null
$before = git -C "$Work\install" rev-parse HEAD

$r = Run-Update "$Work\install"
Check 'nothing new: succeeds and changes nothing' ($r.code -eq 0 -and (git -C "$Work\install" rev-parse HEAD) -eq $before)

Set-Content "$Work\dev\NEW.txt" 'v-next'; git -C "$Work\dev" add NEW.txt; git -C "$Work\dev" @gitId commit -qm 'next'; git -C "$Work\dev" push -q 2>$null
$r = Run-Update "$Work\install"
Check 'new version is installed and its tests run' ($r.code -eq 0 -and (Test-Path "$Work\install\NEW.txt") -and $r.out -match 'passed')

Add-Content "$Work\install\README.md" 'user edit'
$h = git -C "$Work\install" rev-parse HEAD
$r = Run-Update "$Work\install"
Check 'uncommitted user edits stop the update and survive' ($r.code -ne 0 -and (Get-Content "$Work\install\README.md" -Tail 1) -eq 'user edit' -and (git -C "$Work\install" rev-parse HEAD) -eq $h)

git -C "$Work\install" @gitId commit -qam 'local change'
Add-Content "$Work\dev\NEW.txt" 'more'; git -C "$Work\dev" @gitId commit -qam 'next2'; git -C "$Work\dev" push -q 2>$null
$h = git -C "$Work\install" rev-parse HEAD
$r = Run-Update "$Work\install"
Check 'diverged history is refused, nothing is reset' ($r.code -ne 0 -and (git -C "$Work\install" rev-parse HEAD) -eq $h)
[IO.Directory]::Delete("$Work\install\.venv")  # removes the junction itself, never its target
Check 'real environment intact' (Test-Path "$venv\Scripts\python.exe")
if ($fails) { "FAILED: $fails"; exit 1 } else { 'all passed' }
