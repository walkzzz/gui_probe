#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DBX MCP 的 stdio 客户端小工具：直接跟 dbx-mcp.exe 说 JSON-RPC。

用途：
  1) 验证 dbx-mcp 真的能起来、能握手、能列工具（不依赖任何 GUI 客户端）；
  2) 在没有 DBX 桌面时，用它把"成果库"注册成 DBX 连接并跑只读 SQL 自检。

用法：
  python dbx_mcp_probe.py list-tools
  python dbx_mcp_probe.py list-connections
  python dbx_mcp_probe.py call <tool> '<json-args>'
"""

import json
import os
import subprocess
import sys
import threading

MCP_EXE_DEFAULT = os.path.expandvars(r"%USERPROFILE%\.dbx\bin\dbx-mcp.exe")


class McpStdio:
    def __init__(self, exe):
        self.proc = subprocess.Popen(
            [exe],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            bufsize=1,
        )
        self._id = 0
        self._stderr = []
        threading.Thread(target=self._drain, daemon=True).start()

    def _drain(self):
        for line in self.proc.stderr:
            self._stderr.append(line.rstrip())

    def send(self, method, params=None, notify=False):
        msg = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        if not notify:
            self._id += 1
            msg["id"] = self._id
        self.proc.stdin.write(json.dumps(msg, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()
        if notify:
            return None
        return self._read_result(self._id)

    def _read_result(self, rid, limit=200):
        for _ in range(limit):
            line = self.proc.stdout.readline()
            if not line:
                raise RuntimeError("dbx-mcp 提前退出：" + "\n".join(self._stderr[-10:]))
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue
            if msg.get("id") == rid:
                if "error" in msg:
                    raise RuntimeError(json.dumps(msg["error"], ensure_ascii=False))
                return msg.get("result", {})
        raise RuntimeError("等不到 id=%s 的响应" % rid)

    def close(self):
        try:
            self.proc.stdin.close()
            self.proc.wait(timeout=5)
        except Exception:
            self.proc.kill()


def main():
    exe = os.environ.get("DBX_MCP_EXE", MCP_EXE_DEFAULT)
    if not os.path.exists(exe):
        print("找不到 dbx-mcp：" + exe, file=sys.stderr)
        return 2
    cmd = sys.argv[1] if len(sys.argv) > 1 else "list-tools"

    c = McpStdio(exe)
    try:
        init = c.send(
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "gui-probe-probe", "version": "0.1.0"},
            },
        )
        server = init.get("serverInfo", {})
        print("握手 OK：%s %s" % (server.get("name"), server.get("version")))
        c.send("notifications/initialized", {}, notify=True)

        if cmd == "list-tools":
            tools = c.send("tools/list", {}).get("tools", [])
            print("工具数：%d" % len(tools))
            for t in tools:
                print("  - %s  %s" % (t.get("name"), (t.get("description") or "").split("\n")[0][:80]))
        elif cmd == "list-connections":
            r = c.send("tools/call", {"name": "dbx_list_connections", "arguments": {}})
            print(json.dumps(r, ensure_ascii=False, indent=2)[:4000])
        elif cmd == "call":
            tool = sys.argv[2]
            raw = sys.argv[3] if len(sys.argv) > 3 else "{}"
            if raw.startswith("@"):
                # PowerShell 里传 JSON 的反斜杠很容易被吃掉，参数走文件最稳
                with open(raw[1:], "r", encoding="utf-8") as f:
                    args = json.load(f)
            else:
                args = json.loads(raw)
            r = c.send("tools/call", {"name": tool, "arguments": args})
            print(json.dumps(r, ensure_ascii=False, indent=2)[:8000])
        else:
            print("未知命令：" + cmd, file=sys.stderr)
            return 2
    finally:
        c.close()
        if c._stderr:
            print("--- stderr ---")
            print("\n".join(c._stderr[-10:]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
