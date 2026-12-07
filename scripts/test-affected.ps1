# 变更影响选层：按"改了什么"决定跑哪一段，别每次都 20 分钟全量。
#
# 为什么要有这个：CAD 产品全量 1190s（约 20 分钟），改一行文档也要等 20 分钟才能
# 知道有没有砸，人就会绕开门禁直接提交。L1（反馈延迟）定律在这里的具体代价是
# "门禁被绕过"，不是"门禁慢"。
#
# 用法：
#   scripts\test-affected.ps1                    # 看工作树相对 HEAD 改了什么，只给建议
#   scripts\test-affected.ps1 -Run               # 按建议真的跑
#   scripts\test-affected.ps1 -Files tools\pages.py,README.md
#   scripts\test-affected.ps1 -Base origin/master
#   scripts\test-affected.ps1 -List              # 看规则表
#
# 输出：
#   CHANGED n 个文件
#   PLAN steps=static,contract,site,product:cad:full
#   PLAN_EST 约 22 分钟（product:cad:full 占 20）
#   -Run 时每段一行 STEP_PASS/STEP_FAIL，末行 AFFECTED_PASS / AFFECTED_FAIL
#
# 退出码：0 无问题（含"没改动"）／1 有段失败／3 准入失败（git 不可用）
#
# 判据方向：认不出就全量。宁可多跑，不可因为漏跑而假绿。

param(
  [string]$Base = "HEAD",
  [string[]]$Files = @(),
  [switch]$Run,
  [switch]$List
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

# -Files a,b 从命令行传进来时可能是一个字符串，拆开
if ($Files.Count -gt 0) {
  $Files = @($Files | ForEach-Object { $_ -split ',' } | Where-Object { $_.Trim() } |
             ForEach-Object { $_.Trim() })
}

# 秒，用于估时；拿的是本机实测的量级，不是精确值
$cost = @{
  "static"        = 8
  "build"         = 45
  "contract"      = 70
  "site"          = 15
  "metric"        = 3
  "product-suite" = 1200
  "product-full"  = 1300
}

# 规则表：g=匹配改动的通配（PowerShell -like，大小写不敏感），s=要跑的段
$rules = @(
  @{ g = "*.md";                          s = "static";        why = "只动文档：md-links 足够" }
  @{ g = "docs/*";                        s = "static";        why = "文档" }
  @{ g = "moon.mod";                      s = "static";        why = "版本号真值：version 段会校验" }
  @{ g = "shared/version.mbt";            s = "static";        why = "版本号生成物" }
  @{ g = ".github/*";                     s = "static";        why = "CI 配置：本地不跑，静态段照旧" }
  @{ g = "scripts/check-site.ps1";        s = "site";          why = "看板门禁脚本变了" }
  @{ g = "scripts/check-*.ps1";           s = "static";        why = "门禁脚本自身：跑一遍静态段自检" }
  @{ g = "scripts/release-ready.ps1";     s = "static";        why = "门禁编排脚本" }
  @{ g = "scripts/test-affected.ps1";     s = "static";        why = "选层脚本自身" }
  @{ g = "scripts/*";                     s = "static";        why = "脚本改动：至少跑静态段自检" }

  @{ g = "core/*";                        s = "build";         why = "MoonBit 核心变了：先重建 cli" }
  @{ g = "cli/*";                         s = "build";         why = "cli 入口变了" }
  @{ g = "shared/*";                      s = "build";         why = "共享 DTO 变了" }
  @{ g = "native/*";                      s = "build";         why = "Rust 桥变了" }
  @{ g = "desktop/*";                     s = "build";         why = "桌面宿主变了" }
  @{ g = "mcp/*";                         s = "build";         why = "MCP 服务变了" }
  @{ g = "cases/*";                       s = "build";         why = "用例格式变了：契约层要吃它" }

  @{ g = "tests/site/*";                  s = "site";          why = "看板用例变了" }
  @{ g = "scripts/build_site.py";         s = "site";          why = "看板构建脚本变了" }
  @{ g = "data/store-snapshot.json";      s = "site";          why = "看板的期望值变了" }

  @{ g = "tools/pages.py";                s = "product-full";  why = "采集层变了：必须重采，旧页面资产不能复用" }
  @{ g = "integrations/gpkit/*";           s = "product-full";  why = "交互底层变了：必须重采" }
  @{ g = "targets/*";                     s = "product-full";  why = "产品档案变了：相当于换了被测对象" }
  @{ g = "tools/testpoints.py";           s = "product-suite"; why = "生成器变了：重生成即可，不必重采" }
  @{ g = "tools/plan.py";                 s = "product-suite"; why = "规划器变了" }
  @{ g = "integrations/products/*";       s = "product-suite"; why = "某产品的用例变了" }
  @{ g = "docs/plans/*";                  s = "product-suite"; why = "测试点清单变了" }
  @{ g = "tools/quality.py";              s = "metric";        why = "度量工具：不改被测行为，只自查不崩" }

  @{ g = "scripts/test-product.ps1";      s = "product-full";  why = "产品流水线自身变了：整条跑一遍" }
  @{ g = "tests/*";                       s = "contract";      why = "契约/单元测试变了" }
  @{ g = "pytest.ini";                    s = "contract";      why = "pytest 配置变了" }
)

if ($List) {
  Write-Output "规则（改动 → 段）："
  foreach ($r in $rules) { Write-Output ("  {0,-32} {1,-14} {2}" -f $r.g, $r.s, $r.why) }
  Write-Output ""
  Write-Output "段与成本（秒）："
  $cost.GetEnumerator() | Sort-Object Value | ForEach-Object { Write-Output ("  {0,-14} {1}" -f $_.Key, $_.Value) }
  Write-Output "  未识别改动 → full（保守全量）"
  exit 0
}

function Get-ChangedFiles {
  if ($Files.Count -gt 0) { return $Files }
  $git = Get-Command git -ErrorAction SilentlyContinue
  if (-not $git) { return $null }
  $out = & git status --porcelain 2>$null
  if ($LASTEXITCODE -ne 0) { return $null }
  $list = @()
  foreach ($ln in $out) {
    if (-not $ln -or $ln.Length -lt 4) { continue }
    $p = $ln.Substring(3).Trim('"')
    if ($p -match '^(.+?) -> (.+)$') { $p = $Matches[2] }
    $list += ($p -replace '\\', '/')
  }
  if ($Base -and $Base -ne "HEAD") {
    $diff = & git diff --name-only $Base 2>$null
    if ($LASTEXITCODE -eq 0) { $list += ($diff -replace '\\', '/') }
  }
  return ($list | Where-Object { $_ } | Sort-Object -Unique)
}

function Resolve-ProductTarget([string[]]$paths) {
  $known = @(Get-ChildItem targets -Filter *.json -ErrorAction SilentlyContinue |
             ForEach-Object { $_.BaseName })
  if ($known.Count -eq 0) { return @() }
  $hit = @()
  foreach ($p in $paths) {
    if ($p -match '^integrations/products/([^/]+)/') { $hit += $Matches[1] }
    elseif ($p -match '^docs/plans/(.+)-pages\.md$') { $hit += $Matches[1] }
    elseif ($p -match '^targets/(.+)\.json$') { $hit += $Matches[1] }
  }
  $hit = @($hit | Where-Object { $known -contains $_ } | Sort-Object -Unique)
  # 认不出具体产品就跑全部：漏跑一个等于假绿
  if ($hit.Count -eq 0) { return $known }
  return $hit
}

$changed = Get-ChangedFiles
if ($null -eq $changed) {
  Write-Output "ADMIT_FAIL reason=git-missing（拿不到改动清单；用 -Files 手动指定）"
  exit 3
}
if ($changed.Count -eq 0) {
  Write-Output "CHANGED 0 个工作树没有改动（相对 $Base）；用 -Files 手动指定要验的范围"
  Write-Output "AFFECTED_PASS nothing-to-run"
  exit 0
}

Write-Output "CHANGED $($changed.Count) 个文件"
foreach ($f in $changed) {
  $why = @()
  $matched = @($rules | Where-Object { $f -like $_.g })
  if ($matched.Count -eq 0) { $why += "未识别 → 保守全量" }
  else { $why += ($matched | ForEach-Object { $_.why } | Select-Object -Unique) }
  Write-Output ("  {0}（{1}）" -f $f, ($why -join "；"))
}

# 归并成有序的段列表
$needs = @{}
$unmatched = $false
foreach ($f in $changed) {
  $matched = @($rules | Where-Object { $f -like $_.g })
  if ($matched.Count -eq 0) { $unmatched = $true; continue }
  foreach ($m in $matched) { $needs[$m.s] = $true }
}
if ($unmatched) { $needs["full"] = $true }

$steps = @()
if ($needs["full"]) {
  # 认不出改动就别挑：所有段都算上
  $needs["static"] = $true; $needs["build"] = $true; $needs["contract"] = $true
  $needs["site"] = $true; $needs["metric"] = $true
}
foreach ($k in @("static", "build", "contract", "site", "metric")) {
  if ($needs[$k]) { $steps += $k }
}
$targets = @()
if ($needs["product-full"] -or $needs["product-suite"] -or $needs["full"]) {
  $targets = Resolve-ProductTarget $changed
  if ($targets.Count -eq 0) { $targets = @("cad") }
}
foreach ($t in $targets) {
  if ($needs["product-full"] -or $needs["full"]) { $steps += "product:$t`:full" }
  elseif ($needs["product-suite"]) { $steps += "product:$t`:suite" }
}

if ($steps.Count -eq 0) {
  Write-Output "PLAN steps=(none)"
  Write-Output "AFFECTED_PASS nothing-to-run"
  exit 0
}

$est = 0
foreach ($s in $steps) {
  if ($s -like "product:*:full") { $est += $cost["product-full"] }
  elseif ($s -like "product:*:suite") { $est += $cost["product-suite"] }
  elseif ($cost.ContainsKey($s)) { $est += $cost[$s] }
}
$heaviest = $steps | Sort-Object { if ($_ -like "product:*:full") { 2 } elseif ($_ -like "product:*:suite") { 2 } else { 1 } } -Descending | Select-Object -First 1

Write-Output ("PLAN steps=" + ($steps -join ","))
$estTxt = if ($est -lt 60) { "$est 秒" } else { "约 $([math]::Round($est / 60)) 分钟" }
Write-Output ("PLAN_EST {0}（占大头的是 {1}）" -f $estTxt, $heaviest)

if (-not $Run) {
  Write-Output "PLAN_NOTE 只给建议，没执行；加 -Run 才真的跑"
  exit 0
}

$failures = @()
function Invoke-Step {
  param([string]$Name, [string]$Script, [string[]]$ArgList)
  $t0 = Get-Date
  Write-Output "=== $Name ==="
  $code = 0
  try {
    & pwsh -NoProfile -File (Join-Path $root $Script) @ArgList
    $code = $LASTEXITCODE
  } catch {
    $code = 127
    Write-Output "  $($_.Exception.Message)"
  }
  $dt = [int]((Get-Date) - $t0).TotalSeconds
  if ($code -eq 0) { Write-Output "STEP_PASS $Name ${dt}s" }
  else { Write-Output "STEP_FAIL $Name exit=$code ${dt}s"; $script:failures += $Name }
}

foreach ($s in $steps) {
  switch -Regex ($s) {
    '^static$' {
      Invoke-Step "deny-warn" "scripts/check-deny-warn.ps1" @()
      Invoke-Step "version" "scripts/sync-version.ps1" @("-Check")
      Invoke-Step "sleep" "scripts/check-sleep.ps1" @()
      Invoke-Step "md-links" "scripts/check-md-links.ps1" @()
    }
    '^build$' {
      Invoke-Step "build" "scripts/moon-build.ps1" @()
      Invoke-Step "bridge" "scripts/check-bridge.ps1" @()
    }
    '^contract$' {
      Invoke-Step "tests" "scripts/check-tests.ps1" @()
      Invoke-Step "coverage" "scripts/check-coverage.ps1" @()
    }
    '^site$' {
      Invoke-Step "site" "scripts/check-site.ps1" @()
    }
    '^metric$' {
      $junit = "draft/reports/cad-product.xml"
      if (Test-Path $junit) {
        $py = $env:PYTHON
        if (-not $py) { $py = "python" }
        Write-Output "=== metric ==="
        $qo = @()
        $qc = 0
        # 先接住输出再截断：`& cmd | Select-Object -First N` 会把 $LASTEXITCODE 取错
        try {
          $qo = & $py "tools/quality.py" --junit $junit --target cad --leftover 0 --no-append 2>&1
          $qc = $LASTEXITCODE
        } catch {
          $qc = 127
          $qo = @("$($_.Exception.Message)")
        }
        $qo | Select-Object -First 3 | ForEach-Object { Write-Output "  $_" }
        if ($qc -eq 0) { Write-Output "STEP_PASS metric" } else { Write-Output "STEP_FAIL metric exit=$qc"; $failures += "metric" }
      } else {
        Write-Output "STEP_SKIP metric（$junit 不在，先跑一次产品全量）"
      }
    }
    '^product:(.+):full$' {
      $t = $Matches[1]
      Invoke-Step "product:$t" "scripts/test-product.ps1" @("-Target", $t, "-MaxSub", "0")
    }
    '^product:(.+):suite$' {
      $t = $Matches[1]
      Invoke-Step "product:$t" "scripts/test-product.ps1" @("-Target", $t, "-SkipCapture")
    }
  }
}

Write-Output ""
if ($failures.Count -gt 0) {
  Write-Output ("AFFECTED_FAIL steps=" + ($failures -join ","))
  exit 1
}
Write-Output ("AFFECTED_PASS steps=" + ($steps -join ","))
exit 0
