"""Robot Framework 关键字库：把 gpkit 的探针动作翻译成关键字。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "integrations"))

from gpkit.gp import Probe  # noqa: E402


_LIVE: list[Probe] = []


class GpProbeLibrary:
    ROBOT_LIBRARY_SCOPE = "TEST"

    def __init__(self):
        self.probe = None
        self._before = None
        self._last = {}

    # ---- 生命周期 ----
    def launch_app(self, app: str = "notepad"):
        # 无论上一个用例收尾是否成功，起新实例前先把登记的实例全部关掉，
        # 避免残留窗口抢焦点、让下一次采集抓到别人的窗口。
        self.close_app()
        self.probe = Probe(app)
        _LIVE.append(self.probe)
        return self.probe.launch()

    def close_app(self):
        while _LIVE:
            p = _LIVE.pop()
            try:
                p.close()
            except Exception as exc:  # noqa: BLE001 - 收尾失败也要继续关剩下的
                print(f"close failed: {exc}")
        if self.probe:
            self.probe.close()
            self.probe = None

    # ---- 观测 ----
    def capture_model(self):
        self._before = self.probe.snap("robot")
        return self._before.nodes

    def control_count_should_be_at_least(self, minimum: int):
        snap = self.probe.snap("count")
        if snap.nodes < int(minimum):
            raise AssertionError(f"控件数 {snap.nodes} < {minimum}")

    def skip_if_missing(self, automation_id: str = "", name: str = "", control_type: str = ""):
        """状态相关控件（如只在某些标签页出现的按钮）当前实例没有时，跳过而不是判失败。"""
        if self.probe.locate_count(automation_id, name, control_type) != 1:
            from robot.libraries.BuiltIn import BuiltIn
            BuiltIn().skip(f"控件当前状态不存在：{automation_id}|{name}|{control_type}")

    def locate_should_hit(self, automation_id: str = "", name: str = "", control_type: str = ""):
        hits = self.probe.locate_hits(automation_id, name, control_type)
        if hits < 1:
            raise AssertionError(f"定位不到：{automation_id}|{name}|{control_type}")

    def window_shot_should_match(self):
        snap = self.probe.snap("shot")
        shot = self.probe.shot(snap, "robot")
        if shot["verdict"] != "OK" or shot["in_window"] != shot["nodes"]:
            raise AssertionError(f"截图与控件树不一致：{shot['raw_output']}")

    # ---- 动作 ----
    def click_control(self, automation_id: str = "", name: str = "", control_type: str = ""):
        if self._before is None:
            self._before = self.probe.snap("before")
        self._last = {"auto": automation_id, "name": name, "control_type": control_type}
        return self.probe.click(automation_id, name, control_type)

    def click_should_change_model(self):
        # 首次点击常只把窗口激活、没落到控件上；允许重试一次再判红。
        d = self.probe.click_verified(self._before, retries=1, **(self._last or {}))
        self._before = self.probe.snap("after")
        if d["added"] + d["removed"] + d["changed"] < 1:
            raise AssertionError(f"点击没有引起任何变化：{d}")
        return d

    def type_text(self, text: str):
        return self.probe.type_text(text)
