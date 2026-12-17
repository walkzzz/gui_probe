# 解释器解析：一处决定，全部复用。
#
# 为什么要它（0.1.54）：解释器的绝对路径被写死在 6 个脚本里，指向
# `sandbox_runtime\bases\<hash>\python\python.exe`。这个 hash 是平台自己的目录名，
# 平台重建运行时它就换了——于是所有脚本同时 ADMIT_FAIL / GATE_FAIL，
# 而代码一行没动。**仪器的地址不能当成仪器的身份。**
#
# 解析顺序（显式 > 常规 > 兜底）：
#   1. `$env:GP_PYTHON` —— 人明确指定的，永远优先
#   2. PATH 上的 `python`
#   3. `sandbox_runtime\bases\*\python\python.exe` —— 按名字倒序，新的先试
#
# 判据不是"文件存在"，而是**真能 import 需要的模块**：一个装不上依赖的解释器，
# 和没有解释器等价，只是失败得更晚（表现为一堆奇怪的 ImportError）。
# 成功时静默（各脚本自己决定说什么），失败时把每个候选与原因留在 $GpPythonTried 里。

function Resolve-GpPython {
    param(
        [string[]]$Modules = @('pytest'),
        [string]$MinVersion = ''
    )
    $req = if ($Modules.Count -gt 0) { $Modules -join ', ' } else { '' }
    $cands = New-Object System.Collections.Generic.List[string]
    if ($env:GP_PYTHON) { $cands.Add($env:GP_PYTHON) }
    $onPath = Get-Command python -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($onPath -and $onPath.Source) { $cands.Add($onPath.Source) }
    $bases = Join-Path $env:LOCALAPPDATA 'Doubao\User Data\sandbox_runtime\bases'
    if (Test-Path -LiteralPath $bases) {
        Get-ChildItem -LiteralPath $bases -Directory -ErrorAction SilentlyContinue |
            Sort-Object Name -Descending |
            ForEach-Object { $cands.Add((Join-Path $_.FullName 'python\python.exe')) }
    }

    $tried = @()
    foreach ($p in $cands) {
        if (-not $p) { continue }
        if (-not (Test-Path -LiteralPath $p)) { $tried += "$p（不存在）"; continue }
        if ($req) {
            & $p -c "import $req" 2>&1 | Out-Null
            if ($LASTEXITCODE -ne 0) { $tried += "$p（缺 $req）"; continue }
        }
        if ($MinVersion) {
            $v = (& $p -c "import sys;print('%d.%d' % sys.version_info[:2])" 2>&1 | Out-String).Trim()
            if ([version]$v -lt [version]$MinVersion) { $tried += "$p（版本 $v < $MinVersion）"; continue }
        }
        $script:GpPythonTried = $tried
        return $p
    }
    $script:GpPythonTried = $tried
    return $null
}

function Get-GpPythonVersion {
    param([string]$Python)
    if (-not $Python) { return '' }
    return ((& $Python -c "import sys;print(sys.version.split()[0])" 2>&1 | Out-String).Trim())
}
