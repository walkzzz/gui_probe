#!/usr/bin/env node
// gui-probe MCP 服务（P7，stdio 优先）。
//
// 协议：MCP over stdio，一行一条 JSON-RPC 2.0。stdout 只写协议消息，日志走 stderr。
// 动作全部落到 `cli desk-*`：MCP 不自己实现 UIA 与 diff，只做编排。
import { spawnSync } from "node:child_process";
import { readFileSync, existsSync, mkdirSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { createInterface } from "node:readline";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const CLI = join(ROOT, "_build", "native", "debug", "build", "cli", "cli.exe");
const BRIDGE_DIR = join(ROOT, "native", "uia_bridge", "target", "debug");
const WORK = join(ROOT, "draft", "mcp");
mkdirSync(WORK, { recursive: true });

const VERSION = (() => {
  try {
    const m = /version\s*=\s*"([^"]+)"/.exec(readFileSync(join(ROOT, "moon.mod"), "utf8"));
    return m ? m[1] : "unknown";
  } catch {
    return "unknown";
  }
})();

const state = { pid: 0, capSeq: 0 };

function log(...a) {
  process.stderr.write(`[mcp] ${a.join(" ")}\n`);
}

function runCli(args) {
  if (!existsSync(CLI)) throw new Error(`cli.exe 不存在：${CLI}`);
  const r = spawnSync(CLI, args, {
    cwd: ROOT,
    env: { ...process.env, PATH: `${BRIDGE_DIR};${process.env.PATH || ""}` },
    encoding: "utf8",
    timeout: 30000,
    windowsHide: true,
  });
  return { ok: r.status === 0, out: `${r.stdout || ""}${r.stderr || ""}`.trim() };
}

function must(r) {
  if (!r.ok) throw new Error(r.out || "cli 调用失败");
  return r.out;
}

// Windows 记事本是多进程/多标签形态：launch 返回的 pid 有时是个没有 Document 的空壳，
// 真正承载文本的窗口在另一个进程里。所以 launch 必须"采到 Document 才算成功"。
function sleepSync(ms) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    /* 同步等待：MCP 是请求-响应模型，不引入异步竞态 */
  }
}

function launchOnce() {
  const out = must(runCli(["desk-launch"]));
  const m = /pid=(\d+)/.exec(out);
  if (!m) throw new Error(`launch 未返回 pid：${out}`);
  return Number(m[1]);
}

function captureHasDocument(pid) {
  try {
    const c = snap(pid, "probe");
    return c.text.includes("|Document|") ? c : null;
  } catch {
    return null;
  }
}

function launchVerified() {
  let lastPid = 0;
  for (let attempt = 0; attempt < 3; attempt++) {
    const pid = launchOnce();
    lastPid = pid;
    for (let i = 0; i < 5; i++) {
      sleepSync(300);
      const c = captureHasDocument(pid);
      if (c) return { pid, cap: c };
    }
    log(`launch attempt ${attempt + 1} pid=${pid} 采不到 Document，重来`);
  }
  throw new Error(`连续 3 次 launch 都没拿到带 Document 的窗口（最后 pid=${lastPid}）`);
}

function snap(pid, tag) {
  state.capSeq += 1;
  const raw = join(WORK, `${tag}_${state.capSeq}.json`);
  const model = join(WORK, `${tag}_${state.capSeq}.txt`);
  const out = must(runCli(["desk-snap", String(pid), raw, model]));
  return { out, raw, model, text: readFileSync(model, "utf8") };
}

const TOOLS = [
  {
    name: "gp_launch",
    description: "启动基准 SUT（记事本）并返回 pid。只启动本仓编译产物对应的系统记事本，不接受任意路径。",
    inputSchema: { type: "object", properties: {}, additionalProperties: false },
  },
  {
    name: "gp_capture",
    description: "按 pid 采集一次窗口树，返回归一化后的模型文本（model wire）。",
    inputSchema: {
      type: "object",
      properties: { pid: { type: "number", description: "gp_launch 返回的 pid" } },
      additionalProperties: false,
    },
  },
  {
    name: "gp_locate",
    description: "在快照里按 automation_id / name / control_type 相等匹配定位节点，返回命中数与第一个节点。",
    inputSchema: {
      type: "object",
      properties: {
        pid: { type: "number" },
        automation_id: { type: "string" },
        name: { type: "string" },
        control_type: { type: "string" },
      },
      additionalProperties: false,
    },
  },
  {
    name: "gp_click",
    description: "点击一个 automation_id 唯一的控件（不做坐标点击）。",
    inputSchema: {
      type: "object",
      properties: {
        pid: { type: "number" },
        automation_id: { type: "string" },
      },
      required: ["automation_id"],
      additionalProperties: false,
    },
  },
  {
    name: "uia_act_and_diff",
    description:
      "复合动作：采前快照 → 执行动作（写文本或点 automation_id）→ 等稳 → 采后快照 → 身份键 diff。" +
      "返回前后节点数与 diff 首行，diff 明细在 wire 字段。",
    inputSchema: {
      type: "object",
      properties: {
        pid: { type: "number" },
        text: { type: "string", description: "写入文本区的内容（二选一）" },
        click_automation_id: { type: "string", description: "要点击的 automation_id（二选一）" },
      },
      additionalProperties: false,
    },
  },
  {
    name: "gp_version",
    description: "返回 gui-probe 当前版本（读 moon.mod）。",
    inputSchema: { type: "object", properties: {}, additionalProperties: false },
  },
];

function textResult(obj, isError) {
  return {
    content: [{ type: "text", text: typeof obj === "string" ? obj : JSON.stringify(obj) }],
    isError: !!isError,
  };
}

function callTool(name, args) {
  if (name === "gp_launch") {
    const { pid, cap } = launchVerified();
    state.pid = pid;
    const nodes = (/nodes=(\d+)/.exec(cap.out) || [])[1] || "0";
    return textResult({ pid, nodes: Number(nodes) });
  }
  if (name === "gp_version") return textResult({ version: VERSION });

  const pid = Number(args.pid || state.pid);
  if (!pid) throw new Error("缺少 pid：先调用 gp_launch");

  if (name === "gp_capture") {
    const c = snap(pid, "cap");
    return textResult({ pid, nodes: (/nodes=(\d+)/.exec(c.out) || [])[1] || 0, model: c.text });
  }
  if (name === "gp_locate") {
    const out = must(
      runCli([
        "desk-locate",
        String(pid),
        args.automation_id || "",
        args.name || "",
        args.control_type || "",
      ]),
    );
    return textResult(out, out.startsWith("ERR"));
  }
  if (name === "gp_click") {
    if (!args.automation_id) throw new Error("缺 automation_id");
    const out = must(runCli(["desk-click", String(pid), String(args.automation_id)]));
    return textResult(out, out.startsWith("ERR"));
  }
  if (name === "uia_act_and_diff") {
    const text = typeof args.text === "string" ? args.text : "";
    const click = typeof args.click_automation_id === "string" ? args.click_automation_id : "";
    if (!text && !click) throw new Error("text 与 click_automation_id 至少给一个");

    const before = snap(pid, "before");
    if (click) must(runCli(["desk-click", String(pid), click]));
    if (text) must(runCli(["desk-set", String(pid), text]));
    // 动作后给界面一点时间落定；等稳在 desk-snap 内部还会再做一次
    const until = Date.now() + 400;
    while (Date.now() < until) { /* 同步等待，MCP 是请求-响应模型 */ }
    const after = snap(pid, "after");
    const wire = must(runCli(["desk-diff", before.raw, after.raw]));
    const head = wire.split("\n")[0] || "";
    const beforeNodes = Number((/nodes=(\d+)/.exec(before.out) || [])[1] || 0);
    const afterNodes = Number((/nodes=(\d+)/.exec(after.out) || [])[1] || 0);
    return textResult({ pid, before_nodes: beforeNodes, after_nodes: afterNodes, head, wire });
  }
  throw new Error(`未知工具：${name}`);
}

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
    if (msg.method === "initialize") {
      return reply(id, {
        protocolVersion: "2024-11-05",
        capabilities: { tools: {} },
        serverInfo: { name: "gui-probe", version: VERSION },
      });
    }
    if (msg.method === "notifications/initialized") return;
    if (msg.method === "ping") return reply(id, {});
    if (msg.method === "tools/list") {
      return reply(id, { tools: TOOLS });
    }
    if (msg.method === "tools/call") {
      const p = msg.params || {};
      try {
        return reply(id, callTool(p.name, p.arguments || {}));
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
log(`server ready v${VERSION}`);
