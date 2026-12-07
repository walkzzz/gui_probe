"""坐标点击的"找哪一个"规则：单维度不唯一时，类名+名字一起用。

事故背景：CAD 的 `绘制`/`修改` 是功能区面板标题下拉，两个控件的 class 都是
`rb-panel-title has-more`（共用样式类），名字又和各自的容器 Group 重名。
`--class` 命中 2 个、`--name` 命中 2 个，于是三类定位全失败、整类下拉静默漏采。
组合维度同时要求两者相等，比任一单维度都严格，不会把不同控件混成一个。

这里直接调 tap.node_center（纯文件解析，不点鼠标）。
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "integrations" / "gpkit").is_dir())
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.tap import node_center  # noqa: E402


def make_snapshot(tmp_path, nodes):
    def wrap(n):
        return {
            "name": n.get("name", ""),
            "class_name": n.get("cls", ""),
            "control_type": n.get("type", "Button"),
            "automation_id": n.get("auto", ""),
            "bounds": n.get("bounds", [0, 0, 10, 10]),
            "children": [wrap(c) for c in n.get("children", [])],
        }

    data = {"generation": 1, "nodes": 1, "truncated": False,
            "root": {"name": "CAD", "class_name": "window", "control_type": "Window",
                     "automation_id": "", "bounds": [0, 0, 1000, 800],
                     "children": [wrap(n) for n in nodes]}}
    p = tmp_path / "raw.json"
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return p


TITLES = [
    {"name": "绘制", "cls": "rb-panel", "type": "Group", "bounds": [240, 151, 529, 245]},
    {"name": "绘制", "cls": "rb-panel-title has-more", "bounds": [244, 225, 524, 245]},
    {"name": "修改", "cls": "rb-panel", "type": "Group", "bounds": [529, 151, 654, 245]},
    {"name": "修改", "cls": "rb-panel-title has-more", "bounds": [533, 225, 649, 245]},
]


def test_single_dimensions_are_ambiguous_here(tmp_path):
    """共用样式类 + 与容器重名：单维度必然不唯一，这正是当初漏采的现场。"""
    snap = make_snapshot(tmp_path, TITLES)
    assert node_center(snap, "", "", "", "rb-panel-title has-more") is None
    assert node_center(snap, "", "绘制", "", "") is None


def test_class_plus_name_pinpoints_the_button(tmp_path):
    snap = make_snapshot(tmp_path, TITLES)
    assert node_center(snap, "", "绘制", "", "rb-panel-title has-more") == (384, 235)
    assert node_center(snap, "", "修改", "", "rb-panel-title has-more") == (591, 235)


def test_combination_still_refuses_when_two_nodes_are_identical(tmp_path):
    """组合也不唯一时不许瞎猜——点错一个控件比不点更糟。"""
    dup = [
        {"name": "更多", "cls": "rb-sm-arrow", "bounds": [10, 10, 30, 30]},
        {"name": "更多", "cls": "rb-sm-arrow", "bounds": [40, 10, 60, 30]},
    ]
    snap = make_snapshot(tmp_path, dup)
    assert node_center(snap, "", "更多", "", "rb-sm-arrow") is None


def test_automation_id_still_wins(tmp_path):
    """有唯一 automation_id 还是按它认，组合维度不抢这个优先级。"""
    nodes = [
        {"name": "开始", "cls": "rb-tab", "auto": "rbtab-home", "bounds": [246, 125, 296, 151]},
        {"name": "开始", "cls": "rb-body", "bounds": [246, 151, 900, 245]},
    ]
    snap = make_snapshot(tmp_path, nodes)
    assert node_center(snap, "rbtab-home", "", "", "") == (271, 138)


def test_offscreen_or_zero_rect_is_not_clickable(tmp_path):
    """没有可见矩形的控件不能点（点在 0,0 会把窗口点跑）。"""
    nodes = [{"name": "隐藏", "cls": "rb-panel-title has-more", "bounds": [0, 0, 0, 0]}]
    snap = make_snapshot(tmp_path, nodes)
    assert node_center(snap, "", "隐藏", "", "rb-panel-title has-more") is None