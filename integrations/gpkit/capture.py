"""门禁用的采集入口：起实例 → 等控件树长好 → 快照 → 落状态文件 → 关实例。

为什么要有这一层：`desk-launch` 返回的是壳进程 pid，窗口可能还没长出子控件，
裸调 `desk-snap` 会抓到 `nodes=1`；而收尾必须按窗口标题找到真正持窗的进程。
这两件事都应该只有一份实现——就在 gpkit 里，pytest、Robot、门禁共用。

用法（scripts/integrations-accept.ps1 调用）：

  python -m gpkit.capture start --app notepad --tag capture
  python -m gpkit.capture stop  --state draft/integrations/notepad.state.json

start 末行固定为：
  OK pid=P nodes=N raw=<json> model=<txt> state=<json>
stop 末行固定为：
  OK closed killed=K
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .gp import Probe, ProbeError


def cmd_start(args) -> int:
    p = Probe(args.app, workdir=Path(args.workdir) if args.workdir else None, depth=args.depth)
    p.launch()  # launch 内部已等控件树长出来
    snap = p.snap(args.tag)
    state = Path(p.workdir) / f"{args.app}.state.json"
    state.write_text(
        json.dumps(
            {"app": args.app, "pid": p.pid, "title": p._title, "started": p._started},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    print(f"OK pid={p.pid} nodes={snap.nodes} raw={snap.raw} model={snap.model} state={state}")
    return 0


def cmd_stop(args) -> int:
    state = Path(args.state)
    if not state.exists():
        print(f"OK closed killed=0 (no state: {state})")
        return 0
    st = json.loads(state.read_text(encoding="utf-8"))
    p = Probe(st.get("app", "notepad"))
    p.pid = int(st.get("pid") or 0)
    p._title = st.get("title") or ""
    p._started = float(st.get("started") or 0)
    try:
        killed = p.close()
    except ProbeError as e:
        print(f"ERR close: {e}", file=sys.stderr)
        return 1
    state.unlink(missing_ok=True)
    print(f"OK closed killed={killed}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="gpkit.capture")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("start", help="起一个实例并快照")
    s.add_argument("--app", default="notepad", help="notepad / paint / path:<绝对路径>.exe")
    s.add_argument("--tag", default="capture")
    s.add_argument("--depth", type=int, default=6, help="控件树深度：桌面控件 6，WebView2 应用 14")
    s.add_argument("--workdir", default=None)
    s.set_defaults(func=cmd_start)

    t = sub.add_parser("stop", help="按状态文件收尾")
    t.add_argument("--state", required=True)
    t.set_defaults(func=cmd_stop)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
