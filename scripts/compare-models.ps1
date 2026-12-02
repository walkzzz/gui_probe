# Explore model comparison (Sprint 1 D6).
#
# Runs explore twice (each run launches its own Notepad instance), then diffs the
# two wire files line by line:
#   identical -> exit 0, prints MODEL_STABLE
#   different -> exit 1, prints the differing rows
#
# Messages are ASCII on purpose: Windows PowerShell 5.1 reads BOM-less UTF-8
# scripts as ANSI and would mangle Chinese literals.

param(
  [string]$OutDir = "draft/_p1/compare"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$exe = "_build/native/debug/build/cli/cli.exe"
if (-not (Test-Path $exe)) { throw "missing $exe ; run scripts/moon-build.ps1 first" }

New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$a = Join-Path $OutDir "run_a.txt"
$b = Join-Path $OutDir "run_b.txt"

$env:PATH = "$root\native\uia_bridge\target\debug;$env:PATH"

& $exe explore $a 2>&1 | Select-Object -Last 4
if ($LASTEXITCODE -ne 0) { throw "first explore failed (exit $LASTEXITCODE)" }

& $exe explore $b 2>&1 | Select-Object -Last 4
if ($LASTEXITCODE -ne 0) { throw "second explore failed (exit $LASTEXITCODE)" }

$la = (Get-Content $a).Count
$lb = (Get-Content $b).Count
$diff = Compare-Object (Get-Content $a) (Get-Content $b) -SyncWindow 0

if ($null -eq $diff) {
  Write-Output "MODEL_STABLE lines=$la nodes=$($la - 1)"
  exit 0
}

Write-Output "MODEL_DIFF lines_a=$la lines_b=$lb diff_rows=$($diff.Count)"
$diff | Select-Object -First 20 | ForEach-Object {
  $side = if ($_.SideIndicator -eq "<=") { "A" } else { "B" }
  Write-Output ("  [{0}] {1}" -f $side, $_.InputObject)
}
exit 1
