# gui-probe 的 pytest 统一入口：报告、覆盖率、超时、串行保护都收在这一处。
#
# Usage:
#   pwsh -NoProfile -File scripts/test-gui.ps1                 # 手写验收 + 生成骨架
#   pwsh -NoProfile -File scripts/test-gui.ps1 -Plumbing       # 只跑 gpkit 契约（不起实例）
#   pwsh -NoProfile -File scripts/test-gui.ps1 -Rerun 2        # 本地排查 flaky，重跑两次
#   pwsh -NoProfile -File scripts/test-gui.ps1 -Parallel       # 只允许纯函数用例并行

param(
  [switch]$Plumbing,
  [int]$Rerun = 0,
  [switch]$Parallel,
  [string]$Python = ""
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not $Python) {
  . (Join-Path $PSScriptRoot '_python.ps1')
  $Python = Resolve-GpPython -Modules @('pytest', 'pytest_timeout', 'pytest_html')
}
if (-not $Python -or -not (Test-Path -LiteralPath $Python)) {
  Write-Output "TEST_FAIL python missing: $Python（试过：$($GpPythonTried -join '; ')）"
  exit 1
}

$reportDir = "$root\draft\reports"
New-Item -ItemType Directory -Force -Path $reportDir | Out-Null

$targets = if ($Plumbing) { @("$root\integrations\pytest\test_plumbing.py") }
           else { @("$root\integrations\pytest", "$root\integrations\generated") }

$pytestArgs = @("-m", "pytest") + $targets + @(
  "-q",
  "--color=no",
  "--timeout=180",
  "--junitxml=$reportDir\pytest.xml",
  "--html=$reportDir\pytest.html",
  "--self-contained-html",
  "--json-report",
  "--json-report-file=$reportDir\pytest.json"
)

if (-not $Plumbing) {
  $pytestArgs += @("--cov=integrations/gpkit", "--cov-report=term-missing", "--cov-report=xml:$reportDir\coverage.xml")
}
if ($Rerun -gt 0) { $pytestArgs += @("--reruns", "$Rerun", "--reruns-delay", "1") }
if ($Parallel) {
  if (-not $Plumbing) {
    Write-Output "TEST_FAIL -Parallel 只能和 -Plumbing 一起用：GUI 用例抢窗口，不能并行"
    exit 1
  }
  $pytestArgs += @("-n", "auto")
}

# 注意：$args 是 PowerShell 自动变量，splat 必须用我们自己拼的 $pytestArgs。
$out = (& $Python @pytestArgs 2>&1 | Out-String)
Write-Output $out.Trim()

if ($out -notmatch "(\d+) passed") {
  Write-Output "TEST_FAIL unreadable pytest summary"
  exit 1
}
if ($out -match "(\d+) failed" -or $out -match "(\d+) error") {
  Write-Output "TEST_FAIL failures present"
  exit 1
}

$passed = [int]$Matches[1]
Write-Output ("TEST_PASS passed={0} report={1}" -f $passed, "$reportDir\pytest.html")
exit 0

