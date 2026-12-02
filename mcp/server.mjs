#!/usr/bin/env node
// gui-probe MCP 服务（P7）：stdio 传输。
//
// 一行一条 JSON-RPC 2.0，stdout 只写协议消息，日志走 stderr。
// 工具与调用逻辑在 core.mjs，和 Streamable HTTP（http.mjs）共用同一份。
import { createInterface } from "node:readline";
import { createSession, initializeResult, log, textResult, TOOLS } from "./core.mjs";

const session = createSession();

function reply(id, result) {
  process.stdout.write(JSON.stringify({ jsonrpc: "2.0", id, result }) + "\n");
}
function fail(id, code, message) {
  process.stdout.write(JSON.stringify({ jsonrpc: "2.0", id, error: { code, message } }) + "\n");
}

const rl = createInterface({ input: process.stdin, crlfDelay: Infinity });
rl.on("line", (line) => {
  const raw = line.trim();
  if (!raw) return;
  let msg;
  try {
    msg = JSON.parse(raw);
  } catch {
    log("bad json");
    fail(null, -32700, "parse error");
    return;
  }
  const id = msg.id;
  try {
    if (msg.method === "initialize") return reply(id, initializeResult());
    if (msg.method === "notifications/initialized") return;
    if (msg.method === "ping") return reply(id, {});
    if (msg.method === "tools/list") return reply(id, { tools: TOOLS });
    if (msg.method === "tools/call") {
      const p = msg.params || {};
      try {
        return reply(id, session.call(p.name, p.arguments || {}));
      } catch (e) {
        log(`tool ${p.name} failed: ${e.message}`);
        return reply(id, textResult({ error: String(e.message) }, true));
      }
    }
    if (msg.method === "shutdown") return reply(id, {});
    return fail(id, -32601, `method not found: ${msg.method}`);
  } catch (e) {
    log(`handler crashed: ${e.message}`);
    return fail(id, -32603, String(e.message));
  }
});
rl.on("close", () => process.exit(0));
log("stdio server ready");
