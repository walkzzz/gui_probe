"""页面事实的契约（纯函数，秒级）：采集、生成、断言三处共用同一份解析。

这几条守的是"边界事实只解析一次"：只要 `gpkit.page` 的口径变了，
必须在这里先红，而不是等跑完十几分钟的产品回归才发现"页采对了、套件认不出"。
"""
from gpkit.page import (body_of, denied, model_nodes, signature, slugify, unique_named,
                        unopened_bucket)

MODEL = "\n".join([
    "model nodes=4",
    "e1|Group|Pane|开始|rb-body||0,0,100,20",
    "e2|Button|Button|圆|rb-lg||10,20,30,40",
    "e3|Button|Button|捕捉栅格设置|sb-arrow||10,50,30,70",
    "e4|Button|Button|圆|rb-lg||10,80,30,100",
])


def test_body_of_uses_profile_column():
    assert body_of(MODEL, {"class": "rb-body"}) == "开始"
    assert body_of(MODEL, {"auto": "rb-body"}) == ""      # 这一行 auto 列是空的
    assert body_of(MODEL, {}) == ""


def test_signature_ignores_coordinates_and_labels():
    """签名只认结构（类型 + 稳定标识），坐标和文案不该改它。

    这是有意的：窗口尺寸抖动、同一按钮换了文案，都不该被当成"新页面"。
    真正换页面时结构会变——多/少一批控件，或同一控件的稳定标识变掉。
    """
    assert signature(MODEL) == signature(MODEL.replace("10,20,30,40", "900,200,930,240"))
    assert signature(MODEL) == signature(MODEL.replace("|圆|", "|圆弧|"))
    assert signature(MODEL) != signature(MODEL.replace("|rb-lg|", "|rb-sm|"))       # 稳定标识变了
    assert signature(MODEL) != signature(MODEL.replace(
        "e4|Button|Button|圆|rb-lg||10,80,30,100", "e4|Group|Pane|圆|rb-lg||10,80,30,100"))  # 类型变了


DIRTY = MODEL.replace(
    "e1|Group|Pane|开始|rb-body||0,0,100,20",
    "e1|Group|Pane|开始|rb-body||0,0,100,20\ne5|Text|Text|已修改|Text||963,92,997,107")


def test_signature_can_ignore_runtime_state_text():
    """文档脏了不是换了一页：`已修改` 这类状态文字要从签名里滤掉。

    实测来源：CAD 根页干净时 155 节点、签名 `c51e0b235145`；文档被改过之后多出一个
    `Text 已修改`（标题跟着左移 27px），变成 156 节点、签名 `180aebbd3a2f`。
    于是 `PAGES_UNIQUE` 的 `sig=` 在 17/18 之间摆，"页面种数"跟着一个脏字跳。
    """
    assert signature(DIRTY) != signature(MODEL)                     # 不滤就是两页
    assert signature(DIRTY, ignore=["已修改"]) == signature(MODEL, ignore=["已修改"])
    assert signature(MODEL, ignore=[]) == signature(MODEL)          # 不给过滤集 → 老行为不变
    assert signature(DIRTY, ignore=["从未出现"]) == signature(DIRTY)  # 名单对不上不许误伤


def test_signature_ignore_matches_embedded_state_text():
    """脏状态不只以独立节点出现，还会嵌进别的名字里（标签页变成 `图形 1 ，未保存`）。

    两处的处置不同：整个名字都是状态 → 丢节点；嵌在名字里 → 剥掉状态、保留节点。
    一律丢节点会踩坑：那个 TabItem 在干净树里本来就在，丢了就等于改了结构。
    """
    solo = MODEL + "\ne5|text|Text|未保存||-|10,120,60,140"
    assert signature(solo) != signature(MODEL)
    assert signature(solo, ignore=["未保存"]) == signature(MODEL, ignore=["未保存"])  # 纯状态 → 丢

    embedded = MODEL.replace("e2|Button|Button|圆|rb-lg||10,20,30,40",
                             "e2|text|Text|圆 ，未保存|||10,20,30,40")
    assert model_nodes(embedded)[1]["name"] == "圆 ，未保存"
    assert signature(embedded, ignore=["未保存"]) == signature(MODEL.replace(
        "e2|Button|Button|圆|rb-lg||10,20,30,40", "e2|text|Text|圆|||10,20,30,40"),
        ignore=["未保存"])                                              # 剥掉状态 → 同一结构


def test_unique_named_keeps_only_single_occurrence():
    nodes = model_nodes(MODEL)
    names = [n["name"] for n in unique_named(nodes, "开始", {"关闭"})]
    assert names == ["捕捉栅格设置"]        # "圆"出现两次 → 定位不唯一；"开始"是页面标题


def test_deny_is_exact_name_not_substring():
    nodes = model_nodes(MODEL)
    assert denied("设置", {"设置"})
    assert not denied("捕捉栅格设置", {"设置"})
    assert not denied("", {"设置"})
    # 危险名只挡"名字正好是设置"的控件，不牵连状态栏浮层入口
    assert [n["name"] for n in unique_named(nodes, "开始", {"设置"})] == ["捕捉栅格设置"]


def test_slugify_is_filename_safe():
    assert slugify("开始 / 圆 options", "x") == "options"
    assert slugify("圆", "fallback") == "fallback"
    assert slugify("a b/c", "x") == "a-b-c"


# ── 采集端"点了没开"的归因（0.1.46）─────────────────────────────────────────
# 事故形状：连续两轮都在 `绘制` 上偶发 unopened，账本里只有一句"点了没反应"，
# 分不清是没点到、层没开、还是树塌了。三种处置完全不同，而"要不要重采 20 分钟"
# 全靠这个区别。下面几条守住归因口径：形态名一旦漂移，跨轮比对就失效。

def test_unopened_bucket_prefers_structured_tries():
    # 有形态元组就只认元组：措辞会改，元组不会
    assert unopened_bucket("随便什么话", {"tries": [(0, 0, 0, 0, 155, True, False, 1)]}) == "no_front"
    assert unopened_bucket("", {"tries": [(0, 0, 0, 0, 155, True, True, 0)]}) == "click_miss"
    assert unopened_bucket("", {"tries": [(0, 3, 0, 0, 155, False, True, 0)]}) == "unknown"


def test_unopened_bucket_falls_back_to_message():
    assert unopened_bucket("点了没变化：绘制（nodes 155→155，节点数与签名都没变）") == "click_miss"
    assert unopened_bucket("点了没变化：绘制（nodes 155→12，树太薄不足 40）") == "tree_collapsed"
    assert unopened_bucket("点了没变化：绘制（nodes 155→71，签名变了但不足判据）") == "click_no_layer"
    assert unopened_bucket("定位不到唯一控件：绘制") == "locate_fail"
    assert unopened_bucket("点完没到目标页：期望「阵列」实际「」") == "wrong_page"
    assert unopened_bucket("") == "unknown"


def test_unopened_bucket_names_match_quality_vocabulary():
    """归因名必须和 quality.py 的失败分桶同名，否则账本要维护两套词。"""
    from tools.quality import BUCKET_OWNER  # noqa: WPS433
    assert {"click_miss", "click_no_layer", "tree_collapsed", "no_front"} <= set(BUCKET_OWNER)


def _u(label, bucket):
    return {"kind": "ribbon_subs", "label": label, "bucket": bucket}


def test_recur_of_separates_structural_from_flaky():
    """同一入口同一原因 = 复发（重采无用）；同一入口换原因 = 偶发（重采有意义）。"""
    from gpkit.page import recur_of
    rec = recur_of([_u("开始 / 绘制", "click_miss"), _u("顶栏 / 搜索", "no_front")],
                   [_u("开始 / 绘制", "click_miss"), _u("顶栏 / 搜索", "locate_fail")])
    assert [x["label"] for x in rec["structural"]] == ["开始 / 绘制"]
    assert [x["label"] for x in rec["flaky"]] == ["顶栏 / 搜索"]
    assert rec["flaky"][0]["prev_bucket"] == "locate_fail"


def test_recur_of_cross_label_same_bucket_is_not_structural():
    """不同的入口碰巧同一个原因，不构成复发——比的是"这个入口"，不是"这个原因"。"""
    from gpkit.page import recur_of
    rec = recur_of([_u("开始 / 阵列", "click_miss")], [_u("开始 / 绘制", "click_miss")])
    assert rec["structural"] == []
    assert [x["label"] for x in rec["new"]] == ["开始 / 阵列"]
    assert [x["label"] for x in rec["gone"]] == ["开始 / 绘制"]


def test_recur_summary_distinguishes_unknown_from_zero():
    """没给上一轮账本 ≠ 没有复发。混成 0 就是假绿，所以必须单独一个词。"""
    from gpkit.page import recur_of, recur_summary
    unknown = recur_summary(recur_of([_u("A", "click_miss")], None))
    empty = recur_summary(recur_of([_u("A", "click_miss")], []))
    assert "judged=false" in unknown
    assert "judged=false" not in empty and "new=1" in empty
    clean = recur_summary(recur_of([], []))
    assert "structural=0" in clean and "judged" not in clean


def test_recur_of_reads_legacy_string_ledger():
    """0.1.45 及以前的账本是字符串。当空读，会把"上轮丢了 2 个"读成"上轮很干净"。"""
    from gpkit.page import recur_of, recur_summary
    prev = ["ribbon_subs: 开始 / 绘制（点了没变化：绘制（nodes 155→155，节点数与签名都没变））",
            "panels: 顶栏 / 搜索命令（点了没变化，签名仍等于根页 c51e0b235145，155 节点）"]
    rec = recur_of([], prev)
    assert rec["judged"] is True
    assert [x["label"] for x in rec["gone"]] == ["开始 / 绘制", "顶栏 / 搜索命令"]
    assert "gone=2" in recur_summary(rec)


def test_recur_of_never_calls_unknown_bucket_structural():
    """两轮同名但都没有 bucket：只能说"都丢了"，不能说"同一个原因"。"""
    from gpkit.page import recur_of, recur_summary
    rec = recur_of([_u("开始 / 绘制", "unknown")], ["ribbon_subs: 开始 / 绘制（点了没反应）"])
    assert rec["structural"] == []
    assert [x["label"] for x in rec["legacy"]] == ["开始 / 绘制"]
    assert "prev_legacy=1" in recur_summary(rec)


def test_ledger_rows_falls_back_to_legacy_unopened():
    """0.1.46 之前的 index.json 只有人话 `unopened`。只读 detail 会把它读成空账本——
    跨版本第一轮就会看到"上轮什么问题都没有"，gone 判不出来，比不判更糟。"""
    from gpkit.page import ledger_rows
    old = {"unopened": ["ribbon_subs: 开始 / 绘制"]}
    new = {"unopened": ["x"], "unopened_detail": [_u("开始 / 绘制", "click_miss")]}
    assert ledger_rows(old) == ["ribbon_subs: 开始 / 绘制"]
    assert ledger_rows(new) == [_u("开始 / 绘制", "click_miss")]
    assert ledger_rows({}) == [] and ledger_rows(None) == []


def test_recur_window_of_catches_every_other_round():
    """第 1 轮丢、第 2 轮好、第 3 轮又丢：相邻两轮判成 new（"新问题"），
    窗口判成 chronic（"它会反复丢"）。两种处置完全不同。"""
    from gpkit.page import recur_summary, recur_window_of
    cur = [_u("开始 / 绘制", "click_miss")]
    prev = [_u("开始 / 绘制", "click_no_layer")]   # 相邻不同因 → flaky
    older = [_u("开始 / 绘制", "click_miss")]      # 更早同因 → chronic
    rec = recur_window_of(cur, [prev, older], 4)
    assert [x["label"] for x in rec["flaky"]] == ["开始 / 绘制"]
    assert [x["label"] for x in rec["chronic"]] == ["开始 / 绘制"]
    assert rec["chronic"][0]["hits"] == 1 and rec["chronic"][0]["rounds_ago"] == [1]
    assert "chronic=1 hist=1" in recur_summary(rec)


def test_recur_window_of_does_not_double_count_structural():
    """相邻两轮同因已经是 structural（更硬的结论），不再进 chronic——一条病不给两份判决。"""
    from gpkit.page import recur_window_of
    rec = recur_window_of([_u("图层", "click_no_layer")],
                          [[_u("图层", "click_no_layer")], [_u("图层", "click_no_layer")]], 4)
    assert [x["label"] for x in rec["structural"]] == ["图层"]
    assert rec["chronic"] == []


def test_recur_window_of_requires_bucket_in_history():
    """更早那轮只有人话（legacy）时不许判 chronic：没有 bucket，同因就是编的。"""
    from gpkit.page import recur_summary, recur_window_of
    rec = recur_window_of([_u("开始 / 绘制", "click_miss")],
                          [[_u("开始 / 绘制", "locate_fail")], ["ribbon_subs: 开始 / 绘制（点了没反应）"]], 4)
    assert rec["chronic"] == []
    assert rec["hist_rounds"] == 1 and rec["hist_judged"] is True


def test_recur_summary_says_chronic_unknown_without_history():
    """只有上一轮账本时，chronic 是"没查过"，不是 0。写成 0 就是假绿。"""
    from gpkit.page import recur_summary, recur_window_of
    rec = recur_window_of([_u("A", "click_miss")], [[_u("B", "click_miss")]], 4)
    s = recur_summary(rec)
    assert "chronic=?" in s and "hist=0" in s
    assert "chronic=0" not in s


def test_precheck_of_without_ledger_is_unknown_not_ok():
    """一轮账本都没有时，不能给出"可以采"的结论——那是"没查"冒充"查过没事"。"""
    from gpkit.page import precheck_of, precheck_summary
    pre = precheck_of([])
    assert pre["verdict"] == "unknown" and pre["judged"] is False
    assert "verdict=unknown" in precheck_summary(pre)


def test_precheck_of_single_ledger_is_no_comparison():
    """只有一轮账本 → 没得比。verdict 可以放行，但必须说清"没得比"，不许当"没复发"。"""
    from gpkit.page import precheck_of, precheck_summary
    pre = precheck_of([[_u("开始 / 绘制", "click_miss")]])
    assert pre["verdict"] == "ok" and pre["judged"] is False
    assert "没得比" in precheck_summary(pre)


def test_precheck_refuses_when_same_cause_already_recurred():
    """已有账本里同入口同 bucket 犯过两次：再采一次不改变任何输入，默认拒采。"""
    from gpkit.page import precheck_of, precheck_summary
    pre = precheck_of([[_u("开始 / 绘制", "click_miss")], [_u("开始 / 绘制", "click_miss")]])
    assert pre["verdict"] == "refuse"
    assert [x["label"] for x in pre["structural"]] == ["开始 / 绘制"]
    assert "verdict=refuse" in precheck_summary(pre)


def test_precheck_refuses_on_chronic_every_other_round():
    """相邻两轮不同因、更早一轮同因：事后判 chronic，事前也要拒采。"""
    from gpkit.page import precheck_of
    pre = precheck_of([[_u("开始 / 绘制", "click_miss")],
                       [_u("开始 / 绘制", "click_no_layer")],
                       [_u("开始 / 绘制", "click_miss")]])
    assert pre["verdict"] == "refuse"
    assert [x["label"] for x in pre["chronic"]] == ["开始 / 绘制"]


def test_precheck_allows_when_cause_differs():
    """同入口但换了原因（真偶发）：重采有意义，不该拒。"""
    from gpkit.page import precheck_of
    pre = precheck_of([[_u("开始 / 绘制", "no_front")], [_u("开始 / 绘制", "click_miss")]])
    assert pre["verdict"] == "ok"


def test_page_key_prefers_delta_then_signature():
    """有增量签名就按（父页, 增量）认页，没有才退回整树签名。"""
    from gpkit.page import page_key
    assert page_key({"parent": "01_rbtab-home", "delta_signature": "abc", "signature": "x"}) == ("d", "01_rbtab-home", "abc")
    assert page_key({"parent": "", "delta_signature": "", "signature": "x"}) == ("s", "x")


def test_collision_report_expected_when_dedup_links_them():
    """根页与"开始"标签页是同一页（dedup 指回对方）：算一处预期重复，不算缺口。"""
    from gpkit.page import collision_report
    rows = [{"slug": "00_root", "signature": "c51e", "delta_signature": "", "dedup": None, "parent": ""},
            {"slug": "01_rbtab-home", "signature": "c51e", "delta_signature": "", "dedup": "00_root", "parent": ""}]
    rep = collision_report(rows)
    assert rep["expected"] == [["00_root", "01_rbtab-home"]]
    assert rep["collide"] == []
    assert rep["keys"] == 1 and rep["sig_uniq"] == 1


def test_collision_report_separates_pages_by_delta():
    """同一个父页下结构相同的下拉：整树签名一样，但增量签名不同 → 分得开，不算撞车。"""
    from gpkit.page import collision_report
    rows = [{"slug": "s1", "signature": "e1d7", "delta_signature": "d1", "dedup": None, "parent": "home"},
            {"slug": "s2", "signature": "e1d7", "delta_signature": "d2", "dedup": None, "parent": "home"}]
    rep = collision_report(rows)
    assert rep["collide"] == [] and rep["keys"] == 2 and rep["sig_uniq"] == 1


def test_collision_report_flags_real_collision():
    """连增量都一样的两个不同页：判据分不开，这才是缺口——覆盖会看起来比实际更全。"""
    from gpkit.page import collision_report, collision_summary
    rows = [{"slug": "s1", "signature": "e1d7", "delta_signature": "d1", "dedup": None, "parent": "home"},
            {"slug": "s2", "signature": "e1d7", "delta_signature": "d1", "dedup": None, "parent": "home"}]
    rep = collision_report(rows)
    assert rep["collide"] == [["s1", "s2"]]
    assert "collide=1" in collision_summary(rep)


def test_collision_summary_reports_three_counts():
    """三个数回答三件事：采了几个入口 / 二级键分得开几页 / 整树签名分得开几页。"""
    from gpkit.page import collision_report, collision_summary
    rows = [{"slug": "a", "signature": "s1", "delta_signature": "", "dedup": None},
            {"slug": "b", "signature": "s1", "delta_signature": "", "dedup": "a"},
            {"slug": "c", "signature": "s2", "delta_signature": "", "dedup": None}]
    s = collision_summary(collision_report(rows))
    assert "pages=3" in s and "key=2" in s and "sig=2" in s and "collide=0" in s and "expected=1" in s

def test_unopened_summary_names_the_blocker():
    """抬前台被拒时要说出"被谁挡住"。只说 no_front，人得自己猜是弹窗还是自己窗口。"""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from tools.pages import note_unopened, unopened_summary
    book = []
    note_unopened(book, "ribbon_subs", "开始 / 绘制", "抬前台被拒", {"bucket": "no_front"})
    assert "blockers=" not in unopened_summary(book), "不知道谁挡的就不许编"
    note_unopened(book, "ribbon_subs", "开始 / 修剪", "抬前台被拒",
                  {"bucket": "no_front", "blocked_by": "Windows 安全中心"})
    line = unopened_summary(book)
    assert line.startswith("PAGES_UNOPENED n=2 buckets=no_front:2")
    assert 'blockers=Windows 安全中心:1' in line
