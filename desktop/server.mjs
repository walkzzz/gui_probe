// 桌面端本地后端（P6）。
//
// 只做三件事：HTTP/鉴权/审计，以及把请求翻译成 `cli desk-*` 的一次调用。
// UIA、快照、diff 全在 MoonBit core 里，这里不复制第二份实现——否则 P9 的多形态一致就没意义了。
//
// 启动：node desktop/server.mjs
// 环境：GP_PORT（默认 7419）、GP_TOKEN（不传则随机生成并打印）

import { createServer } from "node:http";
import { spawn, spawnSync } from "node:child_process";
import { randomBytes } from "node:crypto";
import { appendFileSync, existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { mark, reclaim, describe } from "../mcp/procs.mjs";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const CLI = join(ROOT, "_build", "native", "debug", "build", "cli", "cli.exe");
const BRIDGE_DIR = join(ROOT, "native", "uia_bridge", "target", "debug");
const PORT = Number(process.env.GP_PORT || 7419);
const TOKEN = process.env.GP_TOKEN || randomBytes(16).toString("hex");
const WORK = join(ROOT, "draft", "desktop");
const AUDIT = join(ROOT, "logs", "desktop-audit.jsonl");

mkdirSync(WORK, { recursive: true });
mkdirSync(dirname(AUDIT), { recursive: true });
writeFileSync(AUDIT, "", { flag: "a" });

const ALLOWED_ORIGINS = new Set([
  `http://127.0.0.1:${PORT}`,
  `http://localhost:${PORT}`,
]);

// pid 与两次采集是唯一的状态；窗口本身活得比进程久，clap 不持有 UIA 会话。
const state = { pid: null, caps: [], owned: null };

function audit(req, status, note) {
  const line = JSON.stringify({
    ts: new Date().toISOString(),
    method: req.method,
    path: (req.url || "").split("?")[0],
    origin: req.headers.origin || "",
    status,
    note: note || "",
  });
  appendFileSync(AUDIT, line + "\n");
}

function runCli(args) {
  const r = spawnSync(CLI, args, {
    cwd: ROOT,
    env: { ...process.env, PATH: `${BRIDGE_DIR};${process.env.PATH || ""}` },
    encoding: "utf8",
    timeout: 30000,
    windowsHide: true,
  });
  const out = `${r.stdout || ""}${r.stderr || ""}`.trim();
  return { ok: r.status === 0, out };
}

function json(res, status, obj) {
  const body = JSON.stringify(obj);
  res.writeHead(status, {
    "content-type": "application/json; charset=utf-8",
    "cache-control": "no-store",
    "x-content-type-options": "nosniff",
  });
  res.end(body);
}

function readBody(req) {
  return new Promise((ok, fail) => {
    let buf = "";
    req.on("data", (c) => {
      buf += c;
      if (buf.length > 1 << 20) {
        fail(new Error("body too large"));
        req.destroy();
      }
    });
    req.on("end", () => {
      if (!buf) return ok({});
      try {
        ok(JSON.parse(buf));
      } catch {
        fail(new Error("bad json"));
      }
    });
    req.on("error", fail);
  });
}

function serveIndex(res) {
  const path = join(ROOT, "desktop", "frontend", "index.html");
  if (!existsSync(path)) {
    res.writeHead(500, { "content-type": "text/plain; charset=utf-8" });
    res.end("frontend/index.html 缺失");
    return;
  }
  const html = readFileSync(path, "utf8").replaceAll("__GP_TOKEN__", TOKEN);
  res.writeHead(200, {
    "content-type": "text/html; charset=utf-8",
    "cache-control": "no-store",
    "x-content-type-options": "nosniff",
    "content-security-policy":
      "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'",
  });
  res.end(html);
}

async function api(req, res, path) {
  const origin = req.headers.origin || "";
  // 只接受同源面板的调用：跨站页面即使拿到 token 也过不了 Origin 这一关
  if (req.method !== "GET" && !ALLOWED_ORIGINS.has(origin)) {
    audit(req, 403, "origin");
    return json(res, 403, { error: "origin not allowed" });
  }
  if (!ALLOWED_ORIGINS.has(origin) && req.method === "GET" && req.headers["sec-fetch-site"] === "cross-site") {
    audit(req, 403, "cross-site get");
    return json(res, 403, { error: "cross-site not allowed" });
  }
  if (req.headers["x-gp-token"] !== TOKEN) {
    audit(req, 401, "token");
    return json(res, 401, { error: "token required" });
  }

  if (path === "/api/state") {
    audit(req, 200, "state");
    return json(res, 200, { pid: state.pid, caps: state.caps });
  }

  if (path === "/api/launch" && req.method === "POST") {
    if (state.pid) {
      try {
        process.kill(state.pid, 0);
      } catch {
        state.pid = null;
      }
    }
    // 归属打点：启动前记一次，收尾只关"这次新起来的"。
    // 不靠 desk-launch 返回的 pid —— 记事本/画图都是启动器 + 真窗口两段式。
    const base = mark("notepad");
    const r = runCli(["desk-launch"]);
    if (!r.ok) {
      reclaim("notepad", base);
      audit(req, 500, "launch failed");
      return json(res, 500, { error: r.out });
    }
    const m = /pid=(\d+)/.exec(r.out);
    if (!m) {
      reclaim("notepad", base);
      audit(req, 500, "launch no pid");
      return json(res, 500, { error: r.out });
    }
    state.pid = Number(m[1]);
    state.owned = { image: "notepad", base };
    state.caps = [];
    // 这里**不做**"snap 到 Document 才算就绪"的探测：实测 desk-snap 冷启动要 8–12s，
    // 塞进 /api/launch 会让面板 10s 超时（卡在"正在启动记事本…"）。
    // "绑错窗口"在 bind 侧解决：native/uia_bridge/src/bind.rs 的排序会先排除输入法宿主。
    audit(req, 200, `launch pid=${state.pid}`);
    return json(res, 200, { pid: state.pid });
  }

  // 与 /api/launch 对称。客户端可以显式调，服务端退出时也会自己调一次。
  if (path === "/api/close" && req.method === "POST") {
    const summary = closeOwned();
    audit(req, 200, `close ${summary}`);
    return json(res, 200, { closed: summary });
  }

  if (path === "/api/capture" && req.method === "POST") {
    if (!state.pid) {
      audit(req, 400, "capture no pid");
      return json(res, 400, { error: "先启动记事本" });
    }
    const idx = state.caps.length + 1;
    const raw = join(WORK, `cap_${idx}.json`);
    const model = join(WORK, `cap_${idx}.txt`);
    let r = runCli(["desk-snap", String(state.pid), raw, model]);
    // 树小得离谱说明这一枪打偏了（绑到输入法宿主之类），重采一次。这不是兜底掩盖：
    // 真绑对了记事本至少几十个节点，1–4 个节点不可能是它。
    for (let i = 0; i < 2; i++) {
      const n = Number((/nodes=(\d+)/.exec(r.out) || [])[1] || 0);
      if (r.ok && existsSync(model) && n >= 5) break;
      sleepSync(400);
      r = runCli(["desk-snap", String(state.pid), raw, model]);
    }
    if (!r.ok || !existsSync(model)) {
      audit(req, 500, "capture failed");
      return json(res, 500, { error: r.out });
    }
    const text = readFileSync(model, "utf8");
    const m = /nodes=(\d+)/.exec(r.out);
    state.caps.push({ idx, raw, model });
    if (state.caps.length > 2) state.caps = state.caps.slice(-2);
    audit(req, 200, `capture #${idx}`);
    return json(res, 200, { index: idx, nodes: m ? Number(m[1]) : 0, model: text });
  }

  if (path === "/api/click" && req.method === "POST") {
    if (!state.pid) {
      audit(req, 400, "click no pid");
      return json(res, 400, { error: "先启动记事本" });
    }
    let body;
    try {
      body = await readBody(req);
    } catch (e) {
      audit(req, 400, "click bad body");
      return json(res, 400, { error: String(e.message) });
    }
    const auto = typeof body.automation_id === "string" ? body.automation_id : "";
    if (!auto) {
      audit(req, 400, "click no automation_id");
      return json(res, 400, { error: "缺 automation_id" });
    }
    const r = runCli(["desk-click", String(state.pid), auto]);
    const ok = r.out.startsWith("OK");
    audit(req, ok ? 200 : 500, `click ${auto}`);
    return json(res, ok ? 200 : 500, { ok, out: r.out });
  }

  if (path === "/api/type" && req.method === "POST") {
    if (!state.pid) {
      audit(req, 400, "type no pid");
      return json(res, 400, { error: "先启动记事本" });
    }
    let body;
    try {
      body = await readBody(req);
    } catch (e) {
      audit(req, 400, "type bad body");
      return json(res, 400, { error: String(e.message) });
    }
    const text = typeof body.text === "string" ? body.text : "";
    const r = runCli(["desk-set", String(state.pid), text]);
    const ok = r.out.startsWith("OK");
    audit(req, ok ? 200 : 500, "type");
    return json(res, ok ? 200 : 500, { ok, out: r.out });
  }

  if (path === "/api/diff" && req.method === "POST") {
    if (state.caps.length < 2) {
      audit(req, 400, "diff need 2 caps");
      return json(res, 400, { error: "至少采集两次" });
    }
    const a = state.caps[state.caps.length - 2];
    const b = state.caps[state.caps.length - 1];
    const r = runCli(["desk-diff", a.raw, b.raw]);
    if (!r.ok) {
      audit(req, 500, "diff failed");
      return json(res, 500, { error: r.out });
    }
    audit(req, 200, "diff");
    return json(res, 200, { wire: r.out, before: a.idx, after: b.idx });
  }

  audit(req, 404, "unknown api");
  return json(res, 404, { error: "not found" });
}

const server = createServer(async (req, res) => {
  const path = (req.url || "/").split("?")[0];
  try {
    if (path === "/" || path === "/index.html") {
      audit(req, 200, "panel");
      return serveIndex(res);
    }
    if (path === "/api/health") {
      audit(req, 200, "health");
      return json(res, 200, { ok: true, version: readVersion() });
    }
    if (path.startsWith("/api/")) {
      return await api(req, res, path);
    }
    audit(req, 404, "static");
    res.writeHead(404, { "content-type": "text/plain; charset=utf-8" });
    res.end("not found");
  } catch (e) {
    audit(req, 500, String(e.message));
    json(res, 500, { error: String(e.message) });
  }
});

function closeOwned() {
  if (!state.owned) {
    state.pid = null;
    return "closed=0 left=0 (nothing-owned)";
  }
  const r = reclaim(state.owned.image, state.owned.base);
  state.owned = null;
  state.pid = null;
  return describe(r);
}

function sleepSync(ms) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    /* 同步等待：这是请求-响应式后端，不引入异步竞态 */
  }
}

function readVersion() {
  try {
    const mod = readFileSync(join(ROOT, "moon.mod"), "utf8");
    const m = /version\s*=\s*"([^"]+)"/.exec(mod);
    return m ? m[1] : "unknown";
  } catch {
    return "unknown";
  }
}

server.listen(PORT, "127.0.0.1", () => {
  console.log(`gui-probe desktop backend http://127.0.0.1:${PORT}`);
  console.log(`token=${TOKEN}`);
  console.log(`audit=${AUDIT}`);
});

// 后端被 Ctrl+C / Stop-Process 掉时，它开的窗口不能跟着活下来。
// 门禁里是用 Stop-Process 杀后端的，所以这里必须兜住，否则每个门禁漏一个实例。
for (const sig of ["SIGINT", "SIGTERM", "SIGHUP", "SIGBREAK"]) {
  process.on(sig, () => {
    try {
      console.log(`close on ${sig}: ${closeOwned()}`);
    } catch {
      /* 已经在关了 */
    }
    process.exit(0);
  });
}
process.on("exit", () => {
  try {
    closeOwned();
  } catch {
    /* 不能在这里抛 */
  }
});
