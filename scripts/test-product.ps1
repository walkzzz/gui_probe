# 单产品回归：采集 → 测试点 → 套件 → 收尾（模板，不认识具体产品）
#
# 产品差异全在 targets/<Target>.json：
#   app / depth / env / identity（"这页是谁"）/ nav（标签页类型、功能区/状态栏类名前缀、顶栏面板）/ deny
#
# Usage:
#   scripts/test-product.ps1 -Target cad                   # 全链路（含采页面，约 15 分钟）
#   scripts/test-product.ps1 -Target cad -SkipCapture      # 只跑套件（页面资产已存在）
#   scripts/test-product.ps1 -Target cad -Exe "path:D:\App\other.exe"   # 临时换 exe（不进档案）
#   scripts/test-product.ps1 -List                         # 有哪些目标档案
#
# 归属规矩（别改宽）：
#   - 开跑前已有同名实例 → 默认拒绝（PRODUCT_REFUSED），不替用户杀进程；-KillForeign 才替它关。
#   - 跑完只允许"本次开的那份"存在过；残留 = 红，失败路径也会清。收不掉的会报 pid。
#
# 末行固定：PRODUCT_PASS target=cad passed=18 pages=13 points=18 leftover=0
#
# 退出码分桶（自动化靠它决定"重试 / 等人 / 报工具 bug"，混成一个码就只能瞎猜）：
#   0  PRODUCT_PASS    通过
#   1  PRODUCT_FAIL   准出不达标：用例失败、收尾有残留 —— 该拦
#   2  PRODUCT_REFUSED 用户自己的实例在跑，本次不动它 —— 等人
#   3  ADMIT_FAIL     准入失败：python / 档案 / exe / 页面资产缺 —— 修环境后重跑
#   4  HARNESS_FAIL   测试系统自身故障：采集崩、生成器崩、报告没写、树看不懂 —— 报工具 bug
#   6  CAPTURE_REFUSED 采集前拒采：已有账本里同一入口同一原因已犯过，重采不改变输入
#                    —— 该改档案/判据，不重试；真要重采加 -ForceRecapture
# 判据：环境问题不该被读成"产品质量差"（会被当成偶发重试掉），工具故障也不该被读成"环境没备好"。
# 产物：draft/integrations/<t>/pages（资产）、docs/plans/<t>-pages.md（测试点）、
#       integrations/products/<t>/test_<t>_pages.py（套件）、draft/reports/<t>-*.xml/html

param(
  [string]$Target = "cad",
  [string]$Exe = "",
  [switch]$SkipCapture,
  [switch]$List,
  [switch]$KillForeign,
  [switch]$ForceRecapture,
  [int]$MaxSub = 2
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

# 后台跑（Start-Process -RedirectStandardOutput）时，pwsh 默认按系统 OEM 码页（中文是 936）写文件，
# 事后按 UTF-8 读就是一片替换符，日志等于没有——传感设备自己先失真了。
# 钉成 UTF-8 后，本脚本产生的日志文件可以直接 Get-Content 读。
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }
# 上面改了控制台编码，子进程（python）也必须同频，否则它输出的中文会被按 UTF-8 解码成乱码。
# 只影响错误消息的可读性，不影响 PAGES_OK / passed 这些 ASCII 正则的判定。
$env:PYTHONIOENCODING = "utf-8"

# 解释器：统一解析（平台会重建 sandbox_runtime 目录，写死路径会让整条流水线同时失效）
. (Join-Path $PSScriptRoot '_python.ps1')
$python = Resolve-GpPython
if (-not $python) {
  Write-Output "ADMIT_FAIL target=$Target reason=python-missing tried=$($GpPythonTried -join '; ')"
  exit 3
}

if ($List) {
  Get-ChildItem "$root\targets\*.json" | ForEach-Object { $_.BaseName }
  exit 0
}

$profilePath = "$root\targets\$Target.json"
if (-not (Test-Path $profilePath)) {
  Write-Output "ADMIT_FAIL target=$Target reason=profile-missing path=$profilePath"
  exit 3
}
$profile = Get-Content $profilePath -Raw | ConvertFrom-Json
$exeName = if ($profile.exe_name) { $profile.exe_name } else { [IO.Path]::GetFileName(($profile.app -replace "^path:", "")) }
$appArg = if ($Exe) { $Exe } else { $profile.app }
if ($Exe -and $Exe.StartsWith("path:")) { $exeName = [IO.Path]::GetFileName($Exe.Substring(5)) }

# 被测程序本身不在：这是"环境没备好"，不是"产品挂了"。早说，别让 launch 报一堆栈再让人猜。
$appPath = $appArg -replace "^path:", ""
if ($appArg.StartsWith("path:") -and -not (Test-Path -LiteralPath $appPath)) {
  Write-Output "ADMIT_FAIL target=$Target reason=exe-missing path=$appPath"
  exit 3
}

# 被测对象的指纹。evidence 里的 sha 说的是"探针仓库是哪版"，但真正决定这 N 条断言
# 成不成立的是那个 exe。它被换掉、被升级、被换成另一份构建，证据不会知道——
# 于是一份完好的绿灯会继续给一个从没测过的程序背书。测谁就要写清是谁。
$sut = $null
if ($appArg.StartsWith("path:") -and (Test-Path -LiteralPath $appPath)) {
  $fi = Get-Item -LiteralPath $appPath
  $sut = [ordered]@{
    path   = $fi.FullName
    size   = $fi.Length
    mtime  = $fi.LastWriteTime.ToString("o")
    sha256 = (Get-FileHash -LiteralPath $fi.FullName -Algorithm SHA256).Hash.ToLower()
  }
}

$env:PYTHONPATH = "$root\integrations"
$pagesDir = "$root\draft\integrations\$Target\pages"
$planMd = "$root\docs\plans\$Target-pages.md"
$suiteDir = "$root\integrations\products\$Target"
$suite = "$suiteDir\test_${Target}_pages.py"
$reportDir = "$root\draft\reports"
New-Item -ItemType Directory -Force -Path $reportDir, $suiteDir | Out-Null

# 运行互斥：同一时间只允许一个产品流水线在跑。
# 为什么必须锁：采集会清空 pages 目录、套件会抢前台和 8788、报告会互相覆盖。
# 两个进程同时跑，结果不是"更快"，是两份都不可信（而且很难看出是并发导致的）。
$lockPath = "$root\draft\.run.lock"
function Get-RunLock {
  if (Test-Path -LiteralPath $lockPath) {
    $old = $null
    try { $old = Get-Content -LiteralPath $lockPath -Raw | ConvertFrom-Json } catch { }
    if ($old -and $old.pid) {
      $holder = Get-Process -Id ([int]$old.pid) -ErrorAction SilentlyContinue
      if ($holder) {
        Write-Output ("PRODUCT_REFUSED reason=runner-busy pid={0} since={1} task={2}" -f $old.pid, $old.since, $old.task)
        Write-Output ("  另一个测试进程正在跑。并发跑出来的两份结果都不可信；等它结束，或确认它已死再删 {0}" -f $lockPath)
        exit 2
      }
      Write-Output ("  stale lock pid={0} 进程已不在，接管" -f $old.pid)
    }
  }
  $me = @{ pid = $PID; since = (Get-Date).ToString("yyyy-MM-ddTHH:mm:ss"); task = "test-product:$Target" } |
        ConvertTo-Json -Compress
  Set-Content -LiteralPath $lockPath -Value $me -Encoding UTF8
}
function Release-RunLock {
  if (-not (Test-Path -LiteralPath $lockPath)) { return }
  try {
    $cur = Get-Content -LiteralPath $lockPath -Raw | ConvertFrom-Json
    if ([int]$cur.pid -eq $PID) { Remove-Item -LiteralPath $lockPath -Force }
  } catch { }
}
Get-RunLock

# 0) 归属检查：正在跑的同名实例可能是用户自己开着的。杀掉它 = 丢未保存内容，
#    而且 launch 会把"新窗口"交给它（单实例应用），基线从第一步就是错的。
$exeStem = [IO.Path]::GetFileNameWithoutExtension($exeName)
$baseline = @(Get-Process -Name $exeStem -ErrorAction SilentlyContinue)
if ($baseline.Count -gt 0) {
  if ($KillForeign) {
    $baseline | Stop-Process -Force
    Start-Sleep -Milliseconds 500
    Write-Output ("  cleared foreign instances pid={0}" -f (($baseline | ForEach-Object { $_.Id }) -join ","))
    $baseline = @()
  } else {
    Write-Output ("PRODUCT_REFUSED target={0} reason=instance-running pids={1}" -f $Target, (($baseline | ForEach-Object { "$($_.Id)" }) -join ","))
    Write-Output "  已有一个 $exeName 在运行。先关掉它再重跑；或加 -KillForeign 让本次替你关（未保存内容会丢）。"
    exit 2
  }
}
$baselineIds = @($baseline | ForEach-Object { $_.Id })

# 失败也要收尾：本次开出来的实例不许留给下一个人（用户硬要求，门禁按它判）
function Clear-Ours {
  $ours = @(Get-Process -Name $exeStem -ErrorAction SilentlyContinue | Where-Object { $baselineIds -notcontains $_.Id })
  if ($ours.Count -gt 0) {
    $ours | Stop-Process -Force
    Start-Sleep -Milliseconds 500
    Write-Output ("  cleaned leftovers pid={0}" -f (($ours | ForEach-Object { $_.Id }) -join ","))
  }
  $webviews = @(Get-CimInstance Win32_Process -Filter "Name='msedgewebview2.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -and $_.CommandLine -like "*--webview-exe-name=$exeName*" })
  foreach ($w in $webviews) { Stop-Process -Id $w.ProcessId -Force -ErrorAction SilentlyContinue }
  return $ours.Count
}

$pages = 0
$points = 0
$passed = 0
# 提前声明：步骤 3 之前退出的路径也会走 finally，未定义变量会让 Test-Path 抛二次异常，
# 把真正的失败原因淹掉（$ErrorActionPreference=Stop 下尤其明显）。
$junit = ""

# 度量：分层比例 / 通过率 / 缺陷台账 / 趋势。放进 finally 是故意的——
# 失败那一轮才最需要记账（新缺陷、复发），只在成功路径上算等于把最该看的样本丢了。
# 只喂本轮报告：目录里还躺着上一轮的 xml，扫目录会把两次运行混成一个通过率。
function Report-Quality {
  if (-not $junit -or -not (Test-Path $junit)) { return }
  $qOut = (& $python "$root\tools\quality.py" --junit $junit --assets $pagesDir --target $Target --leftover 0 2>&1 | Out-String)
  foreach ($ln in ($qOut.Trim() -split "`n")) {
    if ($ln -match "^(QUALITY|STATE|SENSOR)") { Write-Output ("  " + $ln.Trim()) }
  }
}

try {
  if (-not $SkipCapture) {
    # 采集会清空资产目录。这是一次不可逆动作：采集中途崩了，旧资产没了、新的也没采全，
    # 手里就什么都没有。所以先把旧目录整体挪成 .bak，采全了才删；失败就留着并给恢复命令。
    # （AWS S3 2017 的教训：运维动作也要有"最小存活集合"，不能一条命令把安全边界打穿。）
    $pagesBak = "$pagesDir.bak"
    # 账本历史：相邻两轮只能回答"要犯不犯同一个错"，回答不了"隔一轮再犯"。所以每轮
    # 把上一轮的 index.json 留一份到 .hist，采集时一起读。只留最近几份：这是查复发用的，
    # 不是备份——留得越多，"窗口里犯过几次"这个数越说不清。
    #
    # **归档放在采集成功之后**。原来在采集前就把当前账本复制进 .hist，而这次采集的
    # "上一轮"也正是它——同一轮被读成两轮，precheck 当场判"同因复发 12 条"，采集被
    # 自己的影子拦住（0.1.50 的真事故）。.bak 在采集期间承担"上一轮"的角色，.hist 只放
    # 比它更早的轮次。
    $histDir = "$pagesDir.hist"
    if (-not (Test-Path -LiteralPath $histDir)) { New-Item -ItemType Directory -Path $histDir -Force | Out-Null }
    if (Test-Path -LiteralPath $pagesBak) { Remove-Item -LiteralPath $pagesBak -Recurse -Force }
    if (Test-Path -LiteralPath $pagesDir) {
      Move-Item -LiteralPath $pagesDir -Destination $pagesBak -Force
      Write-Output ("  capture 旧资产已移到 {0}（采集成功才删）" -f (Split-Path -Leaf $pagesBak))
    }
    # 1) 采页面（含子面板）：pages.py 自己 launch / close，异常也走 finally 收尾
    # 带 --prev：上一轮的账本就在 pagesBak 里，让采集自己判"这次是不是又犯了同一个错"。
    # 不给它，复发这个词就只能由人凭记忆断言——那正是 0.1.46 之前的状态。
    $prevIdx = Join-Path $pagesBak "index.json"
    $prevArg = @()
    if (Test-Path -LiteralPath $prevIdx) { $prevArg = @("--prev", $prevIdx, "--precheck", $prevIdx) }
    if ((Test-Path -LiteralPath $histDir) -and (Get-ChildItem -LiteralPath $histDir -Filter "ledger-*.json" | Select-Object -First 1)) {
      $prevArg += @("--hist", $histDir)
    }
    if ($ForceRecapture) { $prevArg += @("--force") }
    $capOut = (& $python "$root\tools\pages.py" --target $Target --app $appArg --out $pagesDir --max-sub $MaxSub @prevArg 2>&1 | Out-String)
    $preLine = ($capOut -split "`r?`n" | Where-Object { $_ -match "PAGES_PRECHECK" } | Select-Object -First 1)
    if ($preLine) { Write-Output ("  " + $preLine.Trim()) }
    if ($capOut -match "PAGES_PRECHECK_STOP") {
      # 采集前的拒采：已有账本里同一个入口同一个原因已经犯过，重采不改变输入。
      # 这不是环境故障、也不是产品失败——是"这次动作本来就不该做"，所以要一个单独的
      # 结论名，别混进 HARNESS_FAIL（那会把人引去查树，而该改的是档案或判据）。
      $stopLine = ($capOut -split "`r?`n" | Where-Object { $_ -match "PAGES_PRECHECK_STOP" } | Select-Object -First 1)
      Write-Output ("CAPTURE_REFUSED target={0} reason=recapture-useless" -f $Target)
      Write-Output ("  " + $stopLine.Trim())
      Write-Output "  要重采：加 -ForceRecapture（重采同一个原因只会再花一次时间）"
      # 拒采时采集可能已经建了空的 out 目录：先清掉，否则 Move 会把 .bak 塞进它里面
      # （pages/pages.bak/index.json），"恢复"变成"埋起来"，下一轮连账本都找不到。
      if ((Test-Path -LiteralPath $pagesDir) -and -not (Test-Path -LiteralPath (Join-Path $pagesDir 'index.json'))) {
        Remove-Item -LiteralPath $pagesDir -Recurse -Force
      }
      Move-Item -LiteralPath $pagesBak -Destination $pagesDir -Force
      Write-Output ("  旧资产已恢复：{0}" -f $pagesDir)
      exit 6
    }
    if ($capOut -match "PAGES_BLOCKED reason=(\S+) .*blocker=`"([^`"]*)`"") {
      # 前台被别的窗口占住（系统授权弹窗最常见）：这既不是产品失败、也不是准入失败，
      # 而是"环境里有东西挡着"。单独一个结论，别让人去翻树。
      Write-Output ("CAPTURE_BLOCKED target={0} reason={1} blocker={2}" -f $Target, $Matches[1], $Matches[2])
      Write-Output ("  挡住 SUT 的窗口：{0}（关掉/答掉再重采；系统授权弹窗答一次永久生效）" -f $Matches[2])
      # 拒采和"被挡住"是同一类：这次动作不该发生，旧资产要放回去，别留在半截上。
      if ((Test-Path -LiteralPath $pagesDir) -and -not (Test-Path -LiteralPath (Join-Path $pagesDir 'index.json'))) {
        Remove-Item -LiteralPath $pagesDir -Recurse -Force
      }
      if (Test-Path -LiteralPath $pagesBak) {
        if (Test-Path -LiteralPath $pagesDir) { Remove-Item -LiteralPath $pagesDir -Recurse -Force }
        Move-Item -LiteralPath $pagesBak -Destination $pagesDir -Force
      }
      Write-Output ("  旧资产已恢复：{0}" -f $pagesDir)
      exit 7
    }
    if ($capOut -match "PAGES_REFUSED reason=(\S+)") {
      # 一个导航入口都没找到：这不是"产品只有一个页面"，是我们没看懂它的树。
      # 属工具/规则的故障（HARNESS），不是准入也不是准出——重试没用，得改 depth / nav 规则。
      Write-Output ("HARNESS_FAIL reason=pages-refused detail={0} target={1}" -f $Matches[1], $Target)
      Write-Output ("  旧资产未删：{0}（恢复：Move-Item '{0}' '{1}' -Force）" -f $pagesBak, $pagesDir)
      Write-Output $capOut
      exit 4
    }
    if ($capOut -notmatch "PAGES_OK pages=(\d+) keys=(\d+) sig=(\d+)") {
      Write-Output "HARNESS_FAIL target=$Target reason=capture"
      Write-Output ("  旧资产未删：{0}（恢复：Move-Item '{0}' '{1}' -Force）" -f $pagesBak, $pagesDir)
      Write-Output $capOut; exit 4
    }
    $pages = [int]$Matches[1]
    # 页数报 keys（与 PAGES_UNIQUE key= 同源），sig 只作诊断——两个"页数"并存过一版，读的人必然选错。
    Write-Output ("  capture pages={0} keys={1} sig={2}" -f $pages, $Matches[2], $Matches[3])
    # 采集把"没打开"的入口逐条记进 index.json，但采集的 stdout 只有失败时才整段回显。
    # 传感器打出来的那一行如果没人转述，等于没装：判"重采还是改判据"的人只会看到
    # partial=true，看不到原因。这里把那一行原样转出来（0 条也转，绿的时候要能看见"0"）。
    $unLine = ($capOut -split "`r?`n" | Where-Object { $_ -match "PAGES_(BASELINE|UNOPENED|RECUR|UNIQUE)" } | Select-Object -Last 3)
    foreach ($ln in $unLine) { Write-Output ("  " + $ln.Trim()) }
    if ($capOut -match "partial=true") {
      # 采不全不算失败（-MaxSub 是投递预算，不是准入条件），但必须留痕
      Write-Output "  capture partial=true（有导航分支未采集，测试点文档已标注覆盖边界）"
    }
    if ($capOut -notmatch "close killed=(\d+)") {
      Write-Output "HARNESS_FAIL target=$Target reason=capture-leftover"
      Write-Output ("  旧资产未删：{0}（恢复：Move-Item '{0}' '{1}' -Force）" -f $pagesBak, $pagesDir)
      Write-Output $capOut; exit 4
    }
    # 采全了、实例也关干净了：旧资产这时才可以丢
    if (Test-Path -LiteralPath $pagesBak) {
      # 归档上一轮账本（这时它才真正"成为历史"）。采集期间它一直是 .bak 里的"上一轮"。
      $oldIdx = Join-Path $pagesBak "index.json"
      if (Test-Path -LiteralPath $oldIdx) {
        $stamp = (Get-Item -LiteralPath $oldIdx).LastWriteTime.ToString("yyyyMMddTHHmmss")
        $histCopy = Join-Path $histDir "ledger-$stamp.json"
        if (-not (Test-Path -LiteralPath $histCopy)) { Copy-Item -LiteralPath $oldIdx -Destination $histCopy -Force }
        $keep = 3
        $all = Get-ChildItem -LiteralPath $histDir -Filter "ledger-*.json" | Sort-Object LastWriteTime -Descending
        if ($all.Count -gt $keep) {
          $all | Select-Object -Skip $keep | ForEach-Object { Remove-Item -LiteralPath $_.FullName -Force }
        }
        Write-Output ("  ledger hist={0} 份（归档 {1}）" -f @($all | Select-Object -First $keep).Count, (Split-Path -Leaf $histCopy))
      }
      Remove-Item -LiteralPath $pagesBak -Recurse -Force
    }
  }
  if (-not (Test-Path "$pagesDir\index.json")) {
    # 没有资产：要么没跑过采集就 -SkipCapture，要么采集被删了。前置条件不满足，不是产品问题。
    Write-Output "ADMIT_FAIL target=$Target reason=no-assets path=$pagesDir"
    if (Test-Path -LiteralPath "$pagesDir.bak") {
      Write-Output ("  发现上一轮资产：{0}.bak（恢复：Move-Item '{0}.bak' '{0}' -Force）" -f $pagesDir)
    }
    exit 3
  }
  $pages = [int](@((Get-Content "$pagesDir\index.json" -Raw | ConvertFrom-Json).pages).Count)
  Write-Output ("  assets pages={0}" -f $pages)

  # 2) 控件树 + 截图 → 测试点文档 + pytest 套件（生成器是通用模板）
  $genOut = (& $python "$root\tools\testpoints.py" --pages $pagesDir --app $Target `
      --out-md $planMd --emit-pytest $suite 2>&1 | Out-String)
  if ($genOut -notmatch "POINTS app=$Target pages=(\d+) points=(\d+)") {
    Write-Output "HARNESS_FAIL target=$Target reason=testpoints"; Write-Output $genOut; exit 4
  }
  $points = [int]$Matches[2]
  Write-Output ("  points={0} plan={1}" -f $points, (Split-Path -Leaf $planMd))

  # 3) 跑套件：模块级实例，跑完 close；带 JUnit + HTML 报告，门禁能直接读
  $junit = "$reportDir\$Target-product.xml"
  $html = "$reportDir\$Target-product.html"
  # 旧报告先删：报告存在、内容却是上一轮的，是门禁最好骗的一种假绿（`case` 踩过）。
  Remove-Item -LiteralPath $junit, $html -Force -ErrorAction SilentlyContinue
  $tRun = Get-Date
  $pyOut = (& $python -m pytest $suite -q -p no:cacheprovider `
      --junitxml $junit --html $html --self-contained-html 2>&1 | Out-String)
  if (-not (Test-Path $junit) -or (Get-Item $junit).LastWriteTime -lt $tRun) {
    Write-Output "HARNESS_FAIL target=$Target reason=stale-report"; Write-Output $pyOut; exit 4
  }
  $lastLines = (($pyOut.Trim() -split "`n" | Select-Object -Last 2) -join " / ")
  Write-Output ("  " + $lastLines)
  if ($pyOut -notmatch "(\d+) passed") { Write-Output "PRODUCT_FAIL target=$Target pytest"; Write-Output $pyOut; exit 1 }
  if ($pyOut -match "(\d+) failed") { Write-Output "PRODUCT_FAIL target=$Target pytest"; Write-Output $pyOut; exit 1 }
  $passed = [int]$Matches[1]

  # 4) 收尾硬判据：本次实例进程 0；WebView2 里也不许留 "--webview-exe-name=<SUT>" 的子进程
  Start-Sleep -Milliseconds 800
  $left = @(Get-Process -Name $exeStem -ErrorAction SilentlyContinue | Where-Object { $baselineIds -notcontains $_.Id })
  $webviews = @(Get-CimInstance Win32_Process -Filter "Name='msedgewebview2.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -and $_.CommandLine -like "*--webview-exe-name=$exeName*" })
  if ($left.Count -gt 0 -or $webviews.Count -gt 0) {
    $names = (@($left | ForEach-Object { "$($_.ProcessName)#$($_.Id)" }) + @($webviews | ForEach-Object { "webview#$($_.ProcessId)" })) -join ","
    Write-Output ("PRODUCT_FAIL target=$Target leftover {0}" -f $names)
    exit 1
  }

  # 证据落盘。门禁里不跑产品层（一轮 15 分钟，真机还要桌面会话），但必须能回答
  # "这份绿灯验的是哪一版代码、是不是全量"。这三个问题分别由 sha / points / partial 回答。
  # 没有这份文件，产品层就只是打印在终端里的字——发版闸门一个字都看不到它。
  $sha = "$(& git -C $root rev-parse HEAD 2>$null)".Trim()
  # sha 只说明"当时 HEAD 是谁"，不说明"跑的是不是这份代码"。
  # 工作区有未提交改动时，这份绿灯验的是"HEAD + 一堆没进版本库的改动"——
  # 提交之后谁也复现不出来，而证据上只写着一个干净 sha。所以必须把脏没脏一起记下来。
  $dirtyFiles = @(& git -C $root status --porcelain 2>$null | Where-Object { $_ } | ForEach-Object { $_.Substring(3).Trim() })
  $dirty = $dirtyFiles.Count -gt 0
  $partial = $false
  $idxPath = "$pagesDir\index.json"
  if (Test-Path -LiteralPath $idxPath) {
    try { $partial = [bool]((Get-Content -LiteralPath $idxPath -Raw | ConvertFrom-Json).partial) } catch { }
  }
  $evidence = [ordered]@{
    schema       = 1
    target       = $Target
    state        = "pass"
    sha          = $sha
    ts           = (Get-Date).ToString("o")
    passed       = $passed
    failed       = 0
    points       = $points
    pages        = $pages
    partial      = $partial
    leftover     = 0
    skip_capture = [bool]$SkipCapture
    dirty        = $dirty
    dirty_files  = @($dirtyFiles | Select-Object -First 10)
    sut          = $sut
  }
  (($evidence | ConvertTo-Json) + "`n") | Set-Content -LiteralPath "$reportDir\$Target-product.evidence.json" -Encoding utf8
  $script:evidenceWritten = $true
  $shortSha = if ($sha.Length -ge 7) { $sha.Substring(0, 7) } else { $sha }
  $sutTag = if ($sut) { $sut.sha256.Substring(0, 8) } else { "none" }
  Write-Output ("  EVIDENCE target={0} sha={1} passed={2}/{3} partial={4} dirty={5} sut={6}" -f $Target, $shortSha, $passed, $points, $partial.ToString().ToLower(), $dirty.ToString().ToLower(), $sutTag)

  Write-Output ("PRODUCT_PASS target={0} passed={1} pages={2} points={3} leftover=0" -f $Target, $passed, $pages, $points)
  exit 0
}
finally {
  # 这一轮没走到 PASS：必须让上一轮的绿证据失效。
  # 否则"跑红了 → 门禁照样看到一份旧的 pass 文件 → 放行"，比没有证据更坏。
  if (-not $script:evidenceWritten) {
    Remove-Item -LiteralPath "$reportDir\$Target-product.evidence.json" -Force -ErrorAction SilentlyContinue
  }
  Clear-Ours | Out-Null
  Release-RunLock
  Report-Quality
}
