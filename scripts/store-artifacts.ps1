# 一键把当前成果入库（PowerShell 包装）。
#
# 为什么还要一层 ps1：git commit、目录通配、时间戳这些在 PowerShell 里更顺手，
# 而中文/长文本的 SQL 参数交给 python 文件避免编码问题（`python -c` 内联中文会炸）。

param(
  [string]$Stage = "manual",
  [string]$Status = "pass",
  [string]$Summary = "",
  [string[]]$Report = @("tests/golden/p0-report.json"),
  [string[]]$Artifact = @(),
  [string]$Python = ""
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not $Python) {
  . (Join-Path $PSScriptRoot '_python.ps1')
  $Python = Resolve-GpPython -Modules @()
  if (-not $Python) { throw "找不到 python，无法入库（试过：$($GpPythonTried -join '; ')）" }
}

if ($Artifact.Count -eq 0) {
  $Artifact = @(
    "draft/_p1/explore_a.txt",
    "draft/_p1/explore_a.txt.png",
    "draft/_p0/tree.json",
    "draft/_p0/p0.png"
  )
}

$argv = @("scripts/store_artifacts.py", "--db", "data/gui_probe.db", "--stage", $Stage, "--status", $Status)
if ($Summary) { $argv += @("--summary", $Summary) }
foreach ($r in $Report) { if (Test-Path $r) { $argv += @("--report", $r) } }
foreach ($a in $Artifact) { if (Test-Path $a) { $argv += @("--artifact", $a) } }

& $Python @argv
if ($LASTEXITCODE -ne 0) { throw "入库失败，退出码 $LASTEXITCODE" }
