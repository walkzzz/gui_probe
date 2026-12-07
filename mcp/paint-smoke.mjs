#!/usr/bin/env node
// 画图 × MCP 冒烟：gp_launch(app=paint) → gp_capture → gp_locate(image) →
// gp_click(OptionsButton) → gp_capture → 看 diff 首行。
//
// 目的：证明"换一个应用"不用改 MCP 协议，只靠白名单参数就能工作。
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
let appPid = 0;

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
  return new Promise((res, rej) => {
    const t = setTimeout(() => rej(new Error(`${method} timeout`)), 30000);
    pending.set(id, {
      resolve: (v) => { clearTimeout(t); res(v); },
      reject: (e) => { clearTimeout(t); rej(e); },
    });
    server.stdin.write(JSON.stringify(body) + "\n");
  });
}

function textOf(result) {
  const c = (result && result.content && result.content[0]) || {};
  if (result && result.isError) throw new Error(c.text || "tool error");
  return c.text || "";
}

function jsonOf(result) {
  const t = textOf(result);
  try {
    return JSON.parse(t);
  } catch {
    return t;
  }
}

async function main() {
  await rpc("initialize", { protocolVersion: "2024-11-05", capabilities: {}, clientInfo: { name: "paint-smoke", version: "1" } });
  server.stdin.write(JSON.stringify({ jsonrpc: "2.0", method: "notifications/initialized" }) + "\n");

  const launch = jsonOf(await rpc("tools/call", { name: "gp_launch", arguments: { app: "paint" } }));
  if (!launch.pid) throw new Error("gp_launch(paint) 没返回 pid");
  appPid = launch.pid;
  console.log(`OK gp_launch paint pid=${launch.pid} nodes=${launch.nodes}`);

  const cap = jsonOf(await rpc("tools/call", { name: "gp_capture", arguments: { pid: launch.pid } }));
  if (!String(cap.model || "").includes("MSPaintApp")) throw new Error("capture 不是画图");
  console.log(`OK gp_capture nodes=${cap.nodes}`);

  const loc = jsonOf(
    await rpc("tools/call", { name: "gp_locate", arguments: { pid: launch.pid, automation_id: "image" } }),
  );
  if (!/hits=1/.test(String(loc))) throw new Error(`locate 不对：${loc}`);
  console.log(`OK gp_locate ${loc}`);

  const click = jsonOf(
    await rpc("tools/call", { name: "gp_click", arguments: { pid: launch.pid, automation_id: "OptionsButton" } }),
  );
  if (!String(click).startsWith("OK click")) throw new Error(`click 不对：${click}`);
  console.log(`OK gp_click ${click}`);

  await new Promise((r) => setTimeout(r, 300));
  const diff = jsonOf(
    await rpc("tools/call", {
      name: "uia_act_and_diff",
      arguments: { pid: launch.pid, click_automation_id: "OptionsButton" },
    }),
  );
  if (!String(diff.head || "").startsWith("diff nodes=")) throw new Error(`diff 首行不对：${diff.head}`);
  console.log(`OK diff ${diff.head}`);
  console.log("MCP_PAINT_PASS");
}

main()
  .catch((e) => {
    console.log(`MCP_PAINT_FAIL: ${e.message}`);
    process.exitCode = 1;
  })
  .finally(async () => {
    // 收尾走 gp_close（归属判定）。appPid 是启动器，画图的窗口归属另一个进程，taskkill 它没用。
    try {
      const closed = await rpc("tools/call", { name: "gp_close", arguments: {} });
      const txt = (closed.content || []).map((c) => c.text).join(" ");
      console.log(`OK gp_close ${txt}`);
    } catch (e) {
      console.log(`MCP_PAINT_CLOSE_WARN: ${e.message}`);
      if (appPid) spawnSync("taskkill", ["/PID", String(appPid), "/T", "/F"], { stdio: "ignore" });
    }
    server.stdin.end();
    server.kill();
  });
