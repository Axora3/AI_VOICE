# Backup -> restore round trip in a throwaway folder. Reads the newest zip in backups\, never touches the real data folder.
# Usage: restore_e2e.ps1 -Work <empty or new folder>
param([Parameter(Mandatory)][string]$Work)
$ErrorActionPreference = 'Stop'; $root = Split-Path $PSScriptRoot
if (Test-Path $Work) { if (Get-ChildItem $Work -Force) { throw 'Work folder is not empty' } } else { New-Item -ItemType Directory $Work | Out-Null }
$zip = (Get-ChildItem "$root\backups\*.zip" | Sort-Object LastWriteTime | Select-Object -Last 1).FullName; $bad = 0
function Check($n, $ok, $d) { if (-not $ok) { $script:bad++ }; "{0} {1} {2}" -f $(if ($ok) { 'PASS' } else { 'FAIL' }), $n, $d }
# only the port is changed in the copy: the real studio may keep running
$s = [IO.File]::ReadAllText("$root\Restore-Studio.ps1").Replace('LocalPort 3910', 'LocalPort 1'); [IO.File]::WriteAllText("$Work\Restore-Studio.ps1", $s, (New-Object Text.UTF8Encoding $true))
New-Item -ItemType Directory "$Work\data" | Out-Null; [IO.File]::WriteAllText("$Work\data\mine.txt", 'keep me')
powershell -NoProfile -ExecutionPolicy Bypass -File "$Work\Restore-Studio.ps1" -Zip $zip | Out-Null
$keep = Get-ChildItem $Work -Directory -Filter 'data.before-restore-*'
Check 'existing data is kept aside, not overwritten' ($keep -and (Get-Content "$($keep.FullName)\mine.txt") -eq 'keep me')
$code = @'
import hashlib, pathlib, sqlite3, sys, zipfile
z, d = zipfile.ZipFile(sys.argv[1]), pathlib.Path(sys.argv[2])
files = [n for n in z.namelist() if not n.endswith(("/", "\\"))]
same = all((d / n).is_file() and hashlib.sha256((d / n).read_bytes()).digest() == hashlib.sha256(z.read(n)).digest() for n in files)
db = sqlite3.connect((d / "studio.db").as_uri() + "?mode=ro", uri=True)
ok = db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
n = {t: db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("voices", "generations", "projects")}
refs = [r[0] for r in db.execute("SELECT ref_audio FROM voices WHERE ref_audio IS NOT NULL AND ref_audio != ''")]
miss = [r for r in refs if not (d / r).exists() and not pathlib.Path(r).exists()]
print(f"files {len(files)} identical {same}; database ok {ok}; {n}; voice files {len(refs)} missing {len(miss)}")
sys.exit(0 if same and ok and n["voices"] and not miss else 1)
'@
[IO.File]::WriteAllText("$Work\check.py", $code); $o = & "$root\.venv\Scripts\python.exe" "$Work\check.py" $zip "$Work\data"
Check 'every file identical, database intact, no voice file missing' ($LASTEXITCODE -eq 0) $o
if ($bad) { "FAILED: $bad"; exit 1 } else { 'all passed' }
