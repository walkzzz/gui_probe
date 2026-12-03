import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "integrations"))

from gpkit.gp import Probe  # noqa: E402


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
