# 找一个可用的 vcvars64.bat，而不是把某台机器的安装路径写死。
#
# 本地是 BuildTools 18，GitHub 的 windows-latest runner 是 VS 2022 Enterprise，
# 两者路径不同，但 vswhere 都能问出来。找不到就回落到本机的已知路径，
# 让错误消息仍然具体（"你的机器上确实没有 MSVC"），而不是"脚本挂了"。

function Get-VcVarsPath {
  $x86 = ${env:ProgramFiles(x86)}
  if (-not $x86) { $x86 = "C:\Program Files (x86)" }
  $vswhere = Join-Path $x86 "Microsoft Visual Studio\Installer\vswhere.exe"

  $cands = @()
  if ($env:VSINSTALLDIR) {
    $cands += (Join-Path $env:VSINSTALLDIR "VC\Auxiliary\Build\vcvars64.bat")
  }
  if (Test-Path $vswhere) {
    $inst = & $vswhere -latest -prerelease -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
    if ($inst) { $cands += (Join-Path $inst.Trim() "VC\Auxiliary\Build\vcvars64.bat") }
  }
  $cands += "C:\Program Files (x86)\Microsoft Visual Studio\18\BuildTools\VC\Auxiliary\Build\vcvars64.bat"
  $cands += "C:\Program Files\Microsoft Visual Studio\2022\Enterprise\VC\Auxiliary\Build\vcvars64.bat"

  foreach ($c in $cands) {
    if ($c -and (Test-Path $c)) { return $c }
  }
  return $null
}
