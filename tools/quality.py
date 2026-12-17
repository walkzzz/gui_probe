"""跑完之后算账：分层比例、通过率、缺陷台账、趋势。

这个工具只读已经产生的 JUnit/资产，不改任何测试行为，跑一次几百毫秒。
它回答三个问题，正好对应"度量"和"缺陷闭环"两件事：

1. 这次跑的各层比例对不对（金字塔是不是倒的）。
2. 这次失败的是新缺陷、老缺陷复发，还是老缺陷已修。
3. 跟上一轮比，通过率 / 时长 / 覆盖 / 残留 往哪走了。

末行固定：QUALITY tests=N pass=N fail=N layers=... defects_new=N defects_open=N
有失败时再加一行 QUALITY_DEFECTS open=N product=P infra=I [unclassified=U] | severity: ...
（infra 是测试系统自身不稳，不算产品缺陷；判不出来写 unclassified，不兜底 product）
severity 只用来排"先看哪条"，由 targets/<n>.json 的 severity 段决定；没规则就 unrated
"""
from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import re
import statistics
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

# 判"占着前台的是不是自己人"只有一处定义（integrations/gpkit/windowmarks.py），
# 采集层与度量层共用：两份特征词表一定会有一份落后。
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "integrations"))
from gpkit.windowmarks import is_self_window_title  # noqa: E402

# 分层：按"跑一次要多久、要不要真窗口"分，不按目录好看分。
LAYERS = {
    "contract": "契约（纯函数，秒级，无窗口）",
    "generated": "生成物（真实例，分钟级）",
    "product": "产品页（真实例，分钟级）",
    "other": "其它",
}


def layer_of(classname: str) -> str:
    c = (classname or "").replace("/", ".")
    if "integrations.pytest" in c:
        return "contract"
    if "integrations.generated" in c:
        return "generated"
    if "integrations.products" in c:
        return "product"
    return "other"


_NORM = [
    (re.compile(r"0x[0-9a-fA-F]+"), "0x#"),      # 句柄/地址
    # 所有数字（含小数）。必须放在空白归一之前，也必须连单个数字一起吞：
    # 只写 \b\d{2,}\b 时 `3.4s` 里的 3 和 4 都是单字符、都不匹配，
    # 于是"耗时 3.4s"和"耗时 2.9s"成了两个缺陷——正是这条规则要防的事。
    (re.compile(r"\d+(?:\.\d+)?"), "#"),
    (re.compile(r"\s+"), " "),
]


def norm_msg(text: str, limit: int = 200) -> str:
    """把一条失败信息压成"同因同形"的指纹底稿。

    不这么做，同一个缺陷每轮的 pid / 花了几秒 / 有几个节点都不一样，
    台账里就会变成一堆只出现一次的"新缺陷"，趋势完全看不出东西。
    """
    t = (text or "").strip().splitlines()
    head = t[0] if t else ""
    for rx, rep in _NORM:
        head = rx.sub(rep, head)
    return head.strip()[:limit]


def fingerprint(classname: str, name: str, message: str) -> str:
    raw = f"{classname}::{name}::{norm_msg(message)}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


def parse_junit(path: Path) -> list[dict]:
    """读一个 JUnit XML，返回每个用例的 (层, 名, 结果, 耗时, 失败信息)。"""
    out: list[dict] = []
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as e:
        print(f"QUALITY_WARN unreadable {path.name}: {e}", file=sys.stderr)
        return out
    for case in root.iter("testcase"):
        fail = case.find("failure")
        if fail is None:
            fail = case.find("error")
        skipped = case.find("skipped") is not None
        out.append({
            "suite": path.stem,
            "layer": layer_of(case.get("classname", "")),
            "classname": case.get("classname", ""),
            "name": case.get("name", ""),
            "time": float(case.get("time") or 0.0),
            "status": "fail" if fail is not None else ("skip" if skipped else "pass"),
            "message": (fail.get("message") or (fail.text or "")) if fail is not None else "",
        })
    return out


INFRA_MARKERS = (
    "回父页失败", "定位不到唯一节点", "没有唯一节点",
    "找不到窗口", "窗口未响应", "窗口不存在", "UIA", "E_GENERAL", "E_NOT_FOUND",
    "Timeout", "timed out", "时间到", "超时",
    "leftover", "残留", "_sut",
)

KIND_PRODUCT = "product"
KIND_INFRA = "test-infra"
KIND_UNKNOWN = "unclassified"

# ---- f 的归因：失败形态分桶 ----
# f 只说"有不稳定"，不说"该改哪一层"。同样是 20%，可能是采集层的树塌了、可能是别的
# 窗口抢了前台、可能是坐标点歪了，也可能是产品真的没反应——四种处置完全不同，
# 但它们在账本里都只是一个 "fail"。所以落账时就要带上形态，让 f 能按桶分解。
# 桶的名字一律指向"谁该动"，不指向"什么感觉"。
BUCKET_TREE = "tree_collapsed"        # UIA 树塌回壳体：节点还在，DOM 层没了
BUCKET_NO_FRONT = "no_front"          # 点击那一刻窗口不在前台
BUCKET_CLICK_MISS = "click_miss"      # 点下去树里毫无变化（坐标/定位）
BUCKET_NO_LAYER = "click_no_layer"    # 树变了但结构签名没变（弹层没开，或判据太松）
BUCKET_NOT_CLOSED = "not_closed"      # 浮层没收回去
BUCKET_PAGE = "page_missing"          # 切页没落到目标页
BUCKET_INSTANCE = "instance_left"     # 实例没关干净
BUCKET_TIMEOUT = "timeout"            # 超时/负载
BUCKET_ASSERT = "assert_other"        # 普通断言失败：最可能是产品
BUCKET_FRONT_REFUSED = "front_refused"  # 抬两次都拿不回前台，拒绝盲点（外部窗口占着）
BUCKET_FRONT_SELF = "front_self"      # 同上，但占着的是我们自己/操作者的终端
BUCKET_UNKNOWN = "unknown"            # 未归因

BUCKET_OWNER = {
    BUCKET_TREE: "采集层：先抬前台再等树，等不到判红",
    BUCKET_NO_FRONT: "环境：有别的窗口在抢前台",
    BUCKET_FRONT_REFUSED: "环境：有窗口占着前台且抬不回来（按 blocker 处置：授权弹窗点允许，虚拟机关掉）",
    BUCKET_FRONT_SELF: "操作者：占着前台的是我们自己的终端——跑产品层时把机器让出来",
    BUCKET_CLICK_MISS: "定位：快照坐标与点击时刻不一致",
    BUCKET_NO_LAYER: "SUT 或判据：树变了但结构没变，先看判据是不是太松",
    BUCKET_NOT_CLOSED: "收尾：ESC 收不回浮层",
    BUCKET_PAGE: "导航：切页没落到目标页",
    BUCKET_INSTANCE: "fixture：实例没关干净",
    BUCKET_TIMEOUT: "等待：超时阈值或机器负载",
    BUCKET_ASSERT: "产品：稳定复现的断言失败",
    BUCKET_UNKNOWN: "未归因：失败信息里没有可识别的形态",
}

# 这些桶的红落在"测试系统/环境"上，不指向产品。桶名已经把责任人写死了，
# 就不该再靠"消息里有没有某个词"去猜——两套判据并存时，总有一套会落后。
# 故意不含 `click_no_layer`：它天生歧义（"弹层没开"和"判据太松"同形），
# 按"宁可漏判成 product 也不要漏判成 infra"留白。
INFRA_BUCKETS = frozenset({
    BUCKET_TREE, BUCKET_NO_FRONT, BUCKET_FRONT_REFUSED, BUCKET_FRONT_SELF,
    BUCKET_CLICK_MISS, BUCKET_NOT_CLOSED, BUCKET_PAGE, BUCKET_INSTANCE, BUCKET_TIMEOUT,
})

# `test_sub_panel_opens` 的失败元组：(i, added, removed, changed, nodes, same_sig, front, blind)
# front/blind 是 0.1.39 才加的，老账本里只有前 6 位，所以后两位可选。
_TRIES_RE = re.compile(r"\((\d+), (\d+), (\d+), (\d+), (\d+), (True|False)"
                       r"(?:, (True|False), (\d+))?\)")


def _own_blocker(message: str) -> bool:
    """这条"抬不起前台"的红，是不是我们自己/操作者造成的。

    两条证据，强证据优先：
    1. `own=1`——采集层当场量过：占着前台的那个窗口就是本进程的控制台句柄；
    2. 标题特征——`own` 字段是 0.1.53 才有的，老账本与别的产品产出的消息里没有它，
       只能退回看标题（"管理员: Windows PowerShell" 之类）。
    认不出就返回 False：宁可算环境，也不要替操作者开脱。
    """
    if re.search(r"own=(1|true|yes)\b", message, re.I):
        return True
    m = re.search(r"抬不起前台（([^）]*)", message)
    if not m:
        return False
    return is_self_window_title(m.group(1).replace("占着", ""))


def failure_bucket(message: str) -> str:
    """把一条失败的 `message` 归到一个桶。

    判据顺序有讲究：**能指向基础设施的先判**。把真缺陷误判成"工具问题"是最坏的假绿，
    但反过来把"树塌了"记成产品缺陷，会让台账长出一堆查不到源头的项，最后没人看台账。
    两种错都不是免费的，所以顺序只按"这条信息能确定什么"排，不按"想让谁背锅"排。
    """
    m = message or ""
    # 断言自己报上来的形态优先：pytest 会把过长的消息用 "..." 截断，事后解析原始元组
    # 一旦被截就全失效（0.1.40 实测过：明明"树动了、弹层没开"，却只能记成 assert_other）。
    mw = re.search(r"why=([a-z_]+)", m)
    if mw and mw.group(1) in BUCKET_OWNER:
        return mw.group(1)
    # "抬不起前台"分成两桶：占着的是**我们自己的终端**时，红在操作者身上（跑的时候别动机器）；
    # 是别人的窗口时，红在环境身上（弹窗点允许、虚拟机关掉）。两者处置完全不同，
    # 而 0.1.52 那次把四条都记成了产品缺陷——因为这两种形态当时还不存在。
    if "抬不起前台" in m or "拒绝盲点" in m:
        if _own_blocker(m):
            return BUCKET_FRONT_SELF
        return BUCKET_FRONT_REFUSED
    if "UIA 已塌回壳体" in m or "无障碍树里没有" in m:
        return BUCKET_TREE
    # 连标签页（rbtab-*）都定位不到，说明 DOM 层整个没出来，不是"这个控件不存在"
    if "定位不到唯一" in m:
        return BUCKET_TREE
    if "实例没有收尾" in m:
        return BUCKET_INSTANCE
    if "面板没有收回去" in m:
        return BUCKET_NOT_CLOSED
    if "切页失败" in m:
        return BUCKET_PAGE
    if "超时" in m or "Timeout" in m or "timed out" in m:
        return BUCKET_TIMEOUT
    # 消息被 pytest 截断（"..."），而断言没自带形态名：剩下的半截证据不足以判产品。
    # 说"我不知道"比说"是产品的锅"好——0.1.40 那次 `阵列 options` 就是被这么冤枉的：
    # 真实形态是 click_no_layer（树动了、弹层没开），不是产品缺陷。
    if "..." in m:
        return BUCKET_UNKNOWN
    tries = _TRIES_RE.findall(m)
    if tries:
        if any(t[6] == "False" for t in tries):
            return BUCKET_NO_FRONT
        moved = [t for t in tries if int(t[1]) + int(t[2]) + int(t[3]) >= 1]
        if moved and all(t[5] == "True" for t in moved):
            return BUCKET_NO_LAYER
        return BUCKET_CLICK_MISS
    if "AssertionError" in m:
        return BUCKET_ASSERT
    return BUCKET_UNKNOWN

# 不稳定率告警线：f 到这个水平，本轮通过率就不能当趋势基点了。
# 10% 不是推导出来的数——本项目历史上 f 一直是 0，取一个"明显异常但不会天天响"的保守值。
FLAKY_ALARM_PCT = 10.0
# 算 f 至少要几轮同一干预段内的结果。少于这个数就报"样本不足"而不是报 0 ——
# 1 轮里"既过又挂"在数学上不可能，报 0 等于用"还没测"冒充"很稳"。
MIN_RUNS_FOR_F = 3

# 严重度：只用于"先看哪条"，不参与通过率。顺序常量给排序用。
SEV_BLOCKER = "blocker"
SEV_MAJOR = "major"
SEV_MINOR = "minor"
SEV_UNRATED = "unrated"
SEV_ORDER = {SEV_UNRATED: 0, SEV_MINOR: 1, SEV_MAJOR: 2, SEV_BLOCKER: 3}


def _short_id(tid: str) -> str:
    """`a.b.c::name` → `c::name`。台账存短名（人读得懂），f 统计存全名（不撞车）。"""
    cls, _, name = tid.partition("::")
    return f"{cls.split('.')[-1]}::{name}"


def classify_kind(test: str, message: str, flaky: set[str]) -> tuple[str, str]:
    """这条失败该记在产品头上，还是记在测试系统头上？

    判据只有两条，宁可漏判成 product 也不要漏判成 infra：
      1. 这条用例在近几轮里既过又挂（flaky）→ 同一个输入两种结果，先怪测试系统；
      2. 失败形态属于"基础设施桶"（切页没切过去、定位不到节点、窗口丢了、前台被别人占着、超时）
         ——这类失败在任何产品上都可能发生，说明不了产品坏了。
    其余一律算 product：把真缺陷误判成"工具问题"是最坏的假绿。
    """
    if _short_id(test) in {_short_id(x) for x in flaky}:
        return KIND_INFRA, "flaky：近几轮既过又挂"
    # 先从消息里认出形态，再让形态决定归谁：桶名已经把责任人写死了，不重新猜一遍。
    # 0.1.52 的教训——形态判据（failure_bucket）与归属判据（这里）各写一套，于是
    # "抬不起前台"在桶上记成 unknown、在归属上落到 product，台账里凭空多出 4 条产品缺陷。
    bucket = failure_bucket(message)
    if bucket in INFRA_BUCKETS:
        return KIND_INFRA, f"形态={bucket}（{BUCKET_OWNER[bucket]}）"
    for m in INFRA_MARKERS:
        if m in message:
            return KIND_INFRA, f"失败信息命中基础设施特征「{m}」"
    return KIND_PRODUCT, "稳定复现，非基础设施特征"


def load_severity_rules(target: str | None) -> dict | None:
    """从 targets/<n>.json 的 severity 段读规则。没有就返回 None —— 不猜。

    规则长这样（只写规则，不写结论）：
      {
        "defaults": {"contract": "blocker", "generated": "major",
                     "product": "major", "other": "minor"},
        "rules": [{"match": "*sub_panel*", "severity": "major", "why": "面板展开是主路径"}]
      }
    """
    if not target:
        return None
    p = Path("targets") / f"{target}.json"
    if not p.exists():
        return None
    try:
        cfg = json.loads(p.read_text(encoding="utf-8")).get("severity")
    except json.JSONDecodeError:
        return None
    return cfg if isinstance(cfg, dict) else None


def classify_severity(test: str, layer: str, rules: dict | None) -> tuple[str, str]:
    """按显式规则判严重度，判不出写 unrated。

    为什么不用"失败多就严重"这类推断：严重度问的是"放过它会怎样"，那是业务判断，
    脚本只认得规则表。编不出来就写 unrated——比编一个 minor 更诚实。
    """
    if not rules:
        return SEV_UNRATED, "未配置 severity 规则"
    for r in rules.get("rules") or []:
        pat = (r.get("match") or "").lower()
        if pat and fnmatch.fnmatch(test.lower(), pat):
            sev = r.get("severity") or SEV_UNRATED
            return sev, r.get("why") or f"命中规则 {pat}"
    d = (rules.get("defaults") or {}).get(layer)
    if d:
        return d, f"按 {layer} 层默认"
    return SEV_UNRATED, f"无规则、{layer} 层无默认"


def update_defects(cases: list[dict], ledger_path: Path, now: str,
                   flaky: set[str] | None = None,
                   sev_rules: dict | None = None) -> dict:
    """缺陷台账：同一指纹只占一条，记首末次、次数、状态迁移。

    状态机（就这三个，够用且能查）：
      open   —— 上一轮还在失败
      fixed  —— 曾经失败，这一轮通过了（保留记录，不删，用来算复发）
      reopened —— fixed 之后又失败：这是最有价值的一类信号

    kind 分两类（product / test-infra）：测试系统自己不稳造成的红，不进产品缺陷统计。
    否则 3 条顺序依赖的假失败就能把真红灯淹掉——这正是 f 分量在量的事。
    """
    flaky = flaky or set()
    ledger: dict = {"defects": {}}
    if ledger_path.exists():
        try:
            ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            ledger = {"defects": {}}
    defects: dict = ledger.setdefault("defects", {})
    seen_fail: set[str] = set()
    seen_pass: set[str] = set()

    for c in cases:
        fp = fingerprint(c["classname"], c["name"], c["message"])
        if c["status"] == "fail":
            seen_fail.add(fp)
            d = defects.get(fp)
            if d is None:
                d = {
                    "id": f"D-{len(defects) + 1:03d}",
                    "test": f"{c['classname'].split('.')[-1]}::{c['name']}",
                    "layer": c["layer"],
                    "signature": norm_msg(c["message"]),
                    "first_seen": now, "last_seen": now,
                    "runs_failed": 0, "status": "open",
                }
                defects[fp] = d
            was = d["status"]
            d["last_seen"] = now
            d["runs_failed"] = int(d.get("runs_failed", 0)) + 1
            d["status"] = "reopened" if was == "fixed" else "open"
            if was == "fixed":
                d["reopened_at"] = now
            # 每次失败都重判 kind：flaky 是随历史变化的，判一次就钉死，
            # 会把"后来变成偶发"的用例永远算成产品缺陷。
            # 人工钉过的（kind_locked）不动——脚本猜不过人。
            if not d.get("kind_locked"):
                k, why = classify_kind(f"{c['classname']}::{c['name']}", c["message"], flaky)
                d["kind"], d["kind_reason"] = k, why
                ks = d.setdefault("kinds_seen", [])
                if k not in ks:
                    ks.append(k)
            # severity 同样每轮重判（规则表会改），人工钉过的不动。
            if not d.get("severity_locked"):
                sv, swhy = classify_severity(d["test"], c["layer"], sev_rules)
                d["severity"], d["severity_reason"] = sv, swhy
        elif c["status"] == "pass":
            seen_pass.add(fp)

    # 这轮通过的：只把"曾经记过这条测试"的缺陷标成 fixed，别把无关指纹误标
    by_test: dict[str, list[str]] = {}
    for fp, d in defects.items():
        by_test.setdefault(d["test"], []).append(fp)
    for c in cases:
        if c["status"] != "pass":
            continue
        key = f"{c['classname'].split('.')[-1]}::{c['name']}"
        for fp in by_test.get(key, []):
            d = defects[fp]
            if d["status"] in ("open", "reopened"):
                d["status"] = "fixed"
                d["fixed_at"] = now

    # 旧台账（0.1.27 之前）没有 kind：按同一套判据回填，判不出来就写 unclassified。
    # 不用 product 兜底——"不知道"混进"产品缺陷"就是又一次假绿。
    for d in defects.values():
        if not d.get("kind"):
            k, why = classify_kind(d.get("test", ""), d.get("signature", ""), flaky)
            if k == KIND_PRODUCT and not (d.get("kinds_seen") or []):
                d["kind"], d["kind_reason"] = KIND_UNKNOWN, "旧记录无 kind，且无 flaky 证据可判（可手工标 kind_locked）"
            else:
                d["kind"], d["kind_reason"] = k, why + "（回填）"
        # severity：缺就用当前规则表补；已有的话上面按轮重判过了
        if not d.get("severity"):
            sv, swhy = classify_severity(d.get("test", ""), d.get("layer", "other"), sev_rules)
            d["severity"], d["severity_reason"] = sv, swhy

    ledger["defects"] = defects
    _save_ledger(ledger_path, ledger)
    return ledger


def _save_ledger(ledger_path: Path, ledger: dict) -> None:
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    ledger_path.write_text(json.dumps(ledger, ensure_ascii=False, indent=2), encoding="utf-8")


def reclassify_defects(ledger: dict, now: str) -> list[dict]:
    """按**当前**判据重判存量缺陷的 kind，只订正归因、不删记录。

    为什么需要它：0.1.53 把"前台被自己人抢"判成了 test-infra，但 `update_defects`
    只在"这条用例再次失败"时重判 kind。于是账本里那几条假"产品缺陷"会一直挂着——
    它们不再失败，也就永远不会被重新看一遍。**新判据只对新缺陷生效，等于没生效**：
    open 数、severity 分布、`top_defects` 全在被旧结论牵着走。

    一条先踩过的坑：第一版只订正"未修"（open/reopened）的记录，理由是"fixed 是历史，
    改它等于篡改账本"。真账本立刻反驳——那 4 条假缺陷在下一轮全绿时就被标成 fixed 了，
    于是错归因被永久封存，订正功能等于没用。**归因是解释，不是事实**：
    "何时失败、失败几次、原话是什么"是事实，一个字都不许动（`kind_rev` 里留着原判与
    依据，`kinds_seen` 留着它曾被告成的每一种）；"这是谁的责任"是解释，解释错了就该改。

    三条原则，都是为了"不许把订正变成又一次猜"：
    - 只订正**能定性的**：当前形态落在 `INFRA_BUCKETS` 才动；判不出来就原样留着，
      宁可继续错也不新增一个猜测。方向只有一个（product/unknown → infra），
      不会把 infra 翻回 product——那需要人看，脚本没有这个资格。
    - 人工钉过的（`kind_locked`）不动。脚本猜不过人，也不该越过人。
    - 每次订正追加 `kind_rev` 条目（时间、从什么改到什么、依据），可复核、可追责。
    """
    changes = []
    for d in (ledger.get("defects") or {}).values():
        if d.get("kind_locked"):
            continue
        old = d.get("kind") or ""
        sig = d.get("signature") or ""
        if old == KIND_INFRA or not sig:
            continue
        bucket = failure_bucket(sig)
        if bucket not in INFRA_BUCKETS:
            continue
        own = _own_blocker(sig)
        why = f"形态={bucket}（{BUCKET_OWNER.get(bucket, BUCKET_OWNER[BUCKET_UNKNOWN])}）"
        if own:
            why += "，占用者=自进程"
        d["kind"] = KIND_INFRA
        d["kind_reason"] = why + f"（{now} 按当前判据重判，原判 {old or 'unclassified'}）"
        # 旧结论当事实留下：即使老账本没记过 kinds_seen，也要把"它曾被判成 product"补进去。
        ks = d.setdefault("kinds_seen", [])
        for k in (old, KIND_INFRA):
            if k and k not in ks:
                ks.append(k)
        d.setdefault("kind_rev", []).append({
            "at": now, "from": old or "unclassified", "to": KIND_INFRA, "basis": why,
        })
        changes.append({"id": d.get("id", "?"), "test": d.get("test", "?"),
                        "from": old or "unclassified", "to": KIND_INFRA,
                        "basis": why, "status": d.get("status", "")})
    return changes


def _parse_ts(s: str) -> float | None:
    try:
        return time.mktime(time.strptime(s, "%Y-%m-%dT%H:%M:%S"))
    except (ValueError, TypeError):
        return None


def sensor_trust(flaky_rate: float, partial, unopened: int, leftover: int,
                 f_ready: bool = True, f_runs: int = 0, f_need: int = 3,
                 f_top: str = "") -> tuple[bool, list[str]]:
    """这一轮的 p 值不值得信。

    p 是"观察到的结果"，但传感器自己也可能失真：
    - f 高 → 同一输入两种结果，通过率是在噪声里挑出来的；
    - f 样本不足 → 只有 1 轮时"既过又挂"在数学上不可能出现，于是 f 必然是 0。
      把它当成"很稳"是真绿里最隐蔽的一种：**它没测出噪声，只因为还没测够**；
    - partial / unopened → 有导航分支没采到，覆盖边界是猜的，漏掉的页面里可能就有失败；
    - leftover → 上一轮进程没关干净，本轮可能连到旧实例，测的不是新构建。

    trust=false 不等于"结果错"，而是"别拿这个 p 当趋势基点，也别拿它证明改进"。
    阈值 10% 不是理论推导出来的，是本项目在 f 一直为 0 的情况下取的保守值，可调。
    """
    why: list[str] = []
    if not f_ready:
        why.append(f"f 样本不足（同一干预段内只有 {f_runs}/{f_need} 轮）")
    elif flaky_rate >= FLAKY_ALARM_PCT:
        # 带主因：只说"f=20.7%"的话，读的人还得自己去翻账本才知道该改哪层。
        why.append(f"f={flaky_rate}%≥{FLAKY_ALARM_PCT:g}%" + (f"（主因 {f_top}）" if f_top else ""))
    if partial:
        why.append("partial=页面未采全")
    if unopened:
        why.append(f"unopened={unopened}")
    if leftover:
        why.append(f"leftover={leftover}")
    return (not why), why


def gate_epoch(root: Path) -> str:
    """当前"判据版本"：最近一次改动套件/判据代码的提交 sha。

    为什么需要它：f 是个滑动窗口，而窗口里可以横跨一次修复。0.1.36 修掉"收尾不发
    ESC 也不验"之后，后 4 轮全过，可 f 仍报 10.3%——因为窗口里还留着修复前那一轮的
    3 条挂。这不是"没修好"，是**把修之前的故障记在修之后的账上**，于是指标永远慢半拍，
    慢到人会开始怀疑修复到底有没有用。

    修法不是把窗口缩短（那是调参数让它变好看），而是标记干预点：只拿"同一段判据"下
    的轮次算 f。判据一改，段就换了，f 从头开始数；但缺陷本身没修的话，新段里照样会挂。
    """
    paths = ["integrations/products", "integrations/gpkit", "tools/testpoints.py",
             "tools/pages.py", "tools/shot.py", "tools/tap.py",
             "scripts/test-product.ps1"]
    try:
        out = subprocess.run(["git", "-C", str(root), "log", "-1", "--format=%H", "--", *paths],
                             capture_output=True, text=True, timeout=20)
        if out.returncode == 0:
            return out.stdout.strip()
    except Exception:
        pass
    return ""


DUR_ENV_RATIO = 2.0    # 整轮每例中位数相对基线 ≥ 2 倍 → 环境变慢，不是代码变慢
DUR_SPIKE_RATIO = 3.0  # 单例相对基线 ≥ 3 倍，而整轮没怎么变 → 单点变慢（代码/用例）
DUR_BASE_RUNS = 3      # 拿最近几轮"带逐例时长"的记录做基线
DUR_DRIFT_RATIO = 1.5  # 比历史能力线慢到这个倍数、且没有突变 → 缓慢漂移
DUR_ANCHOR_MIN_RUNS = 2  # 少于两轮历史谈不上"能力线"，只能算"目前的样子"


def dur_stats(case_times: dict[str, float], hist: list[dict],
              ack_ratio: float | None = None) -> dict:
    """时长能不能比：先把"整轮变慢（环境）"和"单点变慢（代码）"分开。

    0.1.41 那轮 29 条全过，耗时 1944s，上一版同一条套件 617s。同一份代码、同一台机器，
    涨了 3.2 倍，`delta_dur=+1327s` 就这么进了趋势——读的人只能猜是代码慢了还是机器慢了。

    这两件事的处置完全相反：环境变慢要等条件、重测；代码变慢要改代码。一个总时长
    同时装着两者，等于没信息。

    分开的办法是看**分布形状**而不是总量：
    - 环境变慢是乘性的——每一例都慢差不多的倍数，逐例比值的中位数会明显抬起来；
    - 代码变慢是局部的——某一例慢几十秒，中位数几乎不动，最大比值独自冒尖。

    所以判据是"逐例相对基线倍数"的中位数与最大值，不是 spread（max/median）：spread 会
    被用例本身的长短差异带偏，逐例比值把"这例本来就慢"消掉了。

    基线取最近几轮带逐例时长的记录，**不按 epoch 分段**——判据段管的是"断言口径改了没"，
    机器快慢跟判据无关，跨段合并算环境速度是对的。

    没有基线时返回 verdict="no_base"，比值给 None 而不是 0：0 会被读成"没变慢"。
    """
    if not case_times:
        return {"verdict": "none", "n": 0, "median": None, "max": None,
                "env_ratio": None, "top_ratio": None, "top_case": "",
                "base_runs": 0, "legacy_runs": 0,
                "anchor_ratio": None, "anchor_runs": 0, "acked": False}

    vals = list(case_times.values())
    median = statistics.median(vals)
    top_id = max(case_times.items(), key=lambda kv: kv[1])[0]

    bases = [h.get("case_times") or {} for h in reversed(hist)]
    legacy = sum(1 for b in bases if not b) if hist else 0
    bases = [b for b in bases if b][:DUR_BASE_RUNS]

    base_runs = len(bases)
    env_ratio = top_ratio = None
    spike_case = ""
    if bases:
        common = [tid for tid in case_times if all(tid in b for b in bases)]
        if common:
            # 每一例的基线取几轮的中位数：单轮抖动不该把基线带跑。
            per_case = {tid: statistics.median([b[tid] for b in bases]) for tid in common}
            ratios = {tid: (case_times[tid] / per_case[tid]) for tid in common if per_case[tid] > 0}
            if ratios:
                env_ratio = round(statistics.median(list(ratios.values())), 2)
                spike_case = max(ratios.items(), key=lambda kv: kv[1])[0]
                top_ratio = round(ratios[spike_case], 2)

    if env_ratio is None:
        verdict = "no_base"
    elif env_ratio >= DUR_ENV_RATIO:
        verdict = "env"
    elif env_ratio <= 1.0 / DUR_ENV_RATIO:
        # 反向也一样要标：整轮快一倍不是"优化成功"，先分清环境恢复还是真改快了。
        verdict = "fast"
    elif top_ratio is not None and top_ratio >= DUR_SPIKE_RATIO:
        verdict = "spike"
    else:
        verdict = "ok"

    anchor_ratio, anchor_runs = _dur_anchor(case_times, hist)
    # 缓慢漂移：近轮基线已经跟着现状走平（所以不判 env），但和历史能力线比明显慢了。
    # 这一条是 0.1.42 漏掉的：基线取"最近 3 轮"，环境每轮慢 10% 时每轮都在带内，
    # 一年下来慢三倍也永远 ok —— 基线会跟着现状漂，漂到最后就是"现在这样也行"。
    drift = (verdict == "ok" and anchor_ratio is not None
             and anchor_ratio >= DUR_DRIFT_RATIO)
    # 人显式接受过的慢，就不再每轮重复喊（但倍数照打，别把接受做成遗忘）。
    acked = bool(drift and ack_ratio and anchor_ratio <= ack_ratio * 1.2)

    return {"verdict": verdict, "n": len(case_times), "median": round(median, 1),
            "max": round(case_times[top_id], 1), "env_ratio": env_ratio,
            "top_ratio": top_ratio,
            # 尖峰指向的用例只在 spike 判决下有意义；ok/env 时留空，免得被误读成"这例有问题"
            "top_case": spike_case if verdict == "spike" else "",
            "base_runs": base_runs, "legacy_runs": legacy,
            "anchor_ratio": anchor_ratio, "anchor_runs": anchor_runs,
            "drift": drift, "acked": acked}


def _dur_anchor(case_times: dict[str, float], hist: list[dict]) -> tuple[float | None, int]:
    """历史"能力线"：这台机器状态最好时，每一条用例要多少秒。

    为什么不能只用"最近 3 轮"：那是移动基线，每轮都被现状拉一点。环境每轮退 10%，
    每轮都在 ×2 带内，一年慢三倍也一路 ok——**基线跟着现状漂，漂到最后就是"现在这样也行"**。

    所以另立一条不随现状动的参考线：逐例取历史最低（不足 5 轮就取最小；够了取 20% 分位，
    防止某一轮的偶然快照把线拉到不可能）。它回答的是"这机器能有多快"，不是"最近怎么样"。

    它认不出**从来没记过**的过去：账本里没有逐例时长的那些轮次（0.1.41 之前）补不回来，
    所以这条线只能从有记录的那天起算，线本身也会随时间被新的"更快"记录拉低——那是应该的。
    """
    rounds = [h.get("case_times") or {} for h in hist]
    rounds = [r for r in rounds if r]
    if len(rounds) < DUR_ANCHOR_MIN_RUNS:
        return None, len(rounds)
    ratios = []
    for tid, cur in case_times.items():
        series = [r[tid] for r in rounds if tid in r]
        if len(series) < DUR_ANCHOR_MIN_RUNS:
            continue
        series.sort()
        anchor = series[0] if len(series) < 5 else series[max(0, int(len(series) * 0.2) - 1)]
        if anchor > 0:
            ratios.append(cur / anchor)
    if not ratios:
        return None, len(rounds)
    return round(statistics.median(ratios), 2), len(rounds)


def flaky_stats(cases: list[dict], hist_path: Path, now: str, window: int = 5,
                epoch: str = "", persist: bool = True,
                case_times: dict[str, float] | None = None,
                ack_ratio: float | None = None) -> dict:
    """不稳定用例率 f：同一条用例在最近几轮里既通过又失败。

    这是"噪声"度量，不是"缺陷"度量。没有它，一次偶发点击失败会被记成一条新缺陷，
    台账越涨越吓人，而真正稳定的红灯反而没人看（信噪比定律）。

    逐用例结果必须落盘：只存汇总（通过率）就算不出 f —— 通过率从 100% 掉到 96%
    既可能是"4 条新缺陷"，也可能是"1 条 flaky 跑了 4 次"，两者处置完全不同。

    只统计**同一干预段**（`epoch` 相同）的连续尾部。跨过一次判据改动，之前的挂是在
    验另一套判据，拿它算现在的不稳定率没有意义（详见 `gate_epoch`）。

    样本不足时不做结论：1 轮里"既过又挂"数学上不可能，于是 f 必然 0 —— 那不是稳，
    是还没测。返回 `ready=False`，由 `sensor_trust` 判成不可信。
    """
    hist: list[dict] = []
    if hist_path.exists():
        for ln in hist_path.read_text(encoding="utf-8").splitlines():
            if ln.strip():
                try:
                    hist.append(json.loads(ln))
                except json.JSONDecodeError:
                    pass
    cur: dict[str, str] = {}
    cur_bucket: dict[str, str] = {}
    for c in cases:
        tid = f"{c['classname']}::{c['name']}"
        cur[tid] = c["status"]
        if c["status"] == "fail":
            cur_bucket[tid] = failure_bucket(c.get("message") or "")
    # 时长归因要用"本轮之前"的历史，所以先算再 append。
    ct = {k: round(v, 1) for k, v in (case_times or {}).items()}
    dur = dur_stats(ct, hist, ack_ratio)
    hist.append({"ts": now, "results": cur, "buckets": cur_bucket, "epoch": epoch,
                 "case_times": ct, "dur": dur})

    # 只取同一段：从尾部往前，遇到不同 epoch 就停。
    # epoch 为空（不在 git 仓库里、或取不到）时退化成旧行为：整段都算，但标记 ready 需满足轮数。
    seg: list[dict] = []
    for h in reversed(hist):
        if (h.get("epoch") or "") != epoch:
            break
        seg.append(h)
    seg.reverse()
    seg = seg[-window:]

    hist = hist[-window:]
    # persist=False 用于"只算不算数"的干跑（`--no-append`）。
    # 之前 `--no-append` 只关掉了趋势文件，用例账本照写——名字骗人，
    # 一次"我就看看"的试跑会凭空多出一轮历史，把样本数算多。
    if persist:
        hist_path.parent.mkdir(parents=True, exist_ok=True)
        hist_path.write_text("\n".join(json.dumps(h, ensure_ascii=False) for h in hist) + "\n",
                             encoding="utf-8")

    ids: set[str] = set()
    for h in seg:
        ids |= set(h.get("results") or {})
    flaky = []
    for tid in sorted(ids):
        seen = {h["results"][tid] for h in seg if tid in (h.get("results") or {})}
        seen.discard("skip")
        if "pass" in seen and "fail" in seen:
            flaky.append(tid)

    # 归因：每条 flaky 用例取它**这段里最后一次**失败时的形态。
    # 取最后一次而不是第一次：第一次挂的原因可能已经被修掉了，最近一次才是现在要处理的。
    bucket_of: dict[str, str] = {}
    by_bucket: dict[str, int] = {}
    for tid in flaky:
        b = ""
        for h in reversed(seg):
            res = h.get("results") or {}
            if res.get(tid) == "fail":
                b = (h.get("buckets") or {}).get(tid, "")
                break
        b = b or BUCKET_UNKNOWN
        bucket_of[tid] = b
        by_bucket[b] = by_bucket.get(b, 0) + 1

    return {"runs": len(seg), "cases": len(ids), "flaky": flaky,
            "rate": round(len(flaky) / len(ids) * 100, 1) if ids else 0.0,
            "ready": len(seg) >= MIN_RUNS_FOR_F, "epoch": epoch,
            "buckets": by_bucket, "bucket_of": bucket_of,
            # 早于"形态归因"的账本记录里没有 buckets —— 那些轮次的失败只能说 unknown。
            # 这不是猜不出来，是当时没存。滚动窗口淘汰它们之后归因才完整。
            "legacy_runs": sum(1 for h in seg if "buckets" not in h),
            "dur": dur}


def mttr_days(ledger: dict) -> float | None:
    """平均修复时长：缺陷从首次记到 fixed 的天数。没有已修缺陷就是 None（不是 0）。"""
    spans = []
    for d in (ledger.get("defects") or {}).values():
        a, b = _parse_ts(d.get("first_seen", "")), _parse_ts(d.get("fixed_at", ""))
        if a and b and b >= a:
            spans.append((b - a) / 86400.0)
    return round(sum(spans) / len(spans), 2) if spans else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reports", default="draft/reports", help="JUnit XML 所在目录")
    ap.add_argument("--junit", action="append", default=[],
                    help="只统计这几个报告（可多次）。给了就不再扫目录——目录里常有上一轮的旧报告，"
                         "混进来会让\"本轮通过率\"变成两次运行的混合物")
    ap.add_argument("--assets", default="", help="页面资产目录（有 index.json 时读覆盖账本）")
    ap.add_argument("--leftover", type=int, default=0, help="本次收尾残留的实例数")
    ap.add_argument("--trend", default="draft/reports/quality-trend.jsonl")
    ap.add_argument("--ledger", default="draft/reports/defects.json")
    ap.add_argument("--no-append", action="store_true", help="只打印，不写趋势文件")
    ap.add_argument("--cases-history", default="draft/reports/case-runs.jsonl",
                    help="逐用例结果历史，用来算不稳定用例率（同一条既过又挂）")
    ap.add_argument("--flaky-window", type=int, default=5, help="算 flaky 时回看几轮")
    ap.add_argument("--target", default="", help="产品档案名（targets/<n>.json 里的 severity 段决定严重度）")
    ap.add_argument("--anchor-ack", default="draft/reports/anchor-ack.json",
                    help="人显式接受过的慢（能力线倍数）；有它就不再每轮重复提示")
    ap.add_argument("--accept-slow", action="store_true",
                    help="把本轮的能力线倍数记成已接受（慢是你认过的，不是没人发现）")
    a = ap.parse_args()

    reports = Path(a.reports)
    if a.junit:
        xmls = [p for p in (Path(x) for x in a.junit) if p.exists()]
        missing = [x for x in a.junit if not Path(x).exists()]
        for m in missing:
            print(f"QUALITY_WARN missing {m}", file=sys.stderr)
    else:
        xmls = sorted(p for p in reports.glob("*.xml") if p.name != "coverage.xml")
    cases: list[dict] = []
    for p in xmls:
        cases += parse_junit(p)
    if not cases:
        print(f"QUALITY_REFUSED reason=no-junit reports={reports}")
        return 2

    stat: dict[str, dict] = {k: {"n": 0, "pass": 0, "fail": 0, "skip": 0, "t": 0.0} for k in LAYERS}
    for c in cases:
        s = stat[c["layer"]]
        s["n"] += 1
        s[c["status"]] += 1
        s["t"] += c["time"]

    total = len(cases)
    passed = sum(s["pass"] for s in stat.values())
    failed = sum(s["fail"] for s in stat.values())
    skipped = sum(s["skip"] for s in stat.values())
    duration = sum(s["t"] for s in stat.values())

    now = time.strftime("%Y-%m-%dT%H:%M:%S")
    # 先算 f 再记缺陷：一条失败到底算产品问题还是测试系统问题，要拿 flaky 当判据。
    epoch = gate_epoch(Path(__file__).resolve().parents[1])
    case_times = {f"{c['classname']}::{c['name']}": c["time"] for c in cases}
    # 人之前认过的慢：读一次，让"接受"是个显式动作，而不是靠没人看就等于接受。
    ack_ratio = None
    ack_path = Path(a.anchor_ack)
    if ack_path.exists():
        try:
            ack_ratio = float(json.loads(ack_path.read_text(encoding="utf-8")).get("ratio") or 0) or None
        except (json.JSONDecodeError, ValueError, TypeError):
            ack_ratio = None
    fl = flaky_stats(cases, Path(a.cases_history), now, a.flaky_window, epoch,
                     persist=not a.no_append, case_times=case_times, ack_ratio=ack_ratio)
    if a.accept_slow:
        ar = fl["dur"].get("anchor_ratio")
        if ar:
            ack_path.parent.mkdir(parents=True, exist_ok=True)
            ack_path.write_text(json.dumps({"ts": now, "ratio": ar,
                                            "note": "人工接受：这台机器当前速度就是这样"},
                                           ensure_ascii=False), encoding="utf-8")
            print(f"ANCHOR_ACK ratio=×{ar} → {ack_path.name}（以后不再重复提示，倍数照打）")
    sev_rules = load_severity_rules(a.target or None)
    ledger = update_defects(cases, Path(a.ledger), now, set(fl["flaky"]), sev_rules)
    # 判据会改，账本不会自己回头。这里每轮按当前判据重判一遍存量未修缺陷，
    # 否则"新判据只对新缺陷生效"——旧结论要挂到滚动窗口把它淘汰为止。
    revs = reclassify_defects(ledger, now)
    if revs:
        _save_ledger(Path(a.ledger), ledger)
    open_def = [d for d in ledger["defects"].values() if d["status"] in ("open", "reopened")]
    open_n = len(open_def)
    open_prod = sum(1 for d in open_def if d.get("kind") == KIND_PRODUCT)
    open_infra = sum(1 for d in open_def if d.get("kind") == KIND_INFRA)
    open_unk = open_n - open_prod - open_infra
    sev_count = {k: 0 for k in SEV_ORDER}
    for d in open_def:
        sev_count[d.get("severity") or SEV_UNRATED] = sev_count.get(d.get("severity") or SEV_UNRATED, 0) + 1
    # 只排产品侧：infra 的红不该抢在真缺陷前面。
    # 名字不与下面 f 归因那个 `fb_top` 冲突——0.1.53 之前两处都叫 `top`，
    # 而"f 刚好 ready 且非零"时才走到归因分支，于是那条打印路径从来没被跑过，
    # 一跑到就 `'tuple' object has no attribute 'get'`。同一个变量两个含义，就是两颗雷。
    top_defects = sorted([d for d in open_def if d.get("kind") == KIND_PRODUCT],
                         key=lambda d: -SEV_ORDER.get(d.get("severity") or SEV_UNRATED, 0))[:3]
    new_n = sum(1 for d in ledger["defects"].values() if d["first_seen"] == now)
    new_prod = sum(1 for d in ledger["defects"].values()
                   if d["first_seen"] == now and d.get("kind") == KIND_PRODUCT)
    re_n = sum(1 for d in ledger["defects"].values() if d["status"] == "reopened")

    pages = points = 0
    partial = None
    unopened = 0
    if a.assets:
        idx = Path(a.assets) / "index.json"
        if idx.exists():
            data = json.loads(idx.read_text(encoding="utf-8"))
            pages = len(data.get("pages") or [])
            partial = data.get("partial")
            unopened = len(data.get("unopened") or [])

    tau = mttr_days(ledger)
    durs = fl["dur"]

    row = {
        "ts": now, "tests": total, "pass": passed, "fail": failed, "skip": skipped,
        "duration_s": round(duration, 1),
        "layers": {k: {"n": v["n"], "pass": v["pass"], "fail": v["fail"]} for k, v in stat.items()},
        "pages": pages, "partial": partial, "unopened": unopened,
        "leftover": a.leftover, "defects_open": open_n, "defects_new": new_n,
        "defects_open_product": open_prod, "defects_open_infra": open_infra,
        "defects_open_unclassified": open_unk,
        "defects_open_severity": {k: v for k, v in sev_count.items() if v},
        "defects_new_product": new_prod,
        "reopened": re_n,
        "pass_rate": round(passed / total * 100, 1) if total else 0.0,
        "flaky_rate": fl["rate"], "flaky_cases": fl["flaky"], "flaky_runs": fl["runs"],
        "flaky_ready": fl["ready"], "flaky_epoch": (fl["epoch"] or "")[:7],
        "flaky_buckets": fl["buckets"], "flaky_bucket_of": fl["bucket_of"],
        "dur_median": durs["median"], "dur_verdict": durs["verdict"],
        "dur_env_ratio": durs["env_ratio"], "dur_top_ratio": durs["top_ratio"],
        "dur_top_case": durs["top_case"], "dur_base_runs": durs["base_runs"],
        "mttr_days": tau,
    }

    # 传感可信度：先判这一轮的 p 能不能用，再谈它涨了还是跌了。
    top_bucket = max(fl["buckets"].items(), key=lambda kv: kv[1])[0] if fl["buckets"] else ""
    trust, trust_why = sensor_trust(fl["rate"], partial, unopened, a.leftover,
                                    f_ready=fl["ready"], f_runs=fl["runs"],
                                    f_need=MIN_RUNS_FOR_F, f_top=top_bucket)
    row["sensor_trust"] = trust
    row["sensor_trust_why"] = trust_why

    prev = None
    trend = Path(a.trend)
    if trend.exists():
        lines = [ln for ln in trend.read_text(encoding="utf-8").splitlines() if ln.strip()]
        if lines:
            try:
                prev = json.loads(lines[-1])
            except json.JSONDecodeError:
                prev = None
    if not a.no_append:
        trend.parent.mkdir(parents=True, exist_ok=True)
        with trend.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    # 金字塔：底层应当多而快，顶层少而慢。倒过来就是"反馈慢、维护难"的前兆。
    shape = " / ".join(f"{k}={stat[k]['n']}" for k in ("contract", "generated", "product", "other")
                       if stat[k]["n"])
    msg = (f"QUALITY tests={total} pass={passed} fail={failed} skip={skipped} "
           f"rate={row['pass_rate']}% layers={shape} dur={row['duration_s']}s "
           f"defects_new={new_n} defects_open={open_n} reopened={re_n} "
           f"pages={pages} partial={partial} leftover={a.leftover}")
    if prev:
        # 时长差值必须带条件：整轮变慢（环境）时，+1327s 不是回归，是机器慢。
        # 不加这个标注，读的人只能自己猜，而人一定会猜成"变慢了"。
        dur_tag = "（环境漂移，不可比）" if durs["verdict"] == "env" else ""
        msg += (f" delta_pass={passed - prev.get('pass', 0):+d} "
                f"delta_dur={row['duration_s'] - prev.get('duration_s', 0.0):+.0f}s{dur_tag} "
                f"delta_rate={row['pass_rate'] - prev.get('pass_rate', 0.0):+.1f}pp")
    print(msg)

    # 状态向量：能算的给数，算不出的显式写 n/a 并说清"为什么算不出"。
    # 用 0 冒充"没有数据"是最坏的做法——0 会被读成"很健康"，而它其实只是没测。
    def _v(x, unit=""):
        return "n/a" if x is None else f"{x}{unit}"

    print(f"STATE p={row['pass_rate']}% cΔ=n/a d=n/a e=n/a τ={_v(tau, 'd')} "
          f"tfb={row['duration_s']}s f={row['flaky_rate']}%"
          + ("" if fl["ready"] else f"(n={fl['runs']}/{MIN_RUNS_FOR_F})"))
    if fl["epoch"]:
        print(f"STATE 判据段 epoch={fl['epoch'][:7]} 同段轮数={fl['runs']}（跨段不合并算 f）")
    # 归因：f 是个比例，比例不告诉人该动哪层。按失败形态分开数，才谈得上处置。
    if fl["ready"] and fl["flaky"]:
        fb_top = sorted(fl["buckets"].items(), key=lambda kv: (-kv[1], kv[0]))[:3]
        print("STATE f 归因 " + " ".join(f"{k}={v}" for k, v in fb_top)
              + f" → {BUCKET_OWNER.get(fb_top[0][0], BUCKET_OWNER[BUCKET_UNKNOWN])}")
        if fl["buckets"].get(BUCKET_UNKNOWN) and fl["legacy_runs"]:
            print(f"STATE_NOTE {fl['legacy_runs']}/{fl['runs']} 轮记录早于形态归因"
                  f"（0.1.40 起才存 buckets），这些轮次的失败只能记 unknown；"
                  f"滚动窗口淘汰它们之后归因才完整")
    print("STATE_MISSING cΔ d e（cΔ 无行级覆盖映射；d 无统一代码量口径；e 无线上缺陷信号）")
    # 时长：一个总量说不了"是谁慢的"。先分开整轮变慢（环境）和单点变慢（代码）。
    if durs["verdict"] == "no_base":
        print(f"STATE dur 中位={durs['median']}s 基线=n/a"
              f"（最近 {durs['legacy_runs']} 轮没有逐例时长，0.1.42 起才存）→ 本轮立基线")
    elif durs["verdict"] == "env":
        print(f"STATE dur 中位={durs['median']}s 基线轮数={durs['base_runs']} "
              f"×{durs['env_ratio']} 整轮变慢（环境）→ 本轮 dur 不进基线，p 的判据不受影响")
    elif durs["verdict"] == "fast":
        print(f"STATE dur 中位={durs['median']}s 基线轮数={durs['base_runs']} "
              f"×{durs['env_ratio']} 整轮变快（环境恢复或真变快，两轮一致才算新基线）")
    elif durs["verdict"] == "spike":
        print(f"STATE dur 中位={durs['median']}s 整轮×{durs['env_ratio']} "
              f"尖峰={_short_id(durs['top_case'])} ×{durs['top_ratio']}"
              f"（其余用例没变慢，是这一例自己的问题）")
    elif durs["verdict"] == "ok":
        print(f"STATE dur 中位={durs['median']}s 基线轮数={durs['base_runs']} "
              f"×{durs['env_ratio']} 与基线一致")
    # 能力线：不随现状漂的那条参考。近轮基线只认突变，"每轮慢一点"它永远看不见。
    if durs.get("anchor_ratio"):
        tag = "" if not durs.get("drift") else ("（已接受）" if durs.get("acked") else "（未接受）")
        print(f"ANCHOR 能力线 ×{durs['anchor_ratio']}（{durs['anchor_runs']} 轮历史最低值）{tag}")
    if durs.get("drift") and not durs.get("acked"):
        print(f"  → 没有突变，但已比这台机器最好时慢 ×{durs['anchor_ratio']}。"
              f"慢是会自己变成常态的，得有人决定：换条件 / 砍用例 / 明确接受"
              f"（`--accept-slow` 记下接受，倍数照打）")
    if trust:
        print("SENSOR trust=true")
    else:
        print(f"SENSOR trust=false reason={'；'.join(trust_why)}")
        print("  本轮 p 只能看「是否全绿」，不能当趋势基点、也不能用来证明改进"
              "（噪声大或覆盖有洞时，p 的涨跌解释不了原因）")
    if fl["flaky"]:
        detail = "、".join(f"{t.partition('::')[2] or t}[{fl['bucket_of'].get(t, '?')}]"
                          for t in fl["flaky"][:4])
        print(f"QUALITY_NOTE 不稳定用例 {len(fl['flaky'])} 条（近 {fl['runs']} 轮里既过又挂）："
              + detail + ("…" if len(fl["flaky"]) > 4 else ""))

    # 只看"该拦"的两种：契约层不该慢，产品层不该倒挂
    slow_contract = stat["contract"]["t"]
    if stat["contract"]["n"] and slow_contract > 30:
        print(f"QUALITY_NOTE contract layer took {slow_contract:.0f}s（契约要秒级，慢了就该拆）")
    if stat["product"]["n"] and stat["contract"]["n"] > stat["product"]["n"] * 3:
        print("QUALITY_NOTE 契约层用例数远超产品层：金字塔底部过重，产品行为可能没被真跑过")
    if failed:
        sev_txt = " ".join(f"{k}={sev_count[k]}" for k in ("blocker", "major", "minor", "unrated")
                           if sev_count.get(k))
        print(f"QUALITY_DEFECTS open={open_n} product={open_prod} infra={open_infra}"
              + (f" unclassified={open_unk}" if open_unk else "")
              + (f" | severity: {sev_txt}" if sev_txt else "")
              + f"（明细见 {Path(a.ledger).name}，复发 {re_n} 条最该先看）")
    if open_infra:
        print(f"QUALITY_NOTE {open_infra} 条未修缺陷属 test-infra（测试系统自身不稳，"
              f"不算产品缺陷）；new 里 product={new_prod}/{new_n}")
    if revs:
        print(f"LEDGER_RECLASSIFIED n={len(revs)}（按当前判据重判存量缺陷的归因，"
              f"原判定与依据留在 kind_rev 里；失败次数/时间/原话一字未动）")
        for r in revs:
            print(f"LEDGER_REV {r['id']} {r['from']}→{r['to']} {r['test']}（{r['basis']}）")
    for d in top_defects:
        if (d.get("severity") or SEV_UNRATED) == SEV_UNRATED:
            continue
        print(f"QUALITY_TOP {d['id']} {d['severity']} {d['test']}（{d.get('severity_reason', '')}）")
    if sev_count.get(SEV_UNRATED) and open_prod:
        print(f"QUALITY_NOTE {sev_count[SEV_UNRATED]} 条产品缺陷没有 severity："
              f"targets/{(a.target or '<n>')}.json 的 severity 段没覆盖到，先补规则再谈优先级")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())