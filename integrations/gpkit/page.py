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


def signature(text: str) -> str:
    """结构签名：只看 (类型, 稳定标识) 序列，不看坐标，避免窗口尺寸抖动误判成新页面。"""
    keys = sorted((n["type"], n["auto"] or n["class"] or n["name"]) for n in model_nodes(text))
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

