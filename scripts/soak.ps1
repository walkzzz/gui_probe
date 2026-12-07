# P8 长时稳定性：把常驻的桌面后端压一轮，量它的内存与句柄有没有一路往上爬。
#
# 为什么量后端：cli 每次调用都是独立进程，跑完就退，泄漏只会体现在常驻进程里；
# 桌面后端（Node）与 MCP 服务是唯一"活得久"的东西，也是请求进来时创建子进程的那一层。
#
# Usage: scripts/soak.ps1 [-Cycles 40] [-Port 0]
# 输出末行 GATE_PASS soak 或 GATE_FAIL soak；退出码即结论。

param(
  [int]$Cycles = 40,
  [int]$Port = 0
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$exe = "$root\_build\native\debug\build\cli\cli.exe"
if (-not (Test-Path $exe)) {
  Write-Output "GATE_FAIL soak: missing cli.exe"
  exit 1
}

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
if ($Port -eq 0) {
  $Port = Find-FreePort 7450 7480
  if ($Port -eq 0) { Write-Output "GATE_FAIL soak: no free port in 7450-7480"; exit 1 }
}

$token = "soak-token"
$base = "http://127.0.0.1:$Port"
$env:GP_PORT = "$Port"
$env:GP_TOKEN = $token

New-Item -ItemType Directory -Force -Path "$root\draft\soak" | Out-Null
$proc = Start-Process -FilePath "node" `
  -ArgumentList "desktop/server.mjs" `
  -WorkingDirectory $root `
  -PassThru `
  -RedirectStandardOutput "$root\draft\soak\server.out" `
  -RedirectStandardError "$root\draft\soak\server.err"

$hd = @{ "x-gp-token" = $token; "Origin" = $base }
$launchedPid = 0
. "$PSScriptRoot/_sut.ps1"
$null = Clear-NotepadState
$sutBase = Get-SutSnapshot

function Stop-Soak {
  if ($proc -and -not $proc.HasExited) { Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue }
  # 按基线兜：Stop-Process 是强杀，后端的退出钩子不会执行，窗口得在 PowerShell 侧收。
  $lost = @(Clear-SutLeftover $sutBase)
  if ($lost.Count -gt 0) { Write-Output ("  warning: 残留 " + (Format-SutList $lost)) }
  $launchedPid = 0
}

try {
  $up = $false
  for ($i = 0; $i -lt 40; $i++) {
    try {
      $h = Invoke-WebRequest "$base/api/health" -TimeoutSec 2 -SkipHttpErrorCheck
      if ($h.StatusCode -eq 200) { $up = $true; break }
    } catch { }
    Start-Sleep -Milliseconds 250
  }
  if (-not $up) { Write-Output "GATE_FAIL soak: backend did not start"; exit 1 }

  $launch = Invoke-RestMethod -Method Post -Uri "$base/api/launch" -Headers $hd -ContentType "application/json" -Body "{}" -TimeoutSec 40
  $launchedPid = [int]$launch.pid
  if (-not $launchedPid) { Write-Output "GATE_FAIL soak: launch returned no pid"; exit 1 }

  $rss = @()
  $handles = @()
  $slowest = 0
  for ($c = 1; $c -le $Cycles; $c++) {
    $t0 = Get-Date
    Invoke-RestMethod -Method Post -Uri "$base/api/capture" -Headers $hd -ContentType "application/json" -Body "{}" -TimeoutSec 30 | Out-Null
    $text = "soak $c"
    Invoke-RestMethod -Method Post -Uri "$base/api/type" -Headers $hd -ContentType "application/json" -Body (@{ text = $text } | ConvertTo-Json -Compress) -TimeoutSec 30 | Out-Null
    Invoke-RestMethod -Method Post -Uri "$base/api/capture" -Headers $hd -ContentType "application/json" -Body "{}" -TimeoutSec 30 | Out-Null
    Invoke-RestMethod -Method Post -Uri "$base/api/diff" -Headers $hd -ContentType "application/json" -Body "{}" -TimeoutSec 30 | Out-Null
    $ms = [int]((Get-Date) - $t0).TotalMilliseconds
    if ($ms -gt $slowest) { $slowest = $ms }

    $proc.Refresh()
    $rss += [double]$proc.WorkingSet64 / 1MB
    $handles += [int]$proc.HandleCount
    if ($c % 10 -eq 0) {
      Write-Output ("  cycle {0}/{1} rss={2:N1}MB handles={3} last={4}ms" -f $c, $Cycles, $rss[-1], $handles[-1], $ms)
    }
  }

  # 跳过前 5 个循环的预热（JIT/GC），拿中段与末段比，避免把正常波动当泄漏
  $warm = 5
  $headN = [Math]::Min(5, [Math]::Max(1, $Cycles - $warm - 5))
  $baseRss = ($rss[$warm..($warm + $headN - 1)] | Measure-Object -Average).Average
  $endRss = ($rss[($rss.Count - 5)..($rss.Count - 1)] | Measure-Object -Average).Average
  $baseH = ($handles[$warm..($warm + $headN - 1)] | Measure-Object -Average).Average
  $endH = ($handles[($handles.Count - 5)..($handles.Count - 1)] | Measure-Object -Average).Average

  $rssGrowth = if ($baseRss -gt 0) { ($endRss - $baseRss) / $baseRss * 100 } else { 0 }
  $hDelta = $endH - $baseH

  Write-Output ("  rss {0:N1}MB -> {1:N1}MB ({2:N1}%)" -f $baseRss, $endRss, $rssGrowth)
  Write-Output ("  handles {0:N1} -> {1:N1} (delta {2:N0})" -f $baseH, $endH, $hDelta)
  Write-Output ("  slowest cycle {0}ms" -f $slowest)

  $ok = ($rssGrowth -lt 5) -and ([Math]::Abs($hDelta) -le 15)
  # 收尾后确认没有留下实例：判据是基线排除（不认 launch 返回的 pid），
  # 因为记事本是启动器 + 真窗口两段式，pid 对不上是常态而不是异常。
  $lost = @(Clear-SutLeftover $sutBase)
  if ($lost.Count -gt 0) { Write-Output ("GATE_FAIL soak: SUT leftover " + (Format-SutList $lost)); $ok = $false }
  $launchedPid = 0

  if (-not $ok) {
    Write-Output "GATE_FAIL soak: growth over budget (rss<5%, |handles|<=15)"
    exit 1
  }
  Write-Output ("GATE_PASS soak: {0} cycles rss {1:N1}MB->{2:N1}MB ({3:N1}%) handles delta {4:N0} slowest {5}ms" -f $Cycles, $baseRss, $endRss, $rssGrowth, $hDelta, $slowest)
}
finally {
  Stop-Soak
}
exit 0
