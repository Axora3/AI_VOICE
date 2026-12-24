# MONGOL VOICE STUDIO — diagnostics (read-only). Writes logs\diagnose-<date>.txt
$ErrorActionPreference = 'Continue'
$root = $PSScriptRoot
$out = Join-Path $root ("logs\diagnose-" + (Get-Date -Format 'yyyyMMdd-HHmmss') + ".txt")
New-Item -ItemType Directory -Force (Join-Path $root 'logs') | Out-Null
function W($s) { $s | Tee-Object -FilePath $out -Append }
W "== MONGOL VOICE STUDIO diagnostics $(Get-Date -Format s)"
W "OS: $((Get-CimInstance Win32_OperatingSystem).Caption)"
W "CPU: $((Get-CimInstance Win32_Processor).Name)"
W ("RAM GB: {0:N1}" -f ((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB))
W "-- GPU"; W (nvidia-smi --query-gpu=name,driver_version,memory.total,memory.used --format=csv 2>&1 | Out-String)
$py = & (Join-Path $root 'scripts\find-python.ps1')
W "-- Python runtime: $py"
if ($py) { W (& $py -c "import torch,sys;print(sys.version.split()[0],'torch',torch.__version__,'cuda',torch.cuda.is_available())" 2>&1 | Out-String) }
W "-- Server"
try { W ((Invoke-WebRequest -UseBasicParsing http://127.0.0.1:3910/api/health -TimeoutSec 3).Content) } catch { W "Server not running on 127.0.0.1:3910" }
W "-- Disk"; Get-PSDrive -PSProvider FileSystem | ForEach-Object { W ("{0}: free {1:N1} GB" -f $_.Name, ($_.Free / 1GB)) }
W "-- Data dir size"
$data = Join-Path $root 'data'
if (Test-Path $data) { W ("{0:N2} GB" -f ((Get-ChildItem $data -Recurse -File -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum / 1GB)) }
W "-- Last server log lines"
$log = Join-Path $root 'logs\server.log'
if (Test-Path $log) { Get-Content $log -Tail 30 | ForEach-Object { W $_ } }
Write-Host "`nТайлан: $out"
