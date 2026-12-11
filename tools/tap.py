"""按坐标点击一次：给"UIA 能看见、但点不动"的控件用。

WebView2 / Tauri（网页渲染的桌面应用）里，标签页、按钮常常只暴露元素而不支持
InvokePattern，`desk-click` 会报 `gp_invoke: E_GENERAL`。这时只能落到屏幕坐标上点。

两种取点方式，避免把坐标写死：
  --xy 320,110                     直接给屏幕坐标
  --snapshot raw.json --auto rbtab-home   取该控件矩形的中心点（推荐）

点之前先按 --pid 把窗口抬到前台，否则会点在被压住的终端上。
末行固定：TAP x=.. y=.. how=xy|auto verdict=OK

--hover 只把鼠标移过去、不按下：图标按钮的内容只能靠悬停提示（tooltip）拿到，
要先"把鼠标放上去"再回读控件树，这一步不能顺带点一下。
末行固定：HOVER x=.. y=.. how=xy|auto verdict=OK
"""
from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as wt
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from draw import MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP, _enable_dpi_awareness, _send, move  # noqa: E402

user32 = ctypes.windll.user32


def find_window_by_pid(pid: int) -> int:
    """取该进程面积最大的可见顶层窗口；找不到就返回 0。"""
    best: list[tuple[int, int]] = [(0, 0)]  # [area, hwnd]，用列表是为在回调里能赋值

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        p = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
        if p.value != pid:
            return True
        r = wt.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        area = max(0, r.right - r.left) * max(0, r.bottom - r.top)
        if area > best[0][0]:
            best[0] = (area, hwnd)
        return True

    user32.EnumWindows(cb, 0)
    return best[0][1]


def bring_to_front(hwnd: int) -> bool:
    """把窗口真正抬到前台并保持置顶，返回是否拿到前台。

    两个坑叠在一起：(1) Windows 前台锁会静默拒绝后台进程的 SetForegroundWindow，
    先点一下 ALT 键解锁再设才生效；(2) 即便设置失败，也要留在 TOPMOST，
    否则点击的坐标会落到压在它上面的编辑器/终端上——"点了没反应"就是这么来的。
    调用方点完要 drop_topmost 还原，别把窗口留在别人上面。
    """
    if not hwnd:
        return False
    user32 = ctypes.windll.user32
    # 只在最小化时还原。无条件 SW_RESTORE 会把最大化的窗口改成"还原大小"，
    # 于是快照里的窗口框（最大化，-8,-8）和这里量到的框（还原态）对不上，
    # 截图整片错位——画图那条"probe/screenshot disagree"就是这么来的。
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)   # SW_RESTORE
    else:
        user32.ShowWindow(hwnd, 5)   # SW_SHOW：不改变最大化/还原状态
    user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0001 | 0x0002)  # HWND_TOPMOST
    for _ in range(3):
        if user32.GetForegroundWindow() == hwnd:
            break
        # ALT 键按下/抬起会解除前台锁（模拟用户正在操作）
        user32.keybd_event(0x12, 0, 0, 0)
        user32.keybd_event(0x12, 0, 0x0002, 0)
        tid_self = ctypes.windll.kernel32.GetCurrentThreadId()
        tid_other = user32.GetWindowThreadProcessId(hwnd, None)
        attached = user32.AttachThreadInput(tid_self, tid_other, True)
        try:
            user32.BringWindowToTop(hwnd)
            user32.SetForegroundWindow(hwnd)
            user32.SetFocus(hwnd)
        finally:
            if attached:
                user32.AttachThreadInput(tid_self, tid_other, False)
        time.sleep(0.2)
    time.sleep(0.15)
    return user32.GetForegroundWindow() == hwnd


def point_belongs_to(x: int, y: int, pid: int) -> bool:
    """目标坐标上最上层的窗口是不是 SUT 自己的。

    为什么不只看 `GetForegroundWindow() == hwnd`：Windows 允许一个**已最小化**的窗口
    继续占着"前台句柄"（实测 VMware 窗口最小化后 GetForegroundWindow 仍是它），
    于是前台锁永远不解除、每次点击都被判成 front=0——屏幕明明是空的，工具却整轮
    no_front。判"能不能点"要看那个点上压着谁，不是看句柄字面相等。
    """
    if not pid:
        return False
    u = ctypes.windll.user32
    u.WindowFromPoint.restype = ctypes.c_void_p
    h = u.WindowFromPoint(wt.POINT(int(x), int(y)))
    while h:                                  # 点到子窗口就往上找属主进程
        owner = wt.DWORD()
        u.GetWindowThreadProcessId(ctypes.c_void_p(h), ctypes.byref(owner))
        if owner.value == pid:
            return True
        parent = u.GetAncestor(ctypes.c_void_p(h), 1)  # GA_PARENT
        if not parent or parent == h:
            break
        h = parent
    return False


def drop_topmost(hwnd: int) -> None:
    if hwnd:
        # HWND_NOTOPMOST（-2）
        ctypes.windll.user32.SetWindowPos(hwnd, -2, 0, 0, 0, 0, 0x0001 | 0x0002)


def node_center(raw_path: Path, auto: str, name: str, ctype: str, cls: str) -> tuple[int, int] | None:
    data = json.loads(raw_path.read_text(encoding="utf-8"))
    found: list[tuple[int, int, int, int]] = []
    n_found = 0  # 命中几次，含越界矩形，用于判断"唯一"

    def match(n: dict) -> bool:
        # 单维度优先：别把"标签页 开始"和"功能区标题 开始"混成两个命中。
        if auto:
            return n.get("automation_id") == auto
        # 组合维度：`rb-panel-title has-more` 是这类控件的共用样式类，两个面板标题
        # （绘制/修改）的类名一模一样，而名字又和各自的 Group 重名——单维度永远不唯一。
        # 类名 + 名字必须同时相等，比任一单维度都更严，不会把两个不同控件混成一个。
        if cls and name:
            return n.get("class_name") == cls and n.get("name") == name
        if cls:
            return n.get("class_name") == cls
        if name:
            return n.get("name") == name
        if ctype:
            return n.get("control_type") == ctype
        return False

    def walk(n: dict) -> None:
        nonlocal n_found
        if match(n):
            n_found += 1
            b = n.get("bounds") or [0, 0, 0, 0]
            if b[2] > b[0] and b[3] > b[1]:
                found.append((int(b[0]), int(b[1]), int(b[2]), int(b[3])))
        for c in n.get("children") or []:
            walk(c)

    walk(data["root"])
    if n_found != 1 or len(found) != 1:
        return None
    l, t, r, b = found[0]
    return (l + r) // 2, (t + b) // 2


def tap(x: int, y: int) -> None:
    move(x, y)
    time.sleep(0.06)
    _send(MOUSEEVENTF_LEFTDOWN, 0, 0)
    time.sleep(0.03)
    _send(MOUSEEVENTF_LEFTUP, 0, 0)
    time.sleep(0.2)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--xy", default="", help="屏幕坐标 x,y")
    ap.add_argument("--snapshot", default="", help="raw 快照，按 --auto 取控件中心")
    ap.add_argument("--auto", default="")
    ap.add_argument("--class", dest="cls", default="", help="按 CSS 类/class_name 定位（网页控件常把 ID 放在这里）")
    ap.add_argument("--name", default="")
    ap.add_argument("--type", default="")
    ap.add_argument("--pid", type=int, default=0, help="点之前把该进程的窗口抬到前台")
    ap.add_argument("--focus", action="store_true", help="只把窗口抬到前台（不点击），给「无障碍树塌了」的场景用")
    ap.add_argument("--hover", action="store_true", help="只把鼠标移到目标中心，不按下（读 tooltip 用）")
    args = ap.parse_args()

    _enable_dpi_awareness()
    hwnd = 0
    front = False
    if args.pid:
        hwnd = find_window_by_pid(args.pid)
        front = bring_to_front(hwnd)

    if args.focus:
        drop_topmost(hwnd)
        print(f"FOCUS front={int(front)} verdict=OK")
        return 0

    if args.xy:
        x, y = (int(v) for v in args.xy.split(","))
        how = "xy"
    else:
        if not args.snapshot:
            print("TAP verdict=ERR 需要 --xy 或 --snapshot")
            return 2
        pt = node_center(Path(args.snapshot), args.auto, args.name, args.type, args.cls)
        if pt is None:
            print(f"TAP verdict=ERR 定位不到唯一节点 auto={args.auto} class={args.cls} "
                  f"name={args.name} type={args.type}")
            return 1
        x, y = pt
        how = "auto"

    if args.hover:
        move(x, y)
        front = front or point_belongs_to(x, y, args.pid)
        drop_topmost(hwnd)
        print(f"HOVER x={x} y={y} how={how} front={int(bool(args.pid) and front)} verdict=OK")
        return 0
    tap(x, y)
    front = front or point_belongs_to(x, y, args.pid)
    drop_topmost(hwnd)
    print(f"TAP x={x} y={y} how={how} front={int(bool(args.pid) and front)} verdict=OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())

