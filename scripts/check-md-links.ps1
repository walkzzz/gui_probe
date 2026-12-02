# Gate 5: markdown links. Relative links in docs/*.md and README.md must resolve.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$files = @("README.md") + (Get-ChildItem docs -Filter *.md -ErrorAction SilentlyContinue | ForEach-Object { "docs/" + $_.Name })
$bad = @()
$checked = 0

foreach ($f in $files) {
  if (-not (Test-Path $f)) { continue }
  $idxs = (Get-Content $f)
  $ln = 0
  foreach ($line in $idxs) {
    $ln++
    foreach ($m in [regex]::Matches($line, '\]\(([^)]+)\)')) {
      $target = $m.Groups[1].Value
      if ($target -match '^(http|https|mailto|#|mem:)') { continue }
      $target = ($target -split '#')[0]
      if (-not $target) { continue }
      $checked++
      $dir = Split-Path $f
      if (-not $dir) { $dir = "." }
      $p = [System.IO.Path]::GetFullPath((Join-Path $dir $target))
      if (-not (Test-Path $p)) {
        $bad += ("{0}:{1} -> {2}" -f $f, $ln, $target)
      }
    }
  }
}

if ($bad.Count -gt 0) {
  Write-Output "GATE_FAIL md-links: $($bad.Count) broken of $checked checked"
  $bad | ForEach-Object { Write-Output "  $_" }
  exit 1
}
Write-Output "GATE_PASS md-links: $checked relative link(s) resolve"
exit 0
