# Gate 3: native coverage. IMPORTANT: never run any other moon command while this runs,
# otherwise the coverage data gets clobbered (or the linker fails with LNK1104).
# Usage: scripts/check-coverage.ps1 [-MinPercent 25] [-Keep]
param([int]$MinPercent = 55, [switch]$Keep)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

. (Join-Path $PSScriptRoot 'vcvars.ps1')
$vc = Get-VcVarsPath
if (-not $vc) { Write-Output "GATE_FAIL coverage: 找不到 vcvars64.bat"; exit 1 }
$bridge = "$root\native\uia_bridge\target\debug"
$missing = -not (Test-Path "$bridge\uia_bridge.dll")
if ($missing) { Write-Output "GATE_FAIL coverage: missing uia_bridge.dll"; exit 1 }

$run = cmd /c "`"$vc`" >nul && cd /d $root && moon coverage clean >nul 2>&1 & set PATH=$bridge;%PATH% && moon test --enable-coverage --target native --no-parallelize 2>&1"
if ($LASTEXITCODE -ne 0) {
  Write-Output "GATE_FAIL coverage: moon test --enable-coverage failed"
  $run | Select-Object -Last 10 | ForEach-Object { Write-Output "  $_" }
  exit 1
}

Start-Sleep -Milliseconds 1500
$rep = cmd /c "cd /d $root && moon coverage report -f summary 2>&1"
$total = ($rep | Select-String -Pattern '^Total:').Line
if (-not $total) {
  Write-Output "GATE_FAIL coverage: no summary line"
  $rep | Select-Object -Last 10 | ForEach-Object { Write-Output "  $_" }
  exit 1
}
if ($total -notmatch '(\d+)/(\d+)') { Write-Output "GATE_FAIL coverage: cannot parse ($total)"; exit 1 }
$cov = [int]$Matches[1]
$all = [int]$Matches[2]
$pct = if ($all -gt 0) { [math]::Round(100.0 * $cov / $all, 1) } else { 0 }

$rep | Where-Object { $_ -match '\.mbt:' } | ForEach-Object { Write-Output ("  {0}" -f $_) }

# 覆盖率产物落到 draft，避免污染工作区
$outDir = Join-Path $root "draft/_gates"
New-Item -ItemType Directory -Force -Path $outDir | Out-Null
$rep | Set-Content -Path (Join-Path $outDir "coverage.txt") -Encoding utf8

if ($pct -lt $MinPercent) {
  Write-Output "GATE_FAIL coverage: $cov/$all = $pct% < $MinPercent%"
  exit 1
}
Write-Output "GATE_PASS coverage: $cov/$all = $pct% (min $MinPercent%)"
exit 0


