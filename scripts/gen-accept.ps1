# Generator acceptance: gen a skeleton from a real notepad snapshot, then prove
# the skeleton is executable by running it as a case. A generator whose output
# cannot run is just text. Desktop-only.
#
# Usage: scripts/gen-accept.ps1
# Exit: 0 pass, 1 fail. Artifacts land in draft/_gen/.

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
. "$PSScriptRoot/_sut.ps1"
$null = Clear-NotepadState

$bridge = "$root\native\uia_bridge\target\debug"
$exe = "$root\_build\native\debug\build\cli\cli.exe"
$outDir = "$root\draft\_gen"
New-Item -ItemType Directory -Force -Path $outDir | Out-Null

if (-not (Test-Path "$bridge\uia_bridge.dll")) {
  Write-Output "GATE_FAIL gen: missing uia_bridge.dll (run scripts/moon-build.ps1 first)"
  exit 1
}
if (-not (Test-Path $exe)) {
  Write-Output "GATE_FAIL gen: missing cli.exe (run scripts/moon-build.ps1 first)"
  exit 1
}
Copy-Item "$bridge\uia_bridge.dll" -Destination (Split-Path -Parent $exe) -Force

$caseFile = "$outDir\skeleton.txt"
$snapFile = "$outDir\snapshot.txt"
$report = "$outDir\report.txt"

Write-Output "=== 1/2 gen (must be 100% snapshot coverage) ==="
$r1 = cmd /c "set PATH=$bridge;%PATH% && `"$exe`" gen `"$caseFile`" `"$snapFile`" 2>&1"
$r1 | Select-String -Pattern "gen nodes=" | ForEach-Object { Write-Output ("  " + $_) }
$stats = ($r1 | Select-String -Pattern "gen nodes=" | Select-Object -First 1).ToString()
if (-not $stats) { Write-Output "GATE_FAIL gen: no stats line"; exit 1 }
if ($stats -notmatch "coverage=100%") {
  Write-Output "GATE_FAIL gen: snapshot coverage is not 100%"
  exit 1
}
if (-not ($r1 | Select-String -Pattern "自检: 解析通过")) {
  # 编码可能因控制台代码页变化，退回检查文件本身可被 case 解析
  Write-Output "  (self-check marker not readable, relying on the run below)"
}

Write-Output "=== 2/2 run the skeleton as a case (must PASS) ==="
$r2 = cmd /c "set PATH=$bridge;%PATH% && `"$exe`" case `"$caseFile`" `"$report`" 2>&1"
$r2 | Select-Object -Last 2 | ForEach-Object { Write-Output ("  " + $_) }
if (-not (Test-Path $report)) { Write-Output "GATE_FAIL gen: report not written"; exit 1 }
$body = Get-Content -LiteralPath $report -Raw
if ($body -notmatch "failed=0 uncertain=0") {
  Write-Output "GATE_FAIL gen: generated skeleton did not run clean"
  exit 1
}
if ($body -notmatch "passed=[1-9]") {
  Write-Output "GATE_FAIL gen: generated skeleton has no passed step"
  exit 1
}

$passed = [regex]::Match($body, "passed=(\d+)").Groups[1].Value
Write-Output ("GATE_PASS gen: {0}, skeleton ran {1} steps clean" -f ($stats -replace "gen ", ""), $passed)
exit 0
