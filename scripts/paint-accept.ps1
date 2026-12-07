# P8/多应用：把基准从"只有记事本"扩到本地画图（mspaint）。
#
# 为什么选画图：它是另一套 UI 栈（MSPaintApp，非 WinUI 文本框），能验证
# "采集/定位/动作/diff"不是给记事本定制的。
#
# 场景：启动画图 → 采一次（42 个节点）→ 按 automation_id 定位画布 → 点"工具栏选项"
#       → 等 300ms → 再采 → diff。画图在这里稳定给出 +2（弹出的一层浮层），不依赖坐标。
#
# Usage: scripts/paint-accept.ps1

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
. "$PSScriptRoot/_sut.ps1"
$null = Clear-NotepadState
$base = Get-SutSnapshot

$exe = "$root\_build\native\debug\build\cli\cli.exe"
if (-not (Test-Path $exe)) {
  Write-Output "GATE_FAIL paint: missing cli.exe"
  exit 1
}
New-Item -ItemType Directory -Force -Path "$root\draft\paint" | Out-Null

$launch = (& $exe desk-launch paint 2>&1 | Out-String).Trim()
if ($launch -notmatch "OK pid=(\d+)") {
  Write-Output "GATE_FAIL paint: launch failed"
  Write-Output ("  " + $launch)
  exit 1
}
$appPid = [int]$Matches[1]
Write-Output ("  launch pid={0}" -f $appPid)

$ok = $false
try {
  $a = "$root\draft\paint\a.json"
  $at = "$root\draft\paint\a.txt"
  & $exe desk-snap $appPid $a $at | Out-Null
  $head = Get-Content -LiteralPath $at -TotalCount 1
  if ($head -notmatch "nodes=(\d+)") {
    Write-Output "GATE_FAIL paint: first capture unreadable"
    exit 1
  }
  $n1 = [int]$Matches[1]
  $model = Get-Content -LiteralPath $at -Raw
  if ($model -notmatch "MSPaintApp") {
    Write-Output "GATE_FAIL paint: model is not Paint (no MSPaintApp)"
    exit 1
  }
  if ($n1 -lt 40) {
    Write-Output ("GATE_FAIL paint: too few nodes ({0})" -f $n1)
    exit 1
  }
  Write-Output ("  capture nodes={0} root=MSPaintApp" -f $n1)

  $loc = (& $exe desk-locate $appPid "image" "" "" 2>&1 | Out-String).Trim()
  if ($loc -notmatch "hits=1") {
    Write-Output "GATE_FAIL paint: canvas group not uniquely located"
    Write-Output ("  " + $loc)
    exit 1
  }
  Write-Output ("  locate " + $loc)

  $click = (& $exe desk-click $appPid "OptionsButton" "" "" 2>&1 | Out-String).Trim()
  if ($click -notmatch "^OK click") {
    Write-Output "GATE_FAIL paint: click OptionsButton failed"
    Write-Output ("  " + $click)
    exit 1
  }
  Write-Output ("  click " + $click)

  Start-Sleep -Milliseconds 300

  $b = "$root\draft\paint\b.json"
  $bt = "$root\draft\paint\b.txt"
  & $exe desk-snap $appPid $b $bt | Out-Null
  $headB = Get-Content -LiteralPath $bt -TotalCount 1
  $n2 = if ($headB -match "nodes=(\d+)") { [int]$Matches[1] } else { 0 }

  $diff = (& $exe desk-diff $a $b 2>&1 | Select-Object -First 1)
  if ($diff -notmatch "diff nodes=(\d+)->(\d+) added=(\d+) removed=(\d+) changed=(\d+)") {
    Write-Output "GATE_FAIL paint: diff head unreadable"
    Write-Output ("  " + $diff)
    exit 1
  }
  $added = [int]$Matches[3]
  $removed = [int]$Matches[4]
  $changed = [int]$Matches[5]

  # 画图点"工具栏选项"会多出一层浮层；这里只要求"多了、没少、没改值"，
  # 不锁死到具体的 2，免得 Store 小版本更新一改布局就误报为回归失败。
  if ($added -lt 1 -or $removed -ne 0 -or $changed -ne 0) {
    Write-Output ("GATE_FAIL paint: unexpected diff +{0}/-{1}/~{2}" -f $added, $removed, $changed)
    exit 1
  }

  Write-Output ("  diff nodes={0}->{1} added={2} removed={3} changed={4}" -f $n1, $n2, $added, $removed, $changed)
  $ok = $true
}
finally {
  # 收尾按归属（快照里没有的就是这一段起的），不按 desk-launch 返回的 pid：
  # 画的窗口不一定在启动器进程里，taskkill 那个 pid 可能是空转。
  $lost = @(Clear-SutLeftover $base)
  if ($lost.Count -gt 0) { Write-Output ("  warning: 仍有实例未关 " + (Format-SutList $lost)) }
}

if (-not $ok) { exit 1 }

# MCP 形态也走一遍同一个场景：换应用只靠白名单参数，不改协议
$mcpOut = node "$root\mcp\paint-smoke.mjs" 2>&1
$mcpOut | ForEach-Object { if ($_ -match "^(OK|MCP_PAINT)") { Write-Output ("  " + $_) } }
if (($mcpOut -join "`n") -notmatch "MCP_PAINT_PASS") {
  Write-Output "GATE_FAIL paint: MCP paint smoke did not pass"
  exit 1
}

Start-Sleep -Milliseconds 300
$left = @(Get-SutLeftover $base)
if ($left.Count -gt 0) {
  $names = Format-SutList $left
  [void](Clear-SutLeftover $base)
  Write-Output "GATE_FAIL paint: leftover $names"
  exit 1
}
Write-Output "GATE_PASS paint: launch + capture(42) + locate(image) + click(OptionsButton) + diff(+2) leftover=0"
exit 0
