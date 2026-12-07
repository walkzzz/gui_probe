# 桌面端验收（P6）：先验后端的安全与功能，再验面板真能点。
#
# 分两段：
#   1) HTTP：health / 401 / 403 / launch / capture / type / capture / diff / audit
#   2) UI：Playwright 点「启动记事本 → 采集 → 写入 → 再采集 → 对比」
# 桌面专用（真开记事本）。
#
# Usage: scripts/desktop-accept.ps1

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$exe = "$root\_build\native\debug\build\cli\cli.exe"
$bridge = "$root\native\uia_bridge\target\debug"
$logs = "$root\logs"
$audit = "$logs\desktop-audit.jsonl"
# 端口不写死：Windows 动态端口保留区变化会让 listen 直接 EACCES。
function Find-FreePort([int]$from, [int]$to) {
  for ($p = $from; $p -le $to; $p++) {
    try {
      $l = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $p)
      $l.Start()
      $l.Stop()
      return $p
    } catch { }
  }
  return 0
}
$port = Find-FreePort 7410 7435
if ($port -eq 0) {
  Write-Output "GATE_FAIL desktop: no free port in 7410-7435"
  exit 1
}
$token = "gate-test-token"
$base = "http://127.0.0.1:$port"

if (-not (Test-Path $exe)) {
  Write-Output "GATE_FAIL desktop: missing cli.exe (run scripts/moon-build.ps1 first)"
  exit 1
}
if (-not (Test-Path "$bridge\uia_bridge.dll")) {
  Write-Output "GATE_FAIL desktop: missing uia_bridge.dll (run scripts/moon-build.ps1 first)"
  exit 1
}
New-Item -ItemType Directory -Force -Path $logs | Out-Null
New-Item -ItemType Directory -Force -Path "$root\draft\desktop" | Out-Null
Set-Content -LiteralPath $audit -Value "" -Encoding utf8NoBOM
. "$PSScriptRoot/_sut.ps1"
$null = Clear-NotepadState
$sutBase = Get-SutSnapshot

$env:GP_PORT = "$port"
$env:GP_TOKEN = $token
$proc = Start-Process -FilePath "node" `
  -ArgumentList "desktop/server.mjs" `
  -WorkingDirectory $root `
  -PassThru `
  -RedirectStandardOutput "$root\draft\desk_server.out" `
  -RedirectStandardError "$root\draft\desk_server.err"

function Stop-Server {
  if ($proc -and -not $proc.HasExited) {
    Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
  }
  # Windows 上 Stop-Process 是 TerminateProcess，后端的 exit 钩子跑不到，窗口会留下。
  # 所以在 PowerShell 这侧按基线兜一层——这才是硬保障。
  $lost = @(Clear-SutLeftover $sutBase)
  if ($lost.Count -gt 0) { Write-Output ("  warning: 后端退出后仍有实例 " + (Format-SutList $lost)) }
}

try {
  Write-Output "=== 1/2 backend HTTP ==="
  $up = $false
  for ($i = 0; $i -lt 40; $i++) {
    try {
      $h = Invoke-WebRequest "$base/api/health" -TimeoutSec 2 -SkipHttpErrorCheck
      if ($h.StatusCode -eq 200) { $up = $true; break }
    } catch { }
    Start-Sleep -Milliseconds 250
  }
  if (-not $up) {
    Write-Output "GATE_FAIL desktop: backend did not start"
    exit 1
  }
  $health = $h.Content | ConvertFrom-Json
  Write-Output ("  health ok={0} version={1}" -f $health.ok, $health.version)

  $okHeaders = @{ "x-gp-token" = $token; "Origin" = $base }
  $body = "{}"

  $r = Invoke-WebRequest -Method Post -Uri "$base/api/capture" -Headers $okHeaders -ContentType "application/json" -Body $body -SkipHttpErrorCheck
  if ($r.StatusCode -ne 400) { Write-Output ("GATE_FAIL desktop: capture before launch = {0}, want 400" -f $r.StatusCode); exit 1 }
  Write-Output "  capture-before-launch -> 400"

  $r = Invoke-WebRequest -Method Post -Uri "$base/api/launch" -Headers @{ "x-gp-token" = $token; "Origin" = "http://evil.example" } -ContentType "application/json" -Body $body -SkipHttpErrorCheck
  if ($r.StatusCode -ne 403) { Write-Output ("GATE_FAIL desktop: bad origin = {0}, want 403" -f $r.StatusCode); exit 1 }
  Write-Output "  bad-origin -> 403"

  $r = Invoke-WebRequest -Method Post -Uri "$base/api/launch" -Headers @{ "x-gp-token" = "wrong"; "Origin" = $base } -ContentType "application/json" -Body $body -SkipHttpErrorCheck
  if ($r.StatusCode -ne 401) { Write-Output ("GATE_FAIL desktop: bad token = {0}, want 401" -f $r.StatusCode); exit 1 }
  Write-Output "  bad-token -> 401"

  $launch = Invoke-RestMethod -Method Post -Uri "$base/api/launch" -Headers $okHeaders -ContentType "application/json" -Body $body -TimeoutSec 40
  if (-not $launch.pid) { Write-Output "GATE_FAIL desktop: launch returned no pid"; exit 1 }
  Write-Output ("  launch -> pid={0}" -f $launch.pid)

  $c1 = Invoke-RestMethod -Method Post -Uri "$base/api/capture" -Headers $okHeaders -ContentType "application/json" -Body $body -TimeoutSec 40
  if (-not $c1.model -or $c1.model -notmatch "Document") {
    Write-Output "GATE_FAIL desktop: first capture has no Document"
    exit 1
  }
  Write-Output ("  capture #1 -> nodes={0}" -f $c1.nodes)

  $t = Invoke-RestMethod -Method Post -Uri "$base/api/type" -Headers $okHeaders -ContentType "application/json" -Body '{"text":"desk gate text"}' -TimeoutSec 40
  if (-not $t.ok) { Write-Output ("GATE_FAIL desktop: type failed: {0}" -f $t.out); exit 1 }
  Write-Output "  type -> ok"

  Start-Sleep -Milliseconds 400
  $c2 = Invoke-RestMethod -Method Post -Uri "$base/api/capture" -Headers $okHeaders -ContentType "application/json" -Body $body -TimeoutSec 40
  Write-Output ("  capture #2 -> nodes={0}" -f $c2.nodes)

  $d = Invoke-RestMethod -Method Post -Uri "$base/api/diff" -Headers $okHeaders -ContentType "application/json" -Body $body -TimeoutSec 40
  if ($d.wire -notmatch "diff nodes=" -or $d.wire -notmatch "added=") {
    Write-Output "GATE_FAIL desktop: diff wire malformed"
    exit 1
  }
  Write-Output ("  diff -> {0}" -f ($d.wire -split "`n")[0])

  $lines = @(Get-Content -LiteralPath $audit -ErrorAction SilentlyContinue).Count
  if ($lines -lt 8) {
    Write-Output ("GATE_FAIL desktop: audit has only {0} lines" -f $lines)
    exit 1
  }
  Write-Output ("  audit -> {0} lines" -f $lines)
}
finally {
  Stop-Server
}

Write-Output "=== 2/2 panel UI (Playwright) ==="
Push-Location "$root\tests\site"
try {
  $out = & npx playwright test -c desktop.config.mjs 2>&1
  $out | Select-Object -Last 4 | ForEach-Object { Write-Output ("  " + $_) }
  if ($LASTEXITCODE -ne 0) {
    Write-Output "GATE_FAIL desktop: panel UI test failed"
    exit 1
  }
  if (($out -join "`n") -notmatch "passed") {
    Write-Output "GATE_FAIL desktop: no passed summary"
    exit 1
  }
}
finally {
  Pop-Location
  # Playwright 的 webServer 是被它自己强杀的，后端的退出钩子跑不到，面板点"启动"开的记事本
  # 就会留在桌面上。收尾在 PowerShell 这侧按基线兜（_sut.ps1 是唯一判据）。
$null = Clear-NotepadState
  [void](Clear-SutLeftover $sutBase)
}

$left = @(Get-SutLeftover $sutBase)
if ($left.Count -gt 0) {
  $names = Format-SutList $left
  [void](Clear-SutLeftover $sutBase)
  Write-Output "GATE_FAIL desktop: leftover $names"
  exit 1
}

Write-Output "GATE_PASS desktop: HTTP security + capture/diff + panel click-through leftover=0"
exit 0
