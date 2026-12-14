"""红灯归谁：形态判据与归属判据必须是同一个答案。

0.1.52 的现场：跑产品层的同时有人在同一个终端里敲命令，4 条用例报
`click_at 抬不起前台（管理员: Windows PowerShell 占着），拒绝盲点 …`。
工具在**桶**上记成 `unknown`、在**归属**上落到 `product`，于是台账里凭空
多出 4 条产品缺陷（severity 里还有 1 major）——全是自己人造成的。

这一组钉住的是：形态一旦认出是"前台被占"，归属就必须跟着走，
并且能分出"自己人"与"别人"两种责任人。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "integrations"))

from quality import (BUCKET_FRONT_REFUSED, BUCKET_FRONT_SELF, BUCKET_NO_LAYER,  # noqa: E402
                     BUCKET_NO_FRONT, BUCKET_UNKNOWN, INFRA_BUCKETS, KIND_INFRA,
                     KIND_PRODUCT, classify_kind, failure_bucket)
from gpkit.windowmarks import is_self_window_title  # noqa: E402

# 真机上出现过的那一条（原样保留，含 own 字段与截断后的 name）
REAL_SELF = ("gpkit.gp.ProbeError: click_at 抬不起前台（管理员: Windows PowerShell 占着），"
             "拒绝盲点 auto=rbtab-view name= own=1")
REAL_VM = ("gpkit.gp.ProbeError: click_at 抬不起前台（Ubuntu 64 位 - VMware Workstation 占着），"
           "拒绝盲点 auto=rbtab-view name= , own=0")


def test_self_terminal_is_its_own_bucket():
    assert failure_bucket(REAL_SELF) == BUCKET_FRONT_SELF
    assert "操作者" in __import__("quality").BUCKET_OWNER[BUCKET_FRONT_SELF]


def test_foreign_window_is_a_different_bucket():
    """别人的窗口不能和自己人并成一个桶：一个要人点「允许」，一个只要人别动手。"""
    assert failure_bucket(REAL_VM) == BUCKET_FRONT_REFUSED


def test_own_field_beats_the_title():
    """`own=1` 是量出来的，标题是猜的。量出来的优先——标题可以被改，句柄不会。"""
    disguised = "click_at 抬不起前台（Notepad 占着），拒绝盲点 auto=x name=y own=1"
    assert failure_bucket(disguised) == BUCKET_FRONT_SELF


def test_old_messages_without_own_field_still_classify():
    """`own=` 是 0.1.53 才有的字段：老账本里的消息只能退回看标题。"""
    assert failure_bucket("click_at 抬不起前台（命令提示符 占着），拒绝盲点 auto=a") == BUCKET_FRONT_SELF
    assert failure_bucket("click_at 抬不起前台（Windows 安全中心 占着），拒绝盲点 a") == BUCKET_FRONT_REFUSED


def test_front_reds_are_infra_not_product():
    for msg in (REAL_SELF, REAL_VM):
        kind, why = classify_kind("test_cad_pages::test_page_fingerprint[rbtab-view]", msg, set())
        assert kind == KIND_INFRA, why


def test_no_front_bucket_is_infra_too():
    """`why=no_front` 以前落到 product：同一个"前台被占"换个入口写，归属就变了。"""
    msg = "('开始', 155, 'why=no_front', ...)"
    assert failure_bucket(msg) == BUCKET_NO_FRONT
    kind, why = classify_kind("test_cad_pages::test_sub_panel_opens[圆]", msg, set())
    assert kind == KIND_INFRA, why


def test_ambiguous_layer_issue_stays_product():
    """`click_no_layer` 故意留在 infra 之外：它同形于"弹层没开"和"判据太松"，
    按"宁可漏判成 infra 也不要漏判成 product"的原则，不许替产品开脱。"""
    assert BUCKET_NO_LAYER not in INFRA_BUCKETS
    msg = "('圆 options', 'why=click_no_layer', 155, '开始', '开始', [(0, 0, 0, 1, 155, True, ...)])"
    assert failure_bucket(msg) == BUCKET_NO_LAYER
    kind, _ = classify_kind("test_cad_pages::test_sub_panel_opens[圆 options]", msg, set())
    assert kind == KIND_PRODUCT


def test_plain_assertion_stays_product():
    kind, why = classify_kind("test_x::test_y", "AssertionError: 4 != 29", set())
    assert kind == KIND_PRODUCT, why


def test_unknown_stays_unknown():
    """认不出形态就写 unknown，别默认 product，也别默认 infra。"""
    assert failure_bucket("AssertionError: ...") == BUCKET_UNKNOWN


def test_self_window_titles():
    for t in ("管理员: Windows PowerShell", "pwsh", "命令提示符", "C:\\forGUI - Windows Terminal",
              "gui-probe suite"):
        assert is_self_window_title(t), t
    for t in ("", "  ", "Ubuntu 64 位 - VMware Workstation", "无标题 - 记事本", "CAD"):
        assert not is_self_window_title(t), t