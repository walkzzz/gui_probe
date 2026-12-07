#!/usr/bin/env node
// gui-probe MCP 服务（P7）：Streamable HTTP 传输。
//
// 只实现 spec 里"POST 一条 JSON-RPC、回一条 JSON"的部分：
//   - POST /mcp  （initialize / tools/list / tools/call / ping / shutdown）
//   - DELETE /mcp（结束会话）
// 不实现服务端主动推送的 SSE 流（GET /mcp 返回 405），也不支持 batch。
// 这是 P7 的边界，docs/MCP.md 里写清楚了。
//
// 安全口径沿用桌面后端：只绑 127.0.0.1、要 token、带 Origin 的必须同源、所有请求写审计。
// 与桌面后端不同的一点：MCP 客户端不是浏览器，通常不发 Origin；只在"带了 Origin"时校验。
import { createServer } from "node:http";
import { randomBytes, randomUUID } from "node:crypto";
import { appendFileSync, mkdirSync } from "node:fs";
import { dirname, join } from "node:path";

import { createSession, initializeResult, log, ROOT, textResult, TOOLS, VERSION } from "./core.mjs";

const HOST = "127.0.0.1";
const PORT = Number(process.env.GP_MCP_PORT || 7431);
const TOKEN = process.env.GP_MCP_TOKEN || randomBytes(16).toString("hex");
const AUDIT = join(ROOT, "logs", "mcp-http-audit.jsonl");
mkdirSync(dirname(AUDIT), { recursive: true });
appendFileSync(AUDIT, "");

const ALLOWED_ORIGINS = new Set([`http://127.0.0.1:${PORT}`, `http://localhost:${PORT}`]);
const MAX_BODY = 1 << 20;
const IDLE_MS = 10 * 60 * 1000;

const sessions = new Map(); // sessionId -> { api, touched }

function audit(req, status, note) {
  appendFileSync(
    AUDIT,
    JSON.stringify({
      ts: new Date().toISOString(),
      method: req.method,
      path: req.url,
      origin: req.headers.origin || "",
      session: req.headers["mcp-session-id"] || "",
      status,
      note: note || "",
    }) + "\n",
  );
}

function json(res, status, obj, headers) {
  const body = JSON.stringify(obj);
  res.writeHead(status, {
    "content-type": "application/json; charset=utf-8",
    "cache-control": "no-store",
    ...(headers || {}),
  });
  res.end(body);
}

function tokenOf(req) {
  const h = req.headers["x-gp-token"];
  if (typeof h === "string" && h) return h;
  const auth = req.headers.authorization || "";
  const m = /^Bearer\s+(.+)$/i.exec(auth);
  return m ? m[1].trim() : "";
}

function readBody(req) {
  return new Promise((resolve, reject) => {
    let size = 0;
    const chunks = [];
    req.on("data", (c) => {
      size += c.length;
      if (size > MAX_BODY) {
        reject(new Error("body too large"));
        req.destroy();
        return;
      }
      chunks.push(c);
    });
    req.on("end", () => resolve(Buffer.concat(chunks).toString("utf8")));
    req.on("error", reject);
  });
}

function touch(id) {
  const rec = sessions.get(id);
  if (rec) rec.touched = Date.now();
  return rec;
}

function rpcResult(sessionId, msg) {
  const id = msg.id;
  const method = msg.method;
  if (method === "initialize") return { ok: true, result: initializeResult() };
  if (method === "notifications/initialized" || method === "notifications/cancelled") {
    return { ok: true, notification: true };
  }
  if (method === "ping") return { ok: true, result: {} };
  if (method === "tools/list") return { ok: true, result: { tools: TOOLS } };
  if (method === "tools/call") {
    const p = msg.params || {};
    const rec = sessions.get(sessionId);
    try {
      return { ok: true, result: rec.api.call(p.name, p.arguments || {}) };
    } catch (e) {
      log(`tool ${p.name} failed: ${e.message}`);
      return { ok: true, result: textResult({ error: String(e.message) }, true) };
    }
  }
  if (method === "shutdown") return { ok: true, result: {} };
  return { ok: false, code: -32601, message: `method not found: ${method}` };
}

const server = createServer(async (req, res) => {
  const url = (req.url || "").split("?")[0];

  if (url === "/health" && req.method === "GET") {
    audit(req, 200, "health");
    return json(res, 200, { ok: true, version: VERSION });
  }
  if (url !== "/mcp") {
    audit(req, 404, "path");
    return json(res, 404, { error: "not found" });
  }

  const origin = req.headers.origin || "";
  if (origin && !ALLOWED_ORIGINS.has(origin)) {
    audit(req, 403, "origin");
    return json(res, 403, { error: "origin not allowed" });
  }
  if (tokenOf(req) !== TOKEN) {
    audit(req, 401, "token");
    return json(res, 401, { error: "token required" });
  }

  if (req.method === "GET") {
    // 不提供服务端主动推送的 SSE 流
    audit(req, 405, "sse not supported");
    res.writeHead(405, { allow: "POST, DELETE" });
    return res.end();
  }

  if (req.method === "DELETE") {
    const sid = req.headers["mcp-session-id"] || "";
    const rec = sessions.get(String(sid));
    const existed = sessions.delete(String(sid));
    // 会话结束 = 这个会话开的实例必须跟着结束。收尾在服务端做，客户端不需要知道怎么关。
    if (rec) {
      const summary = rec.api.close();
      log(`session ${String(sid).slice(0, 8)} delete → ${summary}`);
    }
    audit(req, existed ? 204 : 404, "delete");
    res.writeHead(existed ? 204 : 404);
    return res.end();
  }

  if (req.method !== "POST") {
    audit(req, 405, "method");
    res.writeHead(405, { allow: "POST, DELETE" });
    return res.end();
  }

  let body;
  try {
    body = await readBody(req);
  } catch (e) {
    audit(req, 413, "body");
    return json(res, 413, { error: String(e.message) });
  }

  let msg;
  try {
    msg = JSON.parse(body);
  } catch {
    audit(req, 400, "parse");
    return json(res, 400, { jsonrpc: "2.0", id: null, error: { code: -32700, message: "parse error" } });
  }
  if (Array.isArray(msg)) {
    audit(req, 400, "batch");
    return json(res, 400, {
      jsonrpc: "2.0",
      id: null,
      error: { code: -32600, message: "batch not supported" },
    });
  }

  // 只有 initialize 能开新会话
  if (msg.method === "initialize") {
    const sid = randomUUID();
    sessions.set(sid, { api: createSession(), touched: Date.now() });
    const out = rpcResult(sid, msg);
    audit(req, 200, "initialize");
    return json(res, 200, { jsonrpc: "2.0", id: msg.id, result: out.result }, { "mcp-session-id": sid });
  }

  const sid = String(req.headers["mcp-session-id"] || "");
  if (!sid || !touch(sid)) {
    audit(req, 404, "session");
    return json(res, 404, { error: "unknown or missing mcp-session-id" });
  }

  const out = rpcResult(sid, msg);
  if (out.notification) {
    audit(req, 202, "notification");
    res.writeHead(202);
    return res.end();
  }
  audit(req, 200, msg.method === "tools/call" ? `tools/call ${(msg.params || {}).name}` : msg.method);
  if (!out.ok) {
    return json(res, 200, { jsonrpc: "2.0", id: msg.id, error: { code: out.code, message: out.message } });
  }
  return json(res, 200, { jsonrpc: "2.0", id: msg.id, result: out.result });
});

setInterval(() => {
  const now = Date.now();
  for (const [id, rec] of sessions) {
    if (now - rec.touched > IDLE_MS) {
      sessions.delete(id);
      // 空闲回收同样是"会话结束"，一样要把它开的实例收掉。
      log(`session ${String(id).slice(0, 8)} idle → ${rec.api.close()}`);
    }
  }
}, 60 * 1000).unref();

// 服务自己在退出（Ctrl+C / 被 kill）时也要收：否则进程没了，它开的窗口还在。
for (const sig of ["SIGINT", "SIGTERM"]) {
  process.on(sig, () => {
    for (const [id, rec] of sessions) {
      try {
        log(`session ${String(id).slice(0, 8)} shutdown → ${rec.api.close()}`);
      } catch {
        /* 已经在关了 */
      }
    }
    process.exit(0);
  });
}

server.listen(PORT, HOST, () => {
  // PORT=0 时由系统分配，必须以 server.address() 的真实端口为准
  const actual = server.address().port;
  // 机器可读一行，冒烟脚本按它取地址和 token
  process.stdout.write(`MCP_HTTP_READY url=http://${HOST}:${actual}/mcp token=${TOKEN} version=${VERSION}\n`);
  log(`http server ready on ${HOST}:${actual}`);
});
