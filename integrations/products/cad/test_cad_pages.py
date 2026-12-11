"""由 tools/testpoints.py 生成的 cad 页面回归套件（勿手改，改规则改生成器）。

测试点来源：draft/integrations/cad/pages 的控件树 + 截图，见 docs/plans/cad-pages.md。
每一页都是一个"可达 + 指纹"的组合，避免只断言"窗口起来了"。
"""
import os
import sys
from pathlib import Path

import pytest

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "integrations" / "gpkit").is_dir())
sys.path.insert(0, str(ROOT / "integrations"))

from gpkit.gp import Probe, ProbeError  # noqa: E402
from gpkit.page import body_of, signature, tries_bucket  # noqa: E402

APP = r"path:C:\Users\Administrator\AppData\Local\CAD\cad.exe"
IDENTITY = {"class": "rb-body"}
DEPTH = 14
ENV = {"WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS": "--force-renderer-accessibility"}
TABS = [
    {
        "nav": "rbtab-home",
        "body": "开始",
        "page": "开始"
    },
    {
        "nav": "rbtab-insert",
        "body": "插入",
        "page": "插入"
    },
    {
        "nav": "rbtab-annotate",
        "body": "注释",
        "page": "注释"
    },
    {
        "nav": "rbtab-view",
        "body": "视图",
        "page": "视图"
    },
    {
        "nav": "rbtab-manage",
        "body": "管理",
        "page": "管理"
    },
    {
        "nav": "rbtab-output",
        "body": "输出",
        "page": "输出"
    }
]
INVENTORY = [
    {
        "nav": "rbtab-home",
        "controls": [
            "应用菜单",
            "撤销",
            "重做",
            "搜索命令",
            "语言",
            "主题"
        ],
        "page": "开始",
        "body": "开始"
    },
    {
        "nav": "rbtab-insert",
        "controls": [
            "应用菜单",
            "撤销",
            "重做",
            "搜索命令",
            "语言",
            "主题"
        ],
        "page": "插入",
        "body": "插入"
    },
    {
        "nav": "rbtab-annotate",
        "controls": [
            "应用菜单",
            "撤销",
            "重做",
            "搜索命令",
            "语言",
            "主题"
        ],
        "page": "注释",
        "body": "注释"
    },
    {
        "nav": "rbtab-view",
        "controls": [
            "应用菜单",
            "撤销",
            "重做",
            "搜索命令",
            "语言",
            "GitHub 上的源代码（在新标签页中打开）"
        ],
        "page": "视图",
        "body": "视图"
    },
    {
        "nav": "rbtab-manage",
        "controls": [
            "应用菜单",
            "撤销",
            "重做",
            "搜索命令",
            "语言",
            "主题"
        ],
        "page": "管理",
        "body": "管理"
    },
    {
        "nav": "rbtab-output",
        "controls": [
            "应用菜单",
            "撤销",
            "重做",
            "搜索命令",
            "语言",
            "主题"
        ],
        "page": "输出",
        "body": "输出"
    }
]
TOGGLES = [
    {
        "parent": "rbtab-home",
        "ctl": "矩形 options",
        "cls": "rb-sm-arrow",
        "page": "开始 / 矩形 options",
        "nodes": 158,
        "body": "开始"
    },
    {
        "parent": "rbtab-home",
        "ctl": "修剪 options",
        "cls": "rb-sm-arrow",
        "page": "开始 / 修剪 options",
        "nodes": 158,
        "body": "开始"
    },
    {
        "parent": "rbtab-home",
        "ctl": "椭圆 options",
        "cls": "rb-sm-arrow",
        "page": "开始 / 椭圆 options",
        "nodes": 159,
        "body": "开始"
    },
    {
        "parent": "rbtab-home",
        "ctl": "圆角 options",
        "cls": "rb-sm-arrow",
        "page": "开始 / 圆角 options",
        "nodes": 158,
        "body": "开始"
    },
    {
        "parent": "rbtab-home",
        "ctl": "阵列 options",
        "cls": "rb-sm-arrow",
        "page": "开始 / 阵列 options",
        "nodes": 158,
        "body": "开始"
    },
    {
        "parent": "rbtab-home",
        "ctl": "圆 options",
        "cls": "rb-lg-arrow",
        "page": "开始 / 圆 options",
        "nodes": 161,
        "body": "开始"
    },
    {
        "parent": "rbtab-home",
        "ctl": "圆弧 options",
        "cls": "rb-lg-arrow",
        "page": "开始 / 圆弧 options",
        "nodes": 160,
        "body": "开始"
    },
    {
        "parent": "rbtab-home",
        "ctl": "文字 options",
        "cls": "rb-lg-arrow",
        "page": "开始 / 文字 options",
        "nodes": 158,
        "body": "开始"
    },
    {
        "parent": "rbtab-home",
        "ctl": "标注 options",
        "cls": "rb-lg-arrow",
        "page": "开始 / 标注 options",
        "nodes": 162,
        "body": "开始"
    },
    {
        "parent": "rbtab-home",
        "ctl": "测量 options",
        "cls": "rb-lg-arrow",
        "page": "开始 / 测量 options",
        "nodes": 160,
        "body": "开始"
    },
    {
        "parent": "rbtab-home",
        "ctl": "绘制",
        "cls": "rb-panel-title has-more",
        "page": "开始 / 绘制",
        "nodes": 160,
        "body": "开始"
    },
    {
        "parent": "rbtab-home",
        "ctl": "修改",
        "cls": "rb-panel-title has-more",
        "page": "开始 / 修改",
        "nodes": 163,
        "body": "开始"
    },
    {
        "parent": "",
        "ctl": "捕捉栅格设置",
        "cls": "sb-arrow",
        "page": "状态栏 / 捕捉栅格设置",
        "nodes": 165,
        "body": "开始"
    },
    {
        "parent": "",
        "ctl": "极轴追踪设置",
        "cls": "sb-arrow",
        "page": "状态栏 / 极轴追踪设置",
        "nodes": 166,
        "body": "开始"
    },
    {
        "parent": "",
        "ctl": "对象捕捉设置",
        "cls": "sb-arrow",
        "page": "状态栏 / 对象捕捉设置",
        "nodes": 170,
        "body": "开始"
    }
]
PANELS = [
    {
        "name": "应用菜单",
        "cls": "app-btn",
        "page": "应用菜单"
    },
    {
        "name": "搜索命令",
        "cls": "search-btn",
        "page": "搜索命令"
    }
]
# 采集时过滤掉的"运行时状态文字"（`已修改` 之类）。这份必须与 index.json 的 volatile 一致：
# 生成物跑在独立进程里，拿不到采集进程的状态，口径只能随生成物一起写下来。
VOLATILE = ["已修改", "Modified", "未保存"]

pytestmark = [pytest.mark.gui, pytest.mark.cad, pytest.mark.slow]


def _body(text: str) -> str:
    # 判据本体在 gpkit.page（采集、生成、断言同一份），这里只绑定本目标的 identity
    return body_of(text, IDENTITY)


@pytest.fixture(scope="module")
def probe():
    # WebView2 的无障碍树默认按需关闭，启动前注入才拿得到 DOM 层节点
    for k, v in ENV.items():
        os.environ[k] = str(v)
    p = Probe(APP, workdir=ROOT / "draft" / "reports" / "cad", depth=DEPTH)
    p.launch()
    try:
        p.wait_nodes(120, tag="boot")
        yield p
    finally:
        p.close()
        # 用户硬要求：用例开的实例必须收尾，进程数不为 0 就是红
        assert p.alive_count() == 0, "cad 实例没有收尾"


def _tree(probe, tag: str):
    """取一棵可信的树。

    `nodes >= 40` 当不了"树健康"的判据：WebView2 的 UIA 提供者失效时会塌回
    "通用控件视图"——节点数反而**更多**（169/214 个容器壳），DOM 层一个都没有。
    0.1.39 实测：窗口被别的窗口抢了前台之后，`test_sub_panel_opens` 里 4 条、
    `test_panel_opens` 2 条都挂在"点不到 rbtab-home"，而每一次 `wait_nodes(40)`
    都返回成功。用节点数做代理，坏的方向上它根本不响。

    判据换成结构契约：树里必须出现本目标的 identity 节点（rb-body）。
    等不到就先抬前台——UIA 提供者多半是被"失去前台"弄睡的。
    """
    cls = IDENTITY["class"]
    snap = None
    for attempt in range(3):
        snap = probe.wait_nodes(40, tag=tag if attempt == 0 else f"{tag}_r{attempt}")
        if not cls or cls in snap.text:
            return snap
        probe.focus()
    raise AssertionError(("无障碍树里没有 %s（UIA 已塌回壳体）" % cls, tag, snap.nodes))


def _goto(probe, nav: str, expect_body: str, tries: int = 3) -> None:
    """切到目标页。

    两个坑都要躲：
    1. 已经在这一页时点它自己不会有变化——先切到别的页再切回来；
    2. 坐标点击第一次常常只把窗口激活——所以每步都"点了再看标题"，没到就再点一次。
    判据只看标题（页面的契约），不看结构 diff（焦点变化也会让 diff 变）。
    """
    if _body(_tree(probe, "cur").text) == expect_body:
        alt = next((t["nav"] for t in TABS if t["nav"] != nav and t["body"] != expect_body), "")
        if not alt:
            return                       # 只有这一页，没得切，直接算到
        for _ in range(tries):
            probe.press_escape(1)        # 浮层可能正挡着标签页
            probe.click_at(_tree(probe, "alt"), auto=alt)
            if _body(_tree(probe, "left").text) != expect_body:
                break
        else:
            return                       # 切不走（单页应用），当作已在目标页

    for _ in range(tries):
        probe.press_escape(1)
        probe.click_at(_tree(probe, "goto"), auto=nav)
        if _body(_tree(probe, "page").text) == expect_body:
            return
    raise AssertionError(("切页失败", nav, expect_body, _body(_tree(probe, "last").text)))


@pytest.mark.parametrize("tab", TABS, ids=[t["nav"] for t in TABS])
def test_tab_reachable(probe, tab):
    _goto(probe, tab["nav"], tab["body"])


@pytest.mark.parametrize("page", INVENTORY, ids=[p["nav"] for p in INVENTORY])
def test_page_fingerprint(probe, page):
    """页面指纹：切过去后这一页的控件名必须都在树里（在快照里查，不逐条走 CLI）。"""
    _goto(probe, page["nav"], page["body"])
    after = _tree(probe, "fingerprint")
    assert after.nodes >= 20, ("无障碍树没建起来", after.nodes)
    text = after.text
    missing = [c for c in page["controls"] if "|" + c + "|" not in text]
    assert not missing, (page["page"], missing)


@pytest.mark.parametrize("sub", TOGGLES, ids=[s["ctl"] for s in TOGGLES])
def test_sub_panel_opens(probe, sub):
    """子面板/下拉能打开。

    判据是"结构变了"，不是"节点变多了"：功能区下拉会多出一批菜单项（节点涨），
    状态栏那种浮层会把功能区整块换掉（节点反而变少）。拿"涨"当判据会误杀后者。
    """
    # 每条都从首页重新出发，而不是信任上一条的收尾。
    # 上一版这里是"ESC 一次 + 点父页 + 看标题"：ESC 发出去不检查有没有真收起，
    # 上一条留下的面板浮层会盖住下一条要点的箭头——全量跑时有三条用例就这么挂的
    # （点击后 diff 全 0，单独跑这三条 3/3 全过，128s）。
    # 切一次页会收起挂在当前页上的浮层，而且 _goto 每步都验标题，比"发 ESC 猜它关了"可靠。
    home = TABS[0] if TABS else None
    if home:
        _goto(probe, home["nav"], home["body"])
    if sub["parent"] and sub.get("body") and (not home or sub["parent"] != home["nav"]):
        _goto(probe, sub["parent"], sub["body"])
    probe.press_escape(1)      # 悬停气泡也要收：它会成为"打开前"基线的一部分
    before = _tree(probe, "sub_before")
    before_sig = signature(before.text, ignore=VOLATILE)
    before_body = _body(before.text)
    opened = None
    tries: list[tuple] = []
    for i in range(2):                       # 第一次点击常常只把窗口激活，弹层不会开
        # 类名一起给：面板标题（绘制/修改）共用同一个样式类，而名字与所在 Group 重名，
        # 只按名字点会"定位不到唯一控件"——这不是用例写错，是控件本身必须以组合维度定位。
        d = probe.click_at(_tree(probe, "sub_click"), name=sub["ctl"], cls=sub.get("cls", ""))
        after = _tree(probe, "sub_after")
        sig = signature(after.text, ignore=VOLATILE)
        tries.append((i, d.get("added"), d.get("removed"), d.get("changed"), after.nodes,
                      sig == before_sig, d.get("front"), d.get("blind")))
        if after.nodes >= 40 and sig != before_sig:
            opened = after
            break
    # 失败信息要能分清五件事：点歪了（diff 全 0）、点到了但没弹层（diff>0 而签名不变）、
    # 弹层开了又被别的东西盖住、基线本身就不在该在的页上，以及
    # **点的那一刻窗口被别的窗口压在下面**（`front=False`，blind 记重抬了几次）。
    # 只报 "155 → 155" 时这五种看起来一模一样，只能靠猜去改用例。
    #
    # 形态名必须**自己算好写进来**（`why=`）：pytest 会把过长的断言消息用 "..." 截断，
    # 原始元组一旦被截，事后按正则解析就全失效——0.1.40 实测，明明"树动了、弹层没开"，
    # 最后只能记成 assert_other（= 产品的锅）。算好的名字短，截也截不掉。
    assert opened is not None, (sub["ctl"], "why=" + tries_bucket(tries),
                                before.nodes, before_body, sub.get("body", ""), tries)
    probe.press_escape(2)                    # 收弹层用 ESC：浮层会把箭头节点替换掉，再点不一定收得回


@pytest.mark.parametrize("panel", PANELS, ids=[p["name"] for p in PANELS])
def test_panel_opens(probe, panel):
    # 顶栏面板只有在"干净的首屏"才稳定存在：先回第一个标签页，再发 ESC 收掉弹层
    if TABS:
        _goto(probe, TABS[0]["nav"], TABS[0]["body"])
    probe.press_escape(1)
    before = probe.snap("panel_before")
    # 顶栏面板的 automation_id 是空的，稳定标识在 CSS 类（app-btn / search-btn），按类兜底
    d = probe.click_at(before, name=panel["name"], cls=panel["cls"])
    assert d["added"] + d["removed"] + d["changed"] >= 1, (panel["name"], d)
    # 收面板用 ESC：弹层打开时顶栏那个按钮的节点可能被菜单内容替换，再点一次不一定能收
    probe.press_escape(2)
    after = probe.snap("panel_after")
    assert after.nodes <= before.nodes + 5, ("面板没有收回去", panel["name"], before.nodes, after.nodes)
