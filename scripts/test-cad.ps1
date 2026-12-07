# CAD 回归的薄封装：真正的流程在 scripts/test-product.ps1（模板），这里只固定目标档案。
#
# Usage: scripts/test-cad.ps1 [-SkipCapture] [-Exe "path:C:\...\cad.exe"] [-MaxSub 0]
# 末行固定：PRODUCT_PASS target=cad passed=N pages=M points=K leftover=0

param(
  [string]$Exe = "",
  [switch]$SkipCapture,
  [switch]$KillForeign,
  [int]$MaxSub = 2
)

$ErrorActionPreference = "Stop"
$script = Join-Path $PSScriptRoot "test-product.ps1"
$argv = @("-Target", "cad", "-MaxSub", "$MaxSub")
if ($Exe) { $argv += @("-Exe", $Exe) }
if ($SkipCapture) { $argv += "-SkipCapture" }
if ($KillForeign) { $argv += "-KillForeign" }
& pwsh -NoProfile -File $script @argv
exit $LASTEXITCODE
