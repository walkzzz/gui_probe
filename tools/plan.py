"""从真实控件树推理出测试计划，并落成 pytest / Robot 脚本骨架。

输入是 cli 的 desk-snap 产物（raw.json + model.txt），输出：
  - plan.md   人读：控件清单、可测点、建议用例、覆盖缺口
  - plan.json 机器读：可测点数组（kind/action/expect/priority/confidence）
  - 可选 --emit-pytest / --emit-robot 生成可直接跑的骨架

推理只依据控件树本身，不臆造控件：拿不到 automation_id 的点会被标成脆弱定位。
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from collections import Counter
from pathlib import Path

INTERACTIVE_TYPES = {
    "Button", "MenuItem", "TabItem", "ListItem", "CheckBox", "RadioButton",
    "ComboBox", "Edit", "Document", "Slider", "TreeItem", "SplitButton", "Hyperlink",
}


def walk(node: dict, depth: int = 0):
    yield node, depth
    for child in node.get("children") or []:
        yield from walk(child, depth + 1)


def parse_model(text: str) -> dict[str, dict]:
    out = {}
    for line in text.splitlines():
        p = line.split("|")
        if len(p) < 7:
            continue
        bounds = p[6].split(",")
        if len(bounds) != 4:
            continue
        out[p[0]] = {
            "role": p[1],
            "type": p[2],
            "name": p[3],
            "class": p[4],
            "auto": p[5],
            "bounds": tuple(int(x) for x in bounds),
        }
    return out


def area(b) -> int:
    return max(0, b[2] - b[0]) * max(0, b[3] - b[1])


def build_points(app: str, nodes: list[dict], roles: dict[str, dict]) -> list[dict]:
    points: list[dict] = []
    name_key = Counter((n["name"], n["control_type"]) for n in nodes if n.get("name"))
    auto_key = Counter(n["automation_id"] for n in nodes if n.get("automation_id"))

    def locator(n: dict) -> tuple[str, str, str, str]:
        """返回 (kind, value, confidence, why)。"""
        auto = n.get("automation_id") or ""
        if auto and auto_key[auto] == 1:
            return "automation_id", auto, "high", "automation_id 唯一"
        name = n.get("name") or ""
        if name and name_key[(name, n["control_type"])] == 1:
            return "name", name, "medium", "按 name 唯一，改文案会失效"
        if auto:
            return "automation_id", auto, "medium", f"automation_id 重复 {auto_key[auto]} 次"
        return "control_type", n["control_type"], "low", "只能按类型命中首个，最脆弱"

    for n in nodes:
        rid = n["id"]
        r = roles.get(rid, {})
        role = r.get("role", "?")
        ctype = n["control_type"]
        auto = n.get("automation_id") or ""
        name = n.get("name") or ""
        depth = n["depth"]
        kids = len(n.get("children") or [])

        # 编辑区：写入 → 读回
        if role == "edit" or ctype == "Document":
            points.append({
                "id": rid, "ctype": ctype, "kind": "text", "priority": "P0",
                "target": {"kind": "control_type", "value": "Document", "confidence": "high"},
                "action": "type_text", "text": f"gp-{app}-{rid}",
                "expect": "value_contains:gp-" + app + "-" + rid,
                "why": "编辑区是写入类断言的主目标",
            })
            continue

        # 分组/容器：存在性 + 子节点数量
        if kids > 0 and ctype in ("Group", "Pane", "TabItem"):
            kind, value, conf, why = locator(n)
            points.append({
                "id": rid, "ctype": ctype, "kind": "group", "priority": "P1" if conf == "high" else "P2",
                "target": {"kind": kind, "value": value, "confidence": conf},
                "action": "assert_exists", "expect": f"children>={min(kids, 1)}",
                "why": f"容器含 {kids} 个子节点，{why}",
            })
            if role == "click":
                points.append({
                    "id": rid, "ctype": ctype, "kind": "click", "priority": "P1",
                    "target": {"kind": kind, "value": value, "confidence": conf},
                    "action": "click", "expect": "diff.added+removed+changed>=1",
                    "why": "可点击容器，点击后应看到结构变化",
                })
            continue

        if role == "click" or ctype in INTERACTIVE_TYPES:
            kind, value, conf, why = locator(n)
            points.append({
                "id": rid, "ctype": ctype, "kind": "click",
                "priority": "P0" if conf == "high" and depth <= 3 else ("P1" if conf != "low" else "P2"),
                "target": {"kind": kind, "value": value, "confidence": conf},
                "action": "click", "expect": "diff.added+removed+changed>=1",
                "why": why,
            })
        elif role == "text" and name:
            points.append({
                "id": rid, "ctype": ctype, "kind": "text_assert", "priority": "P2",
                "target": {"kind": "name", "value": name, "confidence": "medium"},
                "action": "assert_exists", "expect": "exists",
                "why": "静态文本，适合做界面完整性断言",
            })
    return points


def gaps(nodes: list[dict], points: list[dict]) -> list[str]:
    out = []
    off = [n for n in nodes if n.get("offscreen")]
    if off:
        out.append(f"有 {len(off)} 个节点 offscreen，截图校验覆盖不到")
    noauto = [n for n in nodes if (n.get("name") or n["control_type"]) and not (n.get("automation_id") or "")]
    if noauto:
        out.append(f"有 {len(noauto)} 个节点没有 automation_id，只能按 name/type 定位")
    low = [p for p in points if p["target"]["confidence"] == "low"]
    if low:
        out.append(f"有 {len(low)} 个可测点定位脆弱（置信度 low）")
    unnamed = [n for n in nodes if n["control_type"] in INTERACTIVE_TYPES and not (n.get("name") or "")]
    if unnamed:
        out.append(f"有 {len(unnamed)} 个交互控件没有可读名字，用例只能靠 id/类型")
    if not out:
        out.append("未发现结构性缺口")
    return out


def render_md(app: str, nodes: list[dict], points: list[dict], gap_list: list[str], shot_line: str) -> str:
    lines = [f"# {app} 测试计划（自动推理）", ""]
    lines.append(f"- 控件总数：{len(nodes)}")
    lines.append(f"- 可测点：{len(points)}（P0 {sum(1 for p in points if p['priority']=='P0')} / "
                 f"P1 {sum(1 for p in points if p['priority']=='P1')} / P2 {sum(1 for p in points if p['priority']=='P2')}）")
    lines.append(f"- 截图交叉校验：{shot_line or '未提供'}")
    lines += ["", "## 控件清单", "", "| id | 角色 | 类型 | 名称 | automation_id | 框 |", "|---|---|---|---|---|---|"]
    for n in sorted(nodes, key=lambda x: (x["depth"], x["id"])):
        b = n.get("bounds") or [0, 0, 0, 0]
        lines.append(f"| {n['id']} | {n.get('role','?')} | {n['control_type']} | {n.get('name','')} | "
                     f"{n.get('automation_id','')} | {b[0]},{b[1]},{b[2]-b[0]}x{b[3]-b[1]} |")
    lines += ["", "## 建议用例", "", "| 优先级 | 目标 | 动作 | 断言 | 定位 |", "|---|---|---|---|---|"]
    for p in sorted(points, key=lambda x: (x["priority"], x["id"])):
        lines.append(f"| {p['priority']} | {p['id']} {p['kind']} | {p['action']} | {p['expect']} | "
                     f"{p['target']['kind']}={p['target']['value']} ({p['target']['confidence']}) |")
    lines += ["", "## 覆盖缺口", ""]
    lines += [f"- {g}" for g in gap_list]
    lines += ["", "## 说明", "",
              "- 用例断言一律走“结构变化”或“读回值”，不做像素比对，避免换肤即挂。",
              "- 置信度 low 的点只做存在性断言，不当作主链路证据。", ""]
    return "\n".join(lines)


# 只生成"点了安全、且有 Invoke 能力"的控件：
# 菜单项（MenuItem）在很多应用里没有 InvokePattern，点了不生效；
# 关闭/最小化会直接把 SUT 弄没，测试里不能点。
CLICKABLE_TYPES = {"Button", "TabItem", "CheckBox", "RadioButton", "SplitButton"}
# 关闭/最小化会直接把 SUT 弄没；账号/设置类入口会弹系统对话框（甚至拉出 Windows 安全中心
# 的凭据弹窗），弹窗会挡住后续用例的窗口绑定——这些一律不进自动用例。
DESTRUCTIVE = {
    "CloseButton", "关闭", "最小化", "最大化", "Minimize", "Maximize",
    "AvatarButton", "SettingsButton", "FREButton", "SignInButton", "AccountButton",
    "用户头像", "设置", "登录",
}


def executable(p: dict) -> bool:
    """能生成"动作型"用例的点：必须是真验证过、且动作安全的。"""
    if p.get("verified") is not True:
        return False
    if p["kind"] == "text":
        return p.get("ctype") in ("Document", "Edit")
    if p["kind"] == "click":
        return (p.get("ctype") in CLICKABLE_TYPES
                and p["target"]["kind"] == "automation_id"
                and p["target"]["value"] not in DESTRUCTIVE
                and p.get("name") not in DESTRUCTIVE)
    return False


def inventory(points: list[dict]) -> list[dict]:
    """Inventory 只断言"定位得到"，不做动作，所以允许 name 定位。"""
    ok = [p for p in points if p.get("verified") is True]
    if ok:
        return [p for p in ok if p["target"]["kind"] in ("automation_id", "name")][:20]
    return [p for p in points if p["target"]["confidence"] == "high"
            and p["target"]["kind"] == "automation_id"
            and p.get("ctype") in INTERACTIVE_TYPES | {"Document"}][:20]


def locate_hits(pid: int, auto: str, name: str, ctype: str) -> int:
    cli = Path(__file__).resolve().parents[1] / "_build/native/debug/build/cli/cli.exe"
    r = subprocess.run([str(cli), "desk-locate", str(pid), auto, name, ctype],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    m = re.search(r"hits=(\d+)", (r.stdout or "") + (r.stderr or ""))
    return int(m.group(1)) if m else 0


def verify(points: list[dict], pid: int) -> None:
    """在真实例上逐个试定位：先 automation_id，再 name，最后 control_type。

    验证不过的点不生成用例——生成一堆必挂的"假用例"没有意义。
    """
    for p in points:
        if p["kind"] not in ("click", "text", "group"):
            p["verified"] = False
            continue
        cands = []
        if p["target"]["kind"] == "automation_id":
            cands.append(("automation_id", p["target"]["value"]))
        if p.get("name"):
            cands.append(("name", p["name"]))
        cands.append(("control_type", p["ctype"]))
        for kind, value in cands:
            auto, name, ct = (value, "", "") if kind == "automation_id" else \
                             (("", value, "") if kind == "name" else ("", "", value))
            h = locate_hits(pid, auto, name, ct)
            if h == 1:
                p["target"] = {"kind": kind, "value": value, "confidence": "high"}
                p["verified"] = True
                break
            if h > 1:
                p["verified"] = False
                break
        p.setdefault("verified", False)


def emit_pytest(app: str, points: list[dict]) -> str:
    body = [f'"""由 tools/plan.py 生成的 {app} 用例骨架（勿手改，改规则改 plan.py）。"""',
            "import sys", "from pathlib import Path", "",
            'sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "integrations"))',
            "", "import pytest", "from gpkit.gp import Probe", "", f'APP = "{app}"', "",
            "@pytest.fixture", "def probe():",
            "    p = Probe(APP)", "    p.launch()", "    try:",
            "        yield p", "    finally:",
            "        p.close()", "",
            "INVENTORY = " + json.dumps([{"value": x["target"]["value"], "kind": x["target"]["kind"]}
                                          for x in inventory(points)], ensure_ascii=False, indent=4), "",
            "",
            "def test_inventory(probe):",
            "    kw = {'automation_id': 'auto', 'name': 'name', 'control_type': 'control_type'}",
            "    missing = []",
            "    for loc in INVENTORY:",
            "        if probe.locate_count(**{kw[loc['kind']]: loc['value']}) < 1:",
            "            missing.append(loc)",
            "    # 允许少量状态相关控件（如只在某标签页出现的按钮）暂时不在：",
            "    # 但超过 20% 就说明窗口结构真的变了，判红。",
            "    assert len(missing) <= max(1, len(INVENTORY) // 5), missing", ""]
    for p in [x for x in points if executable(x)]:
        fn = f"test_{p['kind']}_{p['id']}"
        body.append(f"def {fn}(probe):")
        kind, value = p["target"]["kind"], p["target"]["value"]
        arg = {"automation_id": "auto", "name": "name", "control_type": "control_type"}[kind]
        body.append(f'    if probe.locate_count({arg}="{value}") != 1:')
        body.append('        pytest.skip("状态相关控件，当前实例不存在")')
        if p["kind"] == "click":
            body += ["    before = probe.snap('before')",
                     f'    d = probe.click_verified(before, {arg}="{value}")',
                     '    assert d["added"] + d["removed"] + d["changed"] >= 1, d', ""]
        else:
            body += [f'    probe.type_text("{p["text"]}")',
                     f'    assert probe.snap("after").text.count("{p["text"]}") >= 1', ""]
    return "\n".join(body)


def emit_robot(app: str, points: list[dict]) -> str:
    body = ["*** Settings ***", "Library    ../robot/GpProbeLibrary.py", "Suite Teardown    Close App", "",
            "*** Test Cases ***"]
    inv = inventory(points)
    if inv:
        body += ["主要控件都能定位", f"    Launch App    {app}", "    FOR    ${v}    IN    " +
                 "    ".join(x["target"]["value"] for x in inv),
                 "        Skip If Missing    automation_id=${v}", "        Locate Should Hit    automation_id=${v}",
                 "    END", ""]
    for p in [x for x in points if executable(x)]:
        title = f"{app} {p['kind']} {p['id']}"
        body.append(title)
        body.append(f"    Launch App    {app}")
        kw = {"automation_id": "automation_id", "name": "name", "control_type": "control_type"}[p["target"]["kind"]]
        body.append(f"    Skip If Missing    {kw}={p['target']['value']}")
        body.append(f"    Locate Should Hit    {kw}={p['target']['value']}")
        if p["kind"] == "click":
            body += ["    Capture Model", f"    Click Control    {kw}={p['target']['value']}", "    Click Should Change Model", ""]
        else:
            body += [f"    Type Text    {p['text']}", ""]
    return "\n".join(body)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--app", required=True)
    ap.add_argument("--out-md", required=True)
    ap.add_argument("--out-json", required=True)
    ap.add_argument("--shot-line", default="")
    ap.add_argument("--pid", type=int, default=0, help="给了就在这个实例上验证定位")
    ap.add_argument("--emit-pytest", default="")
    ap.add_argument("--emit-robot", default="")
    a = ap.parse_args()

    raw = json.loads(Path(a.snapshot).read_text(encoding="utf-8"))
    roles = parse_model(Path(a.model).read_text(encoding="utf-8"))
    nodes = []
    for n, d in walk(raw["root"]):
        n["depth"] = d
        n["role"] = roles.get(n["id"], {}).get("role", "?")
        nodes.append(n)

    points = build_points(a.app, nodes, roles)
    by_id = {n["id"]: n for n in nodes}
    for pt in points:
        pt["name"] = by_id[pt["id"]].get("name") or ""
    if a.pid:
        verify(points, a.pid)
    gap_list = gaps(nodes, points)

    Path(a.out_md).write_text(render_md(a.app, nodes, points, gap_list, a.shot_line), encoding="utf-8")
    Path(a.out_json).write_text(json.dumps({"app": a.app, "nodes": len(nodes), "points": points,
                                            "gaps": gap_list}, ensure_ascii=False, indent=2), encoding="utf-8")
    if a.emit_pytest:
        Path(a.emit_pytest).write_text(emit_pytest(a.app, points), encoding="utf-8")
    if a.emit_robot:
        Path(a.emit_robot).write_text(emit_robot(a.app, points), encoding="utf-8")

    print(f"PLAN app={a.app} nodes={len(nodes)} points={len(points)} gaps={len(gap_list)} "
          f"p0={sum(1 for p in points if p['priority']=='P0')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
