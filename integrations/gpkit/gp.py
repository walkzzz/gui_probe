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

from .windowmarks import is_self_window_title


ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / "_build" / "native" / "debug" / "build" / "cli" / "cli.exe"
SHOT = ROOT / "tools" / "shot.py"

# DPI 感知必须在进程早期定下来：悬停要靠 SetCursorPos 移鼠标，非感知进程给的是
# 逻辑坐标，125%/150% 缩放下会落在别的控件上（量出来的提示就成了别人的）。
# 子进程 tap.py / shot.py 各自也会设，这里管的是本进程自己动手的那一次。
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)      # PER_MONITOR_AWARE_V2
except Exception:                                        # noqa: BLE001 - 老系统没有 shcore
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:                                    # noqa: BLE001 - 设不上就按原样跑，不阻断
        pass


@dataclass
class Snap:
    nodes: int
    raw: Path
    model: Path
    text: str


class ProbeError(RuntimeError):
    pass


def _label(app: str) -> str:
    """目录名用的短标签：内置名原样，路径模式取 exe 主干并去掉非法字符。"""
    if app.startswith("path:"):
        stem = Path(app[5:]).stem
    else:
        stem = app
    return re.sub(r"[^0-9A-Za-z_.\u4e00-\u9fff-]", "_", stem)[:40] or "app"


def _exe_name(app: str) -> str:
    """收尾时按进程名匹配：内置名对应系统 exe，路径模式取给定的文件名。"""
    if app.startswith("path:"):
        return Path(app[5:]).name.lower()
    return {"paint": "mspaint.exe"}.get(app, "notepad.exe")


def _locators(auto: str, name: str, cls: str) -> list[list[str]]:
    """按哪个维度去控件树里找它，顺序就是尝试顺序。

    类名+名字一起用：共用样式类（两个面板标题同一个 class）或名字与容器重名时，
    任何单维度都不唯一，只有组合能指到那一个控件。放在 name/cls 前面试，
    命中最快、也最难误点。
    """
    attempts: list[list[str]] = []
    if auto:
        attempts.append(["--auto", auto])
    if cls and name and cls != auto:
        attempts.append(["--class", cls, "--name", name])
    if name:
        attempts.append(["--name", name])
    if cls and cls != auto:
        attempts.append(["--class", cls])
    return attempts


class Probe:
    """一个应用实例。pytest fixture / Robot suite 各管自己的生命周期。"""

    def __init__(self, app: str = "notepad", workdir: Path | None = None, depth: int = 6):
        if not CLI.exists():
            raise ProbeError(f"cli.exe 不存在：{CLI}（先跑 scripts/moon-build.ps1）")
        self.app = app
        self.pid = 0
        # WebView2/Tauri 这类应用要多穿几层才到 DOM，桌面控件 6 层就够。
        self.depth = max(1, min(24, int(depth)))
        # app 可以是内置名（notepad/paint），也可以是 path:<绝对路径>.exe；
        # 后者进不了目录名（有冒号和反斜杠），统一取 exe 主干做标签。
        self.label = _label(app)
        self.exe_name = _exe_name(app)
        self.workdir = Path(workdir) if workdir else ROOT / "draft" / "integrations" / self.label
        self.workdir.mkdir(parents=True, exist_ok=True)
        self._seq = 0
        # 最近一次"抬不起前台"时挡在前面的窗口标题。诊断要挂着它一路传出去：
        # 只记 no_front 的话，人只能猜是系统弹窗还是自己的虚拟机窗口。
        self.last_blocker = ""
        self._started = 0.0
        self._frame = None
        self._title = ""
        # 实例身份：pid -> 创建时间。光有 pid 或 exe 名都不足以证明"这个进程是我开的"——
        # pid 会被复用，exe 名会把用户自己开着的同一个应用算成我的（然后被收尾杀掉）。
        self._own: dict[int, float] = {}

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
        self._claim(self.pid)
        self._wait_tree()
        return self.pid

    # ---- 实例归属 ----
    def _claim(self, pid: int) -> None:
        """登记一个进程为"本次实例"：记 (pid, 创建时间)，并把它当前的子孙一起登记。

        记事本/画图是"壳进程 + 窗口进程"两个 pid；Tauri 还有 WebView2 子进程。
        登记创建时间是为了让 `own_pids()` 能分辨"同一个 pid 号被系统复用给了别人"。
        """
        try:
            import psutil
        except ImportError:
            return
        try:
            root = psutil.Process(pid)
            self._own[root.pid] = root.create_time()
            for child in root.children(recursive=True):
                self._own[child.pid] = child.create_time()
        except psutil.Error:
            pass

    def own_pids(self) -> set[int]:
        """仍活着的、属于本次实例的进程。

        判定两条：身份 (pid, 创建时间) 命中；或父进程链能追到已登记的 pid（子进程后补登记）。
        创建时间不对的同一 pid 号一律不认——那已经是别人的进程了。
        """
        try:
            import psutil
        except ImportError:
            return set()
        if not self._own:
            return set()
        own: set[int] = set()
        table = {}
        for proc in psutil.process_iter(["pid", "ppid", "create_time"]):
            table[proc.info["pid"]] = (proc.info["ppid"], proc.info["create_time"] or 0.0)
        for pid, (_ppid, ctime) in table.items():
            if pid in self._own and abs(self._own[pid] - ctime) < 0.5:
                own.add(pid)
        # 窗口进程/渲染进程可能是登记之后才 fork 出来的，按父链补认
        changed = True
        while changed:
            changed = False
            for pid, (ppid, _ctime) in table.items():
                if pid not in own and ppid in own:
                    own.add(pid)
                    changed = True
        return own

    def _owns_pid(self, pid: int) -> bool:
        """单个 pid 是否还是"我登记的那个进程"（pid 号在册且创建时间对得上）。"""
        if pid not in self._own:
            return False
        try:
            import psutil
            return abs(self._own[pid] - psutil.Process(pid).create_time()) < 0.5
        except Exception:
            return False

    def foreign_pids(self) -> list[int]:
        """同名但不是本次实例的进程：用户自己开的那份，绝不能替用户杀掉。"""
        try:
            import psutil
        except ImportError:
            return []
        own = self.own_pids()
        out = []
        for proc in psutil.process_iter(["pid", "name"]):
            if (proc.info["name"] or "").lower() != self.exe_name:
                continue
            if proc.info["pid"] in own:
                continue
            out.append(proc.info["pid"])
        return out

    def _wait_tree(self, deadline_s: float = 8.0) -> None:
        """等窗口把子控件长出来。

        launch 刚返回时 UIA 树常常只有根节点，此时 locate/click 会"0 命中"或点到空气。
        等待只做在这一处，用例和 Robot 关键字都不必各自 sleep。
        """
        end = time.time() + deadline_s
        last = 0
        while time.time() < end:
            try:
                last = self.snap("ready").nodes
            except (ProbeError, subprocess.TimeoutExpired):
                last = 0
            if last > 1:
                return
            time.sleep(0.2)
        raise ProbeError(f"launch 后控件树迟迟没长出来（nodes={last}）")

    def snap(self, tag: str = "snap") -> Snap:
        self._seq += 1
        raw = self.workdir / f"{tag}_{self._seq}.json"
        model = self.workdir / f"{tag}_{self._seq}.txt"
        out = self._run("desk-snap", str(self.pid), str(raw), str(model), str(self.depth))
        m = re.search(r"nodes=(\d+)", out)
        # 新建实例偶尔只抓到根节点（窗口还没长出子控件），重采几次再判。
        for _ in range(3):
            if m and int(m.group(1)) > 1:
                break
            time.sleep(0.3)
            out = self._run("desk-snap", str(self.pid), str(raw), str(model), str(self.depth))
            m = re.search(r"nodes=(\d+)", out)
        if self._frame is None:
            root = json.loads(Path(raw).read_text(encoding="utf-8"))["root"]
            self._frame = tuple(root["bounds"])
            self._title = root.get("name") or ""
        return Snap(int(m.group(1)) if m else 0, raw, model, model.read_text(encoding="utf-8"))

    def locate(self, auto: str = "", name: str = "", control_type: str = "") -> str:
        return self._run("desk-locate", str(self.pid), auto, name, control_type)

    def focus(self) -> bool:
        """把 SUT 窗口抬到前台，不点击。

        WebView2 的无障碍树在窗口失去前台时会"断连即收"，缩回十几个壳节点；
        这时 snap 出来的树里没有业务控件，坐标也无从取。抬一下前台树就长回来。
        """
        r = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "tap.py"), "--focus", "--pid", str(self.pid)],
            cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
        )
        out = (r.stdout or "") + (r.stderr or "")
        return "FOCUS front=1 verdict=OK" in out

    def foreground_title(self) -> str:
        """当前前台窗口的标题。只在"抬前台被拒"时读，用来说明是谁挡住了 SUT。"""
        try:
            u = ctypes.windll.user32
            h = u.GetForegroundWindow()
            buf = ctypes.create_unicode_buffer(256)
            u.GetWindowTextW(h, buf, 256)
            return (buf.value or "")[:60]
        except Exception:  # noqa: BLE001
            return ""

    def blocker_is_own_console(self) -> bool:
        """占着前台的，就是本进程自己的那个控制台窗口吗？

        这是"谁抢了前台"的**量出来的**答案，不是猜的：`GetConsoleWindow()` 给的是
        本进程挂着的控制台句柄，和前台句柄一比就知道。0.1.52 那次四条红全是这样来的
        ——跑产品层的同时有人在同一个终端里敲命令，工具却按"产品缺陷"记了账。
        """
        try:
            u = ctypes.windll.user32
            fg, own = u.GetForegroundWindow(), u.GetConsoleWindow()
            return bool(fg and own and fg == own)
        except Exception:  # noqa: BLE001
            return False

    def yield_own_console(self) -> str:
        """"占着前台的是我们自己人"时，让自己让开——只动自己的控制台。

        为什么不叫"重试到成功"：这不消耗点击重试预算，也不碰别人的窗口。
        别人的窗口（授权弹窗、虚拟机）一概不动，那要靠人去处置，工具只负责点名。
        返回实际动作，给上层记账用：`own-console` / `self-title` / 空。
        """
        title = self.foreground_title()
        if self.blocker_is_own_console():
            try:
                u = ctypes.windll.user32
                u.ShowWindow(u.GetConsoleWindow(), 6)      # SW_MINIMIZE
                time.sleep(0.2)
                return "own-console"
            except Exception:  # noqa: BLE001
                pass
        if is_self_window_title(title):
            # 是同类窗口但不在本进程句柄上（例如另一个终端）：只记事实，不动别人的窗口。
            return "self-title"
        return ""

    def wait_nodes(self, min_nodes: int, timeout: float = 12.0, tag: str = "wait") -> "Snap":
        """等到控件树长到 min_nodes 个节点。

        WebView2 应用（Tauri 等）的 DOM 要等 UIA 无障碍树建好才可见：
        起步时只有窗口框架 14 个节点，几秒后才变成上百个。与其各处 sleep，
        统一在这里等到达标再继续。中途"树塌了"就先抬前台再等。
        """
        end = time.time() + timeout
        snap = self.snap(tag)
        tries = 0
        while snap.nodes < min_nodes and time.time() < end:
            tries += 1
            # 一直长不回来，多半是窗口被压到后台了：抬前台（每 4 轮，且别一上来就抬，
            # 冷启动时树自己会长）。超过一半时间还没到，就每次都抬。
            if tries % 4 == 0 or (tries > 6 and snap.nodes < min_nodes // 2):
                self.focus()
            time.sleep(0.6)
            snap = self.snap(tag)
        return snap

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

    def click_verified(
        self, before: "Snap", *, retries: int = 1, auto: str = "", name: str = "", control_type: str = ""
    ) -> dict:
        """点一下并要求控件树真的变了；没变就再点一次。

        首次点击常常只把窗口激活、没落到控件上（上一个用例关窗后焦点丢了），
        生成的用例因此时红时绿。把"允许一次重试"收在这里，生成脚本不用各自 sleep。
        """
        d: dict = {"added": 0, "removed": 0, "changed": 0}
        for i in range(retries + 1):
            self.click(auto=auto, name=name, control_type=control_type)
            time.sleep(0.25 if i == 0 else 0.45)
            after = self.snap("after")
            d = self.diff(before, after)
            if d["added"] + d["removed"] + d["changed"] >= 1:
                return d
        return d

    def click_at(self, before: "Snap", *, auto: str = "", name: str = "", cls: str = "",
                 retries: int = 1) -> dict:
        """给"UIA 看得见但点不动"的网页控件按坐标点一次，再核对结构变化。

        走 tools/tap.py（坐标取自快照里该控件的矩形中心，窗口挪了也跟着变），
        因此不依赖 InvokePattern——WebView2/Tauri 的标签页、下拉箭头都只有元素没有 Invoke。

        首次坐标点击常常只把窗口激活、没落到控件上（和 click_verified 是同一个坑），
        所以结构没变就再点一次；两次都没变才算失败。

        还有第三种情况，比"没点中"更阴：**点的那一刻窗口不在前台**。tap.py 每次点击前
        会把窗口抬到前台并置顶，但前台锁可能被拒（`front=0`），那一下坐标就落到压在
        上面的终端/编辑器上——树里毫无变化，和"点空了"长得一模一样。所以 front 要
        一路传出来：`front=False` 的那一次不计入重试预算，先重抬前台再点。
        （0.1.39 的 `捕捉栅格设置` 就是这么挂的：added=10 说明点到了控件上的气泡，
        但没有弹层，事后却分不清是环境抢了前台还是 SUT 真的没开。）
        """
        d: dict = {"added": 0, "removed": 0, "changed": 0, "front": True, "blind": 0}
        attempts = _locators(auto, name, cls)
        # WebView2 的无障碍树会"断连即收"：拿到只有窗口框架的快照时坐标全在壳上，
        # 点下去什么都不会发生。先补一次完整树再取点。
        snap = before if before.nodes >= 20 else self.wait_nodes(40, tag="at_wait")
        after = snap
        i = 0
        while i <= retries:
            out = ""
            found = False
            front = True
            for how in attempts:
                r = subprocess.run(
                    [sys.executable, str(ROOT / "tools" / "tap.py"), "--snapshot", str(snap.raw),
                     *how, "--pid", str(self.pid)],
                    cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
                )
                out = (r.stdout or "") + (r.stderr or "")
                if "verdict=OK" in out:
                    found = True
                    front = "front=0" not in out
                    break
            if not found:
                # 传进来的快照可能是上一页的（比如切页后还没重采），先在当前树上重新定位一次；
                # 重新定位仍找不到才是真的找不到。定位前先抬前台，树常常是被压塌的。
                self.focus()
                fresh = self.wait_nodes(40, tag="at_relocate")
                if fresh.raw != snap.raw and fresh.nodes >= 20:
                    snap = fresh
                    for how in attempts:
                        r = subprocess.run(
                            [sys.executable, str(ROOT / "tools" / "tap.py"), "--snapshot", str(snap.raw),
                             *how, "--pid", str(self.pid)],
                            cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
                            errors="replace", timeout=60,
                        )
                        out = (r.stdout or "") + (r.stderr or "")
                        if "verdict=OK" in out:
                            found = True
                            front = "front=0" not in out
                            break
            if not found:
                raise ProbeError(f"click_at 定位不到唯一控件 auto={auto} name={name} class={cls}: "
                                 f"{out.strip()[:160]}")
            d["front"] = front
            if not front and d["blind"] < 2:
                # 抬前台被拒：那一下很可能点到别的窗口上了。重抬再点，不消耗重试预算。
                # 重抬之前先看"占着的是不是自己人"——是的话让自己的控制台让开一次。
                # 不是的话什么都不动：别人的窗口（授权弹窗、虚拟机）靠人处置。
                d["blind"] += 1
                d["yield"] = self.yield_own_console()
                self.focus()
                continue
            if not front:
                # 连抬两次都没拿到前台，就别再"盲点"了：坐标会落到压在 SUT 上面的窗口
                # （实测会点进 VMware 的虚拟机窗口，把前台彻底抢走——越点越糟）。
                # 当场报关，让上层按 front_refused 处置，而不是用一串无效点击换一份坏资产。
                self.last_blocker = self.foreground_title()
                own = 1 if (self.blocker_is_own_console()
                            or is_self_window_title(self.last_blocker)) else 0
                # own=1 是给度量层用的**量出来的**证据：这一条红该记在操作者身上，
                # 不是产品。没有它，quality 只能靠标题认人，认得不准就冤枉产品。
                raise ProbeError(
                    f"click_at 抬不起前台（{self.last_blocker or '未知窗口'} 占着），"
                    f"拒绝盲点 auto={auto} name={name} own={own}")
            time.sleep(0.3 if i == 0 else 0.5)
            after = self.snap("at")
            if after.nodes < 20:                     # 点完树塌了（窗口被别的窗口压住）
                after = self.wait_nodes(40, tag="at")
            d.update(self.diff(snap, after))
            if d["added"] + d["removed"] + d["changed"] >= 1:
                break
            i += 1
        d["how"] = "tap"
        if not d["front"]:
            # 抬前台被拒时，"被谁挡住"是唯一有用的信息：可能是一个系统授权弹窗
            # （防火墙要不要放行 exe），也可能是用户自己的窗口。前者等人点一下就好，
            # 后者要换采集方式——两种处置完全不同，不能都记成 no_front。
            d["blocked_by"] = self.foreground_title()
            self.last_blocker = d["blocked_by"] or self.last_blocker
        d["after"] = after
        return d

    def hover_tip(self, before: "Snap", *, auto: str = "", name: str = "", cls: str = "",
                  timeout: float = 2.5, park: bool = True) -> dict:
        """把鼠标移到控件中心，读出它吐出的提示文字（tooltip）。

        图标按钮的"内容"只在这里：界面上只画一个图标，无障碍树里的 name 要么为空、
        要么只有半个名字，真正的命令名与快捷键在悬停提示里（`删除 命令：ERASE (E)`）。

        两个必须处理的坑：
        - **残影**：相邻图标只差 40px，气泡刷新有延迟，不挪开就读到上一个按钮的文案。
          所以先 park 到画布空白，再移到目标，再用 tip_text 按距离筛掉远的那条。
        - **没有提示**：有的控件就是不弹气泡。这是事实，返回 state=none，
          不用按钮名假装成提示（那等于自己给自己编内容）。
        """
        from gpkit.page import command_of, tip_text  # 局部导入：page 反过来依赖本模块的 model_nodes

        res = {"tip": "", "cmd": "", "state": "none", "xy": (0, 0)}
        attempts = _locators(auto, name, cls)
        if not attempts:
            return res
        snap = before if before.nodes >= 20 else self.wait_nodes(40, tag="hover_wait")
        if park:
            l, t, r, b = self.window_rect()
            if r > l and b > t:
                # 画布中下方：不在功能区上，也不在状态栏上，悬停不会弹任何气泡
                self._hover_xy(l + (r - l) // 2, t + (b - t) * 3 // 4)
        for how in attempts:
            r = subprocess.run(
                [sys.executable, str(ROOT / "tools" / "tap.py"), "--snapshot", str(snap.raw),
                 *how, "--pid", str(self.pid), "--hover"],
                cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=60,
            )
            out = (r.stdout or "") + (r.stderr or "")
            m = re.search(r"HOVER x=(\d+) y=(\d+).*verdict=OK", out)
            if not m:
                continue
            x, y = int(m.group(1)), int(m.group(2))
            res["xy"] = (x, y)
            end = time.time() + timeout
            while time.time() < end:
                time.sleep(0.15)
                s = self.snap("hover")
                tip = tip_text(model_nodes(s.text), (x, y))
                if tip:
                    res["tip"] = tip
                    res["cmd"] = command_of(tip)
                    res["state"] = "got"
                    return res
            return res          # 移到了但没气泡：就说没有
        return res

    def _hover_xy(self, x: int, y: int) -> None:
        """只移动鼠标，不按键。坐标来自窗口矩形，不是写死的屏幕点。"""
        user32 = ctypes.windll.user32
        user32.SetCursorPos(int(x), int(y))
        time.sleep(0.25)

    def window_rect(self) -> tuple[int, int, int, int]:
        """目标窗口的屏幕矩形（首次 snap 时记下来的），给"点空白"这类坐标操作用。"""
        return self._frame or (0, 0, 0, 0)

    def press_escape(self, times: int = 1) -> None:
        """发 ESC：关掉上一次用例留下的弹层/面板（键盘事件给当前前台窗口）。"""
        user32 = ctypes.windll.user32
        for _ in range(times):
            user32.keybd_event(0x1B, 0, 0, 0)
            user32.keybd_event(0x1B, 0, 0x0002, 0)
            time.sleep(0.15)
        time.sleep(0.15)

    def tap_xy(self, x: int, y: int) -> str:
        """按屏幕坐标点一下（关弹层/取消选中等"点空白"的场景用），返回 tap 输出。"""
        r = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "tap.py"), "--xy", f"{x},{y}", "--pid", str(self.pid)],
            cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
        )
        out = (r.stdout or "") + (r.stderr or "")
        if "verdict=OK" not in out:
            raise ProbeError(f"tap_xy 失败 ({x},{y}): {out.strip()[:160]}")
        time.sleep(0.2)
        return out.strip()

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
        m = re.search(r"SHOT_MATCH nodes=(\d+) in_window=(\d+) flat=(\d+) verdict=(\w+)(?: reason=(\S+))?", out)
        if not m:
            raise ProbeError(f"shot 输出不可解析：{out}")
        return {
            "nodes": int(m.group(1)),
            "in_window": int(m.group(2)),
            "flat": int(m.group(3)),
            "verdict": m.group(4),
            # SCROLLED 这类判定必须带原因（outside=32 之类），
            # 否则账本里留下的只是一个"有人看不懂它为什么亮"的黄灯。
            "reason": m.group(5) or "",
            "png": str(out_png),
            "overlay": str(overlay),
            "raw_output": out,
        }

    def close(self) -> int:
        """关掉本次 launch 造成的进程，返回收掉的进程数。

        只认自己的进程（身份 = pid + 创建时间，或父链追到它），因此：
        - 用户自己开着的同一个应用不会被误杀；
        - 记事本那种"壳 + 窗口"两个 pid 的也能收干净。
        两轮之后仍有残留就抛错并把 pid 报出来——收不掉要说，不能静默当成功。
        """
        if not self.pid:
            return 0
        try:
            import psutil
        except ImportError:
            subprocess.run(["taskkill", "/PID", str(self.pid), "/F"], capture_output=True, text=True)
            self.pid = 0
            return 1

        self._claim(self.pid)              # 收尾前补登记一次，把后起的子进程纳入
        victims = []
        for pid in self.own_pids():
            try:
                victims.append(psutil.Process(pid))
            except psutil.Error:
                pass

        for proc in victims:
            try:
                proc.terminate()
            except psutil.Error:
                pass
        _gone, alive = psutil.wait_procs(victims, timeout=3)
        for proc in alive:
            try:
                proc.kill()
            except psutil.Error:
                pass
        if alive:
            psutil.wait_procs(alive, timeout=3)

        leftover = sorted(self.own_pids())
        self.pid = 0
        self._frame = None
        if leftover:
            # 保留 _own，让调用方能继续查到残留；报错而不是假装干净
            raise ProbeError(f"close 后仍残留 {self.exe_name} 进程 pid={leftover}")

        for _ in range(20):
            if not self._window_alive():
                break
            time.sleep(0.1)
        else:
            raise ProbeError(f"close 后仍残留 {self._title or '目标'} 窗口")
        return len(victims)

    def alive_count(self) -> int:
        """本次实例还活着的进程数：收尾断言用（0 才算真的关干净）。

        只算自己的：用户自己开着的同名应用不是"没关干净"，也不该被算进这条断言。
        """
        return len(self.own_pids())

    def foreign_count(self) -> int:
        """同名但不属于本次实例的进程数：>0 说明用户自己也开着这个应用。"""
        return len(self.foreign_pids())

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
        """还有没有"属于本次实例"的窗口。

        不能只看标题：同一标题下可能坐着别的窗口（用户自己开的那一个、上一个用例没关掉的），
        按标题判会把别人的窗口当成自己没关干净。判据是窗口的 owner pid 在本次登记表里，
        且创建时间对得上（挡住 pid 被系统复用）。
        """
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
                pid = wt.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                found.append(pid.value)
            return True

        user32.EnumWindows(cb, 0)
        return any(self._owns_pid(pid) for pid in found)

    def __enter__(self) -> "Probe":
        self.launch()
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def model_nodes(text: str) -> list[dict]:
    """把 model wire 解析成节点字典（id/role/type/name/class/auto/patterns/bounds）。

    行格式：`id|role|type|name|class|auto|bounds`。坐标一律取最后一列，不写死下标，
    这样以后 wire 再加列也不会把控件整行丢掉。
    """
    out: list[dict] = []
    for line in text.splitlines():
        if not line or line.startswith("model "):
            continue
        p = line.split("|")
        if len(p) < 7:
            continue
        b = p[-1].split(",")
        if len(b) != 4:
            continue
        try:
            bounds = tuple(int(x) for x in b)
        except ValueError:
            continue
        out.append(
            {
                "id": p[0],
                "role": p[1],
                "type": p[2],
                "name": p[3],
                "class": "" if p[4] == "-" else p[4],
                "auto": "" if p[5] == "-" else p[5],
                "bounds": bounds,
            }
        )
    return out
