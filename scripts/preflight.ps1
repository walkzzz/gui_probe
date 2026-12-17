# 环境体检：能不能在这台机器上跑起来，一条命令说清。
#
# 为什么要有：门禁红的时候，人第一反应是"我改坏了"。实际踩过的红里，
# 大半是环境：PATH 缺 System32（cmd 都没了）、缺 git、8788 被上一轮占着、
# 残留的 cad 进程、pages 目录没有资产。这些都不该让人从日志里猜。
#
# 用法：
#   scripts\preflight.ps1              # 全部检查
#   scripts\preflight.ps1 -Quiet       # 只打 WARN/FAIL 与末行
#
# 输出：每项一行 OK/WARN/FAIL，末行 PREFLIGHT_OK 或 PREFLIGHT_FAIL warn=N fail=M
# 退出码：0 无 FAIL（WARN 不算失败，但要看得见）／1 有 FAIL

param([switch]$Quiet)

$ErrorActionPreference = "Continue"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$warns = 0
$fails = 0

function Ok([string]$name, [string]$detail = "") {
  if (-not $Quiet) { Write-Output ("  OK    {0,-22} {1}" -f $name, $detail) }
}
function Warn([string]$name, [string]$detail) {
  $script:warns++
  Write-Output ("  WARN  {0,-22} {1}" -f $name, $detail)
}
function Fail([string]$name, [string]$detail) {
  $script:fails++
  Write-Output ("  FAIL  {0,-22} {1}" -f $name, $detail)
}

Write-Output "=== 工具链 ==="

if ($PSVersionTable.PSVersion.Major -ge 7) {
  Ok "powershell" $PSVersionTable.PSVersion.ToString()
} else {
  Fail "powershell" ("{0}（需要 7+：脚本用了 && 与三元外的部分语法特性）" -f $PSVersionTable.PSVersion)
}

# PATH 里没有 System32 时 cmd / taskkill / where 全部消失，是本机踩过的坑
$sys32 = ($env:PATH -split ";" | Where-Object { $_ -match "System32\\?$" })
if ($sys32) { Ok "path System32" "在 PATH 里" }
else { Warn "path System32" "不在 PATH 里：cmd / taskkill / where 会报「不是命令」" }

# 解释器：平时靠 $env:PYTHON / PATH，两者都不可用时按 _python.ps1 的兜底找。
# 0.1.54 之前这里只试 PATH，平台重建运行时（目录名变了）就会整批"找不到解释器"。
$py = $env:PYTHON
if (-not $py) { $py = (Get-Command python -ErrorAction SilentlyContinue | Select-Object -First 1).Source }
$pyTried = @()
if (-not $py -or -not (Test-Path -LiteralPath $py)) {
  . (Join-Path $PSScriptRoot '_python.ps1')
  $py = Resolve-GpPython -Modules @('pytest', 'pytest_html')
  $pyTried = $GpPythonTried
}
if ($py -and (Test-Path -LiteralPath $py)) {
  $v = (& $py --version 2>&1 | Out-String).Trim()
  if ($LASTEXITCODE -eq 0) {
    Ok "python" "$v（$py）"
    $mods = (& $py -c "import pytest, pytest_html, sys; print('ok')" 2>&1 | Out-String).Trim()
    if ($mods -match "ok") { Ok "python 模块" "pytest / pytest-html 可用" }
    else { Fail "python 模块" "缺 pytest 或 pytest-html：$mods" }
  } else {
    Fail "python" "跑不起来：$v"
  }
} else {
  Fail "python" "找不到解释器（设 `$env:PYTHON` 或 GP_PYTHON；试过：$($pyTried -join '; ')）"
}

foreach ($t in @("node", "npm", "git", "moon", "cargo")) {
  $c = Get-Command $t -ErrorAction SilentlyContinue
  if ($c) {
    $ver = (& $t --version 2>&1 | Select-Object -First 1 | Out-String).Trim()
    Ok $t $ver
  } elseif ($t -in @("node", "npm")) {
    Warn $t "不可用：site 门禁会红（其余段不受影响）"
  } elseif ($t -eq "git") {
    Fail $t "不可用：改动清单与发版都依赖它"
  } else {
    Warn $t "不可用：构建段（moon-build）会红"
  }
}

$vcv = (& powershell -NoProfile -Command ". '$root\scripts\vcvars.ps1'; (Get-VcVarsPath)" 2>&1 | Out-String).Trim()
if ($vcv -and (Test-Path -LiteralPath $vcv)) { Ok "msvc" $vcv }
else { Warn "msvc" "找不到 vcvars64.bat：moon test / 构建会红" }

Write-Output "=== 桌面会话 ==="

$explorer = @(Get-Process explorer -ErrorAction SilentlyContinue)
if ($explorer.Count -gt 0) { Ok "explorer" "$($explorer.Count) 个进程（交互式会话在）" }
else { Fail "explorer" "没有交互式桌面：真机 UI 段全部跑不了（CI 上这是预期的）" }

Write-Output "=== 占用与残留 ==="

$busy = @(Get-NetTCPConnection -LocalPort 8788 -State Listen -ErrorAction SilentlyContinue)
if ($busy.Count -eq 0) { Ok "port 8788" "空闲" }
else {
  $pids = ($busy | ForEach-Object { $_.OwningProcess } | Sort-Object -Unique) -join ","
  Warn "port 8788" "被 pid=$pids 占用（上一轮静态服务没退）；先 Stop-Process -Id $pids -Force"
}

$lockPath = "$root\draft\.run.lock"
if (Test-Path -LiteralPath $lockPath) {
  $lk = $null
  try { $lk = Get-Content -LiteralPath $lockPath -Raw | ConvertFrom-Json } catch { }
  if ($lk -and (Get-Process -Id ([int]$lk.pid) -ErrorAction SilentlyContinue)) {
    Warn "run lock" ("pid={0} 正在跑 {1}（since {2}）：现在起新任务会被拒" -f $lk.pid, $lk.task, $lk.since)
  } else {
    Warn "run lock" "残留锁（持有进程已不在）：下次运行会自动接管；急用可删 $lockPath"
  }
} else { Ok "run lock" "空闲" }

$left = @()
foreach ($n in @("cad", "notepad", "paint", "cli")) {
  $p = @(Get-Process -Name $n -ErrorAction SilentlyContinue)
  if ($p.Count -gt 0) { $left += ("{0}#{1}" -f $n, $p.Count) }
}
if ($left.Count -eq 0) { Ok "残留进程" "cad / notepad / paint / cli 都没有" }
else { Warn "残留进程" (($left -join ", ") + "：会占实例或让基线出错，先 Stop-Process") }

Write-Output "=== 产物 ==="

$idx = "$root\draft\integrations\cad\pages\index.json"
if (Test-Path -LiteralPath $idx) {
  try {
    $d = Get-Content -LiteralPath $idx -Raw | ConvertFrom-Json
    $pages = @($d.pages).Count
    $detail = "pages=$pages partial=$($d.partial) unopened=$(@($d.unopened).Count)"
    if ($d.partial) { Warn "pages 资产" ($detail + "（不完整：覆盖边界已写进 plan 文档）") }
    else { Ok "pages 资产" $detail }
  } catch { Fail "pages 资产" "index.json 解析失败：$($_.Exception.Message)" }
} else { Warn "pages 资产" "没有采集产物：产品全量要先跑采集（不能 -SkipCapture）" }

$xml = "$root\draft\reports\cad-product.xml"
if (Test-Path -LiteralPath $xml) {
  Ok "产品报告" ("cad-product.xml " + (Get-Item -LiteralPath $xml).LastWriteTime.ToString("yyyy-MM-dd HH:mm"))
} else { Warn "产品报告" "还没跑过产品全量" }

$disk = Get-PSDrive -Name ([IO.Path]::GetPathRoot($root).TrimEnd(':\')) -ErrorAction SilentlyContinue
if ($disk) {
  $freeGB = [math]::Round($disk.Free / 1GB, 1)
  if ($freeGB -lt 2) { Warn "磁盘" "剩 ${freeGB}GB：截图与报告可能写不下" }
  else { Ok "磁盘" "剩 ${freeGB}GB" }
}

Write-Output ""
if ($fails -gt 0) {
  Write-Output ("PREFLIGHT_FAIL warn={0} fail={1}" -f $warns, $fails)
  exit 1
}
Write-Output ("PREFLIGHT_OK warn={0}" -f $warns)
exit 0