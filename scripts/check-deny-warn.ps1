# Gate 1: moon check --target native --deny-warn must be clean.
# ASCII-only output (Windows PowerShell 5.1 reads BOM-less UTF-8 as ANSI).
param([switch]$Quiet)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$out = cmd /c "moon check --target native --deny-warn 2>&1"
$code = $LASTEXITCODE
$errs = ($out | Select-String -Pattern 'Failed with|Error:' ).Count
if ($code -ne 0) {
  Write-Output "GATE_FAIL deny-warn: moon check exit=$code, matches=$errs"
  $out | Select-Object -Last 20 | ForEach-Object { Write-Output "  $_" }
  exit 1
}
if (-not $Quiet) { Write-Output "GATE_PASS deny-warn: 0 warnings, 0 errors" }
exit 0
