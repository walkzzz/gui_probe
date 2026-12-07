#!/usr/bin/env node
// MCP 冒烟客户端：像真实 MCP 客户端一样走 initialize → tools/list → 采集 → 定位 → 动作+diff。
//
// 用途是门禁：MCP 服务如果只是"能把 tools 列出来"，这里会红；必须真开记事本、真出 diff。
import { spawn, spawnSync } from "node:child_process";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { createInterface } from "node:readline";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const server = spawn(process.execPath, [join(ROOT, "mcp", "server.mjs")], {
  cwd: ROOT,
  stdio: ["pipe", "pipe", "pipe"],
});

const pending = new Map();
let seq = 0;
let launchedPid = 0;

createInterface({ input: server.stdout }).on("line", (line) => {
  let msg;
  try {
    msg = JSON.parse(line);
  } catch {
    return;
  }
  const p = pending.get(msg.id);
  if (!p) return;
  pending.delete(msg.id);
  if (msg.error) p.reject(new Error(`${msg.error.code}: ${msg.error.message}`));
  else p.resolve(msg.result);
});

server.stderr.on("data", (d) => process.stderr.write(`[server] ${d}`));

function rpc(method, params) {
  const id = ++seq;
  const body = { jsonrpc: "2.0", id, method };
  if (params !== undefined) body.params = params;
  return new Promise((resolve, reject) => {
    const t = setTimeout(() => {
      pending.delete(id);
      reject(new Error(`${method} 超时`));
    }, 45000);
    pending.set(id, {
      resolve: (v) => {
        clearTimeout(t);
        resolve(v);
      },
      reject: (e) => {
        clearTimeout(t);
        reject(e);
      },
    });
    server.stdin.write(JSON.stringify(body) + "\n");
  });
}

function notify(method, params) {
  server.stdin.write(JSON.stringify({ jsonrpc: "2.0", method, params }) + "\n");
}

function parseTool(result) {
  const text = result?.content?.[0]?.text ?? "";
  if (result?.isError) throw new Error(`tool error: ${text}`);
  try {
    return JSON.parse(text);
  } catch {
    return text;
  }
}

const step = (s) => console.log(`OK ${s}`);

try {
  const init = await rpc("initialize", {
    protocolVersion: "2024-11-05",
    capabilities: {},
    clientInfo: { name: "gui-probe-smoke", version: "0.1.0" },
  });
  if (init.serverInfo?.name !== "gui-probe") throw new Error("serverInfo.name 不对");
  step(`initialize (${init.serverInfo.version})`);
  notify("notifications/initialized", {});

  const list = await rpc("tools/list", {});
  const names = (list.tools || []).map((t) => t.name);
  for (const want of ["gp_launch", "gp_capture", "gp_locate", "uia_act_and_diff"]) {
    if (!names.includes(want)) throw new Error(`缺 tool: ${want}`);
  }
  step(`tools/list (${names.length} tools)`);

  const launch = parseTool(await rpc("tools/call", { name: "gp_launch", arguments: {} }));
  if (!launch.pid) throw new Error("gp_launch 没返回 pid");
  launchedPid = launch.pid;
  step(`gp_launch pid=${launch.pid} nodes=${launch.nodes}`);

  const cap = parseTool(await rpc("tools/call", { name: "gp_capture", arguments: { pid: launch.pid } }));
  if (typeof cap.model !== "string" || !cap.model.includes("|Document|")) {
    throw new Error("gp_capture 模型里没有 Document");
  }
  step(`gp_capture nodes=${cap.nodes}`);

  const loc = parseTool(
    await rpc("tools/call", {
      name: "gp_locate",
      arguments: { pid: launch.pid, control_type: "Document" },
    }),
  );
  if (!/hits=(\d+)/.test(loc)) throw new Error(`gp_locate 输出不对: ${loc}`);
  step(`gp_locate ${loc}`);

  const act = parseTool(
    await rpc("tools/call", {
      name: "uia_act_and_diff",
      arguments: { pid: launch.pid, text: "mcp smoke" },
    }),
  );
  if (!String(act.head || "").startsWith("diff nodes=")) throw new Error(`diff 首行不对: ${act.head}`);
  step(`uia_act_and_diff ${act.head}`);

  console.log("MCP_SMOKE_PASS");
} catch (e) {
  console.log(`MCP_SMOKE_FAIL: ${e.message}`);
  process.exitCode = 1;
} finally {
  // 收尾走服务端自己的 gp_close：开实例和关实例用同一份代码（mcp/procs.mjs 的归属判定）。
  // 以前这里 taskkill launch 返回的 pid —— 那是启动器，记事本的窗口在另一个进程里，
  // 于是每跑一次冒烟就漏一个进程，最后被下一个门禁的"零残留"判据抓个正着。
  try {
    const closed = parseTool(await rpc("tools/call", { name: "gp_close", arguments: {} }));
    step(`gp_close ${closed && closed.closed ? closed.closed : closed}`);
  } catch (e) {
    console.log(`MCP_SMOKE_CLOSE_WARN: ${e.message}`);
    if (launchedPid) spawnSync("taskkill", ["/PID", String(launchedPid), "/T", "/F"], { stdio: "ignore" });
  }
  server.stdin.end();
  server.kill();
}
