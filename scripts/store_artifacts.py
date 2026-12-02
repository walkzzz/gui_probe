#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 gui-probe 的落盘成果写进 SQLite 成果库（gui_probe.db）。

设计约定：
- 一张 runs 表代表"一次执行"（P0 验收、一次 explore、一次门禁都算），其余表全部挂在 run_id 上；
- 文本类成果（报告 JSON、模型 wire、门禁输出）正文入库，二进制（PNG）只存路径+大小+sha256，
  避免库里塞满图片，同时保证"文件被改动"能被哈希查出来；
- 同一个 run_uid 重复入库是幂等的：先删旧 run 再插，不会产生重复行。

用法（一般由 scripts/store-artifacts.ps1 调）：
  python store_artifacts.py --db data/gui_probe.db --stage p0 \
      --report tests/golden/p0-report.json \
      --artifact draft/_p1/explore_a.txt --artifact draft/_p1/explore_a.txt.png \
      --gate "check-deny-warn=PASS:0 warnings" --log "INFO:explore 完成"
"""

import argparse
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_meta (key TEXT PRIMARY KEY, value TEXT);

CREATE TABLE IF NOT EXISTS runs (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  run_uid     TEXT UNIQUE NOT NULL,
  stage       TEXT NOT NULL,
  git_commit  TEXT,
  git_dirty   INTEGER DEFAULT 0,
  host        TEXT,
  started_at  TEXT NOT NULL,
  finished_at TEXT,
  status      TEXT NOT NULL,
  total       INTEGER DEFAULT 0,
  passed      INTEGER DEFAULT 0,
  summary     TEXT
);

CREATE TABLE IF NOT EXISTS checks (
  id      INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id  INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  seq     INTEGER,
  name    TEXT NOT NULL,
  passed  INTEGER NOT NULL,
  detail  TEXT
);

CREATE TABLE IF NOT EXISTS artifacts (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id     INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  kind       TEXT NOT NULL,
  path       TEXT NOT NULL,
  bytes      INTEGER,
  sha256     TEXT,
  created_at TEXT,
  content    TEXT
);

CREATE TABLE IF NOT EXISTS gates (
  id      INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id  INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  name    TEXT NOT NULL,
  passed  INTEGER NOT NULL,
  detail  TEXT,
  ts      TEXT
);

CREATE TABLE IF NOT EXISTS logs (
  id      INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id  INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  ts      TEXT,
  level   TEXT,
  source  TEXT,
  message TEXT
);

CREATE INDEX IF NOT EXISTS idx_checks_run ON checks(run_id);
CREATE INDEX IF NOT EXISTS idx_artifacts_run ON artifacts(run_id);
CREATE INDEX IF NOT EXISTS idx_logs_run ON logs(run_id);
"""

TEXT_SUFFIX = (".json", ".txt", ".md", ".log", ".csv", ".xml", ".yaml", ".yml")


def now_iso():
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def git_info(repo):
    def run(args):
        try:
            out = subprocess.run(
                ["git"] + args, cwd=repo, capture_output=True, text=True, timeout=10
            )
            return out.stdout.strip() if out.returncode == 0 else ""
        except Exception:
            return ""

    return run(["rev-parse", "--short", "HEAD"]), 1 if run(["status", "--porcelain"]) else 0


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def path_kind(path):
    low = path.lower()
    if low.endswith(".png"):
        return "image"
    if low.endswith(".json"):
        return "report"
    if low.endswith(".txt") or low.endswith(".log"):
        return "wire"
    return "file"


def load_report(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def insert_checks(conn, run_id, report):
    """兼容两种报告：p0-report.json（checks/passed/total）与通用 {checks:[{name,pass,detail}]}。"""
    checks = report.get("checks", [])
    seq = 0
    for c in checks:
        seq += 1
        name = c.get("check") or c.get("name") or f"check-{seq}"
        passed = c.get("pass", c.get("passed", False))
        conn.execute(
            "INSERT INTO checks(run_id, seq, name, passed, detail) VALUES (?,?,?,?,?)",
            (run_id, seq, name, 1 if passed else 0, c.get("detail", "")),
        )
    return len(checks)


def insert_artifact(conn, run_id, path):
    if not os.path.exists(path):
        conn.execute(
            "INSERT INTO artifacts(run_id, kind, path, bytes, sha256, created_at, content)"
            " VALUES (?,?,?,?,?,?,?)",
            (run_id, "missing", path, 0, None, now_iso(), None),
        )
        return 0
    size = os.path.getsize(path)
    digest = sha256_file(path)
    content = None
    if path.lower().endswith(TEXT_SUFFIX) and size <= 4 * 1024 * 1024:
        try:
            with open(path, "r", encoding="utf-8") as f:
                content = f.read()
        except UnicodeDecodeError:
            content = None
    conn.execute(
        "INSERT INTO artifacts(run_id, kind, path, bytes, sha256, created_at, content)"
        " VALUES (?,?,?,?,?,?,?)",
        (run_id, path_kind(path), path, size, digest, now_iso(), content),
    )
    return size


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="data/gui_probe.db")
    ap.add_argument("--stage", required=True)
    ap.add_argument("--run-uid", default=None)
    ap.add_argument("--status", default="pass")
    ap.add_argument("--summary", default="")
    ap.add_argument("--report", action="append", default=[])
    ap.add_argument("--artifact", action="append", default=[])
    ap.add_argument("--gate", action="append", default=[], help="name=PASS|FAIL:detail")
    ap.add_argument("--log", action="append", default=[], help="LEVEL:message")
    ap.add_argument("--repo", default=".")
    args = ap.parse_args()

    db_path = os.path.abspath(args.db)
    os.makedirs(os.path.dirname(db_path), exist_ok=True)

    commit, dirty = git_info(args.repo)
    run_uid = args.run_uid or (
        datetime.now().strftime("%Y%m%dT%H%M%S") + f"-{args.stage}-{commit or 'nogit'}"
    )

    conn = sqlite3.connect(db_path)
    conn.executescript(SCHEMA)
    conn.execute(
        "INSERT OR REPLACE INTO schema_meta(key, value) VALUES ('schema', 'gui-probe-store/1')"
    )
    conn.execute("PRAGMA foreign_keys = ON")

    old = conn.execute("SELECT id FROM runs WHERE run_uid = ?", (run_uid,)).fetchone()
    if old:
        conn.execute("DELETE FROM runs WHERE id = ?", (old[0],))

    cur = conn.execute(
        "INSERT INTO runs(run_uid, stage, git_commit, git_dirty, host, started_at, status, summary)"
        " VALUES (?,?,?,?,?,?,?,?)",
        (
            run_uid,
            args.stage,
            commit,
            dirty,
            os.environ.get("COMPUTERNAME", ""),
            now_iso(),
            args.status,
            args.summary,
        ),
    )
    run_id = cur.lastrowid

    total = passed = 0
    for rp in args.report:
        if not os.path.exists(rp):
            print(f"  ! 报告不存在：{rp}", file=sys.stderr)
            continue
        report = load_report(rp)
        n = insert_checks(conn, run_id, report)
        total += report.get("total", n)
        passed += report.get("passed", 0)
        insert_artifact(conn, run_id, rp)
        print(f"  report {rp}: {n} 条 check 入库")

    for a in args.artifact:
        size = insert_artifact(conn, run_id, a)
        print(f"  artifact {a}: {size} 字节")

    for g in args.gate:
        head, _, detail = g.partition(":")
        name, _, verdict = head.partition("=")
        ok = 1 if verdict.upper() in ("PASS", "OK", "TRUE", "1") else 0
        conn.execute(
            "INSERT INTO gates(run_id, name, passed, detail, ts) VALUES (?,?,?,?,?)",
            (run_id, name, ok, detail, now_iso()),
        )
        print(f"  gate {name}: {'PASS' if ok else 'FAIL'} {detail}")

    for item in args.log:
        level, _, msg = item.partition(":")
        conn.execute(
            "INSERT INTO logs(run_id, ts, level, source, message) VALUES (?,?,?,?,?)",
            (run_id, now_iso(), level.strip().upper() or "INFO", args.stage, msg.strip()),
        )

    conn.execute(
        "UPDATE runs SET finished_at = ?, total = ?, passed = ? WHERE id = ?",
        (now_iso(), total, passed, run_id),
    )
    conn.commit()

    row = conn.execute(
        "SELECT run_uid, stage, status, total, passed FROM runs WHERE id = ?", (run_id,)
    ).fetchone()
    counts = {
        t: conn.execute(f"SELECT COUNT(*) FROM {t} WHERE run_id = ?", (run_id,)).fetchone()[0]
        for t in ("checks", "artifacts", "gates", "logs")
    }
    conn.close()

    print(f"入库完成 db={db_path}")
    print(f"  run={row[0]} stage={row[1]} status={row[2]} checks={row[4]}/{row[3]}")
    print(f"  checks={counts['checks']} artifacts={counts['artifacts']} "
          f"gates={counts['gates']} logs={counts['logs']}")


if __name__ == "__main__":
    main()
