# Gate 2: native unit tests. Requires the Rust bridge DLL on PATH.
# Usage: scripts/check-tests.ps1 [-MinTests 10]
param([int]$MinTests = 10)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

. (Join-Path $PSScriptRoot 'vcvars.ps1')
$vc = Get-VcVarsPath
if (-not $vc) { Write-Output "GATE_FAIL tests: 找不到 vcvars64.bat"; exit 1 }
$bridge = "$root\native\uia_bridge\target\debug"
if (-not (Test-Path "$bridge\uia_bridge.dll")) {
  Write-Output "GATE_FAIL tests: missing uia_bridge.dll (run scripts/moon-build.ps1 first)"
  exit 1
}

$cmd = "`"$vc`" >nul && cd /d $root && set PATH=$bridge;%PATH% && moon test --target native --deny-warn 2>&1"
$out = cmd /c $cmd
$code = $LASTEXITCODE
$line = ($out | Select-String -Pattern 'Total tests:').Line

if ($code -ne 0 -or -not $line) {
  Write-Output "GATE_FAIL tests: exit=$code"
  $out | Select-Object -Last 20 | ForEach-Object { Write-Output "  $_" }
  exit 1
}
if ($line -notmatch 'passed:\s*(\d+),\s*failed:\s*(\d+)') {
  Write-Output "GATE_FAIL tests: cannot parse summary ($line)"
  exit 1
}
$passed = [int]$Matches[1]
$failed = [int]$Matches[2]
if ($failed -ne 0) { Write-Output "GATE_FAIL tests: $failed failed"; exit 1 }
if ($passed -lt $MinTests) {
  Write-Output "GATE_FAIL tests: only $passed passed, need >= $MinTests"
  exit 1
}
Write-Output "GATE_PASS tests: $passed passed, 0 failed"
exit 0
