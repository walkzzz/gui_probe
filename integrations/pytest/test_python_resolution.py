"""不许把解释器的绝对路径写死在脚本里。

0.1.54 的真事：`sandbox_runtime\\bases\\<hash>\\python\\python.exe` 被写死在 6 个脚本里，
平台重建运行时（目录名换了）之后，整条流水线一起 `ADMIT_FAIL reason=python-missing`，
而代码一行没动。**仪器的地址不是仪器的身份**——地址会变，身份（能 import 依赖的 3.13）
不会。

这里只钉两件事：不许出现写死的运行时路径；关键脚本必须走统一解析。
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"

HARDCODED = re.compile(r"sandbox_runtime[\\/]+bases[\\/]+[0-9a-f]{8,}", re.I)
KEY_SCRIPTS = ["test-product.ps1", "check-shadow.ps1", "preflight.ps1", "test-gui.ps1"]


def _ps1_files():
    return sorted(SCRIPTS.glob("*.ps1"))


def test_no_hardcoded_runtime_path():
    hits = []
    for p in _ps1_files():
        for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if HARDCODED.search(line):
                hits.append(f"{p.name}:{i}")
    assert hits == [], "运行时目录名会变，别写死：" + ", ".join(hits)


def test_resolver_exists_and_checks_deps():
    src = (SCRIPTS / "_python.ps1").read_text(encoding="utf-8")
    # 判据必须是"能 import"，不是"文件存在"——装不上依赖的解释器和没有解释器等价
    assert "import $req" in src or "import $Modules" in src
    assert "GP_PYTHON" in src, "人明确指定的必须优先"


def test_key_scripts_use_the_resolver():
    missing = []
    for name in KEY_SCRIPTS:
        p = SCRIPTS / name
        if not p.exists():
            continue
        src = p.read_text(encoding="utf-8")
        if "_python.ps1" not in src or "Resolve-GpPython" not in src:
            missing.append(name)
    assert missing == [], "这些脚本没走统一解析：" + ", ".join(missing)
