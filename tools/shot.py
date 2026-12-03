#!/usr/bin/env python3
"""探针 × 截图交叉校验。

思路：探针（UIA）给出控件树与每个节点的屏幕矩形；截图是同一时刻的真实像素。
把两者对齐后做两件事：

1. 几何一致性：每个节点矩形必须落在窗口矩形内（允许 1px 边框误差），否则说明
   树里的坐标和窗口对不上。
2. 视觉存在性：可交互节点（click/edit）的矩形里不能是一整块纯色——纯色说明这块
   区域没有控件应有的边框/文字/图标，通常是"树里有、屏幕上没有"的伪节点。

同时输出一张 overlay（把每个节点框画在截图上），供人眼复核；机器判断只做上面两条。

用法：
  python tools/shot.py --snapshot draft/paint_a.json --model draft/paint_a.txt \
      --out draft/paint_a.png --overlay draft/paint_a_overlay.png

末行固定为：
  SHOT_MATCH nodes=N in_window=N flat=K verdict=OK|SUSPECT
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path

import ctypes
import ctypes.wintypes as wt
import time

from PIL import Image, ImageDraw, ImageGrab


@dataclass
class Node:
    id: str
    role: str
    control_type: str
    name: str
    box: tuple[int, int, int, int]  # left, top, right, bottom（屏幕坐标）
    depth: int


def load_raw_nodes(path: Path) -> tuple[list[Node], tuple[int, int, int, int]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    root = data["root"]
    root_box = tuple(root["bounds"])
    out: list[Node] = []

    def walk(n: dict, depth: int) -> None:
        b = n.get("bounds") or [0, 0, 0, 0]
        out.append(
            Node(
                id=n.get("id", ""),
                role="",  # 由 model 覆盖
                control_type=n.get("control_type", ""),
                name=n.get("name", ""),
                box=(int(b[0]), int(b[1]), int(b[2]), int(b[3])),
                depth=depth,
            )
        )
        for c in n.get("children") or []:
            walk(c, depth + 1)

    walk(root, 0)
    return out, root_box


def load_roles(model_path: Path) -> dict[str, str]:
    """model 行：id|role|type|name|class|auto|x,y,w,h —— role 是 click/edit/box/text/?."""
    roles: dict[str, str] = {}
    for line in model_path.read_text(encoding="utf-8").splitlines():
        if line.startswith("model "):
            continue
        parts = line.split("|")
        if len(parts) >= 2:
            roles[parts[0]] = parts[1]
    return roles


def find_window(pid: int, frame: tuple[int, int, int, int]) -> int:
    """找目标窗口：优先同 pid，找不到再按"矩形最接近 UIA 根框"兜底。

    记事本是转发壳：launch 返回的 pid 与真正持有窗口的进程不是同一个，
    所以不能只按 pid 找，否则截图会对不上控件树。
    """
    user32 = ctypes.windll.user32
    found: list[tuple[int, int, int]] = []  # (score, area, hwnd)

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        p = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
        r = wt.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        area = (r.right - r.left) * (r.bottom - r.top)
        if area <= 0:
            return True
        dist = max(abs(r.left - frame[0]), abs(r.top - frame[1]), abs(r.right - frame[2]), abs(r.bottom - frame[3]))
        score = 0 if p.value == pid else 1000 + dist
        if dist <= 8:
            found.append((score, area, hwnd))
        elif p.value == pid:
            found.append((score, area, hwnd))
        return True

    user32.EnumWindows(cb, 0)
    if not found:
        return 0
    return sorted(found, key=lambda x: (x[0], -x[1]))[0][2]


def window_rect(hwnd: int) -> tuple[int, int, int, int]:
    r = wt.RECT()
    ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(r))
    return (r.left, r.top, r.right, r.bottom)


def bring_to_front(hwnd: int) -> None:
    """截图前把目标窗口抬到前面：否则截到的是压在上面的终端/客户端。

    只靠 SetForegroundWindow 会被前台锁静默拒绝，所以先临时置顶，
    截完再取消置顶（drop_topmost），保证截图里只有 SUT 自己。
    """
    user32 = ctypes.windll.user32
    user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0001 | 0x0002)  # HWND_TOPMOST
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.45)


def drop_topmost(hwnd: int) -> None:
    ctypes.windll.user32.SetWindowPos(hwnd, -2, 0, 0, 0, 0, 0x0001 | 0x0002)  # HWND_NOTOPMOST


def grab(box: tuple[int, int, int, int]) -> Image.Image:
    l, t, r, b = box
    return ImageGrab.grab(bbox=(l, t, r, b), all_screens=True)


def clip(box, w, h):
    l, t, r, b = box
    return max(0, l), max(0, t), min(w, r), min(h, b)


def flat_ratio(img: Image.Image, box) -> float | None:
    """返回该矩形内"同色像素占比"（1.0 表示整块纯色）。矩形太小或无效返回 None。"""
    l, t, r, b = box
    if r - l < 6 or b - t < 6:
        return None
    crop = img.crop((l, t, r, b)).convert("RGB")
    colors = crop.getcolors(maxcolors=4096)
    if colors is None:
        return 0.0  # 颜色超过 4096 种：肯定不是纯色
    total = crop.width * crop.height
    return max(count for count, _ in colors) / total


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--overlay", default="")
    ap.add_argument("--flat-max", type=float, default=0.98, help="同色占比超过它就算纯色")
    ap.add_argument("--pid", type=int, default=0, help="目标进程；给了就先把它抬到前台再截")
    args = ap.parse_args()

    raw_path = Path(args.snapshot)
    model_path = Path(args.model)
    nodes, root_box = load_raw_nodes(raw_path)
    roles = load_roles(model_path)

    # 截取范围以 UIA 根节点 bounds 为准（控件树与它同一坐标系），
    # 先用 Win32 确认窗口位置与它一致，再把窗口抬到前台避免截到别的应用。
    frame = root_box
    if args.pid:
        hwnd = find_window(args.pid, frame)
        if not hwnd:
            print(f"SHOT_MATCH nodes={len(nodes)} in_window=0 flat=0 verdict=SUSPECT")
            print(f"shot: no visible window for pid {args.pid}", file=sys.stderr)
            return 1
        bring_to_front(hwnd)
        rect = window_rect(hwnd)
        if max(abs(rect[i] - frame[i]) for i in range(4)) > 8:
            print(f"frame_mismatch uia={frame} win32={rect}")

    img = grab(frame)
    img.save(args.out)
    if args.overlay:
        overlay = img.copy()
        draw = ImageDraw.Draw(overlay)

    w, h = img.width, img.height
    ox, oy = frame[0], frame[1]

    checked = 0
    flat: list[str] = []
    out_of_window = 0
    for n in nodes:
        role = roles.get(n.id, "")
        l, t, r, b = n.box
        rel = clip((l - ox, t - oy, r - ox, b - oy), w, h)
        inside = l >= ox - 1 and t >= oy - 1 and r <= ox + w + 1 and b <= oy + h + 1
        if not inside and (r - l) > 2 and (b - t) > 2:
            out_of_window += 1
        # 只对"可点"节点做纯色检查：编辑区（Document）在空文档时本来就是一片白，
        # 把它算成"视觉缺失"会误报。
        if role == "click":
            checked += 1
            ratio = flat_ratio(img, rel)
            if ratio is not None and ratio >= args.flat_max:
                flat.append(f"{n.id}:{n.name or n.control_type}")
        if args.overlay and rel[2] > rel[0] and rel[3] > rel[1]:
            color = {"click": (220, 60, 60), "edit": (40, 140, 220), "text": (120, 120, 120)}.get(role, (80, 200, 120))
            draw.rectangle((rel[0], rel[1], rel[2] - 1, rel[3] - 1), outline=color, width=1)
    if args.overlay:
        overlay.save(args.overlay)
    if args.pid and hwnd:
        drop_topmost(hwnd)

    verdict = "OK" if out_of_window == 0 and len(flat) <= max(2, checked * 0.1) else "SUSPECT"
    print(f"shot {args.out} size={w}x{h} frame={frame}")
    print(f"nodes={len(nodes)} in_window={len(nodes) - out_of_window} interactive={checked} flat={len(flat)}")
    if flat:
        print("flat_nodes " + ", ".join(flat[:8]))
    print(f"SHOT_MATCH nodes={len(nodes)} in_window={len(nodes) - out_of_window} flat={len(flat)} verdict={verdict}")
    return 0 if verdict == "OK" else 1


if __name__ == "__main__":
    sys.exit(main())
