# 把 cli/moon.pkg 里的 LIBPATH 重写成"当前这台机器的绝对路径"。
#
# 为什么需要这一步：MoonBit 的 cc-link-flags 是直接传给 link.exe 的字面参数，
# 不做环境变量/相对路径展开；而仓库又被 clone 到不同目录（本机 C:\forGUI，
# CI 是 D:\a\gui_probe\gui_probe）。写死任何一条都会在另一台机器上 LNK1181。
# 所以让构建脚本在链接前生成，moon.pkg 只是它的落点，不是事实来源。

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$pkg = Join-Path $root 'cli\moon.pkg'
$bridge = ((Join-Path $root 'native\uia_bridge\target\debug') -replace '\\', '/')

$text = Get-Content -LiteralPath $pkg -Raw
$new = [regex]::Replace($text, '/LIBPATH:[^\s]*', '/LIBPATH:' + $bridge)
if ($new -ne $text) {
  Set-Content -LiteralPath $pkg -Value $new -Encoding utf8NoBOM
}

Write-Output "LINK_SYNCED $bridge"
