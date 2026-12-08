# 控制卡校验：卡里每一条"闭环"指标，必须能在源码里找到那次动作。
#
# 为什么要有这个脚本：
# 控制卡最容易退化成一份"写得很漂亮的表"——表里写着"阈值超了就回滚"，
# 而代码里根本没有那段回滚。这张卡一旦允许写空话，它就从控制器变成了装饰。
# 所以每一条 status=loop 的指标都必须带 prove（`文件路径@@源码字面串`），
# 由本脚本回源码里查。查不到就是 CARD_GAP，门禁红。
#
# status=dashboard 的指标不用 prove（它本来就没接到动作），但要计入 gap 统计，
# 好在发版时能一眼看到"还有几项只是仪表盘"。
#
# 输出：每条命中一行 CARD_ITEM + 每条问题一行 CARD_GAP + 末行 CARD_OK / CARD_FAIL
#   CARD_OK loop=N dashboard=M
#   CARD_FAIL gap=X
# 退出码：0 全绿 / 1 有 gap
#
# 注意 param 名字：不要用 -Card。PowerShell 的变量名不区分大小写，
# 带 [string] 约束的参数会让同作用域内 `$card` 的每次赋值都被强制转成字符串，
# 于是 `$card = ... | ConvertFrom-Json` 拿到的是一个 String 而不是对象（踩过一次）。
param(
  [switch]$Quiet,
  [string]$CardPath = "docs\control-card.json"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$cardFile = if ([System.IO.Path]::IsPathRooted($CardPath)) { $CardPath } else { Join-Path $root $CardPath }
$fail = 0

function Say([string]$s) { if (-not $Quiet) { Write-Output $s } }

if (-not (Test-Path -LiteralPath $cardFile)) {
  Write-Output "CARD_FAIL gap=1"
  Write-Output ("CARD_GAP id=CARD why={0} 不存在" -f $CardPath)
  exit 1
}

try {
  $cardData = Get-Content -LiteralPath $cardFile -Raw -Encoding UTF8 | ConvertFrom-Json
} catch {
  Write-Output "CARD_FAIL gap=1"
  Write-Output ("CARD_GAP id=CARD why=JSON 解析失败：{0}" -f $_.Exception.Message)
  exit 1
}

if ($cardData -isnot [pscustomobject]) {
  Write-Output "CARD_FAIL gap=1"
  Write-Output ("CARD_GAP id=CARD why=顶层应是对象，实际 {0}" -f $cardData.GetType().Name)
  exit 1
}

$items = @($cardData.items)
$loop = 0
$dash = 0
$gap = 0

# 闸门可达集合：release-ready.ps1 里真正被 Invoke-Gate 点到的脚本。
# 控制卡最坏的一种退化不是"prove 查不到"，而是"prove 查得到、可那个脚本从来没人跑"：
# 0.1.37 之前 T2/T3/R1 的 prove 都指向 test-product.ps1，而 test-product 不在十项门禁的
# 任何一条路径上——于是"产品层三天没跑、或者跑红了"照样能 RELEASE_READY: YES。
# 字面匹配查不出这种假绿，所以这里要额外问一句：这张卡的动作，发版时到底会不会被执行。
$gateScripts = @{ "release-ready.ps1" = $true }
$gatePath = Join-Path $root "scripts\release-ready.ps1"
if (Test-Path -LiteralPath $gatePath) {
  $gateText = Get-Content -LiteralPath $gatePath -Raw -Encoding UTF8
  # 只认 Invoke-Gate 的实参，不认注释和提示文字——否则在注释里写一句脚本名就能骗过这一关。
  foreach ($m in [regex]::Matches($gateText, '(?m)^\s*Invoke-Gate\s+"[^"]+"\s+"([^"]+)"')) {
    $gateScripts[([IO.Path]::GetFileName($m.Groups[1].Value)).ToLower()] = $true
  }
}

foreach ($it in $items) {
  $id = "$($it.id)"
  # 卡的骨架字段缺一个，这一行就没法被人执行
  foreach ($f in @("id", "layer", "name", "goal", "sensor", "threshold", "action", "owner", "status")) {
    if (-not $it.$f) {
      Write-Output ("CARD_GAP id={0} why=缺字段 {1}" -f $id, $f)
      $gap++
    }
  }

  switch ("$($it.status)") {
    "loop" {
      $loop++
      $prove = "$($it.prove)"
      if (-not $prove) {
        Write-Output ("CARD_GAP id={0} why=loop 但没有 prove（声明的动作没接到代码上）" -f $id)
        $gap++
        break
      }
      # 路径里不会有 @@；按第一个 @@ 切成"文件"和"字面串"
      $parts = $prove -split "@@", 2
      if ($parts.Count -ne 2) {
        Write-Output ("CARD_GAP id={0} why=prove 格式应为 文件@@字面串，实际 {1}" -f $id, $prove)
        $gap++
        break
      }
      $rel = $parts[0].Trim()
      $needle = $parts[1]
      $abs = Join-Path $root $rel
      if (-not (Test-Path -LiteralPath $abs)) {
        Write-Output ("CARD_GAP id={0} why=prove 指向的文件不存在 {1}" -f $id, $rel)
        $gap++
        break
      }
      # 字面匹配：prove 里写的是 $Target 这种真代码里的字符串，正则会把 $ 当锚点
      $hit = Select-String -LiteralPath $abs -Pattern $needle -SimpleMatch -Quiet
      if (-not $hit) {
        Write-Output ("CARD_GAP id={0} why=源码里找不到「{1}」（{2}）" -f $id, $needle, $rel)
        $gap++
      } elseif (-not $gateScripts.ContainsKey(([IO.Path]::GetFileName($rel)).ToLower())) {
        # 动作在源码里存在，但发版时没有任何一条门禁会执行它。
        # 这不是"证明了动作存在"，这是"证明了这个动作只会在某天手动想起来时存在"。
        Write-Output ("CARD_GAP id={0} why={1} 不在 release-ready 的 Invoke-Gate 路径上——发版时这张卡的动作不会执行" -f $id, $rel)
        $gap++
      } else {
        Say ("  CARD_ITEM {0} loop {1} → {2}" -f $id, $it.name, $rel)
      }
    }
    "dashboard" {
      $dash++
      Say ("  CARD_ITEM {0} dashboard {1}" -f $id, $it.name)
    }
    default {
      Write-Output ("CARD_GAP id={0} why=status 只能是 loop/dashboard，实际 {1}" -f $id, $it.status)
      $gap++
    }
  }
}

# 复审日期：卡是要过期的。超过 90 天没看，阈值和动作可能已经跟系统现状脱节。
# 只警告不阻断——这条本身也还是 dashboard，诚实记在卡里（O1）。
$reviewed = "$($cardData.reviewed)"
if ($reviewed) {
  try {
    $days = ([datetime]::Today - [datetime]::ParseExact($reviewed, "yyyy-MM-dd", $null)).Days
    if ($days -gt 90) { Write-Output ("CARD_REVIEW_STALE days={0}（超过 90 天未复审，先看阈值还成不成立）" -f $days) }
  } catch {
    Write-Output "CARD_REVIEW_STALE days=unknown（reviewed 日期解析失败）"
  }
}

Write-Output ("CARD loop={0} dashboard={1}" -f $loop, $dash)
if ($gap -gt 0) {
  Write-Output ("CARD_FAIL gap={0}" -f $gap)
  exit 1
}
Write-Output ("CARD_OK loop={0} dashboard={1}" -f $loop, $dash)
exit 0