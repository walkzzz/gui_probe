#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""成果库快照导出：把 SQLite 里的元数据导成可入库的 JSON。

db 文件本身（data/*.db）不入版本控制——二进制、不可 diff、每次运行都变。
但"哪个版本跑过哪些门禁、挂了什么证据"必须能随仓库走，所以导出成 JSON：
确定性的字段序、只含元数据（不含 artifact 的 content 大字段），方便 code review 看 diff。

用法：
  python scripts/export_store.py                 # 默认 data/gui_probe.db -> data/store-snapshot.json
  python scripts/export_store.py --out x.json
"""

import argparse
import datetime
import json
import os
import sqlite3
import sys


def rows(con, sql):
    cur = con.execute(sql)
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="data/gui_probe.db")
    ap.add_argument("--out", default="data/store-snapshot.json")
    args = ap.parse_args()

    if not os.path.exists(args.db):
        print("GATE_FAIL snapshot: 找不到 %s（先跑一次 release-ready 入库）" % args.db)
        return 1

    con = sqlite3.connect(args.db)
    con.row_factory = sqlite3.Row
    runs = rows(con, "SELECT id, run_uid, stage, git_commit, git_dirty, host, started_at, finished_at, status, total, passed, summary FROM runs ORDER BY id")
    gates = rows(con, "SELECT run_id, name, passed, detail, ts FROM gates ORDER BY run_id, id")
    artifacts = rows(
        con,
        "SELECT run_id, kind, path, bytes, sha256, created_at FROM artifacts ORDER BY run_id, id",
    )
    con.close()

    snap = {
        "schema": 1,
        "exported_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "db": args.db.replace(os.sep, "/"),
        "counts": {"runs": len(runs), "gates": len(gates), "artifacts": len(artifacts)},
        "runs": runs,
        "gates": gates,
        "artifacts": artifacts,
    }

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    tmp = args.out + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(snap, f, ensure_ascii=False, indent=2, sort_keys=False)
        f.write("\n")
    os.replace(tmp, args.out)
    print(
        "EXPORTED %s: runs=%d gates=%d artifacts=%d"
        % (args.out, len(runs), len(gates), len(artifacts))
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

