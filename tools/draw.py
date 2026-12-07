"""在画图画布上真的画一笔：坐标注入 + 像素判定。

为什么要这个：UIA 只暴露"画布"这一层（Group automation_id=image），
画上去的笔画不进控件树——探针看不见。要验证"画图能画"，
只能落到像素：注入鼠标轨迹 → 截画布 → 数变了多少像素。

输入注入走 ctypes SendInput（零依赖，和 pyautogui 在 Windows 下的底层同一套），
不引入第三方包也能跑；pyautogui/pynput 的差别只在封装与跨平台。
"""
from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as wt
import json
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageGrab

def _enable_dpi_awareness() -> None:
    """必须最先执行：否则 UIA(物理像素) 与 GDI 截图/注入(逻辑像素) 相差缩放比。"""
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # PER_MONITOR_AWARE_V2
    except Exception:
        try:
            ctypes.windll.shlwapi.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()


_enable_dpi_awareness()

user32 = ctypes.windll.user32

MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_ABSOLUTE = 0x8000
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
INPUT_MOUSE = 0


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD),
                ("dwFlags", wt.DWORD), ("time", wt.DWORD), ("dwExtraInfo", ctypes.POINTER(wt.ULONG))]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wt.DWORD), ("mi", MOUSEINPUT)]


def _send(flags: int, x: int = 0, y: int = 0) -> None:
    inp = INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(dx=x, dy=y, mouseData=0, dwFlags=flags, time=0, dwExtraInfo=None))
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def _norm(x: int, y: int) -> tuple[int, int]:
    """屏幕坐标 → SendInput 的 0..65535 归一化坐标。"""
    vx = user32.GetSystemMetrics(76)  # SM_XVIRTUALSCREEN
    vy = user32.GetSystemMetrics(77)
    vw = user32.GetSystemMetrics(78)
    vh = user32.GetSystemMetrics(79)
    nx = int(round((x - vx) * 65535 / max(1, vw - 1)))
    ny = int(round((y - vy) * 65535 / max(1, vh - 1)))
    return nx, ny


def move(x: int, y: int) -> None:
    nx, ny = _norm(x, y)
    _send(MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE, nx, ny)


def stroke(points: list[tuple[int, int]], steps: int = 24, settle: float = 0.35) -> None:
    """按下 → 沿路径插值移动 → 抬起。画图靠 mouse move 事件收点，所以必须插值。"""
    x0, y0 = points[0]
    move(x0, y0)
    time.sleep(0.05)
    _send(MOUSEEVENTF_LEFTDOWN, 0, 0)
    time.sleep(0.02)
    for (ax, ay), (bx, by) in zip(points, points[1:]):
        for i in range(1, steps + 1):
            move(int(ax + (bx - ax) * i / steps), int(ay + (by - ay) * i / steps))
            time.sleep(0.004)
    _send(MOUSEEVENTF_LEFTUP, 0, 0)
    time.sleep(settle)


# pyautogui / pynput 的封装层比 ctypes 慢半拍：按下后要留 50ms 起笔、
# 每步 ≥20ms，否则画图只落一个点（实测 5ms/步 → changed=12）。
SLOW_STEP = 0.020
SLOW_PRESS = 0.050


def stroke_pyautogui(points: list[tuple[int, int]], steps: int = 24, settle: float = 0.35) -> None:
    import pyautogui

    pyautogui.FAILSAFE = False
    pyautogui.moveTo(*points[0])
    time.sleep(SLOW_PRESS)
    pyautogui.mouseDown()
    time.sleep(SLOW_PRESS)
    for (ax, ay), (bx, by) in zip(points, points[1:]):
        for i in range(1, steps + 1):
            pyautogui.moveTo(int(ax + (bx - ax) * i / steps), int(ay + (by - ay) * i / steps), _pause=False)
            time.sleep(SLOW_STEP)
    pyautogui.mouseUp()
    time.sleep(settle)


def stroke_pynput(points: list[tuple[int, int]], steps: int = 24, settle: float = 0.35) -> None:
    from pynput.mouse import Button, Controller

    m = Controller()
    m.position = points[0]
    time.sleep(SLOW_PRESS)
    m.press(Button.left)
    time.sleep(SLOW_PRESS)
    for (ax, ay), (bx, by) in zip(points, points[1:]):
        for i in range(1, steps + 1):
            m.position = (int(ax + (bx - ax) * i / steps), int(ay + (by - ay) * i / steps))
            time.sleep(SLOW_STEP)
    m.release(Button.left)
    time.sleep(settle)


BACKENDS = {"ctypes": stroke, "pyautogui": stroke_pyautogui, "pynput": stroke_pynput}


def find_window(pid: int, frame: tuple[int, int, int, int]) -> int:
    found: list[tuple[int, int, int]] = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        r = wt.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        area = (r.right - r.left) * (r.bottom - r.top)
        if area <= 0:
            return True
        dist = max(abs(r.left - frame[0]), abs(r.top - frame[1]), abs(r.right - frame[2]), abs(r.bottom - frame[3]))
        pidv = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pidv))
        score = 0 if pidv.value == pid else 1000 + dist
        if dist <= 8:
            found.append((score, area, hwnd))
        elif pidv.value == pid:
            found.append((score, area, hwnd))
        return True

    user32.EnumWindows(cb, 0)
    if not found:
        return 0
    return sorted(found, key=lambda t: (t[0], -t[1]))[0][2]


def window_rect(hwnd: int) -> tuple[int, int, int, int]:
    r = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return (r.left, r.top, r.right, r.bottom)


def grab(box) -> Image.Image:
    return ImageGrab.grab(bbox=box, all_screens=True)


def canvas_rect(raw: dict) -> tuple[int, int, int, int]:
    """找画布的屏幕矩形：优先 automation_id=image 的 Group，退化为最大 Group。"""
    best = None

    def walk(n):
        nonlocal best
        if n.get("control_type") == "Group" and (n.get("automation_id") == "image"):
            best = n
        for c in n.get("children") or []:
            walk(c)

    walk(raw["root"])
    if best is None:
        raise SystemExit("DRAW_FAIL no canvas group (automation_id=image)")
    b = best["bounds"]
    return (b[0], b[1], b[2], b[3])


def changed(before: Image.Image, after: Image.Image) -> tuple[int, tuple[int, int, int, int] | None]:
    a = np.asarray(before.convert("RGB"), dtype=np.int16)
    b = np.asarray(after.convert("RGB"), dtype=np.int16)
    mask = (np.abs(a - b).sum(axis=2) > 12)
    n = int(mask.sum())
    if n == 0:
        return 0, None
    ys, xs = np.where(mask)
    return n, (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", required=True)
    ap.add_argument("--pid", type=int, required=True)
    ap.add_argument("--shape", default="rect", choices=["rect", "line", "zigzag"])
    ap.add_argument("--inset", type=int, default=40, help="离画布边缘的内缩像素")
    ap.add_argument("--backend", default="ctypes", choices=sorted(BACKENDS), help="输入注入实现")
    ap.add_argument("--out", default="", help="输出对比图前缀")
    a = ap.parse_args()

    raw = json.loads(Path(a.snapshot).read_text(encoding="utf-8"))
    frame = tuple(raw["root"]["bounds"])
    hwnd = find_window(a.pid, frame)
    if not hwnd:
        print("DRAW_FAIL no window")
        return 1
    user32.ShowWindow(hwnd, 5)
    user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0001 | 0x0002)
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.45)

    # 窗口可能被移动/还原过：按当前 Win32 矩形和 UIA 根框的差值平移画布
    rect = window_rect(hwnd)
    dx, dy = rect[0] - frame[0], rect[1] - frame[1]
    box = canvas_rect(raw)
    box = (box[0] + dx, box[1] + dy, box[2] + dx, box[3] + dy)
    l, t, r, b = box
    before = grab(box)

    # 画一个居中的空心矩形/对角线/折线，靠 mouse move 连续落点
    x1, y1 = l + a.inset, t + a.inset
    x2, y2 = r - a.inset, b - a.inset
    cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
    if a.shape == "rect":
        pts = [(x1, y1), (x2, y1), (x2, y2), (x1, y2), (x1, y1)]
    elif a.shape == "line":
        pts = [(x1, y1), (x2, y2)]
    else:
        pts = [(x1, cy), (cx, y1), (x2, cy), (cx, y2), (x1, cy)]

    t0 = time.perf_counter()
    BACKENDS[a.backend](pts)
    ms = (time.perf_counter() - t0) * 1000

    after = grab(box)
    n, bbox = changed(before, after)
    area = (r - l) * (b - t)
    ratio = n / area if area else 0

    if a.out:
        before.save(a.out + "_before.png")
        after.save(a.out + "_after.png")
        ov = after.copy()
        d = ImageDraw.Draw(ov)
        d.rectangle((0, 0, ov.width - 1, ov.height - 1), outline=(220, 60, 60))
        ov.save(a.out + "_overlay.png")

    user32.SetWindowPos(hwnd, -2, 0, 0, 0, 0, 0x0001 | 0x0002)
    verdict = "OK" if n > 0 else "SUSPECT"
    print(f"canvas={box} size={r - l}x{b - t} shape={a.shape} points={len(pts)} backend={a.backend} ms={ms:.0f}")
    print(f"changed_px={n} ratio={ratio:.4f} bbox={bbox}")
    print(f"DRAW changed={n} verdict={verdict}")
    return 0 if n > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
