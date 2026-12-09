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


def test_failure_bucket_names_who_must_act():
    """f 的归因桶：名字必须指向"该动哪层"。

    f 只报"20% 不稳"时，读的人还得自己翻日志才知道改哪儿。桶名如果说不出谁该动，
    分解就只是把一个问题拆成几个问题。
    """
    from tools.quality import (BUCKET_ASSERT, BUCKET_CLICK_MISS, BUCKET_INSTANCE,
                               BUCKET_NO_FRONT, BUCKET_NO_LAYER, BUCKET_NOT_CLOSED,
                               BUCKET_PAGE, BUCKET_TREE, failure_bucket)

    # 树塌：DOM 层整个没出来，连标签页都定位不到
    assert failure_bucket(
        "gpkit.gp.ProbeError: click_at 定位不到唯一控件 auto=rbtab-home name= class=: "
        "TAP verdict=ERR 定位不到唯一节点") == BUCKET_TREE
    assert failure_bucket(
        "AssertionError: ('无障碍树里没有 rb-body（UIA 已塌回壳体）', 'cur', 169)") == BUCKET_TREE

    # 窗口不在前台：front=False（第 7 位）
    assert failure_bucket(
        "AssertionError: ('捕捉栅格设置', 155, '开始', '开始', "
        "[(0, 10, 0, 1, 155, True, False, 1), (1, 0, 0, 1, 155, True, True, 0)])") == BUCKET_NO_FRONT

    # 点到了、树变了、签名没变 → 判据或 SUT
    assert failure_bucket(
        "AssertionError: ('捕捉栅格设置', 155, '开始', '开始', "
        "[(0, 10, 0, 1, 155, True, True, 0), (1, 0, 0, 1, 155, True, True, 0)])") == BUCKET_NO_LAYER

    # 点下去树里一动不动 → 定位
    assert failure_bucket(
        "AssertionError: ('绘制', 155, '开始', '开始', "
        "[(0, 0, 0, 0, 155, True, True, 0), (1, 0, 0, 0, 155, True, True, 0)])") == BUCKET_CLICK_MISS

    assert failure_bucket("AssertionError: ('面板没有收回去', '应用菜单', 155, 160)") == BUCKET_NOT_CLOSED
    assert failure_bucket("AssertionError: ('切页失败', 'rbtab-view', '视图', '开始')") == BUCKET_PAGE
    assert failure_bucket("AssertionError: cad 实例没有收尾") == BUCKET_INSTANCE
    # 剩下的普通断言失败默认算产品：把它归成"工具问题"是最坏的假绿
    assert failure_bucket("AssertionError: ('插入', ['圆弧'])") == BUCKET_ASSERT


def test_old_tries_tuple_without_front_still_buckets():
    """0.1.39 之前的账本只有 6 位元组，没有 front/blind——不能因此全判 unknown。"""
    from tools.quality import BUCKET_NO_LAYER, failure_bucket
    assert failure_bucket(
        "AssertionError: ('阵列 options', 155, '开始', '开始', [(0, 10, 0, 1, 155, True)])"
    ) == BUCKET_NO_LAYER


def test_tries_bucket_survives_pytest_truncation():
    """形态名由断言自己算好写进消息（`why=`），pytest 截断元组也读得到。

    0.1.40 实测：8 位元组被截成 `[(0, 0, 0, 1, 155, True, ...)]`，正则一个都匹配不上，
    明明"树动了、弹层没开"却只能记成 assert_other（= 产品的锅）。
    """
    from gpkit.page import tries_bucket
    from tools.quality import (BUCKET_CLICK_MISS, BUCKET_NO_FRONT, BUCKET_NO_LAYER,
                               BUCKET_UNKNOWN, failure_bucket)

    assert tries_bucket([(0, 0, 0, 1, 155, True, True, 0),
                         (1, 0, 0, 0, 155, True, True, 0)]) == BUCKET_NO_LAYER
    assert tries_bucket([(0, 0, 0, 0, 155, True, True, 0)]) == BUCKET_CLICK_MISS
    assert tries_bucket([(0, 10, 0, 1, 155, True, False, 1)]) == BUCKET_NO_FRONT
    assert tries_bucket([]) == BUCKET_UNKNOWN
    assert failure_bucket(
        "AssertionError: ('阵列 options', 'why=click_no_layer', 155, '开始', '开始', "
        "[(0, 0, 0, 1, 155, True, ...), (1, 0, 0, 0, 155, True, ...)])") == BUCKET_NO_LAYER


def test_flaky_stats_uses_the_latest_failure_shape(tmp_path):
    """归因取"这段里最近一次失败"的形态：第一次挂的原因可能已经修了。"""
    from tools.quality import BUCKET_CLICK_MISS, flaky_stats

    hist = tmp_path / "runs.jsonl"

    def case(status, msg=""):
        return [{"suite": "s", "layer": "product", "classname": "c", "name": "x",
                 "time": 1.0, "status": status, "message": msg}]

    flaky_stats(case("fail", "定位不到唯一控件"), hist, "t1", 5, "E")
    flaky_stats(case("pass"), hist, "t2", 5, "E")
    flaky_stats(case("fail", "AssertionError: ('a', 1, 'b', 'b', "
                               "[(0, 0, 0, 0, 155, True, True, 0)])"), hist, "t3", 5, "E")
    fl = flaky_stats(case("pass"), hist, "t4", 5, "E")
    assert fl["flaky"] == ["c::x"]
    assert fl["bucket_of"]["c::x"] == BUCKET_CLICK_MISS
    assert fl["buckets"] == {BUCKET_CLICK_MISS: 1}

def test_dur_stats_separates_env_slowdown_from_code_slowdown():
    """整轮 ×3 是环境，单例 ×4 是代码——两者的处置相反，不能都叫"变慢了"。

    0.1.41 实测：29 条全过，1944s，上一版 617s。逐例比值中位数 3.6、极差 1.88，
    每一例都慢差不多的倍数 → 环境。要是只有一例慢 40 秒，中位数几乎不动，那才是代码。
    """
    from tools.quality import dur_stats

    base = {f"c::case{i}": 20.0 + i for i in range(10)}

    env = dur_stats({k: round(v * 3.6, 1) for k, v in base.items()},
                    [{"case_times": base}])
    assert env["verdict"] == "env"
    assert 3.5 <= env["env_ratio"] <= 3.7
    assert env["top_case"] == ""            # 整轮慢时不指认任何一例

    spike_ct = dict(base)
    spike_ct["c::case3"] = 400.0
    spike = dur_stats(spike_ct, [{"case_times": base}])
    assert spike["verdict"] == "spike"
    assert spike["top_case"] == "c::case3"
    assert spike["top_ratio"] >= 3.0


def test_dur_stats_without_baseline_says_no_base_not_ok():
    """没有基线要给 no_base，不能给 0 或 ok——"没比过"不等于"没变慢"。"""
    from tools.quality import dur_stats

    d = dur_stats({"c::a": 40.0}, [{"results": {}}, {"results": {}}])
    assert d["verdict"] == "no_base"
    assert d["env_ratio"] is None and d["top_ratio"] is None
    assert d["legacy_runs"] == 2
    assert dur_stats({}, [])["verdict"] == "none"


def test_dur_stats_uses_median_of_case_ratios_not_total():
    """用例数变了也不能靠总量比：多一条快用例会把总时长压低，看着像"变快了"。"""
    from tools.quality import dur_stats

    base = {"c::slow": 100.0, "c::fast": 4.0}
    cur = {"c::slow": 100.0, "c::fast": 4.0,
           "c::new1": 1.0, "c::new2": 1.0, "c::new3": 1.0}   # 总量几乎不变
    d = dur_stats(cur, [{"case_times": base}])
    assert d["verdict"] == "ok"
    assert d["env_ratio"] == 1.0            # 只算两边都有的用例


def test_case_runs_ledger_records_case_times(tmp_path):
    """逐例时长必须落账，否则下一轮没有基线，dur 永远停在 no_base。"""
    from tools.quality import flaky_stats

    hist = tmp_path / "runs.jsonl"
    cases = [{"suite": "s", "layer": "product", "classname": "c", "name": "x",
              "time": 12.34, "status": "pass", "message": ""}]
    fl = flaky_stats(cases, hist, "t1", 5, "E", case_times={"c::x": 12.34})
    assert fl["dur"]["verdict"] == "no_base"
    line = hist.read_text(encoding="utf-8").strip().splitlines()[-1]
    import json as _json
    row = _json.loads(line)
    assert row["case_times"] == {"c::x": 12.3}
    assert row["dur"]["median"] == 12.3


def _series(scale, n=6, base=20.0):
    return {f"c::case{i}": round((base + i) * scale, 1) for i in range(n)}


def test_dur_anchor_catches_creep_that_trailing_baseline_misses():
    """每轮慢 10%：近轮基线跟着走，永远 ok；能力线不跟，迟早报警。

    这是 0.1.42 漏掉的形态。基线取"最近 3 轮"，环境每轮退一点，每轮都在 ×2 带内，
    一年慢三倍也一路 ok——基线跟着现状漂，漂到最后就是"现在这样也行"。
    """
    from tools.quality import dur_stats

    hist = [{"case_times": _series(1.0)}, {"case_times": _series(1.1)},
            {"case_times": _series(1.2)}, {"case_times": _series(1.3)}]
    d = dur_stats(_series(1.6), hist)
    assert d["verdict"] == "ok"                 # 和最近几轮比，确实没突变
    assert d["env_ratio"] < 2.0
    assert d["anchor_ratio"] == 1.6             # 和"这台机器最好时"比，慢了 60%
    assert d["drift"] is True
    assert d["acked"] is False


def test_dur_anchor_needs_two_rounds_and_ignores_one_lucky_round():
    """一轮历史谈不上能力线；但两轮里有一次特别快，线就该按快的那次算。"""
    from tools.quality import dur_stats

    assert dur_stats(_series(1.0), [{"case_times": _series(1.0)}])["anchor_ratio"] is None

    hist = [{"case_times": _series(1.6)}, {"case_times": _series(1.0)}]
    d = dur_stats(_series(1.55), hist)
    assert d["anchor_ratio"] == 1.55            # 按 min（1.0 那轮），不是按均值


def test_accept_slow_is_an_explicit_action_not_amnesia():
    """接受过的慢不再重复喊，但倍数照打——接受不是遗忘。"""
    from tools.quality import dur_stats

    hist = [{"case_times": _series(1.0)}, {"case_times": _series(1.3)}]
    cur = _series(1.6)
    plain = dur_stats(cur, hist)
    acked = dur_stats(cur, hist, ack_ratio=1.6)
    assert plain["drift"] is True and plain["acked"] is False
    assert acked["drift"] is True and acked["acked"] is True
    assert acked["anchor_ratio"] == plain["anchor_ratio"]   # 数字不变，只是不再喊


def test_anchor_does_not_rescue_data_never_recorded(tmp_path):
    """账本里没有逐例时长的轮次补不回来：能力线只能从有记录那天起算。"""
    from tools.quality import dur_stats

    hist = [{"results": {}}, {"results": {}}]      # 老账本：有结果、没时长
    d = dur_stats(_series(1.0), hist)
    assert d["anchor_ratio"] is None
    assert d["anchor_runs"] == 0
    assert d["verdict"] == "no_base"
