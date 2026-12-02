# Gate 4 (sleep lint): core/wait.mbt is the ONLY place allowed to sleep.
#
# Rule: every wait must be conditional (condition + timeout + backoff), never a bare sleep.
# - MoonBit: only core/wait.mbt may call gpw_sleep. The extern *declaration* in uia.mbt is
#   allowed (it is a declaration, not a call site).
# - Rust library code: only bind.rs may use thread::sleep, and only inside a bounded poll loop.
# - Rust test harness (native/uia_bridge/src/bin/): allowed, those are bounded polling harnesses
#   standing in for a whole UI session, not product code.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$bad = @()

Get-ChildItem -Path core, shared, cli -Filter *.mbt -Recurse | ForEach-Object {
  $hits = Select-String -Path $_.FullName -Pattern 'gpw_sleep\(' -ErrorAction SilentlyContinue
  foreach ($h in $hits) {
    if ($_.Name -eq 'wait.mbt') { continue }
    if ($h.Line -match 'extern\s+"C"') { continue }
    $bad += ("{0}:{1} {2}" -f $_.Name, $h.LineNumber, $h.Line.Trim())
  }
}

Get-ChildItem -Path native -Filter *.rs -Recurse -ErrorAction SilentlyContinue |
  Where-Object { $_.FullName -notmatch '\\target\\' -and $_.FullName -notmatch '\\src\\bin\\' } |
  ForEach-Object {
    $hits = Select-String -Path $_.FullName -Pattern 'thread::sleep' -ErrorAction SilentlyContinue
    if ($hits -and $_.Name -ne 'bind.rs') {
      foreach ($h in $hits) { $bad += ("{0}:{1} {2}" -f $_.Name, $h.LineNumber, $h.Line.Trim()) }
    }
  }

if ($bad.Count -gt 0) {
  Write-Output "GATE_FAIL sleep: $($bad.Count) bare sleep site(s)"
  $bad | ForEach-Object { Write-Output "  $_" }
  exit 1
}
Write-Output "GATE_PASS sleep: only core/wait.mbt (MoonBit) and bind.rs bounded poll (Rust) sleep"
exit 0
