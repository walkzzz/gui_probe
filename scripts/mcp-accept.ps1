# MCP 验收（P7）：像真客户端一样走 initialize → tools/list → 采集 → 定位 → 动作+diff。
# 只"能列 tools"不算过；必须真开记事本、真出 diff。
# 而且必须有 gp_close：开得出实例、关得掉实例，才算这一段是干净的。
#
# Usage: scripts/mcp-accept.ps1

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
. "$PSScriptRoot/_sut.ps1"
$null = Clear-NotepadState

if (-not (Test-Path "$root\_build\native\debug\build\cli\cli.exe")) {
  Write-Output "GATE_FAIL mcp: missing cli.exe (run scripts/moon-build.ps1 first)"
  exit 1
}

$base = Get-SutSnapshot
$out = node "$root\mcp\smoke.mjs" 2>&1
$out | ForEach-Object { if ($_ -match "^(OK|MCP_SMOKE)") { Write-Output ("  " + $_) } }

if (($out -join "`n") -notmatch "MCP_SMOKE_PASS") {
  Write-Output "GATE_FAIL mcp: smoke did not pass"
  ($out | Select-Object -Last 4) | ForEach-Object { Write-Output ("  " + $_) }
  [void](Clear-SutLeftover $base)
  exit 1
}

# 残留当场判，不留给下一个门禁去撞见。判据是基线排除，不是"谁的 pid"。
$left = @(Get-SutLeftover $base)
if ($left.Count -gt 0) {
  $names = Format-SutList $left
  [void](Clear-SutLeftover $base)
  Write-Output "GATE_FAIL mcp: leftover $names（gp_close 之后仍有实例，冒烟的收尾没生效）"
  exit 1
}

Write-Output "GATE_PASS mcp: initialize + tools/list + launch + capture + locate + act_and_diff + close leftover=0"
exit 0