"""目标档案的契约：换产品只加 JSON，不改代码；危险名单按整名匹配。

这几条不起实例，是"工具链通用化"这条线的护栏：
- 档案缺失必须直接抛错（禁止又冒出一个内嵌路径的一次性脚本）；
- BASE_DENY 和档案 deny 必须是并集，不是覆盖；
- `设置` 只拦名字正好叫"设置"的控件，不能把"捕捉栅格设置"这类正常下拉连坐掉。
"""
import pytest

from gpkit import target as T


def test_cad_profile_is_loadable():
    t = T.load_target("cad")
    assert t.app.endswith("cad.exe")
    assert t.exe_name == "cad.exe"
    assert t.depth >= 10          # WebView2 的 DOM 层要比 Win32 深
    assert t.min_nodes >= 20
    assert t.identity_class        # "这一页是谁"必须有判据


def test_profile_lists_cad():
    assert "cad" in T.list_targets()


def test_missing_profile_fails_loudly():
    with pytest.raises(FileNotFoundError):
        T.load_target("no-such-product")


def test_deny_is_exact_not_substring():
    t = T.load_target("cad")
    assert t.nav.denied("设置", "")            # 档案里的危险名
    assert not t.nav.denied("捕捉栅格设置", "sb-arrow")   # 子串不该连坐
    assert t.nav.denied("关闭", "")            # BASE_DENY 必须生效
    assert t.nav.denied("任意", "rb-tab-close")          # 后缀规则


def test_deny_is_union_with_base():
    t = T.load_target("cad")
    assert set(T.BASE_DENY) <= set(t.nav.deny)


def test_panels_come_from_profile():
    t = T.load_target("cad")
    assert t.nav.panels == ["app-btn", "search-btn"]
    assert t.nav.is_ribbon("rb-lg-arrow")
    assert t.nav.is_status("sb-arrow")
    assert not t.nav.is_status("rb-sm-arrow")
