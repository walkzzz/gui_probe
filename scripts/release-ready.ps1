# Gate 6: one-shot release check. Every gate must pass before tagging.
#
# Order matters and is not negotiable:
#   1) deny-warn   (static, zero warnings)
#   2) version     (moon.mod == shared/version.mbt == CHANGELOG entry)
#   3) sleep lint   (only wait.mbt may sleep)
#   4) md links     (docs links resolve)
#   4b) bridge      (gp_*/gpw_* only in uia/bridge/replay/wait)
#   5) tests        (native unit tests, 0 failed)
#   5b) evidence    (product-layer evidence exists, is fresh, full and self-consistent)
#   5c) preflight   (environment is actually able to run this: PATH/python/desktop/ports)
#   6) coverage     (MUST run alone: no other moon command in parallel)
#   6b) site        (playwright opens the dashboard and diffs it against the snapshot)
#   6c) replay      (record -> replay -> wire byte-identical; opens notepad once)
#   7) optional end-to-end (p0-accept + compare-models)
#
# Usage:
#   scripts/release-ready.ps1                 # gates 1-6c (incl. bridge + site + replay)
#   scripts/release-ready.ps1 -WithE2E        # + p0-accept + compare-models
#   scripts/release-ready.ps1 -WithCase       # + case-accept (真开记事本，桌面专用)
#   scripts/release-ready.ps1 -WithGen        # + gen-accept（生成骨架并跑通，桌面专用）
#   scripts/release-ready.ps1 -WithCover      # + cover-accept（标注基线覆盖率 ≥80%，桌面专用）
#   scripts/release-ready.ps1 -WithDesktop    # + desktop-accept（面板 UI 真点，桌面专用）
#   scripts/release-ready.ps1 -WithMcp        # + mcp-accept（stdio 一轮：采集→定位→动作→diff）
#   scripts/release-ready.ps1 -WithMcpHttp    # + mcp-http-accept（HTTP 一轮 + 鉴权/Origin/session 反向）
#   scripts/release-ready.ps1 -WithSoak       # + soak（后端 12 循环的 RSS/句柄采样）
#   scripts/release-ready.ps1 -WithPaint      # + paint-accept（画图：采集/定位/点击/diff + MCP 一轮）
#   scripts/release-ready.ps1 -WithForms      # + compare-forms（CLI/桌面/MCP 三形态一致）
#   scripts/release-ready.ps1 -WithIntegrations # + integrations-accept（pytest/Robot + 截图交叉校验 + 计划生成）
#   scripts/release-ready.ps1 -SkipCoverage   # fast path while iterating
#   scripts/release-ready.ps1 -SkipSite        # skip the dashboard's browser tests
#   scripts/release-ready.ps1 -SkipReplay -SkipSite -NoStore   # headless CI (no desktop/browser/db)
param(
  [switch]$WithE2E,
  [switch]$WithCase,
  [switch]$WithGen,
  [switch]$WithCover,
  [switch]$WithDesktop,
  [switch]$WithMcp,
  [switch]$WithMcpHttp,
  [switch]$WithSoak,
  [switch]$WithPaint,
  [switch]$WithForms,
  [switch]$WithIntegrations,
  [switch]$SkipCoverage,
  [switch]$SkipSite,
  [switch]$SkipReplay,
  [switch]$SkipEvidence,
  [switch]$SkipPreflight,
  [switch]$NoStore,
  [int]$MinCoverage = 55
)

$ErrorActionPreference = "Continue"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$gates = New-Object System.Collections.ArrayList

function Invoke-Gate([string]$name, [string]$script, [string[]]$scriptArgs) {
  Write-Output ""
  Write-Output "=== $name ==="
  # 每个门禁前后夹一层"基线排除"：跑完把"这一段新冒出来的" notepad/mspaint 收掉。
  # 不是替门禁遮丑——真实例的门禁本来就该自己关（test-product.ps1 就是这么做的）；
  # 这里的用处是**别把上一段的残留算到下一段头上**：mcp 冒烟的 taskkill 杀的是
  # launch 返回的 pid，而记事本的窗口进程未必是那个 pid，留下的进程会让后面
  # integrations 的"零残留"判据凭空变红，人一看日志还以为 pytest 没关实例。
  # reclaimed>0 说明某个门禁自己漏了收尾，这一行就是那件事的证据。
  $sut = @("notepad", "mspaint")
  $base = @(Get-Process $sut -ErrorAction SilentlyContinue | ForEach-Object { $_.Id })
  $argv = @("-NoProfile", "-File", $script) + $scriptArgs
  & pwsh @argv
  $ok = ($LASTEXITCODE -eq 0)
  $ours = @(Get-Process $sut -ErrorAction SilentlyContinue | Where-Object { $base -notcontains $_.Id })
  if ($ours.Count -gt 0) {
    $pids = ($ours | ForEach-Object { "$($_.ProcessName)#$($_.Id)" }) -join ","
    $ours | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Milliseconds 400
    Write-Output ("  gate-leftover reclaimed={0} ({1})" -f $ours.Count, $pids)
  }
  [void]$gates.Add([pscustomobject]@{ name = $name; ok = $ok })
}

Invoke-Gate "deny-warn" "scripts/check-deny-warn.ps1" @()
Invoke-Gate "version" "scripts/sync-version.ps1" @("-Check")
Invoke-Gate "sleep" "scripts/check-sleep.ps1" @()
Invoke-Gate "md-links" "scripts/check-md-links.ps1" @()
# 控制卡：docs/control-card.json 里每一条 status=loop 的指标，都必须能在源码里查到那次动作。
# 没有这一项，控制卡就只是一张"写着我们会怎么办"的表——正是它自己要防的那种假绿。
Invoke-Gate "control-card" "scripts/check-control-card.ps1" @()
Invoke-Gate "bridge" "scripts/check-bridge.ps1" @()
Invoke-Gate "tests" "scripts/check-tests.ps1" @()
# 名字劫持：CWD 里的 grp.py 会让 `import grp` 跑到草稿脚本上，安静地跑别人的代码。
# 它不报错，只污染输出——按行解析报告的脚本会因此读到假数据，所以要在发版前扫一遍。
Invoke-Gate "shadow" "scripts/check-shadow.ps1" @()

# 证据：产品层不在这十项里跑（真机 UI 一轮 15 分钟，CI 也没有桌面会话），
# 于是"产品层三天没跑 / 跑红了"都能让门禁照样 YES——控制卡 T2/T3/R1 都成了摆设。
# 这一项不重复执行，只验它留下的证据是否"新、全、自洽"，用时效代替重复执行。
# CI 上跑不了产品层，用 -SkipEvidence（那里由 site/tests 覆盖静态与契约层）。
if ($SkipEvidence) {
  Write-Output ""
  Write-Output "(evidence skipped by -SkipEvidence：无真机证据的环境，例如 CI)"
} else {
  Invoke-Gate "evidence" "scripts/check-evidence.ps1" @("-Target", "cad")
}

# 环境体检：门禁红的时候，人第一反应是"我改坏了"，实际大半是环境（PATH 缺 System32、
# 8788 被占、残留 cad 进程、没有交互式桌面）。这一项 3 秒，开口就说清楚，
# 省掉从日志里猜的那半小时。CI 上没有交互式桌面，用 -SkipPreflight。
if ($SkipPreflight) {
  Write-Output ""
  Write-Output "(preflight skipped by -SkipPreflight：没有交互式桌面的环境，例如 CI)"
} else {
  Invoke-Gate "preflight" "scripts/preflight.ps1" @("-Quiet")
}

if ($SkipCoverage) {
  Write-Output ""
  Write-Output "(coverage skipped by -SkipCoverage)"
} else {
  Invoke-Gate "coverage" "scripts/check-coverage.ps1" @("-MinPercent", "$MinCoverage")
}

# 看板页面也是门禁：页面对不上快照，等于对外展示的证据是错的。
# 代价是 3-5 秒（浏览器已缓存），换来"每个 KPI/每格门禁/每行记录都真的渲染出来了"。
# 没有 node 就红，不静默跳过；CI 上由独立的 site 工作流覆盖，所以那里用 -SkipSite。
if ($SkipSite) {
  Write-Output ""
  Write-Output "(site skipped by -SkipSite：页面测试由 site 工作流单独跑)"
} else {
  Invoke-Gate "site" "scripts/check-site.ps1" @()
}

# 回放是默认门禁：它证明"录制/回放这条缝没走样"，而这是桥接设计的地基。
# 代价是每次多开一次记事本（约 10 秒），换来"wire 与真实运行逐字节相同"的硬证据。
# 无桌面环境（CI runner、session 0）没有记事本可开，用 -SkipReplay 显式跳过并记录在案。
if ($SkipReplay) {
  Write-Output ""
  Write-Output "(replay skipped by -SkipReplay：无桌面环境，需在真机上验收)"
} else {
  Invoke-Gate "replay" "scripts/replay-accept.ps1" @()
}

if ($WithE2E) {
  Invoke-Gate "p0-accept" "scripts/p0-accept.ps1" @()
  Invoke-Gate "compare-models" "scripts/compare-models.ps1" @()
}

# 用例门禁：一个正向用例必须全过，一个反例必须红。没有反例的"全绿"不算证据。
# 需要真实桌面（会开记事本），所以默认不跑，CI 也不跑，用 -WithCase 显式开启。
if ($WithCase) {
  Invoke-Gate "case" "scripts/case-accept.ps1" @()
}

# 生成器门禁：骨架必须"可解析 + 可执行"——生成出来跑不通的用例只是文本。
if ($WithGen) {
  Invoke-Gate "gen" "scripts/gen-accept.ps1" @()
}

# 标注基线覆盖率：分母来自 tests/samples/notepad_screens.md，不是"这次采到多少节点"
if ($WithCover) {
  Invoke-Gate "cover" "scripts/cover-accept.ps1" @()
}

# 桌面面板：HTTP 鉴权/审计 + Playwright 真点按钮（真开记事本）
if ($WithDesktop) {
  Invoke-Gate "desktop" "scripts/desktop-accept.ps1" @()
}

# MCP：必须真走一轮 initialize → capture → locate → act_and_diff
if ($WithMcp) {
  Invoke-Gate "mcp" "scripts/mcp-accept.ps1" @()
}

# MCP 的 HTTP 传输：一轮 + 401/403/404 反向用例
if ($WithMcpHttp) {
  Invoke-Gate "mcp-http" "scripts/mcp-http-accept.ps1" @()
}

# P8：常驻后端的 RSS/句柄短档采样（8 小时档见 docs/SOAK.md）
if ($WithSoak) {
  Invoke-Gate "soak" "scripts/soak.ps1" @("-Cycles", "12")
}

# P11：第二个应用（画图），CLI + MCP 各一轮
if ($WithPaint) {
  Invoke-Gate "paint" "scripts/paint-accept.ps1" @()
}

# P9：同一场景三形态，归一化后的 diff 三元组必须一致
if ($WithForms) {
  Invoke-Gate "forms" "scripts/compare-forms.ps1" @()
}

if ($WithIntegrations) {
  Invoke-Gate "integrations" "scripts/integrations-accept.ps1" @()
}

Write-Output ""
Write-Output "=== summary ==="
$fail = 0
foreach ($r in $gates) {
  if ($r.ok) { $mark = "PASS" } else { $mark = "FAIL"; $fail++ }
  Write-Output ("  {0,-16} {1}" -f $r.name, $mark)
}

# 每次发布检查都入库，便于回溯"哪个版本在哪个门禁上退化了"
# 落盘成果（覆盖率摘要 / p0 报告 / 模型 wire）一并入库，不留只存在于磁盘的证据
. (Join-Path $PSScriptRoot '_python.ps1')
$py = Resolve-GpPython -Modules @()
if ($py -and -not $NoStore) {
  $argv = @("scripts/store_artifacts.py", "--db", "data/gui_probe.db",
            "--stage", "release-ready",
            "--summary", ("release-ready: {0} gates, {1} failed" -f $gates.Count, $fail))
  if ($fail -eq 0) { $argv += @("--status", "pass") } else { $argv += @("--status", "fail") }
  foreach ($r in $gates) {
    if ($r.ok) { $argv += @("--gate", ("{0}=PASS" -f $r.name)) }
    else { $argv += @("--gate", ("{0}=FAIL" -f $r.name)) }
  }
  $artifacts = @(
    "draft/_gates/coverage.txt",
    "tests/golden/p0-report.json",
    "draft/_p1/compare/run_a.txt",
    "draft/_p1/compare/run_b.txt"
  )
  foreach ($a in $artifacts) {
    if (Test-Path $a) { $argv += @("--artifact", $a) }
  }
  $argv += @("--log", ("INFO:release-ready HEAD {0}" -f (git rev-parse --short HEAD)))
  & $py @argv | Out-Null

  # db 本身不入库，但"哪个版本跑过哪些门禁、挂了什么证据"要能随仓库走：
  # 每次发布检查后导出一份元数据快照，data/store-snapshot.json 由人 review 后提交。
  & $py scripts/export_store.py --db data/gui_probe.db --out data/store-snapshot.json
}

Write-Output ""
if ($fail -gt 0) {
  Write-Output "RELEASE_READY: NO ($fail gate(s) failed)"
  exit 1
}
Write-Output "RELEASE_READY: YES"
exit 0




