# Baseline coverage acceptance: parse the annotated baseline, sample a clean
# notepad tab, and require >= 80% of annotated locators to hit. Desktop-only.
#
# Usage: scripts/cover-accept.ps1
# Exit: 0 pass, 1 fail.

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$bridge = "$root\native\uia_bridge\target\debug"
$exe = "$root\_build\native\debug\build\cli\cli.exe"
$baseline = "$root\tests\samples\notepad_screens.md"
$outDir = "$root\draft\_cover"
New-Item -ItemType Directory -Force -Path $outDir | Out-Null

if (-not (Test-Path "$bridge\uia_bridge.dll")) {
  Write-Output "GATE_FAIL cover: missing uia_bridge.dll (run scripts/moon-build.ps1 first)"
  exit 1
}
if (-not (Test-Path $exe)) {
  Write-Output "GATE_FAIL cover: missing cli.exe (run scripts/moon-build.ps1 first)"
  exit 1
}
Copy-Item "$bridge\uia_bridge.dll" -Destination (Split-Path -Parent $exe) -Force

$report = "$outDir\cover.txt"
$snap = "$outDir\snapshot.txt"
$r = cmd /c "set PATH=$bridge;%PATH% && `"$exe`" cover `"$baseline`" `"$report`" `"$snap`" 2>&1"
$line = ($r | Select-String -Pattern "cover items=" | Select-Object -Last 1)
if (-not $line) { Write-Output "GATE_FAIL cover: no cover line"; exit 1 }
$line.ToString() | Write-Output

if ($line -notmatch "items=(\d+)\s+hit=(\d+)\s+missed=(\d+)\s+coverage=(\d+\.\d)%") {
  Write-Output "GATE_FAIL cover: cover line not parseable"
  exit 1
}
$items = [int]$Matches[1]
$hit = [int]$Matches[2]
$missed = [int]$Matches[3]
$pct = [double]$Matches[4]

# 解析本身要站得住：条目太少说明 md 解析静默失败了
if ($items -lt 15) {
  Write-Output ("GATE_FAIL cover: only {0} items parsed from baseline" -f $items)
  exit 1
}
if ($pct -lt 80.0) {
  Write-Output ("GATE_FAIL cover: {0}% < 80% ({1}/{2})" -f $pct, $hit, $items)
  exit 1
}

Write-Output ("GATE_PASS cover: {0}/{1} annotated locators hit ({2:F1}%), missed={3}" -f $hit, $items, $pct, $missed)
exit 0
