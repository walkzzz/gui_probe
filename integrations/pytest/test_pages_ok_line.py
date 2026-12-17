"""`PAGES_OK` 那一行只能有一个"页数"。

0.1.55 收的债：同一次采集会打出 `PAGES_OK uniq=24` 与 `PAGES_UNIQUE key=23` 两个页数，
读的人必然选错那个大的。`uniq`（整树签名种数）两头都错：同构的不同下拉被并成一页、
根页与标签页被数成两页。现在页数只认二级键，`sig=` 降级成诊断。

真机验证（`--max-sub 1 --max-tips -1`）：
  PAGES_UNIQUE pages=11 key=10 sig=10 collide=0 expected=1
  PAGES_OK pages=11 keys=10 sig=10 partial=true …
两个数相等，且 `sig` 不再冒充页数。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "integrations"))

from gpkit.page import collision_report, collision_summary, pages_ok_line  # noqa: E402


def _rows():
    return [
        # 根页与标签页是同一页：同签名 + 互相 dedup → 键合成一个（expected）
        {"slug": "00_root", "signature": "aaa", "dedup": "01_tab"},
        {"slug": "01_tab", "signature": "aaa", "dedup": "00_root"},
        # 同父页下两个结构相同的下拉：整树签名一样，但增量不同 → 键要分开
        {"slug": "02_drop", "signature": "bbb", "parent": "01_tab", "delta_signature": "d-x"},
        {"slug": "03_drop", "signature": "bbb", "parent": "01_tab", "delta_signature": "d-y"},
    ]


def test_page_count_is_the_key_count_not_the_signature_count():
    rep = collision_report(_rows())
    line = pages_ok_line(rep, partial=False)
    assert "pages=4" in line, line
    assert "keys=3" in line, "4 个入口 = 3 页（根页与标签页是一页）：" + line
    assert "sig=2" in line, "整树签名只有 2 种，但那不是页数：" + line


def test_no_second_page_count_in_the_line():
    line = pages_ok_line(collision_report(_rows()), partial=False)
    assert "uniq=" not in line, "旧的整树签名口径不许再出现（它就是被收掉的那个数）"


def test_same_source_as_pages_unique():
    rep = collision_report(_rows())
    ok = dict(kv.split("=") for kv in pages_ok_line(rep, True).split() if "=" in kv)
    uniq = dict(kv.split("=") for kv in collision_summary(rep).split() if "=" in kv)
    assert ok["keys"] == uniq["key"], "两个名字不一样的数必须是同一个数"
    assert ok["sig"] == uniq["sig"]
    assert ok["pages"] == uniq["pages"]


def test_partial_flag_is_spelled_out():
    rep = collision_report(_rows())
    assert "partial=true" in pages_ok_line(rep, partial=True)
    assert "partial=false" in pages_ok_line(rep, partial=False)


def test_tail_is_appended_not_interleaved():
    line = pages_ok_line(collision_report(_rows()), False, "out=/tmp/x")
    assert line.endswith("out=/tmp/x")
    assert "pages=4 keys=3 sig=2 partial=false" in line


def test_merged_without_dedup_is_counted_as_collide():
    """两个不同入口、键完全相同又没有 dedup：键会合并，必须在 collide 里数出来。

    这就是"页数看起来比实际少、覆盖看起来比实际全"的那种情形，不许被静默吞掉。
    """
    rows = [{"slug": "02_drop", "signature": "bbb"},
            {"slug": "03_drop", "signature": "bbb"}]
    rep = collision_report(rows)
    assert rep["keys"] == 1 and len(rep["collide"]) == 1
