# Replay acceptance: record a real explore, replay it, and require the wire to be
# byte-identical. This is the end-to-end proof that recording/replay preserves
# behaviour, which the unit tests can only prove on a fake bridge.
#
# Usage: scripts/replay-accept.ps1
# Exit: 0 pass, 1 fail. Artifacts land in draft/_replay/.

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
. "$PSScriptRoot/_sut.ps1"
$null = Clear-NotepadState

$bridge = "$root\native\uia_bridge\target\debug"
$exe = "$root\_build\native\debug\build\cli\cli.exe"
$outDir = "$root\draft\_replay"
New-Item -ItemType Directory -Force -Path $outDir | Out-Null

if (-not (Test-Path "$bridge\uia_bridge.dll")) {
  Write-Output "GATE_FAIL replay: missing uia_bridge.dll (run scripts/moon-build.ps1 first)"
  exit 1
}
if (-not (Test-Path $exe)) {
  Write-Output "GATE_FAIL replay: missing cli.exe (run scripts/moon-build.ps1 first)"
  exit 1
}
# the exe loads the bridge DLL from PATH or from its own directory
Copy-Item "$bridge\uia_bridge.dll" -Destination (Split-Path -Parent $exe) -Force

$record = "$outDir\record.jsonl"
$live = "$outDir\live.txt"
$replay = "$outDir\replay.txt"

Write-Output "=== 1/3 record (real notepad) ==="
$r1 = cmd /c "set PATH=$bridge;%PATH% && `"$exe`" explore `"$live`" 400 `"$record`" 2>&1"
$r1 | Select-Object -Last 5 | ForEach-Object { Write-Output ("  " + $_) }
if (-not (Test-Path $record)) { Write-Output "GATE_FAIL replay: no record written"; exit 1 }
$lines = (Get-Content -LiteralPath $record | Where-Object { $_.Trim().Length -gt 0 }).Count
if ($lines -lt 8) { Write-Output ("GATE_FAIL replay: record too short ({0} lines)" -f $lines); exit 1 }

Write-Output "=== 2/3 replay (no notepad) ==="
$r2 = cmd /c "set PATH=$bridge;%Path% && `"$exe`" replay `"$record`" `"$replay`" 2>&1"
$r2 | Select-Object -Last 5 | ForEach-Object { Write-Output ("  " + $_) }
if (-not ($r2 -match "REPLAY_OK")) {
  Write-Output "GATE_FAIL replay: driver did not report REPLAY_OK"
  exit 1
}

Write-Output "=== 3/3 compare wire ==="
$a = Get-Content -LiteralPath $live -Raw
$b = Get-Content -LiteralPath $replay -Raw
if ($a -ne $b) {
  Write-Output ("GATE_FAIL replay: wire differs (live {0} bytes, replay {1} bytes)" -f $a.Length, $b.Length)
  exit 1
}

Write-Output ("GATE_PASS replay: {0} recorded calls, wire identical ({1} bytes)" -f $lines, $a.Length)
exit 0
