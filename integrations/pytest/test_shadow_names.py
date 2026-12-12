"""同名文件劫持标准库的契约（纯函数，秒级）。

守的是一条很安静的错：`grp.py` 躺在 CWD 里，`import grp`（pathlib 内部会用）
就去执行它——不报错、不中断，只是把别人的输出混进你的报告。按行解析报告的
脚本于是读到假数据，而且没有任何一处会红。
"""
from pathlib import Path

import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

from check_shadow import STDLIB, shadow_hits  # noqa: E402


def _touch(p: Path, text: str = "") -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def test_finds_module_that_shadows_stdlib(tmp_path):
    _touch(tmp_path / "grp.py", "print('hi')")
    _touch(tmp_path / "tools" / "json.py")
    hits = shadow_hits(tmp_path)
    names = sorted(h["name"] for h in hits)
    assert names == ["grp", "json"]
    assert {h["kind"] for h in hits} == {"module"}


def test_normal_names_and_dunder_files_are_ignored(tmp_path):
    _touch(tmp_path / "pages.py")          # 项目自己的模块名
    _touch(tmp_path / "gpkit" / "__init__.py")
    _touch(tmp_path / "test_page_facts.py")
    assert shadow_hits(tmp_path) == []


def test_underscore_prefix_is_an_explicit_opt_out(tmp_path):
    _touch(tmp_path / "_grp.py")           # 约定：以 _ 开头就是"我知道它撞了"
    assert shadow_hits(tmp_path) == []


def test_package_dir_counts_only_with_init(tmp_path):
    _touch(tmp_path / "email" / "__init__.py")
    _touch(tmp_path / "queue" / "reader.py")     # 没有 __init__.py，不会被当成模块
    hits = shadow_hits(tmp_path)
    assert [(h["name"], h["kind"]) for h in hits] == [("email", "package")]


def test_allow_list_needs_an_explicit_entry(tmp_path):
    _touch(tmp_path / "types.py")
    assert shadow_hits(tmp_path) == [{"path": (tmp_path / "types.py").as_posix(),
                                      "name": "types", "kind": "module"}]
    assert shadow_hits(tmp_path, allow={"types": "历史文件，不参与导入"}) == []


def test_cache_and_build_dirs_are_skipped(tmp_path):
    _touch(tmp_path / "__pycache__" / "json.py")
    _touch(tmp_path / "target" / "time.py")
    assert shadow_hits(tmp_path) == []


def test_stdlib_table_is_not_empty():
    """表若退化成空集合，这条门禁会永远绿——所以先钉住它本身。"""
    assert len(STDLIB) > 100
    assert {"grp", "json", "pathlib", "types"} <= STDLIB