"""由 tools/plan.py 生成的 notepad 用例骨架（勿手改，改规则改 plan.py）。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "integrations"))

import pytest
from gpkit.gp import Probe

APP = "notepad"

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
        "value": "无标题 - Notepad",
        "kind": "name"
    },
    {
        "value": "文本编辑器",
        "kind": "name"
    },
    {
        "value": "无标题. 未修改。",
        "kind": "name"
    },
    {
        "value": "无标题. 未修改。",
        "kind": "name"
    },
    {
        "value": "CloseButton",
        "kind": "automation_id"
    },
    {
        "value": "AddButton",
        "kind": "automation_id"
    },
    {
        "value": "File",
        "kind": "automation_id"
    },
    {
        "value": "Edit",
        "kind": "automation_id"
    },
    {
        "value": "View",
        "kind": "automation_id"
    },
    {
        "value": "标题",
        "kind": "name"
    },
    {
        "value": "列表",
        "kind": "name"
    },
    {
        "value": "加粗(Ctrl+B)",
        "kind": "name"
    },
    {
        "value": "斜体(Ctrl+I)",
        "kind": "name"
    },
    {
        "value": "删除线(Ctrl+Shift+X)",
        "kind": "name"
    },
    {
        "value": "链接(Ctrl+K)",
        "kind": "name"
    },
    {
        "value": "表",
        "kind": "name"
    },
    {
        "value": "清除格式设置(Ctrl+空格)",
        "kind": "name"
    },
    {
        "value": "RewriteDropDownButton",
        "kind": "automation_id"
    },
    {
        "value": "FREButton",
        "kind": "automation_id"
    },
    {
        "value": "AvatarButton",
        "kind": "automation_id"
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

def test_text_e2(probe):
    if probe.locate_count(name="文本编辑器") != 1:
        pytest.skip("状态相关控件，当前实例不存在")
    probe.type_text("gp-notepad-e2")
    assert probe.snap("after").text.count("gp-notepad-e2") >= 1

def test_click_e10(probe):
    if probe.locate_count(auto="AddButton") != 1:
        pytest.skip("状态相关控件，当前实例不存在")
    before = probe.snap('before')
    probe.click(auto="AddButton")
    after = probe.snap('after')
    d = probe.diff(before, after)
    assert d["added"] + d["removed"] + d["changed"] >= 1, d

def test_click_e25(probe):
    if probe.locate_count(auto="RewriteDropDownButton") != 1:
        pytest.skip("状态相关控件，当前实例不存在")
    before = probe.snap('before')
    probe.click(auto="RewriteDropDownButton")
    after = probe.snap('after')
    d = probe.diff(before, after)
    assert d["added"] + d["removed"] + d["changed"] >= 1, d

def test_click_e26(probe):
    if probe.locate_count(auto="FREButton") != 1:
        pytest.skip("状态相关控件，当前实例不存在")
    before = probe.snap('before')
    probe.click(auto="FREButton")
    after = probe.snap('after')
    d = probe.diff(before, after)
    assert d["added"] + d["removed"] + d["changed"] >= 1, d

def test_click_e27(probe):
    if probe.locate_count(auto="AvatarButton") != 1:
        pytest.skip("状态相关控件，当前实例不存在")
    before = probe.snap('before')
    probe.click(auto="AvatarButton")
    after = probe.snap('after')
    d = probe.diff(before, after)
    assert d["added"] + d["removed"] + d["changed"] >= 1, d

def test_click_e28(probe):
    if probe.locate_count(auto="SettingsButton") != 1:
        pytest.skip("状态相关控件，当前实例不存在")
    before = probe.snap('before')
    probe.click(auto="SettingsButton")
    after = probe.snap('after')
    d = probe.diff(before, after)
    assert d["added"] + d["removed"] + d["changed"] >= 1, d
