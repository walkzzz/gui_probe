"""检查"同名文件劫持标准库"：工作目录里的 `grp.py` 会让 `import grp` 跑到它身上。

真事（0.1.52 现场）：`draft/_exp/grp.py` 是个比 uniq 的草稿脚本。从 `draft/_exp` 里
跑 Python 时，`pathlib` 内部的 `_local.py` 会 `import grp`（POSIX 组数据库模块），
在 Windows 上本该 ImportError，却正好命中这个文件——于是每个进程都先打出两行
`old uniq 17 new uniq 17`，`pages.hist` 空的时候还会 `IndexError` 直接崩。

危险之处不是它难看，而是**它不报错**：同名模块被静默替换，工具跑的是别人的代码，
输出里混进不存在的行。任何按行解析报告的脚本（本项目全是）都会读到假数据。

判据：仓库里（以及任何会被当作 CWD 的目录里）不许有与标准库同名的 `.py`/包目录。
同名的确有正当理由时，必须进 ALLOW 并写明为什么——"我知道它撞了"和"我没注意"
在门禁眼里必须不一样。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# 标准库名字表：3.10+ 有 sys.stdlib_module_names，老版本退回一份手写清单。
STDLIB = set(getattr(sys, "stdlib_module_names", ())) or {
    "abc", "argparse", "asyncio", "base64", "bisect", "calendar", "codecs", "collections",
    "concurrent", "contextlib", "copy", "csv", "ctypes", "datetime", "decimal", "difflib",
    "email", "enum", "errno", "fnmatch", "fractions", "ftplib", "functools", "gc", "getpass",
    "glob", "grp", "gzip", "hashlib", "heapq", "hmac", "html", "http", "imaplib", "importlib",
    "inspect", "io", "ipaddress", "itertools", "json", "keyword", "linecache", "locale",
    "logging", "lzma", "mailbox", "math", "mimetypes", "multiprocessing", "operator", "os",
    "pathlib", "pickle", "pipes", "pkgutil", "platform", "plistlib", "poplib", "posixpath",
    "pprint", "profile", "pstats", "pty", "queue", "quopri", "random", "re", "readline",
    "reprlib", "secrets", "select", "selectors", "shelve", "shlex", "shutil", "signal",
    "site", "smtplib", "socket", "socketserver", "sqlite3", "ssl", "stat", "statistics",
    "string", "struct", "subprocess", "sys", "sysconfig", "tarfile", "tempfile", "textwrap",
    "threading", "time", "timeit", "tkinter", "token", "tokenize", "traceback", "types",
    "typing", "unittest", "urllib", "uuid", "venv", "warnings", "wave", "weakref", "webbrowser",
    "xml", "zipfile", "zlib",
}

# 允许的例外：名字 + 理由。空着就是"一个都不许"。
ALLOW: dict[str, str] = {}

# 不看的目录：虚拟环境、缓存、产物目录。这些不是导入路径的起点，扫了只会吵。
SKIP_DIRS = {".git", "__pycache__", ".mypy_cache", ".pytest_cache", "node_modules", "target",
             "build", "dist"}


def shadow_hits(root: Path, allow: dict[str, str] | None = None,
                exclude: set[str] | None = None) -> list[dict]:
    """返回冲突清单，每条 {path, name, kind}；kind in {"module", "package"}。

    `exclude` 按"相对根目录的第一段"整棵跳过（用来把草稿区从"必须失败"里摘出去，
    它另有 warn 口径——同一处撞名不该既算失败又算警告）。
    """
    allow = ALLOW if allow is None else allow
    exclude = exclude or set()
    root = Path(root)
    hits: list[dict] = []
    if not root.exists():
        return hits
    for p in sorted(root.rglob("*")):
        if not p.exists():
            continue
        parts = p.relative_to(root).parts
        if parts and parts[0] in exclude:
            continue
        if any(seg in SKIP_DIRS for seg in parts):
            continue
        if p.is_dir():
            # 包目录：有 __init__.py 才算（否则只是个普通文件夹，不会成为模块）
            if p.name in STDLIB and p.name != "__init__" and (p / "__init__.py").exists():
                if p.name not in allow:
                    hits.append({"path": p.as_posix(), "name": p.name, "kind": "package"})
            continue
        if p.suffix != ".py" or p.name == "__init__.py":
            continue
        stem = p.stem
        # 以 _ 开头的草稿名是有意让开标准库的写法，不算撞。
        if stem.startswith("_") or stem in allow:
            continue
        if stem in STDLIB:
            hits.append({"path": p.as_posix(), "name": stem, "kind": "module"})
    return hits


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="同名文件劫持标准库检查")
    ap.add_argument("--root", action="append", default=[],
                    help="要扫的目录，可给多次（默认仓库根）")
    ap.add_argument("--warn-root", action="append", default=[],
                    help="只警告不失败的目录（草稿/临时区）")
    ap.add_argument("--exclude", action="append", default=[],
                    help="按相对第一段整棵跳过的目录，可给多次（草稿区常与 warn-root 同时用）")
    ap.add_argument("--json", action="store_true", help="机器可读输出")
    a = ap.parse_args(argv)

    root = Path(__file__).resolve().parents[1]
    roots = [Path(r) for r in (a.root or [str(root)])]
    bad: list[dict] = []
    warn: list[dict] = []

    def show(tag: str, hits: list[dict]) -> None:
        for h in hits:
            print(f"{tag} {h['kind']}={h['name']} path={h['path']}")

    excl = set(a.exclude)
    for r in roots:
        hits = shadow_hits(r, exclude=excl)
        # 仓库自己的根不算"现场"：它不可能是 CWD 之外的东西，但草稿目录会。
        bad.extend(hits)
        show("SHADOW", hits)
    for r in [Path(x) for x in a.warn_root]:
        hits = shadow_hits(r)
        warn.extend(hits)
        show("SHADOW_WARN", hits)

    if a.json:
        print(json.dumps({"fail": bad, "warn": warn}, ensure_ascii=False))
    if warn and not bad:
        print(f"SHADOW_WARN n={len(warn)}（草稿区，不拦发版但会让随机脚本读到别人的输出）")
    if bad:
        print(f"SHADOW_FAIL n={len(bad)}（这些名字会劫持标准库：改文件名，或以 _ 开头）")
        return 1
    print("SHADOW_OK checked=" + ",".join(str(r) for r in roots)
          + f" warn={len(warn)} allow={len(ALLOW)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())