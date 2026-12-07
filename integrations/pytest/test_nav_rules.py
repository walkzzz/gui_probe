"""导航识别规则的契约：什么算"能点开一层的导航控件"。

这几条是漏采事故换来的。`绘制`/`修改` 面板标题下拉在 22 页资产里整整缺席了一轮，
原因是两条规则各自看着都对、叠在一起就必漏：
- 只用 `-arrow` 后缀认功能区下拉，而面板标题的类是 `rb-panel-title has-more`；
- 名字唯一性按全树数，而 `绘制` 这个按钮所属的 Group 也叫 `绘制`，数出来是 2。
所以这里锁三件事：面板标题按类名前缀认、唯一性按（类名, 名字）数、危险名仍然先拦。

纯函数，不起实例。
"""
import sys
from pathlib import Path

import pytest

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "integrations" / "gpkit").is_dir())
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gpkit.target import load_target  # noqa: E402
from tools.pages import nav_candidates  # noqa: E402


def node(name, cls, typ="Button", auto="", bounds=(0, 0, 10, 10)):
    return {"name": name, "class": cls, "type": typ, "auto": auto, "bounds": list(bounds)}


@pytest.fixture
def cad():
    return load_target("cad")


def test_panel_title_is_nav_but_group_is_not(cad):
    """`rb-panel-title has-more` 是按钮，同名的 `rb-panel` 是容器，不能混为一谈。"""
    assert cad.nav.is_panel_title("rb-panel-title has-more")
    assert not cad.nav.is_panel_title("rb-panel")
    assert not cad.nav.is_ribbon("rb-panel-title has-more")   # 它不该走 -arrow 那条规则


def test_panel_title_survives_name_collision_with_its_group(cad):
    """真实现场：Group 和按钮都叫 `绘制`，按全树数名字就会把按钮丢掉。"""
    nodes = [
        node("绘制", "rb-panel", typ="Group"),
        node("绘制", "rb-panel-title has-more", bounds=(244, 225, 524, 245)),
        node("修改", "rb-panel", typ="Group"),
        node("修改", "rb-panel-title has-more", bounds=(533, 225, 649, 245)),
        node("圆 options", "rb-lg-arrow", bounds=(244, 151, 300, 200)),
    ]
    _, ribbon, _, _ = nav_candidates(nodes, cad)
    names = [n["name"] for n in ribbon]
    assert names == ["圆 options", "绘制", "修改"]      # 先按行，再按左→右


def test_truly_duplicate_controls_are_not_used_for_locating(cad):
    """同类同名的第二个不能拿来定位——点哪个不确定，采出来的页面也不可信。"""
    nodes = [
        node("更多", "rb-sm-arrow"),
        node("更多", "rb-sm-arrow"),
    ]
    _, ribbon, _, _ = nav_candidates(nodes, cad)
    assert ribbon == []


def test_deny_still_wins_over_panel_title(cad):
    """危险名先拦：哪怕它长得像面板标题，也不许进候选。"""
    nodes = [node("关闭", "rb-panel-title has-more")]
    _, ribbon, _, _ = nav_candidates(nodes, cad)
    assert ribbon == []


def test_ribbon_order_is_stable_by_position(cad):
    """采集顺序按行、再按左→右，不按控件树里的偶然顺序。"""
    nodes = [
        node("B", "rb-panel-title has-more", bounds=(500, 225, 600, 245)),
        node("A", "rb-panel-title has-more", bounds=(244, 225, 400, 245)),
    ]
    _, ribbon, _, _ = nav_candidates(nodes, cad)
    assert [n["name"] for n in ribbon] == ["A", "B"]