"""把"页面采集"的产物变成可执行的测试点：文档 + pytest 套件，一套模板通用。

输入是 tools/pages.py 采出来的资产目录（index.json + 每页 model.txt + png）：
  index.json 里每行是一页（页面名、导航控件、节点数、结构签名、截图、父页）。

输出：
  - docs/plans/<app>-pages.md   人读：页面矩阵、逐页测试点、缺口、跑法
  - 可选 --emit-pytest          生成 pytest 套件（每页一条可达性 + 控件在位 + 子面板开合）

测试点只从"控件树里真有的东西"推：签名/节点数/控件名/导航控件，
不臆造操作，也不点危险入口（关闭/保存/打开/新建/打印/导出/登录）。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from pathlib import Path

# 和 tools/pages.py 同一条规矩：工具自己能跑，不要求调用方先 export PYTHONPATH。
# 缺这两行时 `python tools/testpoints.py --help` 直接 ModuleNotFoundError: gpkit，
# 而它恰恰是"新接一个产品"时要先看接口的那个工具。
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "integrations"))

from gpkit.gp import model_nodes  # noqa: E402
from gpkit.page import NAMABLE_TYPES, body_of, denied, unique_named  # noqa: E402,F401

# 危险名单兜底：index.json 没写 deny 时用这份（正常路径下由档案 + 采集写进 index）
DENY = {
    "关闭", "退出", "保存", "打开", "新建图形", "打印", "导出", "登录", "卸载", "更新",
    "Close", "Exit", "Save", "Open", "Print", "Export", "Sign", "Login", "Update",
}
# 每页最多列几个"在位"控件：够证明页面真的换过来了，又不至于一条用例断言几十个
INVENTORY_PER_PAGE = 6
# 采集时过滤掉的"运行时状态文字"（由 index.json 灌入，见 load_pages）。空 = 不过滤。
VOLATILE: list[str] = []


def load_pages(pages_dir: Path) -> tuple[list[dict], dict]:
    index = json.loads((pages_dir / "index.json").read_text(encoding="utf-8"))
    identity = index.get("identity", {"class": "rb-body"})
    deny = {d.lower() for d in index.get("deny", DENY)}
    # 签名口径跟着账本走：采集时滤掉了哪些"状态文字"，这里和生成的用例里必须一致，
    # 否则同一个页面在采集进程和 pytest 进程里算出两个签名，断言会凭空失败。
    VOLATILE.extend(index.get("volatile", []))
    pages = []
    for row in index["pages"]:
        model = Path(row["model"])
        if not model.is_absolute():
            model = (Path.cwd() / model).resolve()
        text = model.read_text(encoding="utf-8")
        nodes = model_nodes(text)
        pages.append({**row, "nodes_list": nodes, "body": row.get("body") or body_of(text, identity),
                      "controls": unique_named(nodes, row["name"], deny)})
    return pages, index


def classify(pages: list[dict]) -> dict[str, list[dict]]:
    tabs, subs, panels = [], [], []
    for p in pages:
        slug = p["slug"]
        if slug == "00_root":
            continue
        if p["parent"]:
            subs.append(p)
        elif p["nav_auto"].startswith("app-btn") or p["nav_auto"].startswith("search-btn"):
            panels.append(p)
        else:
            tabs.append(p)
    return {"tabs": tabs, "subs": subs, "panels": panels}


def build_points(pages: list[dict]) -> list[dict]:
    groups = classify(pages)
    points: list[dict] = []

    for t in groups["tabs"]:
        nav = t["nav_auto"]
        points.append({
            "id": f"tab-{nav}", "page": t["name"], "priority": "P0", "kind": "reach",
            "nav": nav, "body": t["body"], "nodes": t["nodes"],
            "action": f"点标签页 {nav}",
            "expect": f"功能区标题变成「{t['body']}」，结构 diff>=1",
            "why": f"标签页是该页的唯一入口，{t['nodes']} 个节点证明页面确实展开了",
        })
        controls = t["controls"][:INVENTORY_PER_PAGE]
        if controls:
            points.append({
                "id": f"inv-{nav}", "page": t["name"], "priority": "P1", "kind": "inventory",
                "nav": nav, "controls": [c["name"] for c in controls],
                "action": "逐一点位查询",
                "expect": "每个控件命中数 >=1",
                "why": f"这一页有 {len(t['controls'])} 个名字唯一的可交互控件，取前 {len(controls)} 个当页面指纹",
            })

    for s in groups["subs"]:
        parent = next((p for p in pages if p["slug"] == s["parent"]), {})
        ctl = s["name"].split(" / ")[-1]
        points.append({
            "id": f"sub-{s['slug']}", "page": s["name"], "priority": "P1", "kind": "toggle",
            "nav": s["nav_auto"], "parent": parent.get("nav_auto", ""), "parent_slug": s["parent"],
            "ctl": ctl, "name": s["name"], "cls": s.get("entry_cls", ""),
            "nodes": s["nodes"], "parent_nodes": parent.get("nodes", 0),
            "parent_body": parent.get("body", ""),
            "action": f"在「{parent.get('name', '根页面')}」里点开下拉「{ctl}」",
            "expect": "节点数增加（弹层出现）；再点一次回落",
            "why": "下拉子面板是网页控件，没有 InvokePattern，必须走坐标点击并核对结构变化",
        })

    for pn in groups["panels"]:
        points.append({
            "id": f"panel-{pn['slug']}", "page": pn["name"], "priority": "P1", "kind": "panel",
            "nav": pn["nav_auto"], "name": pn["name"], "ctl": pn["name"], "nodes": pn["nodes"],
            "cls": pn.get("entry_cls", ""),
            "action": f"点开顶栏 {pn['name']}",
            "expect": "节点数变化 >=1，关闭后回落",
            "why": "顶栏面板是全局入口，不随标签页变",
        })
    return points


def coverage_line(index: dict) -> str:
    """把采集侧的覆盖账本翻成一句话；没采全就明说，别让读者以为"没有"。"""
    cov = index.get("coverage") or {}
    if not cov:
        return ""
    label = {"tabs": "标签页", "ribbon_subs": "功能区下拉", "status_subs": "状态栏下拉", "panels": "顶栏面板"}
    parts = [f"{label.get(k, k)} {v.get('captured', 0)}/{v.get('found', 0)}" for k, v in cov.items()]
    text = "覆盖：" + "、".join(parts)
    skipped = index.get("skipped") or {}
    if skipped:
        detail = "、".join(f"{label.get(k, k)} 少 {v}" for k, v in skipped.items())
        text += f"（{detail}：未采集，属未验证覆盖，不等于不存在）"
    unopened = index.get("unopened") or []
    if unopened:
        names = "、".join(f"`{u.split(': ', 1)[-1]}`" for u in unopened[:3])
        more = "" if len(unopened) <= 3 else f" 等 {len(unopened)} 个"
        text += f"；点了没反应{more}：{names}"
    nc = index.get("not_closed") or []
    if nc:
        names = "、".join(f"`{x}`" for x in nc[:3])
        more = "" if len(nc) <= 3 else f" 等 {len(nc)} 个"
        text += f"；浮层没关干净{more}：{names}（采到了但环境没恢复，判据基线可能已漂移）"
    return text


def render_md(app: str, pages: list[dict], points: list[dict], plan_path: Path | None = None,
              index: dict | None = None) -> str:
    groups = classify(pages)
    # 认页口径与采集端一致：有菜单增量就按增量算，没有才退回整树签名。
    # 否则 5 个结构相同的下拉会被算成 1 种结构，"页数看着够"是假的够。
    sig = len({(p.get("delta_signature") or p["signature"]) for p in pages})
    lines = [f"# {app} 页面测试点（控件树 + 截图推导）", "",
             f"- 页面数：{len(pages)}（结构签名 {sig} 种）",
             f"- 标签页 {len(groups['tabs'])} / 子面板 {len(groups['subs'])} / 顶栏面板 {len(groups['panels'])}",
             f"- 测试点：{len(points)}（P0 {sum(1 for p in points if p['priority'] == 'P0')} / "
             f"P1 {sum(1 for p in points if p['priority'] == 'P1')}）"]
    # 采集侧漏掉的分支要在这里说清楚：没采到 ≠ 不存在，测试点覆盖不到的地方必须看得见
    cov_line = coverage_line(index or {})
    if cov_line:
        lines.append(f"- {cov_line}")
    lines += ["",
              "## 页面矩阵", "",
              "| 页面 | 入口控件 | 功能区 | 节点 | 结构签名 | 截图 |",
              "|---|---|---|---|---|---|"]
    for p in pages:
        png = Path(p["png"])
        # 文档在 docs/plans/，截图在 draft/integrations/<t>/pages/：链接必须是能点开的相对路径
        link = os.path.relpath(png, (plan_path.parent if plan_path else Path.cwd())).replace(os.sep, "/")
        lines.append(f"| {p['name']} | `{p['nav_auto'] or '-'}` | {p['body'] or '-'} | {p['nodes']} | "
                     f"`{'Δ' + p['delta_signature'] if p.get('delta_signature') else p['signature']}` | "
                     f"![{png.name}]({link}) |")
    lines += ["", "## 测试点", "", "| 优先级 | 测试点 | 页面 | 动作 | 断言 | 依据 |", "|---|---|---|---|---|---|"]
    for p in points:
        lines.append(f"| {p['priority']} | `{p['id']}` | {p['page']} | {p['action']} | {p['expect']} | {p['why']} |")
    lines += ["", "## 图标按钮（悬停提示取到的内容）", ""]
    tips = (index or {}).get("tips", {}) or {}
    got = [(slug, it) for slug, blk in tips.items() for it in blk.get("got", [])]
    none = [(slug, it) for slug, blk in tips.items() for it in blk.get("none", [])]
    if not got and not none:
        lines.append("- 本次没有图标按钮候选（或采集时 `--max-tips` 设成了不取）。")
    else:
        lines.append(f"- 取到提示 {len(got)} 个、悬停无气泡 {len(none)} 个。"
                     "按钮在界面上只有一个图标，这里的内容是鼠标悬停读出来的，不是从图标猜的。")
        lines += ["", "| 页面 | 按钮 | 类名 | 提示文字 | 命令 |", "|---|---|---|---|---|"]
        for slug, it in got:
            lines.append(f"| {slug} | {it['name'] or '(无名字)'} | `{it['cls']}` | {it['tip']} | `{it['cmd'] or '-'}` |")
        for slug, it in none:
            lines.append(f"| {slug} | {it['name'] or '(无名字)'} | `{it['cls']}` | — 悬停无气泡 | - |")

    lines += ["", "## 覆盖缺口", ""]
    gap = []
    no_nav = [p for p in pages if p["slug"] != "00_root" and not p["nav_auto"]]
    if no_nav:
        gap.append(f"{len(no_nav)} 页没有记录入口控件，回归时无法自动到达")
    for p in pages:
        if p["nodes"] < 20:
            gap.append(f"{p['name']} 只采到 {p['nodes']} 个节点，可能是无障碍树没建完")
    dup = [p for p in pages if p["dedup"]]
    if dup:
        # "需要人工确认"不是判据。用二级键（父页 + 增量签名）判一次：同组里有 dedup
        # 关系的就是同一页，没有的真分不开——后者才是缺口，前者只是同一页被数了两次。
        try:
            from gpkit.page import collision_report  # noqa: E402
            rep = collision_report(pages)
        except Exception:  # pragma: no cover - 老账本没有 delta 字段时的退路
            rep = None
        if rep and rep.get("collide"):
            slugs = "、".join("/".join(g) for g in rep["collide"])
            gap.append(f"{len(rep['collide'])} 组页面判据分不开（父页与增量签名都相同）：{slugs}")
        if rep and rep.get("expected"):
            n = sum(len(g) - 1 for g in rep["expected"])
            gap.append(f"{n} 页与别的入口是同一页（dedup 已指向对方），不重复计覆盖")
        elif not rep:
            gap.append(f"{len(dup)} 页的签名与别的页相同，未判是否同一页")
    gap.append("对话框（新建图形/打开/保存）不在自动用例里：会弹系统窗口，挡住后续用例的窗口绑定")
    gap.append("画布（Document）只有坐标没有语义，几何正确性要靠 tools/draw.py 的像素 diff 单独验")
    lines += [f"- {g}" for g in gap]
    lines += ["", "## 怎么跑", "",
              "- 建档（换产品只写 JSON）：`scripts/new-target.ps1 -Name <app> -App \"path:<SUT>.exe\" -Depth 14`",
              "- 全链路：`scripts/test-product.ps1 -Target <app>`（采页面→本文档→套件→残留检查）",
              "- 只跑套件：`scripts/test-product.ps1 -Target <app> -SkipCapture`",
              "",
              "每个用例自己拉实例、自己关实例：套件级 fixture 负责 launch/close；"
              "收尾按实例身份（pid + 创建时间）判，跑完要求本次实例进程数为 0。", ""]
    return "\n".join(lines)


def emit_pytest(app: str, exe: str, pages: list[dict], points: list[dict], identity: dict,
                env: dict | None = None, depth: int = 14) -> str:
    p0 = [p for p in points if p["kind"] == "reach"]
    inv = [p for p in points if p["kind"] == "inventory"]
    tog = [p for p in points if p["kind"] == "toggle"]
    panels = [p for p in points if p["kind"] == "panel"]
    tabs = json.dumps([{"nav": p["nav"], "body": p["body"], "page": p["page"]} for p in p0],
                      ensure_ascii=False, indent=4)
    invs = json.dumps([{"nav": p["nav"], "controls": p["controls"], "page": p["page"],
                        "body": next(t["body"] for t in p0 if t["nav"] == p["nav"])} for p in inv],
                      ensure_ascii=False, indent=4)
    togs = json.dumps([{"parent": p["parent"], "ctl": p["ctl"], "cls": p["cls"], "page": p["page"],
                        "nodes": p.get("nodes", 0), "body": p.get("parent_body", "")} for p in tog],
                      ensure_ascii=False, indent=4)
    pns = json.dumps([{"name": p["ctl"], "cls": p["nav"], "page": p["page"]} for p in panels],
                     ensure_ascii=False, indent=4)
    volatile = json.dumps(VOLATILE, ensure_ascii=False)
    return f'''"""由 tools/testpoints.py 生成的 {app} 页面回归套件（勿手改，改规则改生成器）。

测试点来源：draft/integrations/{app}/pages 的控件树 + 截图，见 docs/plans/{app}-pages.md。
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

APP = r"{exe}"
IDENTITY = {json.dumps(identity, ensure_ascii=False)}
DEPTH = {depth}
ENV = {json.dumps(env or {}, ensure_ascii=False)}
TABS = {tabs}
INVENTORY = {invs}
TOGGLES = {togs}
PANELS = {pns}
# 采集时过滤掉的"运行时状态文字"（`已修改` 之类）。这份必须与 index.json 的 volatile 一致：
# 生成物跑在独立进程里，拿不到采集进程的状态，口径只能随生成物一起写下来。
VOLATILE = {volatile}

pytestmark = [pytest.mark.gui, pytest.mark.cad, pytest.mark.slow]


def _body(text: str) -> str:
    # 判据本体在 gpkit.page（采集、生成、断言同一份），这里只绑定本目标的 identity
    return body_of(text, IDENTITY)


@pytest.fixture(scope="module")
def probe():
    # WebView2 的无障碍树默认按需关闭，启动前注入才拿得到 DOM 层节点
    for k, v in ENV.items():
        os.environ[k] = str(v)
    p = Probe(APP, workdir=ROOT / "draft" / "reports" / "{app}", depth=DEPTH)
    p.launch()
    try:
        p.wait_nodes(120, tag="boot")
        yield p
    finally:
        p.close()
        # 用户硬要求：用例开的实例必须收尾，进程数不为 0 就是红
        assert p.alive_count() == 0, "{app} 实例没有收尾"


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
        snap = probe.wait_nodes(40, tag=tag if attempt == 0 else f"{{tag}}_r{{attempt}}")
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
'''


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", required=True, help="tools/pages.py 的输出目录（含 index.json）")
    ap.add_argument("--app", required=True, help="应用名（文档标题、套件名）")
    ap.add_argument("--exe", default="", help="SUT 启动参数，默认取 index.json 里的 app")
    ap.add_argument("--out-md", required=True)
    ap.add_argument("--emit-pytest", default="")
    a = ap.parse_args()

    pages_dir = Path(a.pages).resolve()
    pages, index = load_pages(pages_dir)
    points = build_points(pages)
    exe = a.exe or index["app"]

    Path(a.out_md).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out_md).write_text(render_md(a.app, pages, points, Path(a.out_md), index), encoding="utf-8")
    if a.emit_pytest:
        Path(a.emit_pytest).parent.mkdir(parents=True, exist_ok=True)
        Path(a.emit_pytest).write_text(
            emit_pytest(a.app, exe, pages, points, index.get("identity", {}),
                        env=index.get("env", {}), depth=int(index.get("depth", 14))),
            encoding="utf-8")

    # 这里的 partial 必须跟 index.json 说的一致：只看 skipped 会把"有点了没反应"的采集
    # 报成 partial=false，下游读一行日志就以为采全了（本工具自己踩过这个坑）。
    skipped = index.get("skipped") or {}
    partial = bool(index.get("partial")) or bool(skipped)
    # 采集端新增的两类"看着齐、其实不可信"：没回到首页（那几页没采）和上下文不对
    # （采到了但功能区身份不是首页）。旧资产没有这两个字段，读出来是空列表。
    home_lost = index.get("home_lost") or []
    wrong_ctx = index.get("wrong_ctx") or []
    partial = partial or bool(home_lost) or bool(wrong_ctx)
    print(f"POINTS app={a.app} pages={len(pages)} points={len(points)} "
          f"p0={sum(1 for p in points if p['priority'] == 'P0')} "
          f"partial={str(partial).lower()}"
          f"{' volatile=' + ','.join(VOLATILE) if VOLATILE else ''}")
    if home_lost:
        print(f"POINTS_HOME_LOST {len(home_lost)}（状态栏/顶栏那几页没采）")
    if wrong_ctx:
        print(f"POINTS_WRONG_CTX {len(wrong_ctx)}（采到了但上下文不对，别当证据）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())








