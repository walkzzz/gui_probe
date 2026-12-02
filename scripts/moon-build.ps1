# 构建 gui-probe：Rust 桥 + MoonBit CLI，并把 DLL 放到 exe 旁边。
#
# 为什么要这个脚本：MoonBit 原生后端在 Windows 上要求 MSVC（cl.exe + Windows SDK），
# 而 cl 通常不在 PATH。这里先进 vcvars64，再调 moon build。

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'vcvars.ps1')
$root = Split-Path -Parent $PSScriptRoot
$vs = Get-VcVarsPath

if (-not $vs) {
  Write-Output "找不到 vcvars64.bat（vswhere 也问不到 VC 工具）"
  Write-Output "请确认装有 Visual Studio C++ 组件（BuildTools 或完整 VS）。"
  exit 1
}

Write-Output '[1/3] cargo build uia_bridge'
Push-Location (Join-Path $root 'native\uia_bridge')
cargo build
if ($LASTEXITCODE -ne 0) { Pop-Location; exit $LASTEXITCODE }
Pop-Location

Write-Output '[2/3] sync link path + moon build --target native'
& (Join-Path $PSScriptRoot 'sync-link.ps1')
Write-Output ("  moon {0}" -f ((moon version) -join ' '))
cmd /c "call `"$vs`" >nul && cd /d `"$root`" && moon build --target native"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Output '[3/3] 放置 uia_bridge.dll'
$out = Join-Path $root '_build\native\debug\build\cli\cli.exe'
if (-not (Test-Path $out)) {
  Write-Output "没找到 $out，构建可能没产出 cli 包。"
  exit 1
}
Copy-Item (Join-Path $root 'native\uia_bridge\target\debug\uia_bridge.dll') (Split-Path -Parent $out) -Force

Write-Output "OK -> $out"
