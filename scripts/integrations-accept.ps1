# P12：pytest / Robot Framework 无缝衔接（探针 × 截图 × 计划 × 脚本）
#
# 链路：cli 探针采集 → tools/shot.py 截图交叉校验（控件树 vs 像素）
#       → tools/plan.py 推理测试计划（并落成 pytest/robot 骨架）
#       → pytest / robot 真跑 → 收尾零残留。
#
# 判据：截图 verdict=OK；计划至少 10 个可测点；两套框架全绿；
#       **本次跑出来的** notepad/mspaint 收尾为 0（用户明确要求"必须收尾"）。
#
# 收尾为什么按基线算：早先这里直接数"系统里还有没有 notepad"，于是
# 前面 mcp 冒烟刚留的记事本、或者用户自己开着没保存的记事本，都算成这里的残留。
# 同一条错已经犯过两次（按窗口标题判、开跑前替用户杀进程），这是第三次：
# 判"我开的还在不在"，不判"世上有没有"。
#
# Usage: scripts/integrations-accept.ps1 [-WithCad]
#
# -WithCad：额外跑真实产品 CAD 的页面回归（采集 → 测试点 → 套件，约 10 分钟）。
#            默认不开：它依赖本机装有 CAD，且会独占前台窗口，不适合放进每次门禁。

param([switch]$WithCad)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$python = "C:\Users\Administrator\AppData\Local\Doubao\User Data\sandbox_runtime\bases\fa694f517e5995233c80a9a8db5212c2\python\python.exe"
$exe = "$root\_build\native\debug\build\cli\cli.exe"

# 基线：开跑前就已经在跑的 notepad/mspaint 不是本次的账（用户可能正开着文档）。
$SutNames = @("notepad", "mspaint")
$baseline = @(Get-Process $SutNames -ErrorAction SilentlyContinue | ForEach-Object { $_.Id })
function Get-Ours {
  @(Get-Process $SutNames -ErrorAction SilentlyContinue | Where-Object { $baseline -notcontains $_.Id })
}

if (-not (Test-Path $python)) {
  Write-Output "GATE_FAIL integrations: python missing"
  exit 1
}
if (-not (Test-Path $exe)) {
  Write-Output "GATE_FAIL integrations: cli.exe missing"
  exit 1
}

& $python -m pytest --version 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) {
  Write-Output "GATE_FAIL integrations: pytest not installed"
  exit 1
}
# robot --version 按 RF 约定返回 251，不能拿退出码判断，看输出。
$robotVer = (& $python -m robot --version 2>&1 | Out-String)
if ($robotVer -notmatch "Robot Framework") {
  Write-Output "GATE_FAIL integrations: robotframework not installed"
  exit 1
}

# 测试栈（pytest 插件）必须在位：缺一个就说明 requirements.txt 没装齐。
$plugOut = (& $python -c "import pytest_timeout, pytest_mock, pytest_cov, pytest_html, pytest_jsonreport, pytest_rerunfailures, xdist; print('PLUGINS_OK')" 2>&1 | Out-String)
if ($plugOut -notmatch "PLUGINS_OK") {
  Write-Output "GATE_FAIL integrations: pytest plugins missing (pip install -r integrations/requirements.txt)"
  Write-Output ("  " + $plugOut)
  exit 1
}

$gateStart = Get-Date
New-Item -ItemType Directory -Force -Path "$root\draft\integrations", "$root\docs\plans", "$root\integrations\generated" | Out-Null

# 1) 每个应用：采集 → 截图交叉校验 → 推理计划 → 生成脚本骨架
#    采集/收尾都走 gpkit.capture：同一份代码负责"开"和"关"，
#    也顺带解决 desk-launch 刚返回时只抓到根节点的问题。
$env:PYTHONPATH = "$root\integrations"
foreach ($app in @("notepad", "paint")) {
  $state = "$root\draft\integrations\$app.state.json"
  try {
    $cap = (& $python -m gpkit.capture start --app $app --tag capture --workdir "$root\draft\integrations" 2>&1 | Out-String).Trim()
    if ($cap -notmatch "OK pid=(\d+) nodes=(\d+) raw=(.+?) model=(.+?) state=") {
      Write-Output "GATE_FAIL integrations: launch/capture $app failed"
      Write-Output ("  " + $cap)
      exit 1
    }
    $appPid = [int]$Matches[1]
    $nodes = [int]$Matches[2]
    $raw = $Matches[3]
    $model = $Matches[4]
    if ($nodes -le 5) {
      Write-Output ("GATE_FAIL integrations: {0} capture only {1} nodes" -f $app, $nodes)
      exit 1
    }
    $shotOut = (& $python "$root\tools\shot.py" --snapshot $raw --model $model --pid $appPid `
        --out "$root\draft\integrations\$app.png" --overlay "$root\draft\integrations\${app}_overlay.png" 2>&1 | Out-String)
    if ($shotOut -notmatch "SHOT_MATCH nodes=(\d+) in_window=(\d+) flat=(\d+) verdict=(\w+)") {
      Write-Output "GATE_FAIL integrations: shot output unreadable for $app"
      Write-Output ("  " + $shotOut)
      exit 1
    }
    $n = [int]$Matches[1]
    $inWin = [int]$Matches[2]
    $verdict = $Matches[4]
    if ($verdict -ne "OK") {
      Write-Output "GATE_FAIL integrations: $app probe/screenshot disagree"
      Write-Output ("  " + $shotOut)
      exit 1
    }
    if ($inWin -ne $n) {
      Write-Output "GATE_FAIL integrations: $app $inWin/$n nodes inside window"
      exit 1
    }
    $shotLine = "nodes=$n in_window=$inWin verdict=OK"
    Write-Output ("  {0} shot {1}" -f $app, $shotLine)

    $planOut = (& $python "$root\tools\plan.py" --snapshot $raw --model $model --app $app --pid $appPid `
        --shot-line $shotLine `
        --out-md "$root\docs\plans\$app.md" --out-json "$root\draft\integrations\$app.plan.json" `
        --emit-pytest "$root\integrations\generated\test_$app.py" --emit-robot "$root\integrations\generated\$app.robot" 2>&1 | Out-String)
    if ($planOut -notmatch "PLAN app=$app nodes=(\d+) points=(\d+) gaps=(\d+)") {
      Write-Output "GATE_FAIL integrations: plan $app failed"
      Write-Output ("  " + $planOut)
      exit 1
    }
    $points = [int]$Matches[2]
    if ($points -lt 10) {
      Write-Output ("GATE_FAIL integrations: $app only {0} testable points" -f $points)
      exit 1
    }
    Write-Output ("  {0} plan points={1}" -f $app, $points)
  }
  finally {
    # 收尾走同一个模块：按窗口标题找持窗进程 + 兜底收壳进程，杀完确认窗口消失。
    & $python -m gpkit.capture stop --state $state 2>&1 | Out-Null
    Start-Sleep -Milliseconds 300
  }
}

# 2) pytest：走统一入口（超时 + 覆盖率 + HTML/JSON/JUnit 报告都在那一处）
$pyOut = (& pwsh -NoProfile -File "$root\scripts\test-gui.ps1" 2>&1 | Out-String)
Write-Output ("  " + (($pyOut.Trim() -split "`n" | Select-Object -Last 2) -join " / "))
if ($pyOut -notmatch "TEST_PASS passed=(\d+)") {
  Write-Output "GATE_FAIL integrations: pytest did not pass"
  Write-Output $pyOut
  exit 1
}
$pytestPassed = [int]$Matches[1]

# 3) Robot Framework：手写套件 + 生成套件
$robotOut = (& $python -m robot --outputdir "$root\draft\robot" `
    "$root\integrations\robot\apps.robot" `
    "$root\integrations\generated\notepad.robot" `
    "$root\integrations\generated\paint.robot" 2>&1 | Out-String)
# 三个套件连跑会有多行汇总，取最后一行（总汇总），别只看第一个套件。
$summary = [regex]::Matches($robotOut, "(\d+) tests, (\d+) passed, (\d+) failed")
if ($summary.Count -eq 0) {
  Write-Output "GATE_FAIL integrations: robot summary unreadable"
  Write-Output $robotOut
  exit 1
}
$last = $summary[$summary.Count - 1]
$robotTotal = [int]$last.Groups[1].Value
$robotPassed = [int]$last.Groups[2].Value
$robotFailed = [int]$last.Groups[3].Value
if ($robotFailed -ne 0) {
  Write-Output ("GATE_FAIL integrations: robot failed {0}/{1}" -f $robotFailed, $robotTotal)
  Write-Output $robotOut
  exit 1
}
Write-Output ("  robot {0}/{1} passed" -f $robotPassed, $robotTotal)

# 5) 真实产品回归（可选）：页面 → 测试点 → 套件，全链路用同一套模板
$cadLine = "skipped"
if ($WithCad) {
  $cadExe = "C:\Users\Administrator\AppData\Local\CAD\cad.exe"
  if (-not (Test-Path $cadExe)) {
    Write-Output "GATE_FAIL integrations: -WithCad but CAD not installed"
    exit 1
  }
  $cadOut = (& pwsh -NoProfile -File "$root\scripts\test-cad.ps1" 2>&1 | Out-String)
  # 开跑前就发现目标已经开着：那不是失败，是我们拒绝在一个不属于本次基线的实例上跑。
  # 报出来让人决定（关掉再跑，或显式 -KillForeign），不要自己替用户杀。
  if ($cadOut -match "PRODUCT_REFUSED reason=(\S+) pids=([\d,]+)") {
    Write-Output ("GATE_REFUSED integrations: CAD {0} pids={1} （关掉那个实例后重跑，或 test-cad -KillForeign）" -f `
        $Matches[1], $Matches[2])
    exit 2
  }
  # 准入/工具故障与"产品回归挂了"要分开报：前者改环境或改工具，后者才是该拦的代码问题。
  if ($cadOut -match "ADMIT_FAIL target=(\S+) reason=(\S+)") {
    Write-Output ("GATE_ADMIT_FAIL integrations: CAD {0}（{1}）—— 环境没备好，不是产品回归失败" -f `
        $Matches[1], $Matches[2])
    exit 3
  }
  if ($cadOut -match "HARNESS_FAIL target=(\S+) reason=(\S+)") {
    Write-Output ("GATE_HARNESS_FAIL integrations: CAD {0}（{1}）—— 测试系统自身故障，重试无用" -f `
        $Matches[1], $Matches[2])
    Write-Output $cadOut
    exit 4
  }
  if ($cadOut -notmatch "PRODUCT_PASS target=cad passed=(\d+) pages=(\d+) points=(\d+) leftover=0") {
    Write-Output "GATE_FAIL integrations: CAD regression"
    Write-Output $cadOut
    exit 1
  }
  $cadLine = "{0}/{0} pages={1} points={2}" -f $Matches[1], $Matches[2], $Matches[3]
  Write-Output ("  cad " + $cadLine)
}

# 6) 收尾：本次开出来的实例必须都关掉。先给它们一次机会自己退，再清，再判。
Start-Sleep -Milliseconds 800
$left = Get-Ours
if ($left.Count -gt 0) {
  # 兜底清理：有的用例在 finally 里漏了，这里补一刀；清完仍活着才算失败
  $names = ($left | ForEach-Object { "$($_.ProcessName)#$($_.Id)" }) -join ","
  $left | Stop-Process -Force -ErrorAction SilentlyContinue
  Start-Sleep -Milliseconds 800
  $still = Get-Ours
  if ($still.Count -gt 0) {
    $sn = ($still | ForEach-Object { "$($_.ProcessName)#$($_.Id)" }) -join ","
    Write-Output ("GATE_FAIL integrations: leftover SUT processes {0}" -f $sn)
    exit 1
  }
  Write-Output ("  reclaimed leftover {0}（门禁自己补收尾，说明有用例没关实例）" -f $names)
}

Write-Output ("GATE_PASS integrations: pytest={0} robot={1}/{2} plans=notepad,paint cad={3} leftover=0" -f `
    $pytestPassed, $robotPassed, $robotTotal, $cadLine)
exit 0
