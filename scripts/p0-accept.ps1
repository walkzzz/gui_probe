# P0 验收：编译 Rust 桥并跑 11 条检查（记事本）。
# 产物：tests/golden/p0-report.json、draft/_p0/tree.json、draft/_p0/p0.png

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot

Push-Location (Join-Path $root 'native\uia_bridge')
cargo build --bin p0check
if ($LASTEXITCODE -ne 0) { Pop-Location; exit $LASTEXITCODE }

& .\target\debug\p0check.exe @args
$code = $LASTEXITCODE
Pop-Location

Write-Output "p0check 退出码 = $code"
exit $code
