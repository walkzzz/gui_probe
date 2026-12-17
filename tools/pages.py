"""页面发现与采集：从控件树里找"导航控件"，逐页采控件树 + 截图。

设计规矩（这一层不认识任何具体产品）：
  - 产品特有的东西（exe、深度、环境变量、导航控件的类名前缀、"这页是谁"的判据）全在
    `targets/<name>.json` 里，由 gpkit.target 读进来；
  - 点击一律走 `Probe.click_at()`（UIA 有元素没 Invoke 也没关系，坐标点击 + 结构变化断言）；
  - 页面的身份用 profile 的 identity（CAD 是功能区标题 rb-body），比节点数可靠；
  - 危险入口（关闭/保存/打开/新建/打印/导出/登录 + 档案里的额外名单）不参与采集。

产物（给 tools/testpoints.py 吃）：
  index.json   页面清单 + 每页的 model/raw/png/签名/入口控件/父页
  pages.md     人读目录（带截图）
  每页 raw.json / model.txt / png / overlay.png

末行：PAGES_OK pages=N keys=K sig=S partial=<bool> … out=<dir>
     `keys` 是能分开几页（与 `PAGES_UNIQUE key=` 同源），`sig` 只是整树签名种数（诊断）。
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "integrations"))

from gpkit.gp import Probe, ProbeError, model_nodes  # noqa: E402
from gpkit.page import (body_of, delta_signature, recur_of, recur_summary,  # noqa: E402
                        collision_report, collision_summary, ledger_rows, pages_ok_line,
                        precheck_of, precheck_summary,
                        recur_window_of, signature, slugify, tip_candidates,
                        unopened_bucket)
from gpkit.target import load_target  # noqa: E402

# 本轮档案声明的"运行时状态文字"（如 `已修改`）。签名要把它们滤掉：同一页在文档脏/干净
# 两种状态下不该算成两页。灌值在 main()，判据本体在 gpkit.page.signature。
_VOLATILE: list[str] = []


def S(text: str) -> str:
    """本进程的签名口径：永远是"档案过滤集 + 结构签名"，别在各处自己拼。"""
    return signature(text, ignore=_VOLATILE)


def identity_of(nodes: list[dict], t) -> str:
    """页面身份：档案指的那一列（CAD 是功能区标题 rb-body）。判据本体在 gpkit.page。"""
    want_cls, want_auto = t.identity_class, t.identity_auto
    for n in nodes:
        if want_cls and n["class"] == want_cls:
            return n["name"]
        if want_auto and n["auto"] == want_auto:
            return n["name"]
    return ""


def nav_candidates(nodes: list[dict], t) -> tuple[list[dict], list[dict], list[dict], list[dict]]:
    """导航控件分四类：标签页 / 功能区下拉 / 状态栏下拉 / 顶栏面板。

    网页控件的稳定标识常放在 CSS 类列（`rb-lg-arrow`），automation_id 反而是空的，
    所以 key 取 auto 优先、没有就用 class。同类里重复的自动化标识不能拿来做定位，
    下拉就退回"名字唯一"（`圆 options` 这类名字在这套 SUT 里是唯一的）。

    唯一性按 **（类名, 名字）** 数，不按全树名字数：功能区面板标题 `绘制` 的按钮
    叫 `rb-panel-title has-more`，而它所属的分组 Group 也叫 `绘制`——按全树数会
    数出 2，把整个面板标题下拉静悄悄丢掉（这是漏采 绘制/修改 下拉的真实原因）。
    """
    nav = t.nav
    auto_key = Counter(n["auto"] for n in nodes if n["auto"])
    cls_key = Counter(n["class"] for n in nodes if n["class"])
    cls_name_key = Counter((n["class"], n["name"]) for n in nodes if n["name"])
    tabs, ribbon, status, panels = [], [], [], []
    for n in nodes:
        auto, cls, name = n["auto"], n["class"], n["name"]
        key = auto or cls
        if nav.denied(name, key):
            continue
        uniq = name and cls_name_key[(cls, name)] == 1
        if n["type"] == nav.tab_type and auto and auto_key[auto] == 1:
            tabs.append(n)
        elif uniq and (nav.is_ribbon(cls) or nav.is_panel_title(cls)):
            ribbon.append(n)          # 面板标题下拉和按钮下拉同属"当前标签页的子面板"
        elif uniq and nav.is_status(cls):
            status.append(n)
        elif cls in nav.panels and cls_key[cls] == 1:
            panels.append(n)
    tabs.sort(key=lambda n: n["bounds"][0])
    ribbon.sort(key=lambda n: (n["bounds"][1], n["bounds"][0]))  # 按行、再按左→右
    return tabs, ribbon, status, panels


def wait_until(p: Probe, tag: str, pred, timeout: float = 3.0, interval: float = 0.15):
    """等到快照满足条件为止，返回最后一张快照（等不到也返回，由调用方判对错）。

    不用固定 sleep：0.3 秒在快机器上是白等，在慢机器上是不够——两种都会让采集结果随机。
    轮询的粒度就是"重新取一次树"，条件成立即走，永远不猜。
    """
    end = time.time() + timeout
    snap = p.snap(tag)
    while not pred(snap) and time.time() < end:
        time.sleep(interval)
        snap = p.snap(tag)
    return snap


def record(p: Probe, t, tag: str, idx: int, name: str, nav: str, parent: str,
           sigs: dict, rows: list, snap=None, min_nodes: int = 0, entry_cls: str = "",
           parent_text: str = "") -> dict:
    # WebView2 的无障碍树是"按需建立、断连即收"的：只拿到窗口框架时再等一会儿，
    # 别把 14 个壳节点当成一个页面存下来。
    snap = snap or p.snap(tag)
    floor = min_nodes or t.min_nodes
    deadline = time.time() + 6
    while snap.nodes < floor and time.time() < deadline:
        time.sleep(0.6)
        snap = p.snap(tag)
    nodes = model_nodes(snap.text)
    body = identity_of(nodes, t)
    sig = S(snap.text)
    # 增量签名：只算"相对父页新增了什么"。有增量就按增量认页——结构相同的 5 个下拉
    # 才能分开，而且窗口变形时父页怎么重排都不影响它。
    delta = delta_signature(parent_text, snap.text) if parent_text else ""
    dedup_key = delta or sig
    shot = p.shot(snap, tag)
    row = {
        "idx": idx, "slug": tag, "name": name, "nav_auto": nav, "parent": parent,
        # 入口控件的类名单独记：面板标题这类控件的 class 是共用样式类、名字又和容器重名，
        # 套件里只按名字点会"定位不到唯一控件"。类名留在资产里，生成器才能原样带上。
        "entry_cls": entry_cls,
        "nodes": snap.nodes, "body": body, "signature": sig, "delta_signature": delta,
        "dedup": sigs.get(dedup_key),
        "raw": str(snap.raw), "model": str(snap.model),
        "png": shot["png"], "overlay": shot["overlay"], "_snap": snap,
        "verdict": shot["verdict"], "shot_reason": shot.get("reason", ""),
        "in_window": shot["in_window"],
    }
    sigs.setdefault(dedup_key, tag)
    rows.append(row)
    print(f"  page {tag} nodes={snap.nodes} body={body or '-'} "
          f"verdict={shot['verdict']} dup_of={row['dedup'] or '-'}")
    return row


def collect_tips(p: Probe, t, snap, nodes: list[dict], budget: int) -> dict:
    """对"只有图标"的按钮逐个悬停，把提示文字记成它的内容。

    为什么要单独一轮：这类按钮在无障碍树里 name 为空或只有半个名字（`删除`），
    界面上也只有图标，真正的内容（命令名 + 快捷键）只在悬停提示里。
    不采这一轮，测试点和断言就只能绕开它们，等于这一整类控件不存在。

    预算按页算（budget），且**每页都报账**：候选多少、拿到多少、没提示多少。
    "没提示"是事实（有的控件就是不弹气泡），不能算成"没采"。
    """
    cands = tip_candidates(nodes, t.nav.icon_only, t.nav.deny)
    limit = 0 if budget < 0 else (len(cands) if budget == 0 else min(budget, len(cands)))
    got, none, retried = [], [], []
    for n in cands[:limit]:
        r = p.hover_tip(snap, auto=n["auto"], name=n["name"], cls=n["class"])
        # 取不到提示有两种原因：控件真的不弹气泡，和这一次悬停没赶上。
        # 实测同一页连跑三轮 17/17 全取到，而全量那一轮是 8/9——不重试就会把
        # 抖动写进资产，下一版再读就成了"这些按钮没有内容"的假事实。
        # 重试一次仍然取不到，才认作 none。
        was_retried = False
        if r["state"] != "got":
            time.sleep(0.3)
            r2 = p.hover_tip(snap, auto=n["auto"], name=n["name"], cls=n["class"])
            if r2["state"] == "got":
                r, was_retried = r2, True
                retried.append(n["name"])
        item = {"id": n["id"], "name": n["name"], "cls": n["class"],
                "bounds": n["bounds"], "tip": r["tip"], "cmd": r["cmd"], "state": r["state"],
                "retried": was_retried}
        (got if r["state"] == "got" else none).append(item)
    # 悬停完把鼠标放回画布：气泡不收掉会盖住下面要点的箭头
    l, tp, rr, bb = p.window_rect()
    if rr > l and bb > tp:
        p._hover_xy(l + (rr - l) // 2, tp + (bb - tp) * 3 // 4)
    return {"candidates": len(cands), "budget": limit,
            "got": got, "none": none,
            "retried": retried,
            "skipped": max(0, len(cands) - limit)}


def _root_rect(text: str) -> str:
    """取控件树里根节点（e0）的窗口矩形。

    所有坐标点击都是"相对窗口 rect + 快照里的相对位置"算出来的。窗口一旦被
    最大化/移动，这份快照里的坐标就整体偏了，但点击照样会命中**某个**控件、
    结构照样会变——于是判定为"打开成功"。踩过一次：CAD 启动后自己从
    232,50,1688,989 切成 -8,-8,1928,1040，12 个下拉全部点到同一个面板标题上，
    采回 12 份一样的树，页数还是 24，partial 还是 false。
    """
    for ln in text.splitlines():
        if ln.startswith("e0|"):
            parts = ln.split("|")
            return parts[-1].strip() if parts else ""
    return ""


def wait_window_stable(p: Probe, tag: str = "winstable", tries: int = 8) -> str:
    """等窗口矩形连续两次相同再开干。

    应用启动后常有一小段"先按默认尺寸铺开、再切成最大化/记住的位置"的动作。
    在这段里拍的第一张快照不能用来算坐标，否则后面每一次点击都错位。
    """
    last = ""
    for _ in range(tries):
        s = p.snap(tag)
        rect = _root_rect(s.text) if s.nodes >= 20 else ""
        if rect and rect == last:
            return rect
        last = rect
        time.sleep(0.5)
    return last


def click_node(p: Probe, t, snap, node: dict, expect_body: str = "",
               tag: str = "nav") -> bool:
    """点一个导航控件，返回"结构是否真的变了"。

    判据是**结构签名变了**（或者标签页标题到了），不是 click_at 的 diff：
    diff 会把"只是把窗口激活、焦点挪了一下"也算成成功，于是没打开的下拉被当成
    "已经采到"，再被 dup 判成"与根页重复的一页"——资产看着完整，点其实丢了。

    标签页（`expect_body` 非空）必须切到位，切不到就重试，三次都没有才算失败；
    下拉/箭头（`expect_body` 为空）允许不开：CAD 里确实有控件点了没反应，
    那是要记下来的事实，不是让整轮采集崩掉的理由。
    """
    # 点之前核对窗口矩形：拿旧快照的坐标去点一个已经变形/搬家的窗口，
    # 会"点中别的东西而且成功"，这是最坏的一种假绿——见 _root_rect 的说明。
    want = _root_rect(snap.text) if snap.nodes >= 20 else ""
    if want:
        now = p.snap(tag + "_rect")
        if now.nodes >= 20 and _root_rect(now.text) != want:
            snap = now
    before_sig = S(snap.text) if snap.nodes >= 20 else ""
    cur = snap
    # 每次点击的形态记下来（与产品层 junit 里那串元组同格式），失败时才能说出是哪一种。
    # 只写一句"点了没反应"的账本，下一轮既分不清"没点到"还是"层没开"，也没法判断
    # 这是偶发还是结构性——而那正是"要不要重采 20 分钟"的依据。
    tries: list[tuple] = []
    blocked_by = ""
    for i in range(3):
        d = p.click_at(cur, auto=node["auto"], name=node["name"], cls=node["class"])
        if not d.get("front", True):
            blocked_by = d.get("blocked_by") or blocked_by
        after = d["after"] if d["after"].nodes >= 20 else p.wait_nodes(40, tag=tag + "_c")
        same_sig = S(after.text) == before_sig if after.nodes >= 20 else True
        tries.append((i, d.get("added", 0), d.get("removed", 0), d.get("changed", 0),
                      after.nodes, same_sig, d.get("front", True), d.get("blind", 0)))
        if expect_body:
            seen = identity_of(model_nodes(after.text), t) if after.nodes >= 20 else ""
            if seen == expect_body:
                return True
            # 切页动画没走完时树里还是上一页的标题，等一下再看；仍然不对就再点一次
            end = time.time() + 2.5
            while seen != expect_body and time.time() < end:
                time.sleep(0.15)
                s = p.snap(tag)
                if s.nodes >= 20:
                    seen = identity_of(model_nodes(s.text), t)
                    after = s
            if seen == expect_body:
                return True
            cur = after
            continue
        # 判定"打开了"要看节点数**变了**，不是"变多了"：居中的模态对话框会把主树裁掉，
        # 「搜索命令」实测 155 → 71（只留对话框和命令列表）。要求"增加"会把这种真打开
        # 判成没打开，然后第二轮拿模态快照去定位那个按钮，报"定位不到唯一控件"。
        # 而鼠标悬停只改属性、节点数不变，仍然被挡在外面。
        if after.nodes >= 40 and after.nodes != cur.nodes and S(after.text) != before_sig:
            return True
        # 菜单渲染有延迟：0.3 秒时还没出现，此刻的签名只是 hover 态。给它 1.2 秒等真变化。
        if after.nodes >= 40:
            end = time.time() + 1.2
            while time.time() < end:
                time.sleep(0.2)
                s = p.snap(tag + "_settle")
                if s.nodes != cur.nodes and S(s.text) != before_sig:
                    return True
                after = s
        cur = after
        time.sleep(0.25)
    if expect_body:
        seen = identity_of(model_nodes(cur.text), t) if cur.nodes >= 20 else ""
        raise _diag_error(f"点完没到目标页：期望「{expect_body}」实际「{seen}」",
                          snap, cur, tries, sig_moved=None, blocked_by=blocked_by)
    # 失败原因必须带出来。账本上只写一个 "unopened"，下一轮没人知道它是
    # "没弹层"、"弹了又被收掉"、还是"树塌到 40 以下"——三种事的处置完全不同。
    # 降级（不抛）由 try_click 决定，这里只负责把"为什么"构造好。
    thin = cur.nodes < 40
    sig_moved = S(cur.text) != before_sig
    raise _diag_error(
        f"点了没变化：{node['name'] or node['auto'] or node['class']}"
        f"（nodes {snap.nodes}→{cur.nodes}，"
        f"{'树太薄不足 40' if thin else ('签名变了但不足判据' if sig_moved else '节点数与签名都没变')}）",
        snap, cur, tries, sig_moved=sig_moved, blocked_by=blocked_by)


def _diag_error(msg: str, before, after, tries: list, sig_moved=None, blocked_by: str = "") -> ProbeError:
    """把"为什么没开"连同证据一起挂到异常上，消息本身仍然人读得懂。

    诊断信息不能只往字符串里塞：调用方要按字段聚合（这轮 5 个没开，是 5 个不同原因
    还是同一个原因重复 5 次？），字符串只能靠正则猜。挂成属性，谁需要谁来读。
    """
    e = ProbeError(msg)
    e.diag = {
        "nodes_before": int(getattr(before, "nodes", 0)),
        "nodes_after": int(getattr(after, "nodes", 0)),
        "sig_moved": bool(sig_moved),
        "tries": tries,
        "front": bool(tries[-1][6]) if tries else None,
        "bucket": unopened_bucket(msg, {"tries": tries}),
        "blocked_by": blocked_by,
    }
    return e


def try_click(p: Probe, t, snap, node: dict, expect_body: str = "", tag: str = "nav")\
        -> tuple[bool, str, dict]:
    """点一下，把"定位不到"降级成"没打开"，不让单个入口把整轮采集变成零资产。

    定位失败是本地事实（懒渲染、名字被替换、节点只在某个状态下存在）。处置应该是
    "记下来 + 继续采下一个"，而不是让前面 20 分钟采到的页一起丢掉——0.1.32 收尾时
    就是这么崩的：`搜索命令` 那一下定位不到，整轮 22 页全没落盘。

    第三个返回值是诊断（形态名、前后节点数、每次点击的形态元组）。账本要存的是它，
    不是一句人话——人话只能看，不能聚合。
    """
    try:
        return click_node(p, t, snap, node, expect_body=expect_body, tag=tag), "", {}
    except ProbeError as e:
        diag = dict(getattr(e, "diag", {}) or {})
        diag.setdefault("bucket", unopened_bucket(str(e), diag))
        # 拒绝盲点是在 click_at 里抛的，那条路上没有 d，blocker 只能从 Probe 上取。
        if not diag.get("blocked_by"):
            diag["blocked_by"] = getattr(p, "last_blocker", "") or ""
        return False, str(e).replace("\n", " ")[:160], diag


def note_unopened(book: list, kind: str, label: str, why: str = "",
                  diag: dict | None = None) -> None:
    """记一笔"没打开"。人话给页面看，字段给下一轮的工具看。

    只存人话的代价是实测过的：连续两轮都出现过 `绘制` 点不开，账本上都是
    "点了没反应"，看不出是同一个原因还是两次不同原因——于是两轮都只能整轮重采，
    既不知道重采会不会好，也不知道该改哪段代码。字段落下来，第二次发生时就能对着
    上一轮的同名入口比形态，而不是重新猜。
    """
    d = dict(diag or {})
    book.append({
        "kind": kind,
        "label": label,
        "why": (why or "")[:160],
        "bucket": d.get("bucket") or unopened_bucket(why, d),
        "nodes_before": d.get("nodes_before"),
        "nodes_after": d.get("nodes_after"),
        "front": d.get("front"),
        "blocker": (d.get("blocked_by") or None),
        "attempts": len(d.get("tries") or []) or None,
    })


def unopened_summary(book: list[dict]) -> str:
    """一行汇总：`PAGES_UNOPENED n=3 buckets=click_miss:2 locate_fail:1`。

    为什么按 bucket 排序输出而不是按入口排：决定"要不要重采"看的是原因，
    不是名字。同一原因重复，多半是判据/环境问题；各色原因散开，才是产品真的
    有些控件不弹层。
    """
    from collections import Counter
    c = Counter(u.get("bucket", "unknown") for u in book)
    parts = " ".join(f"{k}:{v}" for k, v in sorted(c.items(), key=lambda kv: (-kv[1], kv[0])))
    # 抬前台被拒时，"被谁挡住"是唯一能立刻处置的线索：防火墙授权弹窗等人点一下，
    # 用户自己的窗口要换采集方式。只报 no_front 等于让人去猜。
    blk = Counter(u.get("blocker") for u in book if u.get("blocker"))
    line = f"PAGES_UNOPENED n={len(book)} buckets={parts or '-'}"
    if blk:
        line += " blockers=" + " ".join(
            f"{k}:{v}" for k, v in sorted(blk.items(), key=lambda kv: (-kv[1], kv[0])))
    return line


def _recur_md(rec: dict) -> str:
    """把复发判决写成给人看的一行，并把"该怎么办"直接写上。

    pages.md 是交付物，读它的人（包括几个月后的自己）要的是处置，不是数据。
    同一个原因连着两轮还去重采，是这个栈最容易浪费 20 分钟的一种动作。
    """
    if not (rec or {}).get("judged"):
        return "- **复发**：无上一轮账本，未判（不等于没复发）"
    st, fk, gon = rec.get("structural") or [], rec.get("flaky") or [], rec.get("gone") or []
    lg = rec.get("legacy") or []
    ch = rec.get("chronic") or []
    if not (st or fk or gon or lg or ch):
        tail = "" if rec.get("hist_judged") else "；隔轮复发未判（只拿到上一轮账本）"
        return "- 复发：无（本轮未丢入口，上轮也没有）" + tail
    out = []
    if st:
        out.append("**同一原因复发**：" + "、".join(f"`{x['label']}`（{x['bucket']}）" for x in st)
                   + "——重采不会有第二种结果，去改 `targets/` 或判据")
    if fk:
        out.append("**偶发**（同入口不同原因）：" + "、".join(
            f"`{x['label']}`（上轮 {x['prev_bucket']} → 这轮 {x['bucket']}）" for x in fk)
                   + "——重采一次有意义")
    if ch:
        out.append("**隔轮复发**：" + "、".join(
            f"`{x['label']}`（{x['bucket']}，更早 {rec.get('hist_rounds')} 轮里还犯过 {x['hits']} 次）" for x in ch)
                   + "——不是新问题，入口或判据本身不稳，改档案比再跑一次有用")
    if gon:
        out.append("本轮好了：" + "、".join(f"`{x['label']}`" for x in gon)
                   + "（上轮有问题，这轮正常，可当偶发证据）")
    lg = rec.get("legacy") or []
    if lg:
        out.append("同因未判：" + "、".join(f"`{x['label']}`" for x in lg)
                   + "（两轮都丢了这个入口，但有一轮没有 bucket——不许当成\"结构性\"）")
    return "- " + "；".join(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", default="", help="目标档案名（targets/<name>.json），如 cad")
    ap.add_argument("--app", default="", help="覆盖档案里的启动目标：notepad / paint / path:<绝对路径>.exe")
    ap.add_argument("--depth", type=int, default=0, help="覆盖档案里的控件树深度")
    ap.add_argument("--out", required=True, help="资产输出目录")
    ap.add_argument("--max-sub", type=int, default=2, help="每个标签页最多采几个功能区下拉；0=全部")
    ap.add_argument("--prev", default="",
                    help="上一轮的 index.json；给了才能判哪些是复发（structural），哪些只是偶发")
    ap.add_argument("--hist", default="",
                    help="更早几轮 index.json 所在目录；给了才能判「隔一轮又犯」（chronic）")
    ap.add_argument("--window", type=int, default=4,
                    help="复发窗口：共看几轮（含本轮）。默认 4")
    ap.add_argument("--max-tips", type=int, default=0,
                    help="每页最多悬停几个图标按钮取提示文字；0=全部（默认），负数=不取")
    ap.add_argument("--precheck", default="",
                    help="采集前先拿已有账本判「这次再采值不值」；给最近一轮的 index.json")
    ap.add_argument("--force", action="store_true",
                    help="越过 precheck 的拒绝（同因复发时仍要重采）；越过会写进输出")
    a = ap.parse_args()

    if not a.target:
        raise SystemExit("必须给 --target（先写 targets/<name>.json，工具链不认识具体产品）")
    t = load_target(a.target)
    if a.app:
        t.app = a.app
        t.exe_name = Path(a.app.removeprefix("path:")).name if a.app.startswith("path:") else f"{a.app}.exe"
    if a.depth:
        t.depth = a.depth
    t.apply_env()
    t.env["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = t.env.get(
        "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", "--force-renderer-accessibility")
    # 签名口径从这里开始生效：之后每一次 S(...) 都滤掉档案声明的状态文字。
    global _VOLATILE
    _VOLATILE = list(t.volatile)

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    # 采集前的前馈闸：拿**已有**账本先判这次值不值。放在启动被测程序之前——原来的
    # recur 判决要等 25 分钟采完才出，那时"重采"这个错误动作已经发生过了。
    if a.precheck:
        pc_path = Path(a.precheck)
        pcl: list[list] = []
        try:
            pcl.append(ledger_rows(json.loads(pc_path.read_text(encoding="utf-8"))))
        except (OSError, ValueError):
            print(f"  precheck 账本读不出来，跳过：{pc_path}")
        if a.hist and Path(a.hist).is_dir():
            for f in sorted(Path(a.hist).glob("*.json"),
                            key=lambda q: q.stat().st_mtime, reverse=True)[:max(0, a.window - 1)]:
                try:
                    pcl.append(ledger_rows(json.loads(f.read_text(encoding="utf-8"))))
                except (OSError, ValueError):
                    print(f"  precheck 历史账本读不出来，跳过：{f}")
        pre = precheck_of(pcl, a.window)
        print(precheck_summary(pre))
        if pre["verdict"] == "refuse":
            for x in (pre["structural"] or []) + (pre["chronic"] or []):
                print(f"  PRE_STRUCTURAL {x['label']} bucket={x['bucket']}")
            if not a.force:
                print("PAGES_PRECHECK_STOP " + pre["why"] + "；先改 targets/ 或判据，"
                      "确要重采加 --force（重采同一个原因只会再花一次时间）")
                return 6
            print("PAGES_PRECHECK_FORCED 已越过同因复发的拒绝，照样采——这次采完照样是同一个结论")
    # 上一轮账本：只读它一个字段（unopened_detail），用来回答"这次是不是又犯了同一个错"。
    # 读不到不算失败——但必须在输出里写 judged=false，不许把"不知道"印成 0。
    prev_detail, prev_src = None, ""
    if a.prev:
        pp = Path(a.prev)
        try:
            pj = json.loads(pp.read_text(encoding="utf-8"))
            prev_detail = ledger_rows(pj)
            prev_src = str(pp)
        except (OSError, ValueError):
            print(f"  prev 读不出来，复发判定跳过：{pp}")
    # 更早的账本（--hist 目录）：相邻两轮判不出"隔一轮又犯"。目录里按修改时间取最近的
    # window-1 份，坏文件跳过并说一声——历史账本读不了只是少一个证据，不该拦住采集。
    prev_ledgers: list[list] = []
    hist_src: list[str] = []
    if prev_detail is not None:
        prev_ledgers.append(prev_detail)
    if a.hist:
        hd = Path(a.hist)
        cand = sorted(hd.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True) if hd.is_dir() else []
        for f in cand[:max(0, a.window - 1)]:
            try:
                prev_ledgers.append(ledger_rows(json.loads(f.read_text(encoding="utf-8"))))
                hist_src.append(str(f))
            except (OSError, ValueError):
                print(f"  hist 账本读不出来，跳过：{f}")
    rows: list[dict] = []
    sigs: dict[str, str] = {}
    # 覆盖度账本：发现多少 ≠ 查了多少 ≠ 存下多少。只报最后一个数，就会把
    # "-MaxSub 2 只采了两个下拉"读成"这页只有两个下拉"。
    cover = {"tabs": [0, 0], "ribbon_subs": [0, 0], "status_subs": [0, 0], "panels": [0, 0]}
    # 点了没反应的入口：是事实，不是页面。和"没采到"必须分开记——
    # 前者说明控件本身不弹层，后者说明我们没去看。混成一个数就会互相掩盖。
    unopened: list[dict] = []
    # 浮层关不干净：这不是"没采到"，是"采完之后环境没恢复"。单列，因为处置不同——
    # 前者要再看那个控件，后者要修点击/收尾流程。
    not_closed: list[str] = []
    # 回不到首页：状态栏/顶栏面板是全局的，必须在首页采。回不去就等于这几页
    # 采在了错误的上下文里——页数照样齐，但内容不是那页的。单独记账，计入 partial。
    home_lost: list[str] = []
    # 上下文不对：页采到了，但它的功能区身份不是首页——说明点击时界面根本不在
    # 它该在的地方。这比"没采到"更危险：页数齐、签名齐，看着像全采通了。
    wrong_ctx: list[str] = []
    p = Probe(t.app, workdir=out, depth=t.depth)
    try:
        p.launch()
        print(f"launch pid={p.pid} target={t.name} depth={t.depth}")
        # 先等窗口形状稳定，再拍第一张用来算坐标的快照
        rect = wait_window_stable(p)
        if rect:
            print(f"  window rect={rect}")

        base = p.wait_nodes(t.min_nodes, timeout=24.0, tag="00_root")
        if base.nodes < t.min_nodes:
            # 树没长起来 ≠ 产品没有导航。这两种情况的处置完全不同：
            # 前者要等更久 / 查 WebView2 无障碍开关 / 把窗口抬到前台；
            # 后者才要去改档案里的 nav 规则。报告必须能分开，人去修的东西才不一样。
            print(f"PAGES_REFUSED reason=tree-too-small nodes={base.nodes} "
                  f"need={t.min_nodes} depth={t.depth} target={t.name}")
            return 2
        # 起点的状态也是观测的一部分：文档被改过时树里会多出 `已修改`，签名已经把它滤掉，
        # 但账本要如实记下"这一轮从脏文档出发"——否则同一条证据换个起点重跑就对不上。
        dirty = sorted({(n.get("name") or "").strip() for n in model_nodes(base.text)}
                       & {s.strip() for s in _VOLATILE if s and s.strip()})
        print(f"PAGES_BASELINE nodes={base.nodes} volatile={','.join(dirty) or '-'} "
              f"ignore={len(_VOLATILE)}")
        record(p, t, "00_root", 0, "根页面", "", "", sigs, rows, base)
        # 图标按钮补名：只在"这一页刚记完"时做，做完鼠标已回画布，不影响后面的点击。
        tips_of = {"00_root": collect_tips(p, t, base, model_nodes(base.text), a.max_tips)}
        if tips_of["00_root"]["got"] or tips_of["00_root"]["none"]:
            print(f"  tips 00_root got={len(tips_of['00_root']['got'])} "
                  f"none={len(tips_of['00_root']['none'])} "
                  f"cands={tips_of['00_root']['candidates']}")
        tabs, ribbon_subs, status_subs, panels = nav_candidates(model_nodes(base.text), t)
        if not (tabs or ribbon_subs or status_subs or panels):
            # 树是完整的，但导航规则一条都没命中：不落一张"只有根页"的假完整资产，直接拒绝。
            print(f"PAGES_REFUSED reason=no-nav-candidates nodes={base.nodes} "
                  f"depth={t.depth} target={t.name}")
            return 2
        cover["tabs"][0] = len(tabs)
        cover["status_subs"][0] = len(status_subs)
        cover["panels"][0] = len(panels)

        first_tab = ""
        home_body = rows[0]["body"]
        floor = t.min_nodes
        # 前台被拒的连击计数：连续 3 个入口都是"抬不起来前台"，就不是偶发，
        # 而是有东西压在 SUT 上面（防火墙授权弹窗 / 用户窗口）。这时候继续点
        # 剩下的十几个下拉纯属空转——20 分钟的采集换一份全 same_sig 的资产。
        blocked = {"n": 0, "title": ""}
        for i, tab in enumerate(tabs, 1):
            if blocked["n"] >= 3:
                break
            tag = f"{i:02d}_{slugify(tab['auto'] or tab['name'], 'tab' + str(i))}"
            first_tab = first_tab or tab["auto"]
            ok_tab, why_tab, diag_tab = try_click(p, t, base, tab, expect_body=tab["name"], tag=tag + "_nav")
            if not ok_tab:
                # 切不过去就记一笔走下一个：卡在这一页会把后面所有页都记成同一份树
                note_unopened(unopened, "tabs", f"{tab['name']}", why_tab, diag_tab)
                p.press_escape(1)
                continue
            page_snap = wait_until(
                p, tag,
                lambda s, want=tab["name"]: s.nodes >= floor
                and identity_of(model_nodes(s.text), t) in ("", want),
                timeout=3.0)
            page = record(p, t, tag, i, tab["name"], tab["auto"] or tab["class"], "", sigs, rows,
                          snap=page_snap, entry_cls=tab["class"], parent_text=base.text)
            cover["tabs"][1] += 1
            # 该标签页自己的功能区下拉：点开 → 采 → 再点一次收回
            page_nodes = model_nodes(Path(page["model"]).read_text(encoding="utf-8"))
            tips_of[tag] = collect_tips(p, t, page["_snap"], page_nodes, a.max_tips)
            if tips_of[tag]["candidates"]:
                print(f"  tips {tag} got={len(tips_of[tag]['got'])} "
                      f"none={len(tips_of[tag]['none'])} cands={tips_of[tag]['candidates']}")
            _, subs_here, _, _ = nav_candidates(page_nodes, t)
            limit = len(subs_here) if a.max_sub == 0 else a.max_sub
            cover["ribbon_subs"][0] += len(subs_here)
            # 采子页之前重新取一次基线。tip 文本悬停会把 tooltip 节点留在树里，
            # 拿当初 record 的快照当"打开前"的基准，就会把"tooltip 消失"当成"下拉打开了"，
            # 于是 click_node 说成功、外面比较父页签名又说不成功——两边判据不一致，
            # 同一批里最先采的几个入口就会莫名进 unopened（本轮实测 2/12 这样丢的）。
            p.press_escape(1)
            clean = p.snap(tag + "_clean")
            if clean.nodes >= 20:
                page["_snap"] = clean
                page_sig = S(clean.text)
            else:
                page_sig = page["signature"]
            for j, sub in enumerate(subs_here[:limit], 1):
                sub_tag = f"{tag}_s{j}"
                opened, why, diag = try_click(p, t, page["_snap"], sub, tag=sub_tag)
                if not opened:
                    # 点了没反应：记下来（这是事实），但不当作一页存，也不再去点它收弹层
                    note_unopened(unopened, "ribbon_subs", f"{tab['name']} / {sub['name']}",
                                  why, diag)
                    if (diag.get("bucket") == "no_front"):
                        blocked["n"] += 1
                        blocked["title"] = diag.get("blocked_by") or blocked["title"]
                    p.press_escape(1)
                    if blocked["n"] >= 3:
                        break
                    continue
                sub_snap = wait_until(
                    p, sub_tag,
                    lambda s: s.nodes >= 40 and S(s.text) != page_sig)
                if S(sub_snap.text) == page_sig:
                    # 等到超时结构也没变：这是"没打开"，不是"和父页一样"。
                    # 记进未采清单——存成一张同签名的页，等于把漏采抹平成"重复页"。
                    note_unopened(unopened, "ribbon_subs", f"{tab['name']} / {sub['name']}",
                                  f"点了没变化，签名仍等于父页 {page_sig[:12]}，{sub_snap.nodes} 节点",
                                  {"bucket": "click_no_layer", "nodes_before": page["_snap"].nodes,
                                   "nodes_after": sub_snap.nodes})
                    p.press_escape(1)
                    continue
                record(p, t, sub_tag, i, f"{tab['name']} / {sub['name']}",
                       sub["auto"] or sub["class"], tag, sigs, rows, snap=sub_snap,
                       entry_cls=sub["class"], parent_text=page["_snap"].text)
                cover["ribbon_subs"][1] += 1
                # 收弹层用 ESC：浮层会把箭头节点替换掉，再点同一个控件不一定收得回（点它反而又开一次）
                p.press_escape(1)
                back = wait_until(p, tag + "_close",
                                  lambda s: S(s.text) == page_sig, timeout=2.0)
                if S(back.text) != page_sig:
                    # ESC 没把浮层关干净。以前这里的结果直接被丢掉，接下来的点击就都在跟一个
                    # "已经不存在的父页"比签名，判据整体漂移——采集看着还在跑，基线已经脏了。
                    not_closed.append(f"{tab['name']} / {sub['name']}")
                    print(f"  PAGES_NOT_CLOSED after {sub_tag} nodes={back.nodes} "
                          f"sig={S(back.text)[:12]} want={page_sig[:12]}")
                    p.press_escape(2)
                    time.sleep(0.4)
                    again = p.snap(tag + "_close2")
                    if S(again.text) == page_sig:
                        print("    +2 ESC 后回到父页")
                    else:
                        # 回不去了就承认新基线：继续拿旧 page_sig 比，后面每个入口都会被误判
                        page_sig = S(again.text)
                        page["_snap"] = again
                        print(f"    没恢复，基线改为当前状态 sig={page_sig[:12]} nodes={again.nodes}")

        # 状态栏/顶栏面板是全局的（每页都在），所以先回到首页再采，
        # 否则这些页的 body 会被最后一个标签页（输出）的身份占住。
        #
        # 这一段原来只"点一下、等一会儿"，等的结果没人看。实测就这样漏过一次：
        # 点回首页没生效，`wait_until` 超时返回的仍是"输出"页，后面 3 个状态栏页和
        # 2 个顶栏页全采在输出页的上下文里（节点 93/94/98 而不是 165/166/170），
        # 而 `partial` 还是 false——页数齐、签名齐，只有截图校验报了个 SUSPECT，
        # 没人会因此停下来。所以这里改成：点一次、验一次，最多三次，仍不行就记账。
        if first_tab:
            for attempt in range(3):
                try:
                    p.click_at(base, auto=first_tab)
                except ProbeError as e:
                    print(f"  WARN 回首页点击失败（第{attempt + 1}次）：{str(e)[:100]}")
                base = wait_until(p, "back_home",
                                  lambda s: identity_of(model_nodes(s.text), t) in ("", home_body),
                                  timeout=2.0)
                here = identity_of(model_nodes(base.text), t)
                if here in ("", home_body):
                    break
                print(f"  WARN 回首页未生效（第{attempt + 1}次）当前 body={here or '-'} nodes={base.nodes}")
                p.press_escape(1)
            else:
                home_lost.append(f"回首页失败，仍停在 body={identity_of(model_nodes(base.text), t) or '-'}")

        # 状态栏下拉每页都有：只在根页收一次，避免同一批菜单反复占位
        # 同上：先清掉可能残留的 tooltip，再取基线
        p.press_escape(1)
        clean_base = p.snap("back_home_clean")
        if clean_base.nodes >= 20:
            base = clean_base
        base_sig = S(base.text)
        # 基线本身不在首页时不采：宁可报"未采"，也不要把输出页的下拉写成首页的下拉
        at_home = identity_of(model_nodes(base.text), t) in ("", home_body)
        if not at_home:
            for label, kind in ((s["name"], "status_subs") for s in status_subs):
                note_unopened(unopened, kind, f"状态栏 / {label}", "基线不在首页，未采",
                              {"bucket": "wrong_context"})
            for panel in panels:
                note_unopened(unopened, "panels", f"{panel['name']}", "基线不在首页，未采",
                              {"bucket": "wrong_context"})
            status_subs, panels = [], []
        limit = len(status_subs) if a.max_sub == 0 else a.max_sub
        if blocked["n"] >= 3:
            # 已经被前台问题拦住：状态栏下拉同样依赖抬起前台，不再试。
            for label in [s["name"] for s in status_subs]:
                note_unopened(unopened, "status_subs", f"状态栏 / {label}",
                              f"前台被「{blocked['title'] or '未知窗口'}」占住，未试",
                              {"bucket": "no_front"})
            status_subs = []
        for j, sub in enumerate(status_subs[:limit], 1):
            tag = f"s{j:02d}_{slugify(sub['name'], 'status' + str(j))}"
            ok_s, why_s, diag_s = try_click(p, t, base, sub, tag=tag)
            if not ok_s:
                note_unopened(unopened, "status_subs", f"状态栏 / {sub['name']}", why_s, diag_s)
                p.press_escape(1)
                continue
            sub_snap = wait_until(p, tag,
                                  lambda s: s.nodes >= 40 and S(s.text) != base_sig)
            if S(sub_snap.text) == base_sig:
                note_unopened(unopened, "status_subs", f"状态栏 / {sub['name']}",
                              f"点了没变化，签名仍等于根页 {base_sig[:12]}，{sub_snap.nodes} 节点",
                              {"bucket": "click_no_layer", "nodes_before": base.nodes,
                               "nodes_after": sub_snap.nodes})
                p.press_escape(1)
                continue
            row = record(p, t, tag, 0, f"状态栏 / {sub['name']}", sub["auto"] or sub["class"], "00_root",
                   sigs, rows, snap=sub_snap, entry_cls=sub["class"], parent_text=base.text)
            if home_body and row["body"] and row["body"] != home_body:
                wrong_ctx.append(f"状态栏 / {sub['name']}（body={row['body']}）")
            cover["status_subs"][1] += 1
            tips_of[tag] = collect_tips(p, t, sub_snap, model_nodes(sub_snap.text), a.max_tips)
            p.press_escape(1)
            wait_until(p, tag + "_close", lambda s: S(s.text) == base_sig, timeout=2.0)

        # 顶栏面板（应用菜单 / 搜索命令）
        base_idx = len(tabs) + 1
        for j, panel in enumerate(panels, 1):
            tag = f"{base_idx + j:02d}_{slugify(panel['class'] or panel['name'], 'panel' + str(j))}"
            ok, why, diag = try_click(p, t, base, panel, tag=tag)
            if not ok:
                note_unopened(unopened, "panels", f"顶栏 / {panel['name']}", why, diag)
                p.press_escape(1)
                continue
            panel_snap = wait_until(p, tag,
                                    lambda s: s.nodes >= 40 and S(s.text) != base_sig)
            if S(panel_snap.text) == base_sig:
                # 和功能区下拉同一口径：没打开的弹层不能记成一页。
                # 记了就会变成"与根页同签名的一页"，页数看着齐、实际少一页。
                note_unopened(unopened, "panels", f"顶栏 / {panel['name']}",
                              f"点了没变化，签名仍等于根页 {base_sig[:12]}，{panel_snap.nodes} 节点",
                              {"bucket": "click_no_layer", "nodes_before": base.nodes,
                               "nodes_after": panel_snap.nodes})
                p.press_escape(2)
                continue
            row = record(p, t, tag, base_idx + j, panel["name"], panel["auto"] or panel["class"], "",
                   sigs, rows, snap=panel_snap, entry_cls=panel["class"],
                   parent_text=base.text)
            if home_body and row["body"] and row["body"] != home_body:
                wrong_ctx.append(f"顶栏 / {panel['name']}（body={row['body']}）")
            cover["panels"][1] += 1
            tips_of[tag] = collect_tips(p, t, panel_snap, model_nodes(panel_snap.text), a.max_tips)
            p.press_escape(2)  # 弹层用 ESC 收：打开时那个按钮的节点可能被菜单内容替换
            wait_until(p, tag + "_close", lambda s: S(s.text) == base_sig, timeout=2.0)

        if first_tab:
            p.click_at(base, auto=first_tab)  # 回首页留给人工核对（已是首页时不会二次切换）
            wait_until(p, "final_home", lambda s: identity_of(model_nodes(s.text), t) in ("", home_body))

        # 账要平：found = captured + unopened + skipped。
        # unopened 是控件本身不弹层（事实），skipped 是我们没去看（预算），两者不能混。
        shut: dict[str, int] = {}
        for u in unopened:
            shut[u["kind"]] = shut.get(u["kind"], 0) + 1
        skipped = {}
        for k, (found, got) in cover.items():
            rest = found - got - shut.get(k, 0)
            if rest > 0:
                skipped[k] = rest
        # 同一父页下多个子入口"打开后完全一样"，最可能是它们全都没打开。
        # 不同下拉对应不同菜单，结构不可能整整齐齐一致——这是共因信号，不是"重复页"。
        # 用 60% 做门槛：真有一两个入口碰巧同构是正常的，一片全同不是。
        suspect: list[tuple[str, int, int]] = []
        by_parent: dict[str, list] = {}
        for r in rows:
            if r.get("parent"):
                by_parent.setdefault(r["parent"], []).append(r)
        for par, kids in by_parent.items():
            if len(kids) < 3:
                continue
            # 认页用"增量签名"优先：结构相同的下拉（CAD 的 5 个 rb-sm-arrow）
            # 只有靠"新增了什么"才分得开；整树签名留着作为无增量时的退路。
            _sig_of = lambda k: k.get("delta_signature") or k["signature"]  # noqa: E731
            _top_sig, top_n = Counter(_sig_of(k) for k in kids).most_common(1)[0]
            if top_n >= 3 and top_n / len(kids) >= 0.6:
                suspect.append((par, top_n, len(kids)))
        # 页面种数：整树签名既会把同一页数成两页（根页与"开始"标签页），也会把不同页
        # 并成一页（结构相同的下拉）。所以另算一次二级键，并把"真分不开的组"当成缺口
        # ——它会让覆盖率看起来比实际更全，这比少报一页更危险。
        uniq_rep = collision_report(rows)
        partial = (bool(skipped) or bool(unopened) or bool(suspect) or bool(not_closed)
                   or bool(home_lost) or bool(wrong_ctx) or bool(uniq_rep["collide"]))
        rec = recur_window_of(unopened, prev_ledgers, a.window)
        index = {
            "target": t.name, "app": t.app, "depth": t.depth, "env": t.env, "pid": p.pid,
            "identity": t.identity, "deny": t.nav.deny,
            "nav": {"panels": t.nav.panels, "sub_suffix": t.nav.sub_suffix,
                                            "ribbon_prefix": t.nav.ribbon_prefix,
                                            "status_prefix": t.nav.status_prefix,
                                            "panel_title": t.nav.panel_title},
            # 三个数分开记：发现的、查过的、没查的。partial=true 时下游必须说"没覆盖"，
            # 不许把"没查"说成"没有"。
            "coverage": {k: {"found": v[0], "captured": v[1], "unopened": shut.get(k, 0)}
                         for k, v in cover.items()},
            "partial": partial, "skipped": skipped,
            # 人话给页面/文档看；字段给下一轮工具看。只存人话就没法跨轮比对
            # "同一个入口是不是同一个原因"——那正是判断"偶发还是结构性"的唯一依据。
            "unopened": [f"{u['kind']}: {u['label']}" + (f"（{u['why']}）" if u.get("why") else "")
                         for u in unopened],
            "unopened_detail": unopened,
            # 复发判决：structural=同一个入口同一个原因连着两轮（重采无用），
            # flaky=同一个入口换了个原因（才是真偶发），gone=上轮有病这轮好了。
            # prev 记下来，否则过几轮没人知道这个判决是拿哪份账本比的。
            "unopened_recur": dict(rec, prev=prev_src, history=hist_src),
            # 浮层没关干净：采到了但环境没恢复，后续点击的基线可能已经漂移
            "not_closed": not_closed,
            # 没回到首页：状态栏/顶栏那几页因此没采（而不是采错了）
            "home_lost": home_lost,
            # 采到了但上下文不对：页面身份不是首页，内容不可当该页的证据
            "wrong_ctx": wrong_ctx,
            # 可疑：这些页记下来了，但同一父页下大多长得一模一样，先别当"已覆盖"
            "suspect": [{"parent": par, "same_sig": n, "of": total} for par, n, total in suspect],
            # 页面种数的三种口径：采了几个入口 / 二级键能分开几页 / 整树签名能分开几页。
            "unique": uniq_rep,
            # 签名口径本身也要进账本：下游（testpoints / 生成的页用例）必须用同一份过滤集，
            # 否则同一个页面在不同进程里会算出两个签名，断言就地对不上。
            "volatile": list(_VOLATILE),
            # 起点窗口的屏幕矩形。实测尺寸不进签名（900×620 到 1688×989 根页都是 155 节点
            # 同一签名），记下来只是为了证据能说清"当时窗口多大"。
            "rect": list(rect) if rect else [],
            # 图标按钮的提示文字按页存：页面资产里"这个按钮是什么"从此有出处，
            # 不是靠人猜图标形状。none 表示悬停了但确实不弹气泡（事实，不是漏采）。
            "tips": tips_of,
            "pages": [{k: v for k, v in r.items() if not k.startswith("_")} for r in rows],
        }
        (out / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
        # 一行汇总，给人扫日志用：n 说明这轮丢了多少，buckets 说明是不是同一个原因。
        # 没有这行时，判断"要不要重采"只能去翻 24 页的 md。
        print(collision_summary(uniq_rep))
        print(unopened_summary(unopened))
        print(recur_summary(rec))

        def cov(name: str) -> str:
            found, got = cover[name]
            return f"{got}/{found}"

        md = [f"# {t.name} 页面目录（自动采集）", "",
              f"- 启动目标：`{t.app}`", f"- 控件树深度：{t.depth}",
              f"- 采集页面：{len(rows)}（按二级键 {uniq_rep['keys']} 页；整树签名 {uniq_rep['sig_uniq']} 种，只作诊断）",
              f"- 覆盖：标签页 {cov('tabs')}、功能区下拉 {cov('ribbon_subs')}、"
              f"状态栏下拉 {cov('status_subs')}、顶栏面板 {cov('panels')}"
              + ("（**未采全**：" + "、".join(
                    [f"{k} 少 {v} 未采集" for k, v in skipped.items()]
                    + [f"`{u['label']}` 点击后无变化" for u in unopened])
                 + "——属未验证覆盖，不等于不存在）" if partial else "（已采全）"), "",
              ("- 点了没反应的入口：" + "、".join(f"`{u['label']}`" for u in unopened)
               + "（点击后结构无变化，未当作页面存储；仍计为未覆盖）") if unopened else "- 点了没反应的入口：无",
              ("- **浮层没关干净**：" + "、".join(f"`{x}`" for x in not_closed)
               + "（ESC 后没回到父页结构，后续入口的判据基线可能已漂移）")
              if not_closed else "- 浮层没关干净：无",
              ("- **可疑父页**：" + "、".join(
                  f"`{par}` 下 {n}/{total} 个子入口结构完全相同" for par, n, total in suspect)
               + "（不同下拉不可能同构，多半是全都没打开或坐标错位，先别当已覆盖）")
              if suspect else "- 可疑父页：无",
              ("- **没回到首页**：" + "、".join(f"`{x}`" for x in home_lost)
               + "（状态栏/顶栏那几页因此没采，不是采错）") if home_lost else "- 没回到首页：无",
              ("- **上下文不对**：" + "、".join(f"`{x}`" for x in wrong_ctx)
               + "（页采到了，但功能区身份不是首页——内容不可当该页的证据）")
              if wrong_ctx else "- 上下文不对：无",
              _recur_md(rec),
              "",
              "| # | 页面 | 入口控件 | 节点 | 功能区 | 截图校验 | 截图 | 结构签名 |",
              "|---|---|---|---|---|---|---|---|"]
        for r in rows:
            png = Path(r["png"]).name
            md.append(f"| {r['idx']} | {r['name']} | `{r['nav_auto'] or '-'}` | {r['nodes']} | "
                      f"{r['body'] or '-'} | {r['verdict']}"
                      f"{'(' + r['shot_reason'] + ')' if r.get('shot_reason') else ''} | ![{png}]({png}) | "
                      f"`{'Δ' + r['delta_signature'] if r['delta_signature'] else r['signature']}`"
                      f"{'' if not r['dedup'] else ' (同 ' + r['dedup'] + ')'} |")
        md += ["", "## 图标按钮的提示文字（悬停取得）", ""]
        got_all = [(slug, it) for slug, blk in tips_of.items() for it in blk.get("got", [])]
        none_all = [(slug, it) for slug, blk in tips_of.items() for it in blk.get("none", [])]
        if not got_all and not none_all:
            md.append("- 本产品没有\"只画图标\"的按钮候选（或本次 `--max-tips 0`）。")
        else:
            md.append(f"- 取到提示 {len(got_all)} 个，悬停后无气泡 {len(none_all)} 个。"
                      "提示文字是按钮的真实内容（命令名 + 快捷键），不是从图标猜的。")
            md.append("")
            md.append("| 页面 | 按钮 | 类名 | 提示 | 命令 |")
            md.append("|---|---|---|---|---|")
            for slug, it in got_all:
                md.append(f"| {slug} | {it['name'] or '(无名字)'} | `{it['cls']}` | {it['tip']} | `{it['cmd'] or '-'}` |")
            for slug, it in none_all:
                md.append(f"| {slug} | {it['name'] or '(无名字)'} | `{it['cls']}` | — 悬停无气泡 | - |")

        md += ["", "## 说明", "",
               "- 页面来源是导航控件（TabItem / 功能区 `*-arrow` 与面板标题 / 状态栏 `sb-arrow` / 顶栏面板），不是人工列举。",
               "- 产品差异（exe、深度、环境变量、导航类名、页面身份列）都在 `targets/<name>.json`，本工具不认识具体产品。",
               "- 结构签名相同即视为同一页面；签名里不看坐标。",
               "- 截图校验三档：`OK`（节点都在窗口内、可点节点不纯色）、`SCROLLED`（有节点滚出视口，"
               "如模态里的长命令列表；可见的可点节点都真的画出来了）、`SUSPECT`（可点节点大片纯色，"
               "说明树里有屏幕没有的伪节点，或这一帧截到了别的窗口）。",
               "- 危险入口（档案 deny + 关闭/保存/打开/新建/打印/导出/登录）不参与采集。", ""]
        (out / "pages.md").write_text("\n".join(md), encoding="utf-8")
        for par, n, total in suspect:
            # 单个父页一行，别塞进 PAGES_OK：这一行是"这次采集可能整体不可信"的告警，
            # 下游只解析 PAGES_OK 的话会把它当普通的 partial 一带而过。
            print(f"PAGES_SUSPECT parent={par} same_sig={n}/{total} "
                  f"（不同下拉同构 → 多半没打开，别当已覆盖）")
        for msg in home_lost:
            print(f"PAGES_HOME_LOST {msg}")
        for msg in wrong_ctx:
            print(f"PAGES_WRONG_CTX {msg}")
        # 页数只认二级键（与 PAGES_UNIQUE key= 同源）；sig= 是整树签名种数，只作诊断。
        # 曾经这里打 uniq=<整树签名数>，于是同一次采集有两个"页数"，读的人必然选错。
        tail = (
            f"subs={cover['ribbon_subs'][1]}/{cover['ribbon_subs'][0]} "
            f"tips={sum(len(b.get('got', [])) for b in tips_of.values())} "
            # 重试次数是悬停传感的健康度：这个数大了说明第一遍悬停不可靠，
            # 而不是"产品没有提示"。单列出来，别混进 tips 总数。
            f"retry={sum(len(b.get('retried', [])) for b in tips_of.values())} "
            # 截图校验的"有解释的黄灯"单独计数：它不该和"真的可疑"混在一起
            f"scrolled={sum(1 for r in rows if r['verdict'] == 'SCROLLED')} out={out}")
        print(pages_ok_line(uniq_rep, partial, tail))
        if blocked["n"] >= 3:
            # 前台被占：这次资产缺页不是产品的问题，也不是"偶发抖动"，是一个具体窗口
            # 挡在前面。单独一个结论 + 单独退出码，让上层别把它记成产品失败，也别
            # 让人再花 20 分钟重采同一个原因。
            print(f"PAGES_BLOCKED reason=front_refused times={blocked['n']} "
                  f"blocker=\"{blocked['title'] or '未知窗口'}\"")
            print("  处置：把挡住 SUT 的窗口关掉或答掉（系统授权弹窗点一次「允许」就永久生效），再重采。")
            return 7
        return 0
    finally:
        try:
            print(f"close killed={p.close()}")
        except Exception as e:  # noqa: BLE001
            print(f"WARN close: {e}", file=sys.stderr)


if __name__ == "__main__":
    sys.exit(main())



