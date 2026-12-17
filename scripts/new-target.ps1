# 新建目标档案：换产品只写 JSON，不改工具链。
#
# Usage:
#   scripts/new-target.ps1 -Name myapp -App "path:C:\Apps\myapp.exe"
#   scripts/new-target.ps1 -Name myapp -App notepad -Depth 8 -MinNodes 25
#
# 只做两件事：按默认值落一份 targets/<Name>.json（已存在就拒绝，避免覆盖别人的调参），
# 再用 gpkit 的 load_target 回读一次，字段写错当场报出来。
param(
  [Parameter(Mandatory = $true)][string]$Name,
  [Parameter(Mandatory = $true)][string]$App,
  [int]$Depth = 6,
  [int]$MinNodes = 25,
  [string]$IdentityClass = "",
  [switch]$Force
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$path = Join-Path $root "targets\$Name.json"
if ((Test-Path $path) -and -not $Force) {
  Write-Output "TARGET_FAIL $Name exists: $path（改档案请直接编辑，或加 -Force 重建）"
  exit 1
}

$exeName = if ($App.StartsWith("path:")) { [IO.Path]::GetFileName($App.Substring(5)) } else { "$App.exe" }
$doc = [ordered]@{
  name     = $Name
  app      = $App
  exe_name = $exeName
  depth    = $Depth
  min_nodes = $MinNodes
  env      = [ordered]@{}
  identity = [ordered]@{ class = $IdentityClass }
  nav      = [ordered]@{
    tab_type      = "TabItem"
    sub_suffix    = "-arrow"
    ribbon_prefix = "rb-"
    status_prefix = "sb-"
    panels        = @()
    deny_suffix   = "close"
  }
  deny     = @()
}
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $path) | Out-Null
$doc | ConvertTo-Json -Depth 6 | Set-Content $path -Encoding utf8

. (Join-Path $PSScriptRoot '_python.ps1')
$python = Resolve-GpPython
if (-not $python) { Write-Output "TARGET_FAIL $Name 找不到解释器（试过：$($GpPythonTried -join '; ')）"; exit 1 }
$env:PYTHONPATH = "$root\integrations"
& $python -c "from gpkit.target import load_target; t=load_target('$Name'); print('TARGET_OK name=%s exe=%s depth=%d identity=%r' % (t.name, t.exe_name, t.depth, t.identity))"
if ($LASTEXITCODE -ne 0) { Write-Output "TARGET_FAIL $Name 档案读不回来"; exit 1 }
exit 0
