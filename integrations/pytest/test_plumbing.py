"""gpkit 自身的行为契约（纯 Python，不起实例，秒级跑完）。

这些用例的作用不是"覆盖率高"，而是给 GUI 用例立规矩：
- 没有 cli.exe 就直说，不要静默跳过；
- 命令行输出不可解析时抛 ProbeError，不要返回假数据；
- close() 在没 launch 过的情况下必须是安全的空操作（否则 teardown 会连环报错）。
"""
import pytest

from gpkit import gp


def test_model_nodes_parses_seven_fields():
    text = "\n".join([
        "model nodes=2",
        "e1|Button|Button|确定|Button|OK|10,20,30,40",
        "e2|Group|Pane|画布|MSPaintView||384,259,1536,907",
    ])
    nodes = gp.model_nodes(text)
    assert [n["id"] for n in nodes] == ["e1", "e2"]
    assert nodes[1]["bounds"] == (384, 259, 1536, 907)
    assert nodes[0]["auto"] == "OK"


def test_model_nodes_ignores_short_lines():
    assert gp.model_nodes("model nodes=1\n只有两段|缺字段") == []


def test_probe_reports_missing_cli(monkeypatch, tmp_path):
    monkeypatch.setattr(gp, "CLI", tmp_path / "nope.exe")
    with pytest.raises(gp.ProbeError) as exc:
        gp.Probe("notepad", workdir=tmp_path)
    assert "cli.exe" in str(exc.value)


def test_launch_wraps_unparsable_output(mocker, tmp_path):
    probe = gp.Probe("notepad", workdir=tmp_path)
    mocker.patch.object(probe, "_run", return_value="OK 但没有 pid")
    with pytest.raises(gp.ProbeError) as exc:
        probe.launch()
    assert "pid" in str(exc.value)


def test_diff_rejects_unknown_format(mocker, tmp_path):
    probe = gp.Probe("notepad", workdir=tmp_path)
    mocker.patch.object(probe, "_run", return_value="diff 乱码")
    snap = gp.Snap(0, tmp_path / "a.json", tmp_path / "a.txt", "")
    with pytest.raises(gp.ProbeError):
        probe.diff(snap, snap)


def test_close_without_launch_is_noop(tmp_path):
    probe = gp.Probe("notepad", workdir=tmp_path)
    assert probe.close() == 0
    assert probe.pid == 0
