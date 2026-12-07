"""图标按钮的"内容"从哪来：悬停提示。

CAD 里有按钮界面上只画一个图标（类名带 `icon-only`），无障碍树里的 name 只有半个
名字或干脆为空；真正的命令名与快捷键只在悬停气泡里（`删除 命令：ERASE (E)`）。
这一组锁纯解析部分：谁需要悬停、气泡怎么认、怎么筛掉上一次的残影、命令名怎么拆。
真的把鼠标移过去是 gp.Probe.hover_tip，起实例的部分不在单测里跑。
"""
import sys
from pathlib import Path

import pytest

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "integrations" / "gpkit").is_dir())
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gpkit.page import command_of, tip_candidates, tip_text, tooltips  # noqa: E402


def node(name, cls, typ="Button", bounds=(0, 0, 10, 10)):
    return {"id": "e1", "name": name, "class": cls, "type": typ, "auto": "", "bounds": list(bounds)}


TIP = node("删除 命令：ERASE (E)", "tooltip show", typ="ToolTip", bounds=(582, 184, 692, 232))


def test_tooltip_node_is_recognized_by_type_or_class():
    assert tooltips([TIP, node("正文", "rb-body", typ="Header")]) == [TIP]
    # 有的产品只把 tooltip 写在类名里，类型还是 Pane
    assert len(tooltips([node("提示", "custom-tooltip", typ="Pane")])) == 1
    assert tooltips([node("正文", "rb-body", typ="Header")]) == []


def test_icon_only_buttons_are_candidates_even_when_named():
    """界面只画图标（`rb-sm icon-only`）时名字不足以说明它做什么，仍然要悬停。"""
    nodes = [
        node("删除", "rb-sm icon-only"),
        node("直线", "rb-lg"),
        node("", "rb-sm x"),
    ]
    named = [n["name"] for n in tip_candidates(nodes, "icon-only", set())]
    assert named == ["删除", ""]          # 有文字的普通按钮不悬停；无名按钮必须悬停


def test_duplicate_names_are_not_hovered():
    """同名控件定位不唯一，悬停结果也指不清是哪一个是——宁可不取。"""
    nodes = [node("更多", "rb-sm icon-only"), node("更多", "rb-sm icon-only")]
    assert tip_candidates(nodes, "icon-only", set()) == []


def test_deny_list_still_applies():
    nodes = [node("关闭", "rb-sm icon-only")]
    assert tip_candidates(nodes, "icon-only", {"关闭"}) == []


def test_zero_rect_is_not_hoverable():
    nodes = [node("", "rb-sm x", bounds=(0, 0, 0, 0))]
    assert tip_candidates(nodes, "", set()) == []


def test_stale_tip_is_dropped_because_it_sits_above_the_cursor():
    """悬停在"偏移"(637,212) 时，残留的"删除"气泡中心在 y=208——在鼠标上方。

    这正是实测量到的残影：按"离谁近"算它反而更近（4px vs 42px），只有"气泡必须在
    鼠标下方"这条能把它筛掉。
    """
    assert tip_text([TIP], (637, 212)) == ""                       # 只有残影：宁可不给
    assert tip_text([TIP], (637, 167)) == "删除 命令：ERASE (E)"   # 真的悬停在删除上
    assert tip_text([TIP], (200, 700)) == ""                       # 隔着半屏更不行


def test_nearest_valid_tip_wins_when_two_are_present():
    other = node("偏移 命令：OFFSET (O)", "tooltip show", typ="ToolTip", bounds=(578, 230, 697, 278))
    assert tip_text([TIP, other], (637, 212)) == "偏移 命令：OFFSET (O)"
    assert tip_text([TIP, other], (637, 167)) == "删除 命令：ERASE (E)"


def test_tip_far_sideways_does_not_count():
    side = node("右侧说明", "tooltip show", typ="ToolTip", bounds=(900, 200, 1000, 240))
    assert tip_text([side], (400, 190)) == ""


def test_command_is_split_out_of_tip():
    assert command_of("删除 命令：ERASE (E)") == "ERASE"
    assert command_of("矩形 命令：RECTANG (REC)") == "RECTANG"
    assert command_of("偏移 Command: OFFSET (O)") == "OFFSET"
    assert command_of("只是一句说明") == ""      # 拆不出来就空着，不猜


def test_tip_without_name_is_useless():
    assert tip_text([node("", "tooltip show", typ="ToolTip")], (10, 10)) == ""