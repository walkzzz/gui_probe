"""度量的三条口径：分层、缺陷指纹、状态迁移。

这三件事决定"趋势"能不能读：分层错了看不出金字塔倒挂；指纹不归一，同一个缺陷
每轮都变成"新缺陷"；状态迁移错了，复发（fixed 之后又红）会被当成普通失败吞掉。
纯函数，不跑实例。
"""
import sys
from pathlib import Path

import pytest

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "integrations" / "gpkit").is_dir())
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.quality import fingerprint, layer_of, norm_msg, parse_junit, update_defects  # noqa: E402


def test_layers_are_by_cost_not_by_folder_name():
    assert layer_of("integrations.pytest.test_page_facts") == "contract"
    assert layer_of("integrations.generated.test_cad") == "generated"
    assert layer_of("integrations.products.cad.test_cad_pages") == "product"
    assert layer_of("moonbit.something") == "other"


def test_norm_msg_swallows_numbers_pids_and_whitespace():
    a = norm_msg("子面板没打开 节点 156→161 耗时 3.4s pid=28520")
    b = norm_msg("子面板没打开 节点 155→164 耗时 2.9s pid=17492")
    assert a == b                                    # 同因同形 → 同一个指纹
    assert norm_msg("点完没到目标页：期望「输出」实际「管理」").startswith("点完没到目标页")


def test_same_failure_same_fingerprint():
    fp1 = fingerprint("integrations.products.cad.test_cad_pages", "test_sub_panel_opens[绘制]",
                      "定位不到唯一控件 nodes=161 pid=28520")
    fp2 = fingerprint("integrations.products.cad.test_cad_pages", "test_sub_panel_opens[绘制]",
                      "定位不到唯一控件 nodes=164 pid=17492")
    assert fp1 == fp2 and len(fp1) == 12


def test_defect_goes_open_then_fixed_then_reopened(tmp_path):
    ledger = tmp_path / "defects.json"

    def case(status, msg="定位不到唯一控件 nodes=161"):
        return [{"suite": "s", "layer": "product", "classname": "integrations.products.cad.test_x",
                 "name": "test_a", "time": 1.0, "status": status, "message": msg}]

    update_defects(case("fail"), ledger, "2026-12-07T10:00:00")
    import json
    d = list(json.loads(ledger.read_text(encoding="utf-8"))["defects"].values())[0]
    assert d["status"] == "open" and d["runs_failed"] == 1

    update_defects(case("pass"), ledger, "2026-12-07T11:00:00")
    d = list(json.loads(ledger.read_text(encoding="utf-8"))["defects"].values())[0]
    assert d["status"] == "fixed" and d.get("fixed_at")

    update_defects(case("fail"), ledger, "2026-12-07T12:00:00")
    d = list(json.loads(ledger.read_text(encoding="utf-8"))["defects"].values())[0]
    assert d["status"] == "reopened" and d["runs_failed"] == 2   # 复发要单独认出来


def test_a_clean_run_does_not_invent_defects(tmp_path):
    ledger = tmp_path / "defects.json"
    cases = [{"suite": "s", "layer": "product", "classname": "integrations.products.cad.test_x",
              "name": "test_a", "time": 1.0, "status": "pass", "message": ""}]
    update_defects(cases, ledger, "2026-12-07T10:00:00")
    import json
    assert json.loads(ledger.read_text(encoding="utf-8"))["defects"] == {}


def test_junit_parse_reads_failure_message(tmp_path):
    xml = tmp_path / "r.xml"
    xml.write_text(
        '<testsuites><testsuite>'
        '<testcase classname="integrations.pytest.test_a" name="test_ok" time="0.1"/>'
        '<testcase classname="integrations.products.cad.test_p" name="test_bad" time="2.5">'
        '<failure message="定位不到唯一控件">traceback…</failure></testcase>'
        '</testsuite></testsuites>', encoding="utf-8")
    rows = parse_junit(xml)
    assert [(r["layer"], r["status"]) for r in rows] == [("contract", "pass"), ("product", "fail")]
    assert rows[1]["message"] == "定位不到唯一控件"