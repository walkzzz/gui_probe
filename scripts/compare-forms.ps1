# P9 多形态一致：同一场景走 CLI / 桌面 / MCP 三条路，归一化后比对身份键 diff。
#
# 场景（cases/p9_forms.txt）：开一个干净标签页 → 写 "p9 form" → 看 set 那一步的 diff。
# 三形态的起点必须一致，否则比的是"起点不同"，不是"实现不同"。
#
# Usage: scripts/compare-forms.ps1

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$exe = "$root\_build\native\debug\build\cli\cli.exe"
$case = "$root\cases\p9_forms.txt"
# 端口不能写死：Windows 的动态端口保留区会变，写死会偶发 EACCES（listen 被系统拒绝）。
# 先真绑一次看能不能用，能绑才拿来起桌面后端。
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
$port = Find-FreePort 7421 7440
if ($port -eq 0) {
  Write-Output "GATE_FAIL forms: no free port in 7421-7440"
  exit 1
}
$token = "p9-forms-token"
$base = "http://127.0.0.1:$port"

if (-not (Test-Path $exe)) {
  Write-Output "GATE_FAIL forms: missing cli.exe"
  exit 1
}
New-Item -ItemType Directory -Force -Path "$root\draft\p9" | Out-Null
. "$PSScriptRoot/_sut.ps1"
$null = Clear-NotepadState
$sutBase = Get-SutSnapshot

function Get-Triple([string]$text) {
  if ($text -match "added=(\d+) removed=(\d+) changed=(\d+)") {
    return @([int]$Matches[1], [int]$Matches[2], [int]$Matches[3])
  }
  return $null
}

# ---- 1) CLI ----
$report = "$root\draft\p9\cli_report.txt"
$out = cmd /c "`"$exe`" case `"$case`" `"$report`" 2>&1"
$line = ($out | Select-String -Pattern "case 结果: PASS")
if (-not $line) {
  Write-Output "GATE_FAIL forms: CLI case did not PASS"
  ($out | Select-Object -Last 3) | ForEach-Object { Write-Output ("  " + $_) }
  exit 1
}
$body = Get-Content -LiteralPath $report -Raw
# 第 3 步是 set：前两步是开标签页与等稳
if ($body -notmatch "3\. set .* diff=\+(\d+)/-(\d+)/~(\d+)") {
  Write-Output "GATE_FAIL forms: CLI report has no set-step diff"
  exit 1
}
$cliTriple = @([int]$Matches[1], [int]$Matches[2], [int]$Matches[3])
Write-Output ("  cli     added={0} removed={1} changed={2}" -f $cliTriple[0], $cliTriple[1], $cliTriple[2])

# ---- 2) 桌面 ----
$env:GP_PORT = "$port"
$env:GP_TOKEN = $token
$proc = Start-Process -FilePath "node" `
  -ArgumentList "desktop/server.mjs" `
  -WorkingDirectory $root `
  -PassThru `
  -RedirectStandardOutput "$root\draft\p9\desk.out" `
  -RedirectStandardError "$root\draft\p9\desk.err"

function Stop-Desk {
  if ($proc -and -not $proc.HasExited) { Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue }
  # 后端是被强杀的，它自己的退出钩子跑不到；窗口在这里按基线收。
  [void](Clear-SutLeftover $sutBase)
}

$deskTriple = $null
try {
  $up = $false
  for ($i = 0; $i -lt 40; $i++) {
    try {
      $h = Invoke-WebRequest "$base/api/health" -TimeoutSec 2 -SkipHttpErrorCheck
      if ($h.StatusCode -eq 200) { $up = $true; break }
    } catch { }
    Start-Sleep -Milliseconds 250
  }
  if (-not $up) { Write-Output "GATE_FAIL forms: desktop backend did not start"; exit 1 }

  $hd = @{ "x-gp-token" = $token; "Origin" = $base }
  $j = @{ "content-type" = "application/json" }
  $payload = "{}"

  $launch = Invoke-RestMethod -Method Post -Uri "$base/api/launch" -Headers $hd -ContentType "application/json" -Body $payload -TimeoutSec 40
  Invoke-RestMethod -Method Post -Uri "$base/api/click" -Headers $hd -ContentType "application/json" -Body '{"automation_id":"AddButton"}' -TimeoutSec 40 | Out-Null
  Invoke-RestMethod -Method Post -Uri "$base/api/capture" -Headers $hd -ContentType "application/json" -Body $payload -TimeoutSec 40 | Out-Null
  Invoke-RestMethod -Method Post -Uri "$base/api/type" -Headers $hd -ContentType "application/json" -Body '{"text":"p9 form"}' -TimeoutSec 40 | Out-Null
  Start-Sleep -Milliseconds 400
  Invoke-RestMethod -Method Post -Uri "$base/api/capture" -Headers $hd -ContentType "application/json" -Body $payload -TimeoutSec 40 | Out-Null
  $diff = Invoke-RestMethod -Method Post -Uri "$base/api/diff" -Headers $hd -ContentType "application/json" -Body $payload -TimeoutSec 40
  $deskTriple = Get-Triple($diff.wire)
  if (-not $deskTriple) { Write-Output "GATE_FAIL forms: desktop diff not parseable"; exit 1 }
  Write-Output ("  desktop added={0} removed={1} changed={2}" -f $deskTriple[0], $deskTriple[1], $deskTriple[2])
}
finally {
  Stop-Desk
}

# ---- 3) MCP ----
$mcpOut = node "$root\mcp\form.mjs" 2>&1
$mline = ($mcpOut | Select-String -Pattern "FORM mcp nodes=")
if (-not $mline) {
  Write-Output "GATE_FAIL forms: MCP form produced no line"
  exit 1
}
$mcpTriple = Get-Triple($mline.ToString())
if (-not $mcpTriple) { Write-Output "GATE_FAIL forms: MCP line not parseable"; exit 1 }
Write-Output ("  mcp     added={0} removed={1} changed={2}" -f $mcpTriple[0], $mcpTriple[1], $mcpTriple[2])

# ---- 比对 ----
if (($cliTriple -join "/") -ne ($deskTriple -join "/") -or ($cliTriple -join "/") -ne ($mcpTriple -join "/")) {
  Write-Output ("GATE_FAIL forms: mismatch cli={0} desktop={1} mcp={2}" -f ($cliTriple -join "/"), ($deskTriple -join "/"), ($mcpTriple -join "/"))
  exit 1
}

# 三形态各开过一次实例：形状一致还不够，实例也得都关掉。
$left = @(Get-SutLeftover $sutBase)
if ($left.Count -gt 0) {
  $names = Format-SutList $left
  [void](Clear-SutLeftover $sutBase)
  Write-Output "GATE_FAIL forms: leftover $names"
  exit 1
}

Write-Output ("GATE_PASS forms: cli == desktop == mcp (+{0}/-{1}/~{2}) leftover=0" -f $cliTriple[0], $cliTriple[1], $cliTriple[2])
exit 0
