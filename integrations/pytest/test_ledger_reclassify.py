"""账本重判：新判据要能回头订正已记下的结论，而且不许把订正变成又一次猜。

背景（0.1.53 的尾巴）："前台被自己人抢"被判成 test-infra 之后，账本里那几条假
产品缺陷并不会自己变——`update_defects` 只在同一条用例再次失败时重判。它们不再
失败，于是会一直挂着，open 数、severity 分布、`top_defects` 全被旧结论牵着走，
直到滚动窗口把它们淘汰（f 的窗口 5 轮）。

这里的契约都在钉"边界"，不在钉"功能"：能定性的才改、只改未修的、不删旧结论、
判不出来宁可继续错。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

import quality  # noqa: E402

NOW = "2026-12-17T00:00:00Z"
# 0.1.52 真机留下的原话（不含 own= 字段的老消息）
REAL_OLD = ("click_at 抬不起前台（管理员: Windows PowerShell 占着），拒绝盲点 "
            "auto=rbtab-view name=")
# 0.1.53 之后的新消息：自己人，带 own=1
REAL_SELF = ("click_at 抬不起前台（管理员: Windows PowerShell 占着），拒绝盲点 "
             "auto=rbtab-view name= own=1")
REAL_VM = ("click_at 抬不起前台（VMware Workstation 占着），拒绝盲点 "
           "auto=rbtab-view name= own=0")
PRODUCT_MSG = "AssertionError: 4 != 29 : 标签页数不对"


def _d(**kw):
    base = {"id": "D-001", "test": "test_x.TestX::test_y", "layer": "product",
            "status": "open", "kind": quality.KIND_PRODUCT, "kind_reason": "旧的理由",
            "runs_failed": 1, "first_seen": NOW, "last_seen": NOW}
    base.update(kw)
    return base


def _ledger(*ds):
    return {"defects": {f"fp{i}": d for i, d in enumerate(ds)}}


def test_old_real_message_is_corrected():
    led = _ledger(_d(signature=REAL_OLD))
    revs = quality.reclassify_defects(led, NOW)
    assert len(revs) == 1
    d = list(led["defects"].values())[0]
    assert d["kind"] == quality.KIND_INFRA
    assert "front_" in d["kind_reason"]
    assert d["kind_rev"][0]["from"] == quality.KIND_PRODUCT
    assert d["kind_rev"][0]["at"] == NOW
    # 旧结论不删：它确实曾经被那么判过
    assert quality.KIND_PRODUCT in d["kinds_seen"]
    assert quality.KIND_INFRA in d["kinds_seen"]


def test_new_message_with_own_flag_says_occupier():
    led = _ledger(_d(signature=REAL_SELF))
    revs = quality.reclassify_defects(led, NOW)
    assert revs and "自进程" in revs[0]["basis"]


def test_other_app_blocker_is_still_infra():
    led = _ledger(_d(signature=REAL_VM))
    revs = quality.reclassify_defects(led, NOW)
    assert revs, "别人的窗口挡路同样是基建问题，不是产品缺陷"
    d = list(led["defects"].values())[0]
    assert d["kind"] == quality.KIND_INFRA
    assert "自进程" not in d["kind_reason"]


def test_product_defect_is_untouched():
    led = _ledger(_d(signature=PRODUCT_MSG, kind=quality.KIND_PRODUCT))
    assert quality.reclassify_defects(led, NOW) == []
    d = list(led["defects"].values())[0]
    assert d["kind"] == quality.KIND_PRODUCT
    assert "kind_rev" not in d


def test_fixed_record_is_still_corrected():
    """fixed 也要改：真账本里那 4 条假缺陷就是下一轮全绿时变 fixed 的。

    解释（kind）错了要订正，事实（何时失败、几次、原话）不动——`kind_rev` 记着原判，
    读的人能自己复核。第一版按"不动历史"跳过 fixed，结果订正功能等于没用。
    """
    led = _ledger(_d(signature=REAL_OLD, status="fixed"))
    revs = quality.reclassify_defects(led, NOW)
    assert len(revs) == 1 and revs[0]["status"] == "fixed"
    d = list(led["defects"].values())[0]
    assert d["kind"] == quality.KIND_INFRA
    assert d["status"] == "fixed", "状态是事实，不许被订正顺手改掉"


def test_locked_or_already_infra_is_skipped():
    led = _ledger(_d(signature=REAL_OLD, kind_locked=True),
                  _d(signature=REAL_SELF, kind=quality.KIND_INFRA))
    assert quality.reclassify_defects(led, NOW) == []


def test_no_evidence_means_keep_the_wrong_answer():
    """判不出来就不许动——'不知道'不该被写成任何一边。"""
    led = _ledger(_d(signature=""), _d(signature="AssertionError: 什么也看不出来"))
    assert quality.reclassify_defects(led, NOW) == []


def test_idempotent():
    led = _ledger(_d(signature=REAL_OLD))
    assert len(quality.reclassify_defects(led, NOW)) == 1
    assert quality.reclassify_defects(led, NOW) == []
    assert len(list(led["defects"].values())[0]["kind_rev"]) == 1
