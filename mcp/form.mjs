#!/usr/bin/env node
// P9 的 MCP 形态：跑和 cases/p9_forms.txt 同一个场景，输出归一化结果。
// 只为 compare-forms.ps1 服务：一行 `FORM mcp added=A removed=R changed=C`。
import { spawn, spawnSync } from "node:child_process";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { createInterface } from "node:readline";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
let pid = 0;
const TEXT = process.env.P9_TEXT || "p9 form";

const server = spawn(process.execPath, [join(ROOT, "mcp", "server.mjs")], {
  cwd: ROOT,
  stdio: ["pipe", "pipe", "pipe"],
});
const pending = new Map();
let seq = 0;
createInterface({ input: server.stdout }).on("line", (line) => {
  try {
    const msg = JSON.parse(line);
    const p = pending.get(msg.id);
    if (!p) return;
    pending.delete(msg.id);
    msg.error ? p.reject(new Error(msg.error.message)) : p.resolve(msg.result);
  } catch {}
});
server.stderr.on("data", (d) => process.stderr.write(`[server] ${d}`));

function rpc(method, params) {
  const id = ++seq;
  const body = { jsonrpc: "2.0", id, method, params };
  return new Promise((resolve, reject) => {
    pending.set(id, { resolve, reject });
    server.stdin.write(JSON.stringify(body) + "\n");
  });
}
const parse = (r) => JSON.parse(r.content[0].text);

try {
  await rpc("initialize", {
    protocolVersion: "2024-11-05",
    capabilities: {},
    clientInfo: { name: "gui-probe-p9", version: "0.1.0" },
  });
  server.stdin.write(JSON.stringify({ jsonrpc: "2.0", method: "notifications/initialized" }) + "\n");
  const launch = parse(await rpc("tools/call", { name: "gp_launch", arguments: {} }));
  pid = launch.pid;
  // 先开一个干净标签页，和 CLI / 桌面形态的起点对齐
  await rpc("tools/call", {
    name: "gp_click",
    arguments: { pid: launch.pid, automation_id: "AddButton" },
  });
  await rpc("tools/call", { name: "gp_capture", arguments: { pid: launch.pid } });
  const act = parse(
    await rpc("tools/call", {
      name: "uia_act_and_diff",
      arguments: { pid: launch.pid, text: TEXT },
    }),
  );
  const m = /diff nodes=(\d+)->(\d+) added=(\d+) removed=(\d+) changed=(\d+)/.exec(act.head || "");
  if (!m) throw new Error(`diff 首行不可解析: ${act.head}`);
  console.log(`FORM mcp nodes=${m[1]}->${m[2]} added=${m[3]} removed=${m[4]} changed=${m[5]}`);
} catch (e) {
  console.log(`FORM mcp FAIL: ${e.message}`);
  process.exitCode = 1;
} finally {
  // 三形态一致性比较也要守"开的实例必须关"：走 gp_close，不猜 pid。
  try {
    const closed = await rpc("tools/call", { name: "gp_close", arguments: {} });
    const txt = (closed.content || []).map((c) => c.text).join(" ");
    console.log(`FORM mcp close ${txt}`);
  } catch (e) {
    console.log(`FORM mcp close WARN: ${e.message}`);
    if (pid) spawnSync("taskkill", ["/PID", String(pid), "/T", "/F"], { stdio: "ignore" });
  }
  server.stdin.end();
  server.kill();
}
