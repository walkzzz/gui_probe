# Gate 7: bridge discipline. Native bridge symbols (gp_* / gpw_*) may only appear in
# the files that are allowed to own them:
#   core/uia.mbt     -- extern declarations (the single source of the ABI)
#   core/bridge.mbt  -- Bridge::real(), the only place the logic layer forwards to
#   core/replay.mbt  -- recording wrapper (transparent pass-through)
#   core/wait.mbt    -- WaitClock::real() is the single sleep/tick affordance
# Anywhere else means someone bypassed the seam, and the injectable-fake design
# silently stops covering that code.
#
# Usage: scripts/check-bridge.ps1

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$allowed = @(
  "core/uia.mbt",
  "core/bridge.mbt",
  "core/replay.mbt",
  "core/wait.mbt"
)

$scanDirs = @("core", "cli", "shared")
$files = @()
foreach ($d in $scanDirs) {
  $p = Join-Path $root $d
  if (Test-Path $p) {
    $files += Get-ChildItem -Path $p -Filter *.mbt -File
  }
}

$violations = @()
foreach ($f in $files) {
  $rel = $f.FullName.Substring($root.Length + 1).Replace("\", "/")
  if ($allowed -contains $rel) { continue }
  $n = 0
  foreach ($line in Get-Content -LiteralPath $f.FullName) {
    $n = $n + 1
    # extern declarations and comments that merely mention the symbol are not calls
    if ($line -match '^\s*extern\s+"C"') { continue }
    if ($line -match '^\s*//') { continue }
    # error strings carry labels like "gp_tree" for readability; only a call counts,
    # so strip string literals first and then require symbol + "(".
    $stripped = $line -replace '"[^"]*"', '""'
    if ($stripped -match '\bgpw?_[A-Za-z_0-9]+\s*\(') {
      $violations += ("{0}:{1}  {2}" -f $rel, $n, $line.Trim())
    }
  }
}

if ($violations.Count -gt 0) {
  Write-Output ("GATE_FAIL bridge: {0} direct bridge call(s) outside the seam" -f $violations.Count)
  $violations | Select-Object -First 10 | ForEach-Object { Write-Output ("  " + $_) }
  Write-Output "  allowed owners: core/uia.mbt, core/bridge.mbt, core/replay.mbt, core/wait.mbt"
  exit 1
}

Write-Output ("GATE_PASS bridge: {0} file(s) scanned, no bypass" -f $files.Count)
exit 0
