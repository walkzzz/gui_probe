"""验收：探针（UIA）+ 截图（像素）交叉校验，跨记事本 / 画图。"""
import pytest

from gpkit.gp import Probe, model_nodes


def _marker(probe):
    """按 app 取"这一定是本应用"的标志控件。"""
    return ("image", "", "") if probe.app == "paint" else ("", "", "Document")


def test_launch_and_capture(probe):
    snap = probe.snap("capture")
    assert snap.nodes > 5, f"控件数过少：{snap.nodes}"
    nodes = model_nodes(snap.text)
    assert nodes, "model 解析为空"
    assert all(n["bounds"][2] > n["bounds"][0] for n in nodes), "存在零宽节点"


def test_probe_and_screenshot_agree(probe):
    """控件树的每个框都必须落在同一张截图内，且可点控件不能是纯色块。"""
    snap = probe.snap("crosscheck")
    shot = probe.shot(snap, "crosscheck")
    assert shot["nodes"] == snap.nodes
    assert shot["in_window"] == shot["nodes"], f"有控件落在截图外：{shot['raw_output']}"
    assert shot["verdict"] == "OK", shot["raw_output"]


def test_marker_located_by_attribute(probe):
    auto, name, ct = _marker(probe)
    assert probe.locate_hits(auto, name, ct) >= 1


def test_click_changes_model(probe):
    """点一个真实控件，diff 必须看到结构变化（不许静默兜底）。"""
    before = probe.snap("before")
    if probe.app == "paint":
        probe.click("OptionsButton")
    else:
        probe.click("AddButton")
    after = probe.snap("after")
    d = probe.diff(before, after)
    assert d["added"] + d["removed"] + d["changed"] >= 1, d


def test_paint_options_popup(paint_probe):
    before = paint_probe.snap("paint_before")
    paint_probe.click("OptionsButton")
    after = paint_probe.snap("paint_after")
    d = paint_probe.diff(before, after)
    assert d["added"] == 2 and d["removed"] == 0, d
