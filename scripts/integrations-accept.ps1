# P12：pytest / Robot Framework 无缝衔接（探针 × 截图 × 计划 × 脚本）
#
# 链路：cli 探针采集 → tools/shot.py 截图交叉校验（控件树 vs 像素）
#       → tools/plan.py 推理测试计划（并落成 pytest/robot 骨架）
#       → pytest / robot 真跑 → 收尾零残留。
#
# 判据：截图 verdict=OK；计划至少 10 个可测点；两套框架全绿；
#       跑完 notepad/mspaint 进程数为 0（用户明确要求"必须收尾"）。
#
# Usage: scripts/integrations-accept.ps1

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$python = "C:\Users\Administrator\AppData\Local\Doubao\User Data\sandbox_runtime\bases\fa694f517e5995233c80a9a8db5212c2\python\python.exe"
$exe = "$root\_build\native\debug\build\cli\cli.exe"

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

$gateStart = Get-Date
New-Item -ItemType Directory -Force -Path "$root\draft\integrations", "$root\docs\plans", "$root\integrations\generated" | Out-Null

# 1) 每个应用：采集 → 截图交叉校验 → 推理计划 → 生成脚本骨架
foreach ($app in @("notepad", "paint")) {
  $launch = (& $exe desk-launch $app 2>&1 | Out-String).Trim()
  if ($launch -notmatch "OK pid=(\d+)") {
    Write-Output "GATE_FAIL integrations: launch $app failed"
    Write-Output ("  " + $launch)
    exit 1
  }
  $appPid = [int]$Matches[1]
  try {
    $raw = "$root\draft\integrations\$app.json"
    $model = "$root\draft\integrations\$app.txt"
    # 新建实例头一两百毫秒可能只抓到根节点（子控件还没长出来），重采再判。
    $nodes = 0
    for ($i = 0; $i -lt 4; $i++) {
      & $exe desk-snap $appPid $raw $model | Out-Null
      $head = Get-Content -LiteralPath $model -TotalCount 1
      if ($head -match "nodes=(\d+)") { $nodes = [int]$Matches[1] }
      if ($nodes -gt 5) { break }
      Start-Sleep -Milliseconds 400
    }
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
    # 记事本/画图是壳进程+窗口进程：只 taskkill launcher 会留下窗口。
    if ($appPid) { & taskkill /PID $appPid /F 2>&1 | Out-Null }
    Start-Sleep -Milliseconds 300
    Get-Process notepad, mspaint -ErrorAction SilentlyContinue |
      Where-Object { $_.StartTime -ge $gateStart } |
      Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Milliseconds 300
  }
}

# 2) pytest：手写验收 + 生成骨架
$pytestOut = (& $python -m pytest "$root\integrations\pytest" "$root\integrations\generated" -q 2>&1 | Out-String)
Write-Output ($pytestOut.Trim() -split "`n" | Select-Object -Last 1)
if ($pytestOut -notmatch "(\d+) passed") {
  Write-Output "GATE_FAIL integrations: pytest did not pass"
  Write-Output $pytestOut
  exit 1
}
$pytestPassed = [int]$Matches[1]
if ($pytestOut -match "(\d+) failed") {
  Write-Output "GATE_FAIL integrations: pytest has failures"
  exit 1
}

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

# 4) 收尾：不允许留下 SUT 进程（每个用例都开实例，也必须都关掉）
Start-Sleep -Milliseconds 800
$left = @(Get-Process notepad, mspaint -ErrorAction SilentlyContinue)
if ($left.Count -gt 0) {
  $names = ($left | ForEach-Object { "$($_.ProcessName)#$($_.Id)" }) -join ","
  Write-Output ("GATE_FAIL integrations: leftover SUT processes {0}" -f $names)
  exit 1
}

Write-Output ("GATE_PASS integrations: pytest={0} robot={1}/{2} plans=notepad,paint leftover=0" -f $pytestPassed, $robotPassed, $robotTotal)
exit 0
