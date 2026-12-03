"""由 tools/plan.py 生成的 paint 用例骨架（勿手改，改规则改 plan.py）。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "integrations"))

import pytest
from gpkit.gp import Probe

APP = "paint"

@pytest.fixture
def probe():
    p = Probe(APP)
    p.launch()
    try:
        yield p
    finally:
        p.close()

INVENTORY = [
    {
        "value": "无标题 - 画图",
        "kind": "name"
    },
    {
        "value": "文件",
        "kind": "name"
    },
    {
        "value": "编辑",
        "kind": "name"
    },
    {
        "value": "查看",
        "kind": "name"
    },
    {
        "value": "保存",
        "kind": "name"
    },
    {
        "value": "共享",
        "kind": "name"
    },
    {
        "value": "撤消",
        "kind": "name"
    },
    {
        "value": "重做",
        "kind": "name"
    },
    {
        "value": "最近更新",
        "kind": "name"
    },
    {
        "value": "登录",
        "kind": "name"
    },
    {
        "value": "SettingsButton",
        "kind": "automation_id"
    },
    {
        "value": "OptionsButton",
        "kind": "automation_id"
    },
    {
        "value": "大小",
        "kind": "name"
    },
    {
        "value": "不透明度",
        "kind": "name"
    },
    {
        "value": "适应窗口大小",
        "kind": "name"
    },
    {
        "value": "缩小",
        "kind": "name"
    },
    {
        "value": "ZoomSliderControl",
        "kind": "automation_id"
    },
    {
        "value": "放大",
        "kind": "name"
    },
    {
        "value": "最小化",
        "kind": "name"
    },
    {
        "value": "关闭",
        "kind": "name"
    }
]


def test_inventory(probe):
    kw = {'automation_id': 'auto', 'name': 'name', 'control_type': 'control_type'}
    missing = []
    for loc in INVENTORY:
        if probe.locate_count(**{kw[loc['kind']]: loc['value']}) < 1:
            missing.append(loc)
    # 允许少量状态相关控件（如只在某标签页出现的按钮）暂时不在：
    # 但超过 20% 就说明窗口结构真的变了，判红。
    assert len(missing) <= max(1, len(INVENTORY) // 5), missing

def test_click_e14(probe):
    if probe.locate_count(auto="SettingsButton") != 1:
        pytest.skip("状态相关控件，当前实例不存在")
    before = probe.snap('before')
    probe.click(auto="SettingsButton")
    after = probe.snap('after')
    d = probe.diff(before, after)
    assert d["added"] + d["removed"] + d["changed"] >= 1, d

def test_click_e25(probe):
    if probe.locate_count(auto="OptionsButton") != 1:
        pytest.skip("状态相关控件，当前实例不存在")
    before = probe.snap('before')
    probe.click(auto="OptionsButton")
    after = probe.snap('after')
    d = probe.diff(before, after)
    assert d["added"] + d["removed"] + d["changed"] >= 1, d
