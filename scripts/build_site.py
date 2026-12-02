#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把成果库快照渲染成一页静态看板（GitHub Pages 用，纯标准库、无第三方依赖）。

数据源只有 data/store-snapshot.json —— 也就是仓库里那份可 diff 的元数据，
不碰 db 二进制。这样 Pages 上看到的东西和 code review 看到的是同一份事实。

用法：
  python scripts/build_site.py                 # -> site/index.html
  python scripts/build_site.py --out site
"""

import argparse
import html
import json
import os
import re
import sys

REPO = "https://github.com/walkzzz/gui_probe"
PAGES = "https://walkzzz.github.io/gui_probe/"
DOC_BASE = REPO + "/blob/master/"


def esc(x):
    return html.escape("" if x is None else str(x))


def read_version(root):
    p = os.path.join(root, "moon.mod")
    try:
        with open(p, encoding="utf-8") as f:
            for line in f:
                m = re.match(r'\s*version\s*=\s*"([^"]+)"', line)
                if m:
                    return m.group(1)
    except OSError:
        pass
    return "unknown"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--out", default="site")
    args = ap.parse_args()

    snap_path = os.path.join(args.root, "data", "store-snapshot.json")
    if not os.path.exists(snap_path):
        print("GATE_FAIL site: 找不到 %s（先跑 scripts/export_store.py）" % snap_path)
        return 1
    with open(snap_path, encoding="utf-8") as f:
        snap = json.load(f)

    version = read_version(args.root)
    runs = snap.get("runs", [])
    gates = snap.get("gates", [])
    arts = snap.get("artifacts", [])

    by_run = {}
    for g in gates:
        by_run.setdefault(g["run_id"], []).append(g)

    latest = runs[-1] if runs else None
    latest_gates = by_run.get(latest["id"], []) if latest else []
    passed = sum(1 for g in latest_gates if g.get("passed"))

    # 门禁矩阵：最近 8 次 run，按门禁名对齐（缺的留空）
    recent = runs[-8:]
    names = []
    for r in reversed(recent):
        for g in by_run.get(r["id"], []):
            if g["name"] not in names:
                names.append(g["name"])

    def cell(run_id, name):
        for g in by_run.get(run_id, []):
            if g["name"] == name:
                return '<span class="ok">✓</span>' if g.get("passed") else '<span class="no">✗</span>'
        return '<span class="na">·</span>'

    matrix_rows = []
    for n in names:
        cells = "".join("<td>%s</td>" % cell(r["id"], n) for r in recent)
        matrix_rows.append("<tr><th>%s</th>%s</tr>" % (esc(n), cells))
    head_cells = "".join("<th>%s</th>" % esc(r["run_uid"].split("-")[0]) for r in recent)

    run_rows = []
    for r in reversed(runs[-20:]):
        ok = sum(1 for g in by_run.get(r["id"], []) if g.get("passed"))
        tot = len(by_run.get(r["id"], []))
        cls = "pass" if r.get("status") == "pass" else "fail"
        run_rows.append(
            "<tr><td class=\"mono\">%s</td><td class=\"%s\">%s</td><td>%s/%s</td><td>%s</td><td class=\"mono small\">%s</td></tr>"
            % (
                esc(r.get("run_uid")),
                cls,
                esc(r.get("status")),
                ok,
                tot,
                esc(r.get("summary")),
                esc((r.get("git_commit") or "")[:8]),
            )
        )

    art_rows = []
    for a in arts:
        if latest and a["run_id"] != latest["id"]:
            continue
        art_rows.append(
            "<tr><td>%s</td><td class=\"mono small\">%s</td><td>%s</td><td class=\"mono small\">%s</td></tr>"
            % (esc(a.get("kind")), esc(a.get("path")), esc(a.get("bytes")), esc((a.get("sha256") or "")[:12]))
        )

    status_text = "PASS" if (latest and latest.get("status") == "pass") else "FAIL"
    status_cls = "pass" if status_text == "PASS" else "fail"

    page = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>gui-probe 质量看板</title>
<style>
  :root {{ --bg:#0f1115; --card:#171a21; --line:#262b36; --fg:#e6e8ee; --dim:#9aa3b2;
           --ok:#3ddc97; --no:#ff6b6b; --accent:#7aa2ff; }}
  * {{ box-sizing: border-box; }}
  body {{ margin:0; background:var(--bg); color:var(--fg);
         font:15px/1.6 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif; }}
  .wrap {{ max-width:1080px; margin:0 auto; padding:40px 20px 64px; }}
  h1 {{ font-size:26px; margin:0 0 6px; letter-spacing:.4px; }}
  h2 {{ font-size:16px; margin:32px 0 10px; color:var(--dim); font-weight:600; }}
  .sub {{ color:var(--dim); font-size:13px; }}
  .kpis {{ display:grid; grid-template-columns:repeat(4,1fr); gap:12px; margin-top:24px; }}
  .kpi {{ background:var(--card); border:1px solid var(--line); border-radius:10px; padding:14px 16px; }}
  .kpi .k {{ font-size:12px; color:var(--dim); }}
  .kpi .v {{ font-size:22px; font-weight:650; margin-top:2px; }}
  .pass {{ color:var(--ok); }} .fail {{ color:var(--no); }}
  table {{ width:100%; border-collapse:collapse; background:var(--card);
           border:1px solid var(--line); border-radius:10px; overflow:hidden; }}
  .tw {{ overflow-x:auto; -webkit-overflow-scrolling:touch; border-radius:10px; }}
  th,td {{ padding:8px 10px; text-align:left; border-bottom:1px solid var(--line); font-size:13px; }}
  th {{ color:var(--dim); font-weight:600; }}
  tr:last-child td {{ border-bottom:none; }}
  td.ok,td.no,td.na {{ text-align:center; }}
  .ok {{ color:var(--ok); }} .no {{ color:var(--no); }} .na {{ color:#4a5160; }}
  .mono {{ font-family:ui-monospace,Consolas,monospace; }}
  .small {{ font-size:12px; color:var(--dim); }}
  a {{ color:var(--accent); text-decoration:none; }}
  a:hover {{ text-decoration:underline; }}
  .foot {{ margin-top:36px; color:var(--dim); font-size:12px; }}
  @media (max-width:720px) {{ .kpis {{ grid-template-columns:repeat(2,1fr); }} }}
</style>
</head>
<body>
<div class="wrap">
  <h1>gui-probe 质量看板</h1>
  <div class="sub">MoonBit 编排 + Rust UIA 桥 · 基准被测程序：Windows 记事本 ·
    版本 <b>{version}</b> · 数据导出于 {exported}</div>

  <div class="kpis">
    <div class="kpi"><div class="k">最近一次检查</div><div class="v {status_cls}">{status_text}</div></div>
    <div class="kpi"><div class="k">门禁通过</div><div class="v">{passed}/{gate_total}</div></div>
    <div class="kpi"><div class="k">历史运行</div><div class="v">{run_count}</div></div>
    <div class="kpi"><div class="k">证据条目</div><div class="v">{art_count}</div></div>
  </div>

  <h2>门禁矩阵（最近 {recent_n} 次）</h2>
  <div class="tw"><table>
    <tr><th>门禁</th>{head_cells}</tr>
    {matrix_rows}
  </table></div>

  <h2>运行记录</h2>
  <div class="tw"><table>
    <tr><th>run</th><th>状态</th><th>门禁</th><th>摘要</th><th>HEAD</th></tr>
    {run_rows}
  </table></div>

  <h2>最近一次运行的证据</h2>
  <div class="tw"><table>
    <tr><th>类型</th><th>路径</th><th>字节</th><th>sha256</th></tr>
    {art_rows}
  </table></div>

  <div class="foot">
    数据来自 <span class="mono">data/store-snapshot.json</span>（由 <span class="mono">scripts/export_store.py</span> 导出，
    CI 每次 push 重建本页）。db 本身不入库。<br>
    <a href="{repo}">仓库</a> ·
    <a href="{docs}docs/FAKE_BRIDGE.md">假桥设计</a> ·
    <a href="{docs}docs/SPRINT.md">Sprint</a> ·
    <a href="{docs}docs/DATASTORE.md">成果库</a> ·
    <a href="{repo}/actions">CI 运行历史</a>
  </div>
</div>
</body>
</html>
""".format(
        version=esc(version),
        exported=esc(snap.get("exported_at")),
        status_cls=status_cls,
        status_text=status_text,
        passed=passed,
        gate_total=len(latest_gates),
        run_count=len(runs),
        art_count=len(arts),
        recent_n=len(recent),
        head_cells=head_cells,
        matrix_rows="\n    ".join(matrix_rows),
        run_rows="\n    ".join(run_rows),
        art_rows="\n    ".join(art_rows) or '<tr><td colspan="4" class="na">无</td></tr>',
        repo=REPO,
        docs=DOC_BASE,
    )

    os.makedirs(args.out, exist_ok=True)
    out = os.path.join(args.out, "index.html")
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(page)
    # Pages 不做 Jekyll 处理
    with open(os.path.join(args.out, ".nojekyll"), "w", encoding="utf-8") as f:
        f.write("")
    print("SITE_OK %s (%d bytes)" % (out, os.path.getsize(out)))
    return 0


if __name__ == "__main__":
    sys.exit(main())

