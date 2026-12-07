#!/usr/bin/env node
// MCP Streamable HTTP 冒烟：真起服务、真发 POST，走完一轮工具调用，并验鉴权与 Origin。
//
// 与 stdio 冒烟 () 的差别：这里多验 HTTP 层的东西——
//   没有 token 必须 401、坏 Origin 必须 403、没 session id 必须 404。
import { spawn, spawnSync } from "node:child_process";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { createInterface } from "node:readline";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const PORT = 0; // 让系统分配，避免和正在跑的实例撞，也绕开 Windows 端口保留区
const server = spawn(process.execPath, [join(ROOT, "mcp", "http.mjs")], {
  cwd: ROOT,
  env: { ...process.env, GP_MCP_PORT: String(PORT) },
  stdio: ["ignore", "pipe", "pipe"],
});

let url = "";
let token = "";
let sid = "";
let launchedPid = 0;
const steps = [];
function step(s) {
  steps.push(s);
  console.log(`OK ${s}`);
}

const ready = new Promise((resolveReady, rejectReady) => {
  const t = setTimeout(() => rejectReady(new Error("服务 10s 内没就绪")), 10000);
  createInterface({ input: server.stdout }).on("line", (line) => {
    const m = /MCP_HTTP_READY url=(\S+) token=(\S+)/.exec(line);
    if (m) {
      clearTimeout(t);
      url = m[1];
      token = m[2];
      resolveReady();
    }
  });
});
server.stderr.on("data", (d) => process.stderr.write(`[server] ${d}`));

async function post(body, headers, opts) {
  const o = opts || {};
  const r = await fetch(o.url || url, {
    method: "POST",
    headers: {
      "content-type": "application/json",
      accept: "application/json, text/event-stream",
      ...(o.token === false ? {} : { "x-gp-token": token }),
      ...(sid ? { "mcp-session-id": sid } : {}),
      ...(headers || {}),
    },
    body: JSON.stringify(body),
  });
  const text = await r.text();
  let json = null;
  try {
    json = text ? JSON.parse(text) : null;
  } catch {
    json = null;
  }
  return { status: r.status, headers: r.headers, json, text };
}

function parseTool(result) {
  const c = (result && result.content && result.content[0]) || {};
  if (!c.text) throw new Error("tool 结果没有 text");
  if (result.isError) throw new Error(`tool 报错：${c.text}`);
  try {
    return JSON.parse(c.text);
  } catch {
    return c.text; // 有些 tool（gp_locate / gp_click）回的是纯文本 "OK ..."
  }
}

async function main() {
  await ready;
  step(`ready ${url}`);

  // HTTP 层：没 token 401
  const noTok = await post({ jsonrpc: "2.0", id: 1, method: "initialize", params: {} }, {}, { token: false });
  if (noTok.status !== 401) throw new Error(`无 token 应 401，实际 ${noTok.status}`);
  step("401 without token");

  // HTTP 层：坏 Origin 403
  const badOrigin = await post(
    { jsonrpc: "2.0", id: 2, method: "initialize", params: {} },
    { origin: "http://evil.example" },
  );
  if (badOrigin.status !== 403) throw new Error(`坏 Origin 应 403，实际 ${badOrigin.status}`);
  step("403 bad origin");

  // 没 session id 直接 tools/list → 404
  const noSid = await post({ jsonrpc: "2.0", id: 3, method: "tools/list" });
  if (noSid.status !== 404) throw new Error(`无 session 应 404，实际 ${noSid.status}`);
  step("404 without session");

  const init = await post({
    jsonrpc: "2.0",
    id: 4,
    method: "initialize",
    params: { protocolVersion: "2024-11-05", capabilities: {}, clientInfo: { name: "smoke", version: "1" } },
  });
  if (init.status !== 200 || !init.json || !init.json.result) throw new Error(`initialize 失败：${init.text}`);
  sid = init.headers.get("mcp-session-id") || "";
  if (!sid) throw new Error("initialize 没给 mcp-session-id");
  step(`initialize (${init.json.result.serverInfo.version})`);

  const noteRes = await post({ jsonrpc: "2.0", method: "notifications/initialized" });
  if (noteRes.status !== 202) throw new Error(`notification 应 202，实际 ${noteRes.status}`);
  step("202 notification");

  const list = await post({ jsonrpc: "2.0", id: 5, method: "tools/list" });
  const names = (list.json.result.tools || []).map((t) => t.name);
  for (const want of ["gp_launch", "gp_capture", "gp_locate", "uia_act_and_diff"]) {
    if (!names.includes(want)) throw new Error(`缺 tool: ${want}`);
  }
  step(`tools/list (${names.length} tools)`);

  const launch = parseTool((await post({ jsonrpc: "2.0", id: 6, method: "tools/call", params: { name: "gp_launch", arguments: {} } })).json.result);
  if (!launch.pid) throw new Error("gp_launch 没返回 pid");
  launchedPid = launch.pid;
  step(`gp_launch pid=${launch.pid} nodes=${launch.nodes}`);

  const cap = parseTool(
    (await post({ jsonrpc: "2.0", id: 7, method: "tools/call", params: { name: "gp_capture", arguments: { pid: launch.pid } } })).json.result,
  );
  if (typeof cap.model !== "string" || !cap.model.includes("|Document|")) throw new Error("gp_capture 模型里没有 Document");
  step(`gp_capture nodes=${cap.nodes}`);

  const loc = parseTool(
    (await post({ jsonrpc: "2.0", id: 8, method: "tools/call", params: { name: "gp_locate", arguments: { pid: launch.pid, control_type: "Document" } } })).json.result,
  );
  if (!/hits=\d+/.test(String(loc))) throw new Error(`gp_locate 输出不对：${loc}`);
  step(`gp_locate ${loc}`);

  const act = parseTool(
    (await post({
      jsonrpc: "2.0",
      id: 9,
      method: "tools/call",
      params: { name: "uia_act_and_diff", arguments: { pid: launch.pid, text: "mcp http smoke" } },
    })).json.result,
  );
  if (!String(act.head || "").startsWith("diff nodes=")) throw new Error(`diff 首行不对: ${act.head}`);
  step(`uia_act_and_diff ${act.head}`);

  const del = await fetch(url, { method: "DELETE", headers: { "x-gp-token": token, "mcp-session-id": sid } });
  if (del.status !== 204) throw new Error(`DELETE 应 204，实际 ${del.status}`);
  step("DELETE session 204");
  sid = "";

  console.log("MCP_HTTP_SMOKE_PASS");
}

main()
  .catch((e) => {
    console.log(`MCP_HTTP_SMOKE_FAIL: ${e.message}`);
    process.exitCode = 1;
  })
  .finally(async () => {
    // 收尾交给服务端的 gp_close（归属判定），不再猜 launch 返回的 pid。
    if (sid && token) {
      try {
        await fetch(url, {
          method: "DELETE",
          headers: { "x-gp-token": token, "mcp-session-id": sid },
        });
      } catch {
        /* 会话可能已删 */
      }
    }
    if (launchedPid) spawnSync("taskkill", ["/PID", String(launchedPid), "/T", "/F"], { stdio: "ignore" });
    server.kill();
  });
