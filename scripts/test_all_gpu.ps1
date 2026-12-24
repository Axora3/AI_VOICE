# Real-model tests, one after another (6 GB holds a single engine). Needs the isolated server on $Url and writes to $Work only.
# Usage: test_all_gpu.ps1 -Work <folder> [-Url http://127.0.0.1:3914]
param([Parameter(Mandatory)][string]$Work, [string]$Url = 'http://127.0.0.1:3914')
$root = Split-Path $PSScriptRoot; Set-Location $root
$env:PYTHONUTF8 = '1'; $env:PYTHONIOENCODING = 'utf-8'
$py = & .\scripts\find-python.ps1; $t = "$root\.venv\Scripts\python.exe"; $id = Get-Random; $bad = 0
function Step($name, [scriptblock]$run) {
    $s = Get-Date; $o = & $run 2>$null | Out-String; $code = $LASTEXITCODE
    if ($code) { $script:bad++ }
    "{0} {1} ({2:n0} s)" -f $(if ($code) { 'FAIL' } else { 'PASS' }), $name, ((Get-Date) - $s).TotalSeconds
    $o -split "`r?`n" | Where-Object { $_ -match 'FAIL|rtf|consisten|all passed|\d+/\d+ passed' } | Select-Object -First 8 | ForEach-Object { "    $_" }
}
Step 'model self-test through the UI endpoint' {
    Invoke-RestMethod -Method Post "$Url/api/models/selftest" | Out-Null
    do { Start-Sleep 1; $r = Invoke-RestMethod "$Url/api/models/task?name=selftest" } while ($r.status -eq 'running')
    $r.result | ConvertTo-Json -Compress; & $t -c "import sys; sys.exit($(if ($r.result.ok) { 0 } else { 1 }))"
}
Step 'gpu_e2e' { & $t scripts\gpu_e2e.py $Url }
Step 'clone_e2e' { & $t scripts\clone_e2e.py $Url }
Invoke-RestMethod -Method Post "$Url/api/engine/unload" | Out-Null
Step 'modules_e2e' { & $t scripts\modules_e2e.py $py "$Work\mod_$id" }
Step 'dub_e2e' { & $t scripts\dub_e2e.py $py "$Work\dub_$id" }
if ($bad) { "FAILED: $bad"; exit 1 } else { 'ALL PASSED' }
