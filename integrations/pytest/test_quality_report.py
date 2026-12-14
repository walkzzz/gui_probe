"""质量报告这条"打印链"的端到端回归（无 GUI，秒级）。

为什么要它：0.1.53 在本地复算时崩了——
`AttributeError: 'tuple' object has no attribute 'get'`。
原因是同一个变量名 `top` 在一处表示"f 的形态前三"，在另一处表示"最该先看的三条缺陷"，
而前一处只在 **f 刚好 ready 且非零** 时才赋值。也就是说：这条打印路径
在真机上从来没被执行过，第一次走到就崩。

教训不是"改个变量名"，而是：**报告生成路径也必须被真跑一次**。
所以这里造一份最小账本（3 轮同一判据段、一条用例既过又挂），
让 f 进入 ready 且非零，把整条链跑到底，断言退出码为 0。
"""
import io
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

import quality  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
TID = "test_demo.TestDemo::test_flaps"


def _junit(tmp: Path) -> Path:
    p = tmp / "demo.xml"
    p.write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<testsuites><testsuite name="pytest" tests="1" failures="1" errors="0" time="1.0">'
        f'<testcase classname="test_demo.TestDemo" name="test_flaps" time="1.0">'
        '<failure message="AssertionError: 4 != 29">boom</failure>'
        '</testcase></testsuite></testsuites>\n',
        encoding="utf-8")
    return p


def _history(tmp: Path, epoch: str, rounds: int) -> Path:
    """同一判据段的若干轮历史：这一条既过又挂，另一条一直过（分母不为 0）。"""
    h = tmp / "case-runs.jsonl"
    lines = []
    for i in range(rounds):
        lines.append(json.dumps({
            "ts": f"2026-12-1{i}T00:00:00Z",
            "results": {TID: ("fail" if i % 2 == 0 else "pass"),
                        "test_demo.TestDemo::test_steady": "pass"},
            "buckets": {TID: "assert_other"} if i % 2 == 0 else {},
            "epoch": epoch,
            "case_times": {},
        }, ensure_ascii=False))
    h.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return h


def test_report_path_survives_when_f_is_ready_and_nonzero(tmp_path, monkeypatch):
    junit = _junit(tmp_path)
    epoch = quality.gate_epoch(ROOT)          # 与 quality 自己算的必须是同一段
    hist = _history(tmp_path, epoch, rounds=2)   # + 本轮 = 3 轮，正好到 MIN_RUNS_FOR_F
    argv = ["quality.py", "--junit", str(junit), "--no-append",
            "--trend", str(tmp_path / "trend.jsonl"),
            "--ledger", str(tmp_path / "defects.json"),
            "--cases-history", str(hist),
            "--anchor-ack", str(tmp_path / "ack.json")]
    monkeypatch.setattr(sys, "argv", argv)

    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = quality.main()                   # 崩在这里就是这个测试要拦的
    out = buf.getvalue()

    assert rc == 0, out
    assert "STATE f 归因" in out, out        # 这条只在 f ready 且非零时出现
    assert "assert_other=1" in out, out
    assert "QUALITY tests=1 pass=0 fail=1" in out, out