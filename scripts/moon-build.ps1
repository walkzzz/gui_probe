# 构建 gui-probe：Rust 桥 + MoonBit CLI，并把 DLL 放到 exe 旁边。
#
# 为什么要这个脚本：MoonBit 原生后端在 Windows 上要求 MSVC（cl.exe + Windows SDK），
# 而 cl 通常不在 PATH。这里先进 vcvars64，再调 moon build。

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$vs = 'C:\Program Files (x86)\Microsoft Visual Studio\18\BuildTools\VC\Auxiliary\Build\vcvars64.bat'

if (-not (Test-Path $vs)) {
  Write-Output "找不到 vcvars64.bat: $vs"
  Write-Output "请确认 BuildTools 已安装 C++ 组件，或把脚本里的路径改成你的。"
  exit 1
}

Write-Output '[1/3] cargo build uia_bridge'
Push-Location (Join-Path $root 'native\uia_bridge')
cargo build
if ($LASTEXITCODE -ne 0) { Pop-Location; exit $LASTEXITCODE }
Pop-Location

Write-Output '[2/3] moon build --target native'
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
