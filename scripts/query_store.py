#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""成果库只读查询：一条 SQL 进去，表格出来。

用法：
  python scripts/query_store.py "SELECT * FROM runs LIMIT 5"
  python scripts/query_store.py --sql-file draft/_dbx/q1.sql

默认库是 data/gui_probe.db；写操作一律拒绝（这个脚本只服务"看数据"）。
"""

import argparse
import os
import sqlite3
import sys

FORBIDDEN = ("insert ", "update ", "delete ", "drop ", "alter ", "create ", "replace ", "pragma ")


def fmt_table(cols, rows):
    if not rows:
        return "（空结果）"
    widths = [len(c) for c in cols]
    for r in rows:
        for i, v in enumerate(r):
            widths[i] = max(widths[i], len("" if v is None else str(v)))
    line = "  ".join(c.ljust(widths[i]) for i, c in enumerate(cols))
    sep = "-" * len(line)
    body = "\n".join(
        "  ".join(("" if v is None else str(v)).ljust(widths[i]) for i, v in enumerate(r))
        for r in rows
    )
    return line + "\n" + sep + "\n" + body


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sql", nargs="?", default="")
    ap.add_argument("--sql-file", default="")
    ap.add_argument("--db", default="data/gui_probe.db")
    ap.add_argument("--max-rows", type=int, default=200)
    args = ap.parse_args()

    sql = args.sql
    if args.sql_file:
        with open(args.sql_file, "r", encoding="utf-8") as f:
            sql = f.read()
    if not sql.strip():
        print("需要一条 SQL", file=sys.stderr)
        return 2
    low = sql.strip().lower()
    if any(k in low for k in FORBIDDEN):
        print("只读脚本，拒绝执行写操作", file=sys.stderr)
        return 2

    db = os.path.abspath(args.db)
    if not os.path.exists(db):
        print("库不存在：" + db + "（先跑 scripts\\store-artifacts.ps1）", file=sys.stderr)
        return 2

    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        cur = conn.execute(sql)
        cols = [d[0] for d in cur.description] if cur.description else []
        rows = cur.fetchmany(args.max_rows)
        print(fmt_table(cols, rows))
    except sqlite3.Error as e:
        print("SQL 失败：" + str(e), file=sys.stderr)
        print(fmt_table(
            ["name", "sql"],
            [(r[0], r[1]) for r in conn.execute(
                "SELECT name, sql FROM sqlite_master WHERE type='table' ORDER BY name").fetchall()],
        ))
        return 1
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
