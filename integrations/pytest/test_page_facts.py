"""页面事实的契约（纯函数，秒级）：采集、生成、断言三处共用同一份解析。

这几条守的是"边界事实只解析一次"：只要 `gpkit.page` 的口径变了，
必须在这里先红，而不是等跑完十几分钟的产品回归才发现"页采对了、套件认不出"。
"""
from gpkit.page import body_of, denied, model_nodes, signature, slugify, unique_named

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
