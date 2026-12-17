# Gate: 同名文件劫持标准库。判据本体在 tools/check_shadow.py（纯函数，可被契约测试钉住），
# 这里只负责用哪个解释器、扫哪些目录、把结论翻成门禁语言。
#
# 为什么会需要这条门禁：draft/_exp/grp.py 让 `import grp`（pathlib 内部会用到）跑到草稿
# 脚本上，于是每个从那个目录启动的 Python 都先打两行 `old uniq`，hist 空时还 IndexError。
# 它不报错、只是**安静地跑别人的代码**——按行解析报告的脚本会因此读到假数据。
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

# 解释器：交给 _python.ps1 统一解析（平台会重建运行时目录，写死路径会整批失效）
. (Join-Path $PSScriptRoot '_python.ps1')
$py = Resolve-GpPython
if (-not $py) {
  Write-Output "SHADOW_FAIL reason=python-missing（设 GP_PYTHON 指向解释器；试过：$($GpPythonTried -join '; ')）"
  exit 1
}

$env:PYTHONIOENCODING = "utf-8"
# 两遍扫描：仓库（撞名就红）与草稿区（只警告）。draft 从仓库那遍里排除，
# 否则同一处撞名会被同时算成"失败"和"警告"，读的人分不清该不该拦发版。
& $py (Join-Path $root "tools\check_shadow.py") `
  --root $root --exclude draft --warn-root (Join-Path $root "draft")
$code = $LASTEXITCODE
if ($code -ne 0) { exit $code }
exit 0