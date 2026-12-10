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
