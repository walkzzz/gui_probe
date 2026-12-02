# Case acceptance: run one positive case and one negative control.
# The positive must be PASS; the negative must be FAIL — a harness that cannot
# fail is not evidence. Desktop-only (needs a real notepad window).
#
# Usage: scripts/case-accept.ps1
# Exit: 0 pass, 1 fail. Reports land in draft/_case/.

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$bridge = "$root\native\uia_bridge\target\debug"
$exe = "$root\_build\native\debug\build\cli\cli.exe"
$outDir = "$root\draft\_case"
New-Item -ItemType Directory -Force -Path $outDir | Out-Null

if (-not (Test-Path "$bridge\uia_bridge.dll")) {
  Write-Output "GATE_FAIL case: missing uia_bridge.dll (run scripts/moon-build.ps1 first)"
  exit 1
}
if (-not (Test-Path $exe)) {
  Write-Output "GATE_FAIL case: missing cli.exe (run scripts/moon-build.ps1 first)"
  exit 1
}
Copy-Item "$bridge\uia_bridge.dll" -Destination (Split-Path -Parent $exe) -Force

$posReport = "$outDir\positive.txt"
$negReport = "$outDir\negative.txt"

Write-Output "=== 1/2 positive case (must PASS) ==="
$r1 = cmd /c "set PATH=$bridge;%PATH% && `"$exe`" case cases\notepad_type.txt `"$posReport`" 2>&1"
$r1 | Select-Object -Last 3 | ForEach-Object { Write-Output ("  " + $_) }
if (-not (Test-Path $posReport)) { Write-Output "GATE_FAIL case: positive report not written"; exit 1 }
$p = Get-Content -LiteralPath $posReport -Raw
if ($p -notmatch "passed=2 failed=0 uncertain=0") {
  Write-Output "GATE_FAIL case: positive case did not fully pass"
  exit 1
}

Write-Output "=== 2/2 negative control (must FAIL) ==="
$r2 = cmd /c "set PATH=$bridge;%PATH% && `"$exe`" case cases\notepad_negative.txt `"$negReport`" 2>&1"
$r2 | Select-Object -Last 3 | ForEach-Object { Write-Output ("  " + $_) }
if (-not (Test-Path $negReport)) { Write-Output "GATE_FAIL case: negative report not written"; exit 1 }
$n = Get-Content -LiteralPath $negReport -Raw
if ($n -notmatch "failed=1") {
  Write-Output "GATE_FAIL case: negative control did not fail (assertions may not be wired)"
  exit 1
}
if ($n -notmatch "FAIL") {
  Write-Output "GATE_FAIL case: negative report has no FAIL marker"
  exit 1
}

Write-Output "GATE_PASS case: positive 2/2 PASS, negative control FAIL as expected"
exit 0
