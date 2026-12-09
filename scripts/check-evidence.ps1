# 发版门禁第 11 项：产品层的绿灯必须"新、全、自洽"。
#
# 为什么需要这一项：release-ready 的十项里没有一项跑产品层（真机 UI 一轮 15 分钟，
# 还需要真实桌面会话，CI 上跑不了）。于是出现一个很坏的组合：
#   - 控制卡把 T2（通过率）、T3（报告新鲜度）、R1（实例残留）都标成 status=loop；
#   - 这三条的执行者 `test-product.ps1` 却不在门禁的任何一条路径上；
#   - check-control-card 只验证"源码里有这串字"，验证不了"这串字会被执行"。
# 结果就是：产品层三天没跑、或者跑红了，门禁照样 RELEASE_READY: YES。
# "门禁不看的证据，等于没有证据。"
#
# 这一项不跑产品层，只验它留下的证据 —— 用时效代替重复执行。
#   missing  : 没有证据文件（先跑 test-product）
#   red      : 最近一次产品层不是绿的
#   orphan   : 证据里的 sha 在本仓库不存在（换了克隆、或证据是手写的）
#   stale    : 证据之后又改过产品代码（那这份绿灯验的不是这一版）
#   coverage : passed != points（不是全量，比如用 -MaxSub 2 跑出来的）
#   partial  : 页面没采全，绿灯只覆盖了一部分页面
#
# 用法：scripts/check-evidence.ps1 [-Target cad]
param(
  [string]$Target = "cad"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

function Fail([string]$reason, [string]$detail) {
  Write-Output ("EVIDENCE_FAIL target={0} reason={1} {2}" -f $Target, $reason, $detail)
  exit 1
}

$path = "$root\draft\reports\$Target-product.evidence.json"
if (-not (Test-Path -LiteralPath $path)) {
  Fail "missing" ("没有产品层证据。先跑：pwsh -NoProfile -File scripts\test-product.ps1 -Target {0} -MaxSub 0" -f $Target)
}
try { $ev = Get-Content -LiteralPath $path -Raw | ConvertFrom-Json } catch { Fail "unreadable" $path }

if ($ev.state -ne "pass") { Fail "red" ("最近一次产品层不是绿的（state={0}）——先把它修绿，再谈发版" -f $ev.state) }
if ([int]$ev.failed -ne 0) { Fail "failed" ("failed={0}" -f $ev.failed) }
if ([int]$ev.passed -ne [int]$ev.points) { Fail "coverage" ("passed={0} points={1}：这不是全量跑（-MaxSub 0 才会覆盖全部页面）" -f $ev.passed, $ev.points) }
if ($ev.partial) { Fail "partial" "页面未采全，产品层的绿灯只覆盖了一部分页面" }
if ([int]$ev.leftover -ne 0) { Fail "leftover" ("收尾残留 {0} 个实例：这一轮的基线已经被污染，下一轮的数字不可比" -f $ev.leftover) }

# 工作区脏的时候跑出来的绿灯，验的是"HEAD + 没进版本库的改动"。
# 提交之后谁也复现不出来，而证据上只写着一个干净 sha —— 这是最像证据的假证据。
# 所以要求"先提交、再跑、再发版"：证据必须对应一个确定的代码版本。
if ($ev.dirty) {
  $files = (@($ev.dirty_files) | Select-Object -First 5) -join ", "
  Fail "dirty" ("证据是在有未提交改动的工作区里跑出来的（{0}）——它对应的是'HEAD + 没入库的改动'，提交后无法复现。先提交，再跑：pwsh -NoProfile -File scripts\test-product.ps1 -Target {1} -MaxSub 0" -f $files, $Target)
}

# 被测对象的指纹。evidence 的 sha 说的是"探针仓库是哪版"，可决定这 N 条断言成不成立
# 的是那个 exe。它被换掉/升级/换成另一份构建，证据不会知道——于是绿灯会继续给一个
# 从没测过的程序背书。这是"传感器本身可信"的反面：输入换了，仪表还在报旧数。
if (-not $ev.sut) {
  Fail "sut_missing" ("证据里没有被测程序指纹（0.1.41 之前跑的）。重跑一次：pwsh -NoProfile -File scripts\test-product.ps1 -Target {0} -MaxSub 0" -f $Target)
}
$sutPath = "$($ev.sut.path)"
if (-not $sutPath) { Fail "sut_missing" "证据里的被测程序路径是空的" }
if (-not (Test-Path -LiteralPath $sutPath)) {
  Fail "sut_missing" ("证据里的被测程序现在不存在：{0}（装了新版本？换目录了？）" -f $sutPath)
}
$curHash = (Get-FileHash -LiteralPath $sutPath -Algorithm SHA256).Hash.ToLower()
$evHash = "$($ev.sut.sha256)".ToLower()
if ($curHash -ne $evHash) {
  Fail "sut_changed" ("被测程序换过了（{0}：证据 sha256={1}，现在 {2}）。那些断言验的是旧程序，重跑：pwsh -NoProfile -File scripts\test-product.ps1 -Target {3} -MaxSub 0" -f (Split-Path -Leaf $sutPath), $evHash.Substring(0, 12), $curHash.Substring(0, 12), $Target)
}

# 连档案指向都换了，说明测的对象整个变了，不只是同一个 exe 被重新编译。
$profPath = Join-Path $root "targets\$Target.json"
if (Test-Path -LiteralPath $profPath) {
  try {
    $prof = Get-Content -LiteralPath $profPath -Raw | ConvertFrom-Json
    $profApp = ("$($prof.app)" -replace "^path:", "")
    if ($profApp -and ([IO.Path]::GetFullPath($profApp) -ne [IO.Path]::GetFullPath($sutPath))) {
      Fail "sut_changed" ("targets/{0}.json 现在指向 {1}，而证据测的是 {2}——被测对象换了，旧结论不适用" -f $Target, $profApp, $sutPath)
    }
  } catch { }
}

$sha = "$($ev.sha)".Trim()
if (-not $sha) { Fail "orphan" "证据里没有 sha，无法判断它验的是哪一版代码" }
& git -C $root cat-file -e "$sha^{commit}" 2>$null
if ($LASTEXITCODE -ne 0) { Fail "orphan" ("证据里的 {0} 在本仓库里不存在（换过克隆？证据是手写的？）" -f $sha) }

# 只认"会改变产品层结论"的路径。改 CHANGELOG、改文档、改看板都不该逼人重跑 15 分钟，
# 否则这条门禁会因为太贵而被 -SkipEvidence 绕过去——那才是真正的失败模式。
#
# 0.1.40 把 `tools/` 整个目录收窄成具体文件：`tools/quality.py` 只算账、不改被测行为，
# 改它就让证据过期等于"改了报告格式就要重做实验"。判定口径要和 `tools/quality.py`
# 里的 `gate_epoch()` 保持同一份清单——两处不一致时，会出现"epoch 换段了但证据没 stale"
# （或反过来）这种谁都不信的组合。
$watch = @(
  "integrations/products/",
  "integrations/gpkit/",
  "tools/testpoints.py",
  "tools/pages.py",
  "tools/shot.py",
  "tools/tap.py",
  "targets/",
  "docs/plans/"
)
# 祖先检查要显式做：`git diff sha..HEAD` 在任何两棵树之间都能算，所以一个"另一条分支上
# 内容恰好一样"的提交也能骗过 diff——它证明的是"内容相同"，不是"这就是那条历史"。
& git -C $root merge-base --is-ancestor $sha HEAD 2>$null
if ($LASTEXITCODE -ne 0) {
  Fail "orphan" ("证据的提交 {0} 不是当前 HEAD 的祖先（换过分支？rebase 过？cherry-pick 过？）——它验的那条线和现在这条不是一条" -f $sha.Substring(0,7))
}

$changed = @(& git -C $root diff --name-only "$sha..HEAD" 2>$null | Where-Object { $_ })
$hit = @($changed | Where-Object { $f = $_; @($watch | Where-Object { $f.StartsWith($_) }).Count -gt 0 })
if ($hit.Count -gt 0) {
  $shown = ($hit | Select-Object -First 5) -join ", "
  $more = if ($hit.Count -gt 5) { " 等 $($hit.Count) 个文件" } else { "" }
  Fail "stale" ("证据（{0}）之后又改过产品代码：{1}{2}。重跑：pwsh -NoProfile -File scripts\test-product.ps1 -Target {3} -MaxSub 0" -f $sha.Substring(0,7), $shown, $more, $Target)
}

$ageMin = [int]((Get-Date) - [datetime]$ev.ts).TotalMinutes
# 时间戳是唯一的"自己声明"字段，最容易骗人：写成未来，这份证据就永远新鲜。
# 允许 5 分钟时钟偏差，超出就当作不可信；超过 30 天也认（代码没变但环境可能变了，
# 比如被测程序升了版本——那是 diff 看不见的变化）。
if ($ageMin -lt -5) { Fail "future" ("证据时间戳在未来（{0} 分钟后），时钟不对或证据是编的" -f (-$ageMin)) }
if ($ageMin -gt 43200) { Fail "aged" ("证据已有 {0} 天，代码虽未变，被测环境可能已经变了" -f [int]($ageMin / 1440)) }

# 到这里，前面所有判据读的都是 evidence.json 自己写的字段。它能防"过期、不是全量、
# 不是这个 exe、不是这个提交"，防不了最省事的一种作弊：照着字段写一份 JSON。
#
# 本地签名解决不了它——密钥和证据在同一台机器上，签名只是让伪造多打一行字。
# 能解决的是**对账**：一次真跑会同时留下三份互相独立的记录（junit / 逐用例账本 /
# 趋势），它们由不同的代码在不同时刻写。证据说自己 29/29，那这三份里必须也有一次
# 29/29；对不上，就说明证据不是这次跑出来的。
#
# 这不是"防伪造"的终极答案（三份一起改照样能过），但它把作弊成本从"写 20 个字段"
# 变成"同步伪造三个由不同程序产生的文件"——而且其中两份是追加写的历史。
$ts = [datetime]$ev.ts
function NearBy([string]$a, [datetime]$b, [int]$minutes) {
  if (-not $a) { return $false }
  try { return [math]::Abs(([datetime]$a - $b).TotalMinutes) -le $minutes } catch { return $false }
}

$junitPath = Join-Path $root "draft\reports\$Target-product.xml"
if (-not (Test-Path -LiteralPath $junitPath)) {
  Fail "no_report" ("证据说跑过，但报告不在：{0}（证据和产物必须同时存在）" -f $junitPath)
}
try { $jxml = [xml](Get-Content -LiteralPath $junitPath -Raw) } catch { Fail "report_mismatch" "报告读不出来（XML 损坏）" }
$jCases = @($jxml.SelectNodes("//testcase"))
$jFail = @($jCases | Where-Object { $_.SelectSingleNode("failure") -or $_.SelectSingleNode("error") })
if ([int]$ev.points -ne $jCases.Count) {
  Fail "report_mismatch" ("证据 points={0}，报告里只有 {1} 条用例——报告不是这一次跑的那份" -f $ev.points, $jCases.Count)
}
if ($jFail.Count -gt 0) {
  Fail "report_mismatch" ("证据说全绿，报告里有 {0} 条失败/错误" -f $jFail.Count)
}
$jMtime = (Get-Item -LiteralPath $junitPath).LastWriteTime
if ([math]::Abs(($jMtime - $ts).TotalMinutes) -gt 30) {
  Fail "report_mismatch" ("报告写于 {0:HH:mm}，证据声称 {1:HH:mm}——不是同一次跑" -f $jMtime, $ts)
}

# 逐用例账本与趋势是**跨 target 共用**的，所以不能只认"最后一行"：
# 按"时间对得上 + 用例数对得上"去找那一次，找不到才算对不上。
$ledgerPath = Join-Path $root "draft\reports\case-runs.jsonl"
if (-not (Test-Path -LiteralPath $ledgerPath)) {
  Fail "ledger_mismatch" ("逐用例账本不存在：{0}（证据说跑过，账本却没记）" -f $ledgerPath)
}
$hitLedger = $false
foreach ($ln in (Get-Content -LiteralPath $ledgerPath)) {
  if (-not $ln.Trim()) { continue }
  try { $row = $ln | ConvertFrom-Json } catch { continue }
  if (-not (NearBy "$($row.ts)" $ts 30)) { continue }
  $res = $row.results
  if (-not $res) { continue }
  $n = @($res.PSObject.Properties).Count
  if ($n -ne [int]$ev.points) { continue }
  $passN = @($res.PSObject.Properties | Where-Object { $_.Value -eq "pass" }).Count
  if ($passN -eq [int]$ev.passed) { $hitLedger = $true; break }
}
if (-not $hitLedger) {
  Fail "ledger_mismatch" ("账本里找不到和证据同一时刻、同样 {0}/{1} 的那一轮——证据不是这次跑出来的" -f $ev.passed, $ev.points)
}

$trendPath = Join-Path $root "draft\reports\quality-trend.jsonl"
if (-not (Test-Path -LiteralPath $trendPath)) {
  Fail "ledger_mismatch" ("趋势文件不存在：{0}" -f $trendPath)
}
$hitTrend = $false
foreach ($ln in (Get-Content -LiteralPath $trendPath)) {
  if (-not $ln.Trim()) { continue }
  try { $row = $ln | ConvertFrom-Json } catch { continue }
  if (-not (NearBy "$($row.ts)" $ts 30)) { continue }
  if ([int]$row.tests -eq [int]$ev.points -and [int]$row.pass -eq [int]$ev.passed) { $hitTrend = $true; break }
}
if (-not $hitTrend) {
  Fail "ledger_mismatch" ("趋势里找不到和证据同一时刻、同样 {0}/{1} 的那一轮" -f $ev.passed, $ev.points)
}

Write-Output ("EVIDENCE_OK target={0} sha={1} passed={2}/{3} age={4}m partial=false sut={5} cross=report+ledger+trend" -f $Target, $sha.Substring(0,7), $ev.passed, $ev.points, $ageMin, $evHash.Substring(0,8))
exit 0