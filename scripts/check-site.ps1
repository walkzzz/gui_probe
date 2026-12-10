# Gate: site —— 质量看板页面的真实浏览器验收（Playwright）。
#
# 为什么它是门禁而不是"顺手脚本"：看板是质量证据的展示层。页面对不上快照，
# 等于证据在骗人；这种错只有真开一次浏览器才看得见。
#
# 前置：node / npm。缺了就红，不静默跳过——"跳过了但说跑过"比失败更坏。
# 浏览器：缓存没有时拉一次 chromium（约 130MB，之后命中缓存，秒过）。
# 线上用例（SITE_URL）默认不跑：发布门禁验的是"当前仓库渲染出的页面"，
# 线上是否同步由 pages 工作流负责。要看线上就设 SITE_URL 再单独跑一次。

$ErrorActionPreference = "Continue"
$root = Split-Path -Parent $PSScriptRoot
$siteDir = Join-Path $root "tests\site"
Set-Location $siteDir

$node = Get-Command node -ErrorAction SilentlyContinue
if (-not $node) {
  Write-Output "GATE_FAIL site: 找不到 node（页面测试需要 Node.js 18+）"
  exit 1
}
$npm = Get-Command npm -ErrorAction SilentlyContinue
if (-not $npm) {
  Write-Output "GATE_FAIL site: 找不到 npm"
  exit 1
}
Write-Output ("node {0} / npm {1}" -f (& node -v), (& npm -v))

# 端口上还挂着上一轮的静态服务时，Playwright 会测到旧页面（甚至假通过）。
# 不复用已有服务是配置层的保证，这里再把"端口被占"这件事说清楚，别让人对着假红改半天。
#
# 但"端口被占"和"端口根本不能绑"是两件事，处置完全不同：
#   - 有人 LISTEN 在这个端口 → 上一轮残留，测的会是旧页面，必须失败并让人杀掉；
#   - 系统把这个号段保留了（`netsh int ipv4 show excludedportrange`，
#     本机 8711-8810 就是被 Hyper-V/WinNAT 抓走的动态段）→ 绑上去报 WinError 10013，
#     谁都没占着，换一个号就行。把它读成"页面坏了"，就是拿环境事故去改页面代码。
# 0.1.47 实测踩到：8788 落进了保留段，site 门禁红了两次，页面用例一条都没跑，报告还是旧的。
function Test-PortBindable([int]$Port) {
  $l = $null
  try {
    $l = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $Port)
    $l.Start()
    return $true
  } catch {
    return $false
  } finally {
    if ($l) { try { $l.Stop() } catch { } }
  }
}

function Get-PortOwner([int]$Port) {
  return @(Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)
}

$port = 0
$requested = if ($env:SITE_PORT) { [int]$env:SITE_PORT } else { 8788 }
$candidates = @($requested) + (8811..8870) + (9102..9160)
foreach ($c in $candidates) {
  $busy = Get-PortOwner $c
  if ($busy.Count -gt 0) {
    if ($c -eq $requested) {
      $pids = ($busy | ForEach-Object { $_.OwningProcess } | Sort-Object -Unique) -join ","
      Write-Output "GATE_FAIL site: 端口 $c 已被 pid=$pids 占用（多半是上一轮残留的静态服务，会测到旧页面）"
      Write-Output "  先 Stop-Process -Id $pids -Force，再重跑"
      exit 5
    }
    continue
  }
  if (Test-PortBindable $c) { $port = $c; break }
}
if ($port -eq 0) {
  Write-Output "GATE_FAIL site: 候选端口全部不可绑（系统保留段 + 已占用），看 netsh int ipv4 show excludedportrange protocol=tcp"
  exit 5
}
if ($port -ne $requested) {
  Write-Output "  site port=$port（$requested 不可绑：被系统保留段或占用挡住，换号继续——这不是页面问题）"
}
$env:SITE_PORT = "$port"

if (-not (Test-Path "node_modules")) {
  Write-Output "npm ci（首次安装页面测试依赖）..."
  & npm ci
  if ($LASTEXITCODE -ne 0) {
    Write-Output "GATE_FAIL site: npm ci 失败"
    exit 2
  }
}

# 已缓存时这一步是空操作；没缓存时下载 chromium
& npx playwright install chromium 2>&1 | Select-Object -Last 3
if ($LASTEXITCODE -ne 0) {
  Write-Output "GATE_FAIL site: chromium 安装失败"
  exit 3
}

& npm test -- --reporter=list 2>&1 | Select-Object -Last 14
if ($LASTEXITCODE -ne 0) {
  Write-Output "GATE_FAIL site: 页面用例未全绿（报告见 tests/site/playwright-report）"
  exit 4
}

Write-Output "GATE_PASS site: playwright 用例全绿"
exit 0
