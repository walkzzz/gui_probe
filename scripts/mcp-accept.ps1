# MCP 验收（P7）：像真客户端一样走 initialize → tools/list → 采集 → 定位 → 动作+diff。
# 只"能列 tools"不算过；必须真开记事本、真出 diff。
#
# Usage: scripts/mcp-accept.ps1

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Test-Path "$root\_build\native\debug\build\cli\cli.exe")) {
  Write-Output "GATE_FAIL mcp: missing cli.exe (run scripts/moon-build.ps1 first)"
  exit 1
}

$out = node "$root\mcp\smoke.mjs" 2>&1
$out | ForEach-Object { if ($_ -match "^(OK|MCP_SMOKE)") { Write-Output ("  " + $_) } }
if (($out -join "`n") -notmatch "MCP_SMOKE_PASS") {
  Write-Output "GATE_FAIL mcp: smoke did not pass"
  ($out | Select-Object -Last 4) | ForEach-Object { Write-Output ("  " + $_) }
  exit 1
}

Write-Output "GATE_PASS mcp: initialize + tools/list + launch + capture + locate + act_and_diff"
exit 0
