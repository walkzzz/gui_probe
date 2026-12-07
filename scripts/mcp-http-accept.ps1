# MCP HTTP 验收（P7）：Streamable HTTP 一轮 + 鉴权/Origin/session 的反向用例。
# 收尾由服务端在 DELETE / 空闲回收 / 退出时自己做（core.mjs 的 close），这里只验证"确实关掉了"。
#
# Usage: scripts/mcp-http-accept.ps1

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
. "$PSScriptRoot/_sut.ps1"
$null = Clear-NotepadState

if (-not (Test-Path "$root\_build\native\debug\build\cli\cli.exe")) {
  Write-Output "GATE_FAIL mcp-http: missing cli.exe (run scripts/moon-build.ps1 first)"
  exit 1
}

$base = Get-SutSnapshot
$out = node "$root\mcp\http-smoke.mjs" 2>&1
$out | ForEach-Object { if ($_ -match "^(OK|MCP_HTTP)") { Write-Output ("  " + $_) } }

if (($out -join "`n") -notmatch "MCP_HTTP_SMOKE_PASS") {
  Write-Output "GATE_FAIL mcp-http: smoke did not pass"
  ($out | Select-Object -Last 4) | ForEach-Object { Write-Output ("  " + $_) }
  [void](Clear-SutLeftover $base)
  exit 1
}

$left = @(Get-SutLeftover $base)
if ($left.Count -gt 0) {
  $names = Format-SutList $left
  [void](Clear-SutLeftover $base)
  Write-Output "GATE_FAIL mcp-http: leftover $names（DELETE session 之后实例还在）"
  exit 1
}

Write-Output "GATE_PASS mcp-http: 401/403/404 + initialize/session + tools + act_and_diff + DELETE leftover=0"
exit 0