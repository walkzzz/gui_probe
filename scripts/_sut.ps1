# SUT 进程归属判定：全仓只有这一处定义，谁要"开实例/关实例"都 dot-source 它。
#
# 为什么需要它（同类错第三次的收口）：
#   记事本（含 WindowsApps 打包版）是"启动器 + 真窗口进程"两段式，`gp_launch` 返回的 pid
#   通常是启动器，它很快就退了；真正承载窗口的是另一个进程。于是
#   `taskkill /PID <launch pid>` 什么也没杀到，窗口还开着，后面的"零残留"判据
#   就把这笔账算到了别人头上（历史上算到过 integrations → 假红）。
#
# 判据只有一条：**基线排除**。进段前记一次快照，出段后只认"新冒出来的"。
#   不按窗口标题判（会把用户的窗口算进来），不按"全系统同名进程"判（会把旧残留算进来），
#   不替用户杀进程（只杀自己这一段新起的）。
#
# 注意：这里不用 `$script:SutNames` 存名单。函数体内的 `$script:` 指向"函数定义所在的脚本"，
# dot-source 之后到底落在哪，取决于调用方怎么被执行——实测在 mcp-accept 里就会落空，
# 于是"残留判据"静默返回 0 条，看着永远干净。名单改成函数返回，作用域问题就没有了。
#
# 用法：
#   . "$PSScriptRoot/_sut.ps1"
#   $base = Get-SutSnapshot
#   ... 跑用例 ...
#   $left = Get-SutLeftover $base
#   if ($left.Count -gt 0) { GATE_FAIL ... }

function Get-SutNames {
  return @("notepad", "mspaint")
}

function Get-SutSnapshot {
  $h = @{}
  foreach ($n in (Get-SutNames)) {
    foreach ($p in (Get-Process -Name $n -ErrorAction SilentlyContinue)) { $h[$p.Id] = $p.ProcessName }
  }
  return $h
}

# 只返回 baseline 里没有的（= 这一段新起的）。
function Get-SutLeftover([hashtable]$baseline) {
  $out = @()
  foreach ($n in (Get-SutNames)) {
    foreach ($p in (Get-Process -Name $n -ErrorAction SilentlyContinue)) {
      if (-not $baseline.ContainsKey($p.Id)) {
        $out += [pscustomobject]@{ pid = $p.Id; name = $p.ProcessName; title = $p.MainWindowTitle }
      }
    }
  }
  return $out
}

function Format-SutList($items) {
  if (-not $items -or @($items).Count -eq 0) { return "-" }
  return (@($items) | ForEach-Object { "$($_.name)#$($_.pid)" }) -join ","
}

# 清掉本段新起的那些（收尾用）。返回仍未关掉的。
function Clear-SutLeftover([hashtable]$baseline) {
  $left = @(Get-SutLeftover $baseline)
  if ($left.Count -eq 0) { return @() }
  foreach ($p in $left) { Stop-Process -Id $p.pid -Force -ErrorAction SilentlyContinue }
  Start-Sleep -Milliseconds 400
  return @(Get-SutLeftover $baseline)
}

# 记事本的"会话恢复"状态：TabState 一个标签一个文件，WindowState 一个窗口两个文件。
# 每次 taskkill 掉一个草稿窗口，它就留下一条；跑了几百轮用例之后这里积了几百个，
# 记事本启动时要挨个恢复 —— 实测冷启动从 1–2s 变成 8–16s，而且会时不时"打开很慢、
# 树里只有壳"。这不是"某个脚本忘了关"，是**收尾只关了进程、没清它会带到下一轮的状态**。
#
# 只在"开实例之前"清（prologue），不在收尾清：收尾清会把用户自己没保存的标签一起扬了。
# 返回清掉了多少个文件，给调用方报账用。
function Clear-NotepadState {
  $n = 0
  $root = Join-Path $env:LOCALAPPDATA "Packages"
  foreach ($d in (Get-ChildItem $root -Directory -Filter "Microsoft.WindowsNotepad_*" -ErrorAction SilentlyContinue)) {
    foreach ($sub in @("TabState", "WindowState")) {
      $p = Join-Path $d.FullName (Join-Path "LocalState" $sub)
      if (-not (Test-Path $p)) { continue }
      foreach ($f in (Get-ChildItem $p -File -ErrorAction SilentlyContinue)) {
        Remove-Item -LiteralPath $f.FullName -Force -ErrorAction SilentlyContinue
        if (-not (Test-Path $f.FullName)) { $n++ }
      }
    }
  }
  return $n
}