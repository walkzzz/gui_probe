"""跑完之后算账：分层比例、通过率、缺陷台账、趋势。

这个工具只读已经产生的 JUnit/资产，不改任何测试行为，跑一次几百毫秒。
它回答三个问题，正好对应"度量"和"缺陷闭环"两件事：

1. 这次跑的各层比例对不对（金字塔是不是倒的）。
2. 这次失败的是新缺陷、老缺陷复发，还是老缺陷已修。
3. 跟上一轮比，通过率 / 时长 / 覆盖 / 残留 往哪走了。

末行固定：QUALITY tests=N pass=N fail=N layers=... defects_new=N defects_open=N
有失败时再加一行 QUALITY_DEFECTS open=N product=P infra=I [unclassified=U]
（infra 是测试系统自身不稳，不算产品缺陷；判不出来写 unclassified，不兜底 product）
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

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


def _short_id(tid: str) -> str:
    """`a.b.c::name` → `c::name`。台账存短名（人读得懂），f 统计存全名（不撞车）。"""
    cls, _, name = tid.partition("::")
    return f"{cls.split('.')[-1]}::{name}"


def classify_kind(test: str, message: str, flaky: set[str]) -> tuple[str, str]:
    """这条失败该记在产品头上，还是记在测试系统头上？

    判据只有两条，宁可漏判成 product 也不要漏判成 infra：
      1. 这条用例在近几轮里既过又挂（flaky）→ 同一个输入两种结果，先怪测试系统；
      2. 失败信息里出现基础设施特征（切页没切过去、定位不到节点、窗口丢了、超时）——
         这类失败在任何产品上都可能发生，说明不了产品坏了。
    其余一律算 product：把真缺陷误判成"工具问题"是最坏的假绿。
    """
    if _short_id(test) in {_short_id(x) for x in flaky}:
        return KIND_INFRA, "flaky：近几轮既过又挂"
    for m in INFRA_MARKERS:
        if m in message:
            return KIND_INFRA, f"失败信息命中基础设施特征「{m}」"
    return KIND_PRODUCT, "稳定复现，非基础设施特征"


def update_defects(cases: list[dict], ledger_path: Path, now: str,
                   flaky: set[str] | None = None) -> dict:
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
        if d.get("kind"):
            continue
        k, why = classify_kind(d.get("test", ""), d.get("signature", ""), flaky)
        if k == KIND_PRODUCT and not (d.get("kinds_seen") or []):
            d["kind"], d["kind_reason"] = KIND_UNKNOWN, "旧记录无 kind，且无 flaky 证据可判（可手工标 kind_locked）"
        else:
            d["kind"], d["kind_reason"] = k, why + "（回填）"

    ledger["defects"] = defects
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    ledger_path.write_text(json.dumps(ledger, ensure_ascii=False, indent=2), encoding="utf-8")
    return ledger


def _parse_ts(s: str) -> float | None:
    try:
        return time.mktime(time.strptime(s, "%Y-%m-%dT%H:%M:%S"))
    except (ValueError, TypeError):
        return None


def flaky_stats(cases: list[dict], hist_path: Path, now: str, window: int = 5) -> dict:
    """不稳定用例率 f：同一条用例在最近几轮里既通过又失败。

    这是"噪声"度量，不是"缺陷"度量。没有它，一次偶发点击失败会被记成一条新缺陷，
    台账越涨越吓人，而真正稳定的红灯反而没人看（信噪比定律）。

    逐用例结果必须落盘：只存汇总（通过率）就算不出 f —— 通过率从 100% 掉到 96%
    既可能是"4 条新缺陷"，也可能是"1 条 flaky 跑了 4 次"，两者处置完全不同。
    """
    hist: list[dict] = []
    if hist_path.exists():
        for ln in hist_path.read_text(encoding="utf-8").splitlines():
            if ln.strip():
                try:
                    hist.append(json.loads(ln))
                except json.JSONDecodeError:
                    pass
    cur = {f"{c['classname']}::{c['name']}": c["status"] for c in cases}
    hist.append({"ts": now, "results": cur})
    hist = hist[-window:]
    hist_path.parent.mkdir(parents=True, exist_ok=True)
    hist_path.write_text("\n".join(json.dumps(h, ensure_ascii=False) for h in hist) + "\n",
                         encoding="utf-8")

    ids: set[str] = set()
    for h in hist:
        ids |= set(h.get("results") or {})
    flaky = []
    for tid in sorted(ids):
        seen = {h["results"][tid] for h in hist if tid in (h.get("results") or {})}
        seen.discard("skip")
        if "pass" in seen and "fail" in seen:
            flaky.append(tid)
    return {"runs": len(hist), "cases": len(ids), "flaky": flaky,
            "rate": round(len(flaky) / len(ids) * 100, 1) if ids else 0.0}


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
    fl = flaky_stats(cases, Path(a.cases_history), now, a.flaky_window)
    ledger = update_defects(cases, Path(a.ledger), now, set(fl["flaky"]))
    open_def = [d for d in ledger["defects"].values() if d["status"] in ("open", "reopened")]
    open_n = len(open_def)
    open_prod = sum(1 for d in open_def if d.get("kind") == KIND_PRODUCT)
    open_infra = sum(1 for d in open_def if d.get("kind") == KIND_INFRA)
    open_unk = open_n - open_prod - open_infra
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

    row = {
        "ts": now, "tests": total, "pass": passed, "fail": failed, "skip": skipped,
        "duration_s": round(duration, 1),
        "layers": {k: {"n": v["n"], "pass": v["pass"], "fail": v["fail"]} for k, v in stat.items()},
        "pages": pages, "partial": partial, "unopened": unopened,
        "leftover": a.leftover, "defects_open": open_n, "defects_new": new_n,
        "defects_open_product": open_prod, "defects_open_infra": open_infra,
        "defects_open_unclassified": open_unk,
        "defects_new_product": new_prod,
        "reopened": re_n,
        "pass_rate": round(passed / total * 100, 1) if total else 0.0,
        "flaky_rate": fl["rate"], "flaky_cases": fl["flaky"], "flaky_runs": fl["runs"],
        "mttr_days": tau,
    }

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
        msg += (f" delta_pass={passed - prev.get('pass', 0):+d} "
                f"delta_dur={row['duration_s'] - prev.get('duration_s', 0.0):+.0f}s "
                f"delta_rate={row['pass_rate'] - prev.get('pass_rate', 0.0):+.1f}pp")
    print(msg)

    # 状态向量：能算的给数，算不出的显式写 n/a 并说清"为什么算不出"。
    # 用 0 冒充"没有数据"是最坏的做法——0 会被读成"很健康"，而它其实只是没测。
    def _v(x, unit=""):
        return "n/a" if x is None else f"{x}{unit}"

    print(f"STATE p={row['pass_rate']}% cΔ=n/a d=n/a e=n/a τ={_v(tau, 'd')} "
          f"tfb={row['duration_s']}s f={row['flaky_rate']}%")
    print("STATE_MISSING cΔ d e（cΔ 无行级覆盖映射；d 无统一代码量口径；e 无线上缺陷信号）")
    if fl["flaky"]:
        print(f"QUALITY_NOTE 不稳定用例 {len(fl['flaky'])} 条（近 {fl['runs']} 轮里既过又挂）："
              + "、".join(fl["flaky"][:4]) + ("…" if len(fl["flaky"]) > 4 else ""))

    # 只看"该拦"的两种：契约层不该慢，产品层不该倒挂
    slow_contract = stat["contract"]["t"]
    if stat["contract"]["n"] and slow_contract > 30:
        print(f"QUALITY_NOTE contract layer took {slow_contract:.0f}s（契约要秒级，慢了就该拆）")
    if stat["product"]["n"] and stat["contract"]["n"] > stat["product"]["n"] * 3:
        print("QUALITY_NOTE 契约层用例数远超产品层：金字塔底部过重，产品行为可能没被真跑过")
    if failed:
        print(f"QUALITY_DEFECTS open={open_n} product={open_prod} infra={open_infra}"
              + (f" unclassified={open_unk}" if open_unk else "")
              + f"（明细见 {Path(a.ledger).name}，复发 {re_n} 条最该先看）")
    if open_infra:
        print(f"QUALITY_NOTE {open_infra} 条未修缺陷属 test-infra（测试系统自身不稳，"
              f"不算产品缺陷）；new 里 product={new_prod}/{new_n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())