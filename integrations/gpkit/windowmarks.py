""""这个前台窗口是不是我们自己人"——一句话判据，两个地方共用。

为什么单独成文件：采集层（`gpkit.gp`）要在抬前台失败时决定"能不能动它"，
度量层（`tools/quality.py`）要在记账时决定"这条红归谁"。两处若各写一份特征词表，
迟早一份改了另一份没改，于是工具把"自己抢了前台"记成产品缺陷——0.1.52 就这么错过一次。

判据只认"人能改的那一类"：终端/控制台/命令提示符。认出是自己人之后，本工具
最多**让自己那个控制台让开**（`ShowWindow(SW_MINIMIZE)`），绝不碰别人的窗口。
"""
from __future__ import annotations

# 标题特征：管理员 PowerShell 的标题是"管理员: Windows PowerShell"，Windows Terminal 是
# "… - Windows Terminal"，cmd 是"命令提示符"。都按小写包含匹配。
SELF_WINDOW_MARKERS = (
    "windows powershell", "powershell", "pwsh",
    "命令提示符", "command prompt", "cmd.exe",
    "windows terminal", "windows 终端", "conhost",
    # 本项目的 runner 自己的窗口（都是有意识起的，出现在前台就是操作者没让开）
    "gui-probe", "gui_probe", "probe-run",
)


def is_self_window_title(title: str) -> bool:
    """标题像不像"我们自己的终端"。空标题一律 False——不认识的不算自己人。"""
    t = (title or "").strip().lower()
    if not t:
        return False
    return any(m in t for m in SELF_WINDOW_MARKERS)