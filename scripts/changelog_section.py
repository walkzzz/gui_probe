#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 CHANGELOG.md 抽出某个版本的段落，给 GitHub Release 当正文。

用法：
  python scripts/changelog_section.py --version 0.1.6 --out notes.md
"""

import argparse
import io
import re
import sys


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", required=True)
    ap.add_argument("--changelog", default="CHANGELOG.md")
    ap.add_argument("--out", default="notes.md")
    args = ap.parse_args()

    try:
        text = io.open(args.changelog, encoding="utf-8").read()
    except OSError as e:
        print("FAIL changelog: %s" % e)
        return 1

    pat = re.compile(r"^##\s*\[%s\][^\n]*\n" % re.escape(args.version), re.M)
    m = pat.search(text)
    if not m:
        print("FAIL changelog: 找不到 [%s]" % args.version)
        return 1
    start = m.start()
    nxt = re.search(r"^##\s*\[", text[m.end():], re.M)
    body = text[start:m.end() + (nxt.start() if nxt else len(text) - m.end())].strip() + "\n"

    with io.open(args.out, "w", encoding="utf-8", newline="\n") as f:
        f.write(body)
    print("NOTES_OK %s (%d bytes)" % (args.out, len(body)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
