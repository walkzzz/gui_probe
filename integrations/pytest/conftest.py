"""pytest 夹具：每个用例一个干净 SUT，结束后一定关掉。

三条硬规矩（都是踩过坑才加的）：
1. 不许并行：GUI 用例抢同一个前台窗口，xdist 一开就互相打架（见 _no_parallel）。
2. teardown 必须 close()，哪怕用例中途失败——否则留窗口，下一轮截图全错。
3. 用例本身有硬超时（pytest.ini 的 --timeout=180），防注入卡死把门禁拖住。
"""
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "integrations"))

from gpkit.gp import Probe  # noqa: E402


def pytest_configure(config):
    if os.environ.get("PYTEST_XDIST_WORKER"):
        raise pytest.UsageError(
            "GUI 用例不能并行：请去掉 -n/-n auto。xdist 只用于 test_plumbing.py 这类纯函数用例。"
        )


@pytest.fixture(scope="session")
def app_name() -> str:
    return "notepad"


@pytest.fixture
def probe(app_name):
    """每个用例一个干净的 SUT；结束一定 taskkill，避免残留窗口干扰下一轮截图。"""
    p = Probe(app_name)
    p.launch()
    yield p
    p.close()


@pytest.fixture
def paint_probe():
    p = Probe("paint")
    p.launch()
    yield p
    p.close()
