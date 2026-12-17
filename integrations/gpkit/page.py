"""页面事实的唯一解析点：签名、页面身份、唯一可交互控件。

为什么要单独一个模块：同一件事（"这一页是谁"）原先在三个地方各写了一遍——
`tools/pages.py` 采集时判一次、`tools/testpoints.py` 生成时判一次、生成的套件里又判一次。
三份实现只要有一份改了口径，就会出现"采到的页是对的、套件却认不出来"这类追不动的偏差。
所以这里成为唯一 owner：采集、生成、断言都从这里取，判据参数（identity / deny）由调用方传。

约定：
- 只解析 `desk-snap` 的 model 文本，不碰 UIA、不碰产品名；
- 身份列（identity）由目标档案给：{"class": "rb-body"} 或 {"auto": "..."}；
- 危险名单按整名相等判断，不做子串（"设置"不该连坐"捕捉栅格设置"）。
- 图标按钮的"内容"只能靠悬停提示取得（`tip_candidates` / `tip_text` / `command_of`），
  这一层只做纯解析，真的把鼠标移过去的是 gp.Probe.hover_tip。
"""
from __future__ import annotations

import hashlib
import json
from collections import Counter

from gpkit.gp import model_nodes

# 只断言"在位"的控件类型：按钮/标签页/下拉/输入框这类有稳定名字的
NAMABLE_TYPES = {
    "Button", "TabItem", "SplitButton", "CheckBox", "RadioButton", "ComboBox",
    "Edit", "MenuItem", "Hyperlink", "Tab", "Slider",
}

FIELDS = 7  # id|role|type|name|class|auto|bounds


def slugify(text: str, fallback: str) -> str:
    """把中文页面名压成能当文件名的 ASCII 片段。"""
    ascii_part = "".join(c if (c.isascii() and (c.isalnum() or c in "-_")) else "-" for c in text)
    ascii_part = "-".join(filter(None, ascii_part.split("-")))[:36]
    return ascii_part or fallback


_STATE_TRIM = " \t，,、;；:：-—"


def _strip_state(name: str, skip) -> str:
    """把"运行时状态文字"从名字里剥掉，顺带清掉它留下的分隔符（`图形 1 ，未保存` → `图形 1`）。"""
    out = name or ""
    for s in skip:
        out = out.replace(s, "")
    return out.strip().rstrip(_STATE_TRIM).strip() if skip else out


def signature(text: str, ignore=()) -> str:
    """结构签名：只看 (类型, 稳定标识) 序列，不看坐标，避免窗口尺寸抖动误判成新页面。

    `ignore` 是"运行时状态文字"（档案里的 `volatile`）：同一个页面在文档被改过之后会多出一个
    `已修改` 文字节点，标题也跟着左移 27px。那是**同一页的另一个状态**，不是另一个页面。
    实测证据：根页 155 节点（签名 `c51e0b235145`）与 156 节点（`f30fcbc33f77`）的全部签名差异
    只有那个 `Text 已修改`，于是 `capture pages=24 uniq=24` 与 `uniq=23` 交替出现，
    `docs/plans/*.md` 里"结构签名 N 种"跟着跳——一个脏字，改掉了整页的身份。

    匹配用**包含**而不是整串相等：同一个脏状态在两处露面，一处是独立的 `已修改` 节点，
    另一处是标签页名字被改写成 `图形 1 ，未保存`。但两处的处置不一样——

    - 名字**整个**是状态文字 → 这个节点只是"状态"，整节点丢掉（它只在脏的时候存在）；
    - 状态文字**嵌在**一个本来就在的名字里 → 把状态剥掉，节点保留（丢掉它就等于改了结构）。

    实测咬过一次：一律丢整节点，`图形 1 ，未保存` 那个 TabItem 在干净树里是有对应节点的，
    丢完两边对不上（`542ec0dfd87e` vs `c51e0b235145`）。

    不过滤 `bounds`：坐标本来就不进签名，靠的是这里只取三元组。
    """
    skip = [s.strip() for s in (ignore or ()) if s and s.strip()]
    keys = []
    for n in model_nodes(text):
        name = n.get("name") or ""
        cleaned = _strip_state(name, skip) if skip else name
        if skip and name and not cleaned:
            continue                      # 纯状态标记：不是结构
        keys.append((n["type"], n["auto"] or n["class"] or cleaned))
    keys.sort()
    return hashlib.sha1(json.dumps(keys, ensure_ascii=False).encode("utf-8")).hexdigest()[:12]


def tries_bucket(tries) -> str:
    """把一次"点击重试记录"归成一个形态名，名字与 tools/quality.py 的 BUCKET_* 一致。

    格式：`(i, added, removed, changed, nodes, same_sig[, front[, blind]])`。

    为什么要在这里算、而不是事后从 junit 的失败消息里再解析一遍：**pytest 会把过长的
    断言消息用 `...` 截断**。0.1.40 实测，一条 8 位元组的失败被截成
    `[(0, 0, 0, 1, 155, True, ...), (1, 0, 0, 0, 155, True, ...)]`，正则一个都匹配不上，
    于是明明知道"点到了、树动了、弹层没开"，却只能记成 `assert_other`（=产品的锅）。

    让断言自己说出形态，截断就截不到它。真相只有一份：这里算，那边读。
    """
    rows = [t for t in (tries or []) if t]
    if not rows:
        return "unknown"
    if any(len(t) > 6 and t[6] is False for t in rows):
        return "no_front"
    moved = [t for t in rows if (t[1] or 0) + (t[2] or 0) + (t[3] or 0) >= 1]
    if not moved:
        return "click_miss"
    if all(t[5] for t in moved):
        return "click_no_layer"
    return "unknown"


def unopened_bucket(why: str, diag: dict | None = None) -> str:
    """采集时"点了没开"的归因形态。词典与 `tries_bucket` / `quality.py` 的 BUCKET_* 同源。

    为什么采集端也要归因：账本里只写"点了没反应"，下一轮没人分得清这是没点到、
    层没开、还是树塌了。三种处置完全不同——没点到要改定位，层没开要改判据，
    树塌了要抬前台——而"要不要重采 20 分钟"全取决于这个区别。

    先看点击形态元组（有就是硬证据），没有再退回读人话消息。反过来不行：
    消息里的措辞会随文案改动，元组是结构化的。
    """
    d = diag or {}
    tries = d.get("tries") or []
    if tries:
        b = tries_bucket(tries)
        if b != "unknown":
            return b
    w = why or ""
    if "抬不起前台" in w:
        # 前台被别的窗口占住：这不是"没点到"，也不是产品没开。要人去把挡着的窗口处理掉。
        return "no_front"
    if "点完没到目标页" in w:
        return "wrong_page"
    if "定位不到" in w or "找不到" in w or "没有唯一" in w:
        return "locate_fail"
    if "树太薄" in w:
        return "tree_collapsed"
    if "签名变了但不足判据" in w:
        return "click_no_layer"
    if "节点数与签名都没变" in w:
        return "click_miss"
    if "超时" in w or "Timeout" in w or "timeout" in w:
        return "timeout"
    return "unknown"


def recur_of(cur, prev) -> dict:
    """把本轮与上一轮的 `unopened_detail` 对一遍：哪些是复发、哪些只是偶发。

    判据只有两条，且**只比同名的入口**（不同入口的 bucket 相同不说明任何事）：

    - 同名 + 同 bucket → `structural`：同一个原因连着两轮，重采不会有第二种结果；
    - 同名 + 不同 bucket → `flaky`：现象一样原因不同，这才是"偶发"，重采有意义；
    - 本轮有、上轮没有 → `new`；上轮有、本轮没有 → `gone`（自己好了，也是证据）。

    为什么这件事必须做：0.1.46 只是把原因记下来了，但"要不要再花 20 分钟重采"这个
    决定还悬着。同一原因复发时重采是最常见的错误动作——它不改变任何输入，只花时间。
    `gone` 也不能丢：连续两轮都有、这轮没有，等于证明了"偶发"而不是"判据错"。
    """
    # 有没有上一轮账本，必须在过滤之前定下来：过滤之后空表和"没给"长得一样，
    # 而这两件事的结论相反（"确实没复发" vs "根本没法判"）。
    judged = prev is not None
    cur = _norm_unopened(cur)
    prev = _norm_unopened(prev)
    byl = {}
    for u in prev:
        byl[u["label"]] = u
    structural, flaky, new, legacy = [], [], [], []
    seen = set()
    for u in cur:
        seen.add(u["label"])
        old = byl.get(u["label"])
        if not old:
            new.append({"label": u["label"], "bucket": u.get("bucket", "unknown")})
        elif old.get("legacy"):
            # 上轮账本是 0.1.46 之前的格式，只有人话、没有 bucket。拿 unknown 去和
            # 这轮比"是不是同一个原因"，比出来的结论是编的——所以只记"两轮都有"，
            # 不判同因。少判一次，也不能判错一次。
            legacy.append({"label": u["label"], "bucket": u.get("bucket", "unknown")})
        elif old.get("bucket") == u.get("bucket") and u.get("bucket") != "unknown":
            structural.append({"label": u["label"], "bucket": u.get("bucket", "unknown")})
        elif old.get("bucket") == u.get("bucket"):
            # 两边都是 unknown：名字一样、原因都不知道。说"同因复发"是编的。
            legacy.append({"label": u["label"], "bucket": "unknown"})
        else:
            flaky.append({"label": u["label"], "bucket": u.get("bucket", "unknown"),
                          "prev_bucket": old.get("bucket", "unknown")})
    gone = [{"label": u["label"], "bucket": u.get("bucket", "unknown")}
            for u in prev if u["label"] not in seen]
    return {"structural": structural, "flaky": flaky, "new": new, "gone": gone,
            "legacy": legacy, "judged": judged}


def page_key(row) -> tuple:
    """页面的二级身份：有增量签名就用（父页, 增量），否则退回整树签名。

    为什么不能只用整树签名：根页与"开始"标签页是同一页（`dedup` 已经指向对方），
    整树签名一模一样，于是"页面种数"在 24/23 之间跳；反过来，同一个父页下 5 个
    结构相同的下拉，整树签名也一模一样，可它们是 5 个不同的页。**同一个键既会
    多算又会少算**，那它就不是身份。
    """
    d = (row.get("delta_signature") or "").strip()
    if d:
        return ("d", row.get("parent") or "", d)
    return ("s", row.get("signature") or "")


def collision_report(rows) -> dict:
    """按 `page_key` 归类，把"重复"拆成两种：预期内的一页、以及真分不开的两页。

    - `expected`：同组里有 `dedup` 指回组内的页——它们本来就是同一页（标签页与根页），
      多算一个只会让种数抖动，不影响覆盖判断；
    - `collide`：组内没有任何 dedup 关系，键却完全相同——这是**判据分不开两个不同的页**，
      必须报出来，因为它会让"覆盖"看起来比实际更全（两页算一页，或反过来）。
    """
    groups: dict = {}
    for r in rows or []:
        groups.setdefault(page_key(r), []).append(r)
    expected, collide = [], []
    for k, g in groups.items():
        if len(g) < 2:
            continue
        slugs = [x.get("slug") for x in g]
        linked = any((x.get("dedup") in slugs) for x in g)
        (expected if linked else collide).append(slugs)
    sigs = {(r.get("signature") or "") for r in rows or []}
    return {"pages": len(rows or []), "keys": len(groups), "sig_uniq": len(sigs),
            "expected": expected, "collide": collide}


def collision_summary(rep: dict) -> str:
    """一行：`PAGES_UNIQUE pages=24 key=23 sig=17 collide=0 expected=1`。

    三个数放一起是因为它们回答不同的事：`pages` 是采了几个入口，`key` 是能分开几页，
    `sig` 是整树签名能分开几页。只报一个，读的人会以为它等于"产品有几页"。
    """
    rep = rep or {}
    return ("PAGES_UNIQUE pages={0} key={1} sig={2} collide={3} expected={4}"
            .format(rep.get("pages") or 0, rep.get("keys") or 0, rep.get("sig_uniq") or 0,
                    len(rep.get("collide") or []), len(rep.get("expected") or [])))


def pages_ok_line(rep: dict, partial: bool, tail: str = "") -> str:
    """`PAGES_OK` 那一行：**页数只认二级键**，`sig=` 只是诊断。

    0.1.55 收口的那笔债：这里原先打 `uniq=<整树签名种数>`，于是同一次采集会出现
    `PAGES_OK uniq=24` 与 `PAGES_UNIQUE key=23` 两个"页数"，读的人必然选错那个大的
    ——而那个数既把同构的不同下拉并成一页，又把根页/标签页数成两页（`uniq` 两头都错）。
    现在 `keys=` 与 `PAGES_UNIQUE key=` 同源（都来自 `collision_report`），
    `sig=` 保留整树签名种数，用来看"同构子页"这种诊断，不再冒充页数。
    """
    rep = rep or {}
    s = ("PAGES_OK pages={0} keys={1} sig={2} partial={3}"
         .format(rep.get("pages") or 0, rep.get("keys") or 0, rep.get("sig_uniq") or 0,
                 "true" if partial else "false"))
    return (s + " " + tail).strip()


def precheck_of(ledgers, window: int = 4) -> dict:
    """采集**开始之前**先算一遍：这次再采，值不值。

    `recur_of` / `recur_window_of` 都是事后判：等 25 分钟采完才说"重采不会有第二种
    结果"。可那 25 分钟已经花掉了，判据再准也没改变任何动作——按控制论的说法，
    反馈的延迟大于被控对象的动作周期，这个回路就是不稳定的。

    所以判决要挪到动作之前：拿**已有的**账本（最近一轮 + 更早几轮）先算一次。
    已有账本里已经是同因复发（`structural` 或 `chronic`），那么这次重采不改变任何
    输入，默认应当拒绝，并把动作改到"改档案/判据"。要越过必须显式说明（`force`），
    越过这件事本身也留记录。

    参数 `ledgers`：从新到旧的账本行列表，`ledgers[0]` 是最近一轮。
    """
    ls = [x for x in (ledgers or []) if x is not None]
    if not ls:
        # 一轮账本都没有：无从判断。返回 unknown，不许当"可以随便采"。
        return {"verdict": "unknown", "structural": [], "chronic": [], "judged": False,
                "ledgers": 0, "why": "没有账本，无法判上次是不是同因复发"}
    rec = recur_window_of(ls[0], ls[1:1 + max(0, window - 1)] if len(ls) > 1 else [], window)
    st, ch = rec.get("structural") or [], rec.get("chronic") or []
    verdict = "refuse" if (st or ch) else "ok"
    return {"verdict": verdict, "structural": st, "chronic": ch,
            "judged": bool(rec.get("judged")), "ledgers": len(ls),
            "why": "" if verdict == "ok" else "同一个入口同一个原因已经犯过，重采不改变输入"}


def precheck_summary(pre: dict) -> str:
    """一行：`PAGES_PRECHECK verdict=refuse structural=1 chronic=0 ledgers=3`。

    `ledgers` 必须打出来：只有 1 轮账本时 `verdict=ok` 是"没得比"，不是"查过没事"。
    """
    pre = pre or {}
    v = pre.get("verdict") or "unknown"
    s = ("PAGES_PRECHECK verdict={0} structural={1} chronic={2} ledgers={3}"
         .format(v, len(pre.get("structural") or []), len(pre.get("chronic") or []),
                 pre.get("ledgers") or 0))
    if v == "unknown":
        s += "（没有账本，这一条不构成结论）"
    elif (pre.get("ledgers") or 0) < 2:
        s += "（只有一轮账本，'没复发'是没得比，不是查过）"
    return s


def _norm_unopened(rows) -> list[dict]:
    """把两种账本格式统一成 dict 列表。

    0.1.45 及以前的 `unopened` 是字符串（`"kind: label（why）"`），0.1.46 起才是
    `unopened_detail` 的 dict。只吃 dict 的代价当场就看到了：拿 `pages.bad8` 当上一轮，
    里面有 1 条真丢了的人话记录，比对结果却是 `gone=0`——**看着像"上轮很干净"**，
    这正是要防的那种假绿。旧账本要能读，读不懂的部分标 `legacy`，不许当空。
    """
    out: list[dict] = []
    for u in rows or []:
        if isinstance(u, dict):
            if u.get("label"):
                out.append(u)
            continue
        if not isinstance(u, str) or not u.strip():
            continue
        head, _, why = u.partition("（")
        kind, _, label = head.partition(": ")
        out.append({"kind": kind or "?", "label": (label or head).strip(),
                    "why": why.rstrip("）").strip(), "bucket": "unknown", "legacy": True})
    return out


def ledger_rows(index_obj) -> list:
    """从一轮的 `index.json` 里取出"丢了哪些入口"。

    优先 `unopened_detail`（0.1.46 起的 dict，带 bucket），拿不到再退回 `unopened`
    （更早格式，只有人话）。**这个退回不是客套**：只读 detail 的话，0.1.46 之前的
    账本一律读成空，升级后第一轮会看到"上轮什么问题都没有"，`gone` 判不出来、
    `new` 判错，比不判还糟。旧格式读进来会标 `legacy`，同因交给 `_norm_unopened` 决定。
    """
    d = index_obj or {}
    return d.get("unopened_detail") or d.get("unopened") or []


def recur_window_of(cur, prevs, window: int = 4) -> dict:
    """在相邻两轮之外再看更早的几轮，补上"隔一轮又犯"。

    `recur_of` 只比相邻两轮。一个入口第 1 轮丢、第 2 轮好、第 3 轮又丢，在它的账上
    是 `new`——也就是"新问题"，处置就等于"再跑一遍看看"。可这三轮下来真正学到的
    是"它会反复丢"，那和"新问题"是两种完全不同的东西。

    - `prev_judged`：有没有上一轮（同 `recur_of` 的 `judged`，原样透传）；
    - `hist_judged`：有没有更早的账本轮。没有时 `chronic` 不可判，**不能报 0**；
    - `chronic`：本轮丢、且更早账本里也丢、**且两次 bucket 相同且已知**的入口。
      相邻两轮已判 `structural` 的不再重复计入（那条更硬，处置也一样）；
      任一轮缺 bucket（旧格式或 unknown）就不判——判同因是编的。
    """
    prevs = [p for p in (prevs or []) if p is not None]
    rec = recur_of(cur, prevs[0] if prevs else None)
    older = prevs[1:1 + max(0, window - 1)]
    rec["hist_rounds"] = len(older)
    rec["hist_judged"] = bool(older)
    st_labels = {x["label"] for x in rec.get("structural") or []}
    chronic = []
    if older:
        ancient = [_norm_unopened(p) for p in older]
        for u in _norm_unopened(cur):
            b = u.get("bucket") or "unknown"
            if b == "unknown" or u["label"] in st_labels:
                continue
            hits = [i + 1 for i, rows in enumerate(ancient)
                    if any(r["label"] == u["label"] and r.get("bucket") == b
                           and not r.get("legacy") for r in rows)]
            if hits:
                chronic.append({"label": u["label"], "bucket": b,
                                 "rounds_ago": hits, "hits": len(hits)})
    rec["chronic"] = chronic
    return rec


def recur_summary(rec: dict) -> str:
    """一行判决：`PAGES_RECUR structural=1 flaky=0 new=0 gone=0`。

    `judged=false` 单独写出来：没给上一轮账本时，"没有复发"和"没法判断"是两件事，
    混成一个 0 就是假绿。给了账本但里面一条 `unopened` 都没有，是既能判、也确实没有。
    """
    if not (rec or {}).get("judged"):
        return "PAGES_RECUR judged=false（没有上一轮账本，复发未知）"
    s = ("PAGES_RECUR structural={0} flaky={1} new={2} gone={3}"
         .format(len(rec.get("structural") or []), len(rec.get("flaky") or []),
                 len(rec.get("new") or []), len(rec.get("gone") or [])))
    if rec.get("hist_judged"):
        s += " chronic={0} hist={1}".format(len(rec.get("chronic") or []),
                                            rec.get("hist_rounds") or 0)
    else:
        # 只有上一轮账本时，"隔轮复发 0"是没查过，不是没有。写成 0 就是假绿。
        s += " chronic=? hist=0（没有更早账本，隔轮复发未判）"
    lg = len(rec.get("legacy") or [])
    if lg:
        # 上一轮账本没有 bucket（0.1.46 之前）。同因无法判，必须写在同一条判决里，
        # 否则读的人会以为"结构性复发 0"是查过了。
        s += f" prev_legacy={lg}（上轮无 bucket，同因未判）"
    return s


def delta_signature(parent_text: str, child_text: str) -> str:
    """子页相对父页**新增**那部分的结构签名；没有新增返回空串。

    为什么不直接给整树签名加上 name：窗口一变宽/变窄，功能区会重排甚至溢出，
    父页节点整批变样，子页签名跟着漂，于是同一个下拉在两轮里认成两页。
    而"这个下拉里有哪些命令"没变——只看增量就与窗口尺寸无关。

    必须带 name：CAD 的 5 个 `rb-sm-arrow` 菜单项都是同一个 class，
    只看 (类型, 标识) 的话「矩形 options」和「修剪 options」完全一样，
    这正是它俩长期共用一个签名的原因。
    """
    def bag(text: str) -> Counter:
        return Counter((n["type"], n["name"] or "", n["class"]) for n in model_nodes(text))

    added = bag(child_text) - bag(parent_text)
    if not added:
        return ""
    return hashlib.sha1(json.dumps(sorted(added.elements()), ensure_ascii=False).encode("utf-8")
                        ).hexdigest()[:12]


def body_of(text: str, identity: dict) -> str:
    """页面身份：取档案指定的那一列（CAD 是功能区标题 rb-body），比节点数可靠。"""
    cls_key = (identity or {}).get("class", "")
    auto_key = (identity or {}).get("auto", "")
    for line in text.splitlines():
        p = line.split("|")
        if len(p) < FIELDS:
            continue
        if (cls_key and p[4] == cls_key) or (auto_key and p[5] == auto_key):
            return p[3]
    return ""


def denied(name: str, deny: set[str] | list[str]) -> bool:
    """危险名单：整名相等。子串会把"捕捉栅格设置"这类正常控件一起挡掉。"""
    clean = (name or "").strip().lower()
    return bool(clean) and clean in {d.strip().lower() for d in deny}


def unique_named(nodes: list[dict], page_name: str, deny: set[str] | list[str]) -> list[dict]:
    """挑出名字在全页唯一的可交互控件，作为"在位"断言的候选。"""
    key = Counter(n["name"] for n in nodes if n["name"])
    out = []
    for n in nodes:
        if n["type"] not in NAMABLE_TYPES or not n["name"]:
            continue
        if denied(n["name"], deny):
            continue
        if key[n["name"]] != 1:
            continue
        if n["name"] == page_name:  # 页面标题本身不算控件
            continue
        out.append(n)
    return out


def tooltips(nodes: list[dict]) -> list[dict]:
    """从一页的控件树里挑出提示气泡节点（`ToolTip` / class 含 `tooltip`）。

    CAD 里悬停 0.6~1s 后树会多一个 `ToolTip|tooltip show|删除 命令：ERASE (E)`，
    提示文字带命令名和快捷键，比按钮的 name 更完整。只按类型与类名认，
    不按位置——气泡会随鼠标跑到控件下方或右侧。
    """
    return [
        n for n in nodes
        if n["type"].lower() == "tooltip" or "tooltip" in n["class"].lower()
    ]


def tip_candidates(nodes: list[dict], icon_marker: str = "", deny: set[str] | list[str] = ()) -> list[dict]:
    """哪些控件需要"悬停读提示"才能知道它是干什么的。

    两种：类名里带图标标记的（CAD 是 `rb-sm icon-only`——界面上只画一个图标、
    旁边没有文字标签），以及 name 为空的（纯图标按钮在无障碍树里就是没名字）。
    名字是唯一标识的普通按钮不在此列：它们本来就有文字，悬停只是多花时间。
    """
    key = Counter(n["name"] for n in nodes if n["name"])
    out = []
    for n in nodes:
        if n["type"] not in NAMABLE_TYPES:
            continue
        if denied(n["name"], deny):
            continue
        marked = bool(icon_marker) and icon_marker in n["class"]
        blank = not n["name"]
        if not (marked or blank):
            continue
        if n["name"] and key[n["name"]] != 1:   # 同名控件无法唯一定位，悬停结果也不可信
            continue
        if n["bounds"][2] <= n["bounds"][0] or n["bounds"][3] <= n["bounds"][1]:
            continue                            # 没有可见矩形就无处可悬停
        out.append(n)
    return out


def tip_text(nodes: list[dict], near: list[int] | tuple[int, ...],
             max_dx: int = 90, max_dy: int = 150) -> str:
    """取"这一次悬停"的提示；拿不准就返回空串，绝不把上一个按钮的文案当成它的。

    相邻图标只差 40px，气泡刷新有延迟，读到的可能是上一个按钮的文案
    （"删除 命令：ERASE"出现在偏移按钮上）。三个判据一起用：
    - **气泡在鼠标下方**（气泡中心 y ≥ 鼠标 y）。实测 CAD 的气泡中心约在鼠标下 41px；
      残影则停在鼠标上方（删除的气泡中心 208，鼠标已移到 212 的偏移按钮上）。
      这条比"离谁近"可靠：残影可能比新气泡更近。
    - 水平居中（|cx - x| ≤ max_dx）：气泡跟着鼠标走，不会横向飘走。
    - 垂直不超 max_dy：防止把整块面板的说明气泡当成按钮提示。
    宁可返回空（调用方记 state=none）也不给一句错的——错的文案会被写进测试点。
    """
    x, y = int(near[0]), int(near[1])
    best, best_key = "", None
    for n in tooltips(nodes):
        if not n["name"]:
            continue
        b = n["bounds"]
        cx, cy = (b[0] + b[2]) // 2, (b[1] + b[3]) // 2
        dx, dy = abs(cx - x), cy - y
        if dy < 0 or dy > max_dy or dx > max_dx:
            continue
        key = (dy, dx)
        if best_key is None or key < best_key:
            best, best_key = n["name"], key
    return best


def command_of(tip: str) -> str:
    """提示里的命令名：`删除 命令：ERASE (E)` → `ERASE`。

    图标按钮在树里常常只有一个名字，想知道"它到底调什么命令"只能从这里拆。
    拆不出来就返回空串——不猜。
    """
    for sep in ("命令：", "命令:", "Command:"):
        if sep in tip:
            tail = tip.split(sep, 1)[1].strip()
            return tail.split("(")[0].strip()
    return ""

