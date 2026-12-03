"""gui-probe 的 Python 客户端：pytest 与 Robot Framework 共用这一份。

只做"薄封装"：每次调用都起一个 cli 进程，不常驻、不持有句柄；pid 是唯一状态。
这样 pytest 用例、Robot 关键字、CI 里随手写的脚本，行为完全一致。
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / "_build" / "native" / "debug" / "build" / "cli" / "cli.exe"
SHOT = ROOT / "tools" / "shot.py"


@dataclass
class Snap:
    nodes: int
    raw: Path
    model: Path
    text: str


class ProbeError(RuntimeError):
    pass


class Probe:
    """一个应用实例。pytest fixture / Robot suite 各管自己的生命周期。"""

    def __init__(self, app: str = "notepad", workdir: Path | None = None):
        if not CLI.exists():
            raise ProbeError(f"cli.exe 不存在：{CLI}（先跑 scripts/moon-build.ps1）")
        self.app = app
        self.pid = 0
        self.workdir = Path(workdir) if workdir else ROOT / "draft" / "integrations" / app
        self.workdir.mkdir(parents=True, exist_ok=True)
        self._seq = 0
        self._started = 0.0
        self._frame = None
        self._title = ""

    # ---- 基础调用 ----
    def _run(self, *args: str, timeout: int = 40) -> str:
        r = subprocess.run(
            [str(CLI), *args],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding="utf-8",
            errors="replace",
        )
        out = ((r.stdout or "") + (r.stderr or "")).strip()
        if r.returncode != 0 or out.startswith("ERR"):
            raise ProbeError(f"{' '.join(args)} -> {out}")
        return out

    def launch(self) -> int:
        out = self._run("desk-launch", self.app)
        m = re.search(r"pid=(\d+)", out)
        if not m:
            raise ProbeError(f"launch 没返回 pid：{out}")
        self.pid = int(m.group(1))
        self._started = time.time()
        return self.pid

    def snap(self, tag: str = "snap") -> Snap:
        self._seq += 1
        raw = self.workdir / f"{tag}_{self._seq}.json"
        model = self.workdir / f"{tag}_{self._seq}.txt"
        out = self._run("desk-snap", str(self.pid), str(raw), str(model))
        m = re.search(r"nodes=(\d+)", out)
        # 新建实例偶尔只抓到根节点（窗口还没长出子控件），重采几次再判。
        for _ in range(3):
            if m and int(m.group(1)) > 1:
                break
            time.sleep(0.3)
            out = self._run("desk-snap", str(self.pid), str(raw), str(model))
            m = re.search(r"nodes=(\d+)", out)
        if self._frame is None:
            root = json.loads(Path(raw).read_text(encoding="utf-8"))["root"]
            self._frame = tuple(root["bounds"])
            self._title = root.get("name") or ""
        return Snap(int(m.group(1)) if m else 0, raw, model, model.read_text(encoding="utf-8"))

    def locate(self, auto: str = "", name: str = "", control_type: str = "") -> str:
        return self._run("desk-locate", str(self.pid), auto, name, control_type)

    def locate_count(self, auto: str = "", name: str = "", control_type: str = "") -> int:
        """同 locate_hits，但"没命中"返回 0 而不是抛异常：给状态相关控件留跳过的余地。"""
        r = subprocess.run(
            [str(CLI), "desk-locate", str(self.pid), auto, name, control_type],
            cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
        )
        m = re.search(r"hits=(\d+)", (r.stdout or "") + (r.stderr or ""))
        return int(m.group(1)) if m else 0

    def locate_hits(self, auto: str = "", name: str = "", control_type: str = "") -> int:
        out = self.locate(auto, name, control_type)
        m = re.search(r"hits=(\d+)", out)
        if not m:
            raise ProbeError(f"locate 输出不可解析：{out}")
        return int(m.group(1))

    def click(self, auto: str = "", name: str = "", control_type: str = "") -> str:
        return self._run("desk-click", str(self.pid), auto, name, control_type)

    def type_text(self, text: str) -> str:
        return self._run("desk-set", str(self.pid), text)

    def diff(self, before: Snap, after: Snap) -> dict:
        out = self._run("desk-diff", str(before.raw), str(after.raw))
        m = re.search(r"diff nodes=(\d+)->(\d+) added=(\d+) removed=(\d+) changed=(\d+)", out)
        if not m:
            raise ProbeError(f"diff 输出不可解析：{out.splitlines()[0] if out else ''}")
        keys = ("before_nodes", "after_nodes", "added", "removed", "changed")
        return dict(zip(keys, map(int, m.groups())))

    def run_case(self, case: Path, report: Path) -> str:
        return self._run("case", str(case), str(report))

    # ---- 截图交叉校验 ----
    def shot(self, snap: Snap, tag: str = "shot") -> dict:
        """截图 + overlay，返回 SHOT_MATCH 的字段。"""
        out_png = self.workdir / f"{tag}.png"
        overlay = self.workdir / f"{tag}_overlay.png"
        def once() -> str:
            r = subprocess.run(
                [
                    sys.executable,
                    str(SHOT),
                "--snapshot",
                str(snap.raw),
                "--model",
                str(snap.model),
                "--out",
                str(out_png),
                "--overlay",
                str(overlay),
                    "--pid",
                    str(self.pid),
                ],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            return ((r.stdout or "") + (r.stderr or "")).strip()

        # 前台锁/窗口动画会让第一张截到别的窗口，SUSPECT 时重试一次。
        out = once()
        if "verdict=SUSPECT" in out:
            time.sleep(0.4)
            out = once()
        m = re.search(r"SHOT_MATCH nodes=(\d+) in_window=(\d+) flat=(\d+) verdict=(\w+)", out)
        if not m:
            raise ProbeError(f"shot 输出不可解析：{out}")
        return {
            "nodes": int(m.group(1)),
            "in_window": int(m.group(2)),
            "flat": int(m.group(3)),
            "verdict": m.group(4),
            "png": str(out_png),
            "overlay": str(overlay),
            "raw_output": out,
        }

    def close(self) -> int:
        """关掉本次 launch 造成的所有进程，返回强杀数量。

        记事本是转发壳：launch 返回的 pid 不是持有窗口的那个进程，
        只 taskkill 它窗口会留下来。所以按"进程名 + 启动时间晚于本次 launch"
        收尾，既不误杀用户自己开的应用，也不留残窗。
        """
        killed = 0
        if self.pid:
            subprocess.run(["taskkill", "/PID", str(self.pid), "/F"],
                           capture_output=True, text=True)
            killed += 1

        try:
            import psutil
        except ImportError:
            self.pid = 0
            return killed

        # 只杀"本次窗口所属进程"：按窗口标题精确匹配拿 pid，
        # 不用"启动时间"这类粗条件，避免误杀用户随后自己开的同类应用。
        names = {"notepad.exe", "mspaint.exe"}
        victims = []
        seen = set()
        for pid in self._target_pids():
            try:
                proc = psutil.Process(pid)
                if proc.name().lower() in names:
                    victims.append(proc)
                    seen.add(pid)
            except psutil.Error:
                pass
        # 兜底：本次 launch 之后起来的同类进程也收掉。
        # 记事本/画图都是"壳进程 + 窗口进程"，只按标题匹配会漏掉没有窗口的壳。
        if self._started:
            for proc in psutil.process_iter(["name", "create_time"]):
                if (proc.info["name"] or "").lower() not in names:
                    continue
                if proc.pid in seen:
                    continue
                if (proc.info["create_time"] or 0) < self._started - 1:
                    continue
                victims.append(proc)

        for proc in victims:
            try:
                proc.terminate()
            except psutil.Error:
                pass
        gone, alive = psutil.wait_procs(victims, timeout=2)
        for proc in alive:
            try:
                proc.kill()
            except psutil.Error:
                pass
        killed += len(victims)

        self.pid = 0
        self._frame = None
        for _ in range(20):
            if not self._window_alive():
                break
            time.sleep(0.1)
        else:
            raise ProbeError(f"close 后仍残留 {self._title or '目标'} 窗口")
        return killed

    def _target_pids(self) -> set[int]:
        """枚举可见窗口，取标题等于本次根节点名称的那些 pid。"""
        if not self._title:
            return set()
        out: set[int] = set()
        user32 = ctypes.windll.user32

        @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
        def cb(hwnd, _):
            if not user32.IsWindowVisible(hwnd):
                return True
            n = user32.GetWindowTextLengthW(hwnd)
            if n <= 0:
                return True
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            if buf.value == self._title:
                pid = wt.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                out.add(pid.value)
            return True

        user32.EnumWindows(cb, 0)
        return out

    def _window_alive(self) -> bool:
        """按标题/矩形确认目标窗口确实没了。"""
        if not self._title:
            return False
        user32 = ctypes.windll.user32
        found = []

        @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
        def cb(hwnd, _):
            if not user32.IsWindowVisible(hwnd):
                return True
            n = user32.GetWindowTextLengthW(hwnd)
            if n <= 0:
                return True
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            if buf.value == self._title:
                found.append(hwnd)
            return True

        user32.EnumWindows(cb, 0)
        return bool(found)

    def __enter__(self) -> "Probe":
        self.launch()
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def model_nodes(text: str) -> list[dict]:
    """把 model wire 解析成节点字典（id/role/type/name/class/auto/bounds）。"""
    out: list[dict] = []
    for line in text.splitlines():
        if not line or line.startswith("model "):
            continue
        p = line.split("|")
        if len(p) < 7:
            continue
        b = p[6].split(",")
        if len(b) != 4:
            continue
        out.append(
            {
                "id": p[0],
                "role": p[1],
                "type": p[2],
                "name": p[3],
                "class": p[4],
                "auto": p[5],
                "bounds": tuple(int(x) for x in b),
            }
        )
    return out
