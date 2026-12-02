# 跑 MoonBit 侧全链路自检（doctor / tree）。
#
# 前置：scripts\moon-build.ps1 已经跑过，DLL 在 exe 旁边。

param(
  [ValidateSet('doctor', 'tree')]
  [string]$Cmd = 'doctor'
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $root '_build\native\debug\build\cli\cli.exe'

if (-not (Test-Path $exe)) {
  Write-Output "还没构建：$exe。先跑 scripts\moon-build.ps1。"
  exit 2
}

# 记事本会留一个无窗口的后台进程，收尾统一清掉，避免下轮 bind 到旧窗口。
try {
  & $exe $Cmd
} finally {
  Get-Process notepad -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
}
